# #211 — C10 successor recording (creature Speeds), schema 23 and recertification

## In plain words

On 3 December 2026 the Owner accepted the creature Speed update ("Accept it"). This folder records that acceptance and what was done under it:

- the Rules Package now holds every creature's printed Speed (606 speeds on 336 creatures), in a new accepted file called C10;
- the data format moves from schema 22 to schema 23, which adds the five optional notes a speed can carry (hover, form, variant, minimum spell level, GameMaster's choice);
- every game operation was checked again against the new file. None of them changed.

The previous accepted file (C9) is kept exactly as it was and is no longer selected. Nothing is merged, published or switched on.

## Acceptance

`owner-acceptance-2026-12-03.md` (`b1283916…`) and `owner-acceptance.json`: the Owner's words, the accepted commit `b35f846` on `review/c10-creature-speed-preview`, the exact identities, what the acceptance permits and what it does not. The words reached this recording through the Dispatch task that assigned it.

## Preview rerun (before recording)

The packet builder was rerun on this branch before anything was recorded: `--twice`, `--verify-existing`, `--finish-report`, ending `PACKET PROOFS PASSED`. One builder (`b171346c…`) produced all three reports, and the sequencing proof covers all 22 executable operations on `main`. The four proposal identities, the oracle identity, the projection and the payload hash equal the accepted ones, and the five preview files are byte-identical to the reviewed copy's. Details: `../native/README.md`; output: `preview-rerun/` (the exit codes of the first two runs were not captured; see `preview-rerun/exit-codes.txt`).

The builder asserts that `main` still selects C9, so it cannot pass on this branch's final head, where C10 is selected. Its results are carried.

## Recording

`record_successor.py` recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c10.json`:

- **Real file:** SHA-256 `ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3`, 45,242,407 bytes, recorded `2026-12-04T01:25:05Z`.
- **Built on:** the C9 successor `01729b53…ec7b`, unchanged and now superseded by digest.
- **Method:** nothing rebuilt. The four accepted C10 proposals are the reviewed preview's rendered files, pinned by rendered digest and proposal identity. In C9's anchor order each touched batch is excised against the C9 proposal it was accepted from (pinned private copy) and its C10 proposal accepted with native `accept_proposal`; the first records the `22 → 23` lift.
- **Identities equal to the accepted packet:** oracle `ae38e83c…c0f6`, projection `7670c4b3-6ec0-51a7-b4c4-481858459af5`, payload `618a0668…427b`, schema 23 `22c9ba0a…5461`, and the four proposal identities (`7233013a…`, `c1f2309c…`, `6b0a66d7…`, `6e238950…`).
- **Only difference from the reviewed SIMULATED preview** (`b8dd7a3a…`, preserved): `reviewer`, `accepted_at` and `rule`, only on the four touched batches (4 batch rules, 7,364 record rows, 1,121 review-unit rows), matched by row identity. Lifts, schema anchors and every other acceptance collection are equal; no SIMULATION residue.
- **The 20 untouched batches:** their batch, record, review-unit and anchor rows equal the C9 successor's, in order.
- **Native, rerun on the recording:** `validate_candidate` 0 findings; persist → reconstruct → re-identify clean; its own read-only publication gate passes in a private store copy.
- **Carried from the packet** (`../native/reports/c10-packet.json`, `d1a51f7c…`), because the representation and projection payload are identical: the eight malformed-input refusals, the cross-oracle refusals, the preservation proof and the sequencing proof.
- **Run:** `record.out.txt`, `record.err.txt` (empty), `record.exit.txt` (`exit 0`, 384 s). Result: `recorded-followup.json`.

Rerun (write-once; an existing successor is rebuilt from its own recording time and must match byte for byte):

```
$env:PYTHONPATH = "src"; $env:PYTHONIOENCODING = "utf-8"
venv\Scripts\python.exe .claude/review-notes/issue-211-creature-speed/recording/record_successor.py --inputs ../c10-native-work/inputs
```

The private inputs (`proposals/*-C9-PROPOSAL.json`, `rel/afterworlds.db`, `rel/leaves.json`) are pinned by the packet builder. The store is only ever copied into a temporary directory. The rerun also needs the git-ignored `../native/preview/` files, which the builder's `--twice` run wrote before C10 was selected.

## Selection

`oracle.SUPERSEDED_ORACLE_SHA256` adds C9's digest, so C10 is the release's one claimant. `MANIFEST.in` and `pyproject.toml` exclude C9 from distributions and ship C10. C9's bytes are unchanged. The oracle, packaging, succession, committed-authority, publication and schema-identity tests follow. The resolution test asserts the four C10 proposal identities, schema 23, the lift, the 606 speeds on 336 profiles and the accepted succubus reading.

## Recertification

`recert/governing_components.py` computes every executable operation's governing components on the selected C10 and diffs them, component by component, against the superseded C9 file (`recert/governing-components.json`, `ca616980…`; output in `recert/run.*.txt`).

- **22 executable operations; no governing set and no fingerprint moved.** Every manifest fingerprint equals the C10 evidence. That includes `creature_move`, which reads creature Speeds: it reads them from the moving creature's own stat block, and creature stat blocks are certified one creature at a time (`certify_template`), not as part of an operation's shared rules.
- **Changed records:** 336, all creature profiles (330 under `monsters.`/`animals.`, six in spells and magic items). A certificate for one of these creatures made on C9 is stale on C10.
- **`CERTIFIED_RELEASE`** moves to `7670c4b3-…`. No adapter or manifest version changes: no adapter code and no manifest entry changed, and a certificate's projection distinguishes C9 from C10.
- **`contest`** is governed by the Owner-adopted S1 component, which is not in the Rules Package. For that one operation the script applies the accepted S1 in memory on both sides, exactly as the tests do. S1 is not recorded.
- **Tests** (`tests/pipeline/rpg/test_certification.py`): every operation certifies on the selected C10; the superseded C9 file, loaded and identified natively, refuses each with `incompatible_certification` although its fingerprints match (`contest` with S1 applied in memory); a changed creature's template digest differs and an untouched record's does not.

## What changes in play

Before C10 the Rules Package had no creature Speeds, so every GameMaster creature move was refused, and the move tests added a stand-in 30-ft Speed. With C10 selected, a creature's move is priced from its own recorded Speed. The stand-in is removed from the tests (`tests/pipeline/rpg/test_creature_moves.py` and three orchestrator test files); one test strips the Speeds to keep proving that a creature without one is refused, not guessed.

## Secrets baseline

`secret-baseline-audit.md`: the entries added to `.secrets.baseline` are SHA-256 digests and commit IDs in this PR's files, not credentials.

## Boundary

Recording installs local repository authority only. S1 is not recorded. No merge, publication, activation or shared-runtime change. PR #129's explicit resume gate is not released.
