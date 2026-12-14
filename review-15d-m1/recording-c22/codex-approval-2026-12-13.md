# Codex approval of C22 (CRD Issue 15d, #231)

## Who approved

Codex approved C22 under the Owner's standing delegation. The Owner did not approve C22 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval sentence, in Codex's own words, relayed exactly to the recording session on 2026-12-13:

> I approve C22 at fb95b3eadd59c3bbbf9a9ec4423e4b21a62dfad0 for recording under schema 34 with preview SHA-256 483d21b0d5b815a0490c87272d2da9f3fdcd89fe0f4ce6b2d4f7a4912f23f3f4.

The relay also stated that Codex independently reproduced `delta_check`.

## What was approved

The packet `review-15d-m1/native-c22/` at commit `fb95b3eadd59c3bbbf9a9ec4423e4b21a62dfad0` on branch `crd-15d/m1-contributors`. C22 types 55 facts on 23 components: Speed, Resistance and Armor Class sheet grants for species, feats and class features, each grant with typed authority (standing, conditional or rest_selected).

## Exact approved identities

| | |
|---|---|
| Reviewed preview | `483d21b0d5b815a0490c87272d2da9f3fdcd89fe0f4ce6b2d4f7a4912f23f3f4` |
| Packet report `reports/c22-preview.json` | `382ab1f7a44d66d9dff41e5d066a96b53e0d0b5bb55e3a1460d66c5356c2c0ea` |
| Delta report `reports/c22-delta.json` | `7ee09fe267d565498f9b06204dd2b755d89cf5cfa768ee7355610758b7ee89b8` |
| Builder `build_c22_preview.py` | `71ebd3d5cfe13b7381eaa0c7c7cf863798109a700f49a11e27164c5f65f09917` |
| Delta check `delta_check.py` | `c0dca7370ddeafa60abf93cc3a655aebb8291cb0309aaa583a1e0bf5de68c8ae` |
| Raw C22 `candidate-c22/c22.json` | `b88a11edab9bb76e6ce9bf90bd54e8c6da661c6b03eb8cf4e75e97ea1ad53c84` |
| Prior: recorded C21 | `53e9da063932f0674273df3538e9b0cdb670a449675fbbd354b6a0f63e135832` |
| Oracle identity | `1488245319fca0bf34ac5330798d2146e7251902f3315706bb8745ee066ab572` |
| Projection | `b5bfe933-af4c-502d-aa38-b0f195b356df` |
| Projection payload hash | `b4031e08ad9e3a8ac563bcb5466abf1e188984e634020a97b7ea4004b704163e` |
| Schema | `5d-representation-schema-34`, `296300d2ac47752448b9dbc38f0da10b26300a1c47f162faf208cae14857aa5d` |
| Lift | `5d-lift-schema-33-to-34` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `character-origins-feats` | `0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2` | `2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec` |
| `classes` | `561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996` | `961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `character-origins-feats` (C19) | `6f4d4c4e58d709d673fd2cf4eb0fad990ffabfb51dbbfe82658d4cd52465f34c` | `ef110cc40fdb86733323591bba87200cb6baf1df4c7f572bf446f418f331ba70` |
| `classes` (C21) | `237d3c2dfdb94e827c53ee05dca824b24243fccbc6e583dc0f265a142054e66e` | `a4e92acb5dd7e090d8c9408432cdba2915eb1286600e3ac42e294ff705292273` |

## Permitted

- Recording the C22 successor on the unchanged recorded C21 successor under schema 34.
- Selecting the recorded C22 successor.
- Recertifying the affected authority and behaviour.
- Verifying publication in a private store copy.

## Not permitted

- Pushing, merging to `main`, publishing to an external shared store, deployment or production activation.
- Rewriting the approved packet or older releases.
- Closing #231.
