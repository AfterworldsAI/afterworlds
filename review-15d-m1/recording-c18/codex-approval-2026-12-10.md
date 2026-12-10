# CRD Issue 15d (#231): Codex approval of C18 for recording

Claude Code recorded this receipt on 2026-12-10.

**Who approved.** Codex reviewed and accepted this exact C18. The Owner did not approve it personally. Codex acted under the Owner's standing delegation, given in the Owner's own message of 2026-12-07 and quoted in full in `../recording-c14/owner-acceptance-2026-12-07.md`:

> You can approve future recordings of verified SRD data.

Codex's acceptance sentence, as supplied in the Codex handoff of 2026-12-10:

> Codex ACCEPTS C18 preview SHA-256 3ef499d04310e77f8a10662d03bf25ffca5da180ba281904a17888f2fb93f526 at ac79c004943afa65595a6f1b5b67f2bfb3b1862d for recording under schema 30, under the Owner delegation for verified SRD data.

The rest of the handoff is Codex's own words, not the Owner's, and is not part of the acceptance sentence:

- **What Codex reports checking.** Codex independently checked:
  - source `classes.md` lines 236 and 250;
  - the preview digest;
  - the builder and reports;
  - the native feature cases.
  
  It also re-ran `delta_check.py` and got an identical report.
- **Instructions.** Record and select C18 in this local checkout. Keep the approved preview commit intact. Record the actual approval and compare the payload. Recertify the affected authority and behaviour. Describe the release and runtime status accurately.
- **Elapsed-time wording.** Add a current addendum correcting candidate-c18's carried wording about an Owner or round-duration question. The handoff states the position as: "the Owner chose GM-determined elapsed game time, same Rage across exploration and combat, with code enforcing ten minutes. No further Owner decision there." That addendum is `../candidate-c18/ELAPSED-TIME-ADDENDUM.md`.
- **Limits.** No push or merge to `main`. The shared store is outside this operation.

**Accepted.** The C18 packet as it stands at commit `ac79c004943afa65595a6f1b5b67f2bfb3b1862d` on `crd-15d/rage-entry-authority`. That commit carries these commits:

- the schema-30 code (`8811b6dee241fc9839287b13922663b455459ce9`);
- the override placement check (`705240da1c3defd571ee8312e550dbf7049fbede`);
- the merge of recorded C17 (`b6f3e08358bc4f9f4a52a0263bc48594ba328c52`);
- the derived candidate and bound builder (`fd0904ffc21984a2c51452c1ee82bab2fb1f51fe`);
- the native receipts (`5ada8d91e0c4dfb3a3d49efa86446e915592f176`);
- a README note (`ac79c004`).

The recording happens on the same branch, on top of `ac79c004`. That commit and everything before it are left intact.

**What the packet contains.** This summary is Claude Code's description, not Codex's words. The packet adds one fact to the `classes` batch, on `classes.barbarian.rage/rage`: `effect_entry_restriction {refused_while_wearing: heavy}` (`classes.md`:236, "if you aren't wearing Heavy armor"). The fact sits beside C17's `action_economy {cost: bonus_action}`. It carries one contextual claim and one expected rule, both on the entry span `b95bbb21-8027-5a7f-852b-7117cfb317ab`. The representation schema moves from 29 to 30, and the verified lift `5d-lift-schema-29-to-30` is recorded. C17's early end for donning Heavy armor, `effect_ends_early` on `rage/duration`, is unchanged.

Exact approved identities:

- Preview oracle file SHA-256 `3ef499d04310e77f8a10662d03bf25ffca5da180ba281904a17888f2fb93f526` (45,973,776 bytes).
- Oracle identity `f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6`.
- Projection `9fd11116-626e-53dc-bd57-3c55374e5cb1`; payload hash `17ee1b668e050137b6aa7376e1b96061302fb587b2ee5bdbacd73d2eb8ba5e9c`.
- Schema `5d-representation-schema-30`, `520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78`.
- Raw candidate `c18.json` SHA-256 `0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e`.
- The C18 `classes` proposal: identity `0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a`; rendered SHA-256 `2ee172fc66397faba90e82ae306bc67d13bd5bedc87e8bea3ecdb900128bc728`.
- The proposal it replaces (C17's `classes`): identity `8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22`; rendered SHA-256 `b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2`.
- Packet builder SHA-256 `0bedd9ba7e08c00467e8930501ea44ed391bc3ba53602dab15e580f29cc3dd86`.
- Packet report `reports/c18-preview.json` SHA-256 `75edbe3fb631b6473cdec96a2b2ca6a69019fbb489e4df43e73a56f7c5ad00d0`.
- Independent delta report `reports/c18-delta.json` SHA-256 `7456409054ee3d8e5a246d038f274fcf39c56613343ec0db09c54e4861a0f822`, from the check script `delta_check.py` SHA-256 `6b088ce24c4e1269d180073880ec72f387ab47a5fffe5efa800683ba909ef66c`.

The accepted packet is reused as it is. The approval includes no post-approval rerun of the packet builder.

**Permitted:**

- recording the C18 successor under schema 30 on the unchanged recorded C17 successor (`cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3`);
- selecting it;
- recertifying the affected authority and behaviour;
- verifying publication by the C17 procedure in a private store copy.

**Not permitted:**

- pushing to an external shared store, or publishing to one;
- production activation;
- merging to `main`;
- live deployment or shared-runtime changes;
- any runtime reader of this fact in this recording, since the Rage runtime is integrated separately (see `README.md`);
- closing #231.

Gameplay credit stays subject to #231's separate proof and playtest requirements. C17's bytes, the earlier acceptance receipts and the earlier oracles stay preserved.
