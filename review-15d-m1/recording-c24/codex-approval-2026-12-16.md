# Codex approval of C24 (CRD Issue 15d, #231)

## Who approved

Codex approved C24 under the Owner's standing delegation. The Owner did not approve C24 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval, relayed exactly to the recording session on 2026-12-16. These are Codex's words recorded verbatim, not the Owner's. The quotation is the approval sentence and the recording instruction that follows it:

> I, Codex, approve C24 preview d16b678092533e96854abcf52efe4a6cfbcca07e SHA256 ad7fa0f4b679d41ba53a2c37179a3ad948cfb76413b1ed84286a0f7028e06ba9 under schema 36 using Owner standing delegation, not personal Owner approval. Record and select this C24 in our worktree now with scoped receipt and verified native reproduction following C23 process.

The same message stated:
- the shared checkout's concurrent combat changes must be preserved;
- there are no git writes, no activation, no publication and no pushes;
- the recording session owns the representation, the recorded oracle, selection, the recording packet and the historical lift controls;
- a separate engineer handles capability fingerprints, recertification, runtime and inventory.

## What was approved

The packet `review-15d-m1/native-c24/` with `review-15d-m1/candidate-c24/` at commit `d16b678092533e96854abcf52efe4a6cfbcca07e` on branch `crd-15d/m1-combat-contributors`.

C24 types 12 facts on 9 components:
- Champion Remarkable Athlete's two Advantages, Heroic Warrior's turn-start Heroic Inspiration and Survivor's Heroic Rally;
- the Thaumaturge and Magician check bonus;
- Slow Fall's Reaction and reduction;
- Dark One's Blessing;
- Orc Relentless Endurance and its use;
- the Ring of Feather Falling's slowed descent.

Schema 36 (`review-15d-m1/native-c24/schema36.patch`) lands in `src` with the recording.

## Exact approved identities

| | |
|---|---|
| Reviewed preview | `ad7fa0f4b679d41ba53a2c37179a3ad948cfb76413b1ed84286a0f7028e06ba9` |
| Packet report `reports/c24-preview.json` | `9477d973b6de5e4e04c7ff40a4047fdab0194bd501f03802373ef359c6135ca3` |
| Delta report `reports/c24-delta.json` | `b6685d3be914f5968b0a3a10800dd435a45498ba1db9a874d3eae8a1075e29b8` |
| Builder `build_c24_preview.py` | `1d1a089a73b7410994d9eb79e525a7ad85d1f41148bfe01ad26c30af8d995dc1` |
| Delta check `delta_check.py` | `0d3be4c863fd26854a3d4f81df60fa07a2adc03af63b6f1f1dec65fa5dc774d0` |
| Schema patch `schema36.patch` | `5493d06200cc9386c7a37dac7506acb85675744e4a29d184bcec5f09e2167e98` |
| Raw C24 `candidate-c24/c24.json` | `d9ae6ce36ae9487e82a94f1b0fc019f3b969af94a482afedbb1bf808e869310f` |
| Prior: recorded C23 | `feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c` |
| Oracle identity | `2752ad8155c9e087826e71159c284065aa4a1e6da35220aacde08d7adc28f367` |
| Projection | `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57` |
| Projection payload hash | `008be18477df1f0e63c1874a7a15fa41f1b68326872953b4337f974da7b5bd97` |
| Schema | `5d-representation-schema-36`, `4b00310536cf2a3d965e241577764e63f8b59e00457d4e2ba9375d49b4c57952` |
| Lift | `5d-lift-schema-35-to-36` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `magic-items` | `73da17054257643daba3ecc76579a001ccc41d165f3a5802da0bfbe921deaee8` | `2fb0d9cc42b8f70ddcc97a64df83c991e05cf8ebf018c4079043419968832580` |
| `character-origins-feats` | `ad3f739ba6a5d36b7ebab1dd245d0e6195b41b7f724730435b5dbbd35ae128b0` | `f4319619f2cf0b3f45f59ad27c9c4b5ff8ef40d0c5cf3c9d0c8dbcc812780d8a` |
| `classes` | `226387df83c85316030a0716522f6fc00ac349d19122eb62d9e8c513d83857ec` | `e2bb7b778e6fa280be59c47469d4207c0674f1a93bde7ff602eb0fd77fa5b435` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `magic-items` (C16) | `9ac01e7d58034bc9a5a36e6a27074e0c728ddf9ac98439a7f3bed8b089f19dde` | `3ceccf5cbda9a145b38bd4faf97c35bfa40ee0dba77958949eac1c7e9531a4a0` |
| `character-origins-feats` (C23) | `6f1c977886bc33ef3a3e079694ed9800cae7c730cb8209b7c7dfa8093ea2c211` | `39043135d9bf2a94b1cb344d4bdaa39a0a489970f37bd639ae31bc630b8404d1` |
| `classes` (C23) | `8a4242b9242c5f0f2d46d83d0cb521159ccee3cb31ce392ca9ad4bd4bfb3b273` | `110359f77c56dc2529c934e79bc1ec6b2552c5f8ee8dfd08aba4c1be7b72bd96` |

## Summary (the recording's rule quotes it)

types 12 facts on 9 components: Champion Remarkable Athlete's Initiative and Athletics Advantage, Heroic Warrior's turn-start Heroic Inspiration and Survivor's Heroic Rally, the Thaumaturge and Magician check bonus, Slow Fall's Reaction and reduction, Dark One's Blessing, Orc Relentless Endurance and its use, and the Ring of Feather Falling's slowed descent

## Permitted

- Landing schema 36 in `src`: exactly `schema36.patch`, the four ingestion files.
- Recording the C24 successor on the unchanged recorded C23 successor under schema 36.
- Selecting the recorded C24 successor.
- Verifying native reproduction and publication in a private store copy.

## Not permitted

- Git writes (commit, stage), pushing, merging to `main`, publishing to an external shared store, deployment or activation.
- Rewriting the approved packet or older releases.
- Editing the concurrent combat changes in the shared checkout.
- Capability fingerprints, recertification, runtime and inventory. These belong to a separate engineer.
- Closing #231.
