# Hardening r1 in the harness — partition, and what the circulation metric is blind to

Two campaigns, both driving the REAL B2B code. Neither reimplements ledger logic:
`partition.py` routes to two real adapters and asks the real `detect_divergence`;
`B2BCirculationTrackB` folds the trace and hands it to the real `circulation_report`.

## 1. Partition (`test_hardening_r1_partition.py`, 6 tests)

Two replicas of one cell share a hash-identical genesis, then diverge. The result the
harness exists to produce: **each replica enforces the credit line correctly against
what it can see, and the combination still breaches it** — 400 000 + 400 000 against a
500 000 line, with neither replica wrong about anything.

The per-replica offline ceiling shrinks the window and does not close it: a replica
cannot know what its twin accepted (ST6). Damage scales with the number of unsynced
replicas, not with the line — which is why "how many replicas may run unsynced" is a
governance parameter and not an implementation detail.

## 2. Circulation (`test_hardening_r1_circulation.py`, 8 tests)

Three populations, 8 firms, 40 ticks, seed 1, measured against the real code:

| population | ratio_bp | gross | cleared | cycles | reciprocal pairs |
|---|---:|---:|---:|---:|---:|
| `Circulator` — honest trade | 5675 | 11 100 000 | 6 300 000 | 42 | 12 |
| `PassThrough` — lazy front | **0** | 2 000 000 | 0 | 0 | 0 |
| `SybilRing` — diligent front | **7000** | 5 000 000 | 3 500 000 | 7 | 1 |

**The metric works on the lazy front and fails on the diligent one — and it fails
worse than the design review predicted.** ST3 said a sybil ring would evade the ratio.
It does better than evade it: it *beats* the honest cell, 7000 bp against 5675, because
a manufactured cycle is perfect and real trade is messy and leaves residue the solver
cannot cancel.

**Anyone using circulation ratio as a green light would rank the laundering ring above
the honest cell.** That sentence is the deliverable of this campaign.

A secondary observation, recorded as a lead and deliberately NOT promoted to a
detector: the ring trades on a thin graph (each member with exactly one counterparty),
so reciprocal and distinct pairs stay low while the ratio looks excellent. A ring that
fattens its graph defeats that too, at the cost of one more colluding member. No
threshold is derived, and none belongs in code (C-h1.4).

## Why these are Track B

Neither is an invariant violation, so neither is a Track-A oracle that halts a run.
They are distributional, measure-only and descriptive — the harness reports the number
and never renders a verdict on a cell or a member.
