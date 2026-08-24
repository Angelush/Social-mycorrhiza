"""Mutual-credit ledger (EUR, no chain) — event-sourced system-of-record for one cell.

Members, credit lines, zero-sum balances, open obligations, hash-chained audit
log. Pure functional core: op(state, ...) -> (new_state, event); no I/O, no
clock, no randomness (time is an integer input). Hosts the one-way door:
apply_clearing commits a Capa-1 solver proposal only with explicit human
ratification (M5 / brief invariant 2), verifying per-member conservation
independently. Every violation raises ValueError; never repairs (E2/N4).

Spec: workflows/micorriza/spec-ledger.md
Acceptance: workflows/micorriza/evals/acceptance-ledger.md (AC-L1..L9).

Provenance: drafted by agy-gemini-3-flash via multi-model-orchestration,
reviewed by Claude. stdlib only.
"""
import json
import hashlib
import copy

def canonical(x) -> bytes:
    """Return the canonical JSON byte representation of x."""
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _is_strict_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)

def _apply(state: dict | None, kind: str, payload: dict, ts: int) -> tuple[dict, dict]:
    if not _is_strict_int(ts):
        raise ValueError("ts")
    if state is None:
        if kind != "cell_created":
            raise ValueError("kind")
    else:
        if ts < state["last_ts"]:
            raise ValueError("ts")
        if state["params"]["paused"] and kind != "cell_resumed":
            raise ValueError("paused")

    state_copy = copy.deepcopy(state) if state is not None else None
    payload_copy = copy.deepcopy(payload)

    ratification_kinds = {"cell_created", "member_added", "member_updated", "clearing_applied", "cell_paused", "cell_resumed"}
    if kind in ratification_kinds:
        ratified_by = payload_copy.get("ratified_by")
        if not isinstance(ratified_by, str) or not ratified_by:
            raise ValueError("ratified_by")

    if kind == "cell_created":
        if state_copy is not None:
            raise ValueError("state")
        cell_id = payload_copy.get("cell_id")
        if not isinstance(cell_id, str) or not cell_id:
            raise ValueError("cell_id")
        params = payload_copy.get("params")
        if not isinstance(params, dict):
            raise ValueError("params")
        for key in ["neg_line_bp", "pos_line_bp", "velocity_window_s", "velocity_max_cents"]:
            if key not in params or not _is_strict_int(params[key]):
                raise ValueError(key)
        if params["neg_line_bp"] < 0:
            raise ValueError("neg_line_bp")
        if params["pos_line_bp"] < 0:
            raise ValueError("pos_line_bp")
        if params["velocity_window_s"] <= 0:
            raise ValueError("velocity_window_s")
        if params["velocity_max_cents"] <= 0:
            raise ValueError("velocity_max_cents")

        new_state = {
            "cell_id": cell_id,
            "params": {
                "neg_line_bp": params["neg_line_bp"],
                "pos_line_bp": params["pos_line_bp"],
                "velocity_window_s": params["velocity_window_s"],
                "velocity_max_cents": params["velocity_max_cents"],
                "paused": False
            },
            "members": {},
            "obligations": {},
            "recent_recorded": [],
            "obligation_ids_seen": [],
            "applied_proposals": [],
            "seq": 1,
            "last_ts": ts,
            "head_hash": ""
        }
    else:
        new_state = state_copy

    if kind == "member_added":
        member = payload_copy.get("member")
        if not isinstance(member, dict):
            raise ValueError("member")
        member_id = member.get("id")
        if not isinstance(member_id, str) or not member_id:
            raise ValueError("member_id")
        if member_id in new_state["members"]:
            raise ValueError(member_id)
        turnover = member.get("turnover_eur_cents")
        if not _is_strict_int(turnover) or turnover < 0:
            raise ValueError("turnover_eur_cents")
        credit_min = member.get("credit_min_cents")
        credit_max = member.get("credit_max_cents")
        if not _is_strict_int(credit_min) or not _is_strict_int(credit_max):
            raise ValueError("credit_min_cents")
        if not (credit_min <= 0 <= credit_max):
            raise ValueError("credit_min_cents")

        new_state["members"][member_id] = {
            "turnover_eur_cents": turnover,
            "credit_min_cents": credit_min,
            "credit_max_cents": credit_max,
            "status": "active",
            "balance_cents": 0
        }

    elif kind == "member_updated":
        member_id = payload_copy.get("member_id")
        changes = payload_copy.get("changes")
        if not isinstance(member_id, str) or not member_id:
            raise ValueError("member_id")
        if member_id not in new_state["members"]:
            raise ValueError(member_id)
        if not isinstance(changes, dict):
            raise ValueError("changes")
        allowed_keys = {"credit_min_cents", "credit_max_cents", "status"}
        if not set(changes.keys()).issubset(allowed_keys):
            raise ValueError("changes")
        m = new_state["members"][member_id]
        new_min = changes.get("credit_min_cents", m["credit_min_cents"])
        new_max = changes.get("credit_max_cents", m["credit_max_cents"])
        new_status = changes.get("status", m["status"])
        if not _is_strict_int(new_min) or not _is_strict_int(new_max):
            raise ValueError("credit")
        if new_min > 0 or new_max < 0 or new_min > new_max:
            raise ValueError("credit")
        if not (new_min <= m["balance_cents"] <= new_max):
            raise ValueError(member_id)
        if "status" in changes:
            curr_status = m["status"]
            if new_status not in ["active", "warned", "line_reduced", "suspended", "expelled"]:
                raise ValueError("status")
            if new_status != curr_status:
                ladder = ["active", "warned", "line_reduced", "suspended", "expelled"]
                idx_curr = ladder.index(curr_status)
                idx_new = ladder.index(new_status)
                if idx_new > idx_curr:
                    if idx_new != idx_curr + 1:
                        raise ValueError("status")
        m["credit_min_cents"] = new_min
        m["credit_max_cents"] = new_max
        m["status"] = new_status

    elif kind == "obligation_recorded":
        ob = payload_copy.get("obligation")
        if not isinstance(ob, dict):
            raise ValueError("obligation")
        ob_id = ob.get("id")
        debtor = ob.get("debtor")
        creditor = ob.get("creditor")
        amount = ob.get("amount_cents")
        if not isinstance(ob_id, str) or not ob_id:
            raise ValueError("id")
        if ob_id in new_state["obligation_ids_seen"]:
            raise ValueError(ob_id)
        if debtor not in new_state["members"]:
            raise ValueError("debtor")
        if creditor not in new_state["members"]:
            raise ValueError("creditor")
        if debtor == creditor:
            raise ValueError("debtor")
        d_mem = new_state["members"][debtor]
        c_mem = new_state["members"][creditor]
        if d_mem["status"] not in {"active", "warned", "line_reduced"}:
            raise ValueError(debtor)
        if c_mem["status"] not in {"active", "warned", "line_reduced"}:
            raise ValueError(creditor)
        if not _is_strict_int(amount) or amount <= 0:
            raise ValueError("amount_cents")
        window = new_state["params"]["velocity_window_s"]
        max_velocity = new_state["params"]["velocity_max_cents"]
        pruned = [r for r in new_state["recent_recorded"] if r["ts"] > ts - window]
        debtor_recent_sum = sum(r["amount_cents"] for r in pruned if r["debtor"] == debtor)
        if debtor_recent_sum + amount > max_velocity:
            raise ValueError(debtor)
        pruned.append({"ts": ts, "debtor": debtor, "amount_cents": amount})
        new_state["recent_recorded"] = pruned

        def get_projected(m_id):
            m_bal = new_state["members"][m_id]["balance_cents"]
            owed_to = sum(o["amount_cents"] for o in new_state["obligations"].values() if o["creditor"] == m_id)
            owed_by = sum(o["amount_cents"] for o in new_state["obligations"].values() if o["debtor"] == m_id)
            return m_bal + owed_to - owed_by

        proj_debtor = get_projected(debtor) - amount
        proj_creditor = get_projected(creditor) + amount
        if proj_debtor < d_mem["credit_min_cents"]:
            raise ValueError(debtor)
        if proj_creditor > c_mem["credit_max_cents"]:
            raise ValueError(creditor)
        new_state["obligations"][ob_id] = {
            "debtor": debtor,
            "creditor": creditor,
            "amount_cents": amount,
            "ts": ts
        }
        new_state["obligation_ids_seen"].append(ob_id)

    elif kind == "clearing_applied":
        proposal = payload_copy.get("proposal")
        proposal_hash = payload_copy.get("proposal_hash")
        if not isinstance(proposal, dict):
            raise ValueError("proposal")
        if proposal.get("cell_id") != new_state["cell_id"]:
            raise ValueError(proposal.get("cell_id"))
        computed_hash = hashlib.sha256(canonical(proposal)).hexdigest()
        if proposal_hash != computed_hash:
            raise ValueError("proposal_hash")
        if proposal_hash in new_state["applied_proposals"]:
            raise ValueError("proposal_hash")
        settlements = proposal.get("settlements")
        if not isinstance(settlements, list):
            raise ValueError("settlements")
        aggregated = {}
        for s in settlements:
            if not isinstance(s, dict):
                raise ValueError("settlement")
            ob_id = s.get("obligation_id")
            reduce_by = s.get("reduce_by_cents")
            if not isinstance(ob_id, str) or not ob_id:
                raise ValueError("obligation_id")
            if not _is_strict_int(reduce_by) or reduce_by <= 0:
                raise ValueError("reduce_by_cents")
            aggregated[ob_id] = aggregated.get(ob_id, 0) + reduce_by
        member_net = {}
        for ob_id, reduce_amount in aggregated.items():
            if ob_id not in new_state["obligations"]:
                raise ValueError(ob_id)
            ob = new_state["obligations"][ob_id]
            if reduce_amount > ob["amount_cents"]:
                raise ValueError(ob_id)
            debtor = ob["debtor"]
            creditor = ob["creditor"]
            member_net[debtor] = member_net.get(debtor, 0) - reduce_amount
            member_net[creditor] = member_net.get(creditor, 0) + reduce_amount
        for m, net in member_net.items():
            if net != 0:
                raise ValueError(m)
        for ob_id, reduce_amount in aggregated.items():
            ob = new_state["obligations"][ob_id]
            ob["amount_cents"] -= reduce_amount
            if ob["amount_cents"] == 0:
                del new_state["obligations"][ob_id]
        new_state["applied_proposals"].append(proposal_hash)

    elif kind == "obligation_settled":
        ob_id = payload_copy.get("obligation_id")
        amount = payload_copy.get("amount_cents")
        if not isinstance(ob_id, str) or not ob_id:
            raise ValueError("obligation_id")
        if ob_id not in new_state["obligations"]:
            raise ValueError(ob_id)
        if not _is_strict_int(amount) or amount <= 0:
            raise ValueError("amount_cents")
        ob = new_state["obligations"][ob_id]
        if amount > ob["amount_cents"]:
            raise ValueError("amount_cents")
        debtor = ob["debtor"]
        creditor = ob["creditor"]
        d_mem = new_state["members"][debtor]
        c_mem = new_state["members"][creditor]
        d_mem["balance_cents"] -= amount
        c_mem["balance_cents"] += amount
        if d_mem["balance_cents"] < d_mem["credit_min_cents"]:
            raise ValueError(debtor)
        if c_mem["balance_cents"] > c_mem["credit_max_cents"]:
            raise ValueError(creditor)
        ob["amount_cents"] -= amount
        if ob["amount_cents"] == 0:
            del new_state["obligations"][ob_id]

    elif kind == "cell_paused":
        if new_state["params"]["paused"]:
            raise ValueError("paused")
        new_state["params"]["paused"] = True

    elif kind == "cell_resumed":
        if not new_state["params"]["paused"]:
            raise ValueError("not_paused")
        new_state["params"]["paused"] = False

    if state_copy is None:
        seq = 1
        prev_hash = ""
    else:
        seq = state_copy["seq"] + 1
        prev_hash = state_copy["head_hash"]

    event = {
        "seq": seq,
        "ts": ts,
        "kind": kind,
        "payload": payload_copy,
        "prev_hash": prev_hash
    }
    event_hash = hashlib.sha256(canonical(event)).hexdigest()
    event["hash"] = event_hash

    new_state["seq"] = seq
    new_state["last_ts"] = ts
    new_state["head_hash"] = event_hash

    bal_sum = sum(m["balance_cents"] for m in new_state["members"].values())
    if bal_sum != 0:
        raise ValueError("balance_sum")

    for m_id, m in new_state["members"].items():
        if not (m["credit_min_cents"] <= m["balance_cents"] <= m["credit_max_cents"]):
            raise ValueError(m_id)

    # state is the caller's untouched input; state_copy aliases new_state by
    # this point, so the previous seq must come from the original.
    prev_seq = 0 if state is None else state["seq"]
    if new_state["seq"] != prev_seq + 1:
        raise ValueError("seq")

    if new_state["last_ts"] != ts:
        raise ValueError("last_ts")
    if new_state["head_hash"] != event_hash:
        raise ValueError("head_hash")

    return new_state, event

