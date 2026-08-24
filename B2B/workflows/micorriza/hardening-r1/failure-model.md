# Failure model — hardening round 1 (B2B ledger)

> Hostile enumeration BEFORE building, per house method. F# = anticipated failure modes.
> ST# = findings from the adversarial design review (dispatched to an independent reviewer
> before any code was written; see `README.md` §Provenance).
>
> Two mechanisms are in scope: `detect_divergence` (partition / offline double-spend) and
> `circulation_report` / `cell_shape_report` (cell-graph structure). Neither resolves anything:
> both are **reports**. Resolution stays human (invariant 2, agent proposes / human disposes).

## Threat being modelled

A cell operates local-first. Prolonged power and connectivity outages are the normal case, not
the exception. During a partition two replicas of the same cell each accept obligations against
the same member's credit line. Separately, a cell may not be a trading circuit at all: value
enters and leaves without ever circulating — the shape of a pass-through front.

## Anticipated failure modes (F)

- **F1 — Detection mistaken for prevention.** The committee reads a divergence report as "the
  system handled it". It did not: goods already moved in the physical world. *Mitigation:* the
  report carries no `resolved` field and no recommended branch; the function name says detect.
  Declared in Signalled §1.
- **F2 — Merge by cherry-pick produces states no branch ever had.** The report describes two
  whole branches; a committee that replays a subset of one branch onto the other can pass
  through intermediate states that breach an innocent member's line. The number of orderings is
  factorial and the function says nothing about them. *Mitigation:* none available in a pure
  function. Declared (ST1) — human attestation of the chosen ordering is the only control.
- **F3 — Divide-by-zero / semantic zero on a new cell.** `gross_recorded_cents == 0` makes the
  circulation ratio undefined. Returning `0` would read as "does not circulate", which is a
  different claim from "no data yet" — and the difference is exactly what a young honest cell
  is accused of. *Mitigation:* ratio is `None` when there is no volume; never `0` (ST5).
- **F4 — The metric becomes an admission threshold.** A number published for voluntary bilateral
  due diligence hardens into a pass/fail gate for federation: a blacklist rebuilt socially, with
  no blacklist in the code. *Mitigation:* C-h1.4 forbids any verdict-shaped output; the engine
  emits numbers and never a boolean. Declared (ST4) — the social dynamic is not codeable.
- **F5 — Deanonymisation by smallness.** In a 5-member cell an aggregate is a proxy for one
  member's behaviour; successive reports diffed over time attribute changes to join/leave
  events. *Mitigation:* concentration fields are suppressed below a caller-supplied minimum
  cell size; the suppression is visible in the output (ST2).
- **F6 — Ordering / rounding drift.** Basis-point integer arithmetic and remainder distribution
  must be exact and canonical, or two nodes disagree about the same chain. *Mitigation:*
  integer bp throughout, floor division, remainder never silently dropped; cycle decomposition
  is already canonical upstream (verified in `clearing_solver._find_cycle`: sorted nodes and
  neighbours under M3), so the cleared/settled split is stable — no new mitigation needed.

## Adversarial review findings (ST)

- **ST1 — Merge-ordering is undeclared.** Reporting on two whole branches says nothing about
  the N! ways a human may interleave them. → declared, not built (Signalled §2).
- **ST2 — Deanonymisation by smallness.** The claim "a cell-graph metric is not a person score"
  holds only above a minimum cell size; below it the aggregate *is* an individual signal, and
  the concentration field accelerates the inference. → `min_cell_size` is a required caller
  argument; below it, concentration fields are `None` and `suppressed: true` is emitted.
- **ST3 — A sybil ring inflates the circulation ratio.** A laundering front that fabricates a
  trading cycle among colluding entities produces healthy-looking circulation at near-zero cost,
  because no outside money moves. **The metric therefore discriminates a lazy pass-through front
  and NOT a diligent sybil ring.** This materially weakens the mechanism and is stated as such
  wherever the mechanism is described. → Signalled §3; the Sim campaign exists to measure the
  size of the gap rather than assert it away.
- **ST4 — Federation gate as a soft ban.** Whoever controls two committees can demand metrics a
  target cell cannot meet, denying federation without any ban existing. → C-h1.4, declared.
- **ST5 — Zero-volume semantics.** See F3.
- **ST6 — The per-replica offline ceiling was over-declared as impossible.** A replica genuinely
  cannot know what its twin accepted, so the *combined* limit is unenforceable locally — but a
  conservative *local* ceiling (this replica may commit at most N of a member's line while
  unsynced) IS locally enforceable, and the original design wrongly called the whole idea
  impossible. → the ceiling is offered as a caller-supplied parameter with no default; the
  engine enforces what the caller declares and declares what it cannot see.

## Out of scope (declared, not built)

- Choosing the canonical branch after a fork. It is a governance decision about real goods that
  already moved; automating it would be a one-way door over value inside the loop.
- Detecting fabricated obligations between colluding members (trade-based laundering). The
  engine records what parties declare; this is form, not content — inherited limit.
- Any suspicious-activity signal attached to a person. Forbidden by invariant 1/2, and it is
  precisely the machinery a hostile actor would want to capture.
