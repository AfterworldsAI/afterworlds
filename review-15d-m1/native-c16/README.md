# CRD Issue 15d (#231): C16 fixed creature XP, native SIMULATED preview (review packet)

## In plain words

This is a trial run for review. **Nothing here is accepted, recorded, published or switched on.** Recorded C15 is still the selected Rules Package, at schema 27. No gameplay is closed by this packet.

The raw candidate in `../candidate-c16/` types the XP each creature's stat block prints, with its printed in-lair alternative. This packet runs its 336 facts through the same machinery a real acceptance would use, on a private copy, to show exactly what the result would be.

- **What is added:** 336 `creature_experience_points {experience_points, in_lair}` facts, one on each creature profile (the component carrying `creature_size`), in four batches:

  | Batch | Facts |
  | --- | --- |
  | `spell-descriptions` | 4 |
  | `magic-items` | 2 |
  | `animals` | 95 |
  | `monsters` | 235 |

  The candidate's table of cases is in `../candidate-c16/README.md`.
- **What else moves with them:** 336 provenance claims and 336 expected rules, one each. There are no handling moves: every profile was already `mixed`.
- **The format moves:** schema 27 → 28. There is one new family and no vocabulary. The change is recorded as the verified lift `5d-lift-schema-27-to-28`.
- **What is unchanged:** every other fact, and in particular the existing creature families. `CreatureChallengeFact` remains unstated.
- **Outside this packet:**
  - GM discretionary XP for non-combat challenges;
  - deciding defeat or neutralization and recording it in world state;
  - party credit and division;
  - adding XP to a character;
  - deciding "in lair";
  - any reader of the new facts.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate | `c16.json`, `98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e` |
