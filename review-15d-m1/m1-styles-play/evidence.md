# Evidence: Fighting Style gameplay on selected C26 (21 Dec 2026)

These are focused runs only. They are labelled FOCUSED DIAGNOSTICS ONLY, run
without coverage, and are **not** acceptance or full-gate evidence. No git
writes were made.

## Binding

* Selected and certified projection: `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`.
  `CERTIFIED_RELEASE[2]` matches it, as observed by the flip probe
  (`FLIPPED e2a302e9-… True`).
* `test_fighting_style_play.c26_index()` returns `real_index()` itself, the
  recorded C26, with nothing injected. The module import printed
  `ok e2a302e9-…`.
* `test_the_typed_binding_is_the_contract_and_the_untyped_one_types_nothing`
  passed. It checks that the recorded C26 states exactly the schema-38
  facts of `contracts.md` rev 3 at:
  * `feats.<style>/<style>` and `/category`;
  * `classes.fighter.fighting_style/fighting_style`;
  * `classes.fighter.champion.additional_fighting_style/additional_fighting_style`.

## Runs (final tree)

| Command (`scripts/run_focused_tests.py`, with `--check` on the six changed source files) | Result |
|---|---|
| `tests/pipeline/rpg/test_fighting_style_play.py` | **53 passed** (108.7 s) |
| `test_rerolls.py::test_player_rolled_dice_pause_for_the_die_the_question_and_the_reroll`, `test_rerolls.py::test_an_aggregate_report_of_a_rerollable_pool_is_refused`, `test_rpg_action_routes.py::test_the_generated_contract_exposes_only_deliberate_player_shapes`, `tests/persistence/test_action_resolution_migration.py`, `test_reroll_turn.py::test_a_physical_pool_reports_each_face_and_its_reroll` | **13 passed** (142.3 s) |
| `ruff check` (six source files plus the test file) | clean |
| `mypy` (six source files) | clean |

Changed source files:
* `pipeline/rpg/grants.py`
* `pipeline/rpg/attacks.py`
* `pipeline/rpg/defense.py`
* `pipeline/rpg/steps.py`
* `pipeline/rpg/dice.py`
* `models/rpg.py`

There were two earlier attempts, both environmental:
* A collection `INTERNALERROR` ending in `MemoryError` inside pytest's
  traceback rendering. The module itself imported cleanly.
* A `MemoryError` importing `anthropic`.

Each was rerun unchanged and passed. On the first C26 run, one test failed:
`test_two_styles_apply_together`. A Champion 7's own weapon attack refuses
`classes.fighter.champion.improved_critical … not executable here`, which is
pre-existing and not a style issue. The test now reads that Champion's
Archery through `grants.fighting_style`, and exercises its Defense through
the real AC and an off-turn wolf bite.

## Pre-recording fallback removed (22 Dec, per `inventory-prereqs.md`)

`c26_index()` no longer has the `_with_facts` fallback. It asserts that the
selected `real_index()` types each `_C26` fact exactly once, equal to the
contract's value, and returns that index.

The contract test also asserts that its projection is `CERTIFIED_RELEASE[2]`.

The negative controls are kept:
* `untyped_index()`, the release with the style facts removed;
* the off-shape `_with_facts` variants in
  `test_a_typed_style_of_another_shape_refuses_naming_it`.

No test or parameter ID changed. The tracer was not touched.

| Command | Result |
|---|---|
| `scripts/run_focused_tests.py --check tests/pipeline/rpg/test_fighting_style_play.py tests/pipeline/rpg/test_fighting_style_play.py` | **53 passed** (45.5 s) |
| `ruff check` (same file) | clean |

## Old pending rolls (22 Dec, after the OOM restart)

| Command | Result |
|---|---|
| `scripts/run_focused_tests.py --check tests/ingestion/mechanical/test_pending_roll_old_snapshot.py tests/ingestion/mechanical/test_pending_roll_old_snapshot.py` | **4 passed** (417.3 s) |
| `ruff check` (same file) | clean |

