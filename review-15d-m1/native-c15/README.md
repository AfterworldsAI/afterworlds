# CRD Issue 15d (#231): C15 multiclass entry prerequisites, native SIMULATED preview (review packet)

## In plain words

This is a trial run for review. **Nothing here is accepted, recorded, published or switched on.** Recorded C14 is still the selected Rules Package, at schema 26.

The raw candidate in `../candidate-c15/` types the Multiclassing Prerequisites rule and the Primary Ability row of all twelve classes' Core Traits tables. This packet runs its 13 facts through the same machinery a real acceptance would use, on a private copy, to show exactly what the result would be.

- **What is added:** 13 facts on 13 components in two batches, exactly as `c15.json` states them:
  - 12 `class_primary_ability` facts, one on each `classes.<class>` › `core_traits`;
  - 1 `multiclass_prerequisite` fact on `character_creation.multiclassing` › `prerequisites`, `{minimum_score: 13, of_new_class: true, of_current_classes: true}`.

  The table of classes is in `../candidate-c15/README.md`.
- **Alternatives and conjunctions keep the printed connective.**
  - Fighter's "Strength or Dexterity" is `any_of: [strength, dexterity]`.
  - Monk and Ranger "Dexterity and Wisdom", and Paladin "Strength and Charisma", are `all_of`.
  - A single ability is `all_of` with one member.
- **What else moves with them:** 13 provenance claims and 13 expected rules, and `prerequisites` goes from `prose_bound` to `mixed`. The twelve `core_traits` were already `mixed`.
- **The format moves:** schema 26 → 27. There are two new families and no vocabulary. The change is recorded as the verified lift `5d-lift-schema-26-to-27`. Everything accepted under an older schema reads unchanged.
- **What is unchanged:** the existing multiclass entry grants on all twelve classes (`multiclass_proficiency_grant`, `multiclass_skill_proficiency_choice`), their components and their claims, along with Hit Point Dice and saving throws. This is proven, not assumed (see "Preservation").
- **What was proven:**
  - Replaying both batches with nothing added gives back recorded C14 exactly.
  - Sixteen deliberately wrong versions were each refused by native validation.
  - The preview stages, reconstructs and passes its own publication gate in a private store. C14 is refused against the preview, and the preview against C14.
  - A separate standard-library script, which shares no code with the builder, confirms that the preview is C14 plus exactly these facts.
  - C14 is still the only selected successor, and every operation that certifies on it still does.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate | `c15.json`, `658afc8ef8c88f959a6006246c46b8699aabe8264bd02af549ed4788b265c318` (commit `f62b744f`, read only) |
