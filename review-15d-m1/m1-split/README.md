# #231 M1: Split protection and Relentless Endurance's Temporary Hit Points

Branch `crd-15d/m1-creature-reactions`, from `51525934`. Uncommitted, in a
working tree that peers are also editing. These are focused diagnostics only:
not CI, a full gate, Codex review or acceptance. Nothing is recorded,
published or activated. Graphify was not run (no global graph rebuild).

## What changed

| File | Change |
| --- | --- |
| `pipeline/rpg/split.py` (new) | Split's M1 protection: damage its Reaction could answer refuses before any die. |
| `pipeline/rpg/damage.py` | `preflight` calls `split.before_damage` after the responses, outside the Immunity branch, so an immune type still counts as "subjected to". The hit-reaction line is untouched. |
| `pipeline/rpg/service.py` (Orc damage-bound section only) | (1) Orc: Temporary HP absorb the summed earlier bounds. (2) Split: the same summation, via `split.judging`. |
| `pipeline/rpg/attacks.py` (`_most` only) | Split holders are now bounded. The bound reads the typed Critical Hit multiplier and the typed minimum instead of a hard-coded 2. |
| `pipeline/rpg/creature_attacks.py` (bound only) | `_most_dealt`: the Advantage term and an `instead` conditional replace their term rather than add to it. A conditional term counts, and has its type preflighted, only when facts fixed before any die (a charge, the target's size) leave it reachable. |
| `tests/pipeline/rpg/test_m1_split.py` (new) | Focused unit tests. |
| `tests/ingestion/mechanical/test_split_on_published_release.py` (new) | 3 production-path tests (orchestrator, published release store). |

Peer areas were not edited: `hit_reactions.py` and its calls, and
`prose_holds` (Protective Magic, Corrosive Form).

## Split (`monsters-A-Z.md`:1936 Black Pudding, :12494 Ochre Jelly)

**Not executed.** C26 types only the new creatures' placement
(`inherits_creator_count` on the `reactions` component; Owner Decision
2026-12-05: the original's Initiative count). The trigger, thresholds,
division and size step are prose. No field carries the GameMaster's choice to
take or decline the Reaction.

**When it holds.** The holder comes from the bound fact, and `split.TERMS`
holds the reviewed prose; both are pinned to the source. Damage is held only
when all of these are true:

* the holder is alive with 10 or more stored HP;
* its template size is Large or Medium;
* its Reaction is available: not spent, and no established condition
  forbids it;
* then either:
  * the damage is Lightning or Slashing, at any amount, Immunity included; or
  * the holder is not Bloodied now, and the damage could reach half its
    maximum. The amount counted is this type's bound after its response,
    plus the Turn's earlier summed bounds, less Temporary HP. An unknown
    bound holds.

The refusal names only Split.

**Conservative M1 trigger: crossing versus stored HP.** "While … has 10+ HP,
it becomes Bloodied" is read on the stored HP the damage finds, not the HP
it leaves. A hit that Bloodies the ooze while leaving under 10 (or killing
it) arguably does not split. But only a maximum is known before the die, and
for both printed maxima an ooze above half has more than 10 HP. Holding on
stored HP is therefore the superset of both readings. It does not decide
which reading governs. For Lightning and Slashing the readings agree, because
Immunity leaves HP unchanged. `split.py`'s docstring records this.

**Bounds are true maxima now.** Split has no backstop at resolution, so the
bound matters:

* `attacks._most` equals the most `attacks.roll` can total:
  * every die at its top face, times the typed Critical multiplier;
  * plus the die modifier, the larger ability modifier (never negative) and
    Rage's bonus;
  * never below the typed minimum.

  Great Weapon Fighting raises low faces, not the top. Graze deals the
  ability modifier. Sneak Attack and Improved Critical refuse earlier.
* `creature_attacks._most_dealt` follows `roll`'s composition.
* Save effects use `failure_damage` without a Critical.

**Routes witnessed.**

| Route | Witness |
| --- | --- |
| Weapon hit | Club, bounded: unhurt, earlier damage, Temporary HP, Reaction spent |
| Thrown Slashing | Handaxe at 52 and at exactly 10 HP; 9 plays |
| Graze | Slashing: held with the Reaction, a 0-damage graze once it is taken |
| Light extra attack | Judged on the Turn's summed bounds |
| Creature attack | Bite boundary; charge reachability |
| Multiattack | Ape |
| Save effect | Lightning Breath on the pudding |

Opportunity Attacks, Retaliation, Cleave and Nick use the same `attacks`
prepare→preflight path but are not separately witnessed. Pudding weapon hits
stay masked earlier by the peer's Corrosive Form hold.

## Orc Relentless Endurance

The Turn gate `spent >= current` ignored Temporary HP (`m1-play/` item 4).
It is now `spent - temporary >= current`. The later view lowers Temporary HP
first, then current HP.

## Evidence (focused; `venv/Scripts/python.exe`, imports this worktree)

* **`test_m1_split.py` and `test_split_on_published_release.py`:** 31
  passed after the last edit (with the Black check on `split.py`,
  `attacks.py` and `creature_attacks.py`). They cover:
  * authority and source pins;
  * Slashing at 52 and 10 HP;
  * the controls that play: 9 HP, Reaction taken, Incapacitated, already
    Bloodied;
  * **bounded Club** at 52 / 35 / 34 / 34 with 1 Temporary HP / 34 with
    the Reaction spent: only plain 34 holds;
  * Graze;
  * the Light extra attack: 26 + 2 bounds holds, 27 + 2 bounds rolls both;
  * Rhinoceros Gore at twice its charged bound: plays without the charge,
    holds with it;
  * the Bite boundary (37 holds, 38 plays);
  * Ape Multiattack 45/44, with a control that bypasses the summation;
  * an ordinary delivered Turn;
  * the Orc Temporary HP cases.
* **Production path:**
  * A 12/12 jelly's Turn refuses before any die, HP unchanged, and pays no
    XP.
  * A 40/40 jelly takes delivered Dagger damage, with no death.
  * A 2 HP jelly dies, and the kill pays nothing (held template).
* **Neighbouring suites:** 381 passed (`test_weapon_attacks`,
  `test_masteries`, `test_creature_attacks`, `test_fiend_c24`,
  `test_unchosen_fiend_bystander`, `test_prose_holds`,
  `test_relentless_endurance_c24`, `test_m1_playability`). Earlier:
  `test_creature_reward_family` + `test_creature_roster`, 270 passed.
* **`test_ac1_contributor_comparison.py`:** 266 passed and 3 failed, the
  same three as before the bound changes.
  * `split[0]` is expected: Club, jelly at 27/52, 27 − 8 ≤ 26, so the bound
    still holds and it now observes `refused_naming`. Integration relabels
    it.
  * `creature_attack_reaction[0]` (Parry) and the shared-damage bypass test
    (`damage_side_effects[4]`) involve no Split holder. They move with the
    peer's concurrent `hit_reactions` edits.
* Ruff, Black and mypy are clean on the changed src files.

## Corrected notes from the earlier version

* "The creature-attack loop preflights main-term types only" was wrong. HEAD
  already preflighted the conditional term's type (`creature_attacks.py`,
  after the rider checks). It now does so only when the term is reachable.
  The pin test built on the wrong claim was removed.
* "A weapon hit on a healthy jelly refuses (no bound)" and its test
  `test_a_weapon_hit_with_no_bound_holds_a_healthy_jelly` are superseded by
  the bounded tests above.
* The published test's held case relied on that unknown bound. It now uses a
  12/12 jelly, which the Dagger's bound can Bloody, and a 40 HP delivered
  control was added.

## Dependencies and remaining interfaces

1. **GameMaster decline.** A proposal field recording the GameMaster's
   choice not to take Split would lift the hold legally, as
   `decline_reaction` does for Opportunity Attacks. It needs a model and
   prompt-contract change.
2. **Executing Split** (later) needs:
   * a typed successor (trigger, thresholds, division, size step);
   * the GameMaster's choice;
   * a creature size field;
   * creation via `record.created`, like `troll_limbs`, at the original's
     count (`created_turns._EXECUTED` + `INHERITS_CREATOR_COUNT`);
   * removal of the original;
   * map tokens (#211).
3. **Resolution backstop.** Split has none. If a future damage addend joins
   `attacks.roll` or `creature_attacks.roll` without joining the bound, it
   could Bloody silently. Either keep the bounds exact, or pass Reaction
   availability into `take_damage` so it can fail closed.
4. **XP.** `creature_rewards` keeps both holds
   (`unexecuted_hit_point_change`) until Split executes.

## Certification and inventory changes (integration)

* **Adapter.** Runtime behavior changes in `damage.preflight`,
  `attacks._most`, `creature_attacks` (bound, conditional type check) and
  the Turn loop, so the adapter needs a bump and recert.
  * `_most` now reads `damage_rolls` and `critical_hits` for bounded
    targets; both are already governing for `weapon_attack`.
  * Split reads each template's `reactions` component and its size fact.
* **AC1 catalogue.**
  * `split` row: case 0 should be `refused_naming`. Add inapplicable cases
    (35/52 Club; Reaction spent) and a bypass test on `split.before_damage`.
  * Update the finding to "guarded refusal, open".
* **M1 list item 3.**
  * Move Split out of "silent" Reactions.
  * Remove "Relentless Endurance ignores Temporary Hit Points"; its
    non-acting witness stays seam-level.
* **Inventory rows** for both Split components: "guarded refusal, open",
  with both new test files as evidence.

## Other residuals

* The refusal reveals that a Reaction is available and that the HP band
  could Bloody; Protective Magic has the same residual.
* The size exemption is unreachable: no state records a size, and both
  templates are Large.
* Advantage is always counted as reachable in a creature attack's bound.
  Its sources can grow later in `prepare`, so this keeps the bound sound at
  the cost of slight looseness.
* Sibling, out of scope (peer): `prose_holds.refuse_hit_reaction` reads
  `cannot_act` including speculative conditions. Reported.
* `.claude-pr/split-scratch/` holds untracked scratch scripts.
