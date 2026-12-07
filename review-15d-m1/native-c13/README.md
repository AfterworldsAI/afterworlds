# CRD Issue 15d (#231): C13 Hit Point maximum, native SIMULATED preview (review packet)

## In plain words

This is a trial run for the Owner to review. **Nothing here is accepted, recorded, published or switched on.** Accepted C12 is still the selected Rules Package, at schema 24.

The raw candidate in `../candidate-c13/` types the rules that fix a character's Hit Point maximum. This packet runs its 43 facts through the same machinery a real acceptance would use, on a private copy, to show exactly what the result would be.

- **What is added:** 43 facts on 18 components, exactly as `c13.json` states them: each class's Hit Point Die (12), each class's level 1 and fixed later-level amounts (24), the later-level gain rule (1), the Hit Point maximum increases (5: Constitution modifier, Dwarven Toughness ×2, Draconic Resilience ×2) and the multiclass rule (1).
- **What else moves with them:** 43 provenance claims, 19 expected rules, and 5 components go from `prose_bound` to `mixed` because they gain their first typed fact.
- **The format moves:** schema 24 → 25 (five new families), recorded as the verified lift `5d-lift-schema-24-to-25`. Everything accepted under an older schema reads unchanged.
- **Owner Decision, 7 December 2026:** the minimum of 1 after Constitution applies to both rolled and fixed later-level gains. See `OWNER-DECISION-2026-12-07.md`. The candidate already reads that way, so its bytes did not change.
- **What was proven:**
  - The whole build and every proof ran twice, in separate processes, one of them in a clean export of the committed builder. The preview, the three proposals and the report came out byte-for-byte identical.
  - Nine deliberately wrong versions were each refused by native validation.
  - The preview stages, reconstructs and passes its own publication gate in a private store. C12 is refused against the preview, and the preview against C12.
  - C12 is still the only selected successor, and every operation that certifies on it still does.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate revision | `1dd44c11` (`c13.json`, `d0b0bb4c92f4a20b3b2af350c2b729b75dd95cdefec666cdde5fda2479710221`, read only) |
