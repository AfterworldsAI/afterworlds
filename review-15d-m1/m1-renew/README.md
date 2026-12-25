# #231 M1: Marilith Reactive, one Reaction on every turn of combat

This is a review packet for CRD Issue 15d. It grants no authority.

## Source

* `monsters-A-Z.md`:11143: *"Reactive. The marilith can take one Reaction on
  every turn of combat."*
* For this creature in combat, it replaces the general rule *"Once you take
  a Reaction, you can't take another one until the start of your next turn"*
  (Rules Glossary, Reaction).
* The Ready rule is in `rules-glossary.md`:1201-07 and 15b-43, read as follows:
  * an unfired Ready expires at the start of its holder's next turn;
  * taking a different Reaction stops the Ready firing that turn, but does not
    consume it.

## Authority

* Selected release is C27, projection `25e1654b-2db5-5d8a-b340-f0a060407f29`
  (`capability.CERTIFIED_RELEASE`).
* Execution reads only the schema-39 `CreatureReactionAllowanceFact` on the
  holder's certified template (`reactions.every_turn`). It requires exactly
  one such fact, a Traits entry, with `reactions_per_turn == 1`.
* Templates touched by an override are refused by certification.
* The template name (`hit_reactions.EVERY_TURN`) holds guards only.
* Controls remove the recorded fact, which is the C26 shape (Reactive kept
  in prose). With it removed, every old guard returns.

## Behaviour (typed Marilith)

| State | Result |
| --- | --- |
| Reaction unspent | Offered. The take records `taken_in_turn`. |
| Spent in the active turn | Passed over. A second take is refused, including firing a kept Ready. |
| Spent in an earlier recorded turn | Renewed: offered, and the take replaces the single record. |
| Spent, record names no turn (legacy, or taken between turns) | Guarded refusal before any die. Concealed reactors are not named. |
| Holding a Ready, takes a different Reaction in a turn | Ready kept. It can't fire that turn; it may fire later, until expiry. |
| Takes a Reaction on its own turn, then readies | Ready kept, under the same allowance. |
| Ready fires | An ordinary take: the Ready ends. |

**Ordinary combatants**
* A Reaction then a Ready on its own turn: `coordination.ready` refuses
  before any mutation ("could not fire before it ends").
* So an ordinary spent record beside a Ready can never be stored; the
  validator still forbids that state.

**Unchanged:** the Hydra's Reactive Heads, and ordinary creatures.

## Record and replay

The log keeps its existing forms; `ck_rpg_turn_edges_payload` forbids a
payload on `reaction` edges.

* **Renewal.** A plain `reaction` edge. A logged take on a spent subject can
  only have been a renewal, so replay infers it.
* **Kept Ready.** A second `ready` edge (payload `ReadiedAction`). Replay
  reads it as kept when the reactor's Reaction is spent in the active turn.
  The live path keeps it in that same case only, so the two agree.
* **Marker.** `ReactionSpent.every_turn` marks the record beside a kept
  Ready. It is omitted from the dump when False, so historical documents
  are byte-identical.
* **Stamp.** `ResolvedAdjudicationRecord.reactions_every_turn` is stamped in
  the resolve loop from the state each record resolved on. Delivery
  (`_commit_turn_edges`) reads the stamp; it does not re-read authority.

## Routes verified

**Opportunity Attack on the Sojourner's move (reachable now)**
* Renewal and kept Ready are both delivered end to end.
* The real adjudication pass stamps the record.

**Spent on its own turn, then ready**
* The only spend on the Marilith's own turn is a Parry, through the
  record's `reactions_taken`.
* Covered at coordination level; no such route was invented here.

**Parry by a typed Marilith**
* An unspent Marilith, or one spent on an earlier recorded turn, is asked.
* Delivery commits the take with `every_turn`. It renews the Reaction and
  keeps any Ready.

