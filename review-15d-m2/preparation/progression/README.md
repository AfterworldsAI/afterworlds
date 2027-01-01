# CRD Issue 15d M2: class progression, levels 1-5

Planning only, at merged #266 (`98469ace`). Nothing here is acceptance or test evidence. Scope: single-class Barbarian, Fighter, Monk, Paladin, Ranger and Rogue at levels 1-5 with their SRD subclasses. Origins/equipment ([builds](../builds/README.md)), the C27 schema ([authority](../authority/README.md)), shared actions and the party model ([party](../party/README.md)) are other lanes.

| File | What it is |
|---|---|
| [matrix.json](matrix.json) | One row per table gain, column change and subclass feature: SRD anchor, inventory ids, C27 entitlements and typed facts, `creation`/`advance`/`play` status, milestone, code paths, positive and refusal controls for future tests. Also `chronology`, `feat_alternatives`, `decisions`, `settled`, `drift` |
| [validate_matrix.py](validate_matrix.py) | Offline check of every machine-checkable claim against this checkout; exits 1 on drift |
| [probe_creation.py](probe_creation.py) | Spell-access differential through an offline mirror of `rpg_setup._judge` |
| [probe_chronology.py](probe_chronology.py) | Level 4→5 with the subclass and feat unmade, and every class level's `gain_refusal` text |

Run each from the repository root: `python review-15d-m2/preparation/progression/<file>.py`. They use `real_index()` from `tests/services/dnd5e_state/builders.py`, import `afterworlds` from this checkout's `src/`, write nothing, and run no pytest.

Statuses: `evidence` means the code does it and a named test exists and names the row's record, class or a stated witness. That test was **not run**. `guard` means refused by name before any die or write. `gap` means missing, with the missing part stated. `unknown` states its question. `n/a` says why.

## What the checkout shows

1. **Advancement is an allowlist** (`REVIEWED_LEVELS`). With the species neutral, these levels are admitted: Barbarian 2-3, Fighter 2 and 5, Rogue 2 and 5. From level 1 the furthest a character reaches is Barbarian 3, Fighter 2 or Rogue 2. Monk, Paladin and Ranger stay at 1. Every level-4 refusal is the allowlist's own text (C5). Creation accepts levels that advancement refuses (D-1).
2. **Blanket refusals.**
   - Every Paladin and Ranger level 2-5 is refused because it names "prepared spells".
   - An Elf or Tiefling is refused the whole of character levels 3 and 5, and a Dragonborn or Goliath level 5 (`chronology.as_built_elf`).
   - Under OD-2, M2 removes both refusals: `m2p.cross.caster_level_gain_without_spells` and `m2p.cross.species_level_grants`.
3. **Chronology at levels 4 and 5.**
   - An unmade level-4 feat blocks the next level (`rpg_sheet._blocking`, C1).
   - Setup refuses a level-3+ sheet with no subclass. A *stored* sheet already without one is still admitted to the next level, because advance's revision judge lets through a fault the sheet already had. Play then refuses what a subclass feature could change (C2).
4. **Attacks refused before any die:**
   - every Monk attack;
   - a Rogue's Finesse or Ranged attacks;
   - every Champion or Hunter attack;
   - attacks against a Monk 3 or a Rogue 5;
   - the second attack from Extra Attack.
   - A Fighter 2+ also has every non-Initiative check refused.
