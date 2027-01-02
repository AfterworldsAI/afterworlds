# M2 inventory accountability, AC3 (CRD Issue 15d, #231)

## Pending-evidence reconciliation after #269, 2 Jan 2027 (current)

Still bound to the selected **C31** (header unchanged). Still 72 guarded and 5,731 open: no disposition, transition, guarded proof or generated field moved, and nothing is claimed. The inventory sha is `010f1b1e…`, and `expected.json` is re-pinned to it.

- **1 Jan link refreshes** (after the rebind below): the bystander-size witnesses were added to `play.combat/ending_in_occupied_space`, where its note's unknown-size refusal became Owner decision A's private GameMaster size. The 3 #269 P2 nodes were added too, giving 142 links.
- **2 Jan, the working tree after #269** (`04bbc8d5`, some files untracked). Pending links and notes were reconciled for 10 open rows:
  - the shared row, 159 links;
  - the four flight rows: falling 63, fly_speed 62, hover 62, draconic_flight 50;
  - Thieves' Cant 31;
  - Deft Explorer languages 31;
  - Lay on Hands 6;
  - Only One Base AC 20;
  - weapon Ammunition 6.
- **Renames:** `…_in_one_turn_is_held` → `…_lands_before_that_end`, and `…_refuses_now` → `…_is_the_replays`. No other linked node is gone.
- **The Vale route:** only its level-2 node is linked, as pending. Its opt-in level-5 node is not linked.
- **The landing clause of the shared and flight rows** describes the repaired order. Every judged turn end after the flier's grounding is judged again on the landed map; where that can't be made correctly, the Turn is withheld with the generic movement refusal. This also covers a Turn that asks the fall's own die, and a resumed delivery's fall. The earlier fail-open residual is gone.
- **Evidence status:** new links were collected, not run, by this reconciliation. The guarded Thaumaturge and Magician nodes, whose test file changed, were rerun: 8 passed.
- **`rows.md`:** its generated "the rest passed in the earlier scoped runs" does not cover links new since 1 Jan.
- **Run records:** `.claude-pr/m2-integration/inv/progress.md`.

## C31 rebind, 1 Jan 2027 (supersedes the C30 binding below)

The inventory is now bound to recorded and selected **C31**:
- oracle `srd-5-2-1-corpus-8781d4e0-a3b-c31.json` `5c662d23…`, schema 43, projection `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`;
- this equals `capability.CERTIFIED_RELEASE`, at adapter `15b-d20-35` and manifest `15b-manifest-25` (unchanged).

C31 is C30 with `play.combat/ending_in_occupied_space` typed: its own-turn-end trigger and the Tiny / larger-by-one exception on its Prone (Owner option A, ADR-005d Decision 4; `review-15d-m2/native-c31/`, `recording-c31/`).

What moved:
- The header's oracle file, oracle sha, projection, schema and adapter version.
- **One generated field of one row:** the digest of `play.combat/ending_in_occupied_space`.
  - Its spans, facts, options and `certificate_inputs` did not move, and no other row's generated half moved.
  - This is asserted by `.claude-pr/m2-next/inv31/rebind31.py` and computed independently from the two committed files by `delta31.py`.
- The binding keys of all 594 proofs (72 guarded_refusal, 522 pending).
- Dated C31 note clauses on 6 rows, all still unclaimed:
  - `play.combat/ending_in_occupied_space`: **open**, with the shared-space witness files linked as pending (two at the rebind; the resume-turn file was added by the link refresh below);
  - `glossary.flying/falling`, `glossary.fly_speed/fly_speed_use`, `glossary.hover/hovering` and `character_origins.dragonborn/draconic_flight`: **open**, with the live and held-fall flight files linked as pending (refreshed below);
  - `character_origins.orc/relentless_endurance`: **guarded**, with the 17 companion Relentless Endurance nodes added to its proof.
