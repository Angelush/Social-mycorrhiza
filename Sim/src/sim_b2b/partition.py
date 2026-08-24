"""Partition harness: two replicas of one cell, and what a blackout lets through.

Hardening r1. A cell runs local-first; prolonged power and connectivity outages are
the normal case in the deployment this was written for, not the exception. While two
replicas cannot see each other, each enforces the member's credit line against its
own state — so the SAME line can be committed twice, once per replica, and neither
replica is wrong about anything it can see.

This module is DRIVER CODE ONLY. It routes calls to two real `B2BAdapter`s and then
asks the real `detect_divergence` what happened. It contains no ledger logic, no
limit arithmetic and no second copy of the mechanism — the same discipline the rest
of the harness holds to (`adapter.py`: "never a second copy of the mechanism").
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from .adapter import B2BAdapter


class PartitionedCell:
    """Two replicas of one cell that share a genesis and then diverge.

    Genesis (cell creation + member roster) is applied to both replicas with
    identical timestamps, so their chains are byte-identical — and therefore
    hash-identical — up to the fork point. After `partition()`, trades routed to
    replica A are invisible to replica B and vice versa, which is the whole point.
    """

    def __init__(self, b2b_root: str | Path) -> None:
        self.a = B2BAdapter(b2b_root)
        self.b = B2BAdapter(b2b_root)
        self._events_a: list[dict] = []
        self._events_b: list[dict] = []
        self._partitioned = False
        # The real detect_divergence, loaded from the same ledger module the
        # adapters wrap. Not reimplemented here.
        self._detect = self.a._ledger.detect_divergence

    # --- genesis: applied to BOTH replicas ---------------------------------

    def create_cell(self, cell_id: str, params: dict, ratified_by: str, ts: int) -> None:
        self._events_a.append(self.a.create_cell(cell_id, params, ratified_by, ts))
        self._events_b.append(self.b.create_cell(cell_id, params, ratified_by, ts))

    def add_member(self, member: dict, ratified_by: str, ts: int) -> None:
        self._events_a.append(self.a.add_member(member, ratified_by, ts))
        self._events_b.append(self.b.add_member(member, ratified_by, ts))

    def partition(self) -> None:
        """From here on, the replicas cannot see each other."""
        self._partitioned = True

    # --- divergent operation ------------------------------------------------

    def record_on(self, replica: str, obligation: dict, ts: int) -> dict:
        """Record an obligation on one replica only. Raises whatever the real
        ledger raises — rejections are data, not something to swallow."""
        if replica not in ("a", "b"):
            raise ValueError("replica must be 'a' or 'b'")
        adapter = self.a if replica == "a" else self.b
        events = self._events_a if replica == "a" else self._events_b
        event = adapter.record_obligation(obligation, ts=ts)
        events.append(event)
        return event

    # --- reconvergence ------------------------------------------------------

    @property
    def chain_a(self) -> list[dict]:
        return list(self._events_a)

    @property
    def chain_b(self) -> list[dict]:
        return list(self._events_b)

    def reconverge(self, credit_lines: dict | None = None) -> dict:
        """Ask the REAL detect_divergence what the partition produced.

        Returns its report verbatim. This harness deliberately does not choose a
        canonical branch, and neither does the engine: goods already moved in the
        physical world, and that decision is the committee's."""
        return self._detect(self._events_a, self._events_b, credit_lines=credit_lines)


def credit_lines_from(adapter: B2BAdapter, member_ids: Sequence[str]) -> dict:
    """Read the real per-member lines off a replica, for feeding reconverge()."""
    out = {}
    for mid in member_ids:
        st = adapter.member_statement(mid)
        out[mid] = {"credit_min_cents": st["credit_min_cents"],
                    "credit_max_cents": st["credit_max_cents"]}
    return out
