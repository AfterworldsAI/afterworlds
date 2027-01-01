# Owner decision A: Grappled attack Disadvantage with several grapples

CRD Issue 15d (#231), M2 P1-04. Recorded 30 December 2026.

## Decision (paraphrase)

A paraphrase, not the Owner's literal words; the Owner's comment is
<https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-8220927883>.

Each active grapple independently imposes Disadvantage on attacks against anyone other
than its own grappler. With two different grapplers, attacks against either have
Disadvantage only once.

## Source it settles

- `rules-glossary.md:830`, Grappled › Attacks Affected: *"You have Disadvantage on attack
  rolls against any target other than the grappler."*
- `rules-glossary.md:495`: *"A condition doesn't stack with itself; a recipient either has
  a condition or doesn't."*

With two grapplers, "the grappler" is ambiguous. The decision reads it per grapple.

## Reading, as executed

For a Grappled attacker, each recorded Grappled instance (one active grapple, its
`referent` the grappler) is judged on its own. An instance imposes Disadvantage when the
attack's target is not that instance's grappler. The attack has Disadvantage if any
instance imposes it. Disadvantage is one state, so it applies, and is recorded, once.

| Grapples on the attacker | Target | Result |
|---|---|---|
| A | A | none |
| A | C (unrelated) | Disadvantage |
| A and B | A | Disadvantage (B's grapple) |
| A and B | B | Disadvantage (A's grapple) |
| A and B | C | Disadvantage, once |
| A twice (same source) | A | none |
| A twice (same source) | C | Disadvantage, once |
| A and B, B released | A | none |
| A grapples B, B grapples A | each other | none for either |

Advantage from any source cancels it as usual (a plain d20).

## Authority boundary

- Executed only where the release types the qualifier. The C28 preview's `fact_qualifiers`
  types it as `applies_when {kind: target_role, target_role: condition_source,
  negated: true}` on `glossary.grappled/attacks_affected`.
- Recorded C27 types no qualifier, so every Grappled attack still refuses there. There is
  no fallback.
- Typing the qualifier changes a governing component. Executing it in production waits on
  C28 recording and recertification, which belong to the manifest/version owner.
- The preview keeps both components `handling: mixed`. Their only prose is the qualifier
  clause, which `fact_qualifiers` types (830: "against any target other than the
  grappler"; 820: "while the source of fear is within line of sight"). The consumers
  therefore run a fact carrying one of these two executed qualifiers ahead of the
  mixed-handling refusal. Every other fact on a mixed component still refuses. If C28
  records these components as `structured`, the rule is unchanged. If any other prose
  remains on them, this reading must be revisited before recording.

## The target's own choice (sources, not an Owner decision)

- `rules-glossary.md:1499` (Grapple) and `:1501` (Shove): the target "chooses which"
  save, Strength or Dexterity. For the Sojourner's own character the engine asks the
  Sojourner through the turn's decision pause before the die, and the resumed turn
  replays that one answer; a choice stated for the hero is refused (no override). For a
  companion or a creature the GameMaster states it; a missing one is refused. A Shove's
  outcome (push or Prone) is the attacker's choice.
- Sibling, same terms: escaping a grapple (`:842`) is a Strength (Athletics) or Dexterity
  (Acrobatics) check of the escapee's choice (`escape_grapple`).
- Noted, not handled here: the water-fall check (`:802`, the falls lane) and the Rope of
  Entanglement (`magic-items.md:4002`, out of scope).

## Several grapples, forced movement and range (engineering readings, not Owner decisions)

- One Grapple per Hand (`:840`), typed on the C28 preview as three `grapple_rule` facts:
  each free hand can hold one creature, so a character may hold two grapples, including
  both hands on the same creature. The hand facts must leave a hand for each grapple
  held. Untyped (C27): the second grapple refuses by name.
- Several grapples by one grappler on one creature: an escape ends one of them (`:842`,
  "the grapple's escape DC"); with equal DCs it does not matter which. Unequal DCs: which
  one the escapee attempts is unstated, so it refuses (MISSING_STATE). A release lets the
  creature go, so it ends every grapple that grappler holds on it.
- No double penalty: the Disadvantage is the roll's once however many instances
  (`test_condition_qualifiers.py::test_two_grapplers_interfere_and_impose_it_once`,
  `::test_the_same_source_twice_is_still_its_own_grappler`); Speed 0 is a `SET_TO 0`
  modification, idempotent (not separately tested for two instances).
- A Shove's push on the map moves the token 5 feet straight away from the shover
  (direction = the sign of the square difference). It spends no movement and provokes
  nothing (`playing-the-game.md:1096`). It refuses before any die when the end square is
  occupied, solid or walled, crosses a pit, involves a token larger than one square, or
  cannot be staged atomically: a second push, a later `creature_move`, or a pause at or
  before it. Without a map it stays recorded feet, unless it touches a grapple other than
  the shover's own; then it refuses (MISSING_STATE), because the range end needs the map.
  A refusal whose reason is truth-only, such as a hidden pit, an unexplored wall or an
  unseen creature, tells the player only "the push can't be resolved here yet". The
  precise refusal stays on `__cause__` for the log.
- Drag vs release: a chosen move that leaves a grapple's two creatures beyond its range
  must drag the creature (`:832` Movable; earlier cited as `:826` in error) or release it first.
  - Unnamed, the move refuses before any die, by name. The range is checked at every square
    of the mover's path.
  - **The drag is executed (Task 10)** when the controller names it:
    - `creature_move.drag`, or a drawn route's `drag`;
    - each foot costs the typed per-foot surcharge;
    - none for a Tiny creature or one 2+ sizes smaller (typed `movable` facts);
    - the held creature follows one square behind, provoking nothing (`playing-the-game.md:1096`).
  - Refused by name: past an OA or pause; over a jump or climb; a held creature beyond 5 ft
    or larger than one square; words-only.
- Pushes in one Turn are planned per branch of earlier pushes landing or resisting. A push
  ends only the grapples it carries out of range (two grapplers: only one ends). Open
  Hand's Push is a push (`push_of`).
- Creature grasping parts (`:840`):
  - The part count is the stat block's: "one of N" → N; "both"/"all" → one grapple.
  - Unprinted, it is the GameMaster's (`grasp_parts`). The GameMaster names the part used
    (`grasp_part`), recorded as `ConditionInstance.grasping_part`.
  - A holding part can't target another creature until its grapple ends; attacking the held
    creature is allowed.
  - No two-hand count is assumed for creatures.
  - A character's two hands rest on the Owner decision of 2026-10-12, §H (weapon attacks);
    reusing it for grapple hands is surfaced, not decided.
  - The typed-count entries (Giant Crab, Aboleth, Kraken, Giant Octopus, Barbed Devil) are
    outside `roster.EXECUTABLE` and still refuse.

  Earlier reading, kept: A `release_grapple` earlier in the same Turn exempts its pair, so the grappler
  may then walk away. Only pairs with a token that moved in that Turn are judged. The
  check covers:
  - the Sojourner's own move inside an adjudicated Turn;
  - every planned creature or companion move;
  - every placed subject, read read-only when the Turn did not name it.

  Range: a character's typed Unarmed Strike reach; a creature's longest eligible melee
  reach. Speed 0 itself is the existing movement pricing (`test_movement_conditions.py`).
- Forced move (no choice): a landed push that carries a grapple other than the shover's
  own beyond its range ends that grapple (`:842`). The clear is written into the push's
  own record, so it applies atomically with the push; a resisted push ends nothing. The
  held creature must be one the Turn read, so it can be written. An unread held creature,
  an unread grappler or a missing token refuses (MISSING_STATE).

Implementation: `src/afterworlds/pipeline/rpg/condition_qualifiers.py`, used by
`attacks._conditions` (weapon and creature attacks), `checks._advantage` (checks and
Initiative). Evidence: `tests/pipeline/rpg/test_condition_qualifiers.py` (21 cases: every
row above on the weapon path, reversed identities on the creature path too, Advantage
cancellation, missing grappler, C27 control, Frightened sight through attack/check/
Initiative, the #211 map check).
