# Codex approval of C28 (CRD Issue 15d, #231 M2)

## Who approved

Codex approved C28 under the Owner's standing delegation. The Owner did not approve C28 personally. The Owner's own words of 2026-12-07 (`review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval was relayed to the recording session on 2026-12-30 (Pacific). These are Codex's words, recorded verbatim, not the Owner's:

> I, Codex, approve C28 preview SHA256 e5bc63b33351ddecbce218e8370f0e270ea6cb8ea8cf8c03d1208d38293c0582, oracle identity 2b0287d389f3ca24d15be53ac7437c41678ba94fcbd6bab3e173ae8f3a001688 under schema 40 at b9850449a01771832dcb7f6d463fd16a7355d1e0 on 30 December 2026 Pacific using Owner standing delegation to record verified SRD data. Record and select this C28 locally with scoped receipt and native reproduction per C27. Approval applies to the verified 270 facts and 14 groups of qualifiers only. The mistaken statement that creature senses were already typed in C27 is excluded and corrected in C29. This is not personal Owner approval, publication, activation, acceptance of gameplay or authority to merge.

The same message assigned the work, verbatim (a text block, not a quotation: the guard quotes only the delegation and the approval):

```text
Own recording-c28, apply schema40 exactly, consequential ingestion/selector tests, oracle and supersession, status documentation and receipt. Native raw report a7a86bb84366918b313b0aa57f272eff92d1be0c27bd56a2782d65375b7ac5c4 on f13b049b retained with supplement 3104ae406ba5f2f3b6806b35180ee86ee5f6a86fdf5b457713f18159202621fb (all assertions passed) and delta 75f88453df4b1eacd6eea84ce6af70f6d24b6ea6b7f60e3bca9261dc011b4e98. Preserve exact bytes, no repeated 4h preview. Use all three checks together, be explicit about supplements. Delta script canonical LF yields identical report. Fix stale packet docs and narrow .gitattributes -text -whitespace for this exact generated schema40.patch per c25 precedent. Verify targeted. Write .claude-pr/m2-senses/record28.md with progress, exact hashes for subsequent C29 and notify via progress file. Do not alter C29 or certification pins. Keep peers work intact. No edits private inputs or live data, no baselines, git writes, commits, push or CI. Preserve previous worktree rules.
```

Branch `crd-15d/m2-martial-party`.

## Scope

The approval covers the verified 270 facts and 14 fact-qualifier entries only. **Excluded:** the C28 candidate's reading `stat_block_senses_format_only` ("Each stat block's own senses and Passive Perception stay its C27 facts"). It is wrong for the named senses and is corrected in C29. It lives in `candidate/c28.json` and `candidate/reviewed.json` only; the preview and the recording do not contain it, and neither candidate file is edited.

## Native evidence: three reports, used together

The builder's own asserted report (`reports/c28-preview.json`) was never written: the full run on `f13b049b` wrote its raw report, then failed two of its own assertions on a wrong needle and a hash that ignores qualifiers (`native-c28/BUILD.md`). The evidence is:

1. the raw report, labelled SIMULATION;
2. the SUPPLEMENT, written by `verify_c28_report.py` only after every original assertion passed with two proven substitutions (the six one-fact drops, natively, and the selection sets as exact sets). It is a supplement, not the builder's report;
3. the independent delta report: "all checks passed".

Codex states that the committed, canonical-LF `delta_check.py` yields the identical delta report. `BUILD.md`'s `f30a35f6…` is the same script with CRLF line endings. It was not rerun here.

## Exact approved identities

Codex's words name the preview, the oracle identity, schema 40, the commit and the three reports. The rest is the recording session's own record of the committed packet, which the recording checks before it runs.

| | |
|---|---|
| Reviewed preview (Codex) | `e5bc63b33351ddecbce218e8370f0e270ea6cb8ea8cf8c03d1208d38293c0582` |
| Oracle identity (Codex) | `2b0287d389f3ca24d15be53ac7437c41678ba94fcbd6bab3e173ae8f3a001688` |
| Approved commit (Codex), HEAD | `b9850449a01771832dcb7f6d463fd16a7355d1e0` |
| Native run's commit (Codex: f13b049b) | `f13b049bfe93f9b49f1e8ca37bf1190d6bd9cb03` |
| Raw report `reports/c28-preview.unasserted.json` (Codex) | `a7a86bb84366918b313b0aa57f272eff92d1be0c27bd56a2782d65375b7ac5c4` |
| SUPPLEMENT `reports/c28-supplement-a7a86bb84366.json` (Codex) | `3104ae406ba5f2f3b6806b35180ee86ee5f6a86fdf5b457713f18159202621fb` |
| Delta report `reports/c28-delta.json` (Codex) | `75f88453df4b1eacd6eea84ce6af70f6d24b6ea6b7f60e3bca9261dc011b4e98` |
| Builder `build_c28_preview.py` | `1dfa893ecb8547c87ecdc10687de7cf69d64256d4419619c6a2aac8951767b0e` |
| Verifier `verify_c28_report.py` | `cdff8fcbaa87f245c8c6d2d43cd0988aa5405a5e05ea614a91128ebc5a67123c` |
| Delta check `delta_check.py` (committed, LF) | `255f71ab22f57b1f1ee820340e0f4cff0841f038deb07056cc08534e6cdba087` |
| Schema patch `schema40.patch` | `67c4829816f2c61e31efa4b95ade0d27fad90e57fcff9614f87cf2b008064f38` |
| Raw C28 `candidate/c28.json` | `8f67d58055e9d4119354b9978670e032549647ca0159316f2eb0b1fff91872f7` |
| Prior: recorded C27 | `919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b` |
| Projection | `23788f18-67cd-53aa-97e4-139bf47a3a4d` |
| Projection payload hash | `094c28af3f4daec5f42bcad67f2a5af7c01be69e63eb6025bb8bffdee9e3c117` |
| Schema | `5d-representation-schema-40`, `c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd` |
| Lift | `5d-lift-schema-39-to-40` |

## Approved proposals (anchor order)

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `conditions-pilot` | `f9ce59b73e68d2f4071f46cb48b407eb8346dfab969c95bf8997c06c5fc972f4` | `b328dbab5fef7a5a697b5b97eac23c57ac75c1f806bdc9844b6d009d7b216abe` |
| `reference-closure` | `e0190c9f05f0fc328c5012e5c2c0a2612a5a9664caf87a5662413f370bc1c25d` | `4b4d1cb90a890e5d62cb44f011cbd634147f2157fc442d40f4cf2c8a0503ddac` |
| `movement-closure` | `974adb36bb634f531b8163a6a2ceb56a0e5635fb55ce2d504470f65baccb1626` | `28016318fe1432f62855fdefd20586c6cf695edfbbb2188310fb882cdf487839` |
| `core-play-dependencies` | `e357ba12f7bb96e547fd6f1c6f7455c318535b1005121ec84fa722b78c00d152` | `9906348ed0a8e5065acafa7fb274c27e41cfd74ba6e982729795d91a8c954165` |
| `rules-glossary-completion` | `b8ca1cea97bed2ae7cdda4c772465259a4b8c173a6d78edd82f55c90ec8e2e98` | `bce0ec9b98bb0b99e311f19dff1a2ef8fc5d04d93152a05e2bbd50dccb8a9ce0` |
| `core-play-completion` | `e749e5e42ab7374ac614f422f37dddfd13cea2ff7bfafd4080043f3d5a9456f4` | `4fe6d8345c4f43c53b1211ccf5ec60cd56d5eb587ac980ae431f01f935de5422` |
| `equipment` | `5c9283b2e2bdcbd93fcf8ed5db78edd07342725bb817b881ab482726351ec6b0` | `c91bb37ad918790e21acee92caed02c1361cccc1245a42755d1de2c56759dc9d` |
| `combat-damage-breaking` | `b818256ddd762ea4f2ec22a8c0d82ee127e53a91d14ef607e3fed76c78cc55f4` | `9570cd2a07f4b26a414b56b0bf43c61c6885bc87bfd250bf5f8a424cc7148800` |
| `actions-pilot` | `e4a78372def0b07054c874d9924572221ff0cbd5da7ddce36a967ddfe9e9bee2` | `3e30188ad9bbd3186eb7f9f7a16ec649231a8c8ca54630e8abf85693b525cc6f` |
| `checks-actions-rests` | `2c1ad9ceb99be72348d802b0c91226cb160c976482e20f7d3353b7b6fd9dedb4` | `f4b827842b241d89b994a0e906d330e318537b7482808e4929732616bfda094e` |
| `character-origins-feats` | `f9558f1c30540ff122b343ebbad6135a23c6772791d1fb0fd15265941f43483f` | `6322a78b9a340fd92666f18c39872af62b475cf47feb8d0e62f47209626b9aa8` |
| `classes` | `a8040dc53e91a1c4fef960f5243c80d5f1711e39a03e5d6d4b5f90499ba69e33` | `2ff2aa3555a17cf5dd12e6e97ae9a3f74b6965cf900c344beb549ee7a460f866` |

## Proposals they replace

| Batch | Proposal identity | Rendered SHA-256 |
|---|---|---|
| `conditions-pilot` | `cb758b9991e8a7ad859091d8d418f2204dd3a8f0eb9bc7c15fb28cf09c2b37fb` | `c1929b0a3a341ca84f1d5f4c5f7de3b9bcb0afb38e52edf92c4c464d5dc865d7` |
| `reference-closure` | `c4a017a7909ae1198844b1117fe45c06b08b5d2ac04ee72f5f1db69be647d000` | `14cf46bf3f9abb755c938653965fae5f2c41f06295dd5b7ec319b0d0bf4f3b75` |
| `movement-closure` | `ba2bae69724d8948e2195ed5a0fca90132c984bcce47445d5276fb25002f238a` | `db162c5e84ae542bc376e365b978d058e79bf74e4c1eecf76e67d269a77c7dd3` |
| `core-play-dependencies` | `bff0773c8f2bd790265a229eafc31f03f2b920cbef7e792291f3c9750b57b037` | `6fcf0bce229b81a18451bd3093b6c972c118aaa8b50d65056b3b2e22b1cfc4be` |
| `rules-glossary-completion` | `38dc2df713e64a8da6a7713f19b4ecb4ce58fbd47303de2c68d2b9195b2db34f` | `d184f15cfbe9e2d30fdc611f5030527d9e8c31261273842babd5f71a9ce9b2ec` |
| `core-play-completion` | `a9330308d5905b1ab6c296d34b149c2bf95332b91e5a7c75e94c6c50a33becb6` | `dc94ebd7f782a1a5532f2cc3868e1ea226467de186ea49f69714f6b7e453f6f8` |
| `equipment` | `b8c65454cae97f82cdb96c857aad84c70ba8c78e96fa24f1e95e89360e144a76` | `5eb398b632b8dc226c22136df14e0b140408f27c5754ffbb115b7ccfba52c2ab` |
| `combat-damage-breaking` | `132778a77a6b23d8f3af695bb8fa8fb59606f994602bdf544f39e77300102ae7` | `b03a21245759f961be3bb212d5a26d2ec076a56a54402ce2d39ec60084bafe61` |
| `actions-pilot` | `30f0358b885ab002db2061bff30d4aa3190d360751a8beddf7b7655e3861c988` | `42d69d97108d9db892c021d96307a88e5e172dfce76a209b08b2e481c58e4781` |
| `checks-actions-rests` | `404efcc46db6dc641cb9f67058e5a0e69fc46879e750634149cb4a24bfa79cdd` | `b8530841447b4ce215a47320dce45bb439f423e2502480876ed7751c0696dfc0` |
| `character-origins-feats` | `ea68ce34859c4cd3136ba3ec7230b8a5226268e708c9ee3c321cae2aff2e79da` | `2eb8bf2954d5b7413f52bdfa70ccb840c417c915f2c726a992b297379d6af360` |
| `classes` | `141320dcfc174877baf2e2e733904cf641246010b462ead8f34074f8b182359c` | `4eb51724573877dc03041f5d777342cd1d5ff9b92236787ce8a39641a269a3bb` |

## Summary (the recording's rule quotes it)

types 270 facts on 180 components and adds 14 fact-qualifier entries on 13 components, across 12 batches (schema 40)

## Permitted

- landing schema 40 in src: exactly schema40.patch, the six ingestion files
- recording the C28 successor on the unchanged recorded C27 successor under schema 40
- selecting the recorded C28 successor in this worktree
- consequential ingestion and selector tests
- verifying native reproduction and publication in a private store copy
- status documentation, the receipt, and one .gitattributes line for schema40.patch

## Not permitted

- git writes (commit, stage), pushing, CI
- production publication, deployment or activation
- acceptance of gameplay
- merging to main
- rewriting the packet, its reports or prior oracles
- a repeated native preview
- C29 and certification pins (capability.py, CERTIFIED_RELEASE, test_certification*)
- edits to private inputs, live data or baselines
