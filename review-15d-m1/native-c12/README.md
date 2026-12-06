# CRD Issue 15d (#231): C12 sunlight Disadvantage, native SIMULATED preview (review packet)

## In plain words

This is a trial run for the Owner to review. **Nothing here is accepted, recorded, published or switched on.** Accepted C11 is still the selected Rules Package.

The raw candidate in `../candidate-c12/` adds the "while in sunlight" Disadvantage for the Shadow, the Vampire Spawn and the Vampire, in the form C11 already uses for five other creatures. This packet runs those three facts through the same machinery a real acceptance would use, on a private copy, to show exactly what the result would be.

- **What is added:** 3 facts, one on each stat block's `traits` component, exactly as `c12.json` states them.
- **What else moves with them:** 3 provenance claims and 3 expected rules (one per fact, on the span holding the quoted line), and the Shadow's `traits` goes from `prose_bound` to `mixed` because it gains its first typed fact. Nothing else in the Rules Package changes.
- **What does not change:** the format. Schema 24 is kept and no lift is recorded.
- **What was proven:**
  - The whole build and every proof ran twice, in separate processes. The preview, the proposal and the report came out byte-for-byte identical.
  - Five deliberately wrong versions were each refused by native validation.
  - The preview stages, reconstructs and passes its own publication gate in a private store. C11 is refused against the preview, and the preview against C11.
  - C11 is still the only selected successor, and every operation that certifies on it still does.

## Identities

