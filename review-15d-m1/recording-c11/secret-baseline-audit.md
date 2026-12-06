# Checksum baseline audit (CRD Issue 15d M1 C11 recording)

Compared with this branch's base, `.secrets.baseline` gains **355** entries. All are `Hex High Entropy String` and all are marked `"is_secret": false`. The only other change is the line number of one existing `oracle.py` entry whose literal moved when this change edited that file (`baseline-lines.out.txt`). `plugins_used`, `filters_used` and `generated_at` are unchanged. No path, entropy or plugin exemption was added.

| File | Entries | Content |
| --- | --- | --- |
| `recert/governing-components.json` | 301 | component schema ids and operation fingerprints |
| `owner-acceptance.json` | 20 | acceptance identities and digests, including the accepted commit ID |
| `recorded-followup.json`, `verify-rerun/recorded-followup.verify.json` | 16 + 16 | recording identities and digests, including the accepted commit ID |
| `record.out.txt`, `verify-rerun/verify.out.txt` | 1 + 1 | the recorded successor's SHA-256 |

**How they were added.** The C10 recording's `baseline_add.py` (`.claude/review-notes/issue-211-creature-speed/recording/`, used unchanged) scanned only these files with the baseline's own plugins and filters (`baseline-add.out.txt`). The whole baseline was not rescanned. When the hook's own update would have rewritten the entire file, that rewrite was discarded. Literals in Python files carry an inline `pragma: allowlist secret` instead of a baseline entry.

**Audit.** The flagged literals are SHA-256 digests, schema ids, fingerprints, proposal and oracle identities, and the 40-character accepted commit ID. None is a credential.

**After the change**, `detect-secrets-hook --baseline .secrets.baseline` exits 0 on every file this change adds or edits, and leaves the baseline as it is.
