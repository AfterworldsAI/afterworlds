# CRD Issue 15d M1 (#231): C11 successor recording, schema 24 and recertification

## In plain words

On 5 December 2026 the Owner accepted C11 for recording: *"Accept C11 at e7594a3 for recording. Have Claude Code CLI record it with schema 24 and recertify the affected behavior."* This folder records that acceptance and what was done under it:

- C11 accounts for Initiative on all 336 creature profiles. It preserves 332 printed modifier-and-score pairs and records that four spell-created profiles have no printed pair. It also adds 58 subclass feature gain levels and 19 rules governing when created creatures act.
- the data format moves from schema 23 to schema 24;
- every game operation was checked again against the new file. One fingerprint moved (`creature_attack`), as the accepted packet predicted.

The previous accepted file (C10) is kept exactly as it was and is no longer selected. Recording makes nothing playable: no operation reads the new facts yet, and every new inventory row stays `open`. Nothing is merged, published or switched on.

## Acceptance

`owner-acceptance-2026-12-05.md` (`4681122f…`) and `owner-acceptance.json` hold the Owner's words, relayed in the task that assigned this recording. They also hold the accepted commit `e7594a3` on `crd-15d/m1-c11-preview`, the exact identities, and what the acceptance permits and does not permit. No post-acceptance packet rerun was made. The accepted packet (`../native-c11/`, builder `534e808e…`, report `d29803ae…`) is reused unchanged, and its git-ignored preview files were copied from the reviewed checkout after their six digests were verified.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c11.json`:

- **Real file:** SHA-256 `787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af`, 45,533,323 bytes, recorded `2026-12-06T00:02:37Z`. The preview's own digest `78ff3c6e…` stays the simulation's.
- **Built on:** the C10 successor `ebaf532c…59d3`, unchanged and now superseded by digest.
- **Method:** this is the packet builder's `chain` with real evidence; nothing was rebuilt.
  - The five accepted C11 proposals are the preview's rendered files, pinned by rendered digest and proposal identity.
  - In C10's anchor order, each touched batch is excised against the proposal it was last accepted from. For `classes` that is the 15c proposal; for the other four it is the C10 proposals. Both come from the pinned private copy.
  - Each batch's C11 proposal is then accepted with native `accept_proposal`. The first acceptance records the `23 → 24` lift.
- **Identities equal to the accepted packet:** oracle `9aac2675…6740`, projection `b6f63629-5934-50cb-b5fd-169681743dba`, payload `278ea0c4…8b44`, schema 24 `59b5eee2…f4f5`, and the five proposal identities.
- **Only difference from the reviewed SIMULATED preview:** `reviewer`, `accepted_at` and `rule`, only on the five touched batches. That covers 5 batch rules, 8,392 record rows and 1,157 review-unit rows, matched by row identity. Lifts, schema anchors and reference-resolution records are equal, and no SIMULATION residue remains.
- **The 19 untouched batches:** their batch, record, review-unit and anchor rows equal C10's, in order.
- **Native checks on the recording:**
  - `validate_candidate` reports 0 findings;
  - persist → reconstruct → re-identify is clean;
  - its read-only publication gate passes in a private store copy.
- **Run:** `record.out.txt`, `record.err.txt` (empty), `record.exit.txt` (`exit 0`, 625 s). Result: `recorded-followup.json`.
- **Write-once rerun** (`verify-rerun/`, exit 0, 721 s): rebuilt from its own recording time, byte-identical (`787e3068…`). Its follow-up equals the recording's apart from `mode`.
- **Carried from the packet** because the representation and projection payload are identical: the seven malformed-input refusals, the cross-oracle refusals, the preservation proof and the sequencing proof.

Rerun:

```
PYTHONIOENCODING=utf-8 PYTHONPATH=src python review-15d-m1/recording-c11/record_successor.py --inputs <private inputs>
```

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C10's digest, so C11 is the release's only claimant. `MANIFEST.in` and `pyproject.toml` exclude C10 from distributions and ship C11.

## Recertification

`recert/governing_components.py` diffs every executable operation's governing components on the selected C11 against the superseded C10, component by component (`recert/governing-components.json`, output in `recert/run.*.txt`).

- **22 executable operations.** Only `creature_attack`'s governing set changed, at `spells.find_familiar/effect` (Find Familiar's turn fact). Its fingerprint moves from `259d71a3…` to `241458c7…` and is re-pinned. Every other fingerprint equals its pin. The script asserts this.
- **Versions.** The manifest moves to `15b-manifest-9` because a manifest entry changed. The adapter stays `15b-d20-9` because adapter code is unchanged. `CERTIFIED_RELEASE` moves to `b6f63629-…`.
- **Components changed:** 413. **Creature templates:** all 336 template digests move (each gains its Initiative fact), so a creature certificate made on C10 is stale on C11. `monsters.parts_of_a_stat_block` keeps its digest.
- **`contest`** is governed by the Owner-adopted S1 component, applied in memory on both sides. Its fingerprint is unchanged, and the S1 override set is still `ffcb9a48-…`. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`):
  - every operation certifies on C11;
  - C10, C9 and C8, loaded natively, each refuse every operation with `incompatible_certification`, and only `creature_attack`'s fingerprint differs on them;
  - C10 with S1 refuses the contest;
  - the creature template staleness above holds.

## Source-to-play inventory

The inventory was regenerated with `scripts/srd_inventory.py generate`, keeping the reviewed fields:

- **What changed:** the header binding (file, digest, projection, schema 24, `15b-manifest-9`), and 413 component rows (`facts` and `digest`, with `handling` on 73).
- **What did not change:** 5,803 rows, none added or retired. Dispositions are unchanged: 5,801 `open` and 2 `guarded_refusal`. The approvals ledger is unchanged and empty. There are still 390 roster-admitted creature entries (main's count, including Centaur Trampling Charge) and 220 Initiative-admitted profiles.
- **Re-bound proofs** (`inventory/rebind.out.txt`): all 31 tests linked by the Thaumaturge and Magician guarded refusals pass on this head. They are refusals before any die. Their row digests did not move, so their proofs were re-bound to the new projection and manifest version.
- **Check:** `check --baseline 113c2ff` exits 0 (`inventory/check.*`).
- **Stale-input control:** main's C10-bound inventory, checked against C11, is refused with 908 errors (`inventory/stale-control.out.txt`):
  - 413 stale `facts` and 413 stale `digest` fields;
  - 73 stale `handling` fields;
  - 5 header fields;
  - 4 proof-binding errors.
- **Report only:** for each of the 220 Initiative-admitted profiles, C11's printed Initiative equals the Dexterity modifier the roster uses. The roster is unchanged.

## Boundary

Recording installs local repository authority only. S1 is not recorded. No merge, publication, activation or shared-runtime change. #231 stays open; gameplay credit stays subject to its proof and playtest requirements.
