# M1: evidence for the 71 creation/advancement rows and duplicate Heroic Inspiration

CRD Issue 15d (#231), milestone 1. This covers two items in
`issue-15d-srd-playability.md`'s M1 list:
* item 9: "71 creation/advancement rows, which need assessment row by row";
* item 5: the priority finding `glossary.heroic_inspiration/heroic_inspiration`.

Branch `crd-15d/m1-playability-evidence` on `4625fc4f`. Nothing is
committed, no row closes, and no runtime code changed. The evidence is
focused diagnostics only. Graphify was not run (the assignment forbids a graph
rebuild).

## Scope, verified

The 71 rows are `kind in {character_creation, character_advancement}` with
milestone `M1`: 63 + 8, all `open`, none with a proof. Another 37
advancement rows are M4 and out of scope. Each claim was read at the
row's anchor in `docs/sources/community/dnd-5e-srd-markdown/`.

The linked test bodies were read by three read-only review passes, one per
cluster. I spot-checked the riskiest links myself:
* Initiative;
* the identity and wrong-kind refusals;
* species Speed, whose source line :89 I read;
* ranged attacks;
* historical-index pins.

I took the stricter reading wherever a pass's "linked" carried a residual.

## Row status (`STATUS.md`, generated from `rows.py`)

| Status | Rows | What it means |
| --- | --- | --- |
| linked | 14 | the assertions prove the clause as Afterworlds applies it |
| partial | 22 | they prove part of it; the row's `Open:` names the rest |
| gap | 16 | **the runtime does not validate or compute the clause** |
| no_play_mechanic | 11 | guidance or description; needs a reviewed disposition |
| out_of_m1 | 1 | `bonus_feats_at_level_20`: beyond M1's levels; the M1 label looks like a misfit |
| record | 7 | follows its components; no record row in the inventory links proof |

**The gaps are runtime gaps, not missing tests.** Linking a test would
overstate them, and fixing them would need runtime changes, so they are left
for a decision:
* **Ability scores:** generation, assignment and the method are unvalidated
  (Standard Array, 4d6, 27-point buy). Only six scores of 1–30 are required.
* **Languages:** the count, Common, Standard and rare languages
  (`validation.py`:660 checks only the source).
* **Background feat:** an omitted or unentitled feat is accepted (two rows).
* **Starting equipment:** class, background and higher-level equipment and
  coins (three rows).
* **XP:** level 1 with 0 XP, and starting XP against level, are never compared.
* **Passive Perception and spellcasting DC/attack:** not computed (the header
  excludes passive comparisons and general spell execution). No refusal is
  tested.
* **Species size:** no release types it.
* **Trinkets:** no route for the optional roll.

AC2 names Speed, maximum HP, AC, resistances and proficiencies. Most of these
gaps fall outside those five fields. AC3 still requires a disposition for every
clause.

Smaller silently-incorrect cases to note:
* a player character may record alignment `unaligned`, which the source gives
  to creatures;
* an illegal background increase pattern, an unlisted ability, or a score over
  20 is untested at setup. `grants.ability_score` enforces these, but setup
  reaches it only through the Hit Point check.

## New focused test (genuine missing evidence)

`tests/pipeline/rpg/test_m1_creation_numbers.py` has 11 nodes and no runtime
change:
* Initiative equals the Dexterity modifier for scores across the table: 1, 3,
  8, 10, 11, 14, 19 and 20 (`character-creation.md`:489, :629). Before this,
  the only unit witness was the fixture's literal +2.
* A proficient save adds +2 at levels 1 and 4 and +3 at level 5, while a
  non-proficient one adds only the modifier (:175, :584, :808). No test showed
  the level 5 band before.

`run_focused_tests.py`: **11 passed** (FOCUSED DIAGNOSTICS ONLY).

## Heroic Inspiration duplicate: reviewed disposition (recommendation)

**Source.** "If you gain Heroic Inspiration but already have it, it's lost
unless you give it to a player character who lacks it" (`rules-glossary.md`:869;
`playing-the-game.md`:421).

**Premise, checked.** ADR-015c contains no one-character wording. The
enforced fact is that `rpg_session_states` is unique per story and holds a
single `character_sheet_id`, which is the character every Turn loads
(`pipeline_wiring.py`:319–322).

*Corrected 26 Dec 2026.* What stops a second player character is the
creation route, not the reader. The only production writer of a character
identity row is `story_bootstrap.ensure_mode_session_state`, the one caller
of `create_rpg_base_sheet`. It makes one row per story and returns early
once the story's session state exists (`uq_rpg_session_states_story_id`).
The Turn's subject loader (`_make_rpg_subject_loader`) would load a second
sheet of the same story if one existed.

`tests/ingestion/mechanical/test_created_profiles_on_published_release.py::test_no_story_route_makes_a_second_player_character`
pins this. It scans `src` for every call, by name, of the writer and of the
row's ORM constructor, plus raw-SQL inserts. A repeated bootstrap keeps one
row. Its control is a second sheet seeded below every route, which the
loader reads. Limit: a call through an alias is not seen.

The give-away therefore has no recipient on any current route, and "lost" is
the SRD outcome. As first written, this said "No Turn reads one", which was
the wrong mechanism.

**Each gain source** (SRD grep) has a duplicate witness that names no other
subject:
* the GameMaster's award: `test_a_duplicate_is_lost_not_stacked` and
  `test_inspiration_award.py::test_a_duplicate_is_lost_never_stacked`;
