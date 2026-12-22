# #231 M1: Troll Loathsome Limbs runtime (troll session)

Source: `monsters-A-Z.md`:17246 (Loathsome Limbs, 4/Day), :17248 (Troll
Regeneration), :17264 (Troll Limb). Contract: `.claude-pr/m1-styles-scratch/
troll-runtime-contract.md`. No git writes; nothing published or activated.

## Status (22 Dec 2026)

* **C26 is selected and certified** (projection `e2a302e9`, schema 38).
  `troll_limbs.severance` reads `CreatureLimbSeveranceFact` directly
  (`isinstance`, typed fields). Nothing in these tests patches the contract
  in.
* **C26 template digests** (`certify_template` on the selected index):
  * Troll `creature:<id>` → `monsters.troll.troll`:
    `31212841da4441d9ceb2ac803d33e7bc4bf03cc31fdc8aed29048262ab65d7bf`
  * Troll Limb `source:monsters.troll.troll_limb`:
    `bdce4292f65c9a878fa60e1aa788117731668c150b93c05df5394c5991f6a6d6`
* **Evidence on C26** (focused diagnostics only, not acceptance or full-gate
  evidence; no broad suite run):
  * `test_troll_limbs.py` plus `test_troll_limbs_turn.py`: **50 passed**,
    including the two-hit test.
  * Neighbours (`test_regeneration.py`, `test_actor_turns.py`, and the
    `test_prose_holds` second-hit node): 66 passed and 7 failed.
    * 4 of the failures came from C26 runtime output: the `turn_slashing`
      tally effect and the Regeneration `authorities`. After the update below
      they pass (4 passed):
      * `test_ordinary_damage_is_unchanged_and_marks_nothing`;
      * `test_acid_or_fire_taken_marks_its_next_turn[acid|fire]`;
      * `test_a_troll_at_0_with_no_hit_point_to_regain_dies_without_waking`.
    * 3 are old C25 holds and still fail. They are **not edited** (AC1-peer
      scope, see "Owned by others").
  * mypy and ruff are clean on `troll_limbs`, `adapter`, `service` and
    `prose_holds`.
* Graphify was not run (`.local-tools` unavailable).

## Runtime (what plays)

* **Tally:** `CreatureState.turn_slashing {instance, taken}`.
  * Every hit's Slashing (after responses; temporary HP counts) is stamped in
    the service loop with the active turn instance. Two hits in one Turn add
    up: `test_two_slashing_hits_in_one_turn_add_up_and_its_end_severs` runs a
    Fighter with two Scimitars (Attack plus Light extra attack) through the
    real service, then `end_turn`.
  * The tally counts only within that instance. Instances only ever increase
    (`coordination.next_instance`), including across `end_encounter` and a
    new `start_encounter`, so an old fight's tally never counts. Pinned by
    `test_a_tally_from_an_ended_fight_never_counts_in_the_next`.
* **Any turn's end** (`at_turn_end`, the `end_turn` edge): a typed holder that
  is Bloodied (0 HP included), alive, with uses left and a tally ≥ 15 does all
  of the following:
  * spends a use (4/Day counter);
  * has its trait-sourced Exhaustion set to one level per missing limb;
  * has a 14 HP Troll Limb created at commit (`record.created`);
  * has the limb placed directly after it (`placed_after` event, migration
    0061).
* **Exhaustion 6:** a severance never kills. Troll Regeneration says "dies
  only if it starts its turn with 0 Hit Points and doesn't regenerate"
  (:17248). That specific rule supersedes Exhaustion 6's general death
  (`playing-the-game.md`:105). Regrowth ends the limb levels, so a Troll
  severed from level 5 to 6 is not dead, and its regeneration lowers it to 5
  (`test_exhaustion_6_by_severance_kills_no_troll_and_regrowth_lowers_it`).
  * **This is not reachable in play today.** Loathsome Limbs alone reaches
    Exhaustion 4 (4/Day). No other route gives a creature Exhaustion levels:
    creature riders apply conditions without a level. The test seeds level 5
    to pin the reading. `conditions.d20_reduction`'s level-6 refusal (peer
    code) is left untouched, and no hypothetical route was added.
* **Regrowth:** the next Hit Point regain (Regeneration at its `begin_turn`)
  clears the limb Exhaustion. Suppressed Regeneration (Fire or Acid) does not.
* **Exhaustion D20:** the peer's reader applies −2 per level to the Troll's
  own rolls. It is pinned on the Troll's Rend through the real adapter in
  `test_a_limbless_troll_rolls_at_minus_2_until_its_limb_regrows`: −2 while
  suppressed, the same on a repeated roll, and cleared after regrowth.

## Prose hold (narrowed)

* `prose_holds.drop_sensitive` now holds Slashing on a Loathsome Limbs
  template **only when `troll_limbs.severance` finds no typed fact**. A typed
  C26 Troll's Slashing is executed, so it is not held, and a second hit in
  one Turn is no longer refused.
* An untyped (C25) Troll is still `state_held` on a second hit
  (`test_an_untyped_troll_keeps_its_hold_on_a_second_hit`).
* The separate Regeneration protections are unchanged:
  * `damage.refuse_limbs` (the C25 hold) still applies to untyped holders.
  * The Regeneration suppression and 0-HP rules still apply.

## Certification and override scope

* `troll_limbs.authorities(subject)`: a **typed** holder certifies its own
  template (`creature:<id>`, keyed as `template_digests` keys it) and the
  template its limb `becomes` (`source:monsters.troll.troll_limb`).
