# C29: printed creature senses (#231 M2), proposal and offline preparation

REVIEW MATERIAL ONLY. Nothing here records, selects, publishes or activates anything. Nothing was written to `src/`, a store, a baseline, C28 or any earlier packet. Prepared 30 Dec 2026.

C29 is a narrow successor to C28 inside the same M2 batch. It types the senses each stat block prints. The effective SRD controls the printed facts; the GameMaster supplies scene judgments. That is the existing S-creature-senses scope (`review-15d-m2/preparation/inventory/m2-scope-findings.md:154`, `:171`).

**Base (31 Dec): recorded C28.** That is `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c28.json` `344bb8a8…`, committed in `ec968d34`, with identity `2b0287d3…` and projection `23788f18-…`. `candidate/derive_c29.py` uses it by default. A bare run reproduces `candidate/` byte for byte (see "Rebased on recorded C28" below). The simulated C28 preview (`e5bc63b3…`) was the offline base of `frozen-1` and is retired.

Ownership in this folder:
* this lane owns `candidate/`, `crosscheck_c29.py`, `schema41.patch`, `tests/`, `reports/crosscheck.json` and this README;
* the builder owns `sandbox.py` (reassigned by Codex, 31 Dec, with the sandbox rebuild), `delta_check.py`, `build_c29_preview.py` and `BUILD.md`, which this lane only reads.

## Correction of the mistaken C27 reading

C28's reviewed reading `stat_block_senses_format_only` (frozen inc13, `reviewed.json:152`) says:

> "Each stat block's own senses and Passive Perception stay its C27 facts"

**That is wrong for the named senses.**
* **Named senses:** C27 types no creature sense. There are 0 `sensory_capability` facts on its 336 stat-block header components; the Senses line was bound prose only.
* **Passive Perception:** the reading holds only here. It needs no fact, because it is derivable from C27 (below).
* **Format rows:** `glossary.stat_block/senses` and `monsters.parts_of_a_stat_block/senses` stay `out` (format only), unchanged.

C29 states the correction in its candidate (`readings.c27_reading_stat_block_senses_corrected`), and a test holds it there. inc13 itself is frozen and not edited.

## Proposal

Each named sense on a Senses line is one `sensory_capability` fact on that stat block's header component, which is the C27 creature component carrying `creature_skills`:

```
{"family": "sensory_capability", "sense": "darkvision", "can_perceive": true, "range_feet": 120}
{"family": "sensory_capability", "sense": "darkvision", "can_perceive": true, "range_feet": 120,
 "unimpeded_by_magical_darkness": true}          # the 7 printed exceptions only
```

| Count | Value |
| --- | --- |
| Senses lines (animals 95, monsters-A-Z 235, spells 4, magic-items 2) | 336 |
| Passive-Perception-only lines (no fact) | 79 |
| Grants (facts) | **309** on **257** stat blocks |
| Darkvision / Blindsight / Truesight / Tremorsense | 204 / 82 / 17 / 6 |
| "(unimpeded by magical Darkness)", Darkvision only | 7: monsters-A-Z.md :1155, :1317, :2414, :3529, :9668, :9922, :10605 |
| M2 route foes (`preparation/turns/route.json`) printing Darkvision | 11 of 12 (the Hill Giant prints Passive Perception only) |
| Handling moves | none: all 257 components are already `mixed` with no reason code; they gain facts (`facts_added_to_mixed`) |
| Qualifiers | none |

The general rules each grant relies on are C28's, unchanged (`glossary.{blindsight,darkvision,truesight,tremorsense}`, 9 `perception_rule` facts). These include Tremorsense `not_a_form_of_sight` and `cant_detect_in_air` (rules-glossary.md:1475). Range, Total Cover, light, Invisibility, airborne and the shared surface are the scene's or the GameMaster's judgment.

**Passive Perception is derived, never typed.** It is 10 + the stat block's Perception bonus (`creature_skills`), else 10 + its Wisdom modifier. This equals the printed number on **336 of 336** lines with **0 discrepancies** (`candidate/passive_perception.json`). The crosscheck recomputes it independently.

