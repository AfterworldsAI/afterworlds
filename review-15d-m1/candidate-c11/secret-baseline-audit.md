# Secrets baseline audit (C11 candidate)

`.secrets.baseline` gains 20 entries, all `Hex High Entropy String`, marked `is_secret: false`. They were added with the C10 helper, unchanged: `.claude/review-notes/issue-211-creature-speed/recording/baseline_add.py`. It adds only new findings for the named files and leaves every other entry, the scanner configuration and `generated_at` untouched. The diff is 168 insertions and no deletions.

| File | Entries | What the strings are |
| --- | --- | --- |
| `c11.json` | 13 | SHA-256 pins: the C10 oracle, the C10 correspondence, the source files, the schema-23 hash and the roster module |
| `inventory.json` | 3 | the C10 oracle digest, the schema-23 hash and the code revision |
| `validation.json` | 3 | the digests of `c11.json`, `correspondence.json` and the official PDF |
| `derive_c11.py` | 1 | the C10 oracle digest pin |

None is a credential. If `c11.json`, `correspondence.json` or `validation.json` is regenerated with different content, rerun the helper on it.

**Review-fix update.** After the review fixes were regenerated, the helper was run again on every candidate file. Still 20 entries:
- 10 `c11.json` line numbers moved; their digests are unchanged.
- In `validation.json`, the two old digests of `c11.json` and `correspondence.json` were replaced by the new ones. The helper never removes an entry, so the file's 3 old entries were dropped first and then re-added.
- Nothing else changed.

**Simulacrum/sibling-route correction.** Same procedure: the 3 `validation.json` entries were dropped and re-added, then the helper ran on every candidate file. Still 20 entries:
- `validation.json`: the `correspondence.json` digest entry was replaced by the new one. The `c11.json` digest is unchanged.
- `derive_c11.py`: the oracle pin moved from line 85 to 86.
- Nothing else changed.
