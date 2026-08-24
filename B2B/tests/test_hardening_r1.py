"""Hardening round 1: partition divergence (H1/H2) + cell-graph circulation (H3/H4).

Spec: workflows/micorriza/hardening-r1/spec.md
Constraints: .../constraints.md      Failure model: .../failure-model.md
"""
import importlib.util
import sys
from pathlib import Path

import pytest

_BASE = Path(__file__).resolve().parent.parent
def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, _BASE / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m

led = _load("mutual_credit_ledger_h1", "src/ledger/mutual_credit_ledger.py")
sol = _load("clearing_solver_h1", "src/clearing/clearing_solver.py")

# turnover 100_000_000 x neg_line_bp 50 -> credit_min -500_000
PARAMS = {"neg_line_bp": 50, "pos_line_bp": 1000, "velocity_window_s": 86400,
          "velocity_max_cents": 50_000_000, "paused": False}
TURNOVER = 100_000_000
LINE = 500_000


def _cell(members="abc", cell_id="cell1", ts=1000):
    state, ev = led.create_cell(cell_id, dict(PARAMS), "ana", ts)
    events = [ev]
    for mid in members:
        state, ev = led.add_member(state, {"id": mid, "turnover_eur_cents": TURNOVER}, "ana", ts)
        events.append(ev)
    return state, events


def _trade(state, events, oid, debtor, creditor, cents, ts, **kw):
    state, ev = led.record_obligation(
        state, {"id": oid, "debtor": debtor, "creditor": creditor, "amount_cents": cents},
        ts, **kw)
    return state, events + [ev]


# --- AC-H1: divergence status ------------------------------------------------

def test_identical_chains_report_identical():
    _, events = _cell()
    r = led.detect_divergence(events, list(events))
    assert r["status"] == "identical"
    assert r["common_prefix_len"] == len(events)
    assert r["fork_point_seq"] is None
    assert r["over_line_members"] == []


def test_prefix_chain_is_fast_forward():
    state, events = _cell()
    short = list(events)
    state, events = _trade(state, events, "o1", "a", "b", 1000, 1010)
    assert led.detect_divergence(short, events)["status"] == "fast_forward_b"
    assert led.detect_divergence(events, short)["status"] == "fast_forward_a"


def test_forked_chains_report_fork_point():
    state, events = _cell()
    _, ea = _trade(state, list(events), "o-a", "a", "b", 1000, 1010)
    _, eb = _trade(state, list(events), "o-b", "a", "c", 2000, 1010)
    r = led.detect_divergence(ea, eb)
    assert r["status"] == "forked"
    assert r["common_prefix_len"] == len(events)
    assert r["fork_point_seq"] == len(events) + 1
    assert r["branch_a"]["obligations_recorded_cents"] == 1000
    assert r["branch_b"]["obligations_recorded_cents"] == 2000
    assert r["branch_a"]["event_kinds"] == {"obligation_recorded": 1}


def test_chains_of_different_cells_are_refused():
    _, ea = _cell(cell_id="cell1")
    _, eb = _cell(cell_id="cell2")
    with pytest.raises(ValueError):
        led.detect_divergence(ea, eb)


# --- AC-H2: the offline double-spend is what the report exists for -----------

def test_combined_exposure_exceeds_the_line_across_a_partition():
    """The same 500_000 line spent on BOTH replicas: neither branch breaches it,
    the combination does. This is the fraud window a blackout opens."""
    state, events = _cell()
    _, ea = _trade(state, list(events), "o-a", "a", "b", 400_000, 1010)
    _, eb = _trade(state, list(events), "o-b", "a", "c", 400_000, 1010)

    lines = {"a": {"credit_min_cents": -LINE, "credit_max_cents": 10_000_000}}
    r = led.detect_divergence(ea, eb, credit_lines=lines)
    assert r["over_line_members"] == ["a"]
    exp = r["combined_exposure"]["a"]
    assert exp["branch_a_cents"] == 400_000
    assert exp["branch_b_cents"] == 400_000
    assert exp["combined_cents"] == 800_000
    assert exp["over_line_by_cents"] == 300_000


