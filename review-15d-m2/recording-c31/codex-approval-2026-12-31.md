# Codex approval: C31 local recording and selection (receipt)

Approver: Codex, under the Owner's delegation for verified SRD data. This is not personal Owner approval.
Approved on: 2027-01-01T07:44:18Z (31 December 2026 Pacific), the timestamp assigned in the handoff.

Approval, verbatim:

> I, Codex, approve local recording and selection of C31 under schema 43 on base 5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c on 31 December 2026 Pacific under the Owner's delegation for verified SRD data. The Owner approved shared-space counterpart option A. Only play.combat/ending_in_occupied_space changes among 3956 components. The trigger is the subject's own turn end, except Tiny or larger than the other creature. Preview bc3edacda9c69a0332ccaec635304339fc2f05ea06c6ce621495e089523013e2, proposal a25e345ba12259affe25d3a6f01fef8cb9c9548306d4b863547fbd9e24466c11, proposal identity f7609a218a2c481c35ad3937d134f1d8e98a184dc1255e829759fe2e7df35cd8, oracle identity 9f03810190ba4dc7697fc00f79cec54d477b05b8d534f0e794a66ecf4d34ceec, projection 89a0913e-2c1d-5c0c-a9ad-f3fdb9884120, payload dccab97267091d6af55b796284224ce544c77f02e20d6ab2f06fb212f8ce0203. Use positive native evidence f6b9e030d9603f6d9e8cd7478431702266bfa92086fb255fedd9971b6e78fdda only with corrected controls ebe2ef63d4694cc3a1a76bb4aa5acfdc134805498880706187b6e9e9e53b0952 and delta 308621f510d8cdb91585dfacc42895ab6cbad6c6616375c95578fd583768e2b1. No publication, activation, gameplay acceptance, or merge.

The handoff also states: "Codex independently checked exact data, source, full positive --inputs run in .claude-pr/m2-next/native/native-result.json and your corrected controls."

| approved value | file | sha256 / value, checked before recording |
|---|---|---|
| base | HEAD ancestry | `5d59a8f57d1f8dd0a8a42444cea6bcfc8adb213c` |
| preview | `native-c31/preview/srd-5-2-1-corpus-8781d4e0-a3b-c31-PREVIEW.json` | `bc3edacda9c69a0332ccaec635304339fc2f05ea06c6ce621495e089523013e2` |
| proposal | `native-c31/preview/combat-damage-breaking-C31-PROPOSAL.json` | `a25e345ba12259affe25d3a6f01fef8cb9c9548306d4b863547fbd9e24466c11` |
| proposal identity | `reports/c31-preview.json` | `f7609a218a2c481c35ad3937d134f1d8e98a184dc1255e829759fe2e7df35cd8` |
| oracle identity | | `9f03810190ba4dc7697fc00f79cec54d477b05b8d534f0e794a66ecf4d34ceec` |
| projection | | `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120` |
| payload hash | | `dccab97267091d6af55b796284224ce544c77f02e20d6ab2f06fb212f8ce0203` |
| positive native evidence (raw) | `native-c31/reports/c31-preview.json` = `.claude-pr/m2-next/native/native-result.json` | `f6b9e030d9603f6d9e8cd7478431702266bfa92086fb255fedd9971b6e78fdda` |
| corrected controls (supplement) | `native-c31/controls/c31-native-controls.json` | `ebe2ef63d4694cc3a1a76bb4aa5acfdc134805498880706187b6e9e9e53b0952` |
| delta | `native-c31/reports/c31-delta.json` | `308621f510d8cdb91585dfacc42895ab6cbad6c6616375c95578fd583768e2b1` |
| schema | live `src` | `5d-representation-schema-43` / `8c448039678479f9790a9a3170cbc611a6dd44ca9c152c18dd0ff7aaa9d8ba77` |

The raw native report's own three `native.controls` entries are superseded by the corrected supplement, as the approval says ("only with corrected controls"). Both are kept unchanged.
