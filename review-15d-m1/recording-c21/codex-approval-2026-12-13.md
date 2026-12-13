# Codex approval of C21 (CRD Issue 15d, #231)

## Who approved

Codex approved C21 under the Owner's standing delegation. The Owner did not approve C21 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval sentence, in Codex's own words, relayed exactly to the recording session on 2026-12-13:

> I approve C21 at commit 10e5308b07cff89c1141cdd382cedc33f5f9fb78 for recording under schema 33 with preview SHA-256 09fe1562f9ca17723f4748be2a79230a60bf69532a1eee9f2bd52ba4c5e1083b.

The relay also stated that the C21 preview was verified (native and delta), that C20 is retained, and that the Troll ruling in the candidate is resolved.

## What was approved

The packet `review-15d-m1/native-c21/` at commit `10e5308b07cff89c1141cdd382cedc33f5f9fb78` on branch `crd-15d/creature-uses-and-saves`. C21 types five facts: Danger Sense's Dexterity-save Advantage, applying unless the Barbarian is Incapacitated, and creature Regeneration on the Troll, Troll Limb, Oni and Shield Guardian.

## Exact approved identities

| | |
|---|---|
| Reviewed preview | `09fe1562f9ca17723f4748be2a79230a60bf69532a1eee9f2bd52ba4c5e1083b` |
| Packet report `reports/c21-preview.json` | `58487cf3213c2b951a649b074311b49e630372164f5de3d2820f1ead67898da7` |
| Delta report `reports/c21-delta.json` | `e28443c7b6b1fb50cd2a73f8362854cb3c97b549b7d0a16b2be28bc75c01e502` |
| Builder `build_c21_preview.py` | `0f4e22f1a845931e01efa3d03cb8ace35d01217ec80d3a0b5830f2898dc0f84c` |
| Delta check `delta_check.py` | `bac1b86177f3b3fe2a563ede062bac0834fcb7842aa125f11097cf8a8b1bd951` |
| Raw C21 `candidate-c21/c21.json` | `16c8add100c884e88fda0a8d2f31449fdacf7227c6f47b511704b4a7a9b689b8` |
| Prior: recorded C20 | `a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389` |
| Oracle identity | `4172936257551740de1b0956fd866e7b0c2ec70e9b307cd8a3a80c37a24ed479` |
| Projection | `cb7617d4-474c-57bb-8582-445d6d544202` |
| Projection payload hash | `04d13eccb97f9bcb515b48f1d20afee335425b581e55294885875187dcecec67` |
| Schema | `5d-representation-schema-33`, `e0e41bb70441bcadbe8b634918638bff563a1623809997cd1a81f734bf8a8024` |
| Lift | `5d-lift-schema-32-to-33` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` | `6362b43fced5015afe7724c9d2bf33faad143f5da85067706fba687957d0b1dd` | `6dc16a561459b1689e9afd141af438b0e3cfacd17db92b3d1a11a2e68329bad1` |
| `classes` | `237d3c2dfdb94e827c53ee05dca824b24243fccbc6e583dc0f265a142054e66e` | `a4e92acb5dd7e090d8c9408432cdba2915eb1286600e3ac42e294ff705292273` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` (C16) | `fef7951e573265916f2650e3d7942c50ce7b5b03e71f6d420889f58df7ff1b85` | `a263621947942fa8d1086e8ed48d2ad1be3682084175e863fee1af8702feb7cb` |
| `classes` (C20) | `423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee` | `26e551c95deefead1def9ae2dbafffe604f7677225fd5b77bbc171bd60b4ba3e` |

## Permitted

- Recording the C21 successor on the unchanged recorded C20 successor under schema 33.
- Selecting the recorded C21 successor.
- Recertifying the affected authority and behaviour.
- Verifying publication in a private store copy.

## Not permitted

- Pushing, merging to `main`, publishing to an external shared store, or production activation.
- Rewriting the approved packet or older releases.
- Closing #231.
