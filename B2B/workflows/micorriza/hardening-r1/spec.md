# Spec — hardening round 1 (B2B ledger)

Additive only. No existing signature changes; the 128-test baseline must stay green.
All three functions are **pure**: they take an event list, return a report, persist nothing.

## H1 — `detect_divergence(chain_a, chain_b, *, credit_lines=None) -> dict`

Compares two event chains of the same cell after a partition.

**Input.** Two lists of ledger events (the shape `replay`/`verify_chain` already accept).
`credit_lines`, when supplied, maps `member_id -> {"credit_min_cents": int, "credit_max_cents": int}`;
when omitted, the combined-exposure section is `None` (the function refuses to guess a line).

**Output.**

```
{
  "cell_id": str,
  "status": "identical" | "fast_forward_a" | "fast_forward_b" | "forked",
  "common_prefix_len": int,          # events byte-identical by hash, from the root
  "fork_point_seq": int | None,      # seq of the first divergent event; None unless forked
  "branch_a": {"len": int, "obligations_recorded_cents": int, "event_kinds": {kind: count}},
  "branch_b": {...same shape...},
  "combined_exposure": None | {
      member_id: {"branch_a_cents": int, "branch_b_cents": int, "combined_cents": int,
                  "credit_min_cents": int, "over_line_by_cents": int}
  },
  "over_line_members": [member_id, ...]   # sorted; empty list when none; [] not None
}
```

**Rules.**
1. Chains must share a root event, else `ValueError` (they are not the same cell).
2. `status` is `identical` when the hashes match end to end; `fast_forward_*` when one chain is a
   strict prefix of the other; `forked` otherwise.
3. `combined_exposure` counts, per member, obligations recorded **after the fork point** on each
   branch where that member is the debtor. `over_line_by_cents` is how far the combined
   projected position falls below `credit_min_cents`. Only members over their line are listed in
   `over_line_members`.
4. The report contains **no recommendation**. No `canonical_branch`, no `resolved`, no verdict.
   Which branch stands is a human decision about goods that already moved (F1).
5. Deterministic: members sorted; event-kind counts in sorted key order.

**Declared limits.** The report describes two whole branches. A committee that interleaves them
event by event can traverse states neither branch had, breaching an innocent member's line in the
middle of a replay; the number of orderings is factorial and this function says nothing about them
(ST1). The chosen ordering needs human attestation.

## H2 — `record_obligation(..., *, offline_ceiling_cents=None)`

Optional keyword. When supplied, this replica refuses an obligation that would push the debtor's
projected position below `-offline_ceiling_cents`, **regardless of the member's full line**.

- **No default.** Absent means no extra ceiling: today's behaviour, byte-identical.
- The ceiling is per replica. It bounds what *this* replica commits while it cannot see its twin;
  it cannot bound the *combined* exposure, because a replica cannot know what the other accepted
  (ST6). The engine enforces what the caller declares and declares what it cannot see.
- Rejection is a `ValueError` like every other limit breach — reject, never repair.

## H3 — `circulation_report(events) -> dict`

Pure fold over the chain. Integer basis points throughout; no floats.

```
{
  "cell_id": str,
  "gross_recorded_cents": int,        # every obligation ever recorded
  "cleared_by_cycle_cents": int,      # reduced by applied clearing proposals
  "settled_directly_cents": int,      # reduced by settle_obligation
  "circulation_ratio_bp": int | None, # cleared / gross, basis points, floor division
  "cycles_cancelled_total": int,
  "obligations_recorded": int,
  "distinct_pairs": int,              # distinct (debtor, creditor) ordered pairs
  "reciprocal_pairs": int,            # pairs where BOTH directions occurred
  "members_ever_in_cycle": int
}
```

`circulation_ratio_bp` is `None` when `gross_recorded_cents == 0` — never `0`. "No data yet" and
"does not circulate" are different claims and the difference is exactly what an honest young cell
would be accused of (F3/ST5).

**What it is for.** A mutual-credit circuit has trade cycles; that is its founding premise. A
pass-through front has none — value in, value out, nothing circulates — so its ratio collapses.
The same number is the cell's own health metric.

**What it is NOT for, stated in the module docstring.** A sybil ring that fabricates a cycle among
colluding entities produces a healthy ratio at near-zero cost, because no outside money has to move
(ST3). The metric discriminates a lazy front, not a diligent one. Anyone relying on it to mean
"this cell is clean" has misread it.

## H4 — `cell_shape_report(events, *, min_cell_size) -> dict`

Aggregate, no member identifiers at any depth. For voluntary bilateral due diligence between two
committees considering federation.

```
{
  "cell_id": str,
  "members": int,
  "age_events": int,
  "circulation": {...H3 output without cell_id...},
  "concentration": None | {"top_pair_share_bp": int, "top_debtor_share_bp": int},
  "suppressed": bool,
  "suppressed_reason": str | None
}
```

`min_cell_size` is a **required** keyword — the caller declares the threshold, the engine does not
invent one. Below it, `concentration` is `None`, `suppressed` is `true` and the reason says so:
in a small cell an aggregate is a proxy for one member, and diffing successive reports attributes
changes to individual joins and leaves (ST2).

**Hard rule (C-h1.4).** No verdict-shaped output anywhere: no boolean, no grade, no `healthy`, no
`risk`. The report returns numbers. Any threshold is a human decision taken per federation, and
keeping it out of the code is what stops a due-diligence aid from hardening into an admission gate
— a blacklist rebuilt socially with no blacklist in the code (ST4).
