# M2 character builds: options, vectors and invalid controls (CRD Issue 15d, #231)

This is planning data for Milestone 2, "Play a level 1–5 martial party". It is
not evidence. M1 is not accepted, and these files give no acceptance credit,
deliver no family, and touch no product, test-suite, inventory or governing file.

* **Checkout.** Merged #266, `98469ace`. This hash comes from the session's git
  snapshot; git commands were not available to re-read it. Graphify was not
  run, because this task excluded the graph.
* **Release.** C27, schema 39. The oracle is
  `srd-5-2-1-corpus-8781d4e0-a3b-c27.json`, SHA-256 `919da727…`. The probe reads
  projection `25e1654b-2db5-5d8a-b340-f0a060407f29` from the checkout's index.
  That is the same id [choiceinv.py](../../../review-15d-m1/m1-choice-inv/choiceinv.py)
  records.
* **Versions.** Adapter `15b-d20-33`, manifest `15b-manifest-24`, as recorded
  in the M1 readiness section.

## Files

| File | What it holds |
| --- | --- |
| [options.json](options.json) | The applicable choices: 4 backgrounds; 9 species with their variants, level grants and lineage or legacy spells; 4 Origin feats and the level 4 General feats; Fighting Styles; tools and their kinds; starting packages; mastery rules per class; the weapon (38) and armor (12) maps; armor rules; Unarmored Defense; the level 3 subclasses. Each row carries its C27 record/component, an anchor and a status. |
| [vectors.json](vectors.json) | Six playable-intent vectors for levels 1–5, one per M2 class key. Each `expect` entry is a proof key `<id>.L<n>.<field>`. Each vector also lists unresolved spell and prose dependencies, and `today`: table membership and contributor listings. |
| [invalid.json](invalid.json) | 34 invalid controls with checked rule anchors, and 8 legal alternatives: other masteries and tool kinds that must raise no rule code. |
| [check_builds.py](check_builds.py) | The offline checker (stdlib only; never imports `afterworlds`). |
| [probe_setup.py](probe_setup.py) → [setup_probe.json](setup_probe.json) | A read-only dry run of the product's own option, edit and refusal helpers over the vectors' and controls' values. |
| [probe_listed.py](probe_listed.py) → [listed_probe.json](listed_probe.json) | A read-only C27 dry run of two scopes the existing tests leave open: the Monk base AC offer and read, and Alert against Remarkable Athlete's Initiative. |

Statuses:
* `exact`: typed in C27 and read by a named code path.
* `guard`: a named runtime path refuses or holds it before any die or write.
* `unknown`: not established either way here.
* `gap`: prose-only in C27, or no code path.

A listed contributor is table membership, not a witnessed refusal. Where code
executes a listed key, the vector's `executed_despite_listing` names the line.
A scoped entry also records the operations it reaches and the existing tests
that show it. Tests and dry runs are on C27: `selected_index` is
`real_index`, projection `25e1654b…`.

| Listed key (vector) | Executed where | Not executed / not credited |
| --- | --- | --- |
| Rage (Barbarian 1) | ability checks: lifted from the hold; raging Strength checks get Advantage | a raging check after an unrecorded end refuses |
| Primal Knowledge (Barbarian 3) | raging checks with the option's skills may use Strength | a raging contest with an option skill refuses; so does the option before the Rage |
| Danger Sense (Barbarian 2) | Dexterity saves only, none while Incapacitated | no other save reads it |
| Remarkable Athlete (Fighter 3) | Initiative and Athletics Advantage, in code | **not reached by this vector**: Tactical Mind (Fighter 2+, no executor) refuses every non-Initiative check, Athletics included; Alert refuses this vector's Initiative; Fighter 3 is refused by the table |
| Monk Unarmored Defense (Monk 1) | the AC read with `monk_unarmored_defense` recorded (offered on C27; AC 15 for this vector) | inert in armor or behind a Shield; refuses if unrecorded and different; from Monk 3, Deflect Attacks refuses the AC read first |

