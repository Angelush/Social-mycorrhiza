# Constraints — hardening round 1 (B2B ledger)

Each rule carries a because-clause, per house method.

## MUSTs
- **C-h1.1** Every new function is pure and additive; no existing signature changes — *because*
  the 128-test baseline is the regression floor of a value engine, and a rename crossing it buys
  nothing but risk.
- **C-h1.2** Integer basis points for every ratio, floor division, remainder never dropped
  silently — *because* float drift is inadmissible where the output informs decisions about money
  (M1), and two nodes must agree byte for byte.
- **C-h1.3** `circulation_ratio_bp` is `None` on zero volume, never `0` — *because* "no data yet"
  and "does not circulate" are different claims, and conflating them libels every young cell.
- **C-h1.4** No verdict-shaped output in any report: no boolean, no grade, no `healthy`, no
  `risk_level` — *because* a number published for voluntary bilateral due diligence hardens into
  a pass/fail admission gate the moment code emits a verdict, which is a blacklist rebuilt
  socially while the codebase truthfully contains no blacklist (ST4).
- **C-h1.5** `cell_shape_report` requires an explicit `min_cell_size` from the caller and
  suppresses concentration below it, visibly — *because* in a small cell an aggregate is a proxy
  for one member's behaviour, and successive reports diffed over time attribute changes to
  individual joins and leaves (ST2). Invisible suppression would be worse than none: the reader
  must know the field was withheld.
- **C-h1.6** `detect_divergence` emits no recommendation and no canonical branch — *because*
  choosing which branch stands is a one-way door over goods that already moved in the physical
  world, and one-way doors over value never open inside the loop (invariant 2).
- **C-h1.7** Every declared limit of these mechanisms appears in the module docstring, not only
  in this bundle — *because* the person who trusts the number reads the code, not the spec, and
  a limit documented where nobody looks is not documented.

## MUST-NOTs
- **N-h1.1** No suspicious-activity signal, flag, or score attached to a person, at any
  aggregation level — *because* it violates invariants 1 and 2 outright, and because that exact
  machinery is what a hostile state or a criminal group would most want to capture. The metric is
  safe only while it describes the cell's graph and never a member.
- **N-h1.2** No default value for `offline_ceiling_cents` or `min_cell_size` — *because* these are
  governance parameters of a cell, and a default silently becomes dogma. The engine forces the
  decision to exist; it does not make it.
- **N-h1.3** No claim, anywhere, that a healthy circulation ratio means a clean cell — *because* a
  sybil ring buys a healthy ratio cheaply (ST3), and overselling the metric is how a due-diligence
  aid becomes a laundering shield.
- **N-h1.4** No persistence, no I/O, no network in any new function — *because* pure functions are
  what leave no throne to capture (invariant 5).

## ESCALATION TRIGGERS (halt + human)
- **E-h1.1** `detect_divergence` finds `over_line_members` non-empty → committee decision, and the
  chosen merge ordering needs written human attestation (ST1: the report covers two whole
  branches, not the factorial interleavings of them).
- **E-h1.2** Two chains do not share a root → `ValueError`; they are not the same cell and no
  comparison is meaningful.