| Schema-28 code and tests | commit `aa335a0e` on `crd-15d/creature-xp-preview`, on top of recorded C15 (`b26fd11d`) |
| Packet | commit `cdfd0dfc` |
| Builder | `build_c16_preview.py`, `ff49936f9814ef53cf1028bf1dc1d21f93eaf7cbec09adeff3e584985bdf240f` (equal to `builder_sha256` in the report) |
| Delta check | `delta_check.py`, `2a0086bc350f0f31e19baeaf0f9263f801d4e9a41eec2fca8a32c9868b6a9708` |
| C11 proposal staging | `stage_c11_proposals.py`, `503d955ffe38c0ff454a2be4267d6e3c7c0353679c880d8f90070ba0dbb835e9` |
| Base: recorded C15 | `srd-5-2-1-corpus-8781d4e0-a3b-c15.json`, `f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595`; oracle identity `817e97bf…04d6`; projection `82d3eacc-a0b8-5110-98eb-d747789e942b`. Read only |
| Schema | `5d-representation-schema-28`, `bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d` (from 27, `66c262b0…bf9c`) |
| Report | `reports/c16-preview.json`, `ec644eec99d416946993015ac9d59b958080dcce1f166ff035c41667d66992e0` |
| Independent delta report | `reports/c16-delta.json`, `e5629736c79fbf8b8ac72d6104a479197d57f8ed42a45400065ee308ae040036` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c16-PREVIEW.json`, `28ab5f747fd201cbd371084bcf761e641bb0eade471ca11a350739fd7778228f` (45,989,541 bytes) |
| **Preview oracle identity** | `7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a` |
| Preview projection | `ef142713-f553-5673-8cc7-8317c0947081`, payload hash `02cecf774ea684925e974998fe87a1b0b5a66353219fc9664c4bc544fbfa62f1` |

The report records `base_code_revision` `b26fd11d` because the build ran on the uncommitted working tree. Between that run and commit `aa335a0e`, the only edits were a Black reformat of `delta_check.py` (rerun after the reformat, giving an identical report) and Ruff's import sort in `test_fact_families.py`. No `src/` file and not the builder changed.

The preview oracle and the four rendered proposals live in the git-ignored `preview/`. Their digests are in the report.

## The four touched batches

The batches are re-accepted in C15's anchor order, and the other 20 batches are untouched. Each touched batch is excised and re-accepted under SIMULATED evidence:
- reviewer `SIMULATION - not an Owner approval`;
- `accepted_at` `2026-12-08T00:00:00Z`.

Each accepted proposal is the one its batch was last recorded from. All four declare schema 24 and are legal under 28 before any fact is added.

| Batch | Last recorded | Accepted proposal (identity; rendered SHA-256) | C16 rendered SHA-256 |
| --- | --- | --- | --- |
| `spell-descriptions` | C11 | `e02aa0f1…8b47`; `39704077…b7cb` | `3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d` |
| `magic-items` | C11 | `cde88861…aaac`; `bcb89f27…9dd1` | `3ceccf5cbda9a145b38bd4faf97c35bfa40ee0dba77958949eac1c7e9531a4a0` |
| `animals` | C11 | `57442df9…68e2`; `26416b00…b20c` | `c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6` |
| `monsters` | C12 | `41e7e0dd…79fe`; `ac402ec0…c93c` | `a263621947942fa8d1086e8ed48d2ad1be3682084175e863fee1af8702feb7cb` |

**Replay control.** The same excise and accept with no fact added gives recorded C15 lifted to schema 28:
- the oracle identity is the same, `a4890844…22c9`;
- everything outside the acceptance evidence is equal;
- the representation equals recorded C15's.

**Spans are found, not hardcoded.** Each fact's CR line is searched in its profile's bound spans in the pinned 5c leaves and occurs in exactly one. Each claim is `CONTEXTUAL` on that span. The report lists every claimed span.

## Preservation: C15 against the preview

The builder asserts this (`preservation` in the report), and `delta_check.py` asserts it again independently.

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly the 336 candidate components differ, each only by its one fact (9,292 → 9,628 facts). There are no handling changes |
| New-family facts | 0 → 336, equal to the candidate |
| Provenance | 52,040 → 52,376: one `CONTEXTUAL` claim per new fact, none removed |
| Review units | 336 changed, each only by its one added rule |
| Obligations | 336 creature records changed, each only by gaining the new family |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Lift list | C15's, plus exactly `5d-lift-schema-27-to-28`, verified over all six collections |
| Acceptance rows of the other 20 batches | identical, in order |
| Acceptance rows of the four touched batches | Same counts and order. Each batch row differs only in `rule` and `proposal_identity`. Record rows and review-unit rows differ only in `reviewer` and `accepted_at`. The anchors name the C16 proposals at schema 28 and move to the end of the order |

The unmoved creature families are compared by component and claim, C15 against the preview, and are identical. A control shows that the comparison detects a dropped fact.

`delta_check.py` uses the standard library only and imports no project code. It places each fact by its stat block's heading slug, independently of the C10 correspondence, and checks the table above. Result: "all checks passed" on preview `28ab5f74…228f`.

## What the typed facts say (`native.reward_cases`)

These are read from the preview's own bytes. Each value is `(experience_points, in_lair)`.

| Case | Stated | Label |
| --- | --- | --- |
| Goblin Warrior / Bugbear Warrior / Fire Giant | 50 / 200 / 5,000 | matches the table |
| Gold Dragon Wyrmling (value printed before "XP") | 700 | matches the table |
| Adult Red Dragon | 18,000, in lair 20,000 | lair |
| Lich | 33,000, in lair 41,000 | lair |
| Cat (CR 0) | 10 | CR 0 prints 10 |
| Seahorse, Shrieker Fungus, Figurine's Giant Fly (CR 0) | 0 | CR 0 prints 0 |
| Draconic Spirit, Avatar of Death (no CR) | 0 | no challenge rating |
| Archmage | 8,000 | **conflict** (the report's label for the table discrepancy; the printed 8,000 governs, see below) |

`in_lair` is a printed alternative. The fact never chooses between the two values.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Wrong versions refused.** Each was refused, and the report holds the findings:

  | Wrong version | Findings | Refused because |
  | --- | --- | --- |
  | Archmage set to the table's 8,400 | 3 | the expected rule finds no fact on the span, and the changed fact has no provenance |
  | Adult Red Dragon's in-lair value dropped | 3 | the same |
  | Lich's base and in-lair values swapped | 3 | the same |
  | Negative XP | 5 | below its least source-valid value 0 |
  | In-lair 0 | 5 | below its least source-valid value 1 |
  | In-lair equal to XP | 5 | "an in-lair XP equal to the printed XP states no alternative" |
  | A second XP on a profile | 2 | at most one per profile |
  | XP on a rule record | 2 | it sits only on a creature profile |
  | XP on a creature's `actions` | 2 | the same |
  | Goblin Warrior's XP without its claim | 2 | the fact has no provenance |

- **Stage, reconstruct, gate.** This ran in a private copy of the release store. Persist, reconstruct and re-identify are clean for the preview and for C15 lifted to 28 (projection `de862bbf-…`). Each passes its own publication gate and is refused against the other.
- **Older schemas.** Declared at schema 27, every new fact is refused ("no 'creature_experience_points' family"); under 28 every new fact is admitted. `verify_lift` passes for 27 → 28 on recorded C15.

## C15 remains selected

- `committed_inputs_for` still returns recorded C15 byte for byte, declaring schema 27 under the schema-28 build. C15 is the release's only unsuperseded claimant.
- `CERTIFIED_RELEASE` is still C15's projection `82d3eacc-…`. The preview is not in the committed oracle directory.
- The run left unchanged the committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`). They are bound by digest in the report.
- **Readers:** no runtime or mapper file is edited, and nothing reads the new facts. On all 336 touched records, every other fact (1,005 components) is identical.
- **For a later recording:** no governing set or fingerprint moves. The 336 creature records have a changed component, so a recording would move `CERTIFIED_RELEASE` and those records' template digests, and must recompute them on its own head.

