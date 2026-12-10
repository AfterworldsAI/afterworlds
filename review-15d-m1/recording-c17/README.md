# CRD Issue 15d (#231): C17 successor recording and recertification

## In plain words

On 10 December 2026 Codex accepted C17 revision 2 for recording. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07). This folder records that approval and what was done under it.

- **What C17 types:** nine facts on four Barbarian components of the `classes` batch:
  - Rage's Bonus Action entry;
  - its uses, counted from the Rages column, with one use regained on a Short Rest and all on a Long Rest;
  - Strength Advantage on checks and on saving throws;
  - the duration to the end of the next turn, the early end (Heavy armor donned, Incapacitated), the extension and the 10-minute cap;
  - Primal Knowledge's Strength option for five skills while raging.
- **Format:** schema 28 → 29.
- **Recertification:** every game operation was checked again against the new file. No governing set or fingerprint moved, as the approved packet predicted. Only the two Barbarian records' template digests moved.
- **Behaviour:** no delivered code on this head reads the new facts, so no roll changed (`recert/behaviour-matrix.json`). The Rage runtime is integrated separately (see "Integration").

The previous file (C16) is kept exactly as it was and is no longer selected. Publication and activation are separate from recording.

## Approval

- `codex-approval-2026-12-10.md` (SHA-256 `525c433446f0c21f461342a5700d0be6ba87642348a04bffef877f46bda67233`) quotes the Owner's delegation and Codex's acceptance sentence exactly. It names the approved commits `1f10919685cc99da9a9ba2756cafcaf3e962b192` (packet code) and `4b2667ce937055418895697b577f3e6ead6d3957` (receipts) on `crd-15d/primal-rage-play`.
- `codex-approval.json` (SHA-256 `c395df68d30bd37f9acf5fb75144fbf9766f8364504d41287bc93fc60d7695cd`) is the machine copy, with `approver_is_owner: false`.
- `../native-c17/RAGE-NOTES-ADDENDUM.md` (SHA-256 `7222aa0d183c9936255fcb9ab516743e511afde313c4064520b028ac6eaf1d03`) corrects a packet note. The packet said "A Barbarian has no spellcasting in the SRD", but a multiclassed Barbarian casts when not raging; only a raging character can't cast or keep Concentration (`classes.md`:248). The addendum also notes that rest recovery is in #231 scope. It records the elapsed-time ruling as relayed by Codex ("GM supplies elapsed time across exploration and combat; code enforces ten minutes"), not as a quotation of the Owner. The recorded facts are unchanged; the correction is to the note only.

## Recording

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c17.json` |
| SHA-256 | `cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3` (45,969,669 bytes, no SIMULATION marker) |
| Recorded at | `2026-12-10T16:43:53Z` |
| Accepted preview | `c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3` |
| Packet report | `2270d199c7f400bf2346304857c51e59e3e80a1e2cd6a49371bd5bb8332d3f2d` |
| Schema | `5d-representation-schema-29` / `ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd`, lift `5d-lift-schema-28-to-29` |
| `classes` proposal | identity `8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22` (replaces C15's `a1da46fa…`) |
| Oracle identity | `b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d` |
| Projection | `e43087f2-c27a-5508-83e5-9b1fd6081252` |
| Payload hash | `f9deee91e415bcd3b8f1841aad9a117069c35a193762dc4bbc2c61d58c836baa` |
| Prior (C16) | `6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5`, unchanged on disk |

**Method.** `record_successor.py` follows the C16 recorder. It excises the `classes` batch claim by claim against the C15 proposal and accepts the C17 proposal with `accept_proposal`. All recorder inputs are pinned by SHA-256 and checked before any write. These include C15, G1, the predecessor, the receipt, the addendum, the packet report, the delta report, the builder and the delta check.

**Independent comparison with the accepted preview.**

- The only differences are evidence fields: `batches.rule` (1 row), `records` reviewer and `accepted_at` (1,028 rows), and `review_unit_records` (36 rows).
- Nothing differs outside `classes`, and everything outside the acceptance evidence is identical.
- The 23 untouched batches equal C16's in batches, records, review units and schema anchors.

**Native checks, run on a private copy of the store.**

- `validate_candidate` returned 0 findings.
- `verify_reconstruction` was clean, and the reconstructed payload was identical.
- Reidentification gave projection `e43087f2-…`.
- The publication gate passed with no failures.

The full record is in `recorded-followup.json` (SHA-256 `e487c934bd93d3623c19f429f18bb96880c16ceb7b7a6e0dbe07df6b103b86af`).

```text
venv/Scripts/python.exe review-15d-m1/recording-c17/record_successor.py \
  --preview review-15d-m1/native-c17/preview \
  --inputs review-15d-m1/native-c17/preview/inputs \
  --classes review-15d-m1/native-c17/preview/inputs/classes-C15-PROPOSAL.json
