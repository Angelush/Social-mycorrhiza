# Threat model — declared, not resolved

> Companion to the per-bundle failure models. Those cover what each component can get
> wrong. This one covers what the **whole system** cannot defend against, so that nobody
> discovers it later and concludes it was hidden.
>
> House posture, inherited: *flagged, not fake-resolved*. Anything without a mechanism is
> written here with its reason. A threat "handled" in prose is worse than one left open,
> because the prose stops people looking.

## First, the mechanical honesty

Mutual credit is a **poor laundering vehicle**, and that is structural rather than
aspirational:

- A balance is not transferable outside the network. It is an accounting entry among
  members, and the only way value crosses the boundary is a settlement rail the operators
  choose and control.
- **Clearing does not erase the trail.** Cancelling the cycle A→B→C→A changes *balances*;
  the obligation events stay in the append-only hash-chained log for good. A launderer
  using this leaves a permanent, tamper-evident, ordered record — the opposite of what
  laundering wants.
- Throughput is capped twice, by per-member credit lines and by velocity caps per window.
  Moving serious volume needs hundreds of members, and every one of them is a witness.

A rational launderer prefers a money transmitter, a shell importer, or a stablecoin
directly. This is slow, capped, and it remembers.

That argument is a reason not to panic. It is **not** a defence, and the rest of this
document is what it does not cover.

---

## T1 — A seized replica hands over the cell

**What it is.** The system is local-first by design: every node carries a replica. One
confiscated laptop, or one cooperative host, yields that cell's ledger *in clear text* —
balances plus commercial references, which together are a targeting map.

**What defends today.** Nothing cryptographic. The visibility scope is a contract with the
caller, not a guard: whoever can invoke the committee-scoped view sees everything. Cell
independence limits the blast radius to one cell.

**What does not.** There is no encryption at rest anywhere in this codebase, because the
engine is a set of pure functions that persist nothing — storage belongs to the deployment,
and so does this problem. Saying so is not passing the buck; it is naming where the fix has
to live.

**What would help.** Encryption at rest with keys held per member, not per cell; storing
the minimum retention window rather than full history on every node.

## T2 — A malicious build distributed under this name

**What it is.** The licence guarantees that improvements stay shareable. It does nothing to
stop someone shipping a trapped build, draining the people who trust it, and burning the
name for everyone. One "my cousin got robbed with that" ends adoption in a region, and it
cannot be answered technically after the fact.

**What defends today.** Nothing in the code.

**What would help, and it is mostly social.** Signed releases with published hashes and one
canonical place to verify them; and the entry rule that matters more than any signature:
**you join through a chamber or guild you already know, in person — never through a link,
never from someone who contacted you.** Plus the invariant that doubles as a fraud test:
this system never asks anyone for money to join. Anything called by this name that does is
not this.

## T3 — Criminal capture of a cell by violent extortion

**What it is, and why it is its own entry.** Political co-option (T5 below) tries to
*influence* a cell; this tries to *use* one. The instrument is not a favour or a budget
line, it is a threat against named people and their families — the ordinary condition of
commerce in places where this is most needed. A credit committee is a small, identifiable
group of locally prominent people. That is exactly the shape of an extortion target, and
saying "the committee can come under pressure" understates it.

**What defends today.** Per-cell membership is the load-bearing wall: obligations are
refused for anyone who is not a member of *that* cell, so a captured cell cannot inject
value into a neighbour. Each federation link is a separate decision by a separate
committee. There is no hub, so there is no single group whose capture takes the network.
Multi-signature reserves raise the cost of coercion from one person to several — they do
not lower it to zero.

**What does not.** Nothing protects the individuals on a committee. Nothing detects a cell
operating under duress; a coerced committee produces valid-looking decisions, and the
engine cannot tell a free ratification from a frightened one. Cell independence is
containment, not protection: it means someone else's cell survives, which is cold comfort
to the people in the captured one.

