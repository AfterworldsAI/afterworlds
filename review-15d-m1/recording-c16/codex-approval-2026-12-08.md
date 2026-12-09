# CRD Issue 15d (#231): Codex approval of C16 for recording

Recorded by Claude Code on 2026-12-08.

**Who approved.** Codex reviewed and approved this exact C16. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, given in the Owner's own message of 2026-12-07 (quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's approval sentence, as supplied in the Codex handoff of 2026-12-08:

> Codex approves C16 at d51179ea676d847243fb2fca198528926baf104a for recording under schema 28, preview SHA-256 28ab5f747fd201cbd371084bcf761e641bb0eade471ca11a350739fd7778228f.

The rest of the handoff is Codex's implementation instruction, not the Owner's words and not part of the approval sentence. As Codex reported it there, Codex checked the native preview pin, an independent 336-profile inventory and the delta. Those checks are Codex's and are not re-verified here.

Approved: commit `d51179ea676d847243fb2fca198528926baf104a`, on the preview branch `crd-15d/creature-xp-preview`. The later preview-branch commit `263f4bb6` is not part of the approval. The recording branch `crd-15d/c16-recording` is `d51179ea` plus the merge `f2ffb5d0` of C15 audit fix `7b431e10`, which changes only `tests/ingestion/mechanical/test_subclass_refusal_at_authority_seams.py`. C15 stays the approved parent. The approved commit holds the schema-28 code (`aa335a0e`), the raw candidate `review-15d-m1/candidate-c16/c16.json`, the native SIMULATED packet builder `review-15d-m1/native-c16/build_c16_preview.py`, the independent delta check `review-15d-m1/native-c16/delta_check.py`, the pinned reports `review-15d-m1/native-c16/reports/` and the Archmage addendum.

What the approved commit contains (Claude Code's description, not Codex's words): the 336 `creature_experience_points {experience_points, in_lair}` facts of raw candidate C16 as its `c16.json` states them, one on each creature profile, in four batches in C15's anchor order: `spell-descriptions` 4, `magic-items` 2, `animals` 95, `monsters` 235. Representation schema moves from 27 to 28; the verified lift `5d-lift-schema-27-to-28` is recorded.

**Archmage addendum, carried.** `review-15d-m1/native-c16/ARCHMAGE-XP-ADDENDUM.md` (SHA-256 `98fe27b7f55a7909bac4afb3fe01e0c88f2b98448d91c153934c342c23d5b258`) ships with this recording. The Archmage's stat block prints 8,000 XP and that is its payout; the CR/XP table's CR 12 cell prints 8,400. Both printed values are kept, and the fact types 8,000. The frozen "undecided" status inside `c16.json` and `reviewed.json` is superseded by the addendum and not edited, so `c16.json` keeps its pin.

**In lair, not decided.** 27 stat blocks print an in-lair XP. Both printed values are typed (`experience_points` and `in_lair`). SRD 5.2.1 defines no lair, and nothing in this recording decides when a creature is in one or which value applies.

The candidate README's other source readings (CR 0 printing 0 or 10, the four reversed lines, in-lair equal to the next CR's XP, summoned creatures using their stat block's XP) are the candidate's, not Codex's, and stay as the candidate states them.

Exact approved identities:

- Preview oracle file SHA-256 `28ab5f747fd201cbd371084bcf761e641bb0eade471ca11a350739fd7778228f` (45,989,541 bytes).
- Oracle identity `7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a`.
- Projection `ef142713-f553-5673-8cc7-8317c0947081`; payload hash `02cecf774ea684925e974998fe87a1b0b5a66353219fc9664c4bc544fbfa62f1`.
- Schema `5d-representation-schema-28`, `bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d`.
- Raw candidate `c16.json` SHA-256 `98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e`.
- The C16 proposals (proposal identity; rendered SHA-256):
  - `spell-descriptions`: `421092fa93310355f95d459385d6840fe64fde5613d4a6d7dc19e237cbb08a3a`; `3f1876b71e57751e3584a2edcd4ccd92c18ab309635b532f4384f9b09bac1a0d`
  - `magic-items`: `9ac01e7d58034bc9a5a36e6a27074e0c728ddf9ac98439a7f3bed8b089f19dde`; `3ceccf5cbda9a145b38bd4faf97c35bfa40ee0dba77958949eac1c7e9531a4a0`
  - `animals`: `5cd4afd2db45c3265db83b73e9b635a6d9efd82429bbb76ac4eef23d08af807b`; `c717d2ef6b1839a723330bc63aa639a53ed2ebac1a08a6bb2dcd7a83fb97dae6`
  - `monsters`: `fef7951e573265916f2650e3d7942c50ce7b5b03e71f6d420889f58df7ff1b85`; `a263621947942fa8d1086e8ed48d2ad1be3682084175e863fee1af8702feb7cb`
- Packet builder SHA-256 `ff49936f9814ef53cf1028bf1dc1d21f93eaf7cbec09adeff3e584985bdf240f`; packet report `reports/c16-preview.json` SHA-256 `ec644eec99d416946993015ac9d59b958080dcce1f166ff035c41667d66992e0`; independent delta report `reports/c16-delta.json` SHA-256 `e5629736c79fbf8b8ac72d6104a479197d57f8ed42a45400065ee308ae040036` (check script `delta_check.py` SHA-256 `2a0086bc350f0f31e19baeaf0f9263f801d4e9a41eec2fca8a32c9868b6a9708`); C11 staging `stage_c11_proposals.py` SHA-256 `503d955ffe38c0ff454a2be4267d6e3c7c0353679c880d8f90070ba0dbb835e9`.

The accepted packet is reused as is. No post-approval rerun of the packet builder is part of the approval.

Permitted: recording the C16 successor on the unchanged recorded C15 successor (`f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595`) under schema 28, selecting it, and recertifying the affected behaviour. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: pushing, opening a PR, merging, publication, activation, live deployment, shared-runtime changes, recording S1, player or mapper runtime feature changes (any reader of these facts), deciding "in lair", awarding or dividing XP, or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C15's bytes and earlier acceptance receipts stay preserved.
