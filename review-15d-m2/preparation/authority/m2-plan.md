# CRD Issue 15d (#231) M2 preparation: martial party, levels 1–5

**Planning only.** M1 is not accepted (the Owner plays it on 29 December 2026). Nothing here delivers, records, certifies or credits anything. Hard stop: no M2 family is built before M1 acceptance (#231, "Deliver milestone 1's protections before delivering new families").

## Binding checked

Every value is re-derived by `tools/m2_probe.py` from this checkout. The probe fails on any drift.

| Item | Value |
| --- | --- |
| Code | merged #266, `98469ace` |
| Oracle | `srd-5-2-1-corpus-8781d4e0-a3b-c27.json`, SHA-256 `919da727…f392b`. It is the only oracle for package `1299484e-…` that `oracle.py` does not supersede. |
| Release / schema | `5.2.1-corpus.8781d4e0-a3b` / `5d-representation-schema-39` |
| Projection / override set | `25e1654b-…` / `521a6242-…` (base). Both are read from the inventory header; this probe does not recompute them. |
| Manifest / adapter | `15b-manifest-24` / `15b-d20-33` (`capability.py`) |
| Source | `docs/sources/community/dnd-5e-srd-markdown/` |

I used the committed oracle, not a scratch store. The native successor builder needs the private release store, so a C28 preview is the user's run (see `../../../review-15d-m1/native-c27/README.md`).

## What M2 must show (#231)

The exit condition: "Barbarian, Fighter, Monk and Rogue, plus the martial capabilities of Paladin and Ranger, work with applicable background, species and origin feats. Deliver rests, healing, resources and everyday actions, including Grapple, Shove, Hide and Help. Record precisely which later caster or higher-level options remain open."

**Scope used here.** The probe derives level 1–5 features from C27's typed progression for the six classes and their single SRD subclasses. The result reconciles one-for-one with every `#### Level N:` heading (N ≤ 5) in `classes.md`: 68 features, no difference in either direction. The 6 class records (core traits and progression) and 6 subclass roots bring the total to 80 rows. The probe also covers these shared groups:
* actions (17);
* conditions (5);
* rests, healing and resources (7);
* progression (4);
* all backgrounds (4);
* all species (9);
* the 10 feats a level 1–5 character can hold;
* the 54 adventuring-gear records.

**Not covered by the probe.** The inventory tags 1,960 rows M2 provisionally. `m2_rows_outside_probe` counts the M2-tagged rows the probe does not cover, by prefix and kind:
* 156 `class_feature` rows of level 6–20 features of these classes. The issue puts them in M4.
* 393 `monsters.*` group headings (`general_rule`), which look mis-tagged;
* weapons (125), armor (39) and tools (47). Weapons and armor already execute on the roster, and their M2 audit is separate.
* glossary (364, 48 of them conditions) and play (123) rows not named above.

The canonical inventory is not re-tagged. M2 scope is this plan's; the tags stay provisional and untouched.

## Where the six classes stand (C27 plus runtime)

`fact_presence` (in `data/m2-coverage.json`) only says whether a component carries *some* mechanical fact. It does not say that the component's clauses are typed. For example, EX-06 and EX-08 carry facts while named clauses stay prose. Runtime status comes from `data/runtime-status.json`, where every entry quotes its site and the probe re-finds the quote.

Across the 80 class rows, 24 have facts on every component, 10 on some and 46 on none. Gain-level-only facts count as none.

| Class | Executes today (evidence) | Guard: precise refusal before any die | Gap: no route, or untyped |
| --- | --- | --- | --- |
| Barbarian 1–5 | Rage and its benefits (`Operation.RAGE`); Danger Sense on admitted saves; Unarmored Defense; Weapon Mastery; Fast Movement; Primal Knowledge | Extra Attack (`economy.py:151`) | Reckless Attack and Frenzy are not selectable. Level 4 (ASI) and 5 are not admitted gains. |
| Fighter 1–5 | Fighting Style feats (C26); Weapon Mastery; Remarkable Athlete (Initiative, Athletics) | Champion 3: every attack (Improved Critical in `ATTACK_CONTRIBUTORS`); Extra Attack; every non-Initiative check of a Fighter 2+ (Tactical Mind) | Second Wind, Action Surge and Tactical Shift have no operation. Fighter 3 and 4 are not admitted. (Fighter 1 as a new class is multiclassing, M4.) |
| Monk 1–5 | Unarmored Defense; Slow Fall; Unarmored Movement (typed, but unreachable) | Every Monk attack (Martial Arts holder-wide); attacks against Monk 3 (Deflect Attacks) | Focus, Uncanny Metabolism, Stunning Strike and Open Hand Technique. Monk 2+ is not admitted. |
| Rogue 1–5 | Ordinary non-Finesse, non-Ranged attacks; Expertise is a typed choice that sheet legality reads (its check bonus was not traced) | Finesse/Ranged attacks (`attacks.py:1465`); attacks against Rogue 5 (Uncanny Dodge) | Cunning Action, Steady Aim, Cunning Strike and Thief features. Rogue 3 and 4 are not admitted. (Rogue 1 as a new class is multiclassing, M4.) |
| Paladin 1–5 (martial) | Weapon Mastery; Fighting Style feats | Extra Attack | Lay on Hands (in scope; amount entry decided by the Owner 27 Dec), Channel Divinity, Divine Sense and Sacred Weapon. No Paladin level gain is admitted. |
| Ranger 1–5 (martial) | Weapon Mastery; Fighting Style feats. Deft Explorer's Expertise is a typed choice; its check bonus was not traced. | Hunter 3: every attack (Hunter's Prey) | Hunter's Prey options. No Ranger level gain is admitted. |

