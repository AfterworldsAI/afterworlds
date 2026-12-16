# Codex approval of C23 (CRD Issue 15d, #231)

## Who approved

Codex approved C23 under the Owner's standing delegation. The Owner did not approve C23 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

The approval sentence, relayed exactly to the recording session on 2026-12-14 (the relay's words, recorded verbatim; Codex's approval, not the Owner's):

> Under standing Owner delegation Codex, not Owner, approves C23 at 82b1cfa8525db4d011f0c869882ba0fe0f8e993e for recording under schema 35 with preview SHA-256 5b6490d5a10561ef437c59506da886c68c3a451cd390af0c077d3a0d8741626c on 14 Dec 2026.

The same relay stated:
- the facts were verified against source and the delta check was rerun;
- the default SRD/player-favorable instruction (`rulings.default_for_15d` in the candidate) is confirmed.

## What was approved

The packet `review-15d-m1/native-c23/` at commit `82b1cfa8525db4d011f0c869882ba0fe0f8e993e` on branch `crd-15d/m1-contributors`. C23 types 11 facts on 8 components: Berserker Retaliation's trigger, Reaction and one attack, Halfling Luck's and Heroic Inspiration's rerolls, Heroic Inspiration's cost, the one-die limit under Advantage or Disadvantage, the Unarmed Strike's reach, effect choice and Damage attack, and Gift of the Depths' Swim Speed.

## Exact approved identities

| | |
|---|---|
| Reviewed preview | `5b6490d5a10561ef437c59506da886c68c3a451cd390af0c077d3a0d8741626c` |
| Packet report `reports/c23-preview.json` | `4b9fa56e94bc0f35e228fef5baaf8648bfeca34962e3ccf019e3902828693a0d` |
| Delta report `reports/c23-delta.json` | `878961851d6dc8fe246fc42e94eb97a50fa435d4f66cde37c8bedec20190edda` |
| Builder `build_c23_preview.py` | `975d8995b4ecb7d6a56d7f6c498bce921f0e47e0ae6836cd7034733f42345abb` |
| Delta check `delta_check.py` | `ed6b75a36b5442f8a71462b340877057a17db63aba8a6375f938c7a81784dd35` |
| Raw C23 `candidate-c23/c23.json` | `885336f1190d057c8ff5dc5a5b00ff3d3e3ea59f29481794e5570a9aa71e0fd3` |
| Prior: recorded C22 | `294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26` |
| Oracle identity | `a289372023ab9c6f2d0fd6d1e6b44dc98426cc62587c61e0693fe3f4453e20c7` |
| Projection | `4e35ede4-abc9-50bb-8e96-cb8a4942b8b1` |
| Projection payload hash | `4337fa0878647ccda418a8fa3a432b1c74dacc74cf9927d0a75e564b5b80a69b` |
| Schema | `5d-representation-schema-35`, `be0a9e577e75b53d0c02d6d632650bac5826975c54aaf83e30b3703e678a5787` |
| Lift | `5d-lift-schema-34-to-35` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `actions-pilot` | `30f0358b885ab002db2061bff30d4aa3190d360751a8beddf7b7655e3861c988` | `42d69d97108d9db892c021d96307a88e5e172dfce76a209b08b2e481c58e4781` |
| `class-option-catalogues` | `f251bfdda8d19c5d03cccf481bd208575e0c8939544cc47eb119875d0475bcc3` | `d35fcc923a4d3525fab63a2f2e0230505d9350c03acdbc52c43a2362ab274fbe` |
| `checks-actions-rests` | `5a0c4b652a3299e521adcae800eb978aff2689edd5325021b7f454ad0da5381f` | `d421e77317e92a10b6a21dfde7a12f35056ec581cb761aa8cca4b5ff70046060` |
| `character-origins-feats` | `6f1c977886bc33ef3a3e079694ed9800cae7c730cb8209b7c7dfa8093ea2c211` | `39043135d9bf2a94b1cb344d4bdaa39a0a489970f37bd639ae31bc630b8404d1` |
| `classes` | `8a4242b9242c5f0f2d46d83d0cb521159ccee3cb31ce392ca9ad4bd4bfb3b273` | `110359f77c56dc2529c934e79bc1ec6b2552c5f8ee8dfd08aba4c1be7b72bd96` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `actions-pilot` (recovered, reproduced by `recovery/regen_rebind.py`) | `51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014` | `be243936b025d7dda8ef60c13e6e8c1f9940dda03963adb31f1ff15139291ff6` |
| `class-option-catalogues` (recovered, likewise) | `6d11f46a95c5a03d519be29ccaea43895ede4930d678116c7b0615e9a24236c2` | `b4f6f226b013c9271d59afa4247bc021ba5a591cce88353185a58c0ffcb6884d` |
| `checks-actions-rests` (C19) | `850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5` | `0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6` |
| `character-origins-feats` (C22) | `0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2` | `2bd43df59ecab64abb90e2f10769fb3595bd80ffb491f70f873673ff33e695ec` |
| `classes` (C22) | `561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996` | `961940a15ba5683b59b73114cfb1ac0bbb63269eb99a3ccbbc162482452be52b` |

## Permitted

- Recording the C23 successor on the unchanged recorded C22 successor under schema 35.
- Selecting the recorded C23 successor.
- Recertifying the affected authority and behaviour.
- Verifying publication in a private store copy.

## Not permitted

- Committing, pushing, merging to `main`, publishing to an external shared store, deployment or production activation (the recording session's instruction also forbids commits).
- Rewriting the approved packet or older releases.
- Closing #231.