def test_within_line_combination_is_not_flagged():
    state, events = _cell()
    _, ea = _trade(state, list(events), "o-a", "a", "b", 100_000, 1010)
    _, eb = _trade(state, list(events), "o-b", "a", "c", 100_000, 1010)
    lines = {"a": {"credit_min_cents": -LINE, "credit_max_cents": 10_000_000}}
    r = led.detect_divergence(ea, eb, credit_lines=lines)
    assert r["over_line_members"] == []
    assert r["combined_exposure"]["a"]["over_line_by_cents"] == 0


def test_without_credit_lines_the_engine_refuses_to_guess():
    state, events = _cell()
    _, ea = _trade(state, list(events), "o-a", "a", "b", 400_000, 1010)
    _, eb = _trade(state, list(events), "o-b", "a", "c", 400_000, 1010)
    r = led.detect_divergence(ea, eb)
    assert r["combined_exposure"] is None
    assert r["over_line_members"] == []


def test_report_carries_no_verdict_and_no_canonical_branch():
    """C-h1.6: choosing a branch is a one-way door over goods that already moved."""
    state, events = _cell()
    _, ea = _trade(state, list(events), "o-a", "a", "b", 1000, 1010)
    _, eb = _trade(state, list(events), "o-b", "a", "c", 2000, 1010)
    r = led.detect_divergence(ea, eb)
    forbidden = {"canonical_branch", "resolved", "recommendation", "verdict",
                 "healthy", "risk_level", "winner"}
    assert forbidden.isdisjoint(r.keys())


# --- AC-H3: the per-replica offline ceiling (H2) -----------------------------

def test_offline_ceiling_rejects_what_the_full_line_would_allow():
    state, _ = _cell()
    ob = {"id": "o1", "debtor": "a", "creditor": "b", "amount_cents": 300_000}
    with pytest.raises(ValueError):
        led.record_obligation(state, dict(ob), 1010, offline_ceiling_cents=200_000)
    # the same trade under the full line is accepted
    state2, _ = led.record_obligation(state, dict(ob), 1010)
    assert "o1" in state2["obligations"]


def test_offline_ceiling_absent_is_byte_identical_to_before():
    state, _ = _cell()
    ob = {"id": "o1", "debtor": "a", "creditor": "b", "amount_cents": 1000}
    _, e1 = led.record_obligation(state, dict(ob), 1010)
    _, e2 = led.record_obligation(state, dict(ob), 1010, offline_ceiling_cents=None)
    assert e1 == e2


def test_offline_ceiling_must_be_a_non_negative_int():
    state, _ = _cell()
    ob = {"id": "o1", "debtor": "a", "creditor": "b", "amount_cents": 100}
    for bad in (-1, 1.5, True, "100"):
        with pytest.raises(ValueError):
            led.record_obligation(state, dict(ob), 1010, offline_ceiling_cents=bad)


def test_offline_ceiling_admits_what_fits_under_it():
    state, _ = _cell()
    ob = {"id": "o1", "debtor": "a", "creditor": "b", "amount_cents": 150_000}
    state2, _ = led.record_obligation(state, dict(ob), 1010, offline_ceiling_cents=200_000)
    assert "o1" in state2["obligations"]


# --- AC-H4: circulation is the health metric and the front signature ---------

