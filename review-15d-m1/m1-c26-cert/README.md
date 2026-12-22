# CRD Issue 15d (#231) M1: certification for combat styles (Fighting Style, Loathsome Limbs, Exhaustion, Magic Resistance)

Batch `crd-15d/m1-combat-styles` on base `ee8e56a7`, which is on
`origin/main` with `15b-manifest-18`/`15b-d20-25`. This folder is evidence,
not acceptance:
* it makes no git writes and closes no inventory row;
* it records, publishes and activates nothing.

C26 was recorded and selected in the worktree by the recording peer
(`.claude-pr/m1-styles-scratch/record.md`; oracle
`srd-5-2-1-corpus-8781d4e0-a3b-c26.json`, sha `66910f56…9440`, projection
`e2a302e9-ace9-542f-93cb-ba29ed6a16ca`, the same as the preview's). This
session verified the selection (the selected `real_index()` binds
`e2a302e9-…`; the file hash matches), then moved `CERTIFIED_RELEASE` to it.

## What moved on this head

| Item | Change |
|---|---|
| `CERTIFIED_RELEASE` | recorded C25 (`bca371d8-…`) → recorded C26 (`e2a302e9-ace9-542f-93cb-ba29ed6a16ca`), same package and release version. A story bound to C25 is refused on its projection by every operation (`test_the_superseded_c25_successor_is_refused`) |
| `MANIFEST_VERSION` | `15b-manifest-18` → `-19` |
| `ADAPTER_VERSION` | `15b-d20-25` → `-26` |
| `end_turn` governing set | gains `glossary.bloodied/bloodied`, `play.damage_and_healing/{bloodied,hit_points,temporary_hit_points}` (the Bloodied predicate `troll_limbs.at_turn_end` reads), `monsters.parts_of_a_stat_block/hit_points` (the limb's printed Hit Points, `_limb`) and `play.combat/initiative_order` (`place`). It is its own set: `_TURN_PROCEDURE`, which `begin_turn` and the death save share, is unchanged |
| `end_turn` pin | `ae8ed90a…` → `a684461aedb5f86671127cbf90603256a6c32a87b8d6643d3376e3bdb3f7132f` |
| `weapon_attack`, `creature_attack`, `creature_save_effect` governing sets | each gains `glossary.magical_effect/magical_effect` (`_MAGICAL_EFFECT`): Magic Resistance applies only against a magical effect, and these three routes classify the forcing effect (`saves._creature_trait`'s `magical`). The rule was prose-bound and governed by nothing |
| Their pins | `weapon_attack` `cbd21f92…` → `d62c73ee…e093`; `creature_attack` `c0dda414…` → `4f15efae…ca02`; `creature_save_effect` `5859189f…` → `74b4748a…452d` |
| Exclusions | a typed Loathsome Limbs' Troll Limb is removed from "a creature's creation" |
| Every other operation, fall and award pin | unchanged |

**These are the only dependency changes.** The four pins moved with the code
(on C25 and C26 alike). The C26 data moved no pin: its 15 facts sit on nine
per-subject records (the Fighting Style feats and choices, the Troll), which
no shared set governs and which readers certify per subject.

**Why the other tracks move no governing set:**
* **Exhaustion's D20 Test reduction** (`glossary.exhaustion/d20_tests_affected`)
  is a condition record that every operation and `fall_damage` already
  govern. Adding it again would change no rule and only re-pin every
  fingerprint.
* **The Fighting Style feats** are per-subject records, certified per read
  (`source:feats.<style>`).
* **Magic Resistance**'s own trait is on the saver's template, certified by
  `template_digests`; the per-effect magical label is the reviewed
  `prose_holds.MAGICAL_EFFECTS` code table. Only the shared Magical Effect
  rule needed governing (above).

## Recertification

| Script | Compares | Result |
|---|---|---|
| `recert/governing_components.py` | head vs `ee8e56a7`, both on the selected recorded C26. Requires `CERTIFIED_RELEASE` to be the selected C26 binding and BASE's to be C25; the only governing deltas to be `end_turn`'s six additions and the Magical Effect rule on the three routes; every pin to equal its recomputed fingerprint; both versions moved | **passed**: fingerprints moved `creature_attack`, `creature_save_effect`, `end_turn`, `weapon_attack`; pins differing **none** (`governing-components-c26.json`, sha `506551ee…6efe`) |
| `recert/c26_preview_delta.py src --oracle …-c26.json` | recorded C25 (by path, sha `f0bb90a4…`) vs recorded C26, through this head's `capability.py` in shared `src` (schema 38 landed). Requires `CERTIFIED_RELEASE` to be C26's binding | **passed**: no operation, fall or award fingerprint moves, and every pin holds on C26. The changed components are exactly C26's 15 and the moved template digests exactly its nine records. No C25 digest of those records is stored in `src`/`tests` (`c26-recorded-delta.json`, sha `1e01c697…2509`) |

Earlier runs of the same checks, kept as history:
* `governing-components-c25.json` (`5c421ddb…`) is the same check on C25,
  before the selection, with the release unmoved;
* `c26-preview-delta.json` (`a1987a4d…e146`) is the prediction on the
  SIMULATED preview (`0256ded8…`), in the sandbox
  `.claude-pr/m1-repair-scratch/c26-head-sandbox-mr`. The older
  `c26-head-sandbox` and `-final` sandboxes are stale.

## Tests (focused diagnostics only; coverage off; not acceptance)

`tests/pipeline/rpg/test_c26_certification.py` (new):
* `end_turn` governs the six Limbs reads, and `begin_turn` and the death
  save do not take the creation or placement rules;
* an override of each of the six refuses `end_turn`; an unrelated override
  leaves it certified;
* every executable operation and `fall_damage` govern Exhaustion's
  reduction, and an override of it refuses a check;
* exactly the three Magic Resistance routes govern the Magical Effect rule;
  an override of it refuses those three and leaves `fixed_dc_check` and
  `end_turn` certified;
* no operation, fall or award set governs any of C26's 15 components.

`tests/pipeline/rpg/test_certification.py` moved to C26:
* C25 is now a superseded release (`C25_FILE`, `C25_ORACLE_IDENTITY`
  `64c513fe…`, `_superseded_c25_*`), refused on every executable operation;
* `test_only_the_nine_c26_records_are_stale_from_c25`;
* the C24 → C25 six-record test now reads C25 from its file;
* the selected-release and contest tests now pin C26.

C25 literal pins moved where they meant "the selected release":
* `test_inspiration_award.py`: adds `C26_PROJECTION`. `c25()` and
  `c25_selected` keep their names, because four peer files import them; they
  are now the selected C26, which carries C25's award unchanged (the award
  pin `e57636d0…` holds). `test_c25_before_its_certification_is_refused`
  now moves the release to C26.
* `test_m1_c25_regressions.py`: `test_the_selected_release_is_c26`.
* `test_sunlight_determination.py` was already moved by the recording peer.

Kept on purpose (C25 used as C25):
* `test_certification.py` `C25_PROJECTION` (the superseded release);
* `test_troll_limbs.py:167` (C25 loaded by file, the negative control).

Other changes:
* version literals: `test_bounded_checks` (certificate),
  `test_order_bonus_turn` and `test_roll_source_turn`;
* `test_c24_certification.py`, two controls by design: `end_turn` now
  governs the Bloodied rule, and an override of it refuses `end_turn`. The
  death save is the remaining control.

**Runs on selected C26** (shared tree; one focused process at a time):

| Files | Result |
|---|---|
| `test_c26_certification`, `test_c24_certification`, `test_inspiration_award`, `test_m1_c25_regressions` | **62 passed** |
| `test_certification.py`: the C25 and C24 superseded matrices, the nine- and six-record stale tests, the selected C26 release, the contest | **52 passed** |
| peer consumers of `c25_selected`/`c25`: `test_heroic_inspiration_award_turn`, `test_award_interrupted_move_turn`, `test_heroic_inspiration_award_preference` | **25 passed** |
| `test_fall_certification` | **21 passed** |
| `test_award_aura_certification` | **26 passed** |

Black, Ruff and mypy (strict, `capability.py`) are clean on every changed
file.

**Reused from C25, not rerun on C26:**
* `test_certification.py` in full: **460 passed**, on C25 and before the
  Magical Effect change. Its C8–C23 superseded matrices were not rerun
  after that change. On C24 and C25 they pass (above).
* consumers on C25, before the Magical Effect change:
  * `test_troll_limbs`, `test_troll_limbs_turn` and `test_bloodied`: 64
    passed;
  * `test_exhaustion_d20`, `test_magic_resistance` and
    `test_fighting_style_play`: 97 passed;
  * services `test_fighting_style`: 21 passed;
  * `test_saves`: 8 passed;
  * `test_order_bonus_turn` and `test_roll_source_turn`: 6 passed.

## Open (owners; see `.claude-pr/m1-styles-scratch/cert.md`)

* **Recording owner (ingestion):**
  `test_heroic_inspiration_award_on_published_release.py:143,149` still
  asserts the published binding is `C25_PROJECTION`. Not run here.
* **Inventory owner:** `test_srd_inventory.py:162-164` and the inventory
  rebind. That includes versions, exclusions, `end_turn` on six rows, and
  the three Magic Resistance routes on `glossary.magical_effect`. No
  inventory test was run.
* **Runtime certification gaps (not fixed: outside `capability.py`):**
  * Troll and Troll Limb templates are not certified at `end_turn`;
  * a style's granting class feature record is not certified in play;
  * `encounters.py:527`'s comment is wrong about exhausted creatures never
    sharing a roll; the manifest text is correct.

## Not claimed

* the full suite, coverage, `pip-audit`, `detect-secrets` and CI;
* Codex review, row closures, M1 exit and Owner acceptance;
* publication and activation.
