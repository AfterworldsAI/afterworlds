# CRD Issue 15d (#231): C17 Rage and Primal Knowledge, native SIMULATED preview (review packet)

## In plain words

This is a trial run for review. **Nothing here is accepted, recorded, published or switched on.** Recorded C16 is still the selected Rules Package, at schema 28. No reader reads the new facts yet, so no roll changes.

At Barbarian 3, Primal Knowledge lets a raging Barbarian make an Acrobatics, Intimidation, Perception, Stealth or Survival check as a Strength check. In recorded C16 Rage is all prose, so a reader can neither enter it nor offer the option. The raw candidate in `../candidate-c17/` types the least that playing this needs. This packet runs its five facts through the acceptance machinery on a private copy.

- **What is added:** five facts on four components of the `classes` batch:

  | Component | Fact | Span |
  | --- | --- | --- |
  | `classes.barbarian.rage/rage` | `action_economy {cost: bonus_action}` | `b95bbb21-…` |
  | `…rage/strength_advantage` | `advantage` on the subject's Strength ability checks, and on its Strength saving throws | `ceaf529d-…` (one span, one expected rule) |
  | `…rage/duration` | `effect_lasts {end_of_turn, next, subject}` | `349ffdd0-…` |
  | `classes.barbarian.primal_knowledge/primal_knowledge` | `check_ability_option {strength; acrobatics, intimidation, perception, stealth, survival; while_active rage/rage}` | `343b1755-…` |

