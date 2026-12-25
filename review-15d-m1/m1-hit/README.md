# #231 M1: creature Reactions to an attack roll (`crd-15d/m1-creature-reactions`)

Base `51525934`, uncommitted. Focused diagnostics only: no full suite, CI,
Codex review, acceptance, recording, publication or activation. No row closes.
Graphify was not run (no global rebuild per the assignment).

## What changed

A new module, `src/afterworlds/pipeline/rpg/hit_reactions.py`, is called once
in each attack `prepare`. One call is in `attacks.py` (the character's
`weapon_attack`); the other is in `creature_attacks.py` (`creature_attack`).
Both run after `check_shared_damage`, so existing refusals keep their order
and wording. These two `prepare` functions are the only attack-roll routes:
attack d20s are requested only in `attacks.roll` (:2001) and
`creature_attacks.roll` (:1165), both on a prepared attack. The third
`RollPurpose.ATTACK` site, `rerolls.py`:112, rerolls an attack that is
already prepared. The `prepare` functions serve `require_supported` and
`resolve_roll` (`adapter.py`:831, 885, 1451, 1560). That covers
Opportunity Attacks, Ready, Retaliation, Cleave and Multiattack. `damage.py`
and `adapter.py` are untouched.

An untyped Reaction that can answer the attack now **refuses before any
die**. A Reaction the trigger or the holder's state rules out stays
**silent** and the attack rolls. The GameMaster's choice is never decided in
code.

| Holder (C26 template) | Entry, `monsters-A-Z.md` line | Trigger as read | Ruled out (rolls) |
| --- | --- | --- | --- |
| Bandit Captain, Erinyes, Gladiator, Knight, Marilith, Noble, Veteran Warrior | Parry :1091 :5882 :7171 :10280 :11165 :12409 :17976 | hit by a melee attack roll (reach included) | ranged or thrown attack |
| Pirate Captain | Riposte :13122 | the same | the same |
| Mummy Lord | Whirlwind of Sand :12046 | any hit | — |
| Rust Monster | Reflexive Antennae :14484 | any hit | — |
| Goblin Boss | Redirect Attack :7487 | any attack roll by a creature it can see | goblin Blinded; attacker Invisible (Senses :7463: Darkvision 60 ft only). Seam only, see residual 3 |
| Stone Giant | Deflect Missile (Recharge 5–6) :16563 | ranged hit with B/P/S damage (or a damage type chosen at use) | melee; no B/P/S; typed Recharge spent |
| Shield Guardian (bystander) | Protection :15147 | hit on the amulet wearer within 5 ft | guardian not named in `auras_in_range`; stated `[]` |

Every holder is also ruled out when it is dead, when a condition keeps it
from Reactions (`cannot_act(REACTION)`), or when its Reaction is spent in the
Turn's encounter.

**Marilith Reactive (:11143)** gives "one Reaction on every turn of combat".
`ReactionSpent` lasts until the taker's next turn and does not record the
turn it was taken in. A recorded spent Reaction therefore does not rule out
the Marilith's Parry, and the hit stays held.

**Protection evidence.** No state records the amulet wearer. The
GameMaster's `auras_in_range` naming the guardian is Bound's 60-ft evidence
(`prose_holds.SHARED_DAMAGE`), and 5 ft is inside that range. Named, the
attack refuses UNSUPPORTED. Unstated, it refuses MISSING_STATE and asks for
`auras_in_range`. An unnamed guardian cannot protect the target. A guardian
attacking its own wearer is asked the same way, as Bound asks, because the
trigger names no attacker. The details name no holder, trait or wearer.

**Refusal details.** The target's own Reaction is named, as Protective Magic
already does: "the target's Parry can answer this attack roll with a Reaction
and is not executable here". In a hidden Turn, the service withholds the
detail (AC6), and the named Reaction remains only on the chained cause
(tested).

**Protective Magic audit: already safe, unchanged.** Its admission mechanism
is `damage.preflight(attack=…)` → `prose_holds.refuse_hit_reaction`. Both
attack `prepare` functions pass `attack`, so every attack-roll route reaches
it, and save effects and falls never pass it. The checks cover spent
Reactions, `cannot_act(REACTION)`, dead holders and spent typed uses; the
Lich is unlimited and unrecorded counters count as held. It has no bystander
or Reactive interaction. Known over-hold: see residual 1.

## Evidence (focused diagnostics, `venv/Scripts/python.exe scripts/run_focused_tests.py`)