**What would help.** Committee rotation and geographic dispersion of signers; a documented
way for a cell to suspend itself without explaining why; keeping the roster of who holds
which key off any shared record. All governance, none of it code.

## T4 — Trade-based laundering (invented invoices)

Two colluding members record obligations for services never rendered. **The engine cannot
detect this and will not try**: it records what parties declare, and that is form, not
content. Bounded only by the credit line, which is why the line is small. See also the
measured result in T6's companion campaign: a colluding ring beats an honest cell on the
circulation metric.

## T5 — Political co-option, and contamination through federation

A cell can be captured politically — "the party saved the merchants". The firewall is that
capture does not travel: cells are independent, membership is per-cell, and federation is
bilateral and voluntary. Violence or pressure can take one committee; it cannot take N
committees at once, and each refusal is a wall. There is no defence *inside* a captured
cell, and none is claimed.

## T6 — Offline double-spend (partly mechanised, r1)

A prolonged outage lets the same credit line be committed on two replicas. Now detected
after the fact by `detect_divergence`, and bounded per replica by an optional offline
ceiling. See `B2B/workflows/micorriza/hardening-r1/`. **Detection is not prevention** — the
goods already moved — and the merge ordering a committee chooses is outside what any pure
function can speak to.

## T7 — A supplier who takes the money and builds badly (partly mechanised, r1)

Assurance campaigns can now stage disbursement in tranches, each pending human
ratification, so a dishonest supplier reaches only one stage. See
`C2C/workflows/micorriza-politica/hardening-r1/`. The mechanism bounds the loss; it does not
inspect the work, and it creates a mirror asymmetry — a committee can withhold an honest
supplier's next tranche — for which there is no dispute path in code.

## T8 — A dispute that nobody can end

There is no central authority by design, so a deadlocked committee, or a committee that is
itself a party, has no escalation path. Graduated sanctions and appeal to a guild arbiter
exist; inclusion proofs let a member prove a fact to an arbiter without handing over the
book. None of that resolves a stalemate.

**What would help.** Naming an external arbiter *when the cell is founded, before there is
a conflict*, and a deadline after which a case goes there automatically. The final backstop
is exit — which means some disputes end with someone leaving unsatisfied. That is the price
of having no Leviathan, and it is a real price.

## T9 — The gift room and harmful dependency

The communal room keeps no accounts and cannot keep them, and there is no blacklist, so a
community's only tools for a member whose dependency is being sustained by mutual aid are
conversation and consent. This is a **deliberate cost**: the mechanism that would let a
group exclude that person is the same mechanism that would let a group exclude a dissenter.

Partial structural relief: what circulates in that room is non-fungible — hours, care,
transport, food. It does not convert into a substance unless the gift itself is one. A
system with redeemable points would have the whole problem; this one has it damped.

## T10 — The AML tension, which is real and unresolvable here

Formal anti-money-laundering compliance normally means **reporting to state channels**. The
architecture forbids integration with state identity or reporting channels outright, because
that integration is the capture surface the whole design exists to avoid.

So the posture is: **compliance-ready, never compliance-dependent.** Every member can export
clean, complete records and meet whatever obligation applies to them. The system declares for
nobody and reports to nobody.

That is a deliberate choice with a real cost, and it is not a loophole to be closed later
without changing what this is. Stating it plainly is the whole mitigation.

---

## The line this project does not cross

Every threat above would look more "handled" with a suspicious-activity signal attached to
people. **That is forbidden, at every aggregation level.**

Not squeamishness: that machinery is precisely what a hostile state or a criminal group
would most want to capture, and building it would reconstruct social credit through the back
door with the best of intentions. The circulation metric of round 1 is admissible *only*
because it describes a cell's graph and never a member — and even there it is suppressed in
cells small enough for an aggregate to proxy one person.

If a future change makes any report say something about a *person*, it is not a feature of
this system, whatever it is called.