**Missing table columns** (checked from the `<th>` headers):
* the Rogue's **Sneak Attack** column (1d6, 1d6, 2d6, 2d6, 3d6);
* the Monk's **Martial Arts** column (1d6 ×4, then 1d8).

Every other column is typed: Rages, Rage Damage, Weapon Mastery, Second Wind, Focus Points, Unarmored Movement, Channel Divinity, Favored Enemy and Prepared Spells. The probe compares each typed column's level 1–5 cells with C27's value at that level, and all of them match. Paladin and Ranger spell slots are M3.

"Weapon Mastery" in the table means that the eight mastery properties execute on the roster. Per-class choice legality was not re-traced. `advancement.py` notes that the Rogue's proficiency restriction is not executed.

## Shared rules

* **Actions.**
  * Execute: Dash and Disengage, as the action, inside a move.
  * Help executes only as first aid: the `stabilize` procedure reads `glossary.help/assistance`.
  * Typed but with no operation:
    * Hide: DC 15 Stealth, cover and obscurement. Line of sight is prose and needs #211 sight.
    * Help's Assist an Ability Check and Assist an Attack Roll options.
    * Dodge.
  * Search, Study and Influence carry judgment codes. They can roll through `difficulty_check`.
  * Untyped: Improvised Weapons, and the Bonus Action and Reaction glossary entries.
* **Grapple and Shove.** The damage option of Unarmed Strike executes. Grapple and Shove are refused (`attacks.py:359-366`). C27 types only "has the Grappled condition" (EX-08), and Shove is wholly prose (EX-09).
* **Rests.** The episode executes, including interruptions, resumption and Rage time.
  * Short Rest: spending Hit Point Dice is refused by name (EX-07).
  * Long Rest: it restores HP. It refuses for Exhaustion, a reduced maximum, temporary HP, spent Hit Point Dice or a reduced ability.
  * Exhaustion −1 is already typed (EX-16), so that refusal is a runtime gap over existing authority.
* **Healing.** Potion of Healing and Healer's Kit are prose (P2-08). `glossary.healing`, `glossary.hit_point_dice` and `glossary.temporary_hit_points` carry no facts.
* **Origins.** Every species is partly typed. Darkvision is prose for every species that has it.
  * Elf and Tiefling are refused character levels 3 and 5, for any class, and Dragonborn and Goliath level 5. This is an over-refusal for M2: admit the levels (P0-02; `contract-notes.md` §3).
  * Savage Attacker blocks every attack by its holder.
  * Alert is an Initiative contributor guard.
  * Background starting equipment is prose.

