# Codex approval of C27 (CRD Issue 15d, #231)

## Who approved

Codex approved C27 under the Owner's standing delegation. The Owner did not approve C27 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval was relayed exactly to the recording session on 2026-12-24 (Pacific). These are Codex's words, recorded verbatim, not the Owner's. The quotation is the approval sentence, the recording instruction and the scope sentence that follow it:

> I, Codex, approve C27 preview SHA256 e68703b42d60ffa6941b5d65743b8d025cf3f90750b921a5ca37cd6dbba907f1, oracle identity aff0d9f988f4789263ffae7fa2c6e3f8360455087bc9f3ba30dc16dc500cab7f under schema 39 on 08ffd5e7eabe311856d47898cec7684ee65ece2a, using Owner standing delegation, not personal Owner approval. Record and select this C27 in our worktree with a scoped receipt and verified native reproduction following the C26 process. Approval applies only to this verified preview and its source readings, on 2026-12-24 Pacific.

The same message assigned the work as follows.

The recording session owns:
- the `review-15d-m1/recording-c27/` packet and this receipt;
- applying the schema-39 patch;
- the selection and ingestion files and the new oracle;
- the consequential schema and recording tests;
- the status and generic private-input instructions of `review-15d-m1/native-c27/README.md`.

It also set these limits:
- certification and capability (`capability.py`, `CERTIFIED_RELEASE`), AC1, the inventory, the runtime, the ADR and the player/GM tests belong to peer sessions, coordinated through `.claude-pr/m1-styles-scratch/record27.md`;
- prior packets and existing records are preserved byte for byte; no mass regeneration;
- worktree selection only: no Git writes, network, PR, installs, mapper work, other agents, publication or activation;
- the native reproduction is the run the user made in this checkout (`--dry`, then the full build, then `delta_check.py`, all passing; report `915e265401e1846a3f8005ca0adcd095cd11c35ffa72c43c9da2e276428dc4ae`). It is reused here and not rerun.

## What was approved

Codex's approval covers this verified preview and its source readings, at base revision `08ffd5e7eabe311856d47898cec7684ee65ece2a` on branch `crd-15d/m1-reaction-choices`, under schema 39.

C27 types 9 facts on 9 components: the seven Parry Reactions (Bandit Captain, Erinyes, Gladiator, Knight, Marilith, Noble, Veteran Warrior), the Sphinx of Wonder's Burst of Ingenuity and the Marilith's Reactive.

Schema 39 (`review-15d-m1/native-c27/schema39.patch`) lands in `src` with the recording.

## Exact approved identities

Codex's sentence names the reviewed preview, the oracle identity, schema 39 and the base revision. The rest of the table is the recording session's own record of the packet that produced that preview, as it stood after the native run. The packet was never committed, so these are its on-disk SHA-256 digests, which the recording checks before it runs.

| | |
|---|---|
| Reviewed preview (Codex) | `e68703b42d60ffa6941b5d65743b8d025cf3f90750b921a5ca37cd6dbba907f1` |
| Oracle identity (Codex) | `aff0d9f988f4789263ffae7fa2c6e3f8360455087bc9f3ba30dc16dc500cab7f` |
| Base revision (Codex) | `08ffd5e7eabe311856d47898cec7684ee65ece2a` |
| Packet report `reports/c27-preview.json` | `915e265401e1846a3f8005ca0adcd095cd11c35ffa72c43c9da2e276428dc4ae` |
| Delta report `reports/c27-delta.json` | `6238bccf67de08f225c1b1335bdc0ede2529aed982c0e36e9f218076491a1a9a` |
| Builder `build_c27_preview.py` | `3fc89785ff351ec0e460bcfb260bfce4b9f9574526d856507668413ac26d0097` |
| Delta check `delta_check.py` | `dd943c7bf05cd325c2a4a2308de7151c27176f39bd35160999c1069c9fbb68bb` |
| Schema patch `schema39.patch` | `e14b0f4aecde9de0b0946c9e8da48ffd39347aeaa963eb442e0b23ca241fe6ec` |
| Raw C27 `native-c27/candidate/c27.json` | `f5f9b52fd1239b14dced86fb5742165c93b87cf9a4df35f889b880568a9b9d25` |
| Prior: recorded C26 | `66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440` |
| Projection | `25e1654b-2db5-5d8a-b340-f0a060407f29` |
| Projection payload hash | `d80a8a4b3f6e5b30d8e1378e4de51fde0118e7125f871bac41100ffef3ba12a6` |
| Schema | `5d-representation-schema-39`, `439ea11180c3d63339a87cb67236e763e1d623749315a20883a1aa5854e70171` |
| Lift | `5d-lift-schema-38-to-39` |

## Approved proposal

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` | `e06a5cc7b069ba3b2ec904d773ceb927540419b1a2f7403cd801ccc45d1cfb11` | `d26257da94534fbe1a628dde78dcc8c115e2829d84b0b466819cf11568f5a0fb` |

## Proposal it replaces

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `monsters` (C26) | `7120c62e45e3d6d45052b930ac7124c89e7b7c31729a107febb28e7e14ebe71e` | `a3d5e3c97b9bce7982af5580425fb18aa5f877f84d7c4bca0e9dcffd6f3a41da` |

## Summary (the recording's rule quotes it)

types 9 facts on 9 components: the seven Parry Reactions (Bandit Captain, Erinyes, Gladiator, Knight, Marilith, Noble, Veteran Warrior), the Sphinx of Wonder's Burst of Ingenuity and the Marilith's Reactive

## Permitted

- Landing schema 39 in `src`: exactly `schema39.patch`, the four ingestion files.
- Recording the C27 successor on the unchanged recorded C26 successor under schema 39.
- Selecting the recorded C27 successor in this worktree.
- Tests of recording and affected ingestion.
- Verifying native reproduction and publication in a private store copy.

## Not permitted

- Git writes (commit, stage), pushing, merging to `main`, production publication, deployment or activation.
- Rewriting the approved packet or prior oracles.
- `capability.py` versions, governing pins and `CERTIFIED_RELEASE`.
- AC1, inventory, runtime, ADR, frontend and player/GM test edits.
- Other agents.
- Milestone 2 work, acceptance, or closing #231.
