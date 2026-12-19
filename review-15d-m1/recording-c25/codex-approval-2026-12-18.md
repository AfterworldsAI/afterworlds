# Codex approval of C25 (CRD Issue 15d, #231)

## Who approved

Codex approved C25 under the Owner's standing delegation. The Owner did not approve C25 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval was relayed exactly to the recording session on 2026-12-18. These are Codex's words, recorded verbatim, not the Owner's. The quotation is the approval sentence, the recording instruction and the scope sentence that follow it:

> I, Codex, approve C25 preview SHA256 97e3e38220680c1194017dc91cb729ec98c74eb845eef6dc853168d146bdbf86, oracle identity 64c513fe2938d4d81082920d8be920fad0c11b181a6a8094b71780369b1c4482 under schema 37 on fb8428f3e56b6e3241789481a306ed09ce9fa492, using Owner standing delegation, not personal Owner approval. Record and select this C25 in our worktree now with scoped receipt and verified native reproduction following C24 process. Approval applies only to the verified preview and its source readings, on 2026-12-18 Pacific.

The same message assigned the work as follows.

The recording session owns:
- recording;
- schema changes;
- release selection;
- tests of recording and affected ingestion.

A separate worker owns:
- `capability.py` versions;
- governing pins;
- `CERTIFIED_RELEASE` selection, coordinated through `.claude-pr/m1-award-scratch/cert.md`.

It also set these limits:
- prior oracles are preserved;
- AC1, the inventory migration, runtime and certification pins are left to peers;
- there are no Git writes, no other agents and no production publication or activation.

## What was approved

Codex's approval covers the verified preview and its source readings, at base revision `fb8428f3e56b6e3241789481a306ed09ce9fa492` on branch `crd-15d/m1-inspiration-c25`, under schema 37.

C25 types 8 facts on 6 components:
- the GameMaster's Heroic Inspiration award;
- Aura of Protection's 10-foot Emanation, its Charisma save bonus (minimum +1) and its one-aura limit;
- Aura Expansion's 30-foot aura;
- Aura of Courage's Frightened immunity and Aura of Devotion's Charmed immunity within the aura;
- Mindless Rage's Charmed and Frightened immunity while raging.

Schema 37 (`review-15d-m1/native-c25/schema37.patch`) lands in `src` with the recording.

## Exact approved identities

Codex's sentence names the reviewed preview, the oracle identity, schema 37 and the base revision. The rest of the table is the recording session's own record of the packet that produced that preview. The packet was never committed, so these are its on-disk SHA-256 digests, which the recording checks before it runs.

| | |
|---|---|
| Reviewed preview (Codex) | `97e3e38220680c1194017dc91cb729ec98c74eb845eef6dc853168d146bdbf86` |
| Oracle identity (Codex) | `64c513fe2938d4d81082920d8be920fad0c11b181a6a8094b71780369b1c4482` |
| Base revision (Codex) | `fb8428f3e56b6e3241789481a306ed09ce9fa492` |
| Packet report `reports/c25-preview.json` | `dc8ba4e684cc2fcc1852c1d65d34dba1b0353de58fb0b5e31007b2a329b1b744` |
| Delta report `reports/c25-delta.json` | `afb53cf56d5a58dd358ac786f0a4eb481db91ab8f7ce6e8820cab7c5098e11e9` |
| Builder `build_c25_preview.py` | `d35bd4634e2a4e762f3496e47da10d8dbdd052ed5da4712b877a463cfe82261d` |
| Delta check `delta_check.py` | `467c2862dc185bcddc287850a643e5c81c469717de05a00bb3c5838bef85672f` |
| Schema patch `schema37.patch` | `4e34f4169bd6e3942a1aa530d2e1da1aff1f49f9685ba41db461b356c6651757` |
| Raw C25 `candidate-c25/c25.json` | `3435a95732131d86d15a0b089c6818bc208d7f7dec780b9391d8bee17fca1974` |
| Prior: recorded C24 | `b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb` |
| Projection | `bca371d8-c6cb-56de-a846-c5a08bf1e119` |
| Projection payload hash | `7a32ab40d427a60b065e7e389d1b47595d65172bed0375470b676557cd22d5b4` |
| Schema | `5d-representation-schema-37`, `10d8d40c70a181687ec4c9b00d59e9b75819c6f3234f5fe3b702489810a793ac` |
| Lift | `5d-lift-schema-36-to-37` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `checks-actions-rests` | `404efcc46db6dc641cb9f67058e5a0e69fc46879e750634149cb4a24bfa79cdd` | `b8530841447b4ce215a47320dce45bb439f423e2502480876ed7751c0696dfc0` |
| `classes` | `abc143bbe3b5e5199008ba32d38cfdc3b9bcef1e0cd3ffd18a0e9be8de73fdb4` | `2bd1ed584d677b776e2db2c8621dcfd57cb1d6e229a6761c2ae5645b183bc640` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `checks-actions-rests` (C23) | `5a0c4b652a3299e521adcae800eb978aff2689edd5325021b7f454ad0da5381f` | `d421e77317e92a10b6a21dfde7a12f35056ec581cb761aa8cca4b5ff70046060` |
| `classes` (C24) | `226387df83c85316030a0716522f6fc00ac349d19122eb62d9e8c513d83857ec` | `e2bb7b778e6fa280be59c47469d4207c0674f1a93bde7ff602eb0fd77fa5b435` |

## Summary (the recording's rule quotes it)

types 8 facts on 6 components: the GameMaster's Heroic Inspiration award, Aura of Protection's 10-foot Emanation, Charisma save bonus and one-aura limit, Aura Expansion's 30-foot aura, Aura of Courage's Frightened and Aura of Devotion's Charmed immunity within the aura, and Mindless Rage's Charmed and Frightened immunity while raging

## Permitted

- Landing schema 37 in `src`: exactly `schema37.patch`, the four ingestion files.
- Recording the C25 successor on the unchanged recorded C24 successor under schema 37.
- Selecting the recorded C25 successor.
- Tests of recording and affected ingestion.
- Verifying native reproduction and publication in a private store copy.

## Not permitted

- Git writes (commit, stage), pushing, merging to `main`, production publication, deployment or activation.
- Rewriting the approved packet or prior oracles.
- `capability.py` versions, governing pins and `CERTIFIED_RELEASE` (these belong to a separate worker).
- AC1, the inventory migration, runtime and certification pins.
- Other agents.
- Closing #231.
