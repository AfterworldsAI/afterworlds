# Codex approval of C29 (CRD Issue 15d, #231 M2)

## Who approved

Codex approved C29 under the Owner's standing delegation. The Owner did not approve C29 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval was relayed to the recording session on 2026-12-31 (Pacific). These are Codex's words, recorded verbatim, not the Owner's:

> I, Codex, approve local recording and selection of the verified C29 printed creature senses only, 309 grants in 257 stat blocks, preview SHA256 c77e83740c7b8b5351d21a9ec9eda06b52857bb53897a962358e2174155ec6dd, oracle identity 45dd60b7435451ac28a0b497bc5f7e581b6631937f55f1905aead1a454e82e3e under schema 41 at b2bad9b25ccf2a8e70d901423c543b30ce393c07 on 31 December 2026 Pacific using Owner standing delegation to record verified SRD data. Combined evidence only: raw 85ba0d75f50e8b6a7478941d431f62ae8520f5c9b8ce6a18b79943b54a5bd967 on ec968d34 (C27 adapter, raw selection alone fails), supplement 69c741f4322427c5c67b19dabd265f9ad178c8f40ceef65c9e502da3d54707e1 on exact M2 C28 snapshot, independent delta 0988c66a27b1596684b69e1e3ca922bc60b4f0f7c8a334bbb5dd8a47861eaf50. Codex independently matched the supplement selection and verified all 46 operations with S1 on C28, 46/46 refused on C29, rechecked selection using the current working adapter too. This approves the data only, not the runtime adapter, publication, activation, gameplay acceptance or merge. It is not personal Owner approval.

The same message assigned the work, verbatim (a text block, not a quotation: the guard quotes only the delegation and the approval):

```text
You own receipt, guard and recorder. Write the approval under recording-c29 now, verify with guards and dry run the landing scripts. Raw report tracked in place. C16 renders unchanged. Gitattributes rule already present. Give Codex exact fixed SHA-256 of the scripts to run and command in .claude-pr/m2-rec29/progress.md promptly. Do NOT run recording yourself (I will run it on the isolated input copy), no private inputs or store reads, no edits to src or controls yet, no git writes or CI. No changes to native packet. Keep prior restrictions.
```

Branch `crd-15d/m2-martial-party`.

## Scope

The approval covers the data only: the verified C29 printed creature senses, 309 grants in 257 stat blocks. It does not approve the runtime adapter (`capability.py`, `CERTIFIED_RELEASE`, the certification pins), publication, activation, gameplay acceptance or merge. Codex runs the recording on an isolated copy of the private inputs; the recording session did not run it.

## Native evidence: three reports, used together

The builder's own asserted report was never written: the full run on `ec968d34` wrote its raw report, then its selection assertion failed, because `ec968d34`'s `capability.CERTIFIED_RELEASE` still named C27 (`25e1654b-2db5-5d8a-b340-f0a060407f29`). The evidence is:

1. the raw report `preview/c29-preview.unasserted.json`, labelled SIMULATION, tracked in place. Its selection alone fails;
2. the SUPPLEMENT `reports/c29-supplement-85ba0d75f50e.json`, written by `verify_c29_report.py`: every original assertion held on the raw report except selection's three certification lines, and the original `assert_selection` passed unchanged on the pinned M2 snapshot whose adapter certifies recorded C28. It is a supplement, not the builder's report;
3. the independent delta report `reports/c29-delta.json`: "all checks passed".

## Exact approved identities

Codex's words name the preview, the oracle identity, schema 41, the commit and the three reports. The rest is the recording session's own record of the committed packet, which the recording checks before it runs.