* `tests/pipeline/rpg/test_m1_hit_reactions.py` (new): **52 passed** on
  the final edit.
  * Creature-route delivered Turn (`test_prose_holds._many`, encounter
    document): with the Knight's Reaction spent, a Giant Rat's Bite rolls.
    A Turn that passes the Knight's turn start (which renews its Reaction)
    and then another combatant's is refused INVALID_SELECTION ("a delivered
    Turn begins at most one actor turn") before any die. A renewed Reaction
    therefore cannot be read stale within one Turn, and this also holds for
    Protective Magic.
  * The guardian attacking its own named wearer is held; stated `[]`, it is
    checked.
  * The scan pins the Goblin Boss's Senses line (:7463).
  * Source scan: exactly 13 `_Trigger:_` lines name an attack or a hit, and
    they equal the table lines, each under its own `###` stat block. Seven
    are Parry. The Reactive line is pinned. The holders are in the index,
    Deflect Missile's typed `recharge` X=5 is present, and nothing overlaps
    `prose_holds.HIT_REACTIONS`.
  * Weapon route, all 12 own holders × a melee Club: refused by name before
    any die, except the stone giant, which rolls.
  * Weapon route, all 12 own holders × a thrown Dagger: refused for the
    Mummy Lord, Goblin Boss, Rust Monster and Stone Giant. Parry and
    Riposte roll.
  * A Whip (reach) from 10 ft is refused naming Parry.
  * Knight with its Reaction taken, or Incapacitated: the hit lands. The
    Marilith with its Reaction taken is still refused.
  * Deflect Missile with counters `None` or `0`: held. With the Recharge
    spent: rolls. Fire-only damage is silent at the seam; Fire plus a chosen
    or Piercing type is held.
  * Creature route (Scout Shortsword or Longbow): each shape is held by name
    and is checked once the Reaction is taken. Knight vs Longbow and Stone
    Giant vs Shortsword are checked.
  * Protection, weapon and creature routes, with a creature target and a
    character target, Bound bypassed: named → UNSUPPORTED with no
    disclosure; unstated → MISSING_STATE; `[]` → checked. A guardian with
    its Reaction taken or Incapacitated → checked.
  * Controlled negative: with `OWN` and `BYSTANDER` (and Bound) emptied, the
    Knight's hit lands and the named guardian goes unasked.
  * Delivered Turn (`RpgAdjudicationPassService`): a Fighter's Club at the
    Knight is refused before any die naming Parry. An Incapacitated Knight's
    Turn rolls. In a hidden Turn the detail is withheld and the cause names
    Parry.
* Sibling files: `test_m1_playability`, `test_shared_damage`,
  `test_prose_holds`, `test_creature_attacks`, `test_weapon_attacks`,
  `test_regeneration` and `test_creature_clauses` together gave **415
  passed**. A second run covered `test_ac1_contributor_comparison`,
  `test_creature_roster`, `test_multiattack_compositions`, orchestrator
  `test_shared_damage_fall_turn` and `test_m1_evidence_certification`:
  **340 passed, 3 failed** (see below). A third run covered
  `test_creature_reward_family`, `test_magic_resistance` and
  `test_certification`: **798 passed**. After the final module edit (the
  guardian-attacker change), the new file plus `test_shared_damage`,
  `test_m1_playability`, `test_prose_holds`, `test_creature_attacks` and
  `test_weapon_attacks` were rerun: every sibling passed. The only failure
  was the renewal case, rewritten as above. The AC1, roster and
  certification runs predate that edit; it changes only a guardian
  attacking its own wearer, which none of them exercises.
* Black, Ruff and mypy (the three `src` files) are clean.

## Follow-up: projected conditions in the Turn preflight (`service.py`:2829–2834)

The preflight checks each later operation with every condition earlier
operations *could* apply already present (`with_possible`; ids in
`subject.speculative`). Its comment says "refusal paths only grow with a
subject's conditions". That is false for a Reaction hold: a projected
Incapacitated (or Paralyzed, Stunned and kin) on the holder silences it.

**Real two-operation example (reproduced before the fix).** It is the
Cloud Giant's own turn, Multiattack (`monsters-A-Z.md`:3967: "two attacks,
using Thunderous Mace or Thundercloud in any combination"). Both entries
are on the roster.
1. Thundercloud at a Knight. It is a ranged attack roll, so Parry cannot
   answer it. Its hit gives Incapacitated (:3971).
2. Thunderous Mace (melee) at the same Knight.

