# Creature Speeds for the Rules Package (draft for review, #211 M2b3c)

> **Accepted 3 December 2026 and recorded.** The Owner accepted this candidate with its native packet (`../recording/owner-acceptance-2026-12-03.md`). It is recorded as `srd-5-2-1-corpus-8781d4e0-a3b-c10.json` (`../recording/`). The text below is the draft as it was reviewed; where it says "in use now" it means before the recording.

**Status when written: draft only.** Nothing here was accepted, recorded or published at the time.

**Names used in this folder.** "C9" is the Rules Package update the Owner accepted on 14 Oct 2026, which added creature skills; it is the version in use now. "C10" is this draft, the next update after it. "Schema 22" and "schema 23" are the version numbers of the Rules Package's data format: 22 is in use now, and this draft needs 23.

## Why

PR #221 lets the GameMaster move a creature on the map. It prices the move from the creature's own Speed, and it reads that Speed only from the Rules Package. The accepted Rules Package (C9, `srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json`, `01729b53…`) has a place for a creature's speed, but no creature has one filled in. So every creature move is refused in play today, and PR #221's tests run on a marked stand-in Speed.

## What it adds

Every speed printed for every creature: 606 speeds across the 336 creature stat blocks (animals 95, monsters 235, spell summons 4, magic-item creatures 2). None is held back.

| | count |
|---|---|
| Stat blocks (one printed Speed line each) | 336 |
| Speeds typed | 606 |
| Walking / Fly / Swim / Climb / Burrow | 349 / 116 / 65 / 55 / 21 |
| Marked hover | 18 |
| Only in another form | 21 |
| Summon variant / spell level / GameMaster's choice | 1 / 1 / 2 |

## The data format change (schema 23)

A creature's speed record today holds only a movement mode and a distance in feet. Twenty-nine printed speeds say more than that, so the record gains five optional fields. Each is left out when unused, so nothing already accepted changes, and the move from schema 22 to 23 comes with a recorded proof that every accepted entry stays byte-for-byte the same.

- **hover:** set on a Fly Speed printed "(hover)". By the Rules Glossary (`rules-glossary.md`:899), such a creature doesn't fall when knocked Prone or brought to Speed 0. The mark records only what the stat block prints. Whether a hovering creature falls when it is Paralyzed, Unconscious or killed is the GameMaster's call, based on whether magic or effort keeps it in the air (Owner decision, 1 Dec 2026). The 18: the 17 hovering fliers (air elemental, animated flying sword, avatar of death, cloud giant, deva, djinni, efreeti, ghost, invisible stalker, nightmare, oni, planetar, solar, specter, storm giant, will-o'-wisp, wraith) and the vampire's mist form.
- **form:** the speed applies only in that form, such as a werewolf's wolf form or the imp's raven shape. A form with speeds of its own uses exactly those instead of the creature's normal speeds; a form with none (the werebear's hybrid form) keeps the normal speeds.
- **variant:** the speed applies only to that version of a summoned creature, added to its normal speeds. One case: the Giant Insect's Fly Speed, "Wasp only".
- **minimum spell level:** the speed applies only when the creature was summoned with a spell of that level or higher, added to its normal speeds. One case: the Otherworldly Steed's Fly Speed, "requires level 4+ spell".
- **GameMaster's choice:** one of a set of speeds applies, and the GameMaster picks it, added to the normal speeds. One case: the Swarm of Insects, "Climb or Fly 20 ft. (GM's choice)", typed as two choice speeds.

A speed carries at most one of the last four. A speed with none of them is the creature's normal (true) form.

New rules the data format enforces: hover only on a Fly Speed; at most one condition per speed; a spell level from 1 to 9; form and variant names in lower case; a speed record only on a creature's stat block; no movement mode twice within the same form or condition; and a GameMaster's choice of at least two speeds.

## How the draft reads a stat block

- The first, unlabelled figure on a Speed line is the walking Speed. Each labelled figure (Burrow, Climb, Fly, Swim) is that special speed. A creature's normal form has exactly one walking Speed.
- Speeds are recorded in feet as printed. Nothing is worked out from size, Strength or a trait, and no special speed is assumed.
- Form speeds come from two places: the Speed line itself ("40 ft. (bear form only)") and the Shape-Shift traits of the imp, quasit, succubus and vampire. Those trait speeds are recorded against the trait's own line, not the Speed line.
- **One reading to check:** the succubus's trait says its Fly Speed is available only in its true form. The draft records its Humanoid form as walking 30 ft. with no Fly Speed.

## What the mapper does with it

The mapper prices a creature's move from its normal-form speeds only. The game doesn't yet record which form a creature is in, which variant was summoned, the spell level it was summoned with, or the GameMaster's choice, so a werewolf in wolf form is still priced at its normal 30 ft. until that is tracked. Flying isn't priced yet either. The patch beside this file includes that mapper change and its test.

## Files

- `creature-speed-schema-23.patch`: the data format change (schema 23 and the 22-to-23 move), the mapper change, and their tests. It applies to the branch at PR #221's head.
- `derive_c10.py` writes `c10.json` (the draft), `correspondence.json` (one row per stat block) and `inventory.json` (the counts). It gives byte-identical output on every run.
  - c10 `91cb481afddeb137b145a857d275882d0b61ed174c8370d7cdfad5187f99dac1`
  - correspondence `5a238253a09e32849a2398bc1e23bce126e2caebbcdedf83cbcb88092d98210c`
  - inventory `f51cf5bb0cb4506dd644e73e214efbea8b0fc3701de84880042dcb8b050383d0`
- `validate_c10.py` re-reads every Speed line and Shape-Shift trait with its own parser and runs 19 checks plus 3 deliberate-break tests (a changed figure, a dropped hover mark, a duplicated speed), all of which must catch the break. All 22 pass. It writes `validation.json`.
- `CLI-INSTRUCTIONS.md`: the steps for building the review copy on the Owner's computer.

## What comes next

1. A review copy built on the Owner's computer (`CLI-INSTRUCTIONS.md`), because it reuses working files from the C9 update that live only there.
2. A review packet pinning that copy's exact identities, for the Owner to accept or not.
3. After acceptance: the successor is recorded, the data format change lands with it, and PR #221's stand-in Speed tests switch to the real speeds.
