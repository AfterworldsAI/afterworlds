# CRD Issue 15d (#231): Owner acceptance of C13 for recording

Recorded by Claude Code on 2026-12-07 from the Owner's words, relayed in the task that assigned this recording:

> Accept C13 at 822b6540 for recording under schema 25 and recertify the affected behavior.

The same task named the approved native preview by its file SHA-256, `ceea2a2cddaad69fd4a2ecc1db249694885d65b24714a2f2cc3b8e699f9acd7e`.

Accepted: commit `822b6540b9efc03d73c7c7bdf851bb7090041c6f` on branch `crd-15d/c13-native`, holding the native SIMULATED packet `review-15d-m1/native-c13/`, the raw candidate `review-15d-m1/candidate-c13/c13.json` and the schema-25 code (commit `34cd6af2`). The packet and `c13.json` are byte-identical at the recording head.

This accepts the 43 Hit Point maximum facts of raw candidate C13 as its `c13.json` states them, on 18 components in three batches, with the readings the packet states: the 33 other "Hit Point maximum" clauses left as prose, and the Owner Decision of 7 December 2026 (`../native-c13/OWNER-DECISION-2026-12-07.md`) that the minimum of 1 after the Constitution modifier governs both the rolled and the fixed later-level gain. Representation schema moves from 24 to 25; the verified lift `5d-lift-schema-24-to-25` is recorded.

It does not answer items D2 to D5 of `../candidate-c13/DECISION-EVIDENCE.md`. They stay open.

Exact accepted identities:

- Preview oracle file SHA-256 `ceea2a2cddaad69fd4a2ecc1db249694885d65b24714a2f2cc3b8e699f9acd7e`.
- Oracle identity `f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c`.
- Projection `9b87c94e-e818-5e4f-9e2a-04f0271c427f`; payload hash `bfa9f2082b2d99ed4781f0c8942f4dd15aa787f9ad3761ec29515af0b6e51d8e`.
- Schema `5d-representation-schema-25`, `caf9008415394e8aeb559e24a4f54a0da8308f2c44002a3542bccda94c57c99e`.
- Raw candidate `c13.json` SHA-256 `d0b0bb4c92f4a20b3b2af350c2b729b75dd95cdefec666cdde5fda2479710221`.
- The `character-creation-foundations` proposal: identity `5caebb52676ff969450c785a9e4120375a9eddc3189e1465d35a15022ef1a5ae`; rendered SHA-256 `e4ef239cb59ff303fdc9ad748ed6f3ead7130e19755f58b4f00a116362f331ae`.
- The `character-origins-feats` proposal: identity `236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150`; rendered SHA-256 `2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1`.
- The `classes` proposal: identity `8755d637d7cd3faae5c6e09d642b4b3e22f0e70c07c73fc4026b500a3ea3225b`; rendered SHA-256 `99c619833937c0d871bead3668ee2c6646785945147099477e3bcc0b702baff8`.
- Packet builder SHA-256 `8ea7ec8ea5cfbc138d36360ac09e31b5fee719722255b5ad8fc8fc667e8843b8`; packet report `reports/c13-preview.json` SHA-256 `3ae3bc1e6d480c14285554aa425f99a9d8335a7b52312c3e92d083ff22679ee9`.

No post-acceptance rerun of the packet builder was made: the accepted packet is reused as is.

Permitted: recording the C13 successor on the unchanged C12 successor (`9feca7350006653deb6c022c5badacbf528e836c7709c7a432a553bd2fda44c8`) under schema 25, and recertifying the affected behaviour. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: pushing, merging, publication, activation, live deployment, shared-runtime changes, recording S1, new product policy, or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C12's bytes and earlier acceptance receipts stay preserved.