Reachability was checked in `sequence.py`.
* The string comparison at `:1503` only meets a row this code wrote: a new
  row at `:1500`, or an adjustment rewriting the row at `:1334` before
  `_commit_run`.
* `consume_roll` consumes the row first, and `checkpoint` never replays.

Old stored JSON reaches only parsed-model comparisons, in
`steps.SequenceDice._draw` at `:416` and `:431`.

The regression ran on a store-backed sequence. Each case rewrites the stored
JSON of a club attack's pending row (no source change):
* **Old shape (`faces_counted` removed):** the instruction is still readable,
  and the roll, its damage and the resume all deliver; the audit total is 16.
* **Tampered:** `faces_counted` set true, a modifier value +1, or an old shape
  with `critical_on_success` set true. Each refuses
  `ActionSequenceIntegrityError`, and the revision, events and pending rows
  are unchanged.

The earlier runs below were not repeated (no source change since).

## What the 53 cover

* **Real C26 gameplay:**
  * Archery: +2 decides a hit; with Advantage; on a critical; not on a thrown
    Melee weapon or a melee attack.
  * Defense: +1 AC in armor, not with a Shield alone or unarmored; an
    off-turn bite's `dc` is the raised AC.
  * Great Weapon Fighting:
    * 1 and 2 count as 3, with the raw faces kept;
    * a critical 4d6 with Disadvantage;
    * a Versatile weapon only when held two-handed;
    * an aggregate total refused, while a single-die total is accepted.
  * Two-Weapon Fighting: the Light and Nick extra attack, both direct and as
    an ordinary turn; not read when the modifier is already added.
  * Two styles: a Champion 7.
  * Reader removal is detected.
* **Feature certification (cert.md #2):**
  * Archery's attack and Defense's AC certify three records: the feat,
    `classes.fighter.fighting_style` and `classes.fighter`. A creature bite
    records them as `target_source:*`.
  * The Champion's second style certifies its own feature plus the class.
* **Certification controls:**
  * An override of the style feature, of `classes.fighter` (the progression
    record) or of the feat refuses `INCOMPATIBLE_CERTIFICATION`, naming it.
  * An override of the other style's feat changes nothing.
  * With no style held, nothing is read.
  * In play, an overridden feature refuses the bow shot before any die and
    the armored AC. The club attack and the unarmored AC still play.
  * A Champion 6 citing Additional Fighting Style refuses
    `INVALID_SELECTION`.
  * Two styles on the Fighter's single feature refuse.
* **Untyped controls** (the selected release with the style facts removed):
  * Applicable cases refuse `MISSING_AUTHORITY` by name before any die.
  * Inapplicable cases play.
  * An invented style (a Wizard) refuses only where it applies.
  * An ASI-slot style refuses by name.
* **Raw player rolls:**
  * `SequenceDice`, run directly and then resumed with no dice drawn, on a
    hit (1, 2) and a critical (1, 6, 2, 4). The step keeps its raw faces and
    sum, and the instruction carries `faces_counted` and
    `raw_values_required`.
  * A browser-style `RawPlayerRollSubmission` of reordered faces is
    validated by `sequence._validate_roll` against the stored instruction,
    then resumed. The result keeps the player's faces as `damage_rolls`, with
    `damage_counted` floored to 3.
  * A `PhysicalAggregateRollSubmission` total is refused for GWF 2d6 and 4d6
    and accepted for GWF 1d10 and unstyled 2d6.
  * Only the GWF damage request is described with `faces_counted`; the
    attack roll and unstyled damage are not.

## Not run

* The whole inventory and certification suites, as instructed.
* The full weapon, creature-attack and mastery files. The style file drives
  the real attack, creature-attack and dice paths.
* The AC1 comparison: the AC1 peer owns its updates.
* Graphify.
