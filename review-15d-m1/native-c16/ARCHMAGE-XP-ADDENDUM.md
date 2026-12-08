# C16 review addendum: the Archmage's XP needs no Owner ruling (CRD Issue 15d, #231)

**What this is.** A correction to the C16 review materials, prompted by a Codex reviewer finding and checked here against the visible source. It is not an Owner decision, an acceptance or a recording, and it changes no candidate fact.

## The finding

The packet said that whether the Archmage's printed 8,000 XP or the CR 12 table's 8,400 governs a reward "needs an Owner ruling". That claim was wrong. The source answers the question itself.

| Source (`docs/sources/community/dnd-5e-srd-markdown/`) | What it says |
| --- | --- |
| `rules-glossary.md`:1364 (Stat Block Parts › _CR._) | "The Experience Points characters receive for defeating a monster and its Proficiency Bonus follow." The CR line's XP is defined as the reward. |
| `monsters.md`:205 | The general rule: a monster's XP "is based on its CR, as detailed in the Experience Points by Challenge Rating table". |
| `monsters.md`:207 | Summoned monsters are "worth the XP noted in its stat block". Literally this covers only summoned creatures. It is corroboration that the stat block's printed XP is the payable value, not the Archmage rule itself. |
| `gameplay-toolbox.md`:965 (encounter XP budget) | "Every creature has an XP value in its stat block … deduct its XP from your XP budget". Encounter building spends the stat block's value. |
| `playing-the-game.md`:105–109 (Exceptions Supersede General Rules) | "When an exception and a general rule disagree, the exception wins." The list of exceptions includes monster abilities and "the like". |

**Reading.** The table is the general rule (`monsters.md`:205). The Archmage's own stat block states the specific amount characters receive for defeating it (`rules-glossary.md`:1364). Under `playing-the-game.md`:105–109 the specific statement wins. So the Archmage pays **8,000 XP**, the value the C16 fact already types.

## What stays

- **Both printed values.** The stat block prints 8,000 (`monsters-A-Z.md`:10881, official PDF p. 305). The table's CR 12 cell prints 8,400. Neither is corrected.
- **The discrepancy is genuine.** The Archmage is still the one rated stat block of 331 whose XP differs from the table. The candidate's label `printed_xp_differs_from_the_cr_table` and the preview report's `conflict` case remain accurate as descriptions of the source.
- **The fact.** `creature_experience_points {experience_points: 8000, in_lair: null}` on `monsters.mages.archmage/archmage`, unchanged. The mutation that sets it to 8,400 is still refused.
- **Codex's independent results**, as reported: all 336 source entries matched, and the delta for preview `28ab5f74…228f` reproduced exactly. They are not re-verified here.

## Frozen text this addendum supersedes (not edited)

These bytes still say "undecided" or "Owner ruling". They are not edited because each sits inside a pinned digest, and changing them would move the candidate, the builder or the reports that the review and Codex's reproduction rest on.

| File | Line | Frozen text | Why it was not edited |
| --- | --- | --- | --- |
| `../candidate-c16/reviewed.json` | 55 | `"status": "undecided; an Owner ruling is needed before any reward reads this value…"` | `derive_c16.py`:187 merges `reviewed.json` into `c16.json` |
| `../candidate-c16/c16.json` | 7002 | the same status string | pinned `98a0be63…2e9e` by the builder, both READMEs and the Codex request |
| `../candidate-c16/validate_c16.py` | 123–126 | check "the conflict is listed for the Owner, undecided" | it truly asserts the frozen status string. Relabelling it while it still tests `startswith("undecided")` would be incoherent |
| `../candidate-c16/validation.json` | 109 | the same check label | the validator's output |
| `build_c16_preview.py` | 258–259 | comment "kept as printed and undecided" | the builder is pinned `ff49936f…240f` (= `builder_sha256` in the write-once report) |

Read each of these as "printed value 8,000 governs (this addendum); table discrepancy recorded". The preview oracle file and the four rendered C16 proposals contain neither "undecided" nor "Owner ruling", so the stale claim never entered the preview bytes.

## Hashes

**No pinned hash changes.** Only the three Markdown review files and this addendum changed. None of them is read or hashed by a script, test or report.

| Item | SHA-256 (unchanged) |
| --- | --- |
| `candidate-c16/c16.json` | `98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e` |
| `build_c16_preview.py` | `ff49936f9814ef53cf1028bf1dc1d21f93eaf7cbec09adeff3e584985bdf240f` |
| `delta_check.py` | `2a0086bc350f0f31e19baeaf0f9263f801d4e9a41eec2fca8a32c9868b6a9708` |
| `stage_c11_proposals.py` | `503d955ffe38c0ff454a2be4267d6e3c7c0353679c880d8f90070ba0dbb835e9` |
| `reports/c16-preview.json` | `ec644eec99d416946993015ac9d59b958080dcce1f166ff035c41667d66992e0` |
| `reports/c16-delta.json` | `e5629736c79fbf8b8ac72d6104a479197d57f8ed42a45400065ee308ae040036` |
| Preview oracle file | `28ab5f747fd201cbd371084bcf761e641bb0eade471ca11a350739fd7778228f` |
| Preview oracle identity | `7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a` (in the unchanged report) |

**Residue for the Owner.** A later recording would carry the frozen "undecided" status inside `c16.json`. Either this addendum ships with it, or the candidate is re-derived with a corrected `reviewed.json`, which moves `98a0be63…` and every digest downstream. That choice is not made here.