## Proposed rules-package and runtime work

The full list, with shapes, dependencies and computed test leads, is in `data/proposed-facts.json`. Priority order for one integrated M2 candidate:

| Id | Item | Kind of work |
| --- | --- | --- |
| P0-01 | Long Rest Exhaustion −1 | Runtime only; the authority exists |
| P0-02 | Admit level gains whose features execute or refuse precisely, including Paladin/Ranger nonspell levels and the species levels 3 and 5 | Code review of `REVIEWED_LEVELS` / `REVIEWED_SUBCLASSES` / `SPECIES_LEVEL_GRANTS` |
| P1-01 | Extra Attack ×5 | Likely reuses `action_allowance` |
| P1-02 | Sneak Attack and its column | Likely a new family |
| P1-03 | Martial Arts | New families (weapon set, die, Dexterity substitution) |
| P1-04 | Grapple, Shove, escape | New facts; the size limit follows the source and needs a validation widening (implementation only) |
| P1-05 | Second Wind, Tactical Mind, Tactical Shift | Reuses `feature_uses` and `action_economy`; healing addend to confirm |
| P1-06 | Action Surge | Reuses `feature_uses` and `action_allowance` |
| P1-07 | Short and Long Rest benefits | New rest-benefit facts |
| P2-01…P2-08 | Bonus-action actions and Focus; Help/Dodge/Hide operations; optional activations; defensive Reactions; subclass level-3 features; origin traits; Uncanny Metabolism; healing items | Mixed |
| P3-01…P3-03 | Paladin/Ranger caster boundary; Lay on Hands; species grants | None needs an Owner decision: P3-02 follows the Owner's 27 Dec ruling (existing choices); P3-01 and P3-03 admit advancement |

Readiness contracts for Tactical Mind, Sneak Attack, Extra Attack, Hit Point Dice and Lay on Hands are in [`contract-notes.md`](contract-notes.md) and [`data/readiness.json`](data/readiness.json).

**Legitimate GameMaster judgments** (keep them, and give each a reachable decision):
* Help's "The GM has final say" (EX-11);
* Influence, Search, Study and Improvised Weapons (`gamemaster_latitude`, `subjective_judgment`, `open_ended_effect` on C27);
* the rest-activity attestations already in use.

Everything else in P0–P2 is deterministic or a player choice: Sneak Attack eligibility, the Martial Arts die, Extra Attack, Grapple/Shove DCs, rest benefits, Second Wind and Action Surge. Positions come from #211, not from GM judgment.

## Successor, schema, recording and recertification

* **One successor.** Bundle P1/P2 facts into one reviewed successor (C28) unless a concrete semantic decision forces a split. Expect a schema mint (40) for:
  * Sneak Attack, Martial Arts, Grapple/Shove, rest benefits, optional riders and character Reactions;
  * Extra Attack, Action Surge and Second Wind, which may fit existing families.
* **Process** (as for C27; see `review-15d-m1/native-c27/README.md` and `recording-c27/`):
  1. candidate JSON with derive and validate;
  2. schema patch in a sandbox;
  3. native preview, run by the user against the private store;
  4. `delta_check`;
  5. Codex approval under the Owner's standing delegation;
  6. recording;
  7. schema landing together with the recording;
  8. certificate rebind;
  9. inventory rebind.
* **Fingerprints that move, as a lower bound.** From the inventory's `certificate_inputs`, with record targets expanded to their components: `rest` (P1-07) and `stabilize` (P2-02, through `glossary.help/assistance`).
  * Separate pins to check, listed in `other_pins`:
    * `capability.GRANT_BASELINE` counts. No proposal target is in it today.
    * The `certify_template` digests of records the runtime names: the Orc, Halfling, Goliath and Dragonborn (P2-06), Sneak Attack, Martial Arts, Unarmed Strike, the rests, and others.
  * Each new consumer adds its own certified inputs.
  * Every certificate still rebinds to the C28 projection, as each earlier successor did.
