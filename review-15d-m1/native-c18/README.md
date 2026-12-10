# CRD Issue 15d (#231): C18 Rage entry restriction, native SIMULATED preview (review packet)

**Status: built, simulation only, awaiting Codex review.** The full native build and the independent delta check both passed on recorded C17. Nothing here is accepted, recorded, published or switched on. The acceptance evidence is labelled `SIMULATION - not an Owner approval`.

## What it builds

The C17 single-batch chain (`../native-c17/`), on top of **recorded C17** (schema 29):
- **Added:** one fact, `effect_entry_restriction {refused_while_wearing: heavy}`, on `classes.barbarian.rage/rage`, beside C17's `action_economy {cost: bonus_action}` (classes.md:236, "if you aren't wearing Heavy armor").
- **Moves with it:** one `CONTEXTUAL` claim and one expected rule. Both sit on the entry span `b95bbb21-8027-5a7f-852b-7117cfb317ab`, the span C17's `action_economy` is claimed on. There is no handling move, because `rage/rage` is already `mixed`.
- **Format:** schema 29 → 30, recorded as the lift `5d-lift-schema-29-to-30` (commit `8811b6de`).
- **Control:** the same excise and accept with nothing added gives recorded C17 lifted to 30.

Both `build_c18_preview.py` and the independent, standard-library-only `delta_check.py` assert:
- only `rage/rage` changes, and only by the one fact;
- C17's nine facts are kept byte-identical;
- `effect_ends_early {dons_armor: heavy}` stays on `rage/duration`;
- provenance and expected rules each grow by one;
- only `classes.barbarian.rage`'s obligations change, gaining just `effect_entry_restriction`;
- the lifts are C17's plus exactly 29 → 30;
- the other 23 batches' acceptance rows are identical.

## Bound inputs

These are bound from the recording's own artifacts (commit `b1454de0`, `../recording-c17/recorded-followup.json`) and the merged head `b6f3e083`:

| Constant | Value |
| --- | --- |
| `BASE_SHA256` (committed `oracles/…-c17.json`) | `cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3` (differs from the approved preview file `c4a2c82f…` only in `acceptance`) |
| `BASE_ORACLE_IDENTITY` | `b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d` |
| `BASE_PROJECTION` | `e43087f2-c27a-5508-83e5-9b1fd6081252` (`CERTIFIED_RELEASE[2]`) |
| `C18_SHA256` (`../candidate-c18/c18.json`) | `0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e` (`validate_c18.py`: 16 checks pass) |
| Accepted `classes` proposal | `classes-C17-PROPOSAL.json`, rendered `b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2`, identity `8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22`, schema 29, read from `D:/AI/Claude/15d-repair-review/afterworlds/review-15d-m1/native-c17/preview/` |
| Store / leaves | `9b427fff4d9ceebeff9ebe03f3d1d788cdb7ae1cb717786b48cb47c272e8c6f9` / `700b502bfd8091350677eb2ff8fe9263839829dc73638e0180ec2207c0f542f7` (`D:/AI/Claude/issue-15d-c11-native-work/inputs/rel`) |

## How it was run

These commands ran from the checkout root, on head `fd0904ff`, with `venv/Scripts/python.exe` (Python 3.12.10):

```
venv/Scripts/python.exe review-15d-m1/native-c18/build_c18_preview.py --inputs D:/AI/Claude/issue-15d-c11-native-work/inputs --classes D:/AI/Claude/15d-repair-review/afterworlds/review-15d-m1/native-c17/preview/classes-C17-PROPOSAL.json
venv/Scripts/python.exe review-15d-m1/native-c18/delta_check.py
```

Outputs are write-once. The preview and proposal go to the git-ignored `preview/`; the reports go to `reports/`.

## Receipts

The builder printed `ALL PROOFS PASSED 1130 s`. The delta check printed `all checks passed`.

| Artifact | SHA-256 |
| --- | --- |
| `build_c18_preview.py` (= report `builder_sha256`) | `0bedd9ba7e08c00467e8930501ea44ed391bc3ba53602dab15e580f29cc3dd86` |
| `delta_check.py` | `6b088ce24c4e1269d180073880ec72f387ab47a5fffe5efa800683ba909ef66c` |
| `preview/srd-5-2-1-corpus-8781d4e0-a3b-c18-PREVIEW.json` (45,973,776 bytes) | `3ef499d04310e77f8a10662d03bf25ffca5da180ba281904a17888f2fb93f526` |
| `preview/classes-C18-PROPOSAL.json` (identity `0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a`) | `2ee172fc66397faba90e82ae306bc67d13bd5bedc87e8bea3ecdb900128bc728` |
| `reports/c18-preview.json` | `75edbe3fb631b6473cdec96a2b2ca6a69019fbb489e4df43e73a56f7c5ad00d0` |
| `reports/c18-delta.json` | `7456409054ee3d8e5a246d038f274fcf39c56613343ec0db09c54e4861a0f822` |

**Preview identity:**
- oracle identity `f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6`;
- payload hash `17ee1b66…5e9c`;
- projection `9fd11116-626e-53dc-bd57-3c55374e5cb1`;
- schema 30 `520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78`.

**Replay control:** recorded C17 lifted to 30 has oracle identity `86ddab31…f9b` and projection `bfb2f46d-7b53-5aa1-9e7c-51da06c9cdd2`. The replay equals it outside `acceptance`, and its representation equals recorded C17's.

**Feature cases:**
- Entry is refused for Heavy armor and allowed for Light and Medium.
- The restriction sits on `rage/rage`, beside the `bonus_action` entry.
- The C17 donning end stays on `rage/duration`.
- Donning and wearing are on separate components in separate families.

**Malformed variants:** all 8 were refused by `validate_candidate`. Findings per variant:

| Variant | Findings |
| --- | --- |
| Restriction made Medium | 3 |
| Restriction moved to the duration | 4 |
| A second restriction | 2 |
| Restriction on a glossary rule | 5 |
| Restriction without its claim | 2 |
| Wearing collapsed into donning | 2 |
| C17's donning end dropped | 2 |
| Entry made an Action | 3 |

**Older schemas:**
- The preview declared at 29 is refused, with one violation; at 30 there are none.
- Every C17 fact is admitted under both 29 and 30.
- `verify_lift` 29 → 30 passes, and C17's lifted representation is unchanged.

**Store and selection:**
- Own gate passed, and reconstruction is clean.
- The selector still selects recorded C17 byte for byte, at projection `e43087f2…`, which equals the certified release.
- Every executable operation certifies on recorded C17, except `contest` (`missing_authority`). That refusal is by design and unchanged since C11: it needs the Owner-adopted S1 component, and this check runs with no overrides.
- No governing set or fingerprint moved.
- The preview is not certified (`incompatible_certification` for every capability). That is expected for an unrecorded simulation; recertification belongs to recording.
- The committed oracle files and the selector files were unchanged by the run.

## Not done (held)

- Codex verification of this preview.
- Acceptance, recording, selector change, recertification, publication, any runtime reader.
- Handoff to the shared store, push, merge.