The preflight judged the Mace with the Knight projected as Incapacitated
and passed. With the Thundercloud missing (d20 2), the Mace was then
refused only after the dice: `PreflightGapError` ("refused after earlier
dice were rolled, which the preflight missed"). The same happened for
Protection: a Thundercloud at the guardian, then a Mace at its named
wearer, with Bound bypassed because Bound still holds that case today.

**Fix.** In `hit_reactions._can_react`, the condition test ignores the
holder's projected instances, as `split._reacts` already does. The real
exemption is unchanged: a recorded Incapacitated still rules the Reaction
out. The peer's Reactive turn-spent logic in the same function is
preserved as found.

**Tests** (`test_m1_hit_reactions.py`, delivered Turn through
`RpgAdjudicationPassService`):
* `test_a_thundercloud_that_may_miss_does_not_silence_parry`: Parry is
  held before any die (projected only).
* `test_a_knight_actually_incapacitated_is_not_held`: a recorded
  Incapacitated Knight, and the same Multiattack rolls (real).
* `test_a_thundercloud_on_the_guardian_does_not_silence_protection`: held
  when projected only; rolls when the guardian is recorded Incapacitated.

Before the fix, 2 failed and 1 passed (the real case). After it, the file
gives **57 passed**. Siblings `test_shared_damage`, `test_m1_playability`,
`test_prose_holds`, `test_creature_attacks`, `test_weapon_attacks` and
`test_creature_clauses` give **309 passed**. mypy and Ruff are clean on
`hit_reactions.py`.

**Same family, not changed (no reachable example):**
* **Protective Magic** (`prose_holds.refuse_hit_reaction`, same
  `cannot_act` read).
  * Every executable entry that can Incapacitate a Lich, Mage or Archmage
    is either an attack roll on it, or a separate action that cannot share
    a Turn with an attack. The attack rolls are Thundercloud, Ghoul and
    Ghast Claw, and Paralyzing Touch; their own first hit is held while
    the Reaction is available. The separate actions are Stunning Screech,
    Tentacle Slam and Mind-Rending Roar (probe:
    `probe_incapacitating_entries.py`).
  * If the Reaction is spent, it stays spent for the later operation, so
    the result is correct.
  * Applying the same three-line read there would be a no-example fix, so
    it is left for review.
* **Redirect Attack's sight** (Blinded holder, Invisible attacker): both
  routes' own sight rule reads the projected view and refuses first. The
  result is an over-hold, never a silent roll. This is now made consistent;
  see the PR #261 follow-up below.
* **Split:** already safe (`split._reacts` strips projected instances).
* **Spent Reaction:** read from each operation's coordination document,
  not from conditions, so it is unaffected.

### PR #261 (58fbf96a) P2: Redirect's sight read on projected conditions

**Claim.** In `hit_reactions.refuse`, `_has(target, BLINDED)` and
`_has(attacker, INVISIBLE)` read the projected view. So Blinding Spittle
followed by an attack on the Goblin Boss could silence Redirect Attack.

**Reachability: not reachable as a silent roll.**
1. **The weapon route's sight rule refuses first.** `attacks._conditions`
   is also used by `creature_attacks`. It reads `effective()`, which
   includes projected instances, and refuses with "sight that depends on a
   sense's range" before Redirect is reached and before any die.
2. **The Mouther's own sequence is refused by the action economy.** The
   sequence is Blinding Spittle (:7002) then Bite at the Goblin Boss in one
   Turn. The Mouther has no Multiattack, so these are two Actions. The
   delivered Turn refuses with INVALID_SELECTION "glossary.action/action
   was already used this turn" before any die. This is the strongest
   ordinary sequence: a Turn begins at most one actor turn, so another
   attacker cannot follow in it.

**Change (consistency, no semantics change).** A new shared helper,
`hit_reactions._settled`, removes the subject's `speculative` instances.
Both `_can_react` (Reaction capability) and `_has` (visibility) now read
through it. Established cases are unchanged:
* a recorded Blinded goblin, or a recorded Invisible attacker, is still
  silent;
* a recorded Incapacitated holder is still silent.

**Tests** (new file `tests/pipeline/rpg/test_m1_redirect_sight.py`; no
pinned file edited):
* Trigger: `test_a_projected_sight_condition_keeps_redirect_attack_held`
  (Blinded and Invisible, built with `with_possible`) and
  `test_a_recorded_sight_condition_still_rules_redirect_attack_out`.
* Underlying negative:
  `test_the_routes_sight_rule_refuses_the_projected_view_first`. This is
  the mask, shown before any die.
* Sequence: `test_spittle_then_bite_at_the_goblin_boss_rolls_no_die`. The
  dice are never called, and the refusal is pinned to the action-economy
  detail.

Focused diagnostics: the new file plus `test_m1_hit_reactions.py` give
**64 passed**. The same six sibling files as above give **309 passed**.
Black, Ruff and mypy are clean on `hit_reactions.py`.

## Failures and required changes (integration-owned files, not edited)

1. **`ac1_contributors.json` row `creature_attack_reaction`.** Case 0
   (Knight, Club, d20 17) now gives `refused_naming` instead of `silent`.
   Case 1 (d20 19, "Parry cannot change it") is also refused, because a
   refusal before the die cannot read the die. That case needs an
   inapplicable fixture that varies the trigger or the state. Suggested:
   * `{"role":"inapplicable","kind":"weapon_attack","expect":"silent","target":{"creature":"monsters.knight.knight","hp":52,"conditions":["incapacitated"]},"d20":17}`;
   * a thrown or ranged case if the catalogue vocabulary supports one.
   Also update the `finding`, `guard` and `owner` text: guarded refusal,
   row open, seam `hit_reactions.refuse` in both attack `prepare`
   functions. Evidence: `tests/pipeline/rpg/test_m1_hit_reactions.py`.
2. **`test_ac1_contributor_comparison.py::test_bypassing_shared_damage_is_reported`.**
   With Bound bypassed, cases 4, 5 and 6 (attack-roll hits on a possible
   wearer) are now refused by Protection, a separate contributor. Adding
   `monkeypatch.setattr(hit_reactions, "BYSTANDER", {})` keeps the test's
   intent. Probe: `review-15d-m1/m1-hit/probe_bound_bypass.py`. With Bound
   bypassed, cases 7, 10 and 11 are omitted. With Protection also bypassed,
   cases 4, 5, 6, 7, 10 and 11 are omitted.
3. **Add an AC1 bypass test** mirroring
   `test_bypassing_the_protective_magic_guard_is_reported`, for example
   `test_bypassing_the_hit_reactions_guard_is_reported`. It should set
   `monkeypatch.setattr(hit_reactions, "OWN", {})` and expect
   `compare("creature_attack_reaction")` to report the applicable cases as
   omitted while the inapplicable cases stay unchanged. My file has the
   seam-level control (`test_bypassing_the_tables_lets_the_reactions_pass_silently`);
   AC1 needs it at catalogue level.
4. **`[split]` row: not mine.** "the target's Split can answer this damage"
   comes from the peer's `split.py` (Split & damage scope).

**Certification and inventory.** Runtime behaviour changed for weapon and
creature attacks, so `capability.ADAPTER_VERSION` should move from `-27` to
`-28` with a comment. No fact, operation, governing set or pin moved, so the
manifest stays. The inventory rows for these 13 entries should link the new
test as a guarded refusal (row open), and the weapon-attack and
creature-attack claims against these templates should be re-linked. The M1
list item (`issue-15d-srd-playability.md`:3488) changes from silent to
guarded for Parry ×7, Riposte, Whirlwind of Sand, Redirect Attack, Reflexive
Antennae, Protection and Deflect Missile.

## Residuals (open, not decided in code)

1. **Pre-die over-hold.** Every hit is held, including one the AC bonus could
   not turn. Executing the bonus needs a typed GameMaster Reaction decision
   on the attack route. That is a schema change on `CreatureAttackSelection`
   and `WeaponAttackSelection` plus a prompt contract, and it was out of
   scope here. The same applies to Protective Magic. The refusal itself
   tells the player whether a Reaction or use remains (shown Turns only).
2. **"While holding a weapon" (Parry, Riposte)** is unknowable. Stat-block
   weapons are not items and no hand facts exist for a target, so holding
   is never ruled out.
3. **Redirect Attack's sight exclusions are dormant on routes.** Both routes
   refuse a Blinded target or an Invisible attacker earlier ("sight that
   depends on a sense's range"). They are witnessed at the seam. The ally
   (Small or Medium, within 5 ft) is not recorded, so it is never ruled out.
4. **Reflexive Antennae.** Whether a creature within 5 ft carries
   nonmagical metal is not recorded, so any hit is held.
5. **Marilith Reactive.**
   * Dependency: `coordination.take_reaction` should record the turn
     instance (`TurnBoundEnd.created_in_turn`). That would let a Reaction
     the Marilith already spent this turn rule out its Parry.
   * Sibling **silent omission**, outside my files and not a refusal:
     `reactions.py`:366 (Opportunity Attack offers) and :532 (readied
     attacks) skip any combatant whose Reaction is recorded spent. A
     Marilith that reacted on an earlier turn is therefore never offered
     its Opportunity Attack this turn. At the model level,
     `Encounter._consistent` ("a combatant has one Reaction to spend") and
     `coordination.take_reaction` would reject a second recorded Reaction
     anyway. Owner: the coordination model/service and `reactions.py`.
6. **Protection's 5 ft** is approximated by Bound's 60-ft naming. A map
   distance check would refine it, but Bound's own hold refuses the same
   case today.

## Files

* New: `src/afterworlds/pipeline/rpg/hit_reactions.py`,
  `tests/pipeline/rpg/test_m1_hit_reactions.py`,
  `tests/pipeline/rpg/test_m1_redirect_sight.py`,
  `review-15d-m1/m1-hit/README.md`, `review-15d-m1/m1-hit/probe_bound_bypass.py`.
* Edited: `src/afterworlds/pipeline/rpg/attacks.py` and `creature_attacks.py`
  (one import and one call each, +12 lines).
