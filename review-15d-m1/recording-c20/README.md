# C20 recording (#231): recorded, selected and recertified

**Status (2026-12-13).** C20 is recorded on recorded C19, selected and recertified locally on `crd-15d/rage-survival`. Nothing is pushed, published or activated.

## Approval

Codex approved C20 under the Owner's standing delegation; the Owner did not approve it personally. The receipt `codex-approval-2026-12-12.md` quotes only the Owner's delegation and Codex's sentence:

> I approve C20 at commit a7db4c3345a27c9df047c0d9aac0f5b76cfc15b6 for recording under schema 32 with preview SHA-256 4789da01eb84730270d4327e05ba04049d5ac0095afad2866f6eeee97d00518b.

Its machine copy is `codex-approval.json` (SHA-256 `d2b28c72…37a3`). The receipt is SHA-256 `cadf9c17…c932`.

## Result

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c20.json`, SHA-256 `a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389`, 46,002,214 bytes |
| Oracle identity | `67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860` |
| Projection | `70905440-dfe9-593e-a927-e3cef67b3df0`, payload hash `7f545935…27a1` |
| Schema | `5d-representation-schema-32` (`0019fd65…ec25`), lift `5d-lift-schema-31-to-32` |
| Prior | recorded C19 `bac6df17…10e7`, unchanged |
| Recorded | 2026-12-13T02:58:36Z |

**What C20 adds.** Six facts on four components:

- Relentless Rage's zero-Hit-Point save option;
- Persistent Rage's duration replacement, early-end replacement and Rage-use restoration;
- Feral Instinct's Initiative Advantage;
- the Hit Point maximum ceiling on `play.damage_and_healing/receiving_healing`.

**How it was recorded.** The `combat-damage-breaking` and `classes` batches were excised and their approved C20 proposals accepted in their place.

**How it differs from the reviewed preview.** Only the evidence fields differ: 2 batch rules, and the reviewer and time on 1,191 records and 41 review-unit records. The other 22 batches' rows equal C19's, in order.

**Native checks.**

- `validate_candidate`: no findings;
- reconstruction: clean and re-identified;
- the publication gate: passed on a private store copy.

**Evidence files.**

- `record.out.txt` and `recorded-followup.json`;
- the verify rerun reproduced the file byte for byte: `verify-rerun/verify.out.txt` and `verify-rerun/recorded-followup.verify.json`.

The private inputs, read in place and pinned:

- the release store: `D:/AI/Claude/issue-15d-c11-native-work/inputs`;
- the 15c `combat-damage-breaking-PROPOSAL.json` (`b079df28…`): from the 15c native packet's `preview/proposals/`;
- the C19 `classes-C19-PROPOSAL.json` (`88b54e94…`): `../native-c19/preview/`.

## Selection

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C19's `bac6df17…`.
- `capability.CERTIFIED_RELEASE` names projection `70905440-…`.
- `MANIFEST.in` and `pyproject.toml` ship C20 and exclude C19.
- `oracles/README.md` describes C20 as current.

**Test pins moved to C20:**

- packaging and the directory listings;
- oracle resolution and succession (C20 identity, schema, lifts and six facts; C19 carried unchanged);
- the committed-authority receipt;
- certification: C20 certified; C19 superseded and refused; four records stale from C19;
- the active publication and XP-advancement projection pins;
- sunlight, initiative roster, creature reward and movement support;
- the subclass authority-seam sources, which now include the schema-32 tuple fields.

## Recertification

`recert/governing_components.py` (`governing-components.json`) passed:

- 25 executable operations;
- no governing set and no fingerprint moved from C19;
- changed components and moved templates equal the packet's four.

So the manifest and adapter versions stay, and `MOVED_BY_C20` in `test_certification.py` is empty.

`recert/behaviour_matrix.py` (`behaviour-matrix.json`, SHA-256 `470b25ab…d042`) passed:

- the added facts equal the reviewed candidate's, and none were removed;
- the new-family facts go from 0 on C19 to 5 on C20;
- the readers are only `pipeline/rpg/rage.py`, with the five new types;
- no operation's governing procedure reads a changed component;
- the diagnostic variant equals the recorded facts.

The runtime cases' in-memory `c20_fixture` was retired after selection (`6af2a32e`). Its payloads are kept verbatim in `recert/diagnostic-variant-input.json`, and the matrix rebuilds the variant from C19 by path. The rerun without the fixture reproduced `behaviour-matrix.json` byte for byte.

## Tooling (changed from `../recording-c19/`)

| File | Change |
|---|---|
| `guard.py` | Covers C20 and schema 32 with `c20_sha256`, and requires `summary`. The receipt must state `approved_branch`, `projection`, `lift` and `summary`. |
| `record_successor.py` | Takes a repeated `--accepted BATCH=PATH`, exactly the builder's batches, and reads the reports from the approved commit. |
| `recert/governing_components.py` | Refuses a governing set that changed outside the packet's changed components, instead of requiring equality with the packet's list. |
| `tests/test_guard.py` | Synthetic guard tests, including `summary` and `--accepted`. |

## Boundary

- The tests owned by peers are theirs: runtime and migration (`test_rage*`, `test_rest`, `test_relentless*`, `test_falls`, the orchestrator and service tests), the inventory (`inventory/`, `test_srd_inventory.py`) and the published-route modules.
- The accepted packet (`native-c20/`, `candidate-c20/`) and the older releases are unchanged.
- Not pushed.
