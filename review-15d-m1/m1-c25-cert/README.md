# CRD Issue 15d (#231) M1: C25 certification integration (award, auras, Mindless Rage)

Branch `crd-15d/m1-inspiration-c25`, base `fb8428f3` (#254 merged). This
folder is evidence, not acceptance. It makes no git writes and closes no
inventory row. It records, accepts, publishes and activates nothing.

C25 was recorded and selected in the worktree by the recording worker, on
Codex's authorization (oracle sha `f0bb90a4…`, projection `bca371d8-…`).
The user then authorized this slice (2026-12-18) to do three things:
* fix the aura reader's certification, limited to authority checks in
  `auras.py`;
* move `CERTIFIED_RELEASE` and the award pin to C25;
* verify the integrated recertification.

That authorization covers worktree selection only. There is no production
activation.

## Summary

* **Award certification.** The GameMaster's Heroic Inspiration award has a
  pinned rule set: `capability.AWARD_RULES` / `AWARD_FINGERPRINT` /
  `certify_award`.
  * It follows the fall precedent: a code-owned record under no operation.
  * No `Operation` is added, and no operation's governing set or fall pin
    moves.
  * The award worker's `inspiration.award` calls `certify_award` first.
* **Aura reader certification (blocker 2): fixed** in
  `auras.executable`.
  * A held feature executes only if its record passes the shared subject
    rule, `certify_template`: no override supplied, replaced or suppressed
    any part of it. This is the same rule `save_bonus`, `rage` and every
    other per-subject read use. No new checker is added.
  * The reader does not re-check the release. Each operation certifies the
    release once (`certify`, `certify_fall`, `certify_award`), and the
    normal loader binds only a ready release of the same package.
  * Only then is it compared to its C25 shape.
  * Expansion gates Protection at 18, and Protection gates Courage and
    Devotion.
  * A feature that is not certified is not executed. Every existing hold
    that refuses an unexecuted feature then refuses it wherever it could
    change the outcome, before any die or effect.
* **`CERTIFIED_RELEASE` → recorded C25** (projection `bca371d8-…`, same
  package and release).
  * `AWARD_FINGERPRINT` → `e57636d0…52da`.
  * No operation or fall fingerprint moved.
* **Versions.** `MANIFEST_VERSION` moves `-17` → `-18` and
  `ADAPTER_VERSION` moves `-21` → `-22` (`-17` and `-21` are on `main`).

## Decision: how the award is certified

The award reads two shared rules: the award itself and the limit of one. A
new `Operation` would change the manifest boundary (the GameMaster names no
operation; the occasion is latitude), and that would need an ADR.

The adopted reading is therefore the fall's
(`../m1-playtest-cert/README.md`): a pinned component set, hashed as an
operation's is. `certify_award` checks the release, then the fingerprint.
It shares `_certify_pinned` with `certify_fall`, whose output and refusal
text are unchanged.

**No ADR**: the boundary has not changed.

| Set | Components | C24 pin (untyped) | C25 pin |
|---|---|---|---|
| `heroic_inspiration_award` | `play.d20_tests/gaining_heroic_inspiration`, `play.d20_tests/only_one_heroic_inspiration` | `3579333e…5406` | `e57636d0…52da` |

The aura and Mindless Rage features are per-subject class-feature records,
and no shared set governs them
(`test_no_shared_set_governs_an_aura_or_mindless_rage_record`). Their
admission is per read, in `auras.executable`, never a pin.

## Decision: drop, not raise

The uncertified feature is dropped from `executable`. It does not raise in
`typed`.
* An earlier variant that raised over-refused: an overridden Courage
  refused a Paladin 18's Wisdom save that Courage cannot change.
* Certification is checked before shape. An override that reshapes a
  payload is not this authority's shape to name, so it is dropped like any
  other override. A malformed payload with no override still refuses by
  name.

## Read paths closed (all via `auras.executable`)

| Read | Where | Uncertified feature → |
|---|---|---|
| Own save bonus (Protection), Expansion gate at 18 | `saves.refuse_contributors` / `prepare` → `save_bonus` | the held Protection is unexecuted, so the save refuses before any die |
| Covered ally's save, death save, Relentless Rage's save | `save_bonus` over `aura_cover` | no bonus. The service never covers with that holder: naming it refuses first (`check_auras`) |
| Named-holder guard | `bystanders.check_auras` / `_executed` | refuses `unsupported_capability`, naming the feature |
| Roller's own condition-ignoring aura | `bystanders.conditioned` | refuses |
| No-save Charmed/Frightened on the holder | `defense.condition_immune` / `refuse_feature_immunity` | refuses, naming the feature |
| Suppression of an ally's existing Charmed/Frightened | `conditions.effective` → `immune` | not suppressed |
| Mindless Rage Immunity | `immune` | refuses (as above) |
| Mindless Rage end on Rage entry | `mindless_entry` (and `rage.resolve`'s `certify_template`) | refuses before any effect; with nothing recorded to end, nothing refuses |
| Falls | `bystanders.fall_auras` refuses any placed holder by what it holds. The mover's own Immunity goes through `condition_immune` | already safe / closed by the same call site |

Not done here: recording an Immunity digest where an Immunity or a
suppression changes an outcome (`immune()` returns a bool). That is
provenance, not admission, and is left to the auras worker or a follow-up.

## Recertification on recorded C25

| Script | Compares | Result |
|---|---|---|
| `recert/governing_components.py` | head vs `fb8428f3`, both on the selected recorded C25; 25 executable operations, 3 fall sets, the award set. Requires `CERTIFIED_RELEASE` to equal the selected binding and to be a C24 → C25 step | operation and fall fingerprints moved: **none**; pins differing: **none**; **passed** (`governing-components-c25.json`, sha `66853de5…10c3`) |
| `recert/c25_preview_delta.py src --oracle …-c25.json` | C24 (read by path) vs recorded C25 | **passed**: no operation or fall fingerprint moved; components changed are exactly C25's six; award `3579333e…` → `e57636d0…`; template digests moved on the six records (`c25-recorded-delta.json`, sha `2ea94bd0…3e01`) |

`governing-components.json` is the earlier run of the same check on C24,
before C25 was recorded and selected. `c25-preview-delta.json` is the
pre-recording preview run.

**The probe (`probe/`) is historical, pre-fix evidence and is not
rerunnable against this tree** (see its header).
* It ran in a head-sandbox snapshot: `inspiration.py` `99c97e76…` (with
  `_BY` / `awarded_by`), the pre-fix `auras.py` `784c2aaf…`, and C24
  selected.
* Results: as-is, 26 of 193 rows diverge; with `--simulate-fix`, 0.
* Its 10 "another release" rows fed a reader a synthetic binding directly.
  That is not a live mixed-SRD path: the normal loader binds only a ready
  release of the same package, and the operation certifies the release
  before any reader.

The shipped fix keeps the simulated override admission
(`certify_template`). It adds the certified-before-typed order, and it
drops the per-reader release check because it duplicates the operation's.
The tests below cover the override rows on recorded C25.

## Tests (focused diagnostics only; coverage off; not acceptance)

`tests/pipeline/rpg/test_award_aura_certification.py` (26 tests):
* award:
  * the certificate on the certified release;
  * membership;
  * an override of each rule;
  * removal;
  * another release;
  * an unread-rule control;
  * the fall message;
* no shared set governs an aura record;
* on recorded C25:
  * every feature executes on the certified release;
  * an override of each paladin feature drops only it and what rides on it;
  * a record-level override, and a removed component;
  * an override that reshapes the payload is dropped, while the malformed
    payload without an override refuses;
  * an overridden Protection refuses the holder's save;
  * an overridden Courage or Devotion refuses its no-save condition;
  * an overridden Courage does not suppress an ally's Frightened;
  * a named holder with an overridden Protection or Courage refuses the
    ally check;
  * an overridden Mindless Rage refuses its Immunity and its entry end;
  * Relentless Rage's save takes no overridden covering aura;
* over-refusal controls:
  * an unrelated override leaves every aura executed;
  * an overridden Courage leaves a save it cannot change;
  * an overridden Expansion at 17 changes nothing.

**Mutation check** (`.claude-pr/m1-award-scratch/mutation_certified.py`,
`_certified` forced true): it ran on the 27-test version. 14 aura controls
failed and the 13 award and over-refusal controls passed, so the controls
test the fix. One of the 14 was the synthetic another-release aura test,
removed since; the remaining 13 override controls are unchanged. The
mutation was not rerun after that removal.

`tests/pipeline/rpg/test_certification.py` moved to C25:
* C24 is now a superseded release, refused on every executable operation;
* the C24→C25 stale-record set is the six records;
* the selected-release and contest tests now pin C25.

**Runs** (shared tree, recorded C25 selected; focused, coverage off):

1. **Integrated run**, before the `test_certification.py` migration and
   before the per-reader release check was dropped: **647 passed, 34
   failed** in 12m47s. Files:
   * `test_award_aura_certification`, `test_fall_certification`,
     `test_bounded_checks`;
   * `test_order_bonus_turn`, `test_roll_source_turn`;
   * `test_auras`, `test_certification`;
   * `test_c24_certification`, `test_c23_certification`,
     `test_inspiration_award`.

   The failures:
   * 31 in `test_auras.py`, the fixture duplication described under
     Remaining;
   * 3 C24 pins in `test_certification.py`, migrated since.
2. **The migrated and adjacent `test_certification.py` nodes**: the C23 and
   C24 stale sets, superseded C23 and C24 on every operation, the selected
   C25 release, and the contest. **52 passed.**
3. **`test_award_aura_certification.py` after dropping the release
   check: 26 passed.**

Not rerun after the release-check removal: the rest of run 1. The removal
only stops the reader repeating a check the operation already made.

Static checks: Black and Ruff are clean on the changed files. `mypy`
(strict) is clean on `auras.py` and `capability.py`.

## Remaining (owned elsewhere; see `.claude-pr/m1-award-scratch/cert.md`)

* **`tests/pipeline/rpg/test_auras.py`** (auras worker): 31 tests fail on
  the shared tree. The cause is that `c25_index()` overlays C25 facts on
  `real_index()`, which is now recorded C25, so the facts are duplicated
  and refused as malformed. These are fixture failures, not a certification
  regression.
* **`test_inspiration_award.py:66`** (award worker) still names the C24
  projection. It passed in the integrated run.
* **`test_srd_inventory.py:161`** and the inventory rebind to `-22`/`-18`
  and C25 (inventory owner).
* `ci_test_shards.py` weight for the new test file; detect-secrets
  baseline entries.

## Not claimed

* the full suite, coverage, `pip-audit`, `detect-secrets` and CI;
* Codex review, row closures, M1 exit and Owner acceptance;
* publication and activation;
* the Graphify refresh, which was denied in this non-interactive session.