5. **No operation yet:** Second Wind, Action Surge, Focus, Uncanny Metabolism, Lay On Hands, Channel Divinity, Reckless Attack/Frenzy, Steady Aim, Stunning Strike, Sacred Weapon, Fast Hands, Cunning Strike. A rest refuses while any of their untyped counters is expended.
6. **Prepared spells are not judged at setup (M3 under OD-2).** `probe_creation.py` changes only `spell_access` on the builder's Paladin 1 and Ranger 1. The mirrored judge returns the same problem list for no spells, two legal spells, Fireball always prepared and six prepared. Each variant only removes the builder's own Fire Bolt cantrip failure, so cantrip list membership is judged and prepared spells are not.
   - **Limits:** the mirror copies `_judge`'s body after the binding and refuses to run if that source changes (`fidelity()`), but it is not `_judge` itself.
   - The base sheet's unrelated `hit_point_gains` finding is held constant, not cleared.
   - [builds/probe_setup.py](../builds/probe_setup.py) exercises no spell access. Its `gain_refusal` texts for the Paladin and Ranger vectors match `probe_chronology.py`'s.
7. **Feats at level 4.** The level-4 offer leaves out Fighting Style feats, although they are legal and are judged once recorded (F4). A single-class character gains exactly one level feat by level 5, so feat-acquisition order cannot arise (F2).
8. **Executed, tests named but not run:** Rage, Danger Sense, both Unarmored Defenses, Fighter Weapon Mastery and Fighting Style, Expertise, Primal Knowledge, Remarkable Athlete, Slow Fall, Fast/Unarmored Movement, Thief Climb Speed. For the same mechanisms in other classes, where no test names that class, the status is `unknown`.

## One integrated M2 candidate

These are workstreams inside one branch and one PR.

- **WS-C, typed successor (C28).** Every `successor_fact` the matrix names gets a typed fact: Sneak Attack and Martial Arts dice, Extra Attack count, the item-5 features, Improved Critical, Hunter's Prey, Deflect Attacks, Uncanny Dodge, Jumper and class languages. Certification and Owner approval as usual. It lands first.
- **WS-A, advancement.** Replace the allowlist with per-entitlement recorders:
  - the subclass for all six classes (picked at the gain);
  - the level-4 feat, *offering* style feats where held;
  - Weapon Mastery growth and counter maxima;
  - Deft Explorer;
  - Fighting Style at Paladin 2 and Ranger 2.
  - Spell entitlements and species spells are listed as M3 deferrals, not refused.
  - The same judges run at creation and at a gain, for the hero and for GM-run companions alike (party model).
- **WS-B, martial play.** Lift the item-4 guards and add the item-5 operations on the typed counters. Cunning Action and Focus depend on the shared-actions lane.
- **WS-E, controls become tests** on the candidate head. Refusals are asserted before any die or write.

## Decisions

- **OD-1 (decided by the Owner, 27 Dec 2026):** "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned." Each legal amount (1 to the points remaining) is a fixed option on the existing decision protocol; the cure costs a separate 5 points that restore no Hit Points. A general numeric-entry protocol (Known Unknown *Parameterized adjustments*) stays deferred.
- **OD-2 (settled by the Owner, 27 Dec 2026):** M2 covers non-spell progression and sheet legality. Casting, prepared spells, slots and species spells are an explicit M3 deferral. No blanket level refusals and no inventory retag.
- **Settled, not decisions:**
  - Short Rest Hit Point Dice are asked one at a time, with the choice to spend another after each roll (`rules-glossary.md:1283`). No upfront count is needed.
  - Party: one Sojourner directs one hero. The GM runs classed companions with persistent sheets, XP and advancement ([party](../party/README.md), OD-M2-1).

## Drift (surfaced, not resolved)

- **D-1:** creation and advancement disagree on which levels are legal.
- **D-2:** the inventory labels Paladin and Ranger spellcasting rows M2, while OD-2 defers them to M3 in this plan. They are not retagged.

## Limits

- The validator checks:
  - SRD anchors and table transcriptions;
  - the table against C27 quantities and slots;
  - C27 entitlements and typed facts;
  - advancement verdicts and the chronology premises;
  - code symbols and that cited tests name the row;
  - inventory coverage, and that every deferral has `blocks_martial` false;
  - F2 and the level-4 offer.
- It does not check:
  - `gap`/`guard` play statuses, which were read from code, not executed;
  - control expectations;
  - prose titles.
- No cited test was run.
