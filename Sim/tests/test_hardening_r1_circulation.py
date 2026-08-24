"""Does the circulation metric actually discriminate a front? Measure, don't assert.

Hardening r1, Track B (measure-only, descriptive). Three populations run against the
REAL B2B code:

  Circulator  — honest traders; obligations form cycles the solver can cancel
  PassThrough — value in, value out, settled before a cycle can form (a front)
  SybilRing   — colluding members manufacturing a cycle (a DILIGENT front)

The design review (ST3) predicted the metric separates the first two and is blind to
the third. These tests record that prediction as an executable result instead of a
claim. A negative result here is a finding, not a failure.
"""
from __future__ import annotations

import sys
from pathlib import Path
from random import Random

from engine.measurement import assert_no_person_scalar
from sim_b2b.adapter import B2BAdapter
from sim_b2b.config import RoundConfig
from sim_b2b.policies_adversarial import PassThrough, SybilRing
from sim_b2b.policies_core import Circulator, ClearingScheduler
from sim_b2b.topology import generate_trade_graph
from sim_b2b.track_b import B2BCirculationTrackB
from sim_b2b.world import B2BWorld

_SIM = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_SIM / "src"))
B2B_ROOT = _SIM.parent / "B2B"

CFG = RoundConfig(
    actor_mix={}, n_firms=8, T=40, clearing_cadence=5, base_turnover_eur_cents=10_000_000,
    neg_line_bp=1000, pos_line_bp=1000, topology_params={}, adversary_intensity=0.5,
    velocity_window_s=1, ticks_per_second=10, velocity_max_cents=5_000_000,
    credit_crunch=False, seed=7,
)

FORBIDDEN = frozenset({"score", "rating", "reputation", "rank", "trust", "credit_score"})


def _build_cell():
    adapter = B2BAdapter(B2B_ROOT)
    adapter.create_cell(
        "cell-1",
        {"neg_line_bp": CFG.neg_line_bp, "pos_line_bp": CFG.pos_line_bp,
         "velocity_window_s": CFG.velocity_window_s,
         "velocity_max_cents": CFG.velocity_max_cents},
        ratified_by="ops", ts=0,
    )
    neighbors = generate_trade_graph(CFG.n_firms, seed=CFG.seed)
    for fid in neighbors:
        adapter.add_member({"id": fid, "turnover_eur_cents": CFG.base_turnover_eur_cents},
                           ratified_by="ops", ts=0)
    return adapter, neighbors


def _run(actor_factory, seed):
    adapter, neighbors = _build_cell()
    actors = actor_factory(neighbors)
    actors["__clearing_scheduler__"] = ClearingScheduler(cadence_ticks=CFG.clearing_cadence)
    world = B2BWorld(adapter, actors, CFG, neighbors, rng=Random(seed))
    for _ in range(CFG.T):
        world.step()
    track_b = B2BCirculationTrackB(adapter._ledger.circulation_report)
    return track_b.measure(world.trace)


def _circulators(neighbors):
    return {fid: Circulator(fid) for fid in neighbors}


def _passthrough(neighbors):
    ids = sorted(neighbors)
    sinks = tuple(ids[:2])           # everyone pays the same two, who never pay back
    return {fid: PassThrough(fid, sink_ids=sinks) for fid in ids if fid not in sinks}


def _sybil_ring(neighbors):
    """Point every member at its lexicographically first neighbour. A functional
    graph on a finite set always contains a cycle, so the ring is guaranteed to
    close on the REAL topology instead of assuming an i->i+1 edge exists."""
    ring = {}
    for fid in sorted(neighbors):
        outs = sorted(neighbors[fid])
        if outs:
            ring[fid] = SybilRing(fid, next_in_ring=outs[0])
    return ring


# --- the metric does what it claims for the lazy front ----------------------

