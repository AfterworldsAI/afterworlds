# CRD Issue 15d (#231) M1 combat styles: inventory migration C25 → C26

This directory holds a prepared tool and its reviewed data. It writes no
inventory. It accepts, closes, credits, publishes and activates nothing, and
no Owner approval is recorded or implied.

* **Base:** `ee8e56a7` (#258), on `crd-15d/m1-combat-styles`.
* **Target:** the recorded and selected C26:
  * file `srd-5-2-1-corpus-8781d4e0-a3b-c26.json`;
  * sha256 `66910f56…9440`;
  * projection `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`;
  * schema 38;
  * `capability.CERTIFIED_RELEASE` is C26's (`../m1-c26-cert/`).
* **Simulation** (kept, not evidence): the C26 preview (sha256 `0256ded8…`)
  on the C25 projection.

## Files

* **`refresh.py`** is the tool. Modes: `--dry`, `--collect`,
  `--simulate [--collect]`, and no flag for the real run (the Owner's).
  * It always reads `BASE`'s inventory and AC1 catalogue through `git show`.
  * **Step 1, recording:** the header, the pinned generated moves, proof
    rebinding, and the label move C25 → C26.
  * **Step 2:** the integrated-play refresh (`../m1-integrated-inventory/`),
    run **unchanged** on this batch's data. The repair refresh's chain is
    carried by path.
  * **Step 3, transitions:** each `TRANSITIONS` row must be guarded at
    `BASE`, carry a reason, carry new witnesses (`ADDED`), and state an
    `Open:` residual. It then moves `guarded_refusal → open`. No other
    disposition may differ from `BASE`.
* **`styles_refresh.py`** holds the reviewed data. It also holds `PENDING`;
  the no-flag run refuses while `PENDING` is non-empty.

## What moves (real `--dry` on the recorded C26)

* **Header:**
  * oracle file, sha and projection become C26's;
  * schema `-37` → `-38`;
  * adapter `15b-d20-25` → `-26`;
  * manifest `-18` → `-19`;
  * one exclusion is narrowed (a typed Loathsome Limbs' Troll Limb).
* **Generated fields:**
  * The 15 components C26 types have their digests pinned old → new. The
    simulated pins reproduced on the recording.
  * Six rows gain only `end_turn` in `certificate_inputs`.
  * `glossary.magical_effect/magical_effect` gains only `creature_attack`,
    `creature_save_effect` and `weapon_attack`.
* **Transitions, verified against `ee8e56a7`.** Two rows move
  `guarded_refusal → open`; none close:
  * **`feats.archery/archery`:** Archery is typed and executed where its
    clause applies, so the holder-wide refusal no longer describes play.
    * Partial proof: 15 `test_fighting_style_play.py` IDs on the selected
      C26 (one, the reader bypass, a declared diagnostic), plus 6 traced
      negatives in `test_fighting_style_controls.py`.
    * Open: no Paladin or Ranger attack; an ASI-slot pick refuses by name.
      The sheet choice and replacement are witnessed on the feature rows.
  * **`monsters.troll.troll/traits`:** Loathsome Limbs is typed and
    executed, and the Slashing hold re-arms only on an untyped binding.
    * Partial proof: 49 `test_troll_limbs.py` IDs, the delivered Turn, two
      `test_prose_holds` Troll nodes and three `[untyped-*]` Longsword Turns.
      Ten limb IDs are declared override or shape negatives.
    * Kept, same IDs, restated by the AC1 owner for C26 (rolling and
      tallying, with the C25 hold kept as a control): the
      `test_m1_contributor_turns` Longsword cases and three
      `test_regeneration` Slashing cases.
    * Dropped: `test_prose_holds…[target2]`, which its owner removed (the
      assertion moved to the two new nodes).
    * Executed, not open: a severance to Exhaustion 6 kills no Troll.
      Regeneration's "dies only if" is the specific rule that supersedes the
      general one (`playing-the-game.md`:105), and the case is unreachable in
      play.
    * Open:
      * The limb uses the printed 14 HP, gets no map token, and Troll Spawn
        is not executed.
      * The delivered Turn's binding and authority index are rig stand-ins.
  * Result: guarded 88, open 5715, rows 5803.
* **Minted partial, staying open:**
  * `glossary.exhaustion/d20_tests_affected`: 13 IDs, plus AC1
    `exhaustion_d20`.
  * `feats.defense/defense`, `feats.great_weapon_fighting/…` and
    `feats.two_weapon_fighting/…`: play IDs, plus the new AC1 keys of the
    same names.
  * The Fighting Style feature and option rows, from the real C26 sheet
    evidence (`../m1-styles-sheet/evidence.md`: `test_fighting_style.py` 23
    passed, the HTTP test 1 passed). They are traced clean.
    * Fighter `fighting_style`: 14 service IDs, including the C25-by-path
      control, plus HTTP.
    * Champion `additional_fighting_style`: 2 service IDs plus the play
      certification test.
    * Paladin `fighting_style`: 6.
    * `blessed_warrior`: 2.
    * Ranger `fighting_style`: 1.
    * `druidic_warrior`: 1.
    * Open on each:
      * no Paladin or Ranger level gain is admitted;
      * no Paladin or Ranger attack or AC is witnessed;
      * the Warrior cantrips are not cast;
      * a first Fighter level as a new class stays refused.
  * The four `feats.*/category` rows: the unmade-style offer, the "not a
    Fighting Style feat" refusal, and HTTP. Open: an ASI-slot pick refuses by
    name.
* **AC1:**
  * New linked keys: `exhaustion_d20`, `defense`, `great_weapon_fighting`,
    `two_weapon_fighting`.
  * New controls: `test_bypassing_the_exhaustion_reduction_is_reported`, and
    `test_bypassing_the_fighting_styles_is_reported` (which also covers
    archery).
  * Stated unlinked, for a later refresh: `base_armor_class` (a three-row
    base AC group) and `rage_damage` (a guarded Rage row this batch does not
    change).
  * Each linked key's sentence is regenerated from the working catalogue, so
    an AC1 change needs only a new `--dry`.

### Unlinked, stated

* The schema-38 payload tests (representation only), `test_c26_certification.py`,
  the 0061 migration, and Exhaustion's Speed regression.
* `test_magic_resistance.py` and the three `magic_resistance` AC1 controls
  (a creature trait group).

## Fighting Style positives and controls (22 Dec)

C21's tracer is static and name-based. `untyped_index()` rebuilds the index
(`test_rage._with_facts`), and characters were built through `_styled`,
which defaulted to it. That tainted every style test, positives included.
The split:

* **`test_fighting_style_play.py`:** every character is built on the
  selected C26 (`c26_index()`, which asserts the contract facts). The tracer
  reports 37 of 37 clean.
* **`test_fighting_style_controls.py`** (new): `untyped_index()`, the
  rewritten-shape cases, and the C25-as-recorded refusals and inapplicable
  plays. Each gets its `untyped` fixture or a rewritten fact. The tracer
  reports 22 of 22 injected, and all 22 are declared in `NEGATIVES`.
* No assertion was dropped:
  * The untyped halves of the old binding test and the value test became
    `test_the_untyped_binding_types_no_style_fact` and
    `test_an_untyped_binding_reads_no_style_value`.
  * The Two-Weapon Fighting "already in" case now runs on C26 and has an
    untyped twin.
* `test_removing_the_style_reader_is_detected` is a monkeypatched bypass
  the tracer can't see, so it is declared in `DIAGNOSTICS`.
* Focused run, both files: 59 passed.

## Results (22 Dec, combined tree, one process each)

```
venv\Scripts\python.exe review-15d-m1\m1-styles-inventory\refresh.py --dry
  -> 16 rows touched; archery, troll rebound and transitioned; linked 1688;
     stale control ok; inv.check ok; guarded_refusal 88, open 5715;
     pending 0; wrote nothing
venv\Scripts\python.exe review-15d-m1\m1-styles-inventory\refresh.py --collect
  -> all 1688 linked IDs collect; wrote nothing
```

`PENDING` is empty:
* The Troll suites: 50 passed (`../m1-troll/`).
* The AC1 catalogue and comparison: `ac1.md`.
* The restated Troll witnesses: 11 passed (my focused run).
* The Fighting Style sheet and HTTP tests: 23 and 1 passed
  (`../m1-styles-sheet/evidence.md`).

The no-flag run (the Owner's) runs every linked ID once and then writes.

## Open, reported

* **No row is playable.** M1 closes no row.
* **ASI-slot Fighting Style feats** refuse by name (sheet-legality owner).
* **`monsters.troll.troll_limb`** stays open and unproved.
* **Stale lines in `docs/architecture/issue-15d-srd-playability.md`** (for
  its owner): 2970, 2997, 3040-3041, 3059-3060, 3067-3068.