Existing tests: 17 passed, focused, with `--no-cov` (rtk summary). They are
listed in each entry's `evidence`. The two scopes no test covers are in
`listed_probe.json`. Still listed with no executor: Tactical Mind, Alert,
Deflect Attacks, Martial Arts, Savage Attacker, Sneak Attack (Finesse or
Ranged), Improved Critical, Grappler, Hunter's Prey and Uncanny Dodge.

## Run

```
python -I review-15d-m2/preparation/builds/check_builds.py
python -I review-15d-m2/preparation/builds/probe_setup.py    # about a minute; asserts it imports this checkout's src
```

The probe adds `venv/Lib/site-packages` to its path. That is the Windows venv
layout; elsewhere, run it with a Python 3.12 environment that has the
project's dependencies.

What the checker does:
1. It refuses unless the oracle hash and schema match the pin.
2. It checks `options.json` against C27, the SRD and the code tables:
   * every `file:line#phrase` citation;
   * each typed/prose claim, where typed means facts on the component or its
     options;
   * that each species and background lists every component;
   * variant enums, spell kinds and lineage keys;
   * that species level grants equal `SPECIES_LEVEL_GRANTS`;
   * that the class sets of the packages and mastery rules are complete;
   * that the Fighting Style feats equal the C27 style feats;
   * that the weapon and armor maps are complete and agree with C27.
3. It applies 16 in-memory mutations, one per check above or more. Each must
   be caught by its own check alone.
4. It recomputes every vector from C27 facts:
   * scores, increases and caps;
   * HP, including Toughness and retroactive Constitution;
   * AC and Speed;
   * PB, XP, resources and slots;
   * saves, skills and Expertise;
   * masteries, Fighting Style and subclass level;
   * training, tool kinds (per tool), species variants and resistances;
   * gold and items, parsed from the anchored Markdown.
5. It compares each vector's `today` with the runtime tables, read with `ast`.
6. It runs the 34 controls (exact codes) and the 8 alternatives (no rule code).
7. It checks every citation in `vectors.json` and this README.

Result at writing: `PASS`.
* Options: 59 citations, 119 C27 claims, 25 records; 16/16 mutations caught.
* Vectors and README: 61 citations.
* 6/6 vectors.
* 34/34 controls and 8/8 alternatives.
* 240 unique proof keys, digest `3e8c60ab450d951e…`.

Option-level facts: C27 has 81 facts that sit on component options rather
than on components. Only the tool-kind facts matter to these builds, and the
checker reads them. The rest are tool activities and checks, Attack's equip
option, Dash, Help, Prone and travel pace; no vector derivation uses any of
them.

## The six vectors (intent; nothing here is accepted)

| Id | Build | Varies | Gains after level 1 |
| --- | --- | --- | --- |
| `m2b.barbarian.orc_soldier` | Orc, Soldier, Savage Attacker, standard array | Unarmored Defense, Con increase at 4 (HP 52 at 5), rolled HP, Fast Movement 40 | 2, 3 advance; 4, 5 refused |
| `m2b.fighter.human_criminal` | Human (Versatile: Skilled; Skillful), Criminal | +1/+1/+1, Great Weapon Fighting, Chain Mail, Grappler at 4 | 2, 5 advance; 3, 4 refused |
| `m2b.rogue.halfling_criminal` | Halfling, Criminal, point cost 27 | Expertise, rolled 1 on a Hit Point Die, ASI +2 | 2, 5 advance; 3, 4 refused |
| `m2b.monk.wood_elf_sage` | Wood Elf, Sage (Magic Initiate, Wizard) | Speed 35, then 45; Monk Unarmored Defense; no mastery | all refused |
| `m2b.paladin.dwarf_acolyte` | Dwarf, Acolyte (Magic Initiate, Cleric), package B | Dwarven Toughness, Shield, Defense at 2, slots | all refused |
| `m2b.ranger.dragonborn_soldier` | Dragonborn (gold, Fire), Soldier, package B | Archery at 2, Deft Explorer, Favored Enemy, slots | all refused |

