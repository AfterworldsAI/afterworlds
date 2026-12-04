# #211 — Owner acceptance of the creature Speed update (C10)

Recorded by Claude Code on 2026-12-03 from the Owner's words, relayed in the Dispatch task that assigned this recording:

> Accept it

Accepted: the review copy on branch `review/c10-creature-speed-preview` at commit `b35f846050a93a61b47f0339f3e932c15d0b2962` (the native SIMULATED packet, `.claude/review-notes/issue-211-creature-speed/native/`). It is a review branch, not a PR.

This accepts the whole packet: the 606 creature Speeds on 336 creatures of raw candidate C10, representation schema 23 and its `5d-lift-schema-22-to-23`, and the succubus reading (Humanoid form: walking 30 ft., no Fly Speed).

Exact accepted identities:

- Preview oracle SHA-256 `b8dd7a3a51b8e22dcb78da3e1b265f03c87caff3b9a262c190f84ae7fdcf36b7`.
- Oracle identity `ae38e83c8718ee88cd4c2644d1b00f7e9b723cfa84d8e32c04b35fac39b2c0f6`.
- Projection `7670c4b3-6ec0-51a7-b4c4-481858459af5`; payload hash `618a06684cb32bcb6df14998d3f2992bb37d45cd325d8d45b1e55941192c427b`.
- Schema `5d-representation-schema-23`, `22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461`.
- Raw candidate `c10.json` SHA-256 `91cb481afddeb137b145a857d275882d0b61ed174c8370d7cdfad5187f99dac1`.
- The four proposals (identity; rendered SHA-256):
  - spell-descriptions `7233013a264d3d1588d747ac5e6e2b3ed6a1a82d7d1edc7a4e1b9d13e41a865b`; `bfca393667f054dc30594c7a58a7da919f58295ae09ab575b6e78f1e163d3019`.
  - magic-items `c1f2309c71fa7ffa3a859d45248bf419bc9c6647b4634400e9ed9387caa2ba50`; `0d1e5df71af2f954556acb20a552b7b0fd3b64299db86a9e1d0aea8c283568c3`.
  - monsters `6b0a66d7fe85af2365c35491ae8141fa6cd8150c0bfc4d5053339a4a8a01f877`; `4aa791847cb33d9909d9b558c37c6157199e6ff0c74fdec4814a18eaa3fa04c6`.
  - animals `6e2389500d55402f96796230d770e42d5d0646285c551d107adcdc236ec28bc4`; `c9e9c90b65b50914d1c59706aa06d694bef7484fa32f02440bb9bb4a8ea6b665`.
- Packet report at the accepted commit: SHA-256 `683f3d8b247739e6cbc02b689e0f8c8ec67560794245e58172075743c708739a`.

Evidence produced after the acceptance, not itself accepted: the packet builder was rerun on the recording branch (`main` at `2dc4454c` plus the packet) so that one builder produced all three reports and the sequencing proof covers all 22 executable operations. Every identity above came out the same. Rerun builder SHA-256 `b171346ce856e0dbcff45b2ac8798eaa79b82809eb225dd393f307b031f05c20`; rerun packet report SHA-256 `d1a51f7c67e97a3042266b3e8b4244d86b581382dd5b8f4f03b6cae340222445`.

Permitted, in one PR: recording the C10 successor on the unchanged C9 successor (`01729b532a0ff46047608d9e46d539851ba2c9a32aaa9e0468ae0babb902ec7b`), landing schema 23 with it, and recertifying the operations. The native simulation stays preserved as a simulation; the recording uses the native acceptance mechanism and shows the evidence-only difference.

Not permitted: merging, publication, activation, shared-runtime changes, recording S1, or releasing #129's resume gate. C9's bytes and earlier acceptance receipts stay preserved.
