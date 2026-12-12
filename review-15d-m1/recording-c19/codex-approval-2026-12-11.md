# CRD Issue 15d (#231): Codex approval of C19 for recording

Claude Code wrote this receipt on 2026-12-11.

## Who approved

Codex approved this exact C19. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, which the Owner gave in their own message of 2026-12-07. That message is quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`:

> You can approve future recordings of verified SRD data.

Codex's approval sentence, exactly as the handoff of 2026-12-11 relayed it:

> I approve C19 at commit 0087018d5bb8e7632cd5b1d1ebff9a12bf641328 for recording under schema 31 with preview SHA-256 d8415e0e4d78a98b307ae07fb0462eee8a19c0de437380f95371d84d44bf57a1.

The sentence is written in Codex's first person. The rest of the handoff is Codex's own words, not the Owner's, and it is not part of the approval sentence.

- **What Codex reports checking:** it independently ran the full C18 delta and the raw validator, and found the native report clean under schema 31.
- **What Codex asked for:**
  - record C19;
  - test, verify and recertify it on the real recorded C19, measuring the actual head (expected moved operations: `knockout_recovery`, `rest`, `stable_recovery`);
  - select C19;
  - update packaging and the relevant selector, certification and succession tests;
  - leave the accepted packet and the old releases as they are.
- **What Codex keeps with the peers:** the publication proof, runtime fixture migration, inventory and the remaining CI.
- **Limits:** no push.

## What was approved

The C19 packet is approved as it stands at commit `0087018d5bb8e7632cd5b1d1ebff9a12bf641328` on `crd-15d/rage-mechanics`. The recording is made on the same branch, on top of that commit, which stays intact.

## Exact approved identities

These are Claude Code's transcription from the committed packet, not Codex's words.

- **Preview oracle file:** SHA-256 `d8415e0e4d78a98b307ae07fb0462eee8a19c0de437380f95371d84d44bf57a1`.
- **Oracle identity:** `245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007`.
- **Projection:** `4b8a3123-4f46-55f8-9692-fa6e31a940ae`, payload hash `b3e751bf0d5384b42b114b880b7bdea0680344a7917b07306eb26871e938a173`.
- **Schema:** `5d-representation-schema-31`, `a7a29f4e1f8e55453fd4cf2cc365adcfb5d027ffe39f6a392754f5443e33234c`, recorded through lift `5d-lift-schema-30-to-31`.
- **Raw candidate `candidate-c19/c19.json`:** SHA-256 `14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d`.
- **Packet files:**
  - builder `native-c19/build_c19_preview.py`: SHA-256 `8af7f623998645b31ce8fe87b23377262f0bbf87e648255608a2d953a9f94236`;
  - report `reports/c19-preview.json`: `9c9c3c48007c3d4af31a722e32101a1d986dcc3ea85bf73c3fbe62a2e92abd08`;
  - delta report `reports/c19-delta.json`: `42690a9889a22c958050459f5e744bd87ef8d67a6994a3ffbe69f0a24ca93af2`;
  - delta check `delta_check.py`: `d75a36b20b542b61c743732f790814f082aa5b6bc5b2592d04f660675925b00c`.
- **Prior oracle (recorded C18), unchanged:** SHA-256 `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f`.

### Approved proposals

Each line gives the identity, then the rendered SHA-256.

- `checks-actions-rests`: `850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5`, `0d505a283611c9dd79ac8494730bf51aab6f050785c307ee93418f29f13a35f6`.
- `character-origins-feats`: `6f4d4c4e58d709d673fd2cf4eb0fad990ffabfb51dbbfe82658d4cd52465f34c`, `ef110cc40fdb86733323591bba87200cb6baf1df4c7f572bf446f418f331ba70`.
- `classes`: `de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49`, `88b54e94a58c3bb82b12d70531ac78c3e18a6d6f961186d99830515054dd4af8`.

### Proposals they replace

Each line gives the identity, then the rendered SHA-256.

- `checks-actions-rests`: `f459a65ded7f0f5eab59c6e57a357e8015efff973976aa17a89fb42c9422096d`, `b9be25d90ee4fb998b298059eed9158808660a90775451e82548ace8a4ba7fe6`.
- `character-origins-feats`: `236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150`, `2aa58b5ddc5d85c0640b08d823165ef2383bd8bb73ceb3685994f16228a578b1`.
- `classes`: `0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a`, `2ee172fc66397faba90e82ae306bc67d13bd5bedc87e8bea3ecdb900128bc728`.

## Permitted

- recording the C19 successor under schema 31 on the unchanged recorded C18;
- selecting it;
- recertifying the affected authority and behaviour;
- verifying publication in a private store copy.

## Not permitted

- pushing;
- publishing to an external shared store;
- production activation;
- merging to `main`;
- rewriting the accepted packet or older releases;
- closing #231.

Gameplay credit stays subject to #231's proof and playtest requirements.