- **What moves with them:** five `CONTEXTUAL` claims and four expected rules. Three handling moves, `prose_bound` → `mixed`: `rage`, `strength_advantage` and `duration`. Primal Knowledge was already `mixed`.
- **The format moves:** schema 28 → 29. Two new families (`effect_lasts`, `check_ability_option`) and no vocabulary, recorded as the verified lift `5d-lift-schema-28-to-29` (commit `64a3b573`).
- **Unchanged:** the other three Rage components (`damage_resistance`, `rage_damage`, `no_concentration_or_spells`), still fact-free prose. Primal Knowledge's skill choice. Every other fact in the file.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate | `c17.json`, `61ccf10dcb8f12f20b79e0fffbf7d1740dd2074ef96a38d7c5d0795b629f145d` |
| Schema-29 code and tests | commit `64a3b573` on `crd-15d/primal-rage-play`, on top of `8842d01f` (#231) |
| Builder | `build_c17_preview.py`, `7bae67cbbfcfe2d77f44607e0daa24d8e490d45447301fe46c90289d833a5f86` (committed in `04f0d5db` before the run; equal to `builder_sha256` in the report) |
| Delta check | `delta_check.py`, `f1427cfa8ca707bdd7e1a1ae81ab75b4653cfc7fffe88b949378260669eff710` |
| Base: recorded C16 | `srd-5-2-1-corpus-8781d4e0-a3b-c16.json`, `6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5`; oracle identity `7a305841…d37a`; projection `ef142713-f553-5673-8cc7-8317c0947081`. Read only |
| Schema | `5d-representation-schema-29`, `abf0de9daa37fd9939a51ad8b3d3c4f0422a29fb448b40f4ac8df36dd55c7b73` (from 28, `bc74d62b…432d`) |
| Accepted `classes` proposal (C15) | identity `a1da46fa…2581`, rendered `52e9acde…dbe7`, schema 27; legal under 29 |
| **C17 `classes` proposal** | identity `fc7cd4b30142ed52fb6df6bba6e7111d9356d7bf79dd7ce079142448653d22c6`, rendered `d241e6fa6f44a4d832cec4f673b3867c8a8bcf2301a35b0d080d8f9fe4592038` (3,040,056 bytes) |
| Report | `reports/c17-preview.json`, `71ffd05ca5ef3f64cf7965ad4ecb8f314c92dccd2007ed1fde10d0c4dd1ebd7c` |
| Independent delta report | `reports/c17-delta.json`, `a955007f0e1079d62b887b296987fe910ae9eb93b66d7d0d5662a3866982cf79` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c17-PREVIEW.json`, `f221c29a86da5d3bfb007d5b9292cb9c580a364ef70e86efec201d9fdc6976ed` (45,968,282 bytes) |
| **Preview oracle identity** | `8f9d763536073f48815ab9f125e5f7e8702f45e8478f3c5b5f084de7e7094b0e` |
| Preview projection | `f03687cd-5847-5730-afaf-4b957a023b3e`, payload hash `358d2c77e1770679a929472eb604bfe803dbebcf1f65c79b835c594dde1d3edc` |

The report records `base_code_revision` `8842d01f`, which is the candidate's baseline revision. The build ran on commit `04f0d5db`, which holds the schema-29 code (`64a3b573`) and the committed builder. Between `64a3b573` and this packet no `src/` or `tests/` file changed, so the focused test runs on the schema commit still stand. The packet's digests are in the secrets baseline (`21f996a9`).

The preview oracle and the proposal live in the git-ignored `preview/`.

## The touched batch

`classes` alone is excised against its C15 proposal and re-accepted under SIMULATED evidence (reviewer `SIMULATION - not an Owner approval`, `accepted_at` `2026-12-09T00:00:00Z`). The other 23 batches are untouched.

**Spans are found, not hardcoded.** Each fact's printed sentence is searched in its component's bound spans in the pinned 5c leaves and occurs in exactly one. That span is then held to the id read from C16.

**Replay control.** The same excise and accept with nothing added gives recorded C16 lifted to 29:
- the oracle identity is the same, `1661eb9b…248a`;
- everything outside the acceptance evidence is equal;
- the representation equals C16's.

## Preservation: C16 against the preview

The builder asserts this, and `delta_check.py` asserts it again independently. The delta check uses the standard library only and parses classes.md for itself; it reports "all checks passed".

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly the four candidate components differ, each only by its facts and the stated handling (9,628 → 9,633 facts) |
| Reused families | `action_economy` 4 → 5 and `advantage` 38 → 40: every accepted fact is kept, only the candidate's are added |
| New families | 0 → 1 `effect_lasts` and 1 `check_ability_option` |
| Provenance | 52,376 → 52,381: one `CONTEXTUAL` claim per fact, none removed |
| Review units | `classes/barbarian` only, gaining four rules |
| Obligations | `classes.barbarian.rage` and `classes.barbarian.primal_knowledge` only, each gaining just its new families |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Lift list | C16's plus exactly `5d-lift-schema-28-to-29`, verified over all six collections |
| Acceptance rows | Other 23 batches identical, in order. `classes`: 1 batch, 1,028 record and 36 review-unit rows. Each differs only in evidence and its rule or proposal identity; the anchor names the C17 proposal at schema 29 |

## What the typed facts say (`native.feature_cases`)

These are read from the preview's own bytes:
- **Entry:** a Bonus Action.
- **Strength Advantage:** advantage on the subject's Strength ability checks and on its Strength saving throws.
- **Duration:** until the end of the subject's next turn.
- **Primal Knowledge:** Strength is offered for exactly Acrobatics (normally Dexterity), Intimidation (Charisma), Perception (Wisdom), Stealth (Dexterity) and Survival (Wisdom). It is offered for none of the other 13 skills; Athletics is already Strength. The option waits on the typed entry component `classes.barbarian.rage/rage`.
- **Together:** a Strength check made under the option is a Strength ability check, so the typed Strength Advantage reads on it. The option replaces nothing; the normal ability stays available.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Malformed variants:** all 19 are refused, and the report holds the findings:

  | Variant | Findings | Refused because |
  | --- | --- | --- |
  | Entry made an Action; duration made this turn, or the start of the next; Stealth dropped | 3 each | the expected rule finds no such fact on its span |
  | Strength saves made Disadvantage | 2 | the changed fact has no claim |
  | Duration to the end of a day | 5 | "lasts to the start or end of a turn, not of a day" |
  | Athletics added; a Dexterity option naming Acrobatics | 5 each | "names no skill its ability already governs" |
  | Skills out of order | 5 | "each skill once, in alphabetical order" |
  | No skills | 5 | "at least one skill" |
  | A second duration; a second option | 2 each | "a component has at most one" |
  | Duration or option on `glossary.dash` | 4 each | "sits only on a class feature" |
  | Option waiting on a missing component, or on a glossary rule | 4 each | "no class feature component of this release" |
  | Duration left `prose_bound` | 1 | "prose_bound handling with typed facts" |
  | Option or Strength saves without their claim | 2 / 1 | no provenance |

- **Older schemas:** declared at 28, both new-family facts are refused ("no 'check_ability_option' / 'effect_lasts' family"). The three reused-family facts are admitted under 28 and 29. `verify_lift` passes for 28 → 29 on recorded C16.
- **Stage, reconstruct, gate:** run in a private copy of the release store. Persist, reconstruct and re-identify are clean for the preview and for C16 lifted to 29 (projection `ffeb9af6-…`). Each passes its own publication gate and is refused against the other.

## C16 remains selected

- `committed_inputs_for` returns recorded C16 byte for byte, declaring schema 28 under the schema-29 build. C16 is the only unsuperseded claimant.
- `CERTIFIED_RELEASE` is still `ef142713-…`, and every executable operation certifies on it, except `contest` (`missing_authority`, as before). The preview is refused (`incompatible_certification`) by every operation.
- The run left the committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) unchanged. They are bound by digest in the report.
- **Readers:** no runtime or mapper file is edited. On the two touched records the delivered index sees C16's one fact plus exactly the five candidate facts.
- **For a later recording:** no governing set or fingerprint moves. Two records have changed components, so a recording moves `CERTIFIED_RELEASE` and those records' template digests, and must recompute them on its own head.

## How it was run

- **Private inputs**, each checked against its digest and none edited:
  - **The `classes` C15 proposal** was read in place from the C15 packet's git-ignored `preview/` in the sibling checkout `D:/AI/Claude/15d-multiclass-prerequisites/afterworlds`. That location was not among the inputs named for the task; it is bound by digest.
  - **The release store** `rel/afterworlds.db` and `rel/leaves.json` (`700b502b…42f7`) were read in place from `D:/AI/Claude/issue-15d-c11-native-work/inputs`.
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet were used in place, unchanged, and pinned.
- **Runs:**
  - `--dry`: passed.
  - Full build: `ALL PROOFS PASSED` after 1,187 s.
  - `delta_check.py`: "all checks passed".
  - No clean-export rerun was made.

```
python review-15d-m1/native-c17/build_c17_preview.py --inputs <private inputs> --classes <classes-C15-PROPOSAL.json>
python review-15d-m1/native-c17/delta_check.py
```

Outputs are write-once: with the committed reports present, a rerun fails unless it reproduces them exactly.

## Not done (held)

Not done here:
- Codex or Owner verification and recording;
- any selector, publication or recertification change;
- any runtime reader of the facts (Rage entry, the check option, the end of Rage, the refusals listed in `../candidate-c17/README.md`);
- delivered-turn proof;
- a push, PR or merge.
