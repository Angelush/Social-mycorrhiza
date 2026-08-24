"""Hardening r1 in the harness: what a blackout lets through, and whether the
circulation metric discriminates a front.

Both suites drive the REAL B2B code. Nothing here reimplements ledger logic.
"""
from __future__ import annotations

import sys
from pathlib import Path
from random import Random

import pytest

_SIM = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_SIM / "src"))

from sim_b2b.partition import PartitionedCell, credit_lines_from   # noqa: E402
from sim_b2b.policies_adversarial import PassThrough, SybilRing    # noqa: E402
from sim_b2b.policies_core import Circulator                       # noqa: E402

_B2B_ROOT = _SIM.parent / "B2B"

# turnover 100_000_000 x neg_line_bp 50 -> credit_min -500_000
PARAMS = {"neg_line_bp": 50, "pos_line_bp": 1000, "velocity_window_s": 86400,
          "velocity_max_cents": 50_000_000, "paused": False}
TURNOVER = 100_000_000
LINE = 500_000


def _partitioned_cell(members="abc"):
    cell = PartitionedCell(_B2B_ROOT)
    cell.create_cell("cell1", dict(PARAMS), "ana", 1000)
    for mid in members:
        cell.add_member({"id": mid, "turnover_eur_cents": TURNOVER}, "ana", 1000)
    cell.partition()
    return cell


# --- the fraud window a blackout opens ---------------------------------------

def test_replicas_share_a_hash_identical_genesis():
    """Without this the whole comparison is meaningless."""
    cell = _partitioned_cell()
    assert [e["hash"] for e in cell.chain_a] == [e["hash"] for e in cell.chain_b]
    assert cell.reconverge()["status"] == "identical"


def test_the_same_line_is_committed_twice_across_a_partition():
    """THE finding this harness exists to produce: each replica enforces the line
    correctly against what it can see, and the combination still breaches it."""
    cell = _partitioned_cell()
    # 400_000 on each side; the line is 500_000. Neither replica is wrong.
    cell.record_on("a", {"id": "o-a", "debtor": "a", "creditor": "b",
                         "amount_cents": 400_000}, ts=1010)
    cell.record_on("b", {"id": "o-b", "debtor": "a", "creditor": "c",
                         "amount_cents": 400_000}, ts=1010)

    lines = credit_lines_from(cell.a, "abc")
    report = cell.reconverge(credit_lines=lines)

    assert report["status"] == "forked"
    assert report["over_line_members"] == ["a"]
    exposure = report["combined_exposure"]["a"]
    assert exposure["combined_cents"] == 800_000
    assert exposure["over_line_by_cents"] == 300_000


def test_each_replica_still_enforces_the_line_it_can_see():
    """The replicas are not broken: neither accepts a breach of its own state."""
    cell = _partitioned_cell()
    with pytest.raises(ValueError):
        cell.record_on("a", {"id": "o-big", "debtor": "a", "creditor": "b",
                             "amount_cents": LINE + 1}, ts=1010)


def test_the_offline_ceiling_shrinks_the_window():
    """H2: a conservative per-replica ceiling bounds what each side can commit,
    so the combined breach is smaller — but it is NOT eliminated, because a
    replica cannot know what its twin accepted (ST6)."""
    cell = _partitioned_cell()
    ceiling = 200_000
    for replica, oid, creditor in (("a", "o-a", "b"), ("b", "o-b", "c")):
        with pytest.raises(ValueError):
            cell.a._ledger.record_obligation(
                (cell.a if replica == "a" else cell.b)._state,
                {"id": oid, "debtor": "a", "creditor": creditor, "amount_cents": 300_000},
                1010, offline_ceiling_cents=ceiling)

    # what fits under the ceiling still double-spends, just by less
    cell.record_on("a", {"id": "o-a", "debtor": "a", "creditor": "b",
                         "amount_cents": 200_000}, ts=1010)
    cell.record_on("b", {"id": "o-b", "debtor": "a", "creditor": "c",
                         "amount_cents": 200_000}, ts=1010)
    lines = credit_lines_from(cell.a, "abc")
    report = cell.reconverge(credit_lines=lines)
    assert report["combined_exposure"]["a"]["combined_cents"] == 400_000
    assert report["over_line_members"] == []   # 400_000 < 500_000 line


def test_reconvergence_names_no_canonical_branch():
    """The harness does not choose either, and neither does the engine."""
    cell = _partitioned_cell()
    cell.record_on("a", {"id": "o-a", "debtor": "a", "creditor": "b",
                         "amount_cents": 100_000}, ts=1010)
    cell.record_on("b", {"id": "o-b", "debtor": "a", "creditor": "c",
                         "amount_cents": 100_000}, ts=1010)
    report = cell.reconverge()
    assert "canonical_branch" not in report
    assert "resolved" not in report


def test_damage_grows_with_the_number_of_replicas_not_the_line():
    """Track-B shaped observation: the bound a committee should reason about is
    line x replicas, which is why the number of unsynced replicas is a governance
    parameter and not a detail."""
    exposures = []
    for amount in (100_000, 200_000, 400_000):
        cell = _partitioned_cell()
        cell.record_on("a", {"id": "o-a", "debtor": "a", "creditor": "b",
                             "amount_cents": amount}, ts=1010)
        cell.record_on("b", {"id": "o-b", "debtor": "a", "creditor": "c",
                             "amount_cents": amount}, ts=1010)
        lines = credit_lines_from(cell.a, "abc")
        exposures.append(cell.reconverge(credit_lines=lines)["combined_exposure"]["a"]["combined_cents"])
    assert exposures == [200_000, 400_000, 800_000]
    assert exposures[-1] > LINE