* **Release pins.** The probe lists 13 files that name the C27 oracle file by name. `test_certification.py` and `test_c27_release.py` pin it through other names, so check them too.
* **Test dependencies.** `test_leads` lists the test files that name each proposal's records. These are leads; for R-TM, R-SA, R-EA and R-HPD, `readiness.json` names the exact published tests that flip and those that must keep passing. The R-TM flips include the M1 playtest tests, so they land only in the integrated M2 candidate, after M1 acceptance. Counts: P1-02 has 27, P2-06 has 36 and P1-04 has 12. P1-03, P2-01, P2-03, P2-07 and P3-02 have none (no existing test names them).

## Decisions and boundaries to surface (not decided here)

1. **Paladin and Ranger spells (P3-01).** Smite, Faithful Steed, Hunter's Mark (Favored Enemy, Hunter's Lore) and the Warrior cantrips are cast in M3. Advancement is not held for them. A Channel Divinity save DC is computed through the referenced spell save DC (8 + Charisma modifier + Proficiency Bonus), with no casting prerequisite (R-CD-1, a derived reading, not an open point). Divine Sense and Sacred Weapon need no save.
2. **Lay on Hands (P3-02): decided by the Owner, 27 December 2026 (final):** "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned." Contract and test vectors: `contract-notes.md` §2, readiness R-LOH. A generalized amount-entry contract stays the Known Unknown "Parameterized adjustments" for M3. Hit Point Dice spending is a parameterless mechanical decision (R-HPD).
3. **Tactical Mind and Sneak Attack prompting: derived readings, not decisions** (R-TM-1…3, R-SA-1…2; `contract-notes.md` §4). They follow from the source, #231, OD-M2-1 and the Owner's hidden-preference precedent. No question is pending with the Owner.
4. **Grapple/Shove size: settled by the source** ("no more than one size larger than you"). Typing it needs the validation widening that `known_unknowns.md` tracks as "Counterpart establishment outside transport". That is implementation work, not a policy question.
5. **Dated `known_unknowns.md` note.** It still lists Long Rest Exhaustion removal as residue, but C27 types it (EX-16). Its owner should reconcile it.

Multiclassing stays M4 per #231. Starting at a higher level directly is not traced (`runtime-status.json`, unknown).

## Integrated candidate order

1. After M1 acceptance: P0-01 and P0-02 (runtime only, no successor).
2. In parallel, prepare the C28 candidate data for P1, then P2.
3. Land the schema with the recording, then the runtime consumers, each with a delivered-Turn witness (#231 AC6). Flip each named refusal test deliberately.
4. Run one inventory rebind and one CI on the integrated head, then the M2 Owner playtest:
   * a martial party through creation, combat, a check, recovery and advancement;
   * reload.

## Reproduce

With Python 3.12 and the standard library only. Paths resolve from the script, so any working directory works:

```
python review-15d-m2/preparation/authority/tools/m2_probe.py           # summary, exits 1 on any problem
python review-15d-m2/preparation/authority/tools/m2_probe.py --check   # fixture equals checkout and 0 problems
python review-15d-m2/preparation/authority/tools/m2_probe.py --write   # regenerate data/m2-coverage.json
```

## Limitations

* **Not read.** ADR-0003, ADR-015b and `review-15d-m1/recording-c27/README.md` were not read. Of the manifest, only the `RAGE` entry and the status list were read.
* **Tests.** Only the tests named in `readiness.json` were inspected, and only by name and assertion. The other test leads are name matches. No test was run.
* **Tool lint.** `tools/m2_probe.py` passes Black and Ruff.
* **Graphify was not run,** because the task forbids it.
* Runtime status is hand-reviewed at quoted sites.
  * The probe proves the quotes still exist, not the behavior.
  * No test or suite was run.
  * The current holder-wide scope of the check and defense contributor sets was not re-traced after M1's narrowing.
* "Gap" entries record that no operation exists. Whether a GameMaster proposal naming one is refused or narrated around was not traced; check it against AC6 before claiming a guard.
* Projection and override set are taken from the inventory header, not recomputed.
* Proposal shapes are leads from existing family names, not schema designs.