| Schema-25 code | commit `34cd6af2` on this branch |
| Builder commit | `feb25421`; `build_c13_preview.py`, `8ea7ec8ea5cfbc138d36360ac09e31b5fee719722255b5ad8fc8fc667e8843b8` |
| Base: accepted C12 successor | `srd-5-2-1-corpus-8781d4e0-a3b-c12.json`, `9feca7350006653deb6c022c5badacbf528e836c7709c7a432a553bd2fda44c8`; oracle identity `11a613a5e846bcc18ec3f2259986db872123e71363731f1d5d1e949bcc92f444`; projection `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6`. Read only |
| Schema | `5d-representation-schema-25`, `caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e` (from schema 24, `59b5eee2…f4f5`) |
| Report | `reports/c13-preview.json`, `3ae3bc1e6d480c14285554aa425f99a9d8335a7b52312c3e92d083ff22679ee9` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c13-PREVIEW.json`, `ceea2a2cddaad69fd4a2ecc1db249694885d65b24714a2f2cc3b8e699f9acd7e` (45,586,346 bytes) |
| **Preview oracle identity** | `f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c` |
| Preview projection | `9b87c94e-e818-5e4f-9e2a-04f0271c427f`, payload hash `bfa9f2082b2d99ed4781f0c8942f4dd15aa787f9ad3761ec29515af0b6e51d8e` |

The preview oracle and the rendered proposals live in the git-ignored `preview/`. Their digests are in the report, which is committed.

## The three touched batches

| Batch | Accepted proposal (identity; declared schema) | C13 proposal identity | Rendered SHA-256 | Facts / claims / rules |
| --- | --- | --- | --- | --- |
| `character-creation-foundations` | `0d764801…5c2c9`; schema 16 | `5caebb52676ff969450c785a9e4120375a9eddc3189e1465d35a15022ef1a5ae` | `e4ef239cb59ff303fdc9ad748ed6f3ead7130e19755f58b4f00a116362f331ae` | 27 / 27 / 5 |
| `character-origins-feats` | `301572d4…a20f5f`; schema 21 | `236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150` | `2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1` | 2 / 2 / 1 |
| `classes` | `ad670f97…d4cf16`; schema 24 | `8755d637d7cd3faae5c6e09d642b4b3e22f0e70c07c73fc4026b500a3ea3225b` | `99c619833937c0d871bead3668ee2c6646785945147099477e3bcc0b702baff8` | 14 / 14 / 13 |

Each accepted proposal is pinned by rendered digest and its identity equals that batch's schema anchor in C12. Foundations is the committed old-release proposal, rebound to this release as the release-order recording did; as a control, excising and re-accepting it unchanged reproduced C12's oracle identity exactly. The three batches are excised and re-accepted in C12's anchor order under SIMULATED evidence.

Each claimed span is found, not hardcoded: it is the one span bound to that component whose text holds the quoted rule clause (for a table row, the class cell followed by its amount cell). The clause is matched, not the whole source line, because the bound span for the Constitution-increase rule ends at the rule, before the line's worked example. Each fact gets one contextual claim on that span; each (component, family, span) gets one expected rule.

## Complete source matching

Asserted by the builder with its own patterns, independent of the candidate's validator (`sweep` in the report):

- **"Hit Point maximum" / "HP maximum":** 37 lines in the SRD sources. 4 are typed (`character-creation.md`:775 and :810, `character-origins.md`:174, `classes.md`:8570); the other 33 are exactly the candidate's `left_prose_bound` list (temporary reductions and effects, not rules that set the maximum).
- **Hit Point Die rows:** 12 lines, one per class, equal to the candidate's.
- **By-class amount rows:** 8 lines (4 per table, 12 classes each), equal to the candidate's.
- **Gain rule and multiclass rule:** one line each, equal to the candidate's.
- Every number and class is re-read from the quoted line here and compared with the fact (die faces and class name, row amount and row classes, minimum, increase amount, "another Sorcerer level", "total character level is 1").
- All 12 class records state one die, one level 1 amount and one fixed amount.

## What changed between C12 and the preview

All of this is asserted by the builder and written to the report under `preservation`.

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly 18 differ, each only by its candidate facts (9,216 → 9,259), plus the 5 handling moves |
| Provenance | 51,964 → 52,007: the 43 new claims; none removed |
| Review units | 17 changed, each only by added rules (19 in all) |
| Obligations | changed only on the 17 candidate records |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Schema | 24 → 25 |
| Lift list | C12's nine, plus exactly `5d-lift-schema-24-to-25` (verified over all six collections) |
| Acceptance rows of the other 21 batches | identical, in order |
| Acceptance rows of the three batches | re-issued under SIMULATED evidence, same counts and order: batch rows differ only in `rule` and `proposal_identity`; record rows (152 / 172 / 1,028) and review-unit rows (11 / 33 / 36) only in `reviewer` and `accepted_at`; anchors name the C13 proposals at schema 25 and move to the end of the anchor order |

A control shows the comparison detects a dropped fact. "Only by its candidate facts" compares a component's facts as a set: the serialized file keeps facts in canonical order, not in the order they were added. (The first full build failed this one check because it assumed append order; the check was corrected and both runs reported here used the corrected builder.)

## What the recorded rules say

Computed from the preview's own bytes (`native.hit_point_cases`), not from the candidate file:

| Check | Result |
| --- | --- |
| **Floor, rolled:** Fighter rolls 1 with modifier −5 | the level adds 1 |
| **Floor, fixed:** Wizard takes the fixed 4 with modifier −5 | the level adds 1 |
| No floor needed: Fighter, levels 1–3, rolled 7 then fixed 6, modifier +1 | 26 |
| **Multiclass:** Fighter 1 then Wizard 1, modifier +1 | 16 (11 + the Wizard's fixed 4 + 1, not its level 1 amount) |
| Multiclass: Wizard 1 then Fighter 1, modifier +1 | 14 |
| **Dwarven Toughness** (a species trait, held from level 1) at character levels 1, 2, 5 | +1, +2, +5, across classes |
| **Draconic Resilience** at Sorcerer levels 1–6 | 0, 0, +3, +4, +5, +6 |
| Draconic Resilience, Sorcerer 3 / Fighter 2 / Sorcerer 4 | +4: only Sorcerer levels count |
| Draconic Resilience, Sorcerer 2 / Fighter 3 | 0: the feature is not yet gained |
| Fighter at level 3 with modifier +2 instead of +1 | +3. This is two whole recomputations compared; the typed increase fact itself is only read back as "1 per level attained per Constitution modifier point" |

**Acquired-grant timing.** The level at which Draconic Resilience starts is not in the new fact; it is the level 3 its own accepted `progression_entry` states on the same component. The preview keeps that fact and adds the increases beside it. A species trait has no such entry and is held from character level 1.

**The delivered check, unchanged.** `sheet_legality.py` is not edited. The rules the preview states equal the rules its tests read from the raw candidate (`tests/pipeline/rpg/c13_rules.py`). Run on real character state built on the selected C12 index, a level 2 Wizard with Constitution 3 (level 1: 6 − 4 = 2), it judges both floor cases the same: rolled 1 and fixed 4 are legal at maximum 3 and `inconsistent` at maximum 2.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Wrong versions refused**, with the refusing findings recorded in the report:

  | Wrong version | Refused for |
  | --- | --- |
  | Barbarian's die changed to d10 | the expected rule is unmet; the claim names an undeclared element |
  | Fighter states a second die | "states 2 hit_point_die facts; a class has at most one" |
  | Fighter's level 1 row names a species | "not a class record of this draft" |
  | Fighter's level 1 row names the Wizard again | "2 facts state the level_1 amount of classes.wizard" |
  | Gain rule stated a second time | "a release states it at most once" |
  | Gain minimum of 0 | "below its least source-valid value 1" |
  | Draconic per-level increase made `once`, class kept | "class_key is stated only with level_gained" |
  | Dwarven Toughness left `prose_bound` while holding its facts | "prose_bound handling with typed facts" |
  | Multiclass fact without its claim | the fact has no provenance; the expected rule is unmet |

- **Stage, reconstruct, gate:** in a private copy of the release store, persist → reconstruct → re-identify is clean for the preview and for C12 lifted to schema 25. Each passes its own publication gate; each is refused against the other.

## Older schemas

- `verify_lift` passes for 24 → 25 on accepted C12 over all six collections. C12 lifted to 25 has the same representation, and records exactly that one lift.
- C12 as committed is legal under schema 24 and under schema 25.
- Every schema a C12 batch is anchored at (15, 16, 19, 20, 21, 24) has a registered lift path to 25.
- The three accepted proposals (declared at 16, 21 and 24) are each legal under 25 before any fact is added.
- Declared at schema 24, the preview has 73 violations and each of the 43 new facts is refused; at schema 25 it has none.

## C12 remains selected

- `committed_inputs_for` still returns accepted C12, byte for byte, declaring schema 24 under the schema-25 build. C12 is not superseded and is the release's only claimant.
- `CERTIFIED_RELEASE` is C12's projection `1093cf94-…`. The preview's projection is different and is not in the committed oracle directory. The committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) are bound by digest in the report and unchanged by the run.
- All 23 executable operations certify on C12 except `contest`, which refuses `missing_authority` by design (no overrides in this check). Every operation refuses on the preview with `incompatible_certification`.

**Finding for a later recording.** No operation's governing set moves, and every governing fingerprint under the preview equals its manifest pin. A recording would move `CERTIFIED_RELEASE` and the template digests of the 17 records with changed components; it must recompute this on its own head.

## How it was run

- **"Private disposable copy", as read here.** The schema-25 code is committed on this isolated branch (`34cd6af2`), as schema 24 was for C11. The build itself touches only private copies: the release store is copied into temporary directories, and outputs go to the git-ignored `preview/`.
- **Private inputs**, digest-checked, never edited and not in the repository:
  - the accepted `character-origins-feats` proposal (rendered `9705cf1d…f1fe`) and `classes` proposal (rendered `771948ad…6637`);
  - the release store `rel/afterworlds.db` (`9b427fff4d9ceebeff9ebe03f3d1d788cdb7ae1cb717786b48cb47c272e8c6f9`);
  - `rel/leaves.json` (`700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7`).
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet, used in place and unchanged (pinned).
- **Two runs, separate processes, at the same time.** Run A in a `git archive` export of `feb25421` wrote everything fresh (`ALL PROOFS PASSED`, 1,591 s). Run B in this worktree rebuilt everything and found the preview and proposals identical to an earlier build's, then wrote the same report (`ALL PROOFS PASSED`, 1,590 s). Preview, proposals and report are byte-identical between the export and the worktree. The report holds no times, process ids or paths.

Reproduce, from a checkout of `feb25421` or later on this branch with Python 3.12 and the project's dependencies:

```
PYTHONIOENCODING=utf-8 PYTHONPATH=src python review-15d-m1/native-c13/build_c13_preview.py --inputs <private inputs>
```

`<private inputs>` holds `proposals/character-origins-feats-C8-PROPOSAL.json`, `proposals/classes-C11-PROPOSAL.json`, `rel/afterworlds.db` and `rel/leaves.json`. `--dry` runs the source sweeps and span matching only (about 20 s). Outputs are write-once: with the committed report present, a rerun fails unless it reproduces it exactly.

## Checks

- **black, ruff:** clean on the changed source, tests and the builder. **mypy `src/`:** clean (354 files).
- **Focused tests (diagnostics only, serial):** the new `test_hit_point_facts.py` and every touched schema test file: 1,649 passed; reference alternatives, character origins, schema-6 succession and `test_oracle.py`: 212 passed.
- **Expected failures while schema 25 has no recorded successor (measured on `34cd6af2`, diagnostics only).** `test_accepted_release_publication.py`: 13 failed, 14 passed, the same split as schema 24 before C11 was recorded (`../native-c11/README.md`). The gate refuses the committed C12 artifact (declared at schema 24) under the schema-25 build with `SCHEMA_MISMATCH`, publication is `INCOMPLETE`, and the runtime then answers `UNPUBLISHED`; the thirteenth failure is a refusal test that now also sees `SCHEMA_MISMATCH`. Only this file was measured; other tests that publish or resolve the certified release will fail the same way. They go green when C13 is recorded, not before.
- **`tests/pipeline/rpg/test_sheet_legality.py`:** 25 passed in the same run.
- **Scope.** `git diff --name-only 1dd44c11 HEAD` lists only this packet, four files under `src/afterworlds/ingestion/mechanical/` (`projection.py`, `representation.py`, `schema_lift.py`, `validation.py`) and schema tests. `sheet_legality.py`, `oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`, `c13.json` and the committed oracle files are not in it.
- **Not run:** the full repository suite and coverage gate, pip-audit, Graphify (its script is not in this worktree), and detect-secrets. The report holds many SHA-256 digests, which detect-secrets flags; `.secrets.baseline` was left untouched, so they need baseline entries before any push.

## Owner acceptance

The decision is whether to accept this exact simulated C13 package for recording. Its file SHA-256 is `ceea2a2cddaad69fd4a2ecc1db249694885d65b24714a2f2cc3b8e699f9acd7e` and its oracle identity is `f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c`.

Accepting it also accepts the candidate's readings as stated in the pinned `c13.json` and `../candidate-c13/DECISION-EVIDENCE.md`, including the 33 "Hit Point maximum" clauses left as prose.

## Not done (held)

Owner acceptance, recording a C13 successor, landing schema 25 on `main`, any selector, active-release or publication change, recertification, inventory regeneration, the separate sheet-legality follow-ups, push, PR or merge.
