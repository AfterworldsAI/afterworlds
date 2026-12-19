# CRD Issue 15d (#231) M1: inventory and AC1 on the recorded C25

This is a migration tool and its reviewed data. It does not write the
inventory, accept anything, publish anything or activate anything.

* **Base:** `fb8428f3`, on `crd-15d/m1-inspiration-c25`.
* **Target:** the selected, recorded C25.
  * Oracle: `srd-5-2-1-corpus-8781d4e0-a3b-c25.json`, sha256 `f0bb90a4…9d54c`.
  * Projection: `bca371d8-c6cb-56de-a846-c5a08bf1e119`.
  * Schema 37; adapter `15b-d20-22`; manifest `15b-manifest-18`.

## Files

* **`migrate.py`** is the tool: `--dry`, `--collect`, or no flag for the real
  run. It always reads `BASE`'s inventory and catalogue through `git show`.
  * It is named like the C24 tool, which it imports. So it removes its own
    directory from the import path, and loads the playtest `refresh.py` by
    file path.
* **`c25_dispositions.py`** holds the reviewed data:
  * the header move;
  * the six moved components, each with its pinned digest;
  * the note edits and appends;
  * the added and dropped IDs;
  * the two newly proved rows and the one transition;
  * the new AC1 controls;
  * the declared negatives and the unlinked IDs.

## What changes

* **Header and proofs.**
  * These header fields move: oracle file and sha, projection, schema,
    adapter and manifest.
  * The exclusions and the override set do not move.
  * Every proof is rebound to the new header.
  * The six components whose generated fields C25 moves (Aura of Protection,
    Aura Expansion, Aura of Courage, Aura of Devotion, Mindless Rage and
    `gaining_heroic_inspiration`) each move to their pinned digest.
* **Notes.**
  * Every AC1 sentence is regenerated, and the C24 label becomes C25's.
  * Reviewed note edits restate what C25 now executes: the aura bonus and
    Immunities, the award, and the aura-covered saves of Relentless Rage and
    Undead Fortitude.
* **Newly proved.**
  * `play.d20_tests/gaining_heroic_inspiration` moves `open` →
    `guarded_refusal`. This is the only disposition change: guarded 89 → 90.
    It is not playable.
  * `classes.paladin.aura_expansion` stays `open`, now with proof (partial:
    range #211).
* **GameMaster award and earned preference.**
  * The delivered Turn and HTTP witnesses are linked, including the
    paused-Turn and after-the-fall cases.
  * So are the owner's-sheet preference witnesses
    (`test_heroic_inspiration_sheet_on_published_release.py`,
    `test_heroic_inspiration_award_preference.py`).
  * Linked rows: `gaining_heroic_inspiration`, the glossary Heroic
    Inspiration row (still open: giving a duplicate away has no route), and
    `only_one_heroic_inspiration`.
* **Auras.**
  * `test_auras.py`, `test_aura_turns.py`, `test_award_aura_certification.py`
    and `test_aura_and_award_facts.py` are linked on their rows.
  * The aura worker's in-place updates to the eleven C24-refusal witnesses
    (pipeline.log) stay linked, and their new `executed` cases are added.
* **Dropped.** Only
  `test_m1_contributor_turns.py::test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die[*]`.
  It was replaced by
  `test_aura_turns.py::test_an_immune_holder_is_hit_and_not_charmed[*]`.
* **The four regressions** (`../m1-c25-regressions/README.md`) are linked on
  the Rage, Heroic Inspiration expenditure, Resourceful, Heroic Rally,
  Thaumaturge and Magician rows, each with one appended sentence.
* **Negatives.**
  * These are declared negatives: tests that override, remove or reshape an
    aura or award rule in the index, including the functions that now use
    `_feature_overridden`. C21's tracer finds each of them.
  * These stay unlinked, with the reason stated: superseded C24 and
    uncertified C25 controls.

## Commands (run so far)

```
venv\Scripts\python.exe review-15d-m1\m1-c25-inventory\migrate.py --collect
  -> all 1412 linked IDs collect; wrote nothing
venv\Scripts\python.exe review-15d-m1\m1-c25-inventory\migrate.py --dry
  -> 18 rows touched; linked 1412, dropped 2; stale control ok;
     dispositions guarded_refusal 90, open 5713, rows 5803; wrote nothing
```

**Final invocation** (Owner): it runs all 1412 linked IDs once, then checks
and writes `docs/architecture/issue-15d-srd-inventory/inventory.json`:

```
venv\Scripts\python.exe review-15d-m1\m1-c25-inventory\migrate.py
```

The guarded-set pin in `tests/pipeline/rpg/test_srd_inventory.py` already
names `gaining_heroic_inspiration`, so it passes only after that write.

## Open, reported

* **Oracle sha.** The recorded C25 file is `f0bb90a4…`, not the preview's
  `97e3e382…` that `../m1-c25-cert/cert.md` expected. The projection
  `bca371d8` matches.
* **Provenance gap (runtime owner).** A no-save hit met by an Immunity does
  not record whose Immunity it was.
* **`certificate_inputs`** list `MANIFEST` operations only, so the award's
  `AWARD_RULES` pins are not shown. The notes say so.
* **Range (#211).** The range is the GameMaster's statement, one list per
  operation.
* **Linked IDs are named as they collect on the current tree.** If a peer
  renames one before the final run, `--collect` names it.
* **No row is playable.** M1 closes no row.
