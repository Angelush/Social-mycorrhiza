# Acceptance — hardening round 1 (Capa 4 tranches)

`C2C/tests/test_hardening_r1_tranches.py` (15 tests). Baseline floor: the pre-existing 293
stay green; this is purely additive.

| ID | Criterion | Test |
|---|---|---|
| AC-H6a | Absent `tranches` → result unchanged, no schedule key | `test_without_tranches_the_result_is_unchanged` |
| AC-H6b | Schedule splits the total and conserves it exactly | `test_schedule_splits_the_total_and_conserves_it_exactly` |
| **AC-H6c** | **Every tranche emitted `pending_ratification`; engine never releases (C-h1.11)** | `test_every_tranche_is_pending_ratification` |
| AC-H6d | Declared order preserved, `sequence` surfaced (C-h1.10) | `test_declared_order_is_preserved_and_surfaced_as_sequence` |
| AC-H6e | Remainder goes to the earliest milestones, deterministically | `test_remainder_goes_to_the_earliest_milestones` |
| AC-H6f | One tranche at 10000 bp reproduces the lump sum | `test_single_tranche_of_full_share_is_the_lump_sum` |
| **AC-H7a** | **Shares must sum to exactly 10000; no renormalising (C-h1.9)** | `test_shares_must_sum_to_exactly_10000` |
| AC-H7b | Tranches refused on a binary campaign (C-h1.8) | `test_tranches_are_refused_on_a_binary_campaign` |
| AC-H7c | Duplicate `tranche_id` refused | `test_duplicate_tranche_id_is_refused` |
| AC-H7d | `share_bp` strict positive int; bool and float refused | `test_share_bp_must_be_a_positive_strict_int` |
| AC-H7e | `tranche_id` non-empty str | `test_tranche_id_must_be_a_non_empty_str` |
| AC-H7f | Empty or non-list `tranches` refused | `test_empty_or_non_list_tranches_are_refused` |
| AC-H8a | A refunding campaign has no schedule | `test_a_refunding_campaign_has_no_schedule` |
| AC-H8b | The recursive forbidden-key scan still reaches inside a tranche | `test_tranches_do_not_smuggle_a_forbidden_key` |
| AC-H8c | Byte-deterministic for identical input | `test_schedule_is_byte_deterministic_for_identical_input` |

## Not covered by machine, by construction

- **Hostage inversion**: a committee withholding an honest supplier's next tranche to extract
  concessions. The mechanism protects funders and creates the mirror asymmetry; the remedy is
  the group's arbitration, and no test can assert a social outcome.
- **Out-of-order ratification**: the schedule makes sequence visible; it cannot prevent a
  committee ratifying the last tranche first. Visibility is the entire mechanism.
- **Execution quality**: nothing here observes whether the work was done or done well. Tranches
  bound the loss; a human inspects the milestone.
