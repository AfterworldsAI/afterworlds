# Checksum baseline audit (#211 C10 recording)

Compared with `main` (`2dc4454c`), this PR adds **511** `.secrets.baseline` entries, all `Hex High Entropy String`, all marked `"is_secret": false`. The only other change is the line number of 31 existing entries whose literals moved when this PR edited their files; their hashes are identical: `oracle.py` 1, `schema_lift.py` 2, `bounded_oracle.json` 3, `test_committed_accepted_authority.py` 25 (`baseline-lines.out.txt`). `plugins_used`, `filters_used` and `generated_at` are unchanged (4,137 lines added, 31 removed). There is no path, entropy or plugin exemption and no allowlist of future content.

| File | Entries | Content |
| --- | --- | --- |
| `recording/recert/governing-components.json` | 300 | component schema ids and operation fingerprints |
| `native/reports/c10-packet.json` | 44 | packet identities and digests; 4 are 16-character fact keys quoted in refusal messages |
| `native/reports/c10-preview.json`, `c10-verification.json` | 42 + 42 | the same, per report |
| `recording/preview-rerun/run1-twice.out.txt`, `run2-verify-existing.out.txt` | 23 + 23 | the same values as printed by the two runs |
| `recording/owner-acceptance.json` | 19 | acceptance identities and digests; one is the accepted commit ID |
| `recording/recorded-followup.json` | 15 | recording identities and digests; one is the accepted commit ID |
| `recording/record.out.txt` | 1 | the recorded successor's SHA-256 |
| `tests/ingestion/mechanical/data/bounded_oracle.json` | 2 | the schema 22 and schema 23 hashes the patch adds; the file's existing entries are untouched |

**How they were added.** `baseline_add.py` scans only the ten files above with the baseline's own plugins and filters and adds what it finds (`baseline-add.out.txt`). The same script moved the 31 line numbers. The baseline was not rescanned as a whole: letting the hook update the line numbers itself rewrites the entire file, so that rewrite was discarded. The three reports' earlier versions on the review branch were never in the baseline.

**Audit.** Each of the 511 entries was matched by SHA-1 to a hex literal on its reported line: 489 are 64-character SHA-256 values (digests, schema ids, fingerprints, proposal and oracle identities), 20 are 16-character fact keys and 2 are the 40-character accepted commit ID. None is a credential. The one flagged literal in a Python file (`record_successor.py`, the accepted commit ID) carries an inline `pragma: allowlist secret` instead of a baseline entry.

**After the change** the pre-commit hook passes (exit 0) on every file this PR adds or changes and leaves the baseline as it is. No negative control was run here; the C9 recording's (`../../issue-15b-c9-recording/secret-negative-control/`) used the same scanner configuration, which this PR does not change.