- **Shared landing** (the Owner confirmed the reading on 1 Jan; the code is `orchestrator/service.py` `_shared_landing_held`; the unsupported order below is superseded by the 2 Jan landing repair above):
  - it is lifted where `shared_space.read` certifies the clause (C31 only);
  - it is still held where the clause doesn't read;
  - it is still held in the one unsupported order: the Sojourner's own turn end among the records after a record that changed their sheet.

What did not move: dispositions (72 guarded, 5,731 open), transitions, owners, milestones, and every other row's notes and links.

Evidence (FOCUSED DIAGNOSTICS ONLY, `--no-cov`, on the certified tree; not the inventory development check, not CI):

| Check (C31) | Result |
|---|---|
| Distinct linked nodes of the 72 guarded rows (1,226) and the 17 companion nodes, in 3 batches | 1,243 passed in the end; details below |
| The 29 of them in 6 published-release modules | First failed because the shell's `CRD21_G1_STORE` named a C30-published store. They passed on the C31 store `.claude-pr/m2-owner/store31/` (disposable copies; the store's sha was unchanged). |
| The 4 Heroic Inspiration nodes | Blocked at first by a stale `C30_PROJECTION` import, since fixed. Both modules passed on store31, 6/6. |
| Collection, every linked file plus the new witness files | 6,651 nodes, 0 errors; no linked node is gone |
| `m2_inventory.py check` after re-pin / `selftest` / `diff --ref 5d59a8f5` | 0 problems / 0 control failures / no row moves |
| `test_srd_inventory.py` (development check deselected) plus `test_profile_initiative_evidence.py::test_the_evidence_runs_on_the_selected_c26` | 67 passed |

### Pending-link refresh after the rebind (1 Jan 2027)

After the rebind, `tests/pipeline/orchestrator/test_flight_live_turn.py` renamed two hold tests, because the shared landing was lifted. The inventory still linked both old IDs:
- `test_a_fall_into_a_creatures_space_owing_the_untyped_prone_is_held`;
- `test_a_resumed_fall_onto_an_unseen_creature_is_held_without_telling`.

The file also added new tests. `.claude-pr/m2-next/inv31/refresh31.py` replaced only the 5 open rows' links to their witness files, taking them from a fresh scoped collection.
- **Flight rows:** the 2 dead IDs were dropped and the file's 6 new tests were linked as pending. There are now 33 (draconic_flight), 45 (fly_speed), 46 (falling) and 45 (hover) links.
- **`play.combat/ending_in_occupied_space`:** the 2 tests of `tests/pipeline/orchestrator/test_m2_shared_space_resume_turn.py` were linked as pending, giving 114 links.

Nothing else moved: guarded rows, dispositions, notes, the header and every other link are unchanged (asserted by the script).

A fresh full collection of every linked file finds no other linked ID gone, guarded or open. `expected.json` was re-pinned to inventory `dafc296d…`, and the reports were regenerated; only these 5 rows' link counts and the inventory sha changed. The refreshed links were collected only, not run.

| Check (after refresh) | Result |
|---|---|
| `m2_inventory.py check` / `selftest` / `diff --ref 5d59a8f5` | 0 errors / 0 control failures / no row moves |
| `test_srd_inventory.py` (development check deselected) plus `…::test_the_evidence_runs_on_the_selected_c26` | 67 passed |

Pending links (open rows) were collected only, not run. Earlier review clauses and their C29/C30 labels are **history**: they are not claimed as rerun on C31.

Re-pinned: `expected.json` `inventory_sha256` `aaf30bec…` → `9ea83263…`, `oracle_sha256` `b3f831e1…` → `5c662d23…`.

Regenerated reports:
- `m2-summary.txt`: the binding lines, and the combat area's one row moving from cert-input to linked-open;
- `m2-planning.csv`: 7 rows;
- `rows.md`: its "bound to" lines;
- `open-options.md`: byte-identical.

Full status and run records: `.claude-pr/m2-next/inv31/progress.md`.

---

## C30 rebind, 31 Dec 2026 (identity-only successor; history, superseded by C31 above)

