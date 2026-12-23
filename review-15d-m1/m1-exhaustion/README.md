# M1: Exhaustion's D20 Test reduction (CRD Issue 15d, #231)

Scope: the Exhaustion D20 arithmetic a Troll missing a limb needs to act
(Loathsome Limbs contract, `.claude-pr/m1-styles-scratch/troll-runtime-contract.md`
§4, first bullet), plus the same contribution on the realistic sibling D20 paths.
No rest, no severance or limb creation, and no inventory, version or certification
pin changes are part of this.

## Authority

- SRD 5.2.1 `rules-glossary.md`:778-782: *"This condition is cumulative. Each time
  you receive it, you gain 1 Exhaustion level. You die if your Exhaustion level is
  6."* *"When you make a D20 Test, the roll is reduced by 2 times your Exhaustion
  level."*
- C25 typed fact `glossary.exhaustion / d20_tests_affected`: `scaling`, basis
  `condition_level`, effect `d20_test`, direction `decrease`, `threshold` 0. The
  amount is read from the fact; no number is hard-coded.
- Certification: every `glossary.exhaustion` component is already governed for every
  operation through `capability.CONDITION_RECORDS`. A changed fact invalidates the
  certificate. No manifest change was needed.

## What changed

| Path | Before | Now |
| --- | --- | --- |
| `conditions.d20_reduction` (new) | n/a | Sums every Exhaustion instance's level, whether held (trait-sourced) or external (hazard). Returns `-amount × (level − threshold)`. Refuses an untyped fact (`missing_authority`) or a total level of 6 or more (`unsupported_capability`: death by Exhaustion is not executed here). |
| Character weapon attack (`attacks._conditions`) | Refused when the attacker **or the target** had Exhaustion | Adds the attacker's reduction to `breakdown["exhaustion"]` and so to `attack_modifier`. A target's Exhaustion no longer refuses and no longer changes the roll. This removes an over-refusal. |
| Creature attack (`creature_attacks`) | Refused (shared `_conditions`) | Keeps the printed `attack_bonus` separate from `exhaustion`. Both are added to the total, shown as separate roll modifiers and recorded as `exhaustion` in provenance. `visible_total` includes the reduction. |
| Saves (`saves.condition_modifiers` → `prepare`) | Refused | `condition_modifiers` returns the reduction as a fourth value. `prepare` adds `breakdown["exhaustion"]`, alongside the Aura of Protection hunk. |
| Death saves (`lifecycle`) | Refused | `PreparedDeathSave.exhaustion` joins the aura in the total. Natural 1 and natural 20 still use the die face. `provenance` includes `exhaustion` and `total`. |
| Checks and character Initiative (`checks._advantage` → `_prepared`) | Refused | `_advantage` returns the reduction as a third value. `_prepared` adds it to `bonuses`, which updates `breakdown` and `modifier`. |
| Creature Initiative (`encounters._creature`) | Refused | `modifier` = printed − reduction, with `breakdown["exhaustion"]`. `_identical` compares the breakdown, so an exhausted Troll never shares an unexhausted Troll's roll. |
| Creature contest (`contests._creature`) | Refused | Same pattern as checks: `modifier` and `breakdown`. |

Each shared reader now returns the reduction, and both Python unpacking and mypy
require every caller to accept it. A future caller therefore cannot silently drop
it. Speed was already per-level and cumulative across instances (`movement.under_conditions`);
it is unchanged and is covered by a regression test.

## Evidence (focused diagnostics only; not acceptance or full-gate evidence)

`tests/pipeline/rpg/test_exhaustion_d20.py` (12 tests) runs on the C25 binding
(`real_index()`):

- unexhausted reduction is 0; level 1 is −2; level 3 is −6
- held level 1 (`source = monsters.troll.troll/traits`) plus external level 2
  (`glossary.dehydration`) gives −6, and Speed 30 becomes 15 ft
- total level 6 refuses (`unsupported_capability`)
- controlled negative: removing `d20_tests_affected` from the index refuses an
  exhausted subject (`missing_authority`), while an unexhausted subject is still 0
- Troll Rend (+7): exhausted total = unexhausted − 2. Provenance records
  `exhaustion: -2`. At the target's AC, the same face hits unexhausted and misses
  exhausted. A natural 20 is still `critical_success`; a natural 1 is still a miss.
