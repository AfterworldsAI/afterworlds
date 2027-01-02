# CRD Issue 15d C31 recording (PREPARED, NOT RUN)

`record_c31.py` records C31, following the C29/C30 practice. **It has not been run with real inputs.** It must not be run until both of these are true:
1. Codex has verified the native C31 preview (`../native-c31/`, the `--inputs` half).
2. An approval copy exists. C31 selection (`oracle.py`, `CERTIFIED_RELEASE`) is a separate step after recording.

**Authority.**
- Schema 43 is Owner Decision 2026-12-31 (option A; ADR-005d Decision 4; `known_unknowns.md`, "Counterpart establishment outside transport").
- The data recording needs its own approval, named in the approval copy. This folder grants none.

**What it does.** It starts from recorded C30 (`b3f831e1…`), which must be unsuperseded and selected.
- It excises `combat-damage-breaking`'s accepted C28 render (`9570cd2a…`, held to C30's anchor).
- It accepts the reviewed C31 render under the approval's evidence.
- The result must match the reviewed preview, except for `reviewer`, `accepted_at` and `rule` on that one batch. This comparison uses C29's `compare`/`untouched_equal_prior`, imported by digest.
- It then writes once, reloads, and checks the identity, projection and payload hash.
- It runs C30's `native_checks` (imported by digest) on a temporary copy of `STORE`: `validate_candidate`, reconstruction and the publication gate.
- A second run is `verify` and writes only `verify-rerun/`.

**Pins.**
- `BASE` `5d59a8f5` (HEAD must descend from it).
- Landed schema files `LANDED`. `projection.py` and `schema_lift.py` are exactly `schema43.patch`. `representation.py` is the patch plus prose-only docstrings recording the decision; the schema hash is unchanged at `8c448039…`.
- The packet candidate, the patch, both renders, `excise.py` and the two earlier recorders.

**Approval copy** (JSON; every value non-empty):

```json
{
  "approver": "...",
  "approval_sentence": "... (the approver's own words, quoted from the receipt)",
  "approved_on": "YYYY-MM-DDTHH:MM:SSZ",
  "receipt": "review-15d-m2/recording-c31/<receipt>.md",
  "receipt_sha256": "...",
  "native_report_sha256": "... (Codex's --inputs run)",
  "reviewed_preview_sha256": "... (must also appear in the receipt)",
  "proposal_sha256": "... (combat-damage-breaking-C31-PROPOSAL.json)",
  "proposal_identity": "...",
  "oracle_identity": "...",
  "projection": "...",
  "projection_payload_hash": "..."
}
```

**Run** (from the repository root; `STORE` is a configured G1 store file, only ever copied):

```
venv/Scripts/python.exe review-15d-m2/recording-c31/record_c31.py \
    --approval APPROVAL.json --preview review-15d-m2/native-c31/preview STORE
```

**After recording** (not prepared here; these are the selection step):
- `SUPERSEDED_ORACLE_SHA256` += C30.
- `CERTIFIED_RELEASE` → C31's projection.
- The `test_oracle_succession` C31 assertions.
- The inventory row rebind (CI only).
- The ADR-015b version note.
