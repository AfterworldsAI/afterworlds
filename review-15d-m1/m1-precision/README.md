# M1 AC1 contributor precision (CRD Issue 15d, #231)

Branch `crd-15d/m1-contributors-and-repair`, base `0eecdc10`. These are uncommitted working-tree changes. This is not acceptance evidence.

Scope: the four AC1 over-refusals recorded in `docs/architecture/issue-15d-ac1-contributor-comparison.md`. Each one was checked against SRD 5.2.1 and exercised through real adjudication. Three are lifted. Loathsome Limbs is blocked; the design it needs is below. No new family was added.

## Per contributor

### Greater Magic Resistance (Rakshasa): lifted

- **SRD source**:
  - `monsters-A-Z.md:13797`: the Rakshasa automatically succeeds on saves against *magical* effects.
  - `rules-glossary.md:1062`: an effect is magical if it comes from a spell, a magic item, or "a phenomenon that a rule labels as magical".
- **Before**: every save-forcing effect on a Rakshasa refused. That included a breath weapon, which carries no magical label.
- **Change**: `prose_holds.MAGICAL_EFFECTS` lists the executable entries that the source labels magical:
  - Sphinx of Valor First, Second and Third Roar ("emits a magical roar", `:16154`);
  - adult and ancient copper dragon Giggling Magic (`:4370`, `:4467`).

  `refuse_magic_resistance(target, effect)` now refuses only those effects. Every other effect rolls normally. `creature_effects` and `creature_attacks` pass `template:entry`.
- **Spells and magic items**: these are also magical (`rules-glossary.md:1062`), but neither can reach this gate today.
  - No character spell route exists in `pipeline/rpg`; a grep for spell saves finds only `rest.py`.
  - Any equipped or attuned magic item refuses the attacker's weapon attack before the roll (`attacks.py:1338-1345`). So Topple always comes from a mundane weapon and is correctly not magical.
  - Creature save-forcing reaches a Rakshasa only through `creature_effects` and `creature_attacks`, and both call the gate.
  - When a spell or magic-item route is added, it must call `refuse_magic_resistance` too. The table lists creature entries only.
- **Completeness pin**: the `magic_scan` block on row `greater_magic_resistance` in `tests/pipeline/rpg/ac1_contributors.json` gives a disposition for each of 97 `file:line` hits. Each hit is a line on a save-forcing creature that mentions magic. A hit is either listed, or excluded for one of three reasons: `-spellcasting` (not executable), `-magic_resistance`, or `-inscrutable`. A new labelled line fails the test until it is reviewed.
- **AC1 cases** (row `greater_magic_resistance`):
  - case 1, a breath against the Rakshasa: inapplicable, `silent`;
  - case 2, Third Roar against the Rakshasa: applicable, `refused_naming`;
  - case 3, Third Roar against an Ogre: inapplicable, `silent`.
- **Witnesses**:
  - `test_prose_holds.py::test_greater_magic_resistance_lets_a_nonmagical_save_effect_roll`
  - `test_prose_holds.py::test_greater_magic_resistance_holds_a_magical_save_effect`
  - `test_prose_holds.py::test_every_magical_effect_names_a_bound_creature_entry`
  - `test_prose_holds.py::test_a_delivered_turn_lets_a_rakshasa_save_against_a_breath`, through the service Turn (HP 110 → 104)
  - `test_ac1_contributor_comparison.py::test_every_magic_line_of_a_save_forcing_creature_is_reviewed`
  - `::test_a_new_magical_label_is_reported`
  - `::test_dropping_a_magical_effect_is_reported`
  - `::test_labelling_the_breath_magical_holds_it_again`

### Relentless Endurance (Orc): lifted for a bounded single strike

- **SRD source**: `character-origins.md:323`: "When you are reduced to 0 Hit Points but not killed outright, you can drop to 1 Hit Point instead". The trait matters only for damage that can reach 0.
- **Before**: a character's weapon attack on any Orc refused, because `attacks._most` gave no upper bound unless the target was drop-sensitive.
- **Change**:
  - `attacks._most` also computes the bound when `orc.holds(target)`. The bound covers doubled dice, the larger modifier, and Rage.
  - `orc.before_damage` then lets the attack roll when the bound cannot drop the Orc, and refuses before any die when it can.
  - In `damage.preflight`, the Orc check now runs after the damage responses, so a Vulnerable Orc's bound doubles before any die. Without this, an Orc between `most` and `2 × most` rolled and was then refused, raising `PreflightGapError`.
- **Bound soundness**:
  - The bound has no gap for a post-roll addend. Every attack contributor is refused before the roll (`attacks.py:1324-1331`), including Sneak Attack on a Finesse or Ranged weapon (`:1379-1387`) and Radiant Strikes, as are magic items (`:1338-1345`).
  - No roster entry has an unbounded runtime addend. See `test_no_executable_creature_entry_has_an_unbounded_damage_term`.
