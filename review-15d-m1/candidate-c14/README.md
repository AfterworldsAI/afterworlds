# C14: the Character Advancement table (CRD Issue 15d, #231)

**Status: raw candidate for Owner decision and independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks recorded C13. No oracle, pin or selector file is changed by this directory.

**This is not the native SIMULATED preview.** That is `../native-c14/`, built from this file by the acceptance machinery on a private copy. The Owner accepts the preview's digest, not this file's.

## In plain words

Recorded C13 holds the Character Advancement table only as prose (`character_creation.level_advancement` › `character_advancement`, `prose_bound`). Code therefore has no accepted number for "how much XP reaches level 5", and it may not invent one.

This candidate types the table and nothing else: 20 facts, one per printed row, in one new fact family, on that one component.

| Level | Experience Points | Proficiency Bonus | | Level | Experience Points | Proficiency Bonus |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | +2 | | 11 | 85,000 | +4 |
| 2 | 300 | +2 | | 12 | 100,000 | +4 |
| 3 | 900 | +2 | | 13 | 120,000 | +5 |
| 4 | 2,700 | +2 | | 14 | 140,000 | +5 |
| 5 | 6,500 | +3 | | 15 | 165,000 | +5 |
| 6 | 14,000 | +3 | | 16 | 195,000 | +5 |
| 7 | 23,000 | +3 | | 17 | 225,000 | +6 |
| 8 | 34,000 | +3 | | 18 | 265,000 | +6 |
| 9 | 48,000 | +4 | | 19 | 305,000 | +6 |
| 10 | 64,000 | +4 | | 20 | 355,000 | +6 |

Source: `docs/sources/community/dnd-5e-srd-markdown/character-creation.md`, the table titled **Character Advancement** (lines 655–767) under the heading "Level Advancement". Every number is parsed from the three source lines its fact quotes (`derive_c14.py`); none is typed by hand.

## The candidate (`c14.json`)

| | |
| --- | --- |
| Base | recorded C13, `srd-5-2-1-corpus-8781d4e0-a3b-c13.json`, SHA-256 `61dd5661…b433` |
| Schema | `5d-representation-schema-25` → **26**: one new family, `character_advancement_row` (level, experience_points, proficiency_bonus). No vocabulary |
| Adds | 20 facts on 1 component |
| Handling move | that component gains its first typed facts and goes from `prose_bound` to `mixed` |
| Hand-reviewed half | `reviewed.json`: the clauses left as prose, and the readings to check |

**Why a new family.** No accepted family can state a threshold. `proficiency_bonus_band` is a band of the "Level or CR" table and has no Experience Points. `progression_entry` states an entitlement gained at a level, and its own contract forbids using its key to carry a second number.

## How the facts read

- **Threshold.** "When your XP total equals or exceeds a number in the Experience Points column, you reach the corresponding level" (:653). `experience_points` is the least total that reaches the level.
- **Level means total character level.** The Multiclassing section says so for both columns (:895, :905). Those sentences stay prose.
- **The bonus is now stated in two places.** C13 already types the Proficiency Bonus bands on `play.proficiency.proficiency_bonus`. The two agree for every level 1 to 20, and all twelve class tables agree with them. The existing reader is not changed.
- **Nothing awards XP.** The rows say when a level is reached. See below.

## Deliberately left as prose

- **Who awards XP.** The glossary says XP is "awarded by the Game Master" (`rules-glossary.md`:788). C13 already holds that entry as `prose_bound` with the reason `gamemaster_latitude`, in a different batch. It is unchanged. No typed fact grants XP and none is added.
- **Any other way to level.** The SRD sources state none; the word "milestone" does not occur in them. Nothing is typed.
- Starting at a higher level (:839), the optional feats beyond level 20 (:843), what a monster is worth (`monsters.md`), encounter XP budgets (`gameplay-toolbox.md`), and 336 creature stat-block lines.

## Checks (`validate_c14.py`, result in `validation.json`)

Standard library only, and independent of the deriving script.

- The source file and the C13 successor read are the pinned ones.
- Every fact quotes its three pinned lines, and each number is re-read from its own line.
- The rows are levels 1 to 20, each once; thresholds rise strictly; the bonus never falls. It is the only table in the SRD sources with this header.
- The source's own restatements agree: level 1 has 0 XP (:112) and +2 (:175), level 10 has 64,000 XP (:839), level 20's threshold is 355,000 (:843), level 5 has +3 (:905).
- A sweep of every source file for "XP" or "Experience Point" finds 369 lines: 336 creature stat-block lines and the 33 listed as left prose. No other.

## Not done

Owner acceptance, recording, any selector or publication change, recertification, inventory regeneration, and any runtime or mapper reader of these facts.
