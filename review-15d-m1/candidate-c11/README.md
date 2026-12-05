# C11: creature Initiative and subclass gain levels (CRD Issue 15d, milestone 1)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks C10. Dependent code is not changed. One Owner Decision (`OWNER-DECISION.md`) is open; it doesn't change anything below.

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
- **Troll Limb.** The allowlist admits it to roll its own +1, but the Troll's trait says the limb "acts immediately after the troll's turn" (D1). No production path severs a limb today, so this is wrong only if a GameMaster places one directly.
- **6 creatures enter play only through an effect that fixes their turn:** the four spell creatures, the Troll Limb and the Figurine's Giant Fly (`inventory.json` › `enters_only_through_its_effect`). The Avatar of Death is the one stat block defined inside an effect that says nothing about turn order, so it rolls its own Initiative.
- **34 other allowlisted creatures** have at least one route that places them immediately after their creator. These include animals from the Bag of Tricks or a Figurine of Wondrous Power, and elementals from items. As stand-alone creatures they roll their own Initiative.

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

## Part C: entry routes (evidence; typing waits on D1)

25 effects (27 rows) that bring a stat block into play:
- 15 state a placement: 13 "immediately after the creator", Find Steed and Find Familiar;
- Pact of the Chain's special forms follow Find Familiar's rule;
- 9 are silent.

Plus 4 general rules: controlled mount, independent mount, transformation and group roll. The rows came from a search for stat-block wording and bold creature names; Goat of Travail's ambiguous bold cue is noted on its row. The validator sweeps the four creature files for any placement clause not traced here and finds none. That proves the placement clauses are complete, not that every creating effect was found.

## Files and identities

| File | SHA-256 |
| --- | --- |
| `c11.json` (the candidate) | `96fc4d7f200282337c7802e066255637d296aafac7780b53e870fa80a819d92f` |
| `correspondence.json` | `c41eb17a2e779135278146142db33284919702fc064e207baef7e3e4b28bd7d3` |
| `inventory.json` | `2295ddf9c474d6b3bc4598027e711e421f2c17f80fe013456c1c87d76ea2d68c` |

- `derive_c11.py` writes the three files and gives byte-identical output across runs (checked twice).
- `validate_c11.py` shares no parser with the derivation. It writes `validation.json`; the result is **PASS**:
  - every printed line is claimed once, and the 332 (AC, modifier, score) triples equal the official PDF's;
  - the explanation categories recompute identically from the printed ability grid;
  - 58 headings map one-to-one, at levels that agree with each class table and with the one level C10 already states;
  - no placement clause is untraced;
  - 38 option records are excluded;
  - all **6 deliberate breaks are caught**: a bumped modifier, the Gray Ooze score "corrected" to 8, a dropped profile, Initiative invented for a summon, a level-14 feature typed at 3, and a duplicated subclass fact.

Rerun from the repository root (Python 3.12; the scripts put this checkout's `src` first and assert it):

```
python -X utf8 review-15d-m1/candidate-c11/derive_c11.py
python -X utf8 review-15d-m1/candidate-c11/validate_c11.py
```

## What comes next (not done here)

1. **Review and decision.** Independent review of this raw candidate. The Owner's answer to D1/D2. That answer is a design decision about what the update records. It accepts nothing; acceptance is step 4.
2. **Schema 24.** The schema-24 code and lift as a patch, built to `schema-24-delta.md`, plus the D1 family if chosen.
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
