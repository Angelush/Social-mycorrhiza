# Spec — hardening round 1 (Capa 4, assurance tranches)

## The risk

A campaign reaches its threshold and the money is handed over in one lump. The supplier who
builds the shared generator uses defective materials, or does not build it at all. The engine
guaranteed that the money would be *collected* if enough people committed; it guaranteed
nothing whatsoever about *execution*, and nothing in the codebase said so.

Staged disbursement does not make a supplier honest. It bounds what a dishonest one can take
to a single tranche, and it puts a human ratification between each stage and the money.

## H5 — optional `tranches` on a monetary campaign

**Input (additive, optional).**

```
"tranches": [
    {"tranche_id": "<non-empty str, unique>", "share_bp": <int > 0>},
    ...
]
```

**Rules (reject, never repair).**

1. `tranches` is only valid when `kind == "monetary"`. A binary campaign is a head count in an
   equality room with no money to stage; a tranche list there is a membrane breach, refused for
   the same reason a sponsor bonus is.
2. `share_bp` values must sum to **exactly 10000**. No renormalising, no "close enough". A
   caller wanting equal thirds writes `3334/3333/3333` and decides which stage carries the extra
   basis point — the engine will not decide it for them.
3. `tranche_id` must be a non-empty string, unique within the campaign.
4. **List order is the milestone sequence and is preserved in the output.** It is not sorted:
   the caller's order carries meaning the engine must not destroy. Each emitted tranche carries
   its `sequence` index so an out-of-order ratification is visible to whoever reads the schedule.
5. Absent `tranches` → today's behaviour exactly, byte for byte. **No default schedule is
   invented** (N-h1.2 applies here too): how many stages a work is worth is a governance
   decision of the group funding it.

**Output on `fires`.**

```
"fires": {
    "total_pledged_cents": int,
    "disbursement_schedule": [            # absent entirely when no tranches declared
        {"tranche_id": str, "sequence": int, "share_bp": int,
         "amount_cents": int, "status": "pending_ratification"},
        ...
    ]
}
```

**Every tranche is emitted `pending_ratification`. The engine never releases one.** Releasing is
a separate human-gated step, exactly as firing the action always was — the agent proposes, the
human disposes.

**Conservation.** `sum(amount_cents) == total_pledged_cents`, exactly. Enforced with the same
posture as the sponsor-bonus split: an internal violation raises `AssuranceInvariantError`, not
`ValueError`, so a caller validating input cannot swallow an engine-is-broken signal.

**Remainder.** `amount_cents = total * share_bp // 10000`, and the remainder from floor division
is distributed one cent at a time to the **earliest tranches in declared order**. Deterministic,
exact, and it favours the earliest milestone — which is the one that funds the work that has to
start before anything can be verified.

## Declared limits (not built, on purpose)

- **Hostage inversion.** A committee can withhold ratification of an honest supplier's next
  tranche to extract concessions. The mechanism protects the funders and creates a matching
  asymmetry against the supplier, and the codebase offers no dispute path for it. Declared;
  the remedy is the group's arbitration, not code.
- **Out-of-order ratification.** The schedule makes sequence visible; it cannot prevent a
  committee ratifying the last tranche first. Visibility is the whole mechanism here.
- **Execution quality.** Nothing in this engine observes whether the work was done, or done
  well. Tranches bound the loss; they do not detect the fraud. A human inspects the milestone.
