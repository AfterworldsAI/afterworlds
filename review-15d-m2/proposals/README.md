# M2 integrated candidate: proposals and first implementation (CRD Issue 15d, #231)

**M1 accepted** by the Owner on 29 December 2026 (72/0/0, projection `25e1654b…`, [#231 comment](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-8210087565)). Base unchanged at `98469ace`; `3317ccd6` is the reviewed preparation. Branch `crd-15d/m2-martial-party`, one integrated milestone PR. Nothing here is recorded, certified or credited.

## For review now (before dependent code)

| File | What | Blocks |
| --- | --- | --- |
| [companion-amendments.md](companion-amendments.md) | Landable text for M-1 to M-6 (ADR-015c, ADR-015b 15b-39/44, 2b traceability, #211 boundary, the 15d document, `rpg_adjudication.md`) | Party S1–S6 |
| [c28-shape.md](c28-shape.md) | C28 / schema 40 shape: reuse, widenings, new families, recertification, boundaries | All C28 data and its consumers |

## Implemented (runtime only, no successor, no amendment)

### P0-02 — lawful level gains, levels 2–5

`src/afterworlds/pipeline/rpg/advancement.py`:
* `REVIEWED_LEVELS` admits every remaining level 2–5 of Barbarian, Fighter, Monk, Paladin, Ranger and Rogue, each feature reviewed to execute or refuse by name in play (the table's comment lists how).
* `REVIEWED_SUBCLASSES` adds Champion, Warrior of the Open Hand, Oath of Devotion, Hunter and Thief at level 3.
* A further Weapon Mastery kind (Barbarian 4, Fighter 4) and the level-4 Ability Score Improvement are left for the sheet, as existing flows already ask: an unmade feat blocks the next level (`rpg_sheet._blocking`); an attack an unmade mastery could cover refuses.
* `DEFERRED_KNOWN_COUNTS`: Paladin and Ranger prepared spells stay unchosen (OD-2, casting M3). A single-class caster's slot table is recorded with the gain, a spent slot staying spent. A multiclass caster's slots refuse by name.
* Species grants at character levels 3 and 5 are admitted and named in what the gain records; using them is refused with all casting (M3) or because no operation exists.
* A gained feature whose choice no field records yet is named in the gain's record as not recorded: Deft Explorer's two languages (Ranger 2, prose in C27; [c28-shape.md](c28-shape.md) §5.3) and Oath of Devotion's always-prepared spells (M3).
* **Held by name:** Rogue 3, because the only SRD subclass, Thief, brings Second-Story Work's Jumper, which movement does not apply (`HELD_SUBCLASS_FEATURES`; see [c28-shape.md](c28-shape.md) §5.1).

### P0-01 — Long Rest Exhaustion −1

`src/afterworlds/pipeline/rpg/rest.py`: a finished Long Rest takes one level from one Exhaustion instance, keeping its identity, and ends the condition at 0. The rule is read from the typed `glossary.exhaustion/removing_exhaustion_levels` (`ConditionLevelFact`: remove, amount 1), certified into the rest's authorities. The same applies to a creature's rest. Exhaustion caused by dehydration or malnutrition "can't be removed until" the day's water or food (`rules-glossary.md`:688, :1068): beside a removable level the rest takes the removable one; with only those levels it refuses by name and writes nothing. A Short Rest removes none.

### Tests (focused diagnostics only; not acceptance or full-gate evidence)

| Test | Proves |
| --- | --- |
| `tests/services/dnd5e_state/test_m2_level_gains.py` (new, 4) | Thief hold with controlled removal; multiclass caster slots refused while the Fighter level is offered; prepared spells deferred with controlled removal; Fighter 4 leaves one mastery kind and the ASI, which blocks level 5 |
| `tests/services/dnd5e_state/test_sheet_advancement.py` | every admitted cell gains a valid sheet (now all six classes, with slot tables); membership 2–5 of every class; species grants admitted and named (was: refused); High Elf gains character level 3 and survives reload (was: refused); Fighter 3 offered with its subclass |
| `tests/pipeline/rpg/test_rest.py` (+2, 1 row removed) | Long Rest 2 → 1 → ended, reload, replay idempotent, Short Rest pair; dehydration/malnutrition hold and the removable level taken beside it |
| `tests/pipeline/rpg/test_rest_creature.py` (+1) | the creature path, and its dehydration refusal |

## Readings applied (source, then the unambiguously player-favorable reading; not Owner questions)

* A species grant at 3 or 5 is "recorded" as the recorded species/lineage choice plus the level, named in the gain's record. The sheet has no species-spell field, and adding one before M3 casting would record nothing play reads.
* Which Exhaustion instance loses the level changes no total (levels add); the latest removable one is taken.

## Review resolutions (#231)

1. **Rogue 3+ and Jumper, and M-4 scope: resolved.** RPG-side `movement.py`, `spatial_turn.py` and `creature_moves.py` consumers of unchanged #211 queries are in scope; no mapper app changes. Rogue 3 stays held until the runtime Jumper and its tests land; no credit for the Thief before then.
2. **Ownership.** Companion worker: S1–S6, docs and prompt wording, movement consumers and registrations. Native worker: C28 data (Jumper included) and schema 40. This lane (P0 and D4 recovery): `advancement.py`, `rest.py` and the recovery operations, coordinating through `.claude-pr/m2-scratch/progress.md`.
3. **Sketch corrections** applied in [c28-shape.md](c28-shape.md): Martial Arts' bonus Unarmed Strike has no Attack prerequisite; Deflect Attacks reduces the total once B/P/S qualifies; Divine Sense has fixed effects; Steady Aim is pre-attack.
4. **M1 acceptance verified** (72/0/0, projection `25e1654b…`).

## Remaining M2 scope (not started)

C28 candidate data (after shape review), D4 shared state (turn-scoped benefit, grapple link, item-use CAS, healing primitive, Hit Point Dice loop, Lay on Hands choices), P1/P2 operations and contributors with named-refusal flips, W1–W7 witnesses, companions S1–S6 (after M-1…M-6), the inventory rebind, the AC1 contributor extension, and one CI run on the integrated head. The preparation lane checks (`validate_matrix.py`, `m2_probe.py`, `check_builds.py`) still describe the base and will report the P0 changes as drift until they are re-pinned with the rebind.