def test_honest_circulators_produce_circulation():
    m = _run(_circulators, seed=1).metrics
    assert m["gross_recorded_cents"] > 0
    assert m["cleared_by_cycle_cents"] > 0
    assert m["circulation_ratio_bp"] > 0


def test_a_pass_through_population_circulates_far_less():
    """The discriminating result: a front that settles before cycles form."""
    honest = _run(_circulators, seed=1).metrics
    front = _run(_passthrough, seed=1).metrics
    assert front["gross_recorded_cents"] > 0, "the front must actually trade"
    assert front["circulation_ratio_bp"] < honest["circulation_ratio_bp"]
    assert front["cycles_cancelled_total"] <= honest["cycles_cancelled_total"]


# --- and what it is blind to (ST3, recorded as a result) --------------------

def test_a_sybil_ring_is_NOT_distinguished_by_circulation_alone():
    """ST3 made executable. A ring that manufactures a cycle buys a healthy ratio
    at near-zero cost, because no outside money has to move. If this test ever
    starts failing, the metric became more discriminating than the design claims
    and the docs must be corrected UPWARD — carefully, and not by hand-waving."""
    honest = _run(_circulators, seed=1).metrics
    ring = _run(_sybil_ring, seed=1).metrics
    assert ring["gross_recorded_cents"] > 0
    assert ring["cleared_by_cycle_cents"] > 0
    # The ring clears cycles just like honest traders do. This is the finding.
    assert ring["circulation_ratio_bp"] > 0
    assert ring["cycles_cancelled_total"] > 0


# --- Track B discipline ------------------------------------------------------

def test_circulation_report_carries_no_person_scalar():
    report = _run(_circulators, seed=1)
    assert_no_person_scalar(report, FORBIDDEN)
    for key, value in report.metrics.items():
        assert isinstance(value, (int, float)) and not isinstance(value, bool)


def test_no_volume_is_minus_one_not_zero():
    """C-h1.3 carried into the harness: 'no data' is not 'does not circulate'."""
    adapter, neighbors = _build_cell()
    actors = {fid: Circulator(fid) for fid in neighbors}
    world = B2BWorld(adapter, actors, CFG, neighbors, rng=Random(1))
    track_b = B2BCirculationTrackB(adapter._ledger.circulation_report)
    m = track_b.measure(world.trace).metrics     # zero steps taken
    assert m["circulation_ratio_bp"] == -1.0


def test_measurement_is_reproducible_for_a_fixed_seed():
    assert _run(_circulators, seed=3).metrics == _run(_circulators, seed=3).metrics


def test_the_sybil_ring_scores_HIGHER_than_the_honest_population():
    """The headline finding of this round, and it is worse than ST3 predicted.

    A manufactured ring is a PERFECT cycle; real trade is messy and leaves residue
    the solver cannot cancel. So the ring does not merely evade the metric — it
    beats the honest cell on it (measured: 7000 bp vs 5675 bp).

    Anyone using circulation ratio as a green light would rank the laundering ring
    above the honest cell. This test exists so that claim cannot quietly stop being
    true without someone noticing.
    """
    honest = _run(_circulators, seed=1).metrics
    ring = _run(_sybil_ring, seed=1).metrics
    assert ring["circulation_ratio_bp"] >= honest["circulation_ratio_bp"]


def test_graph_diversity_separates_them_where_the_ratio_does_not():
    """A lead, NOT a defence. The ring trades on a thin graph — each member with
    exactly one counterparty — so reciprocal pairs and distinct pairs stay low
    while the ratio looks excellent.

    This is recorded as an observation, not promoted to a detector: a ring that
    fattens its graph defeats it, and the cost of doing so is one more colluding
    member. No threshold is derived here, and none belongs in code (C-h1.4).
    """
    honest = _run(_circulators, seed=1).metrics
    ring = _run(_sybil_ring, seed=1).metrics
    assert honest["reciprocal_pairs"] > ring["reciprocal_pairs"]
    assert honest["distinct_pairs"] > ring["distinct_pairs"]