Gnome, Goliath and Tiefling have no vector. Their rows in `options.json` carry
each one's status.

## Product cross-check (`setup_probe.json`)

The probe starts from the test builder's legal sheet (an Elf Sage with 7 HP)
and swaps in only the values each section names. Findings about the rest of
the sheet are builder artifacts and are not reported.

**Legal choices.** The product offers and records each vector's choices:
* **Masteries.** `mastery_legality.choices` offers exactly the kinds the
  checker admits: Barbarian 28, Fighter 38, Rogue 19, Paladin 38, Ranger 38;
  the Monk has none. `mastery_legality.edited` accepts each vector's picks.
* **Tools.** `validation.tool_variants` returns the checker's kinds: Gaming
  Set 4, Musical Instrument 10. `tool_variant_failure` admits each pick
  ([validation.py](../../../src/afterworlds/services/dnd5e_state/validation.py),
  `src/afterworlds/services/dnd5e_state/validation.py:343#def tool_variants`).
* **Fighting Style.** The product offers each vector's feat and accepts it
  through `fighting_style.edited`:
  * Fighter at level 1: 4 options;
  * Paladin at level 2: 5 style options plus 7 Blessed Warrior cantrips;
  * Ranger at level 2: 5 style options plus 11 Druidic Warrior cantrips.
* **Level 4 feat.** With the vector's scores, the product offers each vector's
  feat.
* **Level 1 scores and background.** With the vector's background, base scores
  and increases recorded, `feat_legality` finds nothing, for all six.

**The same helpers on the controls:**

| Control | Checker | Product |
| --- | --- | --- |
| background off-list / bad pattern | rule code | refused ("cannot increase wisdom"; "[2, 2] are not one of its patterns") |
| Grappler below 13 | `feat_prerequisite` | not offered |
| Rogue longsword / Barbarian longbow / Monk spear mastery | rule code | not offered |
| Fighter fourth mastery | `mastery_count` | refused (`InvalidStateError`: "Fighter 1 allows 3") |
| Paladin style at 1 / Rogue style | rule code | not offered |
| unknown tool kind / Musical Instrument kind on a Gaming Set | `tool_variant` | refused by `tool_variant_failure` |
| Standard Array not a permutation / point cost over 27 | rule code | **no finding: gap** (the method is not recorded; scores are only bounded 3–18) |

**Table membership against real advancement.** For all 24 vector gains
(levels 2–5), `advancement.gain_refusal` agrees with the table membership the
checker reads (`gains_agree_with_table: true`):
`src/afterworlds/pipeline/rpg/advancement.py:310#def gain_refusal`.

The real verdict names what blocks each gain, for example "Level 4 in this
class brings ability score improvement, rages, weapon mastery, which needs a
choice or a sheet change this sheet cannot record yet." No vector gain reaches
the species step. Three gains the class row admits were therefore probed with
a refusing species, and the species refusal was witnessed for each:
* Fighter 5 as Dragonborn: "Draconic Flight";
* Rogue 5 as Elf: "an Elven Lineage spell";
* Barbarian 3 as Tiefling: "a Fiendish Legacy spell".

**What a setup proposal can carry.** Setup validates the proposal only as
`Dnd5eCharacterState`
(`src/afterworlds/services/rpg_setup.py:243#Dnd5eCharacterState.model_validate(proposal)`).
That model has `extra = "forbid"`, so any field it lacks is rejected. The
probe lists the model's 43 fields and records which fields the product's own
edits change.

