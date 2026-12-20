# CRD Issue 15d (#231) M1: integrated playtest and exit review on C25

This note:
* accepts nothing, closes no inventory row and claims no M1 exit;
* writes no inventory, publishes and activates nothing, and contacts no live
  provider;
* makes no git writes.

**Base.** `0f8a5830` (#255 merged) on `crd-15d/m1-integrated-play`, in a
shared, uncommitted working tree that peers were editing during this work.
They touched:
* `src/`: auras, adapter, bystanders, caller, capability, lifecycle,
  proficiency legality, service, models;
* `ac1_contributors.json`;
* `builders.py`;
* the adjudication prompt;
* the playability doc.

The final run's tree is fingerprinted (`git diff | sha256`) under "Runs".
Its results bind to that tree, not to `0f8a5830` alone. Rerun on the
integrated head before relying on them.

**Binding.** Recorded C25, certified:
* package `1299484e-…`;
* release `5.2.1-corpus.8781d4e0-a3b`;
* projection `bca371d8-c6cb-56de-a846-c5a08bf1e119`;
* oracle `srd-5-2-1-corpus-8781d4e0-a3b-c25.json` (sha256 `f0bb90a4…d54c`),
  schema 37;
* empty override set `521a6242-…`.

At `0f8a5830` the adapter is `15b-d20-22` and the manifest `15b-manifest-18`.
On the final run's tree a peer had moved the adapter to `15b-d20-23`
(uncommitted); this slice moved nothing.

**Inventory at the head** (`priority_rows.py`, read-only):
* written on C25: 5803 rows, 90 `guarded_refusal`, 5713 `open`, 0 playable;
* 430 rows are M1:
  * 23 priority rows, all with C25-bound proofs: 22 `guarded_refusal` and
    `glossary.heroic_inspiration/heroic_inspiration` `open`;
  * 336 creature profile rows (Initiative reading, no proof);
  * 71 creation/advancement rows (63 `character_creation`, 8
    `character_advancement`; no proof).

The 23 include the Troll and Zombie trait rows, which are of kind `creature`
(338 creature rows in all). That gives 23 + 336 + 71 = 430.

**Evidence levels.** Every result is a focused diagnostic
(`scripts/run_focused_tests.py`), not CI, coverage or acceptance. Iteration
used a cached published store
(`.claude-pr/m1-integrated-scratch/run_cached.py`, `CRD21_G1_STORE`). The
final runs built the store fresh, without it.

## Files

* `README.md`: this note.
* `initiative-336.md`: generated on C25 by `initiative_table.py`. That script
  is a copy of the C24 generator, rebound, asserting the C25 header.
* `priority_rows.py`: the M1 rows and their proof binding at the head.

## 1. The playtest on C25

`tests/ingestion/mechanical/test_m1_playtest_on_published_release.py::test_the_m1_playtest_runs_through_the_product_on_the_selected_c24`.

The node ID keeps its C24 name, because the Dwarven Resilience row links it
and no inventory write is made here. Unmodified, it already passed on this
branch before this slice: 1 passed, 418 s, uncached. That run's tree was not
fingerprinted.

The playtest is one story through the real `create_app` on a temporary
published store.
* Scripted: the provider transport and the backend dice.
* Two steps use `TEST-ONLY SEEDING` (a legacy sheet), as before.

**Two kinds of player evidence, kept apart.**
* **Player reads.** What the player's own surfaces return: the turn's
  `visible_state`, `GET /visible-state`, `GET /rpg/sheet` and `GET /scene`.
* **Handed to the Writer.** The code-authored `player_facing_summary` lines
  the Writer pass is given to narrate (`_shown`). The scripted Writer
  narrates none of them ("The narrator answers: …"), so these show what the
  narration is built from, not what a live Writer would say.

| Step | New in this slice | Player reads | Handed to the Writer |
|---|---|---|---|
| 1. Create | reads after setup | sidebar "Fighter 1", 12/12; sheet level 1, maximum 12, no problems | — |
| 1b. Check (AC1, inapplicable) | Fighter 1 Athletics, DC 15, d20 12 | — | "Strength (Athletics) check: rolled 11, vs DC 15, — failure" |
| 2. Encounter | Archmage +7 and Venomous Snake enter | `GET /scene` `404` (no scene) | "Combat begins. Initiative: you 4, Hiss 22, Vess 8. Acting order: Hiss (22), Vess (8), you (4)." (gaps 3) |
| 3. Defense | the Bite on the seeded sheet | HP 12 → 7 in the turn's `visible_state` | "Bite: rolled 19, — success. You took 5 damage (rolled 6; Resistance applied). Your Hit Points: 12 → 7." (gaps 4) |
| 5. Advance | read at level 2 | sidebar "Fighter 2", 7/20 | — |
| 5b. Check (AC1, applicable) | the same Athletics check at Fighter 2 | `pipeline_error`, no Turn: "…`classes.fighter.tactical_mind` can contribute to this check and is not executable here"; sidebar unchanged | nothing (no Writer call is asserted) |
| 5c. Initiative (AC1, inapplicable) | Fighter 2 enters a fight with a Giant Ape (+5, Dex +2; outside the pre-correction roster) | — | "Combat begins. Initiative: you 13, Grak 14. Acting order: Grak (14), you (13)." |
| 5d. Restart | a second `create_app` over the same store | same sidebar and sheet | — |
| 4, 6. Repair | unchanged (legacy, seeded) | as before | — |
| 6b. Restart | a second `create_app` after the maximum repair | same sheet (maximum 20, no problems); sidebar maximum 20 | — |

**Backend records asserted beside them:**
* **3:** rolled 6, taken 5, `resistance`. The Piercing 4 stays whole
  (halving it too would leave 3), so the Resistance reached only the Poison.
* **5b:**
  * no die thrown;
  * no new `difficulty_check` record;
  * transcript length unchanged;
  * sheet view unchanged.
* **5c:**
  * Brom: 11 + 2 = 13 (`dexterity_modifier`);
  * ape: 9 + 5 = 14 (`initiative_modifier`);
  * the stored order is ape, then Brom.
* **5d:**
  * the stored order survives the restart;
  * `end_encounter` is delivered on the restarted app.

The AC1 cases match `tests/pipeline/rpg/ac1_contributors.json` `tactical_mind`:
* applicable: the Fighter 2 check, `refused_naming`;
* inapplicable: the Fighter 1 check and the Fighter 2 Initiative, `silent`.

Here they run on the delivered product path, across the level gain that turns
the contributor on.

**Runs.**
* Cached iteration: 1 passed, 80 s.
* An earlier version of this slice (no 6b restart), uncached: 1 passed,
  464.9 s, on tree `73d46ab7…fd66f`. That fingerprint was taken after that
  run had started.
* **Final, uncached: 1 passed, 518.7 s.** The tree was `cd93444f…43f5`
  before the run and `a46998af…36b1` after it: peers edited files during the
  run. Which of their edits the run loaded is unknown, so rerun on the
  integrated head.
* **With the gaps 3/4 Writer views** (`.claude-pr/m1-integrated-scratch/gaps.md`,
  "Gaps 3 and 4: what was built"): uncached, **1 passed, 468.5 s**, on tree
  `efdd5393…8140`, the same before and after the run. This supersedes the
  run above for the "Handed to the Writer" column.

## 2. Initiative: 336 profiles on C25

`initiative-336.md` matches C24:
* readings: 324 `admitted`, 8 `sunlight`, 4 `unprinted`;
* printed differs from Dexterity: 110;
* outside the pre-correction roster: 116.

On this tree, `test_printed_initiative.py` and `test_sunlight_at_entry.py`
gave **121 passed** (41.9 s). They cover:
* the per-profile loop at both doors;
* sunlight both ways;
* the unprinted refusal and the creating spell's count.

HTTP on C25 in this slice: the Archmage, the Venomous Snake and the Giant Ape
(new). The table's other HTTP witnesses (correction, combat entry, sunlight)
were not re-run here; they are reused from #255's merged state and marked
"reused".

## 3. M1 exit against the issue

The clause-by-clause table, the specific unmet cases and each one's earliest
dependency are in `.claude-pr/m1-integrated-scratch/gaps.md`.

## Not claimed

* row closures, the M1 exit, or Owner acceptance;
* CI, the full suite, coverage, pip-audit, detect-secrets or Codex review;
* the AC1 comparison suite (not re-run here);
* the peers' in-flight work (masks, sheet, auras, adapter `-23`);
* publication or activation.