* Resourceful: `test_rest.py::test_an_inspired_humans_duplicate_is_lost_unasked`;
* Heroic Warrior ("whenever you start your turn without it"):
  `test_champion_c24.py::test_heroic_warrior_offers_nothing_when_it_does_not_apply[holds-one]`.

**Tested refusal.** `test_a_malformed_award_fails_closed_and_shows_nothing[a_recipient]`
refuses an award naming a recipient at schema validation, before any write.
It is already linked.

**Plan** (`plan_heroic_inspiration`, additive):
* union three tests into the row's existing proof;
* replace exactly the sentence "Open: giving a duplicate to a player
  character who lacks it (no route).";
* refuse if that sentence has moved.

The row stays `open`. Closing it is for integration and the Owner. Four
tests passed focused: the three new links (`test_rpg_session_state_unique_story`,
`[holds-one]`, `test_a_duplicate_is_lost_never_stacked`) and the already-linked
Resourceful duplicate test. The row's earlier tests are carried, not
re-collected.

**Sibling rows for integration** (not edited):
* `play.d20_tests/only_one_heroic_inspiration` still says giving it to
  another player character "has no route";
* `play.d20_tests/gaining_heroic_inspiration` says "Open: giving a duplicate
  to another player character (the glossary row's)";
* `glossary.heroic_inspiration/gaining_it_again` (M2, no proof) is the row
  actually anchored at :869.

## Tool (`refresh.py`)

It follows `../m1-profiles/refresh.py`. It reads the working inventory, so it
composes with peers' refreshes (disjoint rows). Run it after them.

```text
venv/Scripts/python.exe review-15d-m1/m1-proofs/refresh.py --collect   # default
venv/Scripts/python.exe review-15d-m1/m1-proofs/refresh.py --dry       # + srd_inventory.check, all assumed passed
venv/Scripts/python.exe review-15d-m1/m1-proofs/refresh.py --status    # regenerate STATUS.md only
venv/Scripts/python.exe review-15d-m1/m1-proofs/refresh.py --write     # integration owner only
venv/Scripts/python.exe -m pytest --no-cov review-15d-m1/m1-proofs/test_refresh.py
```

**API:**
* `plan(inventory, collected)` and `plan_heroic_inspiration(inventory, collected)`
  return `{row_id: {proof, note}}`;
* `apply(inventory, planned)` refuses if any other row or the header moves;
* `collect(paths=None)` collects only the linked files (`files()`).

The planner refuses:
* scope drift (a new or missing M1 creation row);
* a link that does not collect;
* a row that is not open;
* a foreign proof or note.

It is idempotent on its own output.

`--dry` on this tree:

```text
linked rows 36 of 71 + Heroic Inspiration
distinct linked IDs 185 of 1027 collected
pending (linked, not credited) 37
```

No check errors against baseline `HEAD`. Self-test: 3 passed. Ruff and Black
are clean on the new files.

**Not run here:**
* the 185 IDs this tool links, except the 14 run above (they were collected,
  not run);
* `--write`, the linked-proof run and `test_srd_inventory.py`;
* the full suite, mypy and CI.

## Pins and links (flag for integration)

* `tests/pipeline/rpg/test_weapon_attacks.py` has **uncommitted peer edits**
  in this tree. The `attacks` row links 53 IDs from it: 42 weapon parameters,
  9 ammunition hits and 2 controls. Its parameter IDs must still collect at
  integration.
* **Ordering:** `HEROIC_INSPIRATION["replace"]` is the sentence written by
  `m1-c25-inventory/c25_dispositions.py`:596. If that historical refresh is
  replayed, run this one after it.
* The new `test_m1_creation_numbers.py` IDs are pinned by `rows.py`
  (`TABLE`, `BONUS`).
* `rows.py` holds the class cohort and weapon parameter IDs literally, and
  `HEROIC_INSPIRATION["replace"]` holds the existing note's exact sentence.
* `tests/ingestion/mechanical/test_xp_advancement_on_published_release.py`
  is linked by two rows. It is HTTP and published-release, so it needs
  `httpx2`.
* **Historical index.** `test_trait_legality.py::test_an_omitted_standing_grant_is_named_and_the_repair_adds_it`
  runs on the C22 index. Its two rows say so in their residual, and the note
  tag does not claim "on the selected C26". The C22 Wood Elf witness was
  replaced by the seeded-store
  `test_origin_setup.py::test_an_elf_lineage_pick_replaces_the_general_speed`.
* **Negatives searched by the lead.** No test refuses Passive Perception or a
  spell save DC or attack by name, and their sibling rows hold no proof, so
  both stay `gap`. No record row in the current inventory holds a proof.
* No edits to the inventory, `test_srd_inventory.py`, certification pins,
  shared architecture docs or runtime. Items 5 and 9 of the M1 list are left
  for integration to restate.

## Decisions to surface (no ruling recorded)

* The 16 runtime gaps: build them in M1 or record dispositions. Most fall
  outside AC2's five fields but within AC3.
* The 11 `no_play_mechanic` rows need a reviewed disposition (for example
  `not_mechanical`), which is the Owner's or integration's call.
* `bonus_feats_at_level_20` is labelled M1 but is level-20 content.
* Alignment `unaligned` on a player character: refuse it, or accept it as a
  reading.