| Vector field | At setup today | Evidence |
| --- | --- | --- |
| items, armor, Shield, package A/B | not representable | No state field. Worn armor is read from the turn character's items (`src/afterworlds/pipeline/rpg/defense.py:373#for item in character.items`). |
| score method | not representable | No field. Scores are only bounded (`src/afterworlds/pipeline/rpg/feat_legality.py:169#Standard Array, Point Cost or 4d6`); see the gap above. |
| masteries | after setup, on the sheet | The edit records a `ChoiceRecord` with a `schema_id`, which a proposal cannot state (`src/afterworlds/services/rpg_setup.py:280#a proposal cannot state the choice's schema`). |
| Fighting Style feat | representable | The edit adds a plain `feats` entry sourced `classes.<class>.fighting_style`. If omitted, setup notes it rather than blocking. |
| a feat's own increase (ASI) | on the setup screen | `src/afterworlds/services/rpg_setup.py:295#own increase cites a ChoiceRecord a proposal cannot state` |
| gold, scores, background increases, feats, skills, Expertise, tools and kinds, HP, speeds, resistances | representable | State fields exist. Scores, increases and tool kinds are judged above; species traits and HP are not judged with the vectors' species. |
| levels 2–5 | refused as in the vector table | `gain_refusal` |

**Heavy armor below its Strength minimum** is a `guard`, no longer an unknown.
The product holds the move and does not apply the SRD's −10 ft
(`src/afterworlds/pipeline/rpg/spatial_turn.py:2619#return ARMOR_STRENGTH_HELD`).
Three existing tests were run focused, with `--no-cov`, and gave 7 passed:
* `tests/pipeline/rpg/test_c22_grant_runtime.py:513#test_worn_armor_below_its_strength_requirement_holds_the_move`;
* `tests/pipeline/rpg/test_c22_grant_runtime.py:120#test_fast_movement_adds_ten_feet_unless_in_heavy_armor`;
* `tests/ingestion/mechanical/test_armor_speed_on_published_release.py:220#test_plate_below_its_strength_holds_the_move`.

`ctl.chain_mail_below_strength` keeps the SRD value (20 ft) as the M2 target.

## Deferred, waived or gap

Nothing here is **waived**. The issue doc records no rules waiver; its
"waived" is billing only.

* **Deferred, by a named path.**
  * Masteries are made after setup, on the sheet.
  * A feat's increase is made on the setup screen.
  * Spells, slots, prepared spells, Favored Enemy, Divine Smite, Find Steed,
    Magic Initiate, the lineage and legacy spells, and the Blessed and Druidic
    Warrior cantrips are recorded per vector for M3 casting. M2 must record
    which stay open (the #231 exit condition).
* **Gap that M2 must close for these builds:**
  * every refused gain;
  * the species level grants (Elf and Tiefling at 3 and 5; Dragonborn and
    Goliath at 5);
  * the listed contributors that have no executor (the table above), and the
    masks they put on executed ones (Tactical Mind, Alert, Deflect Attacks);
  * no record of the score method, so standard-array and point-cost violations
    pass setup;
  * starting equipment outside the proposal;
  * prose-only C27 values: Sneak Attack dice, the Martial Arts die, Lay on
    Hands, Second Wind and Extra Attack use, Breath Weapon and Adrenaline
    Rush.
* **Not vectored.** Gnome, Goliath and Tiefling are statused but not built;
  only the Tiefling's level 3 refusal is witnessed.

## Limitations

* No setup route, database or Accept was run. The probe calls helpers on
  builder sheets, so whole-sheet acceptance of any vector is not established.
* The level 1 judges kept the builder's Elf species. Human Versatile, species
  traits, the vectors' HP maxima, skills and Expertise were not judged by the
  product.
* The Owner Decision A overlap and the rest-swap of masteries are not checked.
* Codes no control raises: `armor_untrained`, `subclass_missing`,
  `primal_knowledge_pick`, `mastery_duplicate`, `expertise_count`,
  `skill_source_missing`, `spell_dependency`, `tool_choice`, `unknown_record`
  and `today:listed`.
* The sibling `../progression/probe_creation.py` judges builder sheets only: an
  Elf Sage, 7 HP, and Human only to neutralise species. Its species and HP
  findings are builder artifacts. This probe adds the vectors' and controls'
  own values where it swaps them in.