## Source discrepancy (resolved by the source; see `ARCHMAGE-XP-ADDENDUM.md`)

- **Archmage** prints `CR 12 (XP 8,000; PB +4)` (`monsters-A-Z.md`:10881, and the official PDF p. 305). The CR/XP table gives 8,400 for CR 12. This is a genuine discrepancy inside the source, not a transcription error, and both printed values are kept. The fact types the stat block's printed 8,000, and that is the Archmage's reward:
  - the stat block's CR line gives "the Experience Points characters receive for defeating a monster" (`rules-glossary.md`:1364);
  - that specific statement supersedes the general CR table (`playing-the-game.md`:105–109, `monsters.md`:205–207);
  - the Gameplay Toolbox's encounter budget also spends the stat block's XP (`gameplay-toolbox.md`:965).

  No Owner ruling is needed. This corrects an earlier claim, following a Codex review finding. The frozen "undecided" text in `c16.json` and `reviewed.json` is superseded by the addendum, not edited. It is the only one of the 331 rated stat blocks that differs from the table.

## Known missing authority (not a source ambiguity)

- **"in lair".** 27 stat blocks print an in-lair XP. SRD 5.2.1 defines no lair and no rule for when a creature is in one. Both printed values are typed; which one applies cannot be decided from SRD authority. This is the same gap that already makes in-lair legendary uses refuse at runtime.

The readings the candidate states are listed in `../candidate-c16/README.md`: CR 0 printing 0 or 10, the four reversed lines, in-lair equal to the next CR's XP, and summoned creatures using their stat block's XP.

## How it was run

- **Private inputs**, each checked against its digest and none edited:
  - The three C11 proposals (`spell-descriptions`, `magic-items`, `animals`) were not on disk. `stage_c11_proposals.py` exported the C11 packet's commit `e7594a3a` with `git cat-file`. It reran that packet's own builder (`private_inputs`, `build`, `render`) and wrote them to the git-ignored `preview/inputs/proposals/`. Each is byte-equal to its C11 recording pin.
  - The `monsters` C12 proposal (`ac402ec0…`) was read in place from the C12 packet's git-ignored `preview/`, in the sibling checkout `D:/AI/Claude/15d-combat-entry/afterworlds`. That location was not among the inputs named for the task; it is bound by its digest.
  - The release store `rel/afterworlds.db` and `rel/leaves.json` (`700b502b…42f7`) were read in place from `D:/AI/Claude/issue-15d-c11-native-work/inputs`.
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet were used in place, unchanged, and pinned.
- **Runs:**
  1. `--dry` (sweeps and span matching only): passed.
  2. The full build in this worktree printed `ALL PROOFS PASSED` after 1,939 s.
  3. `delta_check.py`: "all checks passed".

  No clean-export rerun was made, unlike C15.

Reproduce from a checkout of `cdfd0dfc` or later, with Python 3.12 and the project's dependencies:

```
python review-15d-m1/native-c16/stage_c11_proposals.py
python review-15d-m1/native-c16/build_c16_preview.py --inputs <private inputs> --proposals review-15d-m1/native-c16/preview/inputs/proposals <dir holding monsters-C12-PROPOSAL.json>
python review-15d-m1/native-c16/delta_check.py
```

Outputs are write-once: with the committed reports present, a rerun fails unless it reproduces them exactly.

## Checks

- **black, ruff:** clean on the changed source, tests and packet scripts. **mypy `src/`:** clean.
- **Focused tests (diagnostics only, no coverage):**
  - `test_creature_experience_points_facts.py` (new): 350 passed.
  - The touched schema test files, plus the schema-6 succession, multiclass entry, oracle and oracle-succession tests: 2,884 passed. The last change to them was Ruff's import sort in `test_fact_families.py`.
- **Expected failures until a recording.** As with C13–C15, tests that publish the certified release are expected to fail under the schema-28 build: the gate refuses the committed C15 artifact, which declares schema 27. These were not run here.
- **Scope.** Against `b26fd11d`, only these changed:
  - the two C16 packet directories;
  - four files under `src/afterworlds/ingestion/mechanical/`;
  - schema tests and their bounded fixture.

  `oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`, the committed oracles and every runtime and mapper file are untouched.
- **Not run:**
  - the full suite and coverage gate;
  - pip-audit;
  - Graphify (the refresh was denied in this session);
  - a clean-export reproduction.

## Not done (held)

Not done here:
- Codex verification;
- recording a C16 successor, or landing schema 28 on `main`;
- any selector, publication or recertification change;
- any reader of the new facts;
- a push, PR or merge.