- **AC1 cases** (row `relentless_endurance`):
  - case 3 is relabelled applicable. It still refuses, as the seam's fail-closed control for an unknown bound.
  - case 7, an Orc at 20 HP: inapplicable, `silent`.
  - case 8, an Orc at 3 HP: applicable, `refused_naming`.
- **Witnesses**:
  - `test_prose_holds.py::test_a_delivered_turn_lets_a_character_strike_an_orc_it_cannot_drop`: a service Turn, where 20 HP rolls and 3 HP refuses naming `relentless_endurance`.
  - `test_prose_holds.py::test_the_orc_bound_is_exact_and_doubles_for_vulnerability`, parametrized with dice capped at each die's faces:
    - the Club's bound is 8, so 8 HP refuses and 9 HP rolls;
    - Vulnerable, the bound is 16, so 16 HP refuses and 17 HP rolls.

    No typed character grant gives Vulnerability today, so the test simulates it by patching `damage_responses`. The 16 HP case fails without the fix.
  - `test_ac1_contributor_comparison.py::test_unbounding_the_weapon_attack_restores_the_orc_over_refusal`

### Death Burst: lifted where it cannot trigger

- **SRD source**:
  - The burst fires "when it dies" (`monsters-A-Z.md:11315` and siblings).
  - A monster dies at 0 HP unless the GM treats it like a character (`playing-the-game.md:1215`).
  - Under character treatment it dies by:
    - Massive Damage (`:1219`);
    - three death-save failures (`:1233`), where a natural 1 counts as two (`:1237`);
    - or, at 0 HP, damage, which adds failures and is lethal if it equals the maximum (`:1239`).
- **Before**: any damage that could reduce a burst holder to 0 refused, whatever its treatment.
- **Change**:
  - `prose_holds._can_kill` decides whether the damage can kill:
    - under monster treatment, or with a `dies_at_zero` attack, it still holds at the drop;
    - under character treatment it holds only for possible massive damage, or, at 0 HP, for damage that could add the third failure. The failure count comes from the typed `damage_at_0_hit_points` fact.
  - `refuse_dying_burst` in `lifecycle.prepare` refuses a death save that could end in death. The worst case is a natural 1.
  - `damage.preflight` threads `kills_at_zero` from `creature_attacks`.
  - The post-die seam in `damage._held_traits` passes `survived=True` when the target is still dying, so a non-lethal drop is not caught twice.
- **AC1 cases** (row `death_burst`):
  - case 3, character treatment with a 17 maximum and no massive damage: inapplicable, `silent`;
  - case 4, massive damage possible: applicable, `refused_naming`;
  - case 5, dying with 1 failure, death save: applicable, `refused_naming`;
  - case 6, dying with 0 failures: inapplicable, `silent`.
- **Witnesses**:
  - `test_prose_holds.py::test_a_delivered_turn_drops_a_character_treated_death_burst_holder`: a service Turn. The holder ends at 0 HP, Unconscious, not dead. The monster-treated twin refuses naming Death Burst.
  - `test_ac1_contributor_comparison.py::test_ignoring_the_treatment_restores_the_burst_over_hold`
  - `::test_bypassing_the_dying_burst_guard_is_reported`

### No die before a refusal

`test_ac1_contributor_comparison.py::test_a_precision_refusal_rolls_no_die` covers four refusals: (relentless_endurance, 8), (death_burst, 4), (death_burst, 5) and (greater_magic_resistance, 2). It records every die the probe rolls and asserts that none were rolled.

### Source order and ordinary damage

- No guard reorders a Turn's operations. Each lifted case runs through the unchanged `take_damage` and zero-HP lifecycle.
- The service witnesses show ordinary results:
  - the Dust Mephit ends at 0 HP, Unconscious and not dead;
  - the Rakshasa takes half of a breath (110 → 104).
- The one precedence change is inside `damage.preflight`: the Orc refusal now follows the active-effect and damage-response refusals. All of them still come before any die.

### Loathsome Limbs: BLOCKED, unchanged

- **SRD source**: `monsters-A-Z.md:17246`: "(4/Day.) If the troll ends any turn Bloodied and took 15+ Slashing damage during that turn, one of the troll's limbs is severed".
- **Today's hold** (`prose_holds.refuse_limbs`, `prose_holds.py:387-407`) is already narrower than a blanket refusal:
  - Non-Slashing damage never holds.
  - Slashing executes on a troll at its maximum HP when the hit's bound is under 15.
  - It holds only for a troll already damaged (earlier Slashing this turn is unknown) or a Slashing bound of 15 or more.

  Lifting the rest is the over-hold.