* **Scope of the `end_turn` preflight:** `check_end(subjects, instance,
  struck)` certifies only holders that could sever at this end. These are:
  * a holder with a tally for the ending instance;
  * a holder in this Turn's `touched` set (an earlier operation in the same
    Turn may damage it).

  An overridden Troll that this Turn never reached does not block anyone's
  turn end (`test_an_overridden_troll_this_turn_never_reached_blocks_no_ones_end`).
* **Bypass control:** `at_turn_end` and `_sever` certify again at trigger
  time, before any effect is applied. A severance the preflight did not
  foresee still refuses on an override before mutation
  (`test_a_severance_the_preflight_did_not_foresee_is_certified_before_effects`).
* **Before any die:**
  * the `begin_turn` preflight certifies the creature whose Regeneration may
    regrow limbs;
  * an override on the Troll record, the limb record or a Troll component
    refuses either edge
    (`test_an_overridden_troll_or_limb_refuses_either_edge_before_any_die`);
  * an unrelated override leaves the lifecycle certified.
* **Recorded:**
  * the edge record carries `loathsome_limbs[*].authorities` with the digests
    above;
  * the Regeneration record of a typed holder carries `authorities`.
* **Untyped (C25) holders read nothing certified.** `severance` checks for the
  typed fact under the raw template key, so an overridden C25 Troll does not
  block another creature's turn end.
* **Regeneration sibling:** this applies only within the limb lifecycle (typed
  holders). Regeneration on untyped regenerators certifies nothing (C21,
  pre-existing). That is out of scope here and is an Owner or follow-up
  decision.

## Mapper handoff

* A severance record carries `in_space_of: "creature:<troll id>"` (map token
  refs name creatures this way) and `token: null`.
* No token is staged for the limb. The orchestrator stages map writes only for
  `tokens_bound` (`encounters.bind`, `RebindToken`), and a combatant without a
  token is already allowed. No mapper application code was edited.
* Binding a story token to the limb has no existing path: `encounter.tokens`
  binds only at start or join. That is a mapper-owned follow-up (#211).

## Tests (stable IDs)

* **One ID changed** (the behaviour it pinned was reversed):
  `test_exhaustion_6_by_severance_refuses_only_the_severing_end` →
  `test_exhaustion_6_by_severance_kills_no_troll_and_regrowth_lowers_it`.
* `tests/pipeline/rpg/test_troll_limbs.py`:
  * The `typed` fixture **asserts** that the selected C26 records the contract
    values. `_typing(**change)` mutates the recorded fact on a copy of that
    index for the shape refusals.
  * **C25 controls** use recorded C25 from its committed file
    (`c25_index`, projection `bca371d8-…`):
    * `test_c25_types_no_severance_so_the_prose_hold_stands`;
    * `test_an_untyped_troll_certifies_nothing_and_keeps_the_hold`: a real C25
      Troll, plain and overridden, beside another creature's turn end gives
      no refusal, no limb and no provenance, and the prose hold still refuses
      Slashing;
    * `test_an_untyped_troll_keeps_its_hold_on_a_second_hit`.
  * **Certification and scope:** the four certification tests named above,
    plus the scope test and the bypass test.
  * **Lifecycle:** tally, two hits, end, negative controls, 4/Day, two trolls,
    Exhaustion 6, regrowth, suppression, the D20 penalty, adapter edge,
    placement, replay and reset.
* `tests/pipeline/orchestrator/test_troll_limbs_turn.py`: one delivered story
  on real stored rows, with the C26 contract read unpatched:
  * a Critical Longsword on Turn 1, with the tally persisted;
  * a failed commit that rolls back completely, then a retry that severs
    exactly once;
  * the limb stored at 14 HP and placed after the Troll;
  * a repeated end refused;
  * the Troll's turn regenerates and regrows;
  * the limb's turn begins after it;
  * a round-2 [begin, hit, end] in one Turn severs a second limb.
  * Stand-ins remain: `current_binding` and `authority_index` (the rig stores
    no package) and a store-reading template loader. The production loader is
    covered by `test_shared_damage_loader`, not by this rig.
* `tests/pipeline/rpg/test_regeneration.py`: three existing IDs were updated
  for C26 output (listed under Status). Their IDs are unchanged.
* `tests/persistence/test_migration_0061_placed_after_events.py`, plus the
  head pin in `test_action_resolution_migration` (shared file).

## Owned by others (not edited)

* Old C25 holds in `test_regeneration.py`. They still assume an untyped
  Troll, but the default index is now C26:
  * `test_slashing_that_can_set_up_loathsome_limbs_is_held[5]` and `[0]`: a
    typed Troll is no longer held.
  * `test_loathsome_limbs_caps_slashing_and_never_holds_other_damage`: it
    applies an unstamped `turn_slashing` tally through `_after`, which raises
    a `TurnSlashing` ValidationError.

  The fix is to point them at recorded C25, as `c25_index` does in
  `test_troll_limbs.py`. That belongs to the AC1 peer's old holds.
* AC1 catalogue, comparison and `test_m1_contributor_turns.py`.
* `capability.py` pins, inventory, mapper, `conditions.d20_reduction`.

## Remaining limits and open decisions

1. The limb has no map token (#211). Troll Spawn is not executed.
2. The limb gets the printed average of 14 HP, not 4d6.
3. Temporary HP absorbed counts as Slashing taken.
4. Slashing taken while no turn is active never counts.
5. Regeneration certifies only typed Loathsome Limbs holders. Untyped
   regenerators are uncertified, as before (C21).
6. Exhaustion 6 by severance follows Regeneration's "dies only if". It is
   unreachable today; if a later route gives creatures Exhaustion levels,
   `d20_reduction`'s level-6 refusal would need revisiting by its owner.
7. The production template loader is not exercised in the delivered-story rig.