- Troll Constitution save: `breakdown["exhaustion"] == -2`, modifier −2
- Troll Initiative: modifier −2, separate group; two unexhausted Trolls still group
- Wizard club attack against a Wolf (AC 12): face 11 hits at total 12 unexhausted and
  misses at total 10 exhausted. A natural 20 still crits.
- Wizard attacks an exhausted Troll at face 19: both the exhausted and unexhausted
  attacks hit with the same total and the same sheet-effect targets, so the damage path
  runs. There is no `exhaustion` key.
- Delivered record (`adapter.resolve_roll`) for a fixed-DC check at level 2: the total
  is reduced by 4 and the provenance breakdown records `exhaustion: -4`.
- Dying Wizard death save, face 10: success at total 10 unexhausted and failure at
  total 8 exhausted. A natural 20 still regains Hit Points.

Updated assertions (formerly refusal tests): `test_bounded_checks.py::test_exhaustion_reduces_the_check_total_by_two_a_level`,
`test_saves.py::test_exhaustion_reduces_the_save_and_unrecorded_conditions_are_missing_state`,
and `test_auras.py` (the `condition_modifiers` 4-tuple).

Runs on the working tree (C25, `venv/Scripts/python.exe`, `scripts/run_focused_tests.py`):

- 170 tests: `test_exhaustion_d20`, `test_saves`, `test_bounded_checks` and `test_auras`.
  169 passed; 1 failed because of a test bug (two Troll ids). The bug was fixed, and
  the file was rerun: 12 passed.
- 228 passed: `test_creature_attacks`, `test_weapon_attacks`, `test_encounters`,
  `test_contests`, `test_zero_hp_lifecycle`, `test_initiative_roster` and
  `test_exhaustion_d20`.
- 293 passed after the review fixes: `test_exhaustion_d20`, the check node above,
  `test_ac1_contributor_comparison` and `test_save_contributor_discovery`.
- `mypy` passed on the 8 touched source modules against the final tree, after the
  peers' Magic Resistance and Fighting Style edits. `black` and `ruff` passed on
  touched source and test files.
- Shared hunks reviewed. In `saves.prepare`, the peer's `magical` parameter and
  Magic Resistance calls come before `condition_modifiers`. My reduction comes before
  the Aura of Protection block. In `attacks.prepare`, the peer's `breakdown["archery"]`
  and my `breakdown["exhaustion"]` both feed `attack_modifier`. No caller of the old
  3-tuple or 2-tuple remains in `src/` or `tests/`.
- Governance: `capability.py`:1425 yields `CONDITION_RECORDS` unconditionally for
  every operation. That covers weapon and creature attacks, saves, death saves,
  checks, Initiative and contests.
- Git reads (`git diff`, `git status`) and the Graphify refresh/query were denied in
  this session. These results come from an uncommitted working tree and are not
  pinned to a revision. Hunks are attributed by reading the files, not from git.

## Not done / open

- The full `pytest` suite with coverage, full `mypy src/`, CI and Codex review were not
  run for this change.
- Delivered-turn witnesses (issue §Delivery: "require an ordinary-turn regression
  when that refusal is lifted"):
  - The weapon attack, the creature attack and the check have adapter `resolve_roll`
    witnesses.
  - Saves (a causing operation), death saves and Initiative are proven only at
    `prepare`/`roll`. Encounter start and the Turn are not covered. A full Turn with
    reload is not witnessed on any path.
  - The Troll cannot gain Exhaustion in play until the troll session's severance lands
    (C26 `creature_limb_severance`). That session should add the turn-level witness:
    sever a limb, then the exhausted Troll attacks on its next turn.
- Reading taken: a death save is a saving throw, so it is a D20 Test
  (`rules-glossary.md` D20 Tests). The reduction applies, which is unfavourable to the
  player but follows the SRD.
- Total Exhaustion level 6 (death against Regeneration's "dies only if") still refuses.
  It remains an Owner reading under the troll contract.
- Peers: the troll contract §4's first bullet ("D20 Test reduction is still
  refused") is now obsolete. AC1 contributor and inventory rows for
  `glossary.exhaustion/d20_tests_affected` (checks, saves, attacks and Initiative)
  should link this evidence. That is inventory work, which was not done here.
- Other D20 paths that never refused Exhaustion and do not read conditions were not
  audited beyond the `effective(` callers. Passive scores and Grapple or Shove escapes
  are examples.