```

Rerunning it against the recorded file switches to verify mode. That mode never overwrites the follow-up; it writes `verify-rerun/recorded-followup.verify.json` instead.

**Carried from the packet, not rerun.** The packet already verified the following on the byte-identical preview, and recording does not change them:

- the malformed variants;
- the schema declaration;
- the feature cases;
- both cross-refusals with lifted C16;
- the replay control;
- preservation;
- the older schemas;
- the sweep;
- the selection readers;
- `c17-delta.json`.

## Selection

- `oracle.py`: C16's digest `6aa3ac8d…` is added to `SUPERSEDED_ORACLE_SHA256`, so loading C16 by digest is refused.
- `capability.py`: `CERTIFIED_RELEASE` now names projection `e43087f2-…`. The versions stay `15b-manifest-10` / `15b-d20-11`, because no fingerprint moved.
- `MANIFEST.in` and `pyproject.toml`: C17 ships and C16 is excluded from the package.
- `oracles/README.md`: C17 is now current, and C16 is marked "Superseded by digest".
- All earlier oracle files are kept byte for byte.

## Recertification

- `recert/governing_components.py` → `governing-components.json` (SHA-256 `c4b444879998a2fb479fa498902d3dddeb05a7346aa48c60ce3178cf79b24eca`).
  - All 23 executable operations were compared, C17 against C16: the 22 in `test_certification.py`'s `EXECUTABLE` plus contest, which is checked with S1. No governing set moved and no pin differs.
  - The four changed components equal the packet's `preservation` list.
  - Only the `rage` and `primal_knowledge` template digests move. Neither C16 digest is stored anywhere in `src/` or `tests/`.
- `recert/behaviour_matrix.py` → `behaviour-matrix.json` (SHA-256 `99df6148a8c39ee055e3a03c9e12087df019d36bebb996433d42b250a9f88045`).
  - The facts added equal the candidate, and none were removed. The new-family facts go from 0 to 6, and the facts on the two records from 1 to 10.
  - No `src/` module outside ingestion names a new fact type.
  - Readers of the reused families (`action_economy`, `advantage`) reach these records only through `checks.py`. There, `CHECK_CONTRIBUTING_FEATURES` already refuses a holder's checks. `SAVE_CONTRIBUTORS` names no Rage contributor.
  - So no delivered roll changes.
- Tests:
  - `test_certification.py` certifies every executable operation on C17. It refuses the superseded C16, and keeps the contest and the 336-creature checks on C16.
  - It asserts that only the two Barbarian records are stale from C16.
  - `test_oracle_succession.py` pins the C17 identity, schema 29, the lift and the nine facts.

## Nested audit

`test_subclass_refusal_at_authority_seams.py` already failed at the schema-29 commit, before this recording. It failed because four new source-backed tuple fields had no witness:

- `CheckAbilityOptionFact.skills`
- `EffectEndsEarlyFact.when`
- `EffectExtensionFact.by_one_of`
- `FeatureUsesFact.regain`

These are now listed in the test, with C17-backed witnesses for `classes.barbarian.rage` and `classes.barbarian.primal_knowledge`, and its accepted oracle now points at C17.

## Inventory

- `scripts/srd_inventory.py generate` produced 5,803 rows, and the linked proofs were rebound with `../recording-c16/inventory/rebind.py`. All 31 linked tests pass. The `thaumaturge` and `magician` proofs were rebound to `e43087f2`.
- Four rows changed, and three moved from `prose_bound` to `mixed` handling. The dispositions are unchanged: 5,801 `open` and 2 `guarded_refusal`.
- `check --baseline origin/main` exited 0.
- The stale-input control (`../recording-c16/inventory/stale_control.py`) refused the `4b2667ce` inventory with 17 errors:
  - 4 header;
  - 4 digest;
  - 4 facts;
  - 3 handling;
  - 2 proof binding.
- The resulting `inventory.json` has SHA-256 `4a7b927a55f28f91dabbec4db1fd48eb9e73c8ad54c6997258a14ccd3091d80a`.

## Checks

- **Lint and types.** Black, Ruff and `mypy` (strict) are clean on the changed files.
- **Focused diagnostics, diagnostic only.** `scripts/run_focused_tests.py` ran in two batches:
  - The 22 edited test files (with 4 `--check` files): 1,879 passed in 1:16:01, exit 0.
  - Seven tests on the check, save and certification paths that read the changed records: `test_bounded_checks`, `test_roll_source_certification`, `test_saves`, `test_proficiency_play_guards`, `test_order_check_bonus`, `test_contests` and `test_bounded_d20_on_published_release`. Result: 212 passed in 15:49, exit 0.
- **Not run.** About 74 other test files that resolve the selected release, for example the orchestrator turn tests, `test_weapon_attacks`, the e2e tests and the proposal and acceptance tests. The full suite with coverage, `pip-audit` and CI were not run here either.
- **Secrets baseline.** It was updated by a path-limited `detect-secrets` scan merged with `../recording-c16/merge_secrets_baseline.py`. The only additions are 341 hex digests in the three new C17 JSON receipts; two existing entries moved line numbers.

## Integration (one PR with the runtime and proficiency work)

The runtime branch `crd-15d/rage-elapsed` (`5d09d2e9` / `58337d35`) was written against C16 plus an in-memory revision-1 overlay. To land it on this head:

1. Merge it onto this branch. Take this branch's selection: `CERTIFIED_RELEASE`, the superseded list and the packaging.
2. Replace `rage.pending_terms` and its `PENDING_CLAUSES` with typed readers of `feature_uses`, `effect_ends_early`, `effect_extension` and `effect_maximum_duration`. These are now recorded facts.
3. Replace the 6-second round and `cap_turns` with GM-supplied elapsed time, under the relayed ruling, with code enforcing the 10-minute maximum. Reconcile `known_unknowns.md`:541 and OD-15c-2 in the same PR.
4. Switch `test_rage.py` from `c17_index()` (C16 plus injected facts) to the real C17 `real_index`. Use the superseded C16 only for the refusal tests.
5. Keep the runtime's version bump to `15b-manifest-11` / `15b-d20-12`. Recompute `Operation.RAGE`'s fingerprint on C17 and verify it; its governing set is `play.actions/one_bonus_action` and `play.combat/rounds_and_turns`. Raise `EXECUTABLE` from 22 to 23 in `test_certification.py`; contest stays outside that count.
6. Regenerate `inventory.json` with `srd_inventory.py generate` rather than hand-merging it, then rerun the rebind, check and stale control, and both `recert/` scripts.
7. Refuse spellcasting and Concentration only while the character is raging, not for every Barbarian.
8. Rest recovery of Rage uses (one on a Short Rest, all on a Long Rest) is in #231 scope.

**Adapter provenance.** The checks record `source:classes.barbarian.primal_knowledge` and `feature:` template digests through `certify_template` (`checks.py`:882). Those digests move from C16 to C17, so a story bound to C16 is refused with `incompatible_certification`. No stored C16 digest exists in the repository. The proficiency work's d20-11 provenance is already on this head, and no proficiency branch above it changes `capability.py` or `adapter.py`.

**Gap to surface.** The Heavy-armor entry condition (`classes.md`:236, "if you aren't wearing Heavy armor") is still prose in C17. Rage entry stays refused until a later candidate types it or the Owner decides otherwise.

## Boundary

This was local branch work only. Nothing was pushed, merged to `main`, written to a shared store, published or activated. The publication gate ran on a private copy of the store.
