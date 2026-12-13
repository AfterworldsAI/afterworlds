# CRD Issue 15d (#231): Codex approval of C20 for recording

Claude Code wrote this receipt on 2026-12-12.

## Who approved

Codex approved this exact C20. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, which the Owner gave in their own message of 2026-12-07. That message is quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`:

> You can approve future recordings of verified SRD data.

Codex's approval sentence, exactly as the handoff of 2026-12-12 relayed it:

> I approve C20 at commit a7db4c3345a27c9df047c0d9aac0f5b76cfc15b6 for recording under schema 32 with preview SHA-256 4789da01eb84730270d4327e05ba04049d5ac0095afad2866f6eeee97d00518b.

The sentence is written in Codex's first person. The rest of the handoff is not part of the approval sentence and is not the Owner's words.

- **What the handoff reports checking:** independent verification of the six added facts, the delta, the 37 numbered checks, the 22 rejected mutations and the native report.
- **What it asks for:**
  - record, verify, select and recertify C20;
  - apply the selector and packaging migrations, including the active publication and XP pins;
  - update the manifest accurately.
- **What it leaves with peers:** the runtime and migration tests (`test_rage*`, `test_rest`, `test_relentless*`, `test_falls` and the related orchestrator and service tests) and `test_srd_inventory.py`.
- **Limits:** no push and no broad CI.

## What was approved

The C20 packet is approved as it stands at commit `a7db4c3345a27c9df047c0d9aac0f5b76cfc15b6` on `crd-15d/rage-survival`. The recording is made on the same branch, on top of that commit, which stays intact.

C20 types six facts: Relentless Rage's zero-Hit-Point save option, Persistent Rage's duration and early-end replacements and its Rage-use restoration, Feral Instinct's Initiative Advantage, and the Hit Point maximum ceiling on receiving healing.

## Exact approved identities

These are Claude Code's transcription from the committed packet, not Codex's words.

- **Preview oracle file:** SHA-256 `4789da01eb84730270d4327e05ba04049d5ac0095afad2866f6eeee97d00518b`.
- **Oracle identity:** `67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860`.
- **Projection:** `70905440-dfe9-593e-a927-e3cef67b3df0`, payload hash `7f5459352db2891cd5a53f59026a808c1898fe503fc20b98e091418e0f3127a1`.
- **Schema:** `5d-representation-schema-32`, `0019fd65c81f33b98a9519113907d3b7cf6b5175b4d88e8750229101db40ec25`, recorded through lift `5d-lift-schema-31-to-32`.
- **Raw candidate `candidate-c20/c20.json`:** SHA-256 `4ecaca8de003fe5ddde457da590069c1149c3a6a90db22d594f63bbdef36bd3e`.
- **Packet files:**
  - builder `native-c20/build_c20_preview.py`: SHA-256 `33bdee45ef3056747b46306ebc202d45db1bfa1277a5ef11aef66608ca16c94c`;
  - report `reports/c20-preview.json`: `8a8216df39477e30496498ee60ada4643cb5fb1ad131e8a79fa4618243710421`;
  - delta report `reports/c20-delta.json`: `a4da0be42f6e7de1fb645e392175badd23aae718bc3e9c811bfefd4d1511e06b`;
  - delta check `delta_check.py`: `b09c7b5a4475f19dee9bd16c36c7c689c7a35e1fc21cf431bfcaf67ce9f172cd`.
- **Prior oracle (recorded C19), unchanged:** SHA-256 `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7`.

### Approved proposals

Each line gives the identity, then the rendered SHA-256.

- `combat-damage-breaking`: `132778a77a6b23d8f3af695bb8fa8fb59606f994602bdf544f39e77300102ae7`, `b03a21245759f961be3bb212d5a26d2ec076a56a54402ce2d39ec60084bafe61`.
- `classes`: `423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee`, `26e551c95deefead1def9ae2dbafffe604f7677225fd5b77bbc171bd60b4ba3e`.

### Proposals they replace

Each line gives the identity, then the rendered SHA-256.

- `combat-damage-breaking`: `75ce69ce7e2e5da48743dcb24c066540b90bdf9a116ba84e78959759be5cea7d`, `b079df28332cb88ec6276a441c39709d5dfa0422ae8810a6aca3c695baee0ebd`.
- `classes`: `de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49`, `88b54e94a58c3bb82b12d70531ac78c3e18a6d6f961186d99830515054dd4af8`.

## Permitted

- recording the C20 successor under schema 32 on the unchanged recorded C19;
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
