# CRD Issue 15d (#231): C18 successor recording and recertification

## In plain words

On 10 December 2026 Codex accepted C18 for recording. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07). This folder records that approval and what was done under it.

- **What C18 types:** one fact on Rage's entry component, `classes.barbarian.rage/rage`, beside C17's Bonus Action entry. The fact is `effect_entry_restriction {refused_while_wearing: heavy}`: entering Rage is refused while wearing Heavy armor (`classes.md`:236, "if you aren't wearing Heavy armor").
- **Distinct from C17:** C17's `effect_ends_early {dons_armor: heavy}` on `rage/duration` ends an active Rage when Heavy armor is *donned*. That fact is unchanged.
- **Format:** schema 29 → 30.
- **Recertification:** every game operation was checked again against the new file. No governing set or fingerprint moved, as the approved packet predicted. Only Rage's template digest moved.
- **Behaviour:** no delivered code on this head reads the new fact, so no roll changed and entering Rage is still not executable here (`recert/behaviour-matrix.json`). The Rage runtime is integrated separately (see "Integration").

The previous file (C17) is kept exactly as it was and is no longer selected. Publication and activation are separate from recording.

## Approval

- `codex-approval-2026-12-10.md` (SHA-256 `adca971d0878c69385ebb196c9f321a3452ce2fac3da0dfe83037dab9c624a0f`) quotes the Owner's delegation and Codex's acceptance sentence exactly. It names the approved commit `ac79c004943afa65595a6f1b5b67f2bfb3b1862d` on `crd-15d/rage-entry-authority`, and the checks Codex reports having made: `classes.md` 236 and 250, the preview digest, the builder and reports, the native feature cases, and a rerun of `delta_check.py` with an identical report.
- `codex-approval.json` (SHA-256 `c92b85bd22830f6a33f649a45e17cd908cfd651cd61513111e062624f353a772`) is the machine copy, with `approver_is_owner: false`.
- `../candidate-c18/ELAPSED-TIME-ADDENDUM.md` (SHA-256 `a60f50c4878364ee062a606bf1135b44d743490020a97b0224b939911fe70597`) corrects the wording C18 carried from C17. That wording held Rage with no turn order as needing the Owner, and the 10-minute cap against rounds as a Known Unknown. The current position, as relayed by Codex's handoff (not a quotation of the Owner): the Owner chose GM-determined elapsed game time, the same Rage across exploration and combat, with code enforcing ten minutes. No further Owner decision is needed there. The recorded fact is unchanged; the correction is to the note only.

## Recording

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c18.json` |
| SHA-256 | `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f` (45,970,884 bytes, no SIMULATION marker) |
| Recorded at | `2026-12-10T19:26:00Z` |
| Accepted preview | `3ef499d04310e77f8a10662d03bf25ffca5da180ba281904a17888f2fb93f526` |
| Packet report | `75edbe3fb631b6473cdec96a2b2ca6a69019fbb489e4df43e73a56f7c5ad00d0` |
| Schema | `5d-representation-schema-30` / `520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78`, lift `5d-lift-schema-29-to-30` |
| `classes` proposal | identity `0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a` (replaces C17's `8656fa03…`) |
| Oracle identity | `f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6` |
| Projection | `9fd11116-626e-53dc-bd57-3c55374e5cb1` |
| Payload hash | `17ee1b668e050137b6aa7376e1b96061302fb587b2ee5bdbacd73d2eb8ba5e9c` |
| Prior (C17) | `cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3`, unchanged on disk |

**Method.** `record_successor.py` follows the C17 recorder. It excises the `classes` batch claim by claim against the C17 proposal and accepts the C18 proposal with `accept_proposal`. All recorder inputs are pinned by SHA-256 and checked before any write. These include the C17 successor, raw C18 and C17, G1, the predecessor, the receipt, the addendum, the packet report, the delta report, the builder and the delta check. The approved packet commit `ac79c004` and everything before it are untouched; the recording sits on top of it.

**Independent comparison with the accepted preview.**

- The only differences are evidence fields: `batches.rule` (1 row), `records` reviewer and `accepted_at` (1,028 rows), and `review_unit_records` (36 rows).
- Nothing differs outside `classes`, and everything outside the acceptance evidence is identical, including the lifts, the schema anchors and the reference resolution records.
- The 23 untouched batches equal C17's in batches, records, review units and schema anchors.

**Native checks, run on a private copy of the store.**

- `validate_candidate` returned 0 findings.
- `verify_reconstruction` was clean, and the reconstructed payload was identical.
- Reidentification gave projection `9fd11116-…`, and the payload hash `17ee1b66…5e9c` equals the approved one.
- The publication gate passed with no failures.
- Recorded C17, G1 and the predecessor were byte-identical after the run.

The full record is in `recorded-followup.json` (SHA-256 `a8393500341929f2a5943a79c21733a157832c2762aad9335f5b2484dd62cca6`).

```text
venv/Scripts/python.exe review-15d-m1/recording-c18/record_successor.py \
  --preview review-15d-m1/native-c18/preview \
  --inputs D:/AI/Claude/issue-15d-c11-native-work/inputs \
  --classes D:/AI/Claude/15d-repair-review/afterworlds/review-15d-m1/native-c17/preview/classes-C17-PROPOSAL.json
