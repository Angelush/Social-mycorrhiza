# Acceptance — hardening round 1 (B2B ledger)

All in `B2B/tests/test_hardening_r1.py` (20 tests). Baseline floor: the pre-existing
128 must stay green; these are additive.

| ID | Criterion | Test |
|---|---|---|
| AC-H1a | Identical chains report `identical`, no fork point | `test_identical_chains_report_identical` |
| AC-H1b | A strict prefix reports `fast_forward_*` in the right direction | `test_prefix_chain_is_fast_forward` |
| AC-H1c | A real fork reports the seq of first divergence and per-branch volume | `test_forked_chains_report_fork_point` |
| AC-H1d | Chains without a shared root are refused (E-h1.2) | `test_chains_of_different_cells_are_refused` |
| **AC-H2a** | **The same line spent on two replicas: neither branch breaches, the combination does, and the member is listed** | `test_combined_exposure_exceeds_the_line_across_a_partition` |
| AC-H2b | A combination that fits the line is not flagged | `test_within_line_combination_is_not_flagged` |
| AC-H2c | Without `credit_lines` the engine refuses to guess one | `test_without_credit_lines_the_engine_refuses_to_guess` |
| **AC-H2d** | **No verdict, no canonical branch, no `resolved` key (C-h1.6)** | `test_report_carries_no_verdict_and_no_canonical_branch` |
| AC-H3a | The offline ceiling rejects what the full line would allow | `test_offline_ceiling_rejects_what_the_full_line_would_allow` |
| AC-H3b | Absent ceiling is byte-identical to the previous behaviour | `test_offline_ceiling_absent_is_byte_identical_to_before` |
| AC-H3c | Ceiling must be a non-negative strict int (bool and float refused) | `test_offline_ceiling_must_be_a_non_negative_int` |
| AC-H3d | What fits under the ceiling is admitted | `test_offline_ceiling_admits_what_fits_under_it` |
| AC-H4a | A cleared 3-cycle reports ratio 10000 bp and 3 members in cycle | `test_a_cleared_cycle_circulates` |
| AC-H4b | A pass-through shape reports 0 bp and zero cycles | `test_a_pass_through_shape_does_not_circulate` |
| AC-H4c | Zero volume is `None`, never `0` (C-h1.3) | `test_zero_volume_is_none_not_zero` |
| AC-H4d | Reciprocal pairs counted once, not twice | `test_reciprocal_pairs_counts_both_directions_once` |
| **AC-H5a** | **Concentration suppressed below `min_cell_size`, visibly, with a reason (ST2)** | `test_concentration_is_suppressed_below_min_cell_size` |
| AC-H5b | Concentration emitted at or above the threshold, in basis points | `test_concentration_is_emitted_at_or_above_min_cell_size` |
| AC-H5c | `min_cell_size` is required and validated (N-h1.2) | `test_shape_report_requires_an_explicit_min_cell_size` |
| **AC-H5d** | **No member identifier at any depth and no verdict key (C-h1.4 / N-h1.1)** | `test_shape_report_emits_no_identifier_and_no_verdict` |

## Not covered by machine, by construction

- That a committee actually attests its chosen merge ordering (ST1). Factorial interleavings
  are outside a pure function; the acceptance is human.
- That a healthy circulation ratio means a clean cell. It does not (ST3), and no test can be
  written for a claim the design refuses to make.
