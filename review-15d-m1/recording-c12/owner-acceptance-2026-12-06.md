# CRD Issue 15d (#231): Owner acceptance of C12 for recording

Recorded by Claude Code on 2026-12-06 from the Owner's words, relayed in the task that assigned this recording:

> Accept C12 at ea6e5e7 for recording under schema 24. Have Claude Code CLI record it, recertify the affected behavior, and fix the missing sunlight determination.

The same task named the accepted native preview by its file SHA-256, `fb7b9a5462d3905e8050a852133e96f33b1c7bc62d2689c1e777fd72c528f39c`.

Accepted: commit `ea6e5e7aa79930ce867d9375a55f59da3d021d76` on branch `crd-15d/combat-entry`, holding the native SIMULATED packet `review-15d-m1/native-c12/` and the raw candidate `review-15d-m1/candidate-c12/c12.json`. The packet and `c12.json` are byte-identical at the recording head. `candidate-c12/DECISION-EVIDENCE.md` and its README gained text after `ea6e5e7` (commits `fe887ca`, `10b87b7`); that later text is not part of what was accepted.

This accepts the three "while in sunlight" Disadvantage facts of raw candidate C12 as its `c12.json` states them, with its readings: the Shadow's Sunlight Weakness as one `d20_test` effect, the Vampire Spawn's and Vampire's entry "Sunlight" on `traits` (ability checks and attack rolls), and the 20 Radiant start-of-turn damage left as prose. Representation schema 24 is kept; no lift is recorded.

Exact accepted identities:

- Preview oracle file SHA-256 `fb7b9a5462d3905e8050a852133e96f33b1c7bc62d2689c1e777fd72c528f39c`.
- Oracle identity `11a613a5e846bcc18ec3f2259986db872123e71363731f1d5d1e949bcc92f444`.
- Projection `1093cf94-6d8c-5cf5-8573-ef7025bd6fa6`; payload hash `6180b7716b9809e7df471d3e4cde1a47e63dcb313dd0d84fdd5aff9f2174601d`.
- Schema `5d-representation-schema-24`, `59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5`.
- Raw candidate `c12.json` SHA-256 `7ee357028e901bcb276be0195afe90995b1d0c6ff052680519c8e5f0f44469b8`.
- The `monsters` proposal: identity `41e7e0ddbe1c4f9b05e95282a270ab4b075e9b1ff70959de202b05996d7279fe`; rendered SHA-256 `ac402ec0be70b367be85de0d14f671191ce0b35dab192e74e43c4c5b7524c93c`.
- Packet builder SHA-256 `e82514aef1102b87078d84e2db739faa2a69d2efb3059b381dc000c0d4433093`; packet report `reports/c12-preview.json` SHA-256 `c2be36d519472a69e3a04603c98c8624814488790a386347f3688f6beda72f24`.

No post-acceptance rerun of the packet builder was made: the accepted packet is reused as is.

Permitted: recording the C12 successor on the unchanged C11 successor (`787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af`) under schema 24, recertifying the affected behaviour, and fixing the missing sunlight determination. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: pushing, merging, publication, activation, shared-runtime changes, recording S1, or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C11's bytes and earlier acceptance receipts stay preserved.
