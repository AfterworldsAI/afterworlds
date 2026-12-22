# #231 M1: ordinary Magic Resistance (m1-magic)

**Status:** implementation and focused evidence on the uncommitted shared tree
(`crd-15d/m1-combat-styles`, HEAD `ee8e56a7`, peers' work in progress
alongside). Not committed, not full-gate evidence. No acceptance or closure is
claimed.

## What was wrong

"The <creature> has Advantage on saving throws against spells and other
magical effects" (`monsters-A-Z.md`:924, and 33 more stat blocks). C25 types
it as `creature_roll_modifier`, `applies_when.stated:
forcing_effect_is_a_spell_or_magical`, with the holder's own Advantage on every
save. `saves._creature_trait` refused every `stated` circumstance, so all 34
holders refused **every** save. That included nonmagical ones such as a
breath, a Topple and a death save under character treatment. The AC1 row
`magic_resistance` recorded this as an over-refusal.

## What changed

The rule needs no new data (C26 contracts §4); the reader now uses the
existing classification.

| Where | Change |
| --- | --- |
| `saves.prepare`, `_creature`, `refuse_contributors`, `_creature_traits`, `_creature_trait` | New `magical: bool \| None = None`. On `forcing_effect_is_a_spell_or_magical` (no other predicate field set), `True` gives Advantage, `False` means the trait does not apply, and `None` keeps the refusal by name. Every other contributor is still read (conditions, sunlight, Bloodied, save overrides, Aura of Authority). |
| `creature_effects.prepare` | `magical = "<template>:<entry>" in prose_holds.MAGICAL_EFFECTS`. This is the same reviewed `magic_scan` classification that #258's Greater Magic Resistance narrowing uses (`rules-glossary.md`:1062). |
| `creature_attacks._check_rider` | Same, for an attack's rider save. |
| `attacks._mastery` (Topple) | `magical=False`. The weapon must be an `equipment.weapons` record, and an attacker with an equipped or attuned magic item refuses earlier in `attacks.prepare`. |
| `lifecycle.prepare` (death save) | `magical=False`. No effect forces a death save. |

Not changed:
* **`damage.py` Undead Fortitude and `rage.py`.** No Magic Resistance holder has Undead Fortitude, and Rage's saves are a character's. The default `None` would refuse if that ever changed.
* **Greater Magic Resistance** (`prose_holds.refuse_magic_resistance`). It still refuses a magical effect's save before the ordinary path.

## Evidence (focused diagnostics only)

`scripts/run_focused_tests.py`, venv Python 3.12, this worktree's `afterworlds`
(`src/afterworlds/__init__.py`).

**Final combined run** (after all edits and the peers' later changes to
`creature_attacks.py`, `test_magic_resistance.py` + `test_bloodied.py` + the AC1
nodes in item 2): **183 passed**. Items 1–3 give the content, from earlier runs.

1. **`tests/pipeline/rpg/test_magic_resistance.py`** (new) plus `test_bloodied.py`: **72 passed.** That was the first run. The file has since added the `begin_turn` witness below.
   * Membership: exactly 34 typed holders, 6 of them with Legendary Resistance, and the Rakshasa is not among them.
   * Each holder, parametrized: `magical=True` gives `2d20kh1` with Magic Resistance as the only Advantage source. `False` gives `1d20` with the same modifier. `None` refuses. The Legendary Resistance holders refuse naming Legendary Resistance under `True` and `False`.
   * Interactions:
     * Restrained's Disadvantage cancels the Advantage on Dexterity but not on Constitution.
     * Paralyzed's automatic failure is kept beside the Advantage.
   * Production routes:
     * The Third Roar on a Vrock requests `2d20kh1`, with raw rolls `[3, 18]` recorded and Magic Resistance in the provenance.
     * The same roar on an Ogre requests one die.
     * The wyrmling's breath on a Vrock requests one `1d20`.
     * Topple on a Vrock (prone on a 1, not on a 20) requests two `1d20`.
     * A Ghoul's Claw rider on a Vrock requests no `2d20kh1` and applies Paralyzed.
     * The Vrock's death save under character treatment is `1d20`. It refused before this change.
     * Through the adapter's `begin_turn`, that Vrock's death save produces a `death_saving_throw` record: a success, no Advantage sources, and a `death_state` of 1 success.
