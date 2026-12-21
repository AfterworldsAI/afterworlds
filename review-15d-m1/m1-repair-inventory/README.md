# CRD Issue 15d (#231) M1 contributor precision and choice repair: versions, certification, inventory

* **Branch:** `crd-15d/m1-contributors-and-repair`, on `0eecdc10` (#257 merged).
* **Release:** the selected, recorded C25, unchanged.
* **Scope of this note:** it accepts nothing and closes, credits, mints a
  playable claim for or transitions no row. It publishes and activates
  nothing.
* **Peer work it integrates** (working tree on `0eecdc10`):
  * m1-precision (AC1): the over-holds on `relentless_endurance`,
    `death_burst` and `greater_magic_resistance` made precise, with the
    reviewed `magic_scan` (`tests/pipeline/rpg/ac1_contributors.json`,
    `test_ac1_contributor_comparison.py`, `test_prose_holds.py`);
  * `../m1-choice-repair/README.md` (AC2): Order-role cantrip repair, Weapon
    Mastery legality, Fighting Style feat provenance;
  * a peer's play change in `grants.py`: `mastery_kind_refusal` takes the
    character and admits a weapon it is proficient with. Setup, the sheet,
    its repair and play now judge a kind by that one predicate, so the
    Paladin's, Ranger's and Rogue's Weapon Mastery is asked and played. The
    play witnesses are in `test_mastery_legality.py`.

## Versions and certification

* **`ADAPTER_VERSION`:** `15b-d20-24` → `15b-d20-25`. `-24` is on `main`,
  and runtime behaviour changed:
  * the Orc's damage bound on another character's weapon attack;
  * Death Burst under character treatment, including its death save;
  * Greater Magic Resistance on labelled magical entries only;
  * the cantrip repair;
  * Weapon Mastery and feat-source judging at setup, revision and the
    sheet;
  * proficiency-based mastery kinds admitted in play.

  `capability.py` records this (comment updated for the `grants.py` change).
* **`MANIFEST_VERSION`:** stays `15b-manifest-18`.
* **Pins:** the three adapter pins move to `-25` (`test_order_bonus_turn.py`,
  `test_roll_source_turn.py`, `test_bounded_checks.py`).
* **Recertification:**
  `venv/Scripts/python.exe review-15d-m1/m1-repair-inventory/recert.py`, the
  integrated check, unchanged, against `0eecdc10`. It was rerun after the
  `grants.py` change.
  * **Result: passed.** No governing set, and no operation, fall or award
    fingerprint, moved. Every pin equals its recomputed fingerprint.
  * **Evidence reused, not committed again.** The written
    `governing-components.json` equals
    `../m1-damage-inventory/governing-components.json` except four fields:
    * `base`: `5d2d3a96` → `0eecdc10`;
    * `versions.base.adapter`: `-23` → `-24`;
    * `versions.head.adapter` and `award_rules.certified.adapter_version`:
      `-24` → `-25`.

    Every digest is the same, so the damage batch's file stands as the
    fingerprint record. This avoids a second set of secrets-baseline entries
    for identical hashes. A rerun writes the file here; do not commit it.
* **CI shards:** no weight change, and no measured time exists. The two new
  files (`test_mastery_legality.py`, `test_class_cantrip_repair.py`) are
  unlisted, at the 5 s default. The mastery file now runs DB-backed sheet
  and attack tests. Add a weight once CI or the linked run logs 30 s or more.

## Inventory (`refresh.py` + `repair_refresh.py`)

* **Tool:** the damage refresh's chain, loaded by path and unchanged, run on
  this batch's data. Input is always `0eecdc10`'s inventory and AC1
  catalogue.
* **Base:** 5803 rows, 1483 linked IDs, 90 guarded. **Header:** only the
  adapter version moves. Every proof is rebound to `-25`.
* **Carried, unchanged:** every earlier refresh's AC1 keys, controls,
  diagnostics, negatives and unlinked IDs. Nothing is dropped.
* **AC1:** only `relentless_endurance`, `death_burst` and
  `greater_magic_resistance` differ from `0eecdc10`, and no key is added.
  * Each linked key's sentence is replaced by the working catalogue's. This
    moves the Orc's: cases 7-8 are added and case 3 is relabelled.
  * The current cases and findings were rechecked against the Orc note and
    the restated `greater_magic_resistance` reason; both still hold.

| Row | Change |
|---|---|
| `character_origins.orc/relentless_endurance` | **Appended:** another character's weapon attack hands the hold its bound (a Club, 8: rolls at 9+ Hit Points, refuses at 8 or fewer). Every executable creature entry has a known most. **Linked:** <ul><li>the delivered-Turn and exact-bound tests (`test_prose_holds.py`);</li><li>`test_no_executable_creature_entry_has_an_unbounded_damage_term`;</li><li>`test_a_precision_refusal_rolls_no_die[relentless_endurance-8]`;</li><li>the AC1 control `test_unbounding_the_weapon_attack_restores_the_orc_over_refusal`.</li></ul> The two Vulnerable cases are **diagnostics**, because Vulnerability is simulated. |
| `classes.cleric.divine_order/thaumaturge` | **Appended and linked:** the 9 cantrip-repair tests (R1 in one request and through the sheet; double-knowing refused; Keep only where nothing else knows the cantrip; a role cantrip without the Order named). **Open, stated:** two identical faulty entries share one key. |
| `classes.fighter.weapon_mastery/weapon_mastery` | **Minted, stays open (partial):** <ul><li>choice legality: counts 3/4/6, any Simple or Martial kind;</li><li>the setup note, revision gate and sheet repair;</li><li>the play counterpart control: a chosen Club applies Slow (`test_a_fighters_choice_is_unchanged_control`).</li></ul> |
| `classes.barbarian.weapon_mastery/weapon_mastery` | **Minted, stays open (partial):** counts 2/4, Melee kinds only, the repair's remove-then-choose, and refusals. |
| `classes.rogue.weapon_mastery/weapon_mastery` | **Minted, stays open (partial):** <ul><li>asked from proficient kinds (a Rapier offered; a Greatsword or Longbow withheld);</li><li>the chosen Club applies Slow, and another choice is refused Slow before any die;</li><li>a kind without proficiency is named, refused in play and repaired;</li><li>an erased grant unseats its kind;</li><li>a wrong Martial grant is named once and repaired through the sheet with its kind;</li><li>a stale schema is refused in play and chosen again;</li><li>a stored Rogue chooses on the sheet and attacks with the choice.</li></ul> |
| `classes.paladin.weapon_mastery/weapon_mastery`, `classes.ranger.weapon_mastery/weapon_mastery` | **Minted, stays open (partial):** asked from proficient kinds, and the Club/Dagger play witness. The proficiency faults and sheet repair are witnessed for the Rogue only, on the same code; each note says so. |

Every minted note names what is open: an unmade choice is unguarded in play,
and the Long Rest swap is refused with the other rest options.

**Diagnostics added** (counted like negatives, so no row rests on them):
* the two simulated-Vulnerability Orc cases;
* `test_missing_evidence_is_missing_authority_not_a_verdict`: a synthetic
  rule plus a call with no character, so it is a fail-closed control.

**Unlinked, stated** (`UNLINKED`):
* the Death Burst and Greater Magic Resistance witnesses, magic-scan tests
  and their controls: both AC1 keys are unlinked creature trait groups;
* the Fighting Style feat-provenance tests: which feat a gained style takes
  is untyped on C25, so those rows stay unproved until a typed successor;
* `test_a_class_without_weapon_mastery_is_not_asked`: a control over
  classes with no Weapon Mastery, with no row claim.

The earlier "not asked" proficiency entries were removed, because the test
is gone and its reason is no longer true.

**Completeness check** (scratch
`.claude-pr/m1-damage-scratch/repair2_classify.py`, over a fresh collection
of the four affected files):
* every new node ID is linked or stated unlinked;
* no stated-unlinked ID is stale.

**AC1 unlinked reason restated** (`AC1_OPEN_CHANGED`):
`greater_magic_resistance` was "an over-hold only: no applicable case". It
now has one (the Third Roar refuses by name), and nonmagical effects roll.

**Controls not available** (no code changed here):
* There is no linked mutation or bypass control for the Weapon Mastery
  judge, unlike AC1's. The legal/illegal pairs and the counterpart controls
  are linked.
* The cantrip repair's negative control is a scratch plugin
  (`m1-choice-repair`), which is not linkable.

## Commands run (this session, final tree)

```
venv\Scripts\python.exe review-15d-m1\m1-repair-inventory\recert.py
  -> recertification passed (digests equal the damage batch's)
venv\Scripts\python.exe review-15d-m1\m1-repair-inventory\refresh.py --dry
  -> 7 rows touched; linked 1529; stale control ok;
     guarded_refusal 90, open 5713; wrote nothing
venv\Scripts\python.exe review-15d-m1\m1-repair-inventory\refresh.py --collect
  -> all 1529 linked IDs collect; wrote nothing
```

**Not run:** the linked-proof run and inventory write (no flag). The
Owner's session runs them. The m1-choice-repair note records 7 of the
peer's play tests failing on an earlier shared tree, all now linked. The
linked run is the first evidence that they pass.

## Not claimed / open

* No row is closed, credited or playable, and M1 is not accepted.
* `MAGICAL_EFFECTS` is a code-side hold list reviewed against the source
  (`magic_scan`), not a Rules Package fact. It only refuses; executing the
  automatic success needs typed authority.
* Pending: the linked-proof run, full gates, CI and Codex review on the PR
  head.
