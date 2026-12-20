# CRD Issue 15d (#231) M1 integrated play: versions, certification, inventory and AC1

* **Branch:** `crd-15d/m1-integrated-play`, on `0f8a5830` (#255 merged).
* **Release:** the selected, recorded C25 (projection
  `bca371d8-c6cb-56de-a846-c5a08bf1e119`), unchanged.
* **Scope of this note:** it accepts nothing, claims no M1 exit and closes,
  credits or transitions no row. It does not publish, activate or write
  `inventory.json`, and it makes no git writes.
* **Peer status:** read from the peers' READMEs as they stood at this run
  (`../m1-integrated-auras/`, `../m1-integrated-masks/`,
  `../m1-integrated-sheet/`, `../m1-integrated-play/`). The sheet README
  still lists the Expertise play guard as "not built". The guard and its
  tests (`tests/pipeline/rpg/test_expertise_check_guard.py`) are in the tree,
  and this refresh links them.

## Versions and certification

The batch changes runtime behaviour and adds no fact and no operation. It
adds:
* an area save effect's per-target `aura_coverage`, and simultaneous saves
  against one breath;
* a death save whose total includes Aura of Protection;
* the executed Immunities, in the audit's provenance;
* Expertise legality, its repair, and a check refused while an Expertise
  choice that could double it is unmade;
* a named Protector or Warden recorded with only part of its training;
* the capstones' untyped increases, refused by name;
* the Writer's Initiative and own-damage lines.

What moved:
* **`ADAPTER_VERSION`:** `15b-d20-22` → `15b-d20-23` (`-22` is on `main`).
* **`MANIFEST_VERSION`:** stays `15b-manifest-18`.
* **Pins:** three test pins move to `-23` (`test_order_bonus_turn.py`,
  `test_roll_source_turn.py`, `test_bounded_checks.py`).

**Recertification:**
`venv/Scripts/python.exe review-15d-m1/m1-integrated-inventory/recert.py`.
It reruns the C25 check, unchanged, against `0f8a5830`. Rerun on the final
tree: **passed** (`governing-components.json`).
* 25 executable operations.
* No governing set, and no operation, fall or award fingerprint, moved.
* Every pin equals its recomputed fingerprint.

## AC1 (`tests/pipeline/rpg/ac1_contributors.json` and its test file)

* **New scan, `fixed_increases`** (pattern `\bscores? increases? by \d`).
  It finds exactly the two capstone lines in `classes.md`: lines 347 and
  5181. Before this, no scan found them, so the silent capstone omission
  was invisible to AC1.
* **New rows.**
  * `body_and_mind`:
    * a Monk 20's Initiative refuses by name;
    * a Monk 20's Dexterity (Acrobatics) check refuses by name;
    * a Monk 19's Initiative is silent;
    * a Monk 20's Strength check is silent.
    * Its saves are masked first by Disciplined Survivor, which the row says.
  * `primal_champion`:
    * a Barbarian 20's Constitution save refuses by name;
    * a Barbarian 20's Strength check is `refused_other`, masked by
      Indomitable Might;
    * a Barbarian 19's Constitution save is silent;
    * a Barbarian 20's Wisdom save is silent.
* **New controlled negative, `test_emptying_the_fixed_increases_is_reported`.**
  With `grants.FIXED_INCREASES` emptied, every applicable capstone case reads
  as an omission. The masked Strength check is unchanged.
* **Notes:** the `aura_of_courage` and `aura_of_devotion` notes no longer
  describe the closed provenance gap.
* **Fixture note:** two cases use the builder's own species. Changing it
  orphans the builder's species skill grant, an artefact that would mask the
  probe.
* **Result:** the comparison matches all rows, the earlier 89 and the 2 new
  ones. The file passes: **221 passed** (focused diagnostics).

## Inventory (`refresh.py` + `integrated_refresh.py`)

This is a non-recording refresh, on the pattern of
`../m1-playtest-inventory/`.
* **Base:** the inventory at `0f8a5830` (5803 rows, 1412 linked IDs, 90
  guarded).
* **Header:** only the adapter version moves.
* **Proofs:** every proof is rebound to `-23`.
* **Dispositions:** unchanged (90 guarded, 5713 open).
* **Rows touched: 11.**

| Row | Change |
|---|---|
| Aura of Protection | Links the death-save total tests (delivered: shown, hidden, uncovered, resumed, player-rolled; record totals). Links the area `aura_coverage` tests, the same-area Paladin in both list orders, the earlier-attack and zero-HP narrow refusals, and the holder still asked about the others. The "one list per operation" text is corrected. |
| Courage | The provenance gap is closed at the service seam (`test_courage_leaves_its_ally_unfrightened_with_its_digest_on_the_record`). No delivered-Turn witness, as its note says. |
| Devotion, Mindless Rage | The provenance gap is closed through a delivered Turn. Each links the per-target Immunity test and the unchosen-subclass tests. |
| Thaumaturge (Order role judge) | Links Protector with part of its training, named and repaired (both halves). The Druid's Warden takes the same code, with no linked witness. The Protector and Warden rows carry no proof. |
| `classes.rogue.expertise/expertise` | **Minted, stays `open` (partial):** the C25-typed choice, its setup, repair and advancement legality, and the check guard. Open: the Rogue 6 pair, and the other Expertise sources. |
| `classes.barbarian.primal_champion/primal_champion`, `classes.monk.body_and_mind/body_and_mind` | **Minted, stay `open`:** guarded, not executed. Each affected read refuses before any die, naming it. Each links its capstone tests and its new AC1 key (sentence and derived IDs). Open: the increase itself. |
| Monk Unarmored Defense, Shadowy Form, Stroke of Luck | Link the mask tests, as **diagnostics** (below). Each note's "Open" item stays open. |

### Diagnostics are not positive proof

**`DIAGNOSTICS`** names every linked test that bypasses a guard or a mask by
monkeypatching, which C21's tracer cannot see. The tool counts them with the
negatives, so no row can rest on them. Each must be linked, and none may be
traced or declared otherwise.

They are:
* **the mask diagnostics:** six Monk AC cases, the Monk 3 Turn, two Shadowy
  Form Turns, and the Thief's Reflexes Initiative;
* **the pre-existing guard bypasses:** `test_beneath_indomitable_…` on
  Heroic Warrior, and the two Order bypass controls on Thaumaturge and
  Magician;
* **the two capstone bypass controls.**

Each of these rows still links its unmodified refusal witnesses, for
example:
* `test_m1_priority_defenses.py::test_a_scimitar_reads_a_monks_armor_class[monk-3-deflect-attacks-masks]`;
* `test_m1_priority_defenses.py::test_an_attack_in_darkness_is_refused_by_sight_before_shadowy_form`;
* each capstone row's refusals, which are its positive guard proof.

### Unlinked, stated

* **The Writer-view tests** (`test_writer_views_m1.py`,
  `test_writer_damage_views_turn.py`): presentation only, with no row claim.
  The linked HTTP playtest asserts the same lines.
* **The Bard, Ranger and Wizard Expertise cases:** those rows carry no proof,
  and only the Rogue's is minted.
* **The setup prompt v3 pin:** it belongs to the prompt owner.

**Dropped:** none. **Negatives:** none new.

## Commands run (structure and collection only)

```
venv\Scripts\python.exe review-15d-m1\m1-integrated-inventory\recert.py
  -> recertification passed
venv\Scripts\python.exe review-15d-m1\m1-integrated-inventory\refresh.py --collect
  -> all 1474 linked IDs collect; wrote nothing
venv\Scripts\python.exe review-15d-m1\m1-integrated-inventory\refresh.py --dry
  -> 11 rows touched; linked 1474; stale control ok;
     guarded_refusal 90, open 5713, rows 5803; wrote nothing
```

**Final invocation** (Owner): it runs all 1474 linked IDs once, then checks
and writes `inventory.json`:

```
venv\Scripts\python.exe review-15d-m1\m1-integrated-inventory\refresh.py
```

Until that write, the committed inventory's header says `-22` while the tree
generates `-23`, so `test_srd_inventory.py`'s committed-inventory check is
expected to fail. This was not run here.

## Not claimed / open

* No row is closed, credited or playable, and M1 is not accepted.
* The mask results and the bypass controls are diagnostics.
* Courage's Immunity provenance has no delivered-Turn witness.
* Warden's partial training has no linked witness.
* The capstone increases, the Rogue 6 Expertise pair and the other
  Expertise sources remain open.
* Not run: the linked suite, the full suite, coverage, mypy, CI and Codex.
  The peers' trees changed during this work, so rerun on the integrated head.
