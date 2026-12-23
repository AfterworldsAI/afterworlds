# Codex approval of C26 (CRD Issue 15d, #231)

## Who approved

Codex approved C26 under the Owner's standing delegation. The Owner did not approve C26 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval was relayed exactly to the recording session on 2026-12-20 (Pacific). These are Codex's words, recorded verbatim, not the Owner's. The quotation is the approval sentence, the recording instruction and the scope sentence that follow it:

> I, Codex, approve C26 preview SHA256 0256ded80d4f3b7c429f2d2b7057b136ead7000901d58133cbffa523a0f37815, oracle identity b9d65f1020bf12e8e188989f7bd63e806463ec59dfde6246c533ee39069b3b70 under schema 38 on ee8e56a7786d6a9ee358b86168364ef910dab287, using Owner standing delegation, not personal Owner approval. Record and select this C26 in our worktree with a scoped receipt and verified native reproduction following the C25 process. Approval applies only to this verified preview and its source readings, on 2026-12-20 Pacific.

The same message assigned the work as follows.

The recording session owns:
- C26 recording;
- applying the schema-38 patch;
- the selector and oracle;
- the governing ingestion tests;
- the release-chain and recording documentation;
- C26 publication-setup dependencies.

It also set these limits:
- no capability, inventory, runtime or frontend edits (`capability.py` and `CERTIFIED_RELEASE` belong to the certification session, coordinated through `.claude-pr/m1-styles-scratch/record.md` and `cert.md`);
- existing records are preserved byte for byte;
- worktree test selection only: no Git writes, other agents, production publication or activation;
- the native reproduction is the native peer's completed second, byte-identical run with the formatted builder. It is reused here and not rerun.

## What was approved

Codex's approval covers this verified preview and its source readings, at base revision `ee8e56a7786d6a9ee358b86168364ef910dab287` on branch `crd-15d/m1-combat-styles`, under schema 38.

C26 types 15 facts on 15 components: the four Fighting Style feats (Archery, Defense, Great Weapon Fighting, Two-Weapon Fighting), their category and effects; the Fighter, Paladin and Ranger Fighting Style features and the Champion's Additional Fighting Style, which grant one; the Paladin's Blessed Warrior and the Ranger's Druidic Warrior cantrip options; and the Troll's Loathsome Limbs.

Schema 38 (`review-15d-m1/native-c26/schema38.patch`) lands in `src` with the recording.

## Exact approved identities

Codex's sentence names the reviewed preview, the oracle identity, schema 38 and the base revision. The rest of the table is the recording session's own record of the packet that produced that preview, as it stood after the native peer's second run. The packet was never committed, so these are its on-disk SHA-256 digests, which the recording checks before it runs.

| | |
|---|---|
| Reviewed preview (Codex) | `0256ded80d4f3b7c429f2d2b7057b136ead7000901d58133cbffa523a0f37815` |
| Oracle identity (Codex) | `b9d65f1020bf12e8e188989f7bd63e806463ec59dfde6246c533ee39069b3b70` |
| Base revision (Codex) | `ee8e56a7786d6a9ee358b86168364ef910dab287` |
| Packet report `reports/c26-preview.json` | `dd1456188d14d122829ee5b8b47bff9d8eb960ca74f78c6ad1c1e92351df6131` |
| Delta report `reports/c26-delta.json` | `f6ec090d22433c72968cf8534067e5c9bc07fc6f4f8c6efec4a305ebd93cb893` |
| Builder `build_c26_preview.py` | `4935b1632c99e4dcd13de94569079cd193e87d6f0a65799a99d435897332588e` |
| Delta check `delta_check.py` | `a9e8c567cbbc229008a2bf7fe33403f8b52546d2908e50c0df8d13e42521ba19` |
| Schema patch `schema38.patch` | `0612ba1f2da3d165a0bfee1b23a1edb9ca91a0af9b3b4fcb86bce0174c0d635e` |
| Raw C26 `native-c26/candidate/c26.json` | `3480efd519e36e4dcf409250c292e361554ca80ac3c6782d6dc3347e55638181` |
| Prior: recorded C25 | `f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c` |
| Projection | `e2a302e9-ace9-542f-93cb-ba29ed6a16ca` |
| Projection payload hash | `3e873eed6a2f26b17a047435c0afaaed90cd3b9030585f4f7609d3ef2977a35d` |
| Schema | `5d-representation-schema-38`, `b919a86fb31928555013ec9f93d635041c6ed35b0e5984fedc35809b9f803f29` |
| Lift | `5d-lift-schema-37-to-38` |

## Approved proposals

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` | `7120c62e45e3d6d45052b930ac7124c89e7b7c31729a107febb28e7e14ebe71e` | `a3d5e3c97b9bce7982af5580425fb18aa5f877f84d7c4bca0e9dcffd6f3a41da` |
| `character-origins-feats` | `ea68ce34859c4cd3136ba3ec7230b8a5226268e708c9ee3c321cae2aff2e79da` | `2eb8bf2954d5b7413f52bdfa70ccb840c417c915f2c726a992b297379d6af360` |
| `classes` | `141320dcfc174877baf2e2e733904cf641246010b462ead8f34074f8b182359c` | `4eb51724573877dc03041f5d777342cd1d5ff9b92236787ce8a39641a269a3bb` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` (C21) | `6362b43fced5015afe7724c9d2bf33faad143f5da85067706fba687957d0b1dd` | `6dc16a561459b1689e9afd141af438b0e3cfacd17db92b3d1a11a2e68329bad1` |
| `character-origins-feats` (C24) | `ad3f739ba6a5d36b7ebab1dd245d0e6195b41b7f724730435b5dbbd35ae128b0` | `f4319619f2cf0b3f45f59ad27c9c4b5ff8ef40d0c5cf3c9d0c8dbcc812780d8a` |
| `classes` (C25) | `abc143bbe3b5e5199008ba32d38cfdc3b9bcef1e0cd3ffd18a0e9be8de73fdb4` | `2bd1ed584d677b776e2db2c8621dcfd57cb1d6e229a6761c2ae5645b183bc640` |

## Summary (the recording's rule quotes it)

types 15 facts on 15 components: the four Fighting Style feats (Archery, Defense, Great Weapon Fighting, Two-Weapon Fighting), their category and effects; the Fighter, Paladin and Ranger Fighting Style features and the Champion's Additional Fighting Style, which grant one; the Paladin's Blessed Warrior and the Ranger's Druidic Warrior cantrip options; and the Troll's Loathsome Limbs

## Permitted

- Landing schema 38 in `src`: exactly `schema38.patch`, the four ingestion files.
- Recording the C26 successor on the unchanged recorded C25 successor under schema 38.
- Selecting the recorded C26 successor in this worktree.
- Tests of recording and affected ingestion.
- Verifying native reproduction and publication in a private store copy.

## Not permitted

- Git writes (commit, stage), pushing, merging to `main`, production publication, deployment or activation.
- Rewriting the approved packet or prior oracles.
- `capability.py` versions, governing pins and `CERTIFIED_RELEASE`.
- Inventory, runtime and frontend edits.
- Other agents.
- Milestone 2 work, acceptance, or closing #231.
