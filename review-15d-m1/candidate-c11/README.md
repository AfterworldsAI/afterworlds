# C11: creature Initiative and subclass gain levels (CRD Issue 15d, milestone 1)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks C10. Dependent code is not changed. The Owner decided D1 A and D2 a on 2026-12-05 (`OWNER-DECISION.md`). That decision is about design only and accepts nothing.

## In plain words

Two gaps make the game give wrong or refused answers today:

1. **Creature Initiative.** The code rolls Initiative only for the 220 creatures whose printed Initiative equals their Dexterity modifier, and refuses the other 116. The Rules Package doesn't record the printed number. This update records one fact for each of the 336 stat blocks: for the 332 that print an Initiative, the value exactly as printed; for the 4 summoned creatures that print none, the fact that they print none.
2. **Subclass feature levels.** The Rules Package records when a class gains its features, but not when a subclass's features arrive. So the code treats any listed subclass feature as held once the subclass is. For example, a level-3 Devotion Paladin "holds" Holy Nimbus (level 20), and its saving throws are refused (`saves.py`:279, `saves.py`:106). The same prefix rule is in `checks.py`:543, `attacks.py`:391 and `defense.py`:128. This update records the printed level of all 58 subclass features.

## Baseline (the exact inputs)

| | |
| --- | --- |
| Accepted successor | C10, `srd-5-2-1-corpus-8781d4e0-a3b-c10.json`, SHA-256 `ebaf532c…59d3` |
| Release / projection | `5.2.1-corpus.8781d4e0-a3b` / `7670c4b3-6ec0-51a7-b4c4-481858459af5` |
| Schema | `5d-representation-schema-23`, `22c9ba0a…5461` |
| Adapter / manifest | `15b-d20-8` / `15b-manifest-8` |
| Code revision | `a3bcf86` (main at #229) |
| Official PDF | `DnD5_5e_SRD_CC_v5_2_1.pdf`, `8974902d…3d87` (equals C10's `authoritative_source_hash`) |

## Part A: creature Initiative (needs schema 24, `schema-24-delta.md`)

One `creature_initiative` fact per profile, 336 in all: 332 hold the printed modifier and score, and 4 record that the stat block prints none. Nothing is derived. The breakdown below is explanation only (`correspondence.json` › `creature_profiles`, one row each):

| Printed Initiative is | Profiles |
| --- | --- |
| the Dexterity modifier | 222 (the 220 on today's allowlist, plus the Giant Fly and Avatar of Death from magic items) |
| Dexterity + Proficiency Bonus | 73 |
| Dexterity + twice Proficiency Bonus | 36 |
| not explained by either (Archmage +7) | 1 |
| not printed (Animated Object, Otherworldly Steed, Giant Insect, Draconic Spirit) | 4 |
| **total** | **336** |

Two printed scores are 5 above 10 + modifier. The Invisible Stalker's +5 is explained by its Invisible condition; the Gray Ooze's isn't. Both are typed as printed and listed under "readings to check" in `OWNER-DECISION.md`.

**Findings for the milestone-1 code** (data here; code not changed):
- **112 creatures** currently refused now have authority: 336, less the 220 allowed, less the 4 that print none.
- **Troll Limb.** The allowlist admits it to roll its own +1, but the Troll's trait says the limb "acts immediately after the troll's turn" (recorded under D1 A). No production path severs a limb today, so this is wrong only if a GameMaster places one directly.
- **6 creatures enter play only through an effect that fixes their turn:** the four spell creatures, the Troll Limb and the Figurine's Giant Fly (`inventory.json` › `enters_only_through_its_effect`). The Avatar of Death is the one stat block defined inside an effect that says nothing about turn order, so it rolls its own Initiative.
- **34 other allowlisted creatures** have at least one route that places them immediately after their creator. These include animals from the Bag of Tricks or a Figurine of Wondrous Power, and elementals from items. As stand-alone creatures they roll their own Initiative. (The correction since `b2401c0` doesn't change this list or the 6 above.)
- **Black Pudding and Ochre Jelly** are allowlisted. Their Split creates new ones that "act on its Initiative", a reading to check (`OWNER-DECISION.md`).

## Part B: subclass gain levels (no schema change)

One accepted-family `progression_entry` fact per subclass feature: `{level, entitlement_key: <the feature's record key>}`. It sits on the component that already binds the feature's `#### Level N:` heading, so no binding is widened. For 57 of the 58 components the handling moves from `prose_bound` to `mixed`; one (College of Lore's Bonus Proficiencies) is already `mixed` and stays so.

- **Coverage:** 58 features in 12 subclasses. Levels: 3 (23), 6 (8), 7 (3), 9 (1), 10 (5), 11 (2), 13 (1), 14 (6), 15 (3), 17 (3), 18 (2), 20 (1).
- **Cross-check:** every class types its subclass at level 3, and each class's later subclass headings equal its typed `subclass_feature` levels exactly.
- **Agreement with what C10 already says.** C10 states a level for one of these features already: Bonus Proficiencies' skill choice is eligible at "College of Lore, Bard level 3" (`grants.py`:698 reads it). The new fact says level 3 too, and the validator checks the two agree. They record different things: who may make that choice, and when the feature is gained. A reviewer may still prefer to drop one; say so.
- **Same pattern as class features.** Class grant facts already find their levels through `gain_levels: {entitlement_key: <feature key>}`, which points at a `progression_entry` keyed by the feature (for example Disciplined Survivor). The 58 new entries use the same key form.
- **Where the facts go.** All 58 heading spans were accepted in the `classes` batch, a lookup, not an assumption. Each span was found as the binding whose length equals the heading line's length; the native build must confirm its text.

**Traced, not typed** (`correspondence.json` › `subclass_features`). The gain level is right for each feature below; what is listed stays open with its owner.
- **Later levels inside a feature (13):**
  - five spell tables: Life Domain, Circle of the Land (four lands), Oath of Devotion, Draconic and Fiend;
  - Land's Aid's damage increase at 10 and 14;
  - Draconic Resilience: +3 Hit Points, then +1 per Sorcerer level, and its unarmored AC. Both bear on sheet legality (AC2) and need their own fact later;
  - Evocation Savant, Magical Discoveries, Natural Recovery, Preserve Life, Quivering Palm and Dark One's Blessing.
- **Choices (12):** for example, Hunter's Prey and Defensive Tactics (swappable on a rest), land type, Elemental Affinity, Fiendish Resilience, Bonus Proficiencies and Additional Fighting Style.
- **Depends on a class feature (14):** for example, Frenzy needs Reckless Attack and Rage; Aura of Devotion needs Aura of Protection; Supreme Sneak needs Cunning Strike.
- **Excluded (38):** the 10 Metamagic and 28 Eldritch Invocation option records. They look like subclass features by key depth, but class features choose them, not a subclass.
- **Activation conditions** (Rage active, armor worn and so on) are code-side and outside this candidate.

## Part C: entry routes (traced here; recorded by the native build under D1 A)

`correspondence.json` › `entry_routes` has 34 effects in 38 rows. Each row has a `placement`, a `basis` and `record_under_d1a`:

| Placement | Rows | Meaning |
| --- | --- | --- |
| `after_creator` | 14 | takes its turn immediately after the creator, on the creator's count |
| `on_creator_turn` | 1 | Simulacrum: acts on the creator's turn and has no turn of its own |
| `shares_creator_count_branched` | 1 | Find Steed, with the three approved `branches` (ridden; creator Incapacitated; otherwise, a tie the GameMaster orders, per D2 a) |
| `own_roll` | 2 | Find Familiar (explicit); Pact of the Chain (`inherited` from Find Familiar, so no separate fact) |
| `acts_on_its_initiative` | 2 | the Black Pudding and Ochre Jelly Splits, typed as printed (a reading to check) |
| `silent` | 18 | nothing printed, so the general rule applies |

- **Basis:** 19 rows are `explicit` (19 effects to record), 1 is `inherited` and 18 are `general_rule`.
- **Not entry routes:** Gate, Planar Binding and Iron Flask. They move an existing creature.
- **General rules:** 4 (controlled mount, independent mount, transformation, group roll).
- **Who types them:** this raw candidate doesn't type placements in `c11.json`. The native schema-24 build records the explicit ones on each creating effect's component.

The rows came from a search for stat-block wording and bold creature names, plus a sweep for placement phrasings. The validator checks three things:
- every line in the four creature files that carries a placement phrase is traced;
- each explicit row's kind equals the kind its own words print;
- every silent row's whole `####` entry prints no placement phrase.

That proves the placement clauses are complete and correctly classed. It doesn't prove that every creating effect was found.

## Files and identities

| File | SHA-256 |
| --- | --- |
| `c11.json` (the candidate, unchanged since `b2401c0`) | `96fc4d7f200282337c7802e066255637d296aafac7780b53e870fa80a819d92f` |
| `correspondence.json` | `66469d22d3a026f2f38641da6d1a525adcd49ff4e4225116b745e0fde9a948a7` |
| `inventory.json` | `6d0a07c4fe024812618404b6d4d63dc7d511683c7409949010a8bfc9e957a5a5` |

- `derive_c11.py` writes the three files and gives byte-identical output across runs (checked twice).
- `validate_c11.py` shares no parser with the derivation. It writes `validation.json`; the result is **PASS**:
  - every printed line is claimed once, and the 332 (AC, modifier, score) triples equal the official PDF's;
  - the explanation categories recompute identically from the printed ability grid;
  - 58 headings map one-to-one, at levels that agree with each class table and with the one level C10 already states;
  - no placement clause is untraced, each explicit row's kind matches its own words, every silent entry prints none, Find Steed has its three branches and Pact of the Chain inherits;
  - 38 option records are excluded;
  - all **6 deliberate breaks are caught**: a bumped modifier, the Gray Ooze score "corrected" to 8, a dropped profile, Initiative invented for a summon, a level-14 feature typed at 3, and a duplicated subclass fact;
  - all **7 route breaks are caught**:
    - Simulacrum set back to silent at 5007;
    - `on_creator_turn` retyped as `after_creator`;
    - True Polymorph 5674 dropped;
    - Black Pudding Split dropped;
    - Ochre Jelly Split dropped;
    - Pact of the Chain flipped to explicit;
    - Find Steed's "otherwise" branch dropped.

Rerun from the repository root (Python 3.12; the scripts put this checkout's `src` first and assert it):

```
python -X utf8 review-15d-m1/candidate-c11/derive_c11.py
python -X utf8 review-15d-m1/candidate-c11/validate_c11.py
```

## What comes next (not done here)

1. **Review and decision.** Independent review of this raw candidate. D1 A and D2 a are decided (2026-12-05). The Split reading is open (`OWNER-DECISION.md`).
2. **Schema 24.** The schema-24 code and lift as a patch, built to `schema-24-delta.md`, with the D1 A placement family. It covers `after_creator`, `on_creator_turn`, the Find Steed branches and `own_roll`, plus the Split as printed (its reading is needed before code orders those creatures).
3. **Native SIMULATED preview.** Like C10, it must run where the private inputs are: the accepted C10 proposals and an isolated release-store copy. The builder adds 336 Initiative facts, 332 with printed values and 4 recording that none is printed (contextual provenance on each profile's bound stat-block spans, listed as `claim_spans`) and 58 gain-level facts (on the listed `heading_span`). It excises and re-accepts the touched batches (animals, monsters, spell-descriptions, magic-items, classes) and recertifies. Adding facts to all 336 creature components makes every per-creature certificate stale; the governing-component diff will show whether any operation moves.
4. **Owner acceptance** of that exact simulated package, by identity. This is a separate, later act from the D1/D2 design decision. Only then recording, selector change and dependent execution.

## Boundary

- **Worktree.** This work is independent of #232. The commits hold this folder and `.secrets.baseline`:
  - the baseline gains digest entries only (`secret-baseline-audit.md`);
  - no `src/`, `tests/` or mapper change, and no successor installed or selected.
- **Location.** The candidate lives in `review-15d-m1/`, not `.claude/review-notes/`, because writes under `.claude/` are not permitted in this session.
- **Not run:**
  - Graphify (its helper isn't present in this worktree);
  - the repository test suite (no source changed; plain `pytest` here would import another checkout's installed package);
  - mypy;
  - the native build (private inputs unavailable here).
- **What did run:** black and ruff on the two scripts, and detect-secrets. The only executed counts are the validator's checks and its 6 breaks.

## Changes since `b2401c0`

Bounded correction after review. The Part A and Part B facts are unchanged: `c11.json` is byte-identical, with 336 Initiative facts and 58 gain levels.

**Entry routes** (`derive_c11.py` › `ROUTES`, regenerated into `correspondence.json` and `inventory.json`):
- **Corrected:** Simulacrum. The row cited `spells.md`:5007 and was classed `silent`. It now cites 5009, "It obeys your commands and acts on your turn in combat.", as `on_creator_turn`.
- **Added placement rows (3):**
  - True Polymorph, `spells.md`:5674, `after_creator`;
  - Black Pudding Split, `monsters-A-Z.md`:1936, `acts_on_its_initiative`;
  - Ochre Jelly Split, `monsters-A-Z.md`:12494, `acts_on_its_initiative`.
- **Added silent rows (8):**
  - Efreeti Bottle, `magic-items.md`:1908;
  - Ring of Djinni Summoning, 3499;
  - Hat of Many Spells, 2367;
  - Wand of Wonder, 4923;
  - Bag of Beans at 899, 911 and 919;
  - Troll Spawn, `monsters-A-Z.md`:17331.
- **New fields on every row:**
  - `basis` (`explicit`, `inherited` or `general_rule`), with `inherits_from`;
  - `record_under_d1a`;
  - `branches`, on Find Steed only, holding the approved three.
- **Removed field:** `decision`.
- **Inventory:** Part C now records `by_basis`, `effects_recorded_under_d1a`, `find_steed_branches`, `readings_to_check`, `not_entry_routes` and `decisions` (D1 A, D2 a, Owner, 2026-12-05). `waits_on` is removed, and `typed` is renamed `typed_in_c11_json` (still 0).
- **Counts:** 25 effects in 27 rows became 34 effects in 38 rows. Effects with a stated placement went from 15 to 19. The 34/6 lists in Part A are unchanged.
- **Official PDF check:** the four new clauses read the same in the official PDF: p.163 (Simulacrum), p.170 (True Polymorph), p.265 and p.312 (the Splits).

**Validator** (`validate_c11.py`):
- **The defect.** The old sweep missed "acts on your turn", "turns immediately after" and "acts on its Initiative". It checked only that a line was traced, never that the row's kind matched the line's words.
- **The fix.** The new `check_routes` has its own clause-to-kind table and checks every row. It is wired into seven route breaks.

**Docs:**
- `OWNER-DECISION.md` records the decision and the corrections, and adds the Split reading.
- `schema-24-delta.md` carries a separate in-worktree edit recording D1 A / D2 a. It is committed here as found.
