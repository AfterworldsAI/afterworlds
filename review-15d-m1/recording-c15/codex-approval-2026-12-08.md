# CRD Issue 15d (#231): Codex approval of C15 for recording

Recorded by Claude Code on 2026-12-08.

**Who approved.** Codex reviewed and approved this exact C15. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, given in the Owner's own message of 2026-12-07 (quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval sentence, as supplied in the Codex handoff of 2026-12-08:

> Codex approves C15 at 7fa8d9561ddfe0e76c77f1aa85a2b862de2d9215 for recording under schema 27, preview SHA-256 831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1.

The rest of the handoff is Codex's implementation instruction, not the Owner's words and not part of the approval sentence.

Approved: commit `7fa8d9561ddfe0e76c77f1aa85a2b862de2d9215`, on the preview branch `crd-15d/multiclass-prerequisites` and the head of the recording branch `crd-15d/c15-recording` when this recording began. The later preview-branch commit `39a217bc` is not part of the approval. The approved commit holds the schema-27 code (`f62b744f`), the raw candidate `review-15d-m1/candidate-c15/c15.json`, the native SIMULATED packet builder `review-15d-m1/native-c15/build_c15_preview.py`, the independent delta check `review-15d-m1/native-c15/delta_check.py`, and the pinned reports `review-15d-m1/native-c15/reports/`.

What the approved commit contains (Claude Code's description, not Codex's words): the 13 facts of raw candidate C15 as its `c15.json` states them, in two batches:

- `classes`: 12 `class_primary_ability` facts, one on each `classes.<class>` › `core_traits`;
- `character-creation-foundations`: 1 `multiclass_prerequisite` fact on `character_creation.multiclassing` › `prerequisites`, which moves `prose_bound` → `mixed`.

The candidate README lists source readings as "not decided here": how a printed "or" row meets the rule (kept as `any_of`; the preview's `or_reading` cases), "and" rows as `all_of`, and the scope of "current classes". Recording types the printed connectives only and decides none of these readings. Representation schema moves from 26 to 27; the verified lift `5d-lift-schema-26-to-27` is recorded.

Exact approved identities:

- Preview oracle file SHA-256 `831dd70cc27987657bcfce01f020bf5851d2e360bfeecdf385a50eb0a8abdeb1`.
- Oracle identity `817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6`.
- Projection `82d3eacc-a0b8-5110-98eb-d747789e942b`; payload hash `c0abb944736bbbd5207babe6e74e108018f13a52190632ed0804694a080dc1d0`.
- Schema `5d-representation-schema-27`, `66c262b0cb9b9ddcb1135c48c521279e0b00f3a5b0666ab1b920f5210072bf9c`.
- Raw candidate `c15.json` SHA-256 `658afc8ef8c88f959a6006246c46b8699aabe8264bd02af549ed4788b265c318`.
- The `classes` proposal: identity `a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581`; rendered SHA-256 `52e9acde99a2107edd9956b0cfb13a95a8222fb7939ddccda5113866dfd0dbe7`.
- The `character-creation-foundations` proposal: identity `af2a47b655c34aca1f916f4626eb5a41dd3a347f42a2a704db89e4f6fd5cfb80`; rendered SHA-256 `4aadfa18124bd4079c4d1b0dd82556c670ced1eaa4b800797a883ec1062611cf`.
- Packet builder SHA-256 `16eb65ce38466d3bcdbd820ce0fd58be62d63e998cfce7f5dd6910c34d41eb35`; packet report `reports/c15-preview.json` SHA-256 `504b3568d1017d6f81972e79681f6f29152e4c1a0bdc75d47ebce7e0854240fa`; independent delta report `reports/c15-delta.json` SHA-256 `3716a37c76ab79df9c893ff4e75bc23569d4121c9dc5457cd6e4aff7a5d1ea79` (check script `delta_check.py` SHA-256 `adb3121ee0fe3a8cc930dab22c5bf4f0d31193d2bccb912cb1861daecefab23b`).

The accepted packet is reused as is. No post-approval rerun of the packet builder is part of the approval.

Permitted: recording the C15 successor on the unchanged C14 successor (`dfbf56ea0e2c9b1f0f0240dae5bf069622f2c0e8bc8bdf9e6589158f082b015e`) under schema 27, selecting it, and recertifying the affected behaviour. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: pushing, merging, publication, activation, live deployment, shared-runtime changes, recording S1, player or mapper runtime feature changes (any reader of these facts), deciding the `or_reading` as product policy, or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C14's bytes and earlier acceptance receipts stay preserved.