| Schema-27 code | commit `f62b744f` on this branch, on top of recorded C14 `main` (`88d13cbf`) |
| Builder | commit `2b3f5bc7`; `build_c15_preview.py`, `16eb65ce38466d3bcdbd820ce0fd58be62d63e998cfce7f5dd6910c34d41eb35` |
| Delta check | commit `32c967e`; `delta_check.py`, `adb3121ee0fe3a8cc930dab22c5bf4f0d31193d2bccb912cb1861daecefab23b` |
| Base: recorded C14 successor | `srd-5-2-1-corpus-8781d4e0-a3b-c14.json`, `dfbf56ea0e2c9b1f0f0240dae5bf069622f2c0e8bc8bdf9e6589158f082b015e`; oracle identity `a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210`; projection `0c04114b-1e10-5eca-807c-176a5e0c124a`. Read only |
| Schema | `5d-representation-schema-27`, `66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c` (from schema 26, `af15dc59…2948`) |
| Report | `reports/c15-preview.json`, `504b3568d1017d6f81972e79681f6f29152e4c1a0bdc75d47ebce7e0854240fa` |
| Independent delta report | `reports/c15-delta.json`, `3716a37c76ab79df9c893ff4e75bc23569d4121c9dc5457cd6e4aff7a5d1ea79` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c15-PREVIEW.json`, `831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1` (45,603,498 bytes) |
| **Preview oracle identity** | `817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6` |
| Preview projection | `82d3eacc-a0b8-5110-98eb-d747789e942b`, payload hash `c0abb944736bbbd5207babe6e74e108018f13a52190632ed0804694a080dc1d0` |

The preview oracle and the two rendered proposals live in the git-ignored `preview/`. Their digests are in the report, which is committed.

## The two touched batches

Re-accepted in C14's anchor order. Each is excised and re-accepted under SIMULATED evidence (reviewer `SIMULATION - not an Owner approval`, `accepted_at` `2026-12-08T00:00:00Z`). The other 22 batches are not touched.

| Batch | Accepted proposal (identity; declared schema; rendered SHA-256) | C15 proposal identity | C15 rendered SHA-256 | Facts / claims / rules |
| --- | --- | --- | --- | --- |
| `classes` | `8755d637…225b`; schema 25; `99c61983…baff8` | `a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581` | `52e9acde99a2107edd9956b0cfb13a95a8222fb7939ddccda5113866dfd0dbe7` | 12 / 12 / 12 |
| `character-creation-foundations` | `019b8018…0a9e`; schema 26; `57d5c7a3…1191` | `af2a47b655c34aca1f916f4626eb5a41dd3a347f42a2a704db89e4f6fd5cfb80` | `4aadfa18124bd4079c4d1b0dd82556c670ced1eaa4b800797a883ec1062611cf` | 1 / 1 / 1 |

Each accepted proposal is the one its batch was last recorded from:
- `classes`: the C13 packet's rendered output, equal to the C13 recording pin. C14 did not touch this batch.
- `character-creation-foundations`: the C14 packet's rendered output, equal to C14's schema anchor for the batch.

Both are legal under schema 27 before any fact is added.

**Replay control.** The same excise and accept, with both proposals redeclared at schema 27 and no fact added, gives recorded C14 lifted to schema 27. The oracle identity is the same (`2ff1db5c…e4cb`), and every part of the file outside the acceptance evidence is equal. The representation equals recorded C14's. So the excise-and-accept step changes nothing by itself.

**Spans are found, not hardcoded.** Each fact's quoted needle is searched in all of its component's bound spans in the pinned 5c leaves and occurs in exactly one. Every claim is `CONTEXTUAL` on that span, and every expected rule is keyed by component, family and span:

| Component | Claimed span | Review unit |
| --- | --- | --- |
| `classes.barbarian/core_traits` | `1b44dce7-3c45-59ff-a269-a042e0826857` | `classes/barbarian` |
| `classes.bard/core_traits` | `73a15de1-87fe-504d-9fc1-8253175bfad7` | `classes/bard` |
| `classes.cleric/core_traits` | `1b3e6f7f-bf6a-5b29-8bac-45808cafd3bc` | `classes/cleric` |
| `classes.druid/core_traits` | `5e29d7a9-14b0-5b46-984f-32941631b224` | `classes/druid` |
| `classes.fighter/core_traits` | `5bae2240-b5c8-5e5e-8069-1c077312521f` | `classes/fighter` |
| `classes.monk/core_traits` | `ffecf855-ed96-5042-8654-49f86f398b6f` | `classes/monk` |
| `classes.paladin/core_traits` | `4186658b-3701-57d4-b064-028906ee7375` | `classes/paladin` |
| `classes.ranger/core_traits` | `e357b4c1-dc21-545f-9c2b-dd3dc20b10e3` | `classes/ranger` |
| `classes.rogue/core_traits` | `e15857ee-0ac7-5b19-bf6d-ddd9069b70f0` | `classes/rogue` |
| `classes.sorcerer/core_traits` | `81821344-a26a-58b6-ab15-fd971182ab7b` | `classes/sorcerer` |
| `classes.warlock/core_traits` | `347f4f5f-2de3-5072-b4a6-e6809f51e0bd` | `classes/warlock` |
| `classes.wizard/core_traits` | `6b37ee42-7341-50da-ba0c-cf9778c8edf0` | `classes/wizard` |
| `character_creation.multiclassing/prerequisites` | `76fd798c-37a5-5f00-b264-d71be048933c` | `character-creation-foundations/multiclassing` |

## Pinned text and complete source matching

The pinned sources are `classes.md` `2012dfa3…e5bb` and `character-creation.md` `1c8f4773…7c42`, both under `docs/sources/community/dnd-5e-srd-markdown/`. The builder makes the following checks with its own patterns, independently of the candidate's validator (`sweep` in the report):

- **Primary Ability rows:** 12 rows are printed, one per Core Traits table. They equal the candidate's facts and a copy typed by hand in the builder, connective included.
- **"primary ability" lines:** there are 17, plus the 12 cells of the Class Overview table. Each is typed or is on the candidate's prose list. The Overview table agrees with every row.
- **Scores of 13:** exactly three clauses state a least-13 score:
  - `character-creation.md`:891 is the rule, typed here;
  - `equipment.md`:74 (Heavy) is already `ability_score_requirement`;
  - `feats.md`:71 (Grappler) is already `feat_prerequisite`.

  The last two are unchanged.
- **The rule** is quoted from :891 under the "Prerequisites" heading: *"To qualify for a new class, you must have a score of at least 13 in the primary ability of the new class and your current classes."* The 13 and both scopes are re-read from that line.

## Preservation: what changed between C14 and the preview

Asserted by the builder (`preservation` in the report) and again by `delta_check.py`.

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly the 13 candidate components differ, each only by its one fact (9,279 → 9,292 facts) and, for `prerequisites`, its handling |
| New-family facts | 0 → 12 `class_primary_ability` + 1 `multiclass_prerequisite`, equal to the candidate |
| Provenance | 52,027 → 52,040: one `CONTEXTUAL` claim per new fact; none removed |
| Review units | 13 changed, each only by its one added rule |
| Obligations | 13 records changed, each only by gaining its new family. `prerequisites` stays in its record's prose list because it is `mixed` |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Schema | 26 → 27 |
| Lift list | C14's eleven, plus exactly `5d-lift-schema-26-to-27`, verified over all six collections |
| Acceptance rows of the other 22 batches | identical, in order |
| Acceptance rows of the two touched batches | Re-issued under SIMULATED evidence with the same counts and order. Each batch row differs only in `rule` and `proposal_identity`. Their record rows (1,028 and 152) and review-unit rows (36 and 11) differ only in `reviewer` and `accepted_at`. The two anchors name the C15 proposals at schema 27 and move to the end of the anchor order |

**Named families, unchanged.** The builder compares these families by component and by claim, C14 against the preview:
- `multiclass_proficiency_grant`: 12;
- `multiclass_skill_proficiency_choice`: 12;
- `multiclass_hit_points`: 1;
- `hit_point_die`: 12;
- `saving_throw_proficiency_grant`: 14;
- `feat_prerequisite`: 13;
- `ability_score_requirement`: 2.

All are identical. A control shows the comparison detects a dropped fact.

### Independent delta check (`delta_check.py`)

It uses the standard library only and imports no project code, nothing from the builder and nothing from the candidate. It reads recorded C14, the preview and the two SRD sources, and parses the Core Traits rows and :891 itself. It asserts:
- every row of the table above;
- that the 12 entry-grant components and their claims are unchanged;
- that SIMULATED evidence appears on the two touched batches only.

Result: all checks passed on preview `831dd70c…deb1`.

## What the typed rules say

These cases are computed from the preview's own bytes (`native.entry_cases`), not from the candidate file. A character qualifies when each of its current classes, and the new class, has its primary ability met at the minimum score: every member of `all_of`, or at least one member of `any_of`. **That last clause is the "or" reading** (see "Source ambiguities"). The three cases that depend on it are labelled `or_reading`.

| Case | Qualifies |
| --- | --- |
| Source example: Barbarian STR 13 into Druid, WIS 13 / WIS 12 | yes / no |
| Barbarian STR 12 into Druid WIS 13 | no |
| Rogue DEX 13 into Wizard INT 13 (exactly 13 passes) | yes |
| Wizard INT 12 into Rogue | no |
| Into Monk with DEX 13, WIS 13 / DEX 13, WIS 12 | yes / no |
| Into Paladin with STR 13, CHA 12 | no |
| Paladin STR 13, CHA 15 into Bard / Paladin STR 12, CHA 15 into Bard | yes / no |
| Ranger DEX 13, WIS 13 into Cleric | yes |
| Wizard and Cleric into Warlock, all 13 / Cleric WIS 12 | yes / no |
| Fighter STR 12, DEX 12 into Rogue | no |
| `or_reading`: Fighter STR 13, DEX 8 into Barbarian | yes |
| `or_reading`: Fighter DEX 13, STR 8 into Rogue | yes |
| `or_reading`: into Fighter with DEX 13 only | yes |

All 17 cases are as expected. The rows name five abilities; no class's primary ability is Constitution.

**The delivered readers, unchanged.** No runtime or mapper file is edited, and nothing reads the new facts yet. `grants.py` and `sheet_legality.py` select facts by type, so an added family is invisible to them. The builder proves this:
- every other fact on the 13 touched records is identical (150 components compared);
- C14's recorded Hit Point behaviour matrix (`08bdc06a…5022`, reused, not copied) gives the same 27 results on C14 and on the preview.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Wrong versions refused.** Each wrong version is refused; the report records the full findings for each.

  | Wrong version | Findings | Refused for (first finding) |
  | --- | --- | --- |
  | Fighter's "or" made "and" | 3 | the expected rule finds no fact of the family on the span; the changed fact has no provenance |
  | Monk's "and" made "or" | 3 | the same |
  | Paladin's Charisma dropped | 3 | the same |
  | Fighter states both `any_of` and `all_of` | 5 | "a primary ability states exactly one of ['any_of', 'all_of']" |
  | Wizard states neither field | 5 | the same rule, with `got []` |
  | Fighter `any_of` of one ability | 5 | "any_of offers at least two abilities; one is all_of" |
  | Ranger names Wisdom twice | 5 | "a primary ability names each ability at most once" |
  | Monk states a second primary ability | 2 | "record classes.monk: states 2 class_primary_ability facts; a class has at most one" |
  | A primary ability on the multiclassing record | 2 | "class_primary_ability sits only on a class record's core_traits" |
  | The rule stated a second time | 2 | "multiclass_prerequisite: stated 2 times …; a release states it at most once" |
  | The rule at 12 | 3 | the expected rule finds no fact on the span; the changed fact has no provenance |
  | The rule at 0 | 5 | "minimum_score 0 is below its least source-valid value 1" |
  | The rule for no class | 5 | "a multiclass prerequisite applies to the new or the current classes" |
  | `prerequisites` left `prose_bound` with the rule | 1 | "prose_bound handling with typed facts" |
  | The rule without its claim | 2 | the fact has no provenance; the expected rule finds no fact on the span |
  | Monk's primary ability without its claim | 2 | the same |

  A changed value (Fighter "and", Paladin without Charisma, the rule at 12) is a well-formed fact. It is refused because it is not the fact the claim and expected rule were bound to. The source-backed provenance catches it; a shape rule does not.
- **Stage, reconstruct, gate:** in a private copy of the release store, persist → reconstruct → re-identify is clean for the preview and for C14 lifted to schema 27 (projection `60ac9abe-…`). Each passes its own publication gate, and each is refused against the other.

## Older schemas

- `verify_lift` passes for 26 → 27 on recorded C14 over all six collections. C14 lifted to 27 has the same representation and records exactly that one lift.
- C14 as committed is legal under schema 26 and under schema 27.
- Every schema a C14 batch is anchored at (15, 16, 19, 20, 24, 25, 26) has a registered lift path to 27.
- The two accepted proposals (declared at 25 and 26) are legal under 27 before any fact is added.
- Declared at schema 26, the preview has 13 violations, and each of the 13 new facts is refused ("whose closed union has no 'class_primary_ability' family"). At schema 27 it has none.

## C14 remains selected

- `committed_inputs_for` still returns recorded C14 byte for byte, declaring schema 26 under the schema-27 build. C14 is not superseded and is the release's only claimant.
- `CERTIFIED_RELEASE` is C14's projection `0c04114b-…`. The preview's projection is different and is not in the committed oracle directory.
- The committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) are bound by digest in the report and unchanged by the run.
- Every executable operation certifies on C14, except `contest`, which refuses `missing_authority` by design (no overrides in this check). Every operation refuses on the preview with `incompatible_certification`.

**Finding for a later recording.** No operation's governing set moves, and every governing fingerprint under the preview equals its manifest pin. Thirteen records have a changed component: `character_creation.multiclassing` and the twelve `classes.<class>` records. A recording would move `CERTIFIED_RELEASE` and those records' template digests, and it must recompute this on its own head.

## Source ambiguities (not decided here)

The candidate states these readings; the typed facts do not decide them.

1. **How an "or" row meets the rule.** :891 says "a score of at least 13 in the primary ability" and does not say how this applies to a class that prints "Strength or Dexterity". Its only example uses single-ability classes. The fact keeps the printed connective (`any_of`). The natural reading, that either score at 13 suffices, is used only by the three `or_reading` cases above.
2. **"and" rows.** "Dexterity and Wisdom" is read as both abilities needing 13. This is less open, but it is a reading of the same sentence.
3. **"Your current classes"** is read as every class the character already has a level in. The rule is stated only for qualifying for a *new* class, so nothing is typed for a further level in a class already held.

Left as prose (unchanged and listed in `../candidate-c15/reviewed.json`):
- the Class Overview table;
- the three advice lines naming the primary ability (:130, :351, :485);
- the Barbarian/Druid example on :891.

## How it was run

- **Private inputs.** Each was digest-checked, none was edited, and none is in the repository:
  - the `classes` proposal C13 was recorded from (rendered `99c61983…baff8`), read in place from the C13 packet's git-ignored `preview/` in a sibling checkout. **This location was not among the inputs named for the task.** It is disclosed here, and it is bound by its digest, which equals the C13 recording pin;
  - the `character-creation-foundations` proposal C14 was recorded from (rendered `57d5c7a3…1191`), read in place from the C14 packet's git-ignored `preview/`;
  - the release store `rel/afterworlds.db` (`9b427fff…c6f9`) and `rel/leaves.json` (`700b502b…42f7`), from the existing C13 private inputs.
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet, used in place and unchanged (pinned).
- **Runs**, each a separate process:
  1. `--dry` (source sweeps and span matching only): passed.
  2. The full build from the committed builder in this worktree. It wrote the preview, both proposals and the report, and printed `ALL PROOFS PASSED` after 1,794 s. `delta_check.py` then printed "all checks passed".
  3. **Clean export.** `git archive` of `32c967e` (2,797 entries) was unpacked into an empty directory, and the builder and `delta_check.py` were run there, with that tree's `src` first on the path. The tree held no output of any earlier run, so all four files were written fresh. The builder printed `ALL PROOFS PASSED` after 2,602 s, and the delta check printed "all checks passed". The fresh outputs are byte-identical to the worktree's:
     - preview `831dd70c…deb1`;
     - proposals `52e9acde…0dbe7` and `4aadfa18…11cf`;
     - report `504b3568…40fa`;
     - delta report `3716a37c…ea79`.

     The two scripts in the export hash the same as the committed ones. The session may not write outside this worktree, so the export was inside the git-ignored `preview/`, and it was deleted after the comparison. It is a separate tree holding only committed files, and the builder asserts that the `afterworlds` it imports is under its own tree's `src`. It is not a separate machine or a separate Python installation.
- **Verified reports.** Codex committed the native and independent verification reports at `7fa8d956` before authorizing recording. The two files match the hashes above.
- The report holds no times, process ids or paths.

Reproduce, from a checkout of `32c967e` or later on this branch, with Python 3.12 and the project's dependencies:

```
python review-15d-m1/native-c15/build_c15_preview.py --inputs <private inputs> --classes <classes C13 proposal> --foundations <Foundations C14 proposal>
python review-15d-m1/native-c15/delta_check.py
```

`<private inputs>` holds `rel/afterworlds.db` and `rel/leaves.json`. Outputs are write-once: when the committed report is present, a rerun fails unless it reproduces the report exactly.

## Checks

- **black, ruff:** clean on the changed source, the changed tests and the packet scripts. **mypy `src/`:** clean.
- **Focused tests (diagnostics only, serial, no coverage):**
  - The new `test_multiclass_entry_facts.py`: 30 passed.
  - The touched schema test files: 2,683 passed. They were run before the last fix to `test_multiclass_entry_facts.py`, which was rerun on its own afterwards.
  - Schema-6 succession, reference alternatives, character origins, Hit Point facts, `test_oracle.py` and `test_oracle_succession.py`: 283 passed. These read the selected release, which is still recorded C14.
- **Expected failures while schema 27 has no recorded successor (diagnostics only).** `test_accepted_release_publication.py`: 13 failed and 14 passed, the same split as at C13 and C14.
  - Under the schema-27 build, the gate refuses the committed C14 artifact, which is declared at schema 26. The failure categories include `schema_mismatch`; the rest of that set was cut off in the captured output and was not read. The runtime then answers `UNPUBLISHED`.
  - Other tests that publish the certified release will fail the same way. They go green when C15 is recorded, not before.
  - This is not fixed here: the ways to make it pass are a recording or a change to the gate's schema contract, and both are outside this packet.
- **Scope.** `git diff --name-only 88d13cbf HEAD` lists only:
  - the two C15 packet directories;
  - four files under `src/afterworlds/ingestion/mechanical/` (`projection.py`, `representation.py`, `schema_lift.py`, `validation.py`);
  - schema tests with their bounded fixture.

  `oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`, the committed oracle files and every runtime and mapper file are not in it.
- **detect-secrets:** the report files carry SHA-256 digests that the hook may flag. `.secrets.baseline` was left untouched, as for C13 and C14, so these need baseline entries before any push.
- **Not run:**
  - the full repository suite and coverage gate;
  - pip-audit;
  - Graphify (the refresh command was denied in this session).

## Codex verification under delegated authority

Codex has Owner-delegated authority to approve verified SRD data. The decision is whether to verify this exact simulated C15 package for recording:
- file SHA-256 `831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1`;
- oracle identity `817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6`.

Verifying it also verifies the candidate's readings as stated in the pinned `c15.json`, including the three source ambiguities above. The Owner has not personally approved C15.

## Not done (held)

Not done here:
- verification, recording a C15 successor, or landing schema 27 on `main`;
- any selector, active-release or publication change;
- recertification or inventory regeneration;
- any runtime or mapper reader of the new facts;
- a push, PR or merge.
