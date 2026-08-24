# Constraints — hardening round 1 (Capa 4)

- **C-h1.8** `tranches` is refused on a binary campaign — *because* a binary campaign is a head
  count in an equality/gift room with no stake, and a disbursement schedule is a market
  instrument; letting one in breaches the membrane for the same reason a sponsor bonus does
  (invariant 1).
- **C-h1.9** `share_bp` must sum to exactly 10000, never renormalised — *because* reject-never-
  repair is the house posture, and silently rescaling a caller's stated split changes who gets
  paid what without anyone deciding it.
- **C-h1.10** Declared list order is preserved and surfaced as `sequence` — *because* the order
  is the milestone order; sorting it would destroy caller meaning, and an invisible sequence lets
  a committee ratify the final tranche first without that being apparent to anyone reading the
  schedule.
- **C-h1.11** Every emitted tranche is `pending_ratification`; the engine never releases one —
  *because* moving money is the one-way door, and it never opens inside the loop (invariant 2).
- **C-h1.12** Tranche conservation violations raise `AssuranceInvariantError`, not `ValueError` —
  *because* a caller validating input with `except ValueError` must not be able to swallow an
  engine-is-broken signal (N7/E3, inherited).
- **N-h1.5** No default tranche schedule — *because* how many stages a work is worth is a
  governance decision of the group funding it, and a default becomes dogma.
