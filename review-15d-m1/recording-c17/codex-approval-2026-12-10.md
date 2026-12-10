# CRD Issue 15d (#231): Codex approval of C17 for recording

Recorded by Claude Code on 2026-12-10.

**Who approved.** Codex reviewed and accepted this exact C17. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, given in the Owner's own message of 2026-12-07 (quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`):

> You can approve future recordings of verified SRD data.

Codex's acceptance sentence, as supplied in the Codex handoff of 2026-12-10:

> Codex ACCEPTS C17 revision 2 preview SHA-256 c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3 for recording under schema 29, Owner delegated approval of verified SRD data.

The rest of the handoff is Codex's implementation instruction. It is not the Owner's words and not part of the acceptance sentence. The handoff also names the native report `2270d199c7f400bf2346304857c51e59e3e80a1e2cd6a49371bd5bb8332d3f2d`, the projection `e43087f2-c27a-5508-83e5-9b1fd6081252` and the schema hash `ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd`, and states that the packet code is at `1f109196`.

Accepted: the revision-2 packet. Its code is commit `1f10919685cc99da9a9ba2756cafcaf3e962b192`, and its receipts are commit `4b2667ce937055418895697b577f3e6ead6d3957`, both on `crd-15d/primal-rage-play`. The recording branch `crd-15d/c17-record-and-certify` starts at `4b2667ce`. The packet holds:

- the schema-29 code (`a5565a5f`);
- the raw candidate `review-15d-m1/candidate-c17/c17.json` (revision 2, `e5be140a`);
- the native SIMULATED packet builder `review-15d-m1/native-c17/build_c17_preview.py`;
- the independent delta check `review-15d-m1/native-c17/delta_check.py`;
- the pinned reports in `review-15d-m1/native-c17/reports/`.

What the packet contains (Claude Code's description, not Codex's words): nine facts on four Barbarian components of the `classes` batch, as raw candidate C17's `c17.json` states them:

- Rage's Bonus Action entry;
- its uses, counted from the Rages column, with their rest recovery;
- Strength Advantage on checks and on saving throws;
- its duration to the end of the next turn, early end, extension and 10-minute cap;
- Primal Knowledge's Strength option for five skills while raging.

Representation schema moves from 28 to 29, and the verified lift `5d-lift-schema-28-to-29` is recorded.

**Addendum, carried.** `review-15d-m1/native-c17/RAGE-NOTES-ADDENDUM.md` ships with this recording, bound by its SHA-256 in `codex-approval.json`. It does three things:

- It corrects the candidate's note that "A Barbarian has no spellcasting in the SRD". A multiclassed Barbarian can cast when not raging; only a raging character can't cast or maintain Concentration.
- It carries the handoff's statement that rest recovery is in #231 scope.
- It carries the Owner ruling the handoff relays: the GameMaster supplies elapsed time across exploration and combat, and code enforces the ten minutes.

The pinned candidate files are not edited.

Exact approved identities:

- Preview oracle file SHA-256 `c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3` (45,972,575 bytes).
- Oracle identity `b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d`.
- Projection `e43087f2-c27a-5508-83e5-9b1fd6081252`; payload hash `f9deee91e415bcd3b8f1841aad9a117069c35a193762dc4bbc2c61d58c836baa`.
- Schema `5d-representation-schema-29`, `ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd`.
- Raw candidate `c17.json` SHA-256 `0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd`.
- The C17 `classes` proposal: identity `8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22`; rendered SHA-256 `b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2`.
- The proposal it replaces (C15's `classes`): identity `a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581`; rendered SHA-256 `52e9acde99a2107edd9956b0cfb13a95a8222fb7939ddccda5113866dfd0dbe7`.
- Packet builder SHA-256 `fd9c9316f2a0b8053a23bee4eaf689010e0216860f9b6e653d2c8cef5378bb70`.
- Packet report `reports/c17-preview.json` SHA-256 `2270d199c7f400bf2346304857c51e59e3e80a1e2cd6a49371bd5bb8332d3f2d`.
- Independent delta report `reports/c17-delta.json` SHA-256 `cd47e1ee51df051e49023a74ec8775d6b16341005957d372ddc21511867c0186`, from check script `delta_check.py` SHA-256 `4008b97d334f63cb9392bcf44c0dfacedd181e6f40e9e64f8a7e760f9e16c94a`.

The accepted packet is reused as is. No post-approval rerun of the packet builder is part of the approval.

Permitted: recording the C17 successor on the unchanged recorded C16 successor (`6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5`) under schema 29, selecting it, recertifying the affected behaviour and verifying publication by the C16 procedure in a private store copy.

Not permitted:

- pushing to an external shared store, or publishing to one;
- production activation;
- merging to `main`;
- live deployment or shared-runtime changes;
- recording S1;
- any runtime reader of these facts in this recording (the Rage runtime is integrated separately; see `README.md`);
- closing #231.

Gameplay credit stays subject to #231's separate proof and playtest requirements. C16's bytes and the earlier acceptance receipts and oracles stay preserved.