## Schema 41 (`schema41.patch`, minimal and isolated)

The patch applies after the frozen C28 `schema40.patch` (`67c48298…`) and holds only the C29 delta: 3 files, 282 lines.
* **`Sense`** gains `blindsight` and `truesight` (introduction manifest, schema 41).
* **`SensoryCapabilityFact.unimpeded_by_magical_darkness: bool = False`.** It is omitted when false, so every accepted grant keeps its payload and fact key (post-schema-3 registry). The check refuses it on any sense but Darkvision and on a removal; the builder refuses a non-bool.
* **Version registration.** `REPRESENTATION_SCHEMA_VERSION` = schema 41, with rows in `_VERSION_STATES` and projection's four version registries. `SCHEMA_41_HASH` = `6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7`. The lift is `5d-lift-schema-40-to-41`.
* No family, value object, component key or placement rule is added.

To rebuild and prove it, use the builder's `sandbox.py` (owned by the builder). It applies export(`ec968d34`, the C28 check-in, read from git blobs) plus this `schema41.patch`, and nothing else:

```
python -I review-15d-m2/native-c29/sandbox.py build EMPTY_DIR   # refuses unless exactly the 3 files below differ from ec968d34
python -I review-15d-m2/native-c29/sandbox.py check DIR         # DIR must equal a fresh build, file for file
```

The builder's sandbox is `.claude-pr/m2-builder29/sandbox-c29`: 486 files, tree `95ad3a65…`. `tests/test_schema41.py` does not use it or any other pre-built directory; it builds its own (see "Clean checkout"). The three schema-41 files are:
* `projection.py`: `e3b4853d…`
* `representation.py`: `4910082d…`
* `schema_lift.py`: `66ea8425…`

`oracle.py` (`b756e558…`, C27 superseded), `persistence.py` and `validation.py` are `ec968d34`'s own. The old `base`/`sandbox-src` route (export(98469ace) + the frozen schema40.patch) is retired.

## Leads: every fact on its own span

Each fact has one clause, the grant itself (for example `Blindsight 60 ft.`), on its own Senses line. Its span is that line's paragraph span on the same component:
* **The XP span** in 332 cases: the component's `creature_experience_points` source span, which C16 typed from the CR line in the same paragraph. Its length must equal the paragraph's text.
* **The one span bound to the component alone with that length** in the other 4 cases, where the Senses line is its own paragraph: Will-o'-Wisp, Winter Wolf, Worg and Wraith.
* **Only Senses lines hold a grant phrase.** No other line in any pinned SRD file does (asserted), so a per-clause span search has one place to land.

All 336 Senses lines are led, passive-only ones included. The lane matcher's 11 unresolved lines are each resolved:

| Lane outcome | Lines | Resolution |
| --- | --- | --- |
| Ties (two same-length spans) | boar, draft horse, flying snake, riding horse, awakened shrub, axe beak, bugbear warrior, druid, goblin boss | The XP span, always one of the tied spans. For the bugbear, druid, goblin boss and awakened shrub, a tie is a span shared across many stat blocks (generic text). The other five tie two of the creature's own equal-length paragraphs. |
| None | young and adult silver dragon | `<br>` plus two trailing spaces kept in the leaf: 219 and 241 characters. |

The crosscheck also found two lane leads that were length coincidences:
* **Silver Dragon Wyrmling (:15210):** the lane matched `61d6b34c`, a span bound to 331 stat blocks.
* **Pteranodon (:5225, passive-only):** the lane matched a 36-character leaf, but the Senses line sits inside a four-line paragraph.

The candidate's spans are used in both cases. This also corrects the one weak lead counted in `.claude-pr/m2-native/senses-audit.md`.