def test_a_cleared_cycle_circulates():
    state, events = _cell()
    state, events = _trade(state, events, "o1", "a", "b", 60_000, 1010)
    state, events = _trade(state, events, "o2", "b", "c", 60_000, 1020)
    state, events = _trade(state, events, "o3", "c", "a", 60_000, 1030)
    proposal = sol.clear(led.to_clearing_input(state))
    state, ev = led.apply_clearing(state, proposal, "ana", 1040)
    events.append(ev)

    r = led.circulation_report(events)
    assert r["gross_recorded_cents"] == 180_000
    assert r["cleared_by_cycle_cents"] == 180_000
    assert r["circulation_ratio_bp"] == 10000       # the whole thing netted out
    assert r["cycles_cancelled_total"] == 1
    assert r["members_ever_in_cycle"] == 3
    assert r["reciprocal_pairs"] == 0


def test_a_pass_through_shape_does_not_circulate():
    """Value in, value out, no cycle: the shape of a front — and of a cell that
    simply is not working. The metric does not distinguish those two (ST3)."""
    state, events = _cell(members="abcd")
    state, events = _trade(state, events, "o1", "a", "b", 50_000, 1010)
    state, events = _trade(state, events, "o2", "c", "d", 50_000, 1020)
    state, ev = led.settle_obligation(state, "o1", 50_000, 1030)
    events.append(ev)

    r = led.circulation_report(events)
    assert r["cleared_by_cycle_cents"] == 0
    assert r["circulation_ratio_bp"] == 0
    assert r["settled_directly_cents"] == 50_000
    assert r["cycles_cancelled_total"] == 0


def test_zero_volume_is_none_not_zero():
    """C-h1.3: 'no data yet' is not 'does not circulate'."""
    _, events = _cell()
    assert led.circulation_report(events)["circulation_ratio_bp"] is None


def test_reciprocal_pairs_counts_both_directions_once():
    state, events = _cell()
    state, events = _trade(state, events, "o1", "a", "b", 1000, 1010)
    state, events = _trade(state, events, "o2", "b", "a", 1000, 1020)
    r = led.circulation_report(events)
    assert r["distinct_pairs"] == 2
    assert r["reciprocal_pairs"] == 1


# --- AC-H5: shape report, suppression, and the absence of a verdict ----------

def test_concentration_is_suppressed_below_min_cell_size():
    """ST2: in a small cell an aggregate is a proxy for one member."""
    state, events = _cell(members="abc")
    state, events = _trade(state, events, "o1", "a", "b", 1000, 1010)
    r = led.cell_shape_report(events, min_cell_size=10)
    assert r["suppressed"] is True
    assert r["concentration"] is None
    assert "proxy" in r["suppressed_reason"]


def test_concentration_is_emitted_at_or_above_min_cell_size():
    state, events = _cell(members="abcdefgh")
    state, events = _trade(state, events, "o1", "a", "b", 75_000, 1010)
    state, events = _trade(state, events, "o2", "c", "d", 25_000, 1020)
    r = led.cell_shape_report(events, min_cell_size=8)
    assert r["suppressed"] is False
    assert r["concentration"]["top_pair_share_bp"] == 7500
    assert r["concentration"]["top_debtor_share_bp"] == 7500
    assert r["members"] == 8


def test_shape_report_requires_an_explicit_min_cell_size():
    """N-h1.2: no default; the caller declares the governance parameter."""
    _, events = _cell()
    with pytest.raises(TypeError):
        led.cell_shape_report(events)
    with pytest.raises(ValueError):
        led.cell_shape_report(events, min_cell_size=-1)


def test_shape_report_emits_no_identifier_and_no_verdict():
    """C-h1.4 + N-h1.1: numbers only; no member id at any depth, no grade."""
    members = "abcdefgh"
    state, events = _cell(members=members)
    state, events = _trade(state, events, "o1", "a", "b", 1000, 1010)
    r = led.cell_shape_report(events, min_cell_size=4)

    flat = repr(r)
    for m in members:
        assert f"'{m}'" not in flat, f"member id {m!r} leaked into the shape report"
    forbidden = {"healthy", "risk_level", "verdict", "grade", "score", "clean", "approved"}
    assert forbidden.isdisjoint(r.keys())
    assert forbidden.isdisjoint(r["circulation"].keys())