**Creature readied door (`close_door`)**
* Spent only by the resolve loop and delivery, through `record.reaction`.
* No duplicate spend is possible:
  * `reactions.decisions()` allows one take per reactor per move;
  * a later Turn reads the committed document;
  * a kept Ready can't fire in its spend turn.
* The `_ledger` preflight under-reports this spend. That predates this work
  and is harmless.

## R4: the Reaction rule a per-turn trigger rests on

R4 (`m1-c27-cert`) is a dependency check, separate from the Ready
mechanics.

**The gap**
* The Sojourner-move route (`spatial_turn` → `opportunity_triggers`, and
  `ready_triggers`) runs under no operation certificate.
* On C27, the typed allowance offers triggers that exist only because it
  replaces `glossary.reaction/reaction`: a renewed Reaction, a Ready kept
  past one, and a kept Ready firing on a later turn.
* An override of that rule went unchecked.
* The attack that follows is certified by `creature_attack`, but only after
  the trigger was offered.

**Reachable:** yes, on any Sojourner move past a typed Marilith whose
binding overrides the rule.

**Fix** (`reactions._per_turn_certified`, the first consuming read)
* Where a trigger would be appended only because of the allowance, run
  `certify(Operation.DECLINE_REACTION, index)`. Its pinned governing set is
  exactly `_REACTION_PROCEDURE`, including `glossary.reaction/reaction`. No
  new pin or set; `capability.py`, spatial and mapper code are unchanged.
* Applies to:
  * `opportunity_triggers`: `typed and (spent or holding a Ready)`;
  * `ready_triggers`: a spent (renewed) holder.
* A refusal is a `ReactorRefusal` of kind INCOMPATIBLE_CERTIFICATION. Its
  detail names no token, creature, trait, Reaction or Ready, so it can go to
  the player as is. `spatial_turn`'s hidden-token wrap keeps the kind.

**Not refused**
* The unspent Marilith's ordinary trigger.
* A holder the move never leaves the reach of.
* One spent this turn (passed over).
* An unspent Ready firing (ordinary 15b-43).

**Tests**
* `test_m1_reactive.py`:
  * `…opportunity_attack_refuses_under_a_changed_reaction_rule[renewed|kept]`;
  * `…ordinary_move_under_a_changed_reaction_rule_is_unchanged`;
  * `…renewed_ready_refuses_under_a_changed_reaction_rule`, with unspent and
    certified controls.
* `test_m1_reactive_turn.py::…unseen_reactor…[house_ruled_reaction]`: a
  delivered Turn that refuses before any commit and names nothing.

## Tests

* `tests/pipeline/rpg/test_m1_reactive.py`:
  * the record, renewal and same-turn refusal;
  * legacy refusal;
  * a kept Ready that fires once or expires;
  * a Ready after a spend (ordinary refuses, typed keeps);
  * stale replay;
  * the real-pass stamp;
  * the recorded fact on the Marilith's Traits;
  * C26-shape and unkeepable-shape controls;
  * the Hydra.
* `tests/pipeline/orchestrator/test_m1_reactive_turn.py`: delivered Turns:
  * the renewed Opportunity Attack;
  * a Ready kept past it (`reaction` + `ready` edges);
  * full-log replay;
  * legacy refusal, with a concealed reactor not named.
* `tests/services/dnd5e_state/test_coordination.py`: `_commit_turn_edges`
  delivery of renewal and kept Ready, a double take refusing, and replay.
* `tests/pipeline/rpg/test_m1_creature_provokers.py`: a GameMaster creature's
  route past the typed Marilith; the typed allowance alone provokes.

## Contract and limits

* The per-turn allowance is part of ADR-015b 15b-52, which amends 15b-42,
  15b-43 and 15b-48. It is proposed, under Owner review.
* Still held:
  * a record that names no turn;
  * Reactive known only by name (a C26-bound story);
  * the Hydra's Reactive Heads.
* Pre-existing: the preflight ledger does not count a creature's readied
  door. Delivery spends it once.
