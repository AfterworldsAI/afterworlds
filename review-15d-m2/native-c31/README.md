# CRD Issue 15d C31: ending a turn in another creature's space (REVIEW MATERIAL)

This folder is the native C31 preview packet. It is review material only. The packet itself records, selects, certifies, publishes and activates nothing, and its scripts never write `src/`, a store, a baseline, C30 or an earlier packet. It was prepared on 31 Dec 2026 by the native lane (Claude), which has no acceptance authority.

## Status (1 Jan 2027)

- **Owner decision.** The Owner approved counterpart option A on 31 Dec 2026, and the decision is settled. Its record is ADR-005d Decision 4 ("Amended by Owner Decision 2026-12-31") and the partly resolved `docs/architecture/known_unknowns.md` entry "Counterpart establishment outside transport".
- **Schema 43** is landed in `src`:
  - `projection.py` and `schema_lift.py` are exactly `schema43.patch`.
  - `representation.py` is the patch plus prose-only docstrings recording the decision. The schema hash `8c448039…` is unchanged.
- **C31 is recorded** as `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c31.json` (`5c662d2366256f7f76edd1243271fe5608e5c881668ceac5c34e349be8d35197`), by Codex under the Owner's delegation for verified SRD data. The record is [`../recording-c31/`](../recording-c31/README.md):
  - receipt `codex-approval-2026-12-31.md` (`4d7aaba4…`);
  - approval copy `approval-c31.json` (`5b0ebd40…`);
  - `recorded-followup.json` (`dfa85528…`, mode `record`, 2027-01-01T07:48:41Z);
  - the verify rerun `verify-rerun/recorded-followup.verify.json` (`c5d8f649…`, mode `verify`, identical apart from the mode).
- **The recording differs from this preview only in evidence.** The differences are `reviewer`, `accepted_at` and `rule`, on `combat-damage-breaking` alone: 1 batch, 163 record and 5 review-unit rows. The other 23 batches equal C30's.
- **Selection.** C31 is selected and certified, with versions `15b-d20-35` / `15b-manifest-25`. Nothing is published or activated.
- **Fingerprints.** No governing fingerprint moved between C30 and C31 (see Selection below). The certified-release projection moved, as every recording does.

The sections below keep the packet's history. Where a statement was true only before the native run or the Owner decision, it is marked *(historical)* and corrected in place.

## Why

SRD `playing-the-game.md`:1015, *Moving around Other Creatures*:

> If you somehow end a turn in a space with another creature, you have the Prone condition (see "Rules Glossary") unless you are Tiny or are of a larger size than the other creature.

Recorded C30 types `play.combat/ending_in_occupied_space` only as `condition_effect {prone, applies}`: mixed, `no_identified_structured_use`, with no `applies_when` and no qualifier. It states neither the trigger nor the exception, so the rule was **not already supported**. That is why `spatial_turn.SHARED_LANDING` holds a fall into a shared space (review-15d-m2/README.md, Known gaps).

## The C31 change: one component, no fact change

```
play.combat/ending_in_occupied_space   (batch combat-damage-breaking, span 6db8d972…)
  facts           unchanged: condition_effect prone applies   (fact key e756f5850569798d)
  applies_when    {"kind": "ends_turn_in_occupied_space"}                       # schema 43
  fact_qualifiers [{fact_key: e756f585…, option_key: "",
                    applies_when: size_comparison, negated,
                      any_of [{measured: subject, category: tiny},
                              {measured: subject, relation: larger, at_least: 1,
                               reference: counterpart}]}]
  + one contextual fact_qualifier claim on 6db8d972 (the component's own bound span)
  handling, reasons, binding, references, review units: unchanged
```

- The qualifier has the same shape as Grappled's accepted `movable`; only the relation differs.
- The applicability carries no claim of its own, just as `glossary.falling/prone_on_landing`'s does not. It rests on the component's prose binding.

## Schema 43 (`schema43.patch`, 3 files)

