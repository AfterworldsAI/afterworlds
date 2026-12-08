# CRD Issue 15d (#231): Owner acceptance of C14 for recording

Recorded by Claude Code on 2026-12-07. The Owner's exact message, as the Owner supplied it in the provenance correction of the same day:

> Have Claude Code CLI record C14 at ee894b31 under schema 26 and recertify the affected behavior. You can approve future recordings of verified SRD data. Keep reviewing 15d and stop only for a genuine Owner Decision or a merge-ready PR.

Correction: an earlier draft of this receipt quoted the Codex implementation handoff ("Implement and commit the approved CRD 15d #231 C14 recording from ee894b31 under schema 26, preview hash 94154f5d…") as the Owner's message. That text is the handoff, not the Owner's words. The handoff also asked to follow the recorded C13 procedure, select the new release, recertify the affected behaviour, update the source-to-play inventory, run the publication checks, and not merge or push. The successor recorded under that draft (SHA-256 `f1e0f53ee1c87e47b5323f0973cc51e1f70046ec67610cb7c68bc8fcd76e54ae`) carried the handoff's text in its acceptance rule. It was discarded before any commit and recorded again under this receipt.

Accepted: commit `ee894b31d10fc38fd664576d0a4285e5b62129c1`, the reviewed head of the preview branch `crd-15d/advancement-authority`, as published at `origin/crd-15d/advancement-authority`. No PR was opened for it. Later local commits on that branch, starting with `c0aea24f`, are not part of the acceptance. The commit holds the native SIMULATED packet `review-15d-m1/native-c14/` (builder and delta check at `449c1cd1139d44fbf7d3d28193eb83f2818d66c7`), the raw candidate `review-15d-m1/candidate-c14/c14.json` and the schema-26 code (commit `2232b2fc`). The recording runs on a separate branch, `crd-15d/c14-recording`, created from `ee894b31`. The packet and `c14.json` are byte-identical there.

This accepts the 20 Character Advancement facts of raw candidate C14 as its `c14.json` states them, on one component (`character_creation.level_advancement` › `character_advancement`, `prose_bound` → `mixed`) in one batch (`character-creation-foundations`), with the readings the packet states: the 33 Experience Point clauses left as prose, and its two scope choices (the Game Master's award authority stays prose; "level" is total character level, with the Multiclassing sentences left as prose). Representation schema moves from 25 to 26; the verified lift `5d-lift-schema-25-to-26` is recorded.

Exact accepted identities:

- Preview oracle file SHA-256 `94154f5d68e5209ea795897c0cebac303de90adf5d013e1389273f30f71a2f16`.
- Oracle identity `a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210`.
- Projection `0c04114b-1e10-5eca-807c-176a5e0c124a`; payload hash `a902c8738f06efc6b96be63c7345b1c0d5de0f3f50b03394f2f71f2d7f9fc867`.
- Schema `5d-representation-schema-26`, `af15dc5908b8ef2c076f4918112f175c067ccfca0264e3bb4617e1e7a2292948`.
- Raw candidate `c14.json` SHA-256 `225ba4b0821a2e522a9c4fe13d5a5d5be7bdaaafa48c72c6c1966575ec17749d`.
- The `character-creation-foundations` proposal: identity `019b80189ee7784ab3b4e8f23ba74a55ff4a9c57ca265261911a249849810a9e`; rendered SHA-256 `57d5c7a396780a8aa5176bf71126f8a9dde3b6af7701946452027f27580a1191`.
- Packet builder SHA-256 `7cff82ef5d82a24cf05205519b933bb5271662cb0dac729b0ebe566b35daca7d`; packet report `reports/c14-preview.json` SHA-256 `61c62df0d199534e2f1fd69341b9b83ad9b0cd2363f2b337a43c34d46cea18ae`; independent delta report `reports/c14-delta.json` SHA-256 `bfdc17e48669d3593fbd8b6c009e35f23c4fbf4a91405846229d22507663b3b2`.

No post-acceptance rerun of the packet builder was made: the accepted packet is reused as is.

Permitted: recording the C14 successor on the unchanged C13 successor (`61dd5661957c01d6688dfe85336a3f590817b7280be0f5ef7c74ab31a891b433`) under schema 26, selecting it, and recertifying the affected behaviour. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

The same message gives a standing permission for future recordings of verified SRD data. It applies to later recordings and widens nothing in this one.

Not permitted: pushing, merging, publication, activation, live deployment, shared-runtime changes, recording S1, new product policy (a runtime reader of the rows, any XP award), or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C13's bytes and earlier acceptance receipts stay preserved.