**Touched batches** (the accepted batch of each lead span; each anchor is C27's):

| Batch | Components | Identity | Render | On disk |
| --- | ---: | --- | --- | --- |
| monsters | 190 | `e06a5cc7…` (schema 39) | `d26257da…` | `review-15d-m1/native-c27/preview/monsters-C27-PROPOSAL.json` (sha checked) |
| animals | 62 | `5cd4afd2…` (schema 28) | `c717d2ef…` | **no** (C16 built it, `c16-preview.json`); tracked-only recovery (recovery-c28 method) untested |
| spell-descriptions | 3 | `421092fa…` (schema 28) | `3f1876b7…` | **no**; tracked-only recovery untested |
| magic-items | 2 | `73da1705…` (schema 36) | `2fb0d9cc…` | `review-15d-m1/native-c24/preview/magic-items-C24-PROPOSAL.json` (sha checked) |

**The animal stat blocks bind spans in two batches.** Each of the 95 binds spans in both `animals` and `monsters`. Their Senses spans are in `animals`, so C28's "one batch per component" rule does not hold for them. The batch is per lead span instead.

## Rebased on recorded C28 (31 Dec, focused, local)

C28 was recorded and selected; the recording receipt was verified (`review-15d-m2/recording-c28/`), and Codex committed it in `ec968d34`. The same derivation was then rerun on the recorded bytes. No native replay or `--dry` was run, and no private input was read.

| Step | Result |
| --- | --- |
| `candidate/derive_c29.py` (`c2c34e72…`), bare run | Every assertion holds on recorded C28. All 336 header components are exactly as C27 has them; 309 / 257 / 7; Passive Perception 336 = 336. The base is `344bb8a8…` and `dry_run_base` is false. All four renders are on disk and sha-checked: monsters `d26257da…`, magic-items `2fb0d9cc…`, and the two C16 renders recovered and Codex-verified in `.claude-pr/m2-builder29/` (animals `c717d2ef…`, spell-descriptions `3f1876b7…`). |
| Outputs | `c29.json` `434f172d25fb272d07a6a0f52fb34cf7b12af1e29a90fc076fbef9541a16b2cf`, `span_leads.json` `bf6e820ec9b7982540fb349d55c8a08bda4b47ad6b3196baf1608a420b5780f3`, `passive_perception.json` `4ee9777de762a9512c0455757f896416bdc5470a03cde9b8546e1d939c43180b`, `reviewed.json` `d38f8a1543754f22b83a788ddaab574e7cc5bd7e5ae583a7bbde4406fe26f528`. These are byte-equal to `.claude-pr/m2-senses/real-1/candidate`. |
| Against `frozen-1` | The facts digest `d6b709b3…` is unchanged. Batches, anchors, `facts_added_to_mixed`, counts, leads and Passive Perception values are identical. Only the base fields, the two render paths and notes, and the candidate sha in leads/passive differ. |
| `crosscheck_c29.py` → `reports/crosscheck.json` `2b5d6587…` | Equal to frozen-1's report except the two candidate hashes. |
| `tests/test_schema41.py` (`1db93681…`) | **27 passed**. It builds its own sandbox at import with `sandbox.py build` into a temporary directory: export(`ec968d34`) + `schema41.patch`. It reads recorded C28 from that export, and the added test pins the rev, the patch and the `344bb8a8…` bytes. It passes in this worktree and in a clean 9-file tree (below). |
| `schema41.patch` (`9470c90e…`) on `ec968d34` | Every hunk applies exactly, and only the three files above differ from `ec968d34`. |
| Black, Ruff | Clean on `derive_c29.py` and `test_schema41.py` |

## Clean checkout

**Tests need nothing untracked.** `tests/test_schema41.py` reads only:
* this packet (`sandbox.py`, `schema41.patch`, `candidate/*.json`, `tests/`);
* the tracked `review-15d-m2/native-c28/candidate/c28.json`;
* git objects at `ec968d34`.

Demonstrated on 31 Dec in a tree holding only those 9 files, with `ec968d34`'s `c28.json` blob checked at `8f67d580…`, git pointed at this repository read-only, and no `.claude-pr` or working-tree `src`: 27 passed.

```
python -I -m pytest -c review-15d-m2/native-c29/tests/pytest.ini review-15d-m2/native-c29/tests/test_schema41.py
```

**The derivation also needs three untracked inputs.** Their paths are written into `c29.json`'s `pins` and `accepted_proposals`. Supply them at exactly these paths. **Do not move them**: a new path is a new candidate sha, and the builder pins `434f172d…`.

1. `.claude-pr/m2-native/frozen-inc13/c28.json` must be byte-equal to the tracked copy (`8f67d58055e9d4119354b9978670e032549647ca0159316f2eb0b1fff91872f7`). Take it from the C28 check-in:

   ```
   python -I -c "import subprocess,pathlib,hashlib,sys; d=subprocess.run(['git','cat-file','blob','ec968d34:review-15d-m2/native-c28/candidate/c28.json'],capture_output=True,check=True).stdout; p=pathlib.Path(sys.argv[1]); p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(d); print(hashlib.sha256(d).hexdigest())" .claude-pr/m2-native/frozen-inc13/c28.json
   ```

   This writes the bytes unchanged, which a shell `>` redirect may not on Windows, and prints `8f67d580…`. It was tested on a temporary path. `derive_c29.py` refuses any other bytes ("frozen inc13 moved").
2. `.claude-pr/m2-builder29/animals-C16-PROPOSAL.json` (`c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6`) and `.claude-pr/m2-builder29/spell-descriptions-C16-PROPOSAL.json` (`3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d`).
   * These are the C16 native build's renders. Both digests are in the tracked receipts `review-15d-m1/native-c16/reports/c16-preview.json` and `review-15d-m1/recording-c16/codex-approval.json`.
   * To recover them, take them from a machine holding C16's git-ignored `review-15d-m1/native-c16/preview/`, or re-run C16's own builder (`review-15d-m1/native-c16/README.md`: `stage_c11_proposals.py`, then `build_c16_preview.py --inputs <private inputs> …`).
   * Copy each to the path above and check its digest against both receipts. `derive_c29.py` refuses any other bytes ("render moved"), and the builder checks each against recorded C28's anchors.

   Re-running C16 needs the private inputs, which this lane does not read. The copies here are Codex's recovered and verified renders.

No candidate, pin or path was changed for this section.

## Evidence (focused, offline, 30 Dec; frozen-1, simulated base, historical)

| Step | Result |
| --- | --- |
| `candidate/derive_c29.py` | 309 / 257 / 7, Passive Perception 336 = 336. `c29.json` `86c01e2f…` (facts digest `d6b709b3…`, unchanged since `bb338f32…`), `span_leads.json` `ac279f09…`, `passive_perception.json` `f777321d…`, `reviewed.json` `965d52da…`. Frozen in `.claude-pr/m2-senses/frozen-1/SHA256SUMS` |
| `crosscheck_c29.py` (token re-parse, lane matcher, route roster) → `reports/crosscheck.json` `57392509…` | All 309 facts match their lines. 319 lane paragraph-level leads are equal; the other 17 are listed. 11/12 roster foes have Darkvision. The 7 exceptions are exact. |
| `tests/test_schema41.py` (sandbox only) | **26 passed** on the final files. Covers identity and lift; replay through projection, the oracle loader and persistence (7 keep the key, 302 omit it); verify_lift of the C28 preview 40→41 with every key unchanged; manifest rows; byte- and key-preservation of accepted grants; round trip and schema-41-only admission; whole-release component and feature-effect validators; leads; Passive Perception; the reading. Negatives cover all 4 senses (removal with a range, zero range, missing or extra key, unprinted sense, admitted from its own schema), the 7 exceptions (exactly those lines; refused on the other 3 senses, on a removal, under schema 40 and as a non-bool; false omitted with the same key) and Tremorsense not sight. |
| `sandbox.py check` | export + 40 + 41 == sandbox, 485 files; patch `9470c90e…` |
| Black, Ruff, mypy `--strict` | Clean: the 3 sandbox modules and the 4 scripts (`.claude-pr/m2-senses/tools/run_mypy.py`) |

**Not run:** the builder, `--dry`, a full build, recording, CI, `test_certification`, and any store or private input.