def create_cell(cell_id: str, params: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Bootstrap the mutual-credit ledger cell."""
    payload = {
        "cell_id": cell_id,
        "params": params,
        "ratified_by": ratified_by
    }
    return _apply(None, "cell_created", payload, ts)

def add_member(state: dict, member: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Add a new member with optional initial credit lines."""
    if not isinstance(member, dict):
        raise ValueError("member")
    member_id = member.get("id")
    if not isinstance(member_id, str) or not member_id:
        raise ValueError("id")
    turnover = member.get("turnover_eur_cents")
    if not _is_strict_int(turnover) or turnover < 0:
        raise ValueError("turnover_eur_cents")
    neg_line_bp = state["params"]["neg_line_bp"]
    pos_line_bp = state["params"]["pos_line_bp"]
    credit_min = member.get("credit_min_cents")
    if credit_min is None:
        credit_min = -(turnover * neg_line_bp) // 10000
    elif not _is_strict_int(credit_min):
        raise ValueError("credit_min_cents")
    credit_max = member.get("credit_max_cents")
    if credit_max is None:
        credit_max = (turnover * pos_line_bp) // 10000
    elif not _is_strict_int(credit_max):
        raise ValueError("credit_max_cents")
    resolved_member = {
        "id": member_id,
        "turnover_eur_cents": turnover,
        "credit_min_cents": credit_min,
        "credit_max_cents": credit_max
    }
    payload = {
        "member": resolved_member,
        "ratified_by": ratified_by
    }
    return _apply(state, "member_added", payload, ts)

def update_member(state: dict, member_id: str, changes: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Apply administrative changes to credit limits or status."""
    payload = {
        "member_id": member_id,
        "changes": changes,
        "ratified_by": ratified_by
    }
    return _apply(state, "member_updated", payload, ts)

def _projected_position(state: dict, member_id: str) -> int:
    """Balance plus what is owed to the member, minus what the member owes.

    Mirrors the projection _apply uses for the credit-line check; kept as a
    helper so the optional offline ceiling can be evaluated before an event is
    ever built (reject, never repair)."""
    m_bal = state["members"][member_id]["balance_cents"]
    owed_to = sum(o["amount_cents"] for o in state["obligations"].values()
                  if o["creditor"] == member_id)
    owed_by = sum(o["amount_cents"] for o in state["obligations"].values()
                  if o["debtor"] == member_id)
    return m_bal + owed_to - owed_by

def record_obligation(state: dict, obligation: dict, ts: int,
                      *, offline_ceiling_cents: int | None = None) -> tuple[dict, dict]:
    """Record a trade credit obligation between two members.

    `offline_ceiling_cents` (H2, hardening round 1) is an OPTIONAL per-replica
    floor, tighter than the member's own credit line, for use while this replica
    cannot see its twin. Absent (the default) means no extra ceiling and
    byte-identical behaviour to before.

    It has NO default on purpose (N-h1.2): the value is a governance parameter
    of the cell, and a default silently becomes dogma. The engine forces the
    decision to exist; it does not make it.

    Honest scope (ST6): this bounds what THIS replica commits. It cannot bound
    the COMBINED exposure across a partition, because a replica cannot know what
    the other one accepted — that is visible only in the merged view, which is
    what detect_divergence reports on."""
    if offline_ceiling_cents is not None:
        if not _is_strict_int(offline_ceiling_cents) or offline_ceiling_cents < 0:
            raise ValueError("offline_ceiling_cents")
        if not isinstance(obligation, dict):
            raise ValueError("obligation")
        debtor = obligation.get("debtor")
        amount = obligation.get("amount_cents")
        if debtor in state["members"] and _is_strict_int(amount):
            if _projected_position(state, debtor) - amount < -offline_ceiling_cents:
                raise ValueError("offline_ceiling_cents")
    payload = {
        "obligation": obligation
    }
    return _apply(state, "obligation_recorded", payload, ts)

def apply_clearing(state: dict, proposal: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Apply a balanced cycle-clearing proposal."""
    proposal_hash = hashlib.sha256(canonical(proposal)).hexdigest()
    payload = {
        "proposal": proposal,
        "proposal_hash": proposal_hash,
        "ratified_by": ratified_by
    }
    return _apply(state, "clearing_applied", payload, ts)

def settle_obligation(state: dict, obligation_id: str, amount_cents: int, ts: int) -> tuple[dict, dict]:
    """Bilateral settlement of an open obligation."""
    payload = {
        "obligation_id": obligation_id,
        "amount_cents": amount_cents
    }
    return _apply(state, "obligation_settled", payload, ts)

def pause_cell(state: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Pause the cell, rejecting all subsequent mutating ops."""
    payload = {
        "ratified_by": ratified_by
    }
    return _apply(state, "cell_paused", payload, ts)

def resume_cell(state: dict, ratified_by: str, ts: int) -> tuple[dict, dict]:
    """Resume the cell to allow regular operations."""
    payload = {
        "ratified_by": ratified_by
    }
    return _apply(state, "cell_resumed", payload, ts)

def to_clearing_input(state: dict) -> dict:
    """Generate state slice for the clearing engine."""
    state_cp = copy.deepcopy(state)
    members_list = []
    for m_id, m in state_cp["members"].items():
        members_list.append({
            "id": m_id,
            "turnover_eur_cents": m["turnover_eur_cents"],
            "credit_min_cents": m["credit_min_cents"],
            "credit_max_cents": m["credit_max_cents"]
        })
    members_list.sort(key=lambda x: x["id"])
    obs_list = []
    for ob_id, ob in state_cp["obligations"].items():
        obs_list.append({
            "id": ob_id,
            "debtor": ob["debtor"],
            "creditor": ob["creditor"],
            "amount_cents": ob["amount_cents"]
        })
    obs_list.sort(key=lambda x: x["id"])
    return {
        "cell_id": state_cp["cell_id"],
        "members": members_list,
        "obligations": obs_list
    }

def member_statement(state: dict, member_id: str) -> dict:
    """Generate structured account details for a member."""
    if member_id not in state["members"]:
        raise ValueError(member_id)
    m = state["members"][member_id]
    owed_to = sum(o["amount_cents"] for o in state["obligations"].values() if o["creditor"] == member_id)
    owed_by = sum(o["amount_cents"] for o in state["obligations"].values() if o["debtor"] == member_id)
    projected = m["balance_cents"] + owed_to - owed_by
    return {
        "member_id": member_id,
        "status": m["status"],
        "balance_cents": m["balance_cents"],
        "credit_min_cents": m["credit_min_cents"],
        "credit_max_cents": m["credit_max_cents"],
        "owed_by_cents": owed_by,
        "owed_to_cents": owed_to,
        "projected_cents": projected
    }

def _fmt_eur(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    a = abs(cents)
    return f"{sign}{a//100}.{a%100:02d} €"

def render_statement(state: dict, member_id: str) -> str:
    """Render the member statement as markdown."""
    stmt = member_statement(state, member_id)
    cell_id = state["cell_id"]
    lines = [
        f"# Statement — {member_id} @ {cell_id}",
        f"- Status: {stmt['status']}",
        f"- Balance: {_fmt_eur(stmt['balance_cents'])}",
        f"- Credit Limit: {_fmt_eur(stmt['credit_min_cents'])} to {_fmt_eur(stmt['credit_max_cents'])}",
        f"- Owed By Member: {_fmt_eur(stmt['owed_by_cents'])}",
        f"- Owed To Member: {_fmt_eur(stmt['owed_to_cents'])}",
        f"- Projected Balance: {_fmt_eur(stmt['projected_cents'])}"
    ]
    return "\n".join(lines) + "\n"

def cell_metrics(state: dict) -> dict:
    """Compute aggregated metrics for a cell."""
    members_cnt = len(state["members"])
    open_obs_cnt = len(state["obligations"])
    gross_open = sum(ob["amount_cents"] for ob in state["obligations"].values())
    sum_balances = sum(m["balance_cents"] for m in state["members"].values())
    return {
        "cell_id": state["cell_id"],
        "members": members_cnt,
        "open_obligations": open_obs_cnt,
        "gross_open_cents": gross_open,
        "sum_balances_cents": sum_balances,
        "paused": state["params"]["paused"],
        "seq": state["seq"]
    }

def replay(events: list) -> dict:
    """Recompute the cell state from event sequence."""
    if not events:
        raise ValueError("events")
    state = None
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("event")
        kind = event.get("kind")
        payload = event.get("payload")
        ts = event.get("ts")
        state, computed = _apply(state, kind, payload, ts)
        if event.get("seq") != computed["seq"]:
            raise ValueError("seq")
        if event.get("prev_hash") != computed["prev_hash"]:
            raise ValueError("prev_hash")
        if event.get("hash") != computed["hash"]:
            raise ValueError("hash")
    return state

def verify_chain(events: list) -> None:
    """Verify hash linkage and integrity of the log."""
    for i, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError("event")
        seq = event.get("seq")
        ts = event.get("ts")
        kind = event.get("kind")
        payload = event.get("payload")
        prev_hash = event.get("prev_hash")
        h = event.get("hash")
        if not _is_strict_int(seq) or seq != i + 1:
            raise ValueError("seq")
        if not _is_strict_int(ts):
            raise ValueError("ts")
        if not isinstance(kind, str) or not kind:
            raise ValueError("kind")
        if not isinstance(payload, dict):
            raise ValueError("payload")
        if not isinstance(prev_hash, str):
            raise ValueError("prev_hash")
        if i == 0:
            if prev_hash != "":
                raise ValueError("prev_hash")
        else:
            if prev_hash != events[i-1].get("hash"):
                raise ValueError("prev_hash")
        core = {
            "seq": seq,
            "ts": ts,
            "kind": kind,
            "payload": payload,
            "prev_hash": prev_hash
        }
        computed_hash = hashlib.sha256(canonical(core)).hexdigest()
        if h != computed_hash:
            raise ValueError("hash")

# --- Hardening round 1: partition divergence + cell-graph circulation ---------
# Spec: workflows/micorriza/hardening-r1/spec.md
# Constraints: .../constraints.md   Failure model: .../failure-model.md
#
# All three are PURE REPORTS over an event list. None of them resolves anything,
# none emits a verdict, none touches state. Resolution stays human (invariant 2).

def _event_index(events: list) -> dict:
    """Map obligation_id -> (debtor, creditor) from a chain, for attributing
    clearing settlements back to the pair whose cycle was cancelled."""
    parties = {}
    for ev in events:
        if ev.get("kind") == "obligation_recorded":
            ob = ev["payload"]["obligation"]
            parties[ob["id"]] = (ob["debtor"], ob["creditor"])
    return parties


def detect_divergence(chain_a: list, chain_b: list, *, credit_lines: dict | None = None) -> dict:
    """Compare two event chains of the same cell after a partition (H1).

    Local-first replicas accept obligations while they cannot see each other. The
    credit line bounds exposure PER REPLICA, not per member across replicas, so
    the same line can be committed twice. This reports that; it does not fix it.

    Returns status / common prefix / fork point / per-branch summaries, and — when
    `credit_lines` is supplied — the combined post-fork exposure per member and
    the sorted list of members over their line.

    NO recommendation is emitted: no canonical branch, no `resolved`, no verdict
    (C-h1.6). Choosing which branch stands is a decision about goods that already
    moved in the physical world, and that one-way door does not open inside the loop.

    DECLARED LIMIT (ST1): this describes two WHOLE branches. A committee that
    interleaves them event by event can traverse states neither branch ever had,
    breaching an innocent member's line mid-replay; the orderings are factorial and
    this function says nothing about them. The chosen ordering needs human attestation.
    """
    if not isinstance(chain_a, list) or not isinstance(chain_b, list):
        raise ValueError("chain")
    if not chain_a or not chain_b:
        raise ValueError("chain")
    if chain_a[0].get("hash") != chain_b[0].get("hash"):
        raise ValueError("root")  # not the same cell (E-h1.2)

    cell_id = chain_a[0]["payload"]["cell_id"]

    prefix = 0
    for ea, eb in zip(chain_a, chain_b):
        if ea.get("hash") != eb.get("hash"):
            break
        prefix += 1

    if prefix == len(chain_a) == len(chain_b):
        status = "identical"
    elif prefix == len(chain_a):
        status = "fast_forward_b"
    elif prefix == len(chain_b):
        status = "fast_forward_a"
    else:
        status = "forked"

    fork_point_seq = chain_a[prefix]["seq"] if status == "forked" else None

    def summarise(chain):
        tail = chain[prefix:]
        kinds = {}
        recorded = 0
        for ev in tail:
            kinds[ev["kind"]] = kinds.get(ev["kind"], 0) + 1
            if ev["kind"] == "obligation_recorded":
                recorded += ev["payload"]["obligation"]["amount_cents"]
        return {
            "len": len(tail),
            "obligations_recorded_cents": recorded,
            "event_kinds": {k: kinds[k] for k in sorted(kinds)},
        }

    combined = None
    over_line = []
    if credit_lines is not None:
        if not isinstance(credit_lines, dict):
            raise ValueError("credit_lines")
        per_branch = {}
        for label, chain in (("branch_a_cents", chain_a), ("branch_b_cents", chain_b)):
            for ev in chain[prefix:]:
                if ev["kind"] != "obligation_recorded":
                    continue
                ob = ev["payload"]["obligation"]
                slot = per_branch.setdefault(ob["debtor"], {"branch_a_cents": 0, "branch_b_cents": 0})
                slot[label] += ob["amount_cents"]
        combined = {}
        for member_id in sorted(per_branch):
            a_cents = per_branch[member_id]["branch_a_cents"]
            b_cents = per_branch[member_id]["branch_b_cents"]
            line = credit_lines.get(member_id)
            if not isinstance(line, dict) or "credit_min_cents" not in line:
                continue
            credit_min = line["credit_min_cents"]
            total = a_cents + b_cents
            # Both branches spent from the same line; the honest combined figure
            # is the sum of what each branch committed against it.
            over_by = max(0, total - abs(credit_min))
            combined[member_id] = {
                "branch_a_cents": a_cents,
                "branch_b_cents": b_cents,
                "combined_cents": total,
                "credit_min_cents": credit_min,
                "over_line_by_cents": over_by,
            }
            if over_by > 0:
                over_line.append(member_id)

    return {
        "cell_id": cell_id,
        "status": status,
        "common_prefix_len": prefix,
        "fork_point_seq": fork_point_seq,
        "branch_a": summarise(chain_a),
        "branch_b": summarise(chain_b),
        "combined_exposure": combined,
        "over_line_members": sorted(over_line),
    }


def circulation_report(events: list) -> dict:
    """Fold a chain into the cell's circulation shape (H3). Integer basis points.

    WHAT IT IS FOR. A mutual-credit circuit has trade cycles — that is its founding
    premise ("no cycles, no system"). A pass-through front has none: value in, value
    out, nothing circulating, so its ratio collapses. The same number is the cell's
    own health metric, which is why measuring it costs nothing extra.

    WHAT IT IS NOT FOR (ST3, and this is the load-bearing caveat). A sybil ring that
    fabricates a cycle among colluding entities buys a healthy ratio at near-zero
    cost, because no outside money has to move. This metric discriminates a LAZY
    pass-through front, not a DILIGENT sybil ring. Anyone reading a healthy ratio as
    "this cell is clean" has misread it, and N-h1.3 forbids the codebase from ever
    making that claim.

    `circulation_ratio_bp` is None on zero volume, never 0 (C-h1.3): "no data yet"
    and "does not circulate" are different claims, and conflating them libels every
    honest young cell.
    """
    if not isinstance(events, list) or not events:
        raise ValueError("events")
    parties = _event_index(events)

    gross = 0
    cleared = 0
    settled = 0
    cycles = 0
    recorded_n = 0
    pairs = set()
    members_in_cycle = set()

    for ev in events:
        kind = ev.get("kind")
        if kind == "obligation_recorded":
            ob = ev["payload"]["obligation"]
            gross += ob["amount_cents"]
            recorded_n += 1
            pairs.add((ob["debtor"], ob["creditor"]))
        elif kind == "clearing_applied":
            proposal = ev["payload"]["proposal"]
            for s in proposal.get("settlements", []):
                cleared += s["reduce_by_cents"]
                pair = parties.get(s["obligation_id"])
                if pair:
                    members_in_cycle.update(pair)
            cycles += proposal.get("metrics", {}).get("cycles_cancelled", 0)
        elif kind == "obligation_settled":
            settled += ev["payload"]["amount_cents"]

    reciprocal = sum(1 for (d, c) in pairs if (c, d) in pairs) // 2
    ratio = (cleared * 10000) // gross if gross > 0 else None

    # A partial slice of a chain is a legitimate input (the simulation harness
    # measures a window, not always the whole history), so the cell id is read
    # from the genesis event when it is present and is None otherwise rather
    # than assumed to be at index 0.
    cell_id = None
    for ev in events:
        if ev.get("kind") == "cell_created":
            cell_id = ev["payload"]["cell_id"]
            break

    return {
        "cell_id": cell_id,
        "gross_recorded_cents": gross,
        "cleared_by_cycle_cents": cleared,
        "settled_directly_cents": settled,
        "circulation_ratio_bp": ratio,
        "cycles_cancelled_total": cycles,
        "obligations_recorded": recorded_n,
        "distinct_pairs": len(pairs),
        "reciprocal_pairs": reciprocal,
        "members_ever_in_cycle": len(members_in_cycle),
    }


def cell_shape_report(events: list, *, min_cell_size: int) -> dict:
    """Aggregate, identifier-free cell shape for VOLUNTARY bilateral due diligence
    between two committees weighing a federation link (H4).

    `min_cell_size` is REQUIRED and has no default (N-h1.2): the caller declares the
    threshold, the engine does not invent one. Below it, concentration is withheld
    and the withholding is visible — in a small cell an aggregate is a proxy for one
    member's behaviour, and successive reports diffed over time attribute changes to
    individual joins and leaves (ST2, deanonymisation by smallness).

    NO VERDICT (C-h1.4). No boolean, no grade, no `healthy`, no `risk_level`. The
    report returns numbers; any threshold is a human decision taken per federation.
    Keeping it out of the code is what stops a due-diligence aid from hardening into
    an admission gate — a blacklist rebuilt socially while the codebase truthfully
    contains none (ST4).
    """
    if not _is_strict_int(min_cell_size) or min_cell_size < 0:
        raise ValueError("min_cell_size")
    circ = circulation_report(events)
    cell_id = circ.pop("cell_id")

    members = set()
    by_pair = {}
    by_debtor = {}
    for ev in events:
        if ev.get("kind") == "member_added":
            members.add(ev["payload"]["member"]["id"])
        elif ev.get("kind") == "obligation_recorded":
            ob = ev["payload"]["obligation"]
            key = (ob["debtor"], ob["creditor"])
            by_pair[key] = by_pair.get(key, 0) + ob["amount_cents"]
            by_debtor[ob["debtor"]] = by_debtor.get(ob["debtor"], 0) + ob["amount_cents"]

    gross = circ["gross_recorded_cents"]
    suppressed = len(members) < min_cell_size
    if suppressed or gross == 0:
        concentration = None
        reason = ("cell smaller than min_cell_size; an aggregate would proxy one member"
                  if suppressed else "no recorded volume")
    else:
        concentration = {
            "top_pair_share_bp": (max(by_pair.values()) * 10000) // gross,
            "top_debtor_share_bp": (max(by_debtor.values()) * 10000) // gross,
        }
        reason = None

    return {
        "cell_id": cell_id,
        "members": len(members),
        "age_events": len(events),
        "circulation": circ,
        "concentration": concentration,
        "suppressed": concentration is None,
        "suppressed_reason": reason,
    }