| Item | Identity |
| --- | --- |
| Code revision built on | `e231e1499bb9e1a7ffb484ab9702fc5194caa47e`, from a clean export (see "How it was run") |
| Raw candidate | `../candidate-c12/c12.json`, `7ee357028e901bcb276be0195afe90995b1d0c6ff052680519c8e5f0f44469b8`. Read only; committed at `7b372d6` with this digest |
| Source | `docs/sources/community/dnd-5e-srd-markdown/monsters-A-Z.md`, `e6581e2a330cd900dacbc321d9cb9533362f3b81e3f4adef342baf1b1a4864c2`, lines 14965, 17606 and 17706 |
| Base: accepted C11 successor | `srd-5-2-1-corpus-8781d4e0-a3b-c11.json`, `787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af`; oracle identity `9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740`; projection `b6f63629-5934-50cb-b5fd-169681743dba`. Read only |
| Prior accepted `monsters` batch | the C11 proposal, rendered `0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe`, identity `4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765`, equal to C11's `monsters` schema anchor |
| Schema | `5d-representation-schema-24`, `59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5`, unchanged |
| Builder | `build_c12_preview.py`, `e82514aef1102b87078d84e2db739faa2a69d2efb3059b381dc000c0d4433093` |
| Report | `reports/c12-preview.json`, `c2be36d519472a69e3a04603c98c8624814488790a386347f3688f6beda72f24` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c12-PREVIEW.json`, `fb7b9a5462d3905e8050a852133e96f33b1c7bc62d2689c1e777fd72c528f39c` (45,600,773 bytes) |
| **Preview oracle identity** | `11a613a5e846bcc18ec3f2259986db872123e71363731f1d5d1e949bcc92f444` |
| Preview projection | `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6`, payload hash `6180b7716b9809e7df471d3e4cde1a47e63dcb313dd0d84fdd5aff9f2174601d` |
| C12 `monsters` proposal | identity `41e7e0ddbe1c4f9b05e95282a270ab4b075e9b1ff70959de202b05996d7279fe`, rendered `ac402ec0be70b367be85de0d14f671191ce0b35dab192e74e43c4c5b7524c93c` |

The preview oracle and the rendered proposal live in the git-ignored `preview/` (see `.gitignore` here). Their digests are in the report, which is committed.

## The three facts

| Stat block | Entry | Effect while in sunlight | Claimed span | Handling |
| --- | --- | --- | --- | --- |
| Shadow | Sunlight Weakness | Disadvantage on D20 Tests (one `d20_test` effect) | `50f8aa15-1f53-52a5-95e0-d773c75cbee9` | `prose_bound` → `mixed` |
| Vampire Spawn | Sunlight | Disadvantage on ability checks and attack rolls | `25c9cc18-233a-51ab-8648-0767cb5ba86a` | `mixed`, unchanged |
| Vampire | Sunlight | Disadvantage on ability checks and attack rolls | `bb435c93-dd10-510d-939c-9515d1a1e472` | `mixed`, unchanged |

Each span is found, not hardcoded: it is the one span bound to that `traits` component whose text holds the quoted source line. The claim and the rule follow the accepted Sunlight Sensitivity precedent (for example the Wight): one contextual claim on that span and one `creature_roll_modifier` expected rule in that stat block's review unit.

## What changed between C11 and the preview

All of this is asserted by the builder and written to `reports/c12-preview.json` under `preservation`.

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly 3 differ, each only by its one candidate fact (9,213 → 9,216 facts), plus the Shadow's handling |
| Provenance | 51,961 → 51,964: the 3 new claims; none removed |
| Review units | 3 changed, each only by one added rule |
| Obligations | changed only on the 3 records |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Schema and lift list | identical |
| Acceptance rows of the other 23 batches | identical, in order |
| Acceptance rows of `monsters` | re-issued under SIMULATED evidence: 1 batch row (only `rule` and `proposal_identity` differ), 3,139 record rows and 414 review-unit rows (only `reviewer` and `accepted_at` differ). The builder asserts the counts; the field-level comparison was a separate read-only check of the preview bytes against C11. Its anchor names the C12 proposal and moves to the end of the anchor order, as re-acceptance always does |
| Typed sunlight facts | the five C11 stat blocks before; those five and these three after |

A source sweep for "While in sunlight … Disadvantage" finds eight clauses: the five C11 types and these three. A control shows the comparison detects a dropped fact.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Wrong versions refused**, with the refusing findings recorded in the report:

  | Wrong version | Refused for |
  | --- | --- |
  | Shadow left `prose_bound` while holding the fact | "prose_bound handling with typed facts" |
  | Shadow's D20 Tests changed to saving throws | the claim names an undeclared element; the changed fact has no provenance; the expected rule is unmet |
  | Vampire Spawn's fact dropped, claim kept | the claim names an undeclared element; the expected rule is unmet |
  | Vampire's fact stated twice | "duplicate typed fact" |
  | Vampire's fact without its claim | the fact has no provenance; the expected rule is unmet |

- **Stage, reconstruct, gate:** in a private copy of the release store, persist → reconstruct → re-identify is clean for the preview and for C11. The preview passes its own publication gate and C11 still passes its own. C11 is refused against the preview, and the preview against C11.

## C11 remains selected

- `committed_inputs_for` still returns accepted C11, byte for byte. C11 is not superseded and is the release's only claimant.
- `CERTIFIED_RELEASE` is C11's projection `b6f63629-…`. The preview's projection is different and is not in the committed oracle directory. The committed oracle files are unchanged by the run.
- All 23 executable operations certify on C11 except `contest`, which refuses `missing_authority` by design (it needs the Owner-adopted S1 component; this check runs with no overrides). Every operation refuses on the preview with `incompatible_certification`.
- The selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) are bound by digest in the report and are identical at `e231e14` and at the branch head this packet is committed on.

**Finding for a later recording (measured at `e231e14`).** No operation's governing set moves, and every governing fingerprint under the preview equals its manifest pin. Recording C12 would move `CERTIFIED_RELEASE` to the new projection and the three creatures' template digests (only those three records have changed components), but no fingerprint would need re-pinning. `capability.py` imports none of the modules changed after `e231e14`, but a recording must recompute this on its own head.

## How it was run

- **Clean export.** The branch worktree had another session's uncommitted runtime edits, so the builder ran in a `git archive` export of `e231e14` with `../candidate-c12/` copied in at its pinned digest. The builder is byte-identical in both places. The authority paths the builder reads (`src/afterworlds/ingestion/`, the native scripts, the source file, the selector files) are identical between `e231e14` and the committing head.
- **Private inputs**, copied and digest-checked, never edited and not in the repository:
  - the C11 rendered `monsters` proposal (`0074a60a…`);
  - the release store `rel/afterworlds.db` (`9b427fff4d9ceebeff9ebe03f3d1d788cdb7ae1cb717786b48cb47c272e8c6f9`), only ever copied into temporary directories;
  - `rel/leaves.json` (`700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7`).
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet, used in place and unchanged (pinned).
- **Two runs, separate processes.** Run 1 wrote the three outputs (`ALL PROOFS PASSED`, 1,335 s). Run 2 rebuilt everything and found each output identical to run 1's (`ALL PROOFS PASSED`, 1,319 s). The report holds no times, process ids or paths, so it is itself reproducible.

Reproduce, from a checkout of the pinned revision with Python 3.12 and the project's dependencies:

```
PYTHONIOENCODING=utf-8 PYTHONPATH=src python review-15d-m1/native-c12/build_c12_preview.py --inputs <private inputs>
```

`<private inputs>` holds `proposals/monsters-C11-PROPOSAL.json`, `rel/afterworlds.db` and `rel/leaves.json`. Outputs are write-once: with the committed report present, a rerun fails unless it reproduces it exactly.

## Checks

- **black and ruff:** clean on the builder.
- **detect-secrets 1.5.0:** no findings in the builder (digest lines carry `pragma: allowlist secret`) or this README. It flags 35 values in `reports/c12-preview.json`; all are SHA-256 digests, not secrets. `.secrets.baseline` belongs to other work and was left untouched, so those 35 need baseline entries before a push if the hook requires them.
- **Not run:** mypy on the builder, the repository test suite, and Graphify. This packet changes no source or test file.

## Owner acceptance

The decision is whether to accept this exact simulated C12 package for recording. Its file SHA-256 is `fb7b9a5462d3905e8050a852133e96f33b1c7bc62d2689c1e777fd72c528f39c` and its oracle identity is `11a613a5e846bcc18ec3f2259986db872123e71363731f1d5d1e949bcc92f444`.

Accepting it also accepts the candidate's readings, as stated in the pinned `c12.json` (`readings_to_check` and `left_prose_bound`): the Shadow's rule as one `d20_test` effect, the vampires' entry name "Sunlight" on `traits`, and the 20 Radiant start-of-turn damage left as prose.

## Not done (held)

Owner acceptance, recording a C12 successor, any selector, active-release or publication change, recertification, inventory regeneration, push, PR or merge.