2. **AC1 catalogue and controlled negatives** (`test_ac1_contributor_comparison.py`): **111 passed** across the selected nodes. `magic_resistance` now has 4 cases:
   * [0] applicable: Third Roar on a Vrock, `executed`, showing `monsters.vrock.vrock/Magic Resistance`;
   * [1] inapplicable: a breath on a Vrock, `silent`;
   * [2] applicable: the bare seam, unestablished, `refused_naming`;
   * [3] applicable: Third Roar on a Balor, `refused_other`, masked by `Legendary Resistance`.

   Each controlled negative is reported by `compare`:
   * Dropping the roar's label is reported as an omission at [0].
   * Labelling the breath magical is reported at [1] as executed where silent was expected.
   * A blanket grant (the reader ignores the classification and always grants) is reported at [1] and [2].
   * A silent disregard (never grants) is reported as an omission at [0].
3. **Adjacent suites:** the whole AC1 file plus `test_prose_holds`, `test_saves`, `test_masteries`, `test_creature_effects` and `test_creature_attacks` gave **387 passed**.
4. **All holders through production routes** (`sweep.py` writes `sweep.out`; 34 × 4 routes):
   * **27 holders:** the Third Roar requests `2d20kh1` with Magic Resistance named. The breath requests `1d20`, Topple requests `1d20` for the attack and `1d20` for the save, and the death save is `1d20` with no Advantage.
   * **6 Legendary Resistance holders** (Balor, Mummy Lord, Pit Fiend, Solar, Tarrasque, Unicorn): every route refuses naming `Legendary Resistance (a save override)`.
   * **Archmage:** the roar, breath and Topple refuse naming its `conditional defense (condition_immunity)` in the damage path (`defense.py`:793). Its death save is `1d20`.
5. **Ruff** on the touched source and test files and **mypy** on the 5 touched source files: clean. **Black:** unchanged.

## Open, for the Owner or later work

* **Legendary Resistance** (6 holders) still refuses every save. It is an unexecuted save override, a separate AC1 row (`legendary_resistance`), and outside this scope.
* **The Archmage's conditional condition immunity** ("Charmed (with Mind Blank)" class) refuses damage of every type. `CreatureConditionalDefenseFact` with `damage_type=None` matches any damage. This is a possible sibling over-refusal in `defense.py`. It is not fixed or classified here.
* **No spell or magic-item route exists.** When one lands, it must pass `magical=True`. Omitting it leaves `None`, which refuses by name rather than dropping the Advantage. The architecture doc's M3 note ("must call `refuse_magic_resistance`") applies too.
* **Versioning and records.** The runtime behaviour changed, so by `capability.py` precedent `ADAPTER_VERSION` should move and recertification should be run. Neither was done here, as instructed. Also not done:
  * `ac1_contributors.json`'s inventory consumers were not re-run;
  * the inventory's `magic_resistance` row stays `AC1_OPEN` as a creature trait group (`m1_dispositions.py`:324);
  * two lines in shared architecture documents are now stale and need reconciling by their owners: "ordinary Magic Resistance, which refuses every save for 34 holders" (`issue-15d-srd-playability.md`:3060) and "Same family, not assigned here: ordinary Magic Resistance (34" (`issue-15d-ac1-contributor-comparison.md`:1253).
* **Inventory readers.**
  * `srd_inventory.py`:505 reads `creature_roll_modifier` only for initiative contexts (`checks.initiative_contexts()`), not saving throws, so this change does not touch it.
  * No script reads the AC1 row's `guard`.
  * `m1-contributors/inventory/migrate.py` copies `finding` only for credited rows, and `magic_resistance` credits nothing.
* **Not run:** the full suite with coverage, pip-audit, detect-secrets, CI and Codex review.
