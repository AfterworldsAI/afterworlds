# C16: fixed creature Experience Points (CRD Issue 15d, #231)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks recorded C15. No oracle, pin or selector file is changed by this directory.

**This is not the native SIMULATED preview.** That is `../native-c16/`, built from this file by the acceptance machinery on a private copy. Acceptance would be of the preview's digest, not this file's.

## In plain words

Player-facing advancement needs to know how many XP a defeated creature is worth. Recorded C15 holds no creature's XP at all. The CR line of every stat block (`**CR** 10 (XP 5,900, or 7,200 in lair; PB +4)`) sits inside the profile's prose. `CreatureChallengeFact` exists in the schema but has no instance, and it cannot state the five "CR None" creatures or a PB that "equals your Proficiency Bonus". The Monsters chapter's XP rule and its CR→XP table are `prose_bound`, `no_identified_structured_use`. The glossary's Experience Points entry is `gamemaster_latitude` ("awarded by the Game Master").

This candidate types exactly the printed amount: one `creature_experience_points {experience_points, in_lair}` fact on each of the 336 creature profiles, as the stat block prints it.

| | |
| --- | --- |
| Facts | 336, one per creature profile: monsters 235, animals 95, spell-descriptions 4, magic-items 2 |
| Plain printed XP | 309 |
| With a printed in-lair alternative | 27 (`in_lair` set; all legendary creatures) |
| CR 0 | 30: 27 print XP 10, 3 print XP 0 (Seahorse, Shrieker Fungus, Figurine's Giant Fly) |
| CR None (made by magic) | 5, each XP 0: Animated Object, Otherworldly Steed, Giant Insect, Draconic Spirit (spells), Avatar of Death (Mysterious Deck) |

Every number is parsed from the CR line the fact quotes (`derive_c16.py`). The stat block's record and profile component come from the accepted C10 correspondence of the same 336 stat blocks; none is typed by hand.

## The candidate (`c16.json`)

| | |
| --- | --- |
| SHA-256 | `98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e` |
| Base | recorded C15, `srd-5-2-1-corpus-8781d4e0-a3b-c15.json`, SHA-256 `f7e14a75…5595`, projection `82d3eacc-…`, schema 27 |
| Schema | 27 → **28**: one new family, `creature_experience_points` (`experience_points: int ≥ 0`, `in_lair: int ≥ 1 or null`, never equal to `experience_points`). No vocabulary, no field on an accepted family |
| Relational rule | Reuses the creature-profile rule `creature_skills` and `creature_initiative` already follow: the fact sits only on a creature record's component carrying `creature_size`, at most once |
| Handling moves | none: all 336 profiles are already `mixed` |
| Hand-reviewed half | `reviewed.json`: lines left as prose, the conflict, the missing authority, and readings to check |

**Why a new family, not `CreatureChallengeFact`.** That family requires a Rational CR and an integer PB. Five stat blocks print "CR None" and a PB that "equals your Proficiency Bonus" or "its summoner's". A printed reward needs neither CR nor PB: Monsters › Experience Points sends a summoned creature to "the XP noted in its stat block", and every stat block prints its XP. So the minimum fact is the printed amount with its printed alternative.

**Why `in_lair` as a value.** It mirrors the accepted `creature_entry_usage.in_lair` convention for the same printed qualifier ("3/Day, or 4/Day in Lair"). The fact keeps both printed values; it does not choose between them.

## Source discrepancy (resolved by the source; see `../native-c16/ARCHMAGE-XP-ADDENDUM.md`)

- **Archmage** (`monsters-A-Z.md`:10881) prints `CR 12 (XP 8,000; PB +4)`. The Experience Points by Challenge Rating table gives CR 12 as **8,400**. The official PDF (p. 305) prints 8,000 too, so this is not a transcription error. The candidate types the stat block's printed 8,000 and labels it `printed_xp_differs_from_the_cr_table`. It is the only one of the 331 rated stat blocks whose XP differs from the table.
- **The printed 8,000 governs. No Owner ruling is needed** (corrected after a Codex review finding):
  - the stat block's CR line gives "the Experience Points characters receive for defeating a monster" (`rules-glossary.md`:1364);
  - as a monster-specific statement it supersedes the general table (`playing-the-game.md`:105–109; `monsters.md`:205–207);
  - the encounter budget spends the stat block's XP (`gameplay-toolbox.md`:965).

  The table's 8,400 stays recorded as the genuine discrepancy. The "undecided" status inside `reviewed.json` and `c16.json` is frozen under the candidate's pin and superseded by the addendum.

## Known missing authority (not a source ambiguity)

- **"in lair".** 27 stat blocks print an in-lair XP. The SRD 5.2.1 defines no lair and no rule for when a creature is in one. Apart from the CR and "in Lair" usage lines, "lair" appears only as a place in two traits (Lich, Mummy) and in an unrelated *Find the Path* example. Both printed values are typed. Which one applies cannot be decided from SRD authority. The same undefined condition already makes in-lair legendary uses refuse at runtime.

## Readings to check

- CR 0's table cell is "0 or 10". Each CR 0 stat block prints one of the two, and the typed value is that stat block's own.
- Four official lines print the value before "XP" (`(700 XP; PB +2)`: Gold Dragon Wyrmling, Silver Dragon Wyrmling, White Dragon Wyrmling, Young White Dragon). The official PDF prints them the same way. The value is unambiguous.
- Every in-lair value equals the table's XP for the next CR. This is checked, not typed as a rule.
- "Unless a rule says otherwise, a monster summoned by a spell or another magical ability is worth the XP noted in its stat block" (`monsters.md`:207). A sweep finds no rule that says otherwise: every XP line outside the rules chapters is a stat block's CR line.

## Deliberately left as prose, or outside this packet

- `monsters.md` › Experience Points (:203–:217, with the table). The table is the cross-check, not a fact. The award clause, "XP is awarded for defeating the monster in combat or otherwise neutralizing it", decides *when* an award happens, which belongs to the GM and the world state.
- `rules-glossary.md` :130, :786–:788 and :1364: definitions and award authority.
- `gameplay-toolbox.md` XP budget (:824–:995): encounter building. Its worked examples' per-creature XP is checked against the facts.
- `character-creation.md` XP lines: character totals and level thresholds (already `character_advancement_row`, C14).
- **Outside this packet:** GM discretionary XP for non-combat challenges, deciding defeat or neutralization and recording it in world state, party credit and division, adding XP to a character, deciding "in lair", and any runtime, mapper or player-facing reader.

## Checks

- `validate_c16.py` (standard library, independent of the deriver; `validation.json`): **22 checks, all passed.** It covers the pins, each fact against its own quoted line re-parsed, the table read independently, the one conflict, the CR 0 and CR None counts, the four reversed lines, the in-lair rows against the next CR, a sweep showing every CR line in the sources is typed and every XP line is typed or listed, the lair sweep, and the Gameplay Toolbox examples.
- `pdf_check_c16.py` (`pdf_check.json`; the project's pinned `pdfplumber` on `docs/sources/DnD5_5e_SRD_CC_v5_2_1.pdf`): the PDF prints **336** CR lines. Their (CR, XP, in-lair, PB) multiset equals the candidate's. The Archmage reads 8,000 on p. 305. The PDF prints the same four reversed lines.

## Not done

Acceptance, recording, any selector or publication change, recertification, inventory regeneration, and any reader of these facts.
