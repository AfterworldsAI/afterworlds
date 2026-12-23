# #231 M1: AC1 contributor comparison for the playability batch

This is the evidence for the AC1 recurrence-control slice of
`crd-15d/m1-playability-evidence`, on base `4625fc4f`. The selected binding
is C26, projection `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`.

The shared tree carried the runtime peer's uncommitted engine changes, which
are not mine:
* `attacks.py`, `defense.py`, `saves.py`;
* `orc.py`, `service.py`;
* `mastery_legality.py`, `fighting_style.py`;
* `encounters.py`, `order_roles.py`, `api/rpg_sheet.py`.

The write-up is in
`docs/architecture/issue-15d-ac1-contributor-comparison.md`, section "M1
playability batch". That section also holds the coverage statement for the M1
item "AC1 recurrence protection".

Everything here is a focused diagnostic. It claims no row closure, no
acceptance and no M1 exit.

## Changed files (this slice only)

* `tests/pipeline/rpg/ac1_contributors.json`:
  * scans: `weapon_mastery`, `creature_reactions`, and
    `creature_defense_lines` (a complement scan);
  * reason: `choice_swap`;
  * rows: `weapon_mastery_choice`, `conditional_creature_defense`,
    `creature_attack_reaction`, `protective_magic`, `split` and
    `burst_of_ingenuity`;
  * cases added to `legendary_resistance` (with `typed_entries`),
    `relentless_endurance`, `improved_critical`, `archery` and `defense`.
* `tests/pipeline/rpg/test_ac1_contributor_comparison.py`:
  * knobs: `masteries`, the save `dc` and the attack `d20`;
  * probes: `condition` and `orc_multiattack`. The second reuses the peer's
    `_bear_on` and `_orc_ally` from `test_m1_playability.py`, which was not
    edited;
  * five new controls, one scan control and one typed-parity check;
  * the Fighting Style control is extended.
* The AC1 document section, and this README.

Scratch diagnostics are in `.claude-pr/ac1-m1-playability-scratch/` and are
not evidence.

## Results

* `run_focused_tests.py --check` on the whole comparison module, in one
  process, on the settled files (recheck, 22 December): **269 passed in
  107.09 s**. The earlier run gave 266.
* Settled SHA-256 hashes:
  * `tests/pipeline/rpg/ac1_contributors.json`:
    `956e37ebb9440bd41573761c2d40bbf7c9a059adbc8ad7e8e7b75f32294b23f4`
  * `tests/pipeline/rpg/test_ac1_contributor_comparison.py`:
    `f1e1070d99939d22ba8d6d5fd02c045a14634d18ab863cfdfe1f91438a6dbc13`
  * `docs/architecture/issue-15d-ac1-contributor-comparison.md`:
    `8e9ae7d7285cddc924fdd823fd4463a50972b47e7ab00bf809ccb7f9b3d6c0d2`
* Black and Ruff are clean on the test file.
* Catalogue figures:
  * 8 scans and 359 reviewed hits (228 to rows, 131 to reasons);
  * 108 rows and 410 probes.

## Recheck (22 December): Protective Magic guard and ASI provenance

**`protective_magic` (new row, guarded).** The combat peer's
`prose_holds.refuse_hit_reaction` is reached from `damage.preflight` on an
attack roll's hit.
* **Refused by name before any die:** the Archmage (no uses recorded), the
  Mage (1 of 3 left) and the Lich.
* **Silent, showing the damage dealt:** all uses spent, Incapacitated, and
  damage with no attack roll.
* **Underlying defense stays inspectable.**
  `conditional_creature_defense[2]` spends the Archmage's uses, so its Club
  still shows that the Charmed Immunity changes no damage. Case 11 records the
  mask while the Reaction is available.
* **Omission control:** `test_bypassing_the_protective_magic_guard_is_reported`.

**ASI.** `defense[2]` now also shows the new provenance
(`source:classes.fighter.ability_score_improvement`,
`source:classes.fighter.fighting_style`). The Cleric 4 case still refuses by
name.

## Pre-existing Reaction gaps: open in M1

These are classified under #231 and need no Owner tradeoff. A newly
discovered contributor reopens the affected claims, and M1 needs a witnessed
correct result or a precise, tested refusal. Each row is `silent`, with a
`#231 M1` owner, and flips visibly when guarded. All are witnessed on the
`weapon_attack` seam, not in a delivered Turn.

* **`creature_attack_reaction` (13 holders).**
  * *Witnessed:* Parry ×7, Riposte and Whirlwind of Sand. A Club totalling 18
    against a Knight's AC 18 lands its damage, though Parry (+2) could have
    made it miss.
  * *Not witnessed:* Redirect Attack, Reflexive Antennae, Protection and
    Deflect Missile.
* **`split`.** A Club that Bloodies the Ochre Jelly does not split it.
* **`burst_of_ingenuity`** is presumed and not probed.

## Over-holds (imprecise refusals, not wrong results)

* **Archmage.** Charmed refuses with no Mind Blank in effect.
* **Rakshasa.** Piercing refuses from a wielder not under Bless, and from no
  weapon.
* **Vampire Familiar.** Its exception (its master's charm) is unread. The
  probed case refuses correctly.

## For integration (not edited here)

* **Inventory links.** Candidate proof nodes for the rows the peer's
  behaviors touch:
  * `test_the_code_matches_the_reviewed_outcome[legendary_resistance]`,
    `[relentless_endurance]`, `[weapon_mastery_choice]`,
    `[conditional_creature_defense]`, `[protective_magic]`,
    `[improved_critical]`, `[archery]` and `[defense]`;
  * the new controls.

  No inventory row was edited. The open Reaction rows need inventory rows or
  reopened claims at integration.
* **Pins.**
  * The catalogue pins C26-typed counts: 32 Legendary Resistance holders and 4
    conditional defenses. A successor that types more will fail visibly until
    reviewed.
  * The `orc_multiattack` probe imports the peer's `_bear_on` and `_orc_ally`.
  * **`tests/pipeline/rpg/test_m1_playability.py` is untracked.** Four
    `evidence` paths and that import need it in the same commit.
  * **The three `test_regeneration.py` C25 holds** (restated by the AC1
    session on 22 December, per the playability doc) were not touched or
    run here. *Since run by `../m1-cert/`:* 61 passed, together with the
    award file.
  * **Stale in the catalogue (not edited):** the `magic_resistance`
    finding (`ac1_contributors.json`:3777) still says the six Legendary
    Resistance holders refuse and that the Archmage's damage refuses.
* **Shared docs.** *Done:* the playability doc's new M1 status points to
  the coverage statement, and records the Paladin and Ranger style attack
  as witnessed.

## Not done

* **Not run:** the full suite, coverage, mypy, pip-audit, the inventory check,
  CI and Codex review.
* **Graphify:** not refreshed or queried, by instruction (no graph rebuild in
  the shared tree).
* **Not compared:** Initiative and the Invisible Stalker (the profile peer's).
  An Archery attack through an ASI is masked by Improved Critical on a
  Champion 4; only Defense through an ASI is compared.
