"""Hardening round 1, Capa 4: staged disbursement (H5).

A campaign that reaches threshold used to hand over one lump sum. It guaranteed the
money would be COLLECTED; it guaranteed nothing about EXECUTION, and nothing in the
codebase said so. Tranches bound what a dishonest supplier can take to one stage.

Spec: workflows/micorriza-politica/hardening-r1/spec.md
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

eng = _load("assurance_engine_h1", "src/assurance/assurance_engine.py")


def _campaign(**over):
    c = {
        "campaign_id": "planta-electrica-mercado",
        "cell_id": "mercado-municipal",
        "kind": "monetary",
        "threshold": 2,
        "expires_at": "2026-12-01T00:00:00Z",
        "pledges": [
            {"pledge_id": "p1", "participant_token": "t1", "amount_cents": 40_000},
            {"pledge_id": "p2", "participant_token": "t2", "amount_cents": 35_000},
            {"pledge_id": "p3", "participant_token": "t3", "amount_cents": 25_000},
        ],
    }
    c.update(over)
    return c


THIRDS = [{"tranche_id": "arranque", "share_bp": 3334},
          {"tranche_id": "avance", "share_bp": 3333},
          {"tranche_id": "entrega", "share_bp": 3333}]


# --- absent tranches: nothing changed ---------------------------------------

def test_without_tranches_the_result_is_unchanged():
    r = eng.resolve(_campaign())
    assert r["status"] == "fires"
    assert r["resolution"]["fires"] == {"total_pledged_cents": 100_000}
    assert "disbursement_schedule" not in r["resolution"]["fires"]


# --- the schedule -----------------------------------------------------------

def test_schedule_splits_the_total_and_conserves_it_exactly():
    r = eng.resolve(_campaign(tranches=THIRDS))
    sched = r["resolution"]["fires"]["disbursement_schedule"]
    assert [s["amount_cents"] for s in sched] == [33_340, 33_330, 33_330]
    assert sum(s["amount_cents"] for s in sched) == 100_000


def test_every_tranche_is_pending_ratification():
    """C-h1.11: the engine never releases a tranche."""
    r = eng.resolve(_campaign(tranches=THIRDS))
    sched = r["resolution"]["fires"]["disbursement_schedule"]
    assert {s["status"] for s in sched} == {"pending_ratification"}
    assert not any("released" in s or "paid" in s for s in sched)


def test_declared_order_is_preserved_and_surfaced_as_sequence():
    """C-h1.10: the order is the milestone order; sorting would destroy meaning."""
    r = eng.resolve(_campaign(tranches=THIRDS))
    sched = r["resolution"]["fires"]["disbursement_schedule"]
    assert [s["tranche_id"] for s in sched] == ["arranque", "avance", "entrega"]
    assert [s["sequence"] for s in sched] == [0, 1, 2]


def test_remainder_goes_to_the_earliest_milestones():
    """3 x 3333 bp of 100_001 leaves a remainder; earliest stages absorb it."""
    c = _campaign(tranches=THIRDS)
    c["pledges"][0]["amount_cents"] = 40_001
    r = eng.resolve(c)
    sched = r["resolution"]["fires"]["disbursement_schedule"]
    assert sum(s["amount_cents"] for s in sched) == 100_001
    assert sched[0]["amount_cents"] >= sched[-1]["amount_cents"]


def test_single_tranche_of_full_share_is_the_lump_sum():
    r = eng.resolve(_campaign(tranches=[{"tranche_id": "todo", "share_bp": 10000}]))
    sched = r["resolution"]["fires"]["disbursement_schedule"]
    assert len(sched) == 1
    assert sched[0]["amount_cents"] == 100_000


# --- reject, never repair ----------------------------------------------------

def test_shares_must_sum_to_exactly_10000():
    """C-h1.9: no renormalising a caller's stated split."""
    for bad in ([{"tranche_id": "a", "share_bp": 5000}],
                [{"tranche_id": "a", "share_bp": 3333},
                 {"tranche_id": "b", "share_bp": 3333},
                 {"tranche_id": "c", "share_bp": 3333}],
                [{"tranche_id": "a", "share_bp": 6000},
                 {"tranche_id": "b", "share_bp": 5000}]):
        with pytest.raises(ValueError, match="10000"):
            eng.resolve(_campaign(tranches=bad))


def test_tranches_are_refused_on_a_binary_campaign():
    """C-h1.8: a head count in an equality room has no money to stage."""
    c = _campaign(kind="binary", tranches=THIRDS)
    for p in c["pledges"]:
        p.pop("amount_cents")
    with pytest.raises(ValueError, match="monetary"):
        eng.resolve(c)


def test_duplicate_tranche_id_is_refused():
    with pytest.raises(ValueError, match="duplicate"):
        eng.resolve(_campaign(tranches=[{"tranche_id": "x", "share_bp": 5000},
                                        {"tranche_id": "x", "share_bp": 5000}]))


def test_share_bp_must_be_a_positive_strict_int():
    for bad in (0, -100, True, 5000.0, "5000"):
        with pytest.raises(ValueError):
            eng.resolve(_campaign(tranches=[{"tranche_id": "a", "share_bp": bad},
                                            {"tranche_id": "b", "share_bp": 5000}]))


def test_tranche_id_must_be_a_non_empty_str():
    for bad in ("", "   ", None, 7):
        with pytest.raises(ValueError):
            eng.resolve(_campaign(tranches=[{"tranche_id": bad, "share_bp": 10000}]))


def test_empty_or_non_list_tranches_are_refused():
    for bad in ([], {}, "arranque", 3):
        with pytest.raises(ValueError):
            eng.resolve(_campaign(tranches=bad))


# --- interaction with the rest of the engine --------------------------------

def test_a_refunding_campaign_has_no_schedule():
    """Nothing fired, so there is nothing to disburse."""
    r = eng.resolve(_campaign(threshold=99, tranches=THIRDS))
    assert r["status"] == "refunds"
    assert r["resolution"]["fires"] is None


def test_tranches_do_not_smuggle_a_forbidden_key():
    with pytest.raises(ValueError, match="forbidden"):
        eng.resolve(_campaign(tranches=[{"tranche_id": "a", "share_bp": 10000,
                                         "reputation": 5}]))


def test_schedule_is_byte_deterministic_for_identical_input():
    a = eng.resolve(_campaign(tranches=THIRDS))
    b = eng.resolve(_campaign(tranches=THIRDS))
    assert a == b