- **`ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE`** (`ends_turn_in_occupied_space`). A bare kind with no fields. It holds when the subject's own turn ends while its space and another creature's overlap.
- **Counterpart rule** (`component_participant_violations`).
  - An un-negated instance of the kind establishes the counterpart ("the other creature"). On the component it covers every scope; on an option it covers that option only.
  - Negated, or inside `ANY_OF`, it establishes nothing.
  - Before schema 43, only `MovementTransportFact` established a counterpart, and the establishing fact set is still that alone.
  - The rule is gated transitively: the kind cannot be read under 42.
- **Registration.**
  - `_SCHEMA_43_VOCABULARY_MEMBERS` / `_MEMBER_INDEX`;
  - a manifest row;
  - `_VERSION_STATES`;
  - the projection's registries;
  - `SCHEMA_43_HASH` = `8c448039678479f9790a9a3170cbc611a6dd44ca9c152c18dd0ff7aaa9d8ba77`;
  - the lift `5d-lift-schema-42-to-43`.
- **Closure.** The new manifest row renders the whole live `ApplicabilityKind` (19 members) through `_SCHEMA_40_VOCABULARY_ALL`, and no row renders null (the C30 shard-5 detector).
- No family, field, value object or component key is added.

## Known Unknown: settled by the Owner (option A)

*(historical)* When the packet was built, `known_unknowns.md` listed "Counterpart establishment outside transport" as open, and this preview's counterpart rule was exactly the widening that entry described. The packet offered two options:

- **A**: the widening as drafted, at component and option scope.
- **B**: an unbuilt, unchecked sketch without `COUNTERPART`.

**The Owner approved A on 31 Dec 2026**, component-local and option-local exactly as previewed, with the subject's own turn. B was not pursued.

