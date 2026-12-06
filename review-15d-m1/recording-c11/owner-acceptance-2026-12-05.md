# CRD Issue 15d M1 (#231): Owner acceptance of C11 for recording

Recorded by Claude Code on 2026-12-05 from the Owner's words, relayed in the task that assigned this recording:

> Accept C11 at e7594a3 for recording. Have Claude Code CLI record it with schema 24 and recertify the affected behavior.

Accepted: commit `e7594a3aa5fa8bc5023642bded74cf1d1854e25a` on branch `crd-15d/m1-c11-preview`, holding the native SIMULATED packet `review-15d-m1/native-c11/` and the Owner Decision of 5 December 2026 (`OWNER-DECISION-2026-12-05.md`: D1 A, D2 a, and the ruling for both Splits). It is a review branch, not a PR.

This accepts the whole packet: the 336 creature Initiative facts, the 58 subclass feature gain levels and the 19 created-creature turn placements of raw candidate C11, representation schema 24 and its `5d-lift-schema-23-to-24`. The three printed Initiative readings the decision record leaves listed (Archmage +7 (17), Gray Ooze -2 (13), Invisible Stalker +7 (22)) are recorded as printed.

Exact accepted identities:

- Preview oracle file SHA-256 `78ff3c6ef9fae804d67d2cfe96e5dfd03e8d7d56654b18103ee865a83c894676`.
- Oracle identity `9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740`.
- Projection `b6f63629-5934-50cb-b5fd-169681743dba`; payload hash `278ea0c421717ec639c638f8ec2f5a40aa8cf9b3f07b4fb79904e7bfb76f8b44`.
- Schema `5d-representation-schema-24`, `59b5eee2cf35058905ed7f8664eb7430795daeba08e36f199b2fe4bab132f4f5`.
- Raw candidate `c11.json` SHA-256 `96fc4d7f200282337c7802e066255637d296aafac7780b53e870fa80a819d92f`.
- The five proposals (identity; rendered SHA-256):
  - animals `57442df9041428a59e44dfd72c19edde37a6a657b8dd8709cd2ddc82446068e2`; `26416b00fabeab51db1d6efbff20cb316beff81846c53a48e756dfc4b3b8b20c`.
  - classes `ad670f974e94dd70432c995972113606a43e6a988587231791a7a8efe6d4cf16`; `771948ad990807671777c9690d9dcb93b494018e5812cf44b6114507028b6637`.
  - magic-items `cde88861804a72672f21f084678150e39b93f0dd53a777a8be1ef2ae1b04aaac`; `bcb89f27efaf5b1e3e1f80dba544b01c07389e8d4bad603bf78d07ca49a89dd1`.
  - monsters `4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765`; `0074a60a67a841bb971f757d80794fe1b331121da7332372fdd6519c81e2dffe`.
  - spell-descriptions `e02aa0f1d7332afc4fd64e65f9d562cdc70e71d7b22cc72435cf13a0b49b8b47`; `397040778ee010d43892f7a4524a0f82149d7202788251290b6bffd34971b7cb`.
- Packet builder SHA-256 `534e808e6b9b203d8b498af074c774a46f9da24e5d9149cd6d7fe0a349b5f740`; packet report `reports/c11-packet.json` SHA-256 `d29803ae46c87e169bfe5b7f665efc598b6c2552a366a974a2041db0630db4fb`.

No post-acceptance rerun of the packet builder was made: the accepted packet is reused as is.

Permitted: recording the C11 successor on the unchanged C10 successor (`ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3`), landing schema 24 with it, and recertifying the affected behaviour. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: merging, publication, activation, shared-runtime changes, recording S1, or closing #231. Gameplay credit stays subject to #231's separate proof and playtest requirements. C10's bytes and earlier acceptance receipts stay preserved.