The inventory is now bound to recorded and selected **C30**:
- oracle `srd-5-2-1-corpus-8781d4e0-a3b-c30.json` `b3f831e1…`, schema 42, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200`;
- this equals `capability.CERTIFIED_RELEASE`; adapter `15b-d20-34` and manifest `15b-manifest-25` are unchanged.

C30 is C29 under the schema-only lift `5d-lift-schema-41-to-42` (`review-15d-m2/native-c30/`), so this pass moves **bindings only**.

What moved:
- The header's oracle file, oracle sha, projection and schema.
- All 594 proofs: their `projection_uuid` (72 guarded_refusal, 522 pending).

What did not move:
- Every row's generated half, digests included. This is asserted by `.claude-pr/m2-scratch/inventory30/rebind30.py`.
- Dispositions, notes, transitions, owners, milestones and linked tests.
- Regeneration is byte-identical.

The "C29" in review clauses, `rows.md` "Review (C29)" labels and `ac3-outcomes.json` is **history**: those reviews and the 510 recorded node outcomes were performed on C29 and are not claimed as rerun on C30.

| Check (C30) | Result |
|---|---|
| Inventory check (evidence={}) vs `dd672a30` and vs HEAD `85a4f2f6` | only `proof absent` ×1476; invalidated none; pending 522; stale bindings 0, stale digests 0; vs HEAD 0 disposition moves |
| `m2_inventory.py check` after re-pin / `selftest` | 0 problems / 0 control failures |
| `diff --ref dd672a30` | the same 16 `guarded_refusal → open` rows as C29 |
| `test_srd_inventory.py`, development check deselected | 66 passed |
| Linked nodes in `test_profile_initiative_evidence.py` (its `…runs_on_the_selected_c26` pins the C30 header) | 687/687 passed |

Re-pinned: `expected.json` `inventory_sha256` `53fa070c…` → `aaf30bec…`, `oracle_sha256` `c9e85683…` → `b3f831e1…`. Tags, scope, delta and dispositions are unchanged. The previous file is at `.claude-pr/m2-scratch/inventory30/expected-before-c30.json`.

Regenerated reports:
- `m2-summary.txt`: its two header lines.
- `rows.md`: 26 "bound to" lines.
- `m2-planning.csv` and `open-options.md`: byte-identical.

Full status and node-run results: `.claude-pr/m2-scratch/inventory30.md`.

---

## C29 AC3 (historical basis of the reviews below)

**Status at C29 (history; superseded by the C30 and C31 sections above): final AC3 evidence integration of that pass, local and reviewable. Acceptance is open.**
- Nothing is closed and no disposition moved in this pass. No Owner approval was used or added.
- There were no git writes and no CI run. No rules, capability, source, mapper or baseline edits were made.
- `review-15d-m2/preparation/inventory/expected.json` was re-pinned to that pass's inventory (see "Re-pin" below); the current pin is in the top section.

**Basis:**
- Head `13538755` plus uncommitted peer edits on the working tree. Some lanes were still editing during this pass, so the outcomes reflect the tree at run time.
- Base `origin/main` `dd672a30`.
- Recorded and selected C29: oracle `c9e85683…`, projection `a79a4d5d-4490-53f1-8bd1-ae890ea198fa`, schema 41, adapter `15b-d20-34`, manifest `15b-manifest-25`, 47 operations. These equal `capability.CERTIFIED_RELEASE`.
- Hero flight is certified by `capability.certify_flight`, a pinned set outside the manifest; no version moved.

## Result

| Check | Result |
|---|---|
| `m2_inventory.py check` (after re-pin) | **0 errors, 0 drift** |
| `m2_inventory.py selftest` | 17 controls + 5 parser cases, 0 failures |
| Inventory check against `dd672a30`, no evidence supplied | Only `proof absent` (expected) |
| Binding, transition and override errors; invalidated rows; stale digests or bindings | None. Pending proofs: 522, previously 517; 5 rows were newly linked |
| Regeneration from `capability.py` | Byte-identical, before and after this pass |
| `tests/pipeline/rpg/test_srd_inventory.py`, development check deselected | 66 passed |
| Dispositions | 5731 open, 72 guarded_refusal, 0 closed. The same 16 rows moved versus base, each `guarded_refusal → open` with a recorded reason |

Fingerprints: `inventory.json` sha256 `53fa070c…`, `expected.json` `5d32d9d3…`, `test_srd_inventory.py` `4a6783a1…` (unchanged), `ac3-outcomes.json` `1496fefd…`.

## Flight certification and the generated half

Regeneration is byte-identical. `srd_inventory._certificate_inputs` reads `capability.MANIFEST` operations only. The flight set, like the grapple and fall sets, is a pinned set outside the manifest. So it adds no `certificate_inputs` to `glossary.flying/falling`, `glossary.fly_speed/fly_speed_use`, `glossary.hover/hovering` or Draconic Flight, and no digest moved.

The flight lane expected regeneration to add flight certificate inputs. That does not happen with the generator as it stands. This is noted, not changed.

## What this pass reconciled

The pass links **20 rows** to current M2 evidence: 15 rows already re-reviewed and 5 rows linked for the first time. Each has a rewritten "#231 M2 re-review" clause for the current state, not C27. Per-row detail is in [rows.md](rows.md).

- **Node runs:** 342 unique nodes ran on the working tree, and all passed. They are the 162 new lane witnesses plus the 180 already-linked nodes of the changed rows.
- **Why the linked nodes were rerun:** the source under those rows changed after their earlier verification (athlete, saves, grapple, hit defense, species traits, spatial turn).
- **Outcome record:** [ac3-outcomes.json](ac3-outcomes.json) now holds 510 unique passed nodes.

| Row | Now executes or is witnessed | Still open |
|---|---|---|
| Remarkable Athlete | Half-Speed move after a Critical Hit: asked Move or Stay; on a map the squares are named before any die, and an attack naming no route and no decline is refused; off the map it is offered and goes to the Writer; hidden, Reaction and no-Speed cases are named | Squares are fixed before the die; Extra Attack must be split; off the map, walking Speed only; Athletics has no delivered Turn; owner playthroughs not rerun |
| Tactical Shift (newly linked) | The same move after a Bonus-Action Second Wind at Fighter 5, delivered on and off the map; the hero's hidden Second Wind is refused | Same limits; no movement turn use is recorded |
| Improved Critical | Unchanged; the Athlete move it unmasked is now handled | No Unarmed Strike witness; Superior Critical (15+) |
| Gnomish Cunning | Int/Wis/Cha save Advantage executes, delivered for the hero and a companion | **No gap found: a closure candidate** |
| Powerful Build | Escape Advantage executes, delivered for the hero and a companion; other checks are no longer over-refused | Carrying size is unread (gear lane) |
| Fey Ancestry / Brave | Avoid and end saves (`repeat_saves`); Brave's untyped refusal; delivered Roar | No delivered Charmed route on C29 (M4); no M2 producer of a character end save, so those saves are unit-level only |
| Grappler | A weapon (Club) attack also has the Advantage | The weapon case is unit-level; spell attacks are M3 |
| Deflect Attacks | Monk 5 (adds level 5, redirect 2d8); ranged redirect within 60 ft; hidden multi-type redirect deals the type that does the most damage | The "most damage" pick is a reading, not an Owner ruling; Monk 6+ |
| Sneak Attack | Rogue 1 ranged Dart, 1d6, delivered | Rogue 6+; the ally is the GameMaster's statement |
| Uncanny Dodge | The hero's own Uncanny Dodge on a delivered Turn | Sight is the GameMaster's statement |
| Alert (proficiency) | The bonus is in the stored Initiative total on a delivered start | **No gap found for this component: a closure candidate** |
| Giant Ancestry | Proficiency-Bonus uses and the Long Rest return; Hill's Tumble not against a Huge target; Stone and Storm delivered, with the Reaction-spent cases; Frost's Chill stacks to a floor of 0; slowed or chilled creature map moves are delivered | Stacking is **Codex's interpretation, not an Owner ruling**; Jaunt is refused on a map (Duet); Stone and Storm off a hit; a chilled Sojourner's map move is pricer-level only |
| Large Form | Real Strength check, +10 Speed, end, 10-minute duration, Long Rest reset; **on a map its start is refused before any spend**, and a token whose size doesn't match is held (`WRONG_SIZE`) | No map update resizes a token (Duet); the level gate is witnessed only for Draconic Flight |
| Long Rest benefits | Ability-score refusal witness; delivered restoration beyond Hit Points, surviving a reload | Spell slots M3; dehydration, malnutrition and cold are **M4 (S-survival-gear)** |
| Flying, Fly Speed, Hover (newly linked) | Certified: a changed rule refuses the flight by name and the walk still walks; stay-up and fall are not decided on changed authority | Certification is not play evidence; interrupted falls are active work; companion flight; ADR-015b version-log text |
| Draconic Flight (newly linked) | Flies on certified authority; an overridden source refuses | Activation and map-binding witnesses are not re-reviewed here; interrupted falls |

These rows are not in this pass and are unchanged:
- **Tactical Mind:** still a closure candidate.
- **Short Rest benefits:** M3 slots.
- **The 3 creature rows.**
- **Shadowy Form and Retaliation:** guarded.

## M2 scope and the M3/M4 open options

The prep tool produced these after the C29 re-pin: [m2-summary.txt](m2-summary.txt), [m2-planning.csv](m2-planning.csv) (5803 rows) and [open-options.md](open-options.md). They have since been regenerated on C31; the files are current, and the counts below are C29's.
- **M2 tag, 1960 rows:** in 1158, partial 118, out:M3 74, out:M4 610.
- **M2 work areas at C29:** 1287 rows. Evidence: guard 28, linked-open 64, cert-input 305, code-mention 178, none 712. On 2 Jan 2027 (C31): guard 28, linked-open 70, cert-input 302, code-mention 178, none 709.

Still open, unchanged:
- **M4 Redirect Attack gap:** `monsters.goblins.goblin_boss/reactions`.
- **Duet dependencies:** Cloud's Jaunt (teleport), Large Form (resize), `glossary.teleportation*` and `glossary.carrying_capacity/dragging_lifting_pushing`. The flight rows now carry certification proof, but their play still depends on the flight lane (interrupted falls).

## Re-pin (reviewed)

`expected.json` moved only in the three reviewed drift values. Tags, scope, delta and rule hits are unchanged.

| Pin | Before (historical) | Now |
|---|---|---|
| `inventory_sha256` | `2a6a7575…` (the pre-C29 prep pin) | `53fa070c…` |
| `oracle_sha256` | `919da727…` (recorded C27) | `c9e85683…` (recorded C29) |
| dispositions | 88 guarded / 5715 open | 72 / 5731: the 16 reopened rows listed by `diff --ref dd672a30` |

The old file is kept at `.claude-pr/m2-scratch/inventory29/expected-before-final.json`.

## Reproduce

```text
venv/Scripts/python.exe -B review-15d-m2/preparation/inventory/m2_inventory.py check
venv/Scripts/python.exe -B review-15d-m2/preparation/inventory/m2_inventory.py selftest
venv/Scripts/python.exe -B review-15d-m2/preparation/inventory/m2_inventory.py diff --ref dd672a30d2fec76299232b86267eeff5bba47886
venv/Scripts/python.exe -B review-15d-m2/preparation/inventory/m2_inventory.py csv --out review-15d-m2/inventory/m2-planning.csv
venv/Scripts/python.exe review-15d-m2/inventory/build_ac3.py
```

Scripts are in `.claude-pr/m2-scratch/inventory29/`:
- `ac3_final_nodes.py` / `ac3_final.py`: this pass;
- `run_nodes.py` / `final_run_*.json`: outcomes;
- `final_check.py`.

The status and the residuals for Codex are in `.claude-pr/m2-scratch/ac3-final.md`. Only CI's development check on the final head reruns every linked node.
