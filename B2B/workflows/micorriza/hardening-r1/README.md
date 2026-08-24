# Hardening round 1 — B2B ledger

Sub-bundle for two additive mechanisms: partition divergence detection and cell-graph
circulation reporting. Read order: `failure-model.md` → `spec.md` → `constraints.md` →
`evals/acceptance.md`.

## Why this round exists

Two risks were raised against the deployed design and neither had a mechanism:

1. **Prolonged outage + stale replica = a fraud window.** The credit line bounds damage per
   replica, not per member across replicas. A partition lets the same line be spent twice.
2. **A cell that is not a trading circuit.** Value in, value out, nothing circulating — the
   shape of a pass-through front, and also the shape of a cell that simply is not working.

## Provenance

Design drafted by Claude (Opus 5), then sent for adversarial review to an independent reviewer
(`agy-claude-opus-4-6`, free lane, `review` kind) **before any code was written**. Six findings
were accepted and changed the design; they are recorded as ST1–ST6 in `failure-model.md`. Two of
them corrected claims the original design made and could not support:

- the circulation metric was claimed to be safe as a cell-graph property; it is safe **only above
  a minimum cell size** (ST2), and it does not catch a sybil ring (ST3);
- the per-replica offline ceiling was declared impossible; only the *combined* limit is
  impossible, the local one is enforceable and is now offered (ST6).

One reviewer finding was checked and rejected: cycle-decomposition order was said to make the
cleared/settled split non-deterministic. It does not — `clearing_solver._find_cycle` already sorts
nodes and neighbours under M3, so the decomposition is fixed.