- **What precision needs**: "15+ Slashing during that turn" is cumulative. Being precise needs a per-turn Slashing record for a creature that is not the active subject. The Bloodied-at-end clause also needs the end-of-turn HP; that part is already readable. The 4/Day limit is not the binding constraint, because a spent troll would only lift more.
- **Why it is blocked**: `TurnCoordination.take_use` and `uses` record only the active turn's own subject, so neither can hold that record. Adding it needs new plumbing:
  - an event kind;
  - a coordination write from `damage`;
  - a read in the preflight.

  That is new persistence and an event shape, which is outside contributor gates.
- **Proposed design**:
  - Key the record by the active turn instance, and store whether each subject took Slashing (or how much).
  - Keep today's hold when no turn is active.
  - Change the `take_damage` hold in the same step.

  The existing over-hold and `test_bypassing_loathsome_limbs_is_reported` are unchanged.

## Sibling audit

Defect family: a prose-trait guard that refuses a whole category when the SRD's own condition is narrower.

| Sibling | Disposition |
|---|---|
| Greater Magic Resistance (save effects) | patched |
| Ordinary Magic Resistance (Advantage on saves against spells and magical effects, 34 holders): `saves._creature_trait` refuses every save | out of scope. Already recorded in its row's finding. It is the same table-driven remedy if assigned. |
| Relentless Endurance: second operation of a Multiattack (`service.relentless_targets`) | out of scope. It is a residual over-refusal and is noted in the row finding. |
| Relentless Endurance on a Vulnerable Orc: the bound was not doubled | patched. `damage.preflight` now runs the Orc check after the responses; see `test_the_orc_bound_is_exact_and_doubles_for_vulnerability`. |
| Topple, or another weapon rider, used on a Rakshasa | already safe. Admission mechanism: any equipped or attuned magic item refuses the attack (`attacks.py:1338-1345`), so a rider comes only from a mundane weapon, which is not magical. |
| A character spell's save on a Rakshasa | No route exists. A future route must call `refuse_magic_resistance`. |
| Death Burst under a `dies_at_zero` clause | patched (`kills_at_zero`) |

## Integration steps (not done here: version, inventory and shared-doc edits were barred)

1. The runtime behaviour changed, so bump the adapter version from `15b-d20-24` to `-25`.
2. Refresh the inventory, and link the new node IDs above where the inventory takes linked witnesses. The existing linked IDs were checked and still exist. The renamed GMR test, `test_greater_magic_resistance_holds_another_creatures_save_effect`, was not linked.
3. Update the over-hold list in `docs/architecture/issue-15d-ac1-contributor-comparison.md` and the M1 status in `issue-15d-srd-playability.md`. It goes from four over-holds to three lifted plus the Loathsome Limbs blocker.

## Evidence (2026-12-20, this worktree, `venv/Scripts/python.exe`)

| Check | Result |
|---|---|
| Focused run 1: AC1 comparison, prose_holds, damage_lifecycle_branches, shared_damage, damage_reporting_m1, falls, falls_c24 and fiend_c24 | 475 passed |
| Focused run 2: creature_attacks, weapon_attacks, undead_fortitude, regeneration, relentless_endurance_c24, creature_reward_family and creature_effects | 525 passed |
| Whole `tests/pipeline/rpg` (`pytest --no-cov`, after the Vulnerable-Orc fix) | 3,424 passed and 1 failed in collection order up to test 3,425. The run then hung in `test_srd_inventory.py::test_the_checked_in_inventory_passes_the_development_check` for over 30 minutes and was stopped. The files after it, minus `test_srd_inventory.py`, ran separately: 371 passed. |
| The one failure, `test_roll_source_certification.py::test_overlapping_class_mastery_choices_stay_separate_and_count_once`, rerun alone | passed. It is a mastery test, so it is likely the peer's concurrent `builders.py` mastery edit and not this scope. |
| `ruff check src/ tests/` (the whole tree) | All checks passed |
| `mypy src/` | no issues, 380 files |
| Black, via the runner's `--check` | unchanged |

The two focused runs are labelled FOCUSED DIAGNOSTICS ONLY.

Not run:
- `test_srd_inventory.py`. It hung, and the inventory refresh is a barred integration step.
- the full `pytest` with coverage;
- `pip-audit`;
- `detect-secrets`;
- Graphify (`.local-tools` was unavailable);
- orchestrator-level suites beyond those listed.

Earlier in the session, Rogue tests failed with "weapon_mastery … not an admitted weapon kind". That came from a peer's concurrent edit of `tests/services/dnd5e_state/builders.py`. It is not in this scope, and those tests passed on rerun.