- **Updated.** The `ParticipantRole` docstring and the KU entry are updated in `src`/`docs`, as the packet said integration would require.
- **Still unresolved.** Attack/target (Unarmed Strike's Grapple/Shove), third-party comparisons (Black Pudding and Ochre Jelly Split) and any other establishing structure are **expressly left unresolved**.
- **Not in the contract hash.** Nothing hashed states the rule; it lives in docstrings, which the schema hash ignores.

## Readings (SRD first)

1. **Whose turn.** The rule prints "end **a** turn". C31 reads it as the subject's own turn, and the **Owner settled this with option A**.
2. **Larger** means at least one size category larger. An equal size gives Prone.
3. **Several creatures in the space.** The fact states one instance, and the runtime evaluates each. With a smaller and a not-smaller creature both there, the per-instance reading gives Prone.
4. **Bodies.** A dead creature's body holds no space. This is the existing runtime reading, unchanged.
5. **Sizes belong to the runtime.** A token footprint can't tell Tiny, Small and Medium apart, so the consumer reads true sizes (`shared_space`, through `grapple.sizes_of`). No native data is missing. Lifting `SHARED_LANDING` belongs to the runtime lane.

## Files

| File | Role |
|---|---|
| `candidate/c31.json` | The hand-stated, source-quoted candidate (`f77d9e61…`) |
| `schema43.patch` | The 3-file delta on `REV` (`f2c988c0…`), written by `make_patch.py` (`c4f33750…`); `.gitattributes` marks it `-text -whitespace`, as for schemas 36–42 |
| `sandbox.py` | Exports `REV` from git blobs and applies the patch; exactly 3 files differ, each at its pin (`4ce3e733…`) |
| `build_c31_preview.py` | The builder. It edits the C28 render of the one touched batch, then runs the library's excise → `accept_proposal` chain with SIMULATED evidence, as C28/C29 did. Store-free by default; `--inputs` adds the native half. **Current: `b9d7515b58be60ecdd3e3cd016608d038d04055ef5ef0abdf6884b6e02f0dbb5`**; history below |
| `delta_check.py` | Independent and stdlib only (`2fc1117d…`). It parses the expected change from the SRD sentence and compares raw JSON against C30, plus an `ast` enum diff against REV |
| `tests/test_schema43.py` | 15 focused tests on a fresh sandbox (`eaefcdec…`) |
| `run_on_sandbox.py` | Runs repository test nodes with `afterworlds` imported from a sandbox (`422efc7c…`) |
| `controls/replay_controls.py` | Replays only the corrected negative controls (`c0b53d3d…`), using the builder's own `Env.native_controls` |
| `controls/c31-native-controls.json` | The corrected controls' result (`ebe2ef63…`), the supplement the approval names |
| `controls/ADDENDUM-2026-12-31.md` | Why the first run's controls were wrong and how they were fixed (`dff2913d…`) |
| `reports/c31-preview.json` | The **positive native run's** report (`f6b9e030…`; see Pins) |
| `reports/c31-delta.json` | `delta_check.py`'s report (`308621f5…`) |

### Builder digests, in order

| Builder sha256 | What ran on it |
|---|---|
| `79fc6d70…` *(historical)* | The store-free build and the 10 store-free controls (31 Dec). Its report `d4ef2481…` was overwritten by the native run below and is not kept. The preview and proposal it wrote are byte-identical to the native run's |
| `d562bef19e5ec81a04c16afd646276e4f9fee28a2320c0008564b68bc4a3780f` | **The positive native run** (`--inputs`) on `.claude-pr/m2-next/native/sandbox-c31`, against the pinned G1 ingestion store `9b427fff…` (outside this worktree). It wrote `reports/c31-preview.json` = `.claude-pr/m2-next/native/native-result.json` (`f6b9e030…`) |
| *(not recorded)* | The same builder, Black-formatted; no run is claimed on it |
| `b9d7515b…` (current) | The corrected negative controls (`Env.native_controls`), replayed by `controls/replay_controls.py` (see the addendum). The positive results were not rerun |

## Pins

| Pin | Value |
|---|---|
| REV | `5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c` (`main` after #268; C30 committed and selected, with `CERTIFIED_RELEASE` = `47a65e5a-…` at REV; checked from git blobs) |
| Base C30 | `b3f831e1…`, identity `a4c01870…`, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200` (now superseded by C31) |
| Render | `review-15d-m2/native-c28/preview/combat-damage-breaking-C28-PROPOSAL.json`: `9570cd2a…` (both C28 receipts state it); identity `b818256d…` (C30's anchor); schema 40 |
| Sandbox | 525 files, tree `4c48940e56195e23419971e2e272f83d4301d80773f3892537a127e9fcab08f9`. Patched digests: projection `78f85354…`, representation `7a905d67…`, schema_lift `005b0365…` |
| C31 preview (git-ignored) | `bc3edacda9c69a0332ccaec635304339fc2f05ea06c6ce621495e089523013e2`; oracle identity `9f03810190ba4dc7697fc00f79cec54d477b05b8d534f0e794a66ecf4d34ceec`; projection `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`; payload `dccab972…` |
| C31 proposal (git-ignored) | `preview/combat-damage-breaking-C31-PROPOSAL.json` `a25e345b…`, identity `f7609a21…` |
| Reports | `reports/c31-preview.json` `f6b9e030d9603f6d9e8cd7478431702266bfa92086fb255fedd9971b6e78fdda`, the positive native report, which embeds the absolute sandbox path (so it is path-dependent); `reports/c31-delta.json` `308621f5…`; `controls/c31-native-controls.json` `ebe2ef63d4694cc3a1a76bb4aa5acfdc134805498880706187b6e9e9e53b0952` |
| Recorded C31 | `5c662d23…` (46,758,243 bytes). The projection, identity and payload equal the preview's |

The approval uses `f6b9e030…` **only with** the corrected controls `ebe2ef63…` and the delta `308621f5…` (receipt). All three files are kept unchanged.

## Evidence

### Store-free (31 Dec; builder `79fc6d70…`; historical, reproduced by the native run's preview)

| Check | Result |
|---|---|
| `sandbox.py build` / `check` | Exactly the 3 pinned files differ from REV; every hunk is exact; no CRLF; identical to a fresh build |
| Builder, store-free | Exit 0, and reproducible byte for byte. It proves: <ul><li>the render is at its digest and C30's anchor;</li><li>the component in the render equals C30's;</li><li>the untouched replay equals C30 lifted to 43 (lifts `41→42`, `42→43`);</li><li>`verify_lift` holds over all 6 collections;</li><li>the edit changes only the component and adds one claim;</li><li>the preview round-trips;</li><li>`validate_schema_binding` is `[]`;</li><li>whole-release `_validate_components` + `_validate_feature_effects` are `[]` on both C30 and C31;</li><li>the qualifier resolves through `qualifier_for`.</li></ul> |
| 10 store-free controls, each refused for its own finding | <ul><li>Trigger dropped, negated, or replaced by another kind: "size comparison names the counterpart, but nothing … establishes one".</li><li>Trigger with a field: "carries value".</li><li>Qualifier on an absent fact.</li><li>`at_least: 0`: "compares nothing".</li><li>No reference: "names no reference participant".</li><li>The preview is refused under 42 only by the member, and admitted under 43.</li><li>The kind is refused under 42.</li></ul> |
| `delta_check.py` | `all checks passed`.<ul><li>The top level moves only in `acceptance`, `representation` and `representation_schema` (`version`, `hash`).</li><li>Only the component (equal to the SRD-derived payload) and the one claim move.</li><li>Acceptance moves only in `combat-damage-breaking` (SIMULATED rule, same scope), with one lift appended.</li><li>Enums: only `ApplicabilityKind` and its new member.</li></ul> |
| `tests/test_schema43.py` | **15 passed** on the final bytes. Covered: <ul><li>the pin, closure and admission;</li><li>the bare kind;</li><li>establishment at component and option scope;</li><li>refusals without the kind;</li><li>no C30 component's participant verdict moving;</li><li>the lift;</li><li>legality under 43 only;</li><li>the malformed size arms.</li></ul> |
| `run_on_sandbox.py` (shard 5 + schema identity; six succession files) | 106 passed / 4 failed and 2607 passed / 9 failed. Every failure was a landing-successor pin; the list is below |
| Black, Ruff; `mypy --strict --follow-imports=silent` on the 3 patched modules | Clean |

### Native (`--inputs`; builder `d562bef1…`; report `f6b9e030…`)

These positive results stand; the addendum did not repeat them:
- the span's text is the sentence (`span_text_is_the_sentence`);
- the preview's `validate_candidate` is `[]`;
- the preview's and C30-lifted's reconstructions are clean;
- the preview's own publication gate passes;
- C30 lifted is refused against the preview.

*(historical)* The report's own three `native.controls` entries are **defective and superseded**. They validated the raw oracle draft, whose references were unresolved, so every control carried `unresolved reference` findings. The output was also cut to three findings, and the check accepted any finding at all. The report is kept as written.

### Corrected negative controls (builder `b9d7515b…`; `controls/`)

`controls/replay_controls.py` (`c0b53d3d…`) re-proves the sandbox and reuses the native run's preview (`bc3edacd…`) by digest. It runs `Env.native_controls` on a hashed temporary copy of the configured `CRD21_G1_STORE` C30 fixture. The store was unchanged afterwards: `store.db` `1ccccd81…`, with an empty WAL.

The unmodified effective candidate validated clean. Each control requires **exactly** its intended findings (`controls/c31-native-controls.json`, `ebe2ef63…`; details in `controls/ADDENDUM-2026-12-31.md`):

| Control | Layer | Result |
|---|---|---|
| `qualifier_claim_dropped` | `validate_candidate` | exactly `fact_qualifier ['play.combat', 'ending_in_occupied_space', 'e756f5850569798d', '']: no provenance to a 5c leaf subspan` |
| `trigger_dropped` | `validate_candidate` | exactly "size comparison names the counterpart, but nothing in the component establishes one" |
| `qualifier_claim_on_another_span` | `validate_candidate` | `[]`, as required: no chunk-coverage check applies to a fact qualifier |
| `qualifier_claim_on_another_span` | publication gate | refused with exactly three failures: `missing_authority` (`6db8d972…`), `unexpected_authority` (`d13631bc…`) and `identity_mismatch` |

### Landing successors (from the sandbox runs; moved when schema 43 landed)

Each failed only because a pin named 42 as current, or 43 as unminted:
- `test_representation_schema_identity`:
  - `EXPECTED_SCHEMA_HASH` ×2;
  - the bounded oracle's declaration;
  - `test_prose_only_edits_leave_the_hash`, a sandbox artifact.
- `test_review_round_7_draft_exact_types::test_the_schema_version_and_hash_are_unchanged`.
- `test_review_round_9_schema_version_payloads`:
  - `::test_an_unknown_schema_version_is_refused[5d-representation-schema-43]`;
  - `::test_an_unknown_version_is_refused_even_with_no_components`;
  - `::test_each_merged_version_extends_the_one_before_it`;
  - `::test_every_merged_version_states_its_own_key_set`.
- `test_schema_12_practical_reliability`, both `[…-43]` parametrizations. This file also subtracts 43 from its list of earlier contracts.
- `test_schema_version_legality::test_the_recognized_contracts_are_exactly_the_live_pair_and_the_registry`.
- `test_accept_across_schema_succession::test_the_lift_is_recorded_as_evidence_with_its_verified_extent`.
- `test_oracle_succession` held while C30 was bound, and moves with the C31 recording.
- `test_srd_inventory.py:167` runs in CI only.

### Selection

*(historical: at REV, and in the sandbox before the recording)*
- C30 was the certified release. On C30 everything certified except `contest` (`missing_authority`, as at REV), and C31 was refused `incompatible_certification` everywhere, by the projection alone.
- `fact_qualifiers` and `applies_when` moved on exactly `play.combat/ending_in_occupied_space`.
- **`component_schema_id` moved nowhere, and no governing fingerprint moved** (flight, fall, operations).
  - The component is already in `flight_governing`, through `movement.CITATIONS`.
  - `component_schema_id` hashes neither applicability nor qualifiers. That is the C28 finding, unchanged by the Owner decision, so consumers read the trigger and qualifier themselves.

*(now)* C31 is selected and certified (`15b-d20-35` / `15b-manifest-25`).

## Commands (from the checkout root; `SB` is an empty or absent directory)

```
venv/Scripts/python.exe -I review-15d-m2/native-c31/sandbox.py build SB
venv/Scripts/python.exe -I review-15d-m2/native-c31/build_c31_preview.py SB                      # store-free
venv/Scripts/python.exe -I review-15d-m2/native-c31/build_c31_preview.py SB --inputs PRIVATE_DIR # native half
venv/Scripts/python.exe -I review-15d-m2/native-c31/controls/replay_controls.py SB STORE         # corrected controls only
venv/Scripts/python.exe -I review-15d-m2/native-c31/delta_check.py SB
venv/Scripts/python.exe -I -m pytest -c review-15d-m2/native-c31/tests/pytest.ini review-15d-m2/native-c31/tests/test_schema43.py
venv/Scripts/python.exe -I review-15d-m2/native-c31/run_on_sandbox.py SB tests/ingestion/mechanical/test_schema_14_proficiency_inputs.py
```

**Inputs.**
- `PRIVATE_DIR` holds `rel/afterworlds.db` (`common.STORE_SHA256` `9b427fff…`) and `rel/leaves.json` (`700b502b…`), as for C29.
- `STORE` is a configured G1 store file. It is only ever hashed and copied.
- **Builders now write over the recorded evidence.** Both builders write into this folder: `reports/c31-preview.json` and `controls/c31-native-controls.json`. Run them from a copy of the packet, or the preserved historical files will be overwritten.