| | |
|---|---|
| Reviewed preview (Codex) | `c77e83740c7b8b5351d21a9ec9eda06b52857bb53897a962358e2174155ec6dd` |
| Oracle identity (Codex) | `45dd60b7435451ac28a0b497bc5f7e581b6631937f55f1905aead1a454e82e3e` |
| Approved commit (Codex), HEAD | `b2bad9b25ccf2a8e70d901423c543b30ce393c07` |
| Native run's commit (Codex: ec968d34) | `ec968d34fd33b95de1664fe73dbec57a35af7216` |
| Raw report `preview/c29-preview.unasserted.json` (Codex) | `85ba0d75f50e8b6a7478941d431f62ae8520f5c9b8ce6a18b79943b54a5bd967` |
| SUPPLEMENT `reports/c29-supplement-85ba0d75f50e.json` (Codex) | `69c741f4322427c5c67b19dabd265f9ad178c8f40ceef65c9e502da3d54707e1` |
| Delta report `reports/c29-delta.json` (Codex) | `0988c66a27b1596684b69e1e3ca922bc60b4f0f7c8a334bbb5dd8a47861eaf50` |
| Builder `build_c29_preview.py` | `fde96363d0ec848531b98f111aebacf5c76d96e7a4c4733311906bbfd979237d` |
| Verifier `verify_c29_report.py` | `22ffd70bc544767f68db14c750971810dc34a33edd7733fdc5392545d1292482` |
| Delta check `delta_check.py` | `c82065da1be57c23db836262fde109e667d58cdd29651be506112b698af50ba8` |
| Sandbox `sandbox.py` | `576c6ea75b799ad9c4b7eeeecf648c88a25cb8f0088bb3c8582674f5ac1ce42e` |
| Schema patch `schema41.patch` | `9470c90e5c3420bf7dd2d5bcb2bd0772d8162855784827fa0d4dfe726ca7272b` |
| Raw C29 `candidate/c29.json` | `434f172d25fb272d07a6a0f52fb34cf7b12af1e29a90fc076fbef9541a16b2cf` |
| Span leads `candidate/span_leads.json` | `bf6e820ec9b7982540fb349d55c8a08bda4b47ad6b3196baf1608a420b5780f3` |
| Prior: recorded C28 | `344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6` |
| Prior projection | `23788f18-67cd-53aa-97e4-139bf47a3a4d` |
| Selected `oracle.py` (raw report and supplement) | `b756e5581a1d6bd88a3866e87179694406dc719b20a7dda071ee3ea9defc3552` |
| Snapshot `capability.py` (certifies C28) | `addf274f02e7685adeaca7d7ef3029240410b93f706c89b6041918e9ba06aa9f` |
| Selection snapshot tree | `d23b7d01764a4004f71df020e270ce611c228d461b3da8f02e979bd29c7b7591` |
| Projection | `a79a4d5d-4490-53f1-8bd1-ae890ea198fa` |
| Projection payload hash | `ebb63e768fca409482cc80ca22742064ca68b859501179bb02a39a371979dbc6` |
| Schema | `5d-representation-schema-41`, `6dd5c8e09ee746ad28869393c2671a42b2c93db4108d6c8a60d579a94448f7b7` |
| Lift | `5d-lift-schema-40-to-41` |

## Approved proposals (anchor order)

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `spell-descriptions` | `b1aba321e2315ad8af0d6f5c6c8b98049645a59943df24fcf07905061724290d` | `73e378b3602813b29423149c3ad5566f6a34f0da1c021c5fe3418bdb31ee47b5` |
| `animals` | `60862351c1a95dc3973f32c4b9904034dba305df3a50d1f0be922a292e2998ab` | `dfab01591efdf60952795b6293629500e9ddd6feff2e2fba9369968e14ac72be` |
| `magic-items` | `0ca94d6413ac997d03c8a1ace451576b77e2aa6ff6d75b642c906a97b0f8ea1d` | `cf74c637ffa3ff759027f1c4ec6483161e925d903b49aca81a7c76a3f985a30f` |
| `monsters` | `607ae31ee491104802346149d615663afd30e6d37a31e83e43806feea917bb3e` | `513cce9867a74785b76ad087f513e83eeb5691a086da2cf61fc938cbc4c0d9e1` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 | Declared schema |
|---|---|---|---|
| `spell-descriptions` | `421092fa93310355f95d459385d6840fe64fde5613d4a6d7dc19e237cbb08a3a` | `3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d` | `5d-representation-schema-28` |
| `animals` | `5cd4afd2db45c3265db83b73e9b635a6d9efd82429bbb76ac4eef23d08af807b` | `c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6` | `5d-representation-schema-28` |
| `magic-items` | `73da17054257643daba3ecc76579a001ccc41d165f3a5802da0bfbe921deaee8` | `2fb0d9cc42b8f70ddcc97a64df83c991e05cf8ebf018c4079043419968832580` | `5d-representation-schema-36` |
| `monsters` | `e06a5cc7b069ba3b2ec904d773ceb927540419b1a2f7403cd801ccc45d1cfb11` | `d26257da94534fbe1a628dde78dcc8c115e2829d84b0b466819cf11568f5a0fb` | `5d-representation-schema-39` |

## Summary (the recording's rule quotes it)

types 309 printed creature senses on 257 stat blocks, across 4 batches (schema 41)

## Permitted

- landing schema 41 in src: exactly schema41.patch
- recording the C29 successor on the unchanged recorded C28 successor under schema 41
- selecting the recorded C29 successor locally in this worktree, with its consequential ingestion and selector tests and controls
- verifying native reproduction in an isolated copy of the private inputs

## Not permitted

- the runtime adapter (capability.py, CERTIFIED_RELEASE, certification pins)
- production publication, deployment or activation
- acceptance of gameplay
- merging to main
- git writes (commit, stage), pushing, CI
- rewriting the packet, its reports or prior oracles
- a repeated native preview
- edits to private inputs, live data or baselines