```

Rerunning it against the recorded file switches to verify mode. That mode never overwrites the follow-up; it writes `verify-rerun/recorded-followup.verify.json` instead.

**Carried from the packet, not rerun.** The packet already verified the following on the byte-identical preview payload, and recording does not change them:

- the malformed variants;
- the schema-29 declaration;
- the feature cases (wearing Heavy refuses entry, Light and Medium do not; donning stays C17's early end);
- both cross-refusals with lifted C17;
- the replay control;
- preservation;
- the older schemas;
- the sweep;
- the selection readers;
- `c18-delta.json`.

## Selection

- `oracle.py`: C17's digest `cd9c2d58…` is added to `SUPERSEDED_ORACLE_SHA256`, so loading C17 by digest is refused.
- `capability.py`: `CERTIFIED_RELEASE` now names projection `9fd11116-…`. The versions stay `15b-manifest-10` / `15b-d20-11`, because no fingerprint moved.
- `MANIFEST.in` and `pyproject.toml`: C18 ships and C17 is excluded from the package.
- `oracles/README.md`: C18 is now current, and C17 is marked "Superseded by digest".
- All earlier oracle files are kept byte for byte.

## Recertification

- `recert/governing_components.py` → `governing-components.json` (SHA-256 `83670616924a9203160cfece0bb7e6835695ff91bd2b4ad21fc0d9bbc984752c`).
  - All 23 executable operations were compared, C18 against C17: the 22 in `test_certification.py`'s `EXECUTABLE` plus contest, which is checked with S1. No governing set moved and no pin differs.
  - The one changed component, `classes.barbarian.rage/rage`, equals the packet's `preservation` list.
  - Only the `rage` template digest moves. Its C17 digest is not stored anywhere in `src/` or `tests/`.
- `recert/behaviour_matrix.py` → `behaviour-matrix.json` (SHA-256 `e450167e7b00f7549c17479f3c2b64c8623b179ec650ec5ecc22ab5ec0371f13`).
  - The fact added equals the candidate, and none was removed. The new-family facts in the release go from 0 to 1, and the facts on the two Barbarian records from 10 to 11.
  - C17's donning early end is on `rage/duration` on both sides, and the duration's facts are identical.
  - No `src/` module outside ingestion names `EffectEntryRestrictionFact`. The Rules Package override path reaches the family only through the shared placement check (`validation.feature_effect_placement_violations`).
  - `CHECK_CONTRIBUTING_FEATURES` still refuses a Rage holder's checks, and `SAVE_CONTRIBUTORS` names no Rage contributor.
  - So no delivered roll changes, and entering Rage is still not executable on this head.
- Tests:
  - `test_certification.py` certifies every executable operation on C18. It refuses the superseded C17 (and the contest on it with S1), and asserts that only `classes.barbarian.rage` is stale from C17. The C17-from-C16 comparison now runs on the superseded C17.
  - `test_oracle_succession.py` pins the C18 identity, schema 30, the lift, the one fact (equal to the candidate) and C17's nine facts carried.
  - `test_committed_accepted_authority.py` checks the C18 proposal identity against `codex-approval.json`.
- **Nested audit:** schema 30 adds no tuple field (`refused_while_wearing` is a single `ArmorCategory`), so the audited list needs no new entry. `test_subclass_refusal_at_authority_seams.py` now reads C18.

## Inventory

- `scripts/srd_inventory.py generate` produced 5,803 rows, and the linked proofs were rebound with `../recording-c16/inventory/rebind.py`. All 31 linked tests pass. The `thaumaturge` and `magician` proofs were rebound to `9fd11116`.
- One row changed: `classes.barbarian.rage/rage` gains `effect_entry_restriction` and a new digest. Its handling was already `mixed`. Dispositions are unchanged: 5,801 `open` and 2 `guarded_refusal`.
- `check --baseline origin/main` exited 0.
- The stale-input control (`../recording-c16/inventory/stale_control.py HEAD`, with `HEAD` at the receipt commit) refused the C17-bound inventory with 8 errors: 4 header, 2 proof binding, 1 digest and 1 facts.
- The resulting `inventory.json` has SHA-256 `69976cfb59211b0b77037b40d9b854dd22769d624984663199053cfa1f99eef8`.

## Checks

These checks ran on the working tree that this commit records.

- **Native recording:**
  - `record_successor.py` ran: `validate_candidate` gave 0 findings, reconstruction was clean, and the publication gate passed on a private store copy.
  - The only evidence that changed is the classes batch's acceptance fields. The other 23 batches are equal to the preview's.
- **Recertification:** `recert/governing_components.py` and `recert/behaviour_matrix.py` ran. Their outcomes are listed above.
- **Inventory:** `check --baseline origin/main` exited 0, and the stale control refused as listed above.
- **Format, lint and types:**
  - `black --check` is clean.
  - `ruff check src/ tests/` is clean.
  - `mypy src/` is clean (362 files).
- **Focused diagnostics** used `scripts/run_focused_tests.py`, which disables coverage. Its output is labelled FOCUSED DIAGNOSTICS ONLY. It is not acceptance evidence or a full-gate run.
  - **Batch 1:** the first 10 changed test files. The run was interrupted when the session ended, after 1,051 passed and 0 failed, before pytest printed its summary.
    - Collecting those files gives exactly 1,051 tests, so every collected test in them passed.
    - Files: `corpus/test_packaging` 1, `test_accepted_inputs` 55, `test_accepted_release_publication` 27, `test_committed_accepted_authority` 2, `test_creature_reward_family_on_published_release` 10, `test_creature_reward_on_published_release` 31, `test_oracle` 77, `test_oracle_succession` 5, `mechanical/test_packaging` 2 and `test_subclass_refusal_at_authority_seams` 841.
  - **Batch 2:** the other 12 changed test files.
    - Files: `test_xp_advancement_on_published_release`, `test_certification`, `test_creature_reward_family`, `test_initiative_roster`, `test_proficiency_legality`, `test_sheet_legality`, `test_srd_inventory`, `test_sunlight_determination`, and the four `dnd5e_state` sheet and exchange tests.
    - Result: 852 passed and 43 warnings in 2,108.41 s. Exit 0.
  - **Batch 3:** the readers of the edited `movement_support` and of the moved Rage template.
    - Files: `test_movement`, `test_movement_bodies`, `test_movement_rules`, the orchestrator tests `test_spatial_turn` and `test_ordinary_story_turn`, `test_bounded_checks`, `test_roll_source_certification`, `test_saves`, `test_proficiency_play_guards`, `test_order_check_bonus`, `test_contests`, `test_bounded_d20_on_published_release`, `test_feature_effect_facts` and `test_feature_effect_override_placement`.
    - Result: 452 passed and 92 warnings in 1,407.94 s. Exit 0. The warnings are the existing `utcnow` deprecation.
- **Not run:**
  - the full `pytest` suite with coverage;
  - `pip-audit`;
  - the `tests/api` movement tests;
  - the frontend;
  - CI and Codex review of this recording commit.

  The branch is not pushed.

## Integration (runtime, separate)

The Rage runtime (`crd-15d/rage-elapsed`) integrates against this head as the C17 README's "Integration" section describes, with these additions:

1. Read `effect_entry_restriction` on `rage/rage` and refuse entering Rage while the character wears Heavy armor. Keep it separate from C17's `effect_ends_early` (donning Heavy armor while raging ends the Rage).
2. Whether a sheet records the armor worn is runtime state the integration must prove. Until it can, it refuses entry (as `c18.json` states).
3. Elapsed time follows the addendum: GM-determined, one Rage across exploration and combat, code enforcing ten minutes.
4. The runtime's own fingerprint and version bump (`Operation.RAGE`) are computed on C18, not C17.

## Boundary

This was local branch work only. Nothing was pushed, merged to `main`, written to a shared store, published or activated. The publication gate ran on a private copy of the store. #231 stays open, and gameplay credit stays subject to its proof and playtest requirements.
