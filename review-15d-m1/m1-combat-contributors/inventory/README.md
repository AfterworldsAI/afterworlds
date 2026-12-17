# M1 source-to-play inventory migration, C23 → C24 (#231)

**Status (2026-12-16): run and written on C24.** The real run wrote
`inventory.json` (`.claude-pr/c24-scratch/codex-migration.log`):
- 5803 rows; 1020 linked IDs, all passed;
- changed dispositions 1 (Heroic Warrior), guarded 85 → 86;
- the stale C23 control was refused with 300 errors.

None is `playable` and nothing closes. Not committed, pushed or published.

`tests/pipeline/rpg/test_srd_inventory.py` carries both pin changes:
- the C24 header (sha, projection, schema 36);
- `heroic_warrior` in the guarded set.

Before the run, the Fiend suites were retargeted onto the selected C24
(`.claude-pr/c24-scratch/fiend-proof.md`), so none of their linked IDs is
injected. `test_the_amount_has_its_minimum` is declared a mutation control
(below).

`.claude-pr/c24-scratch/inv.md` is the coordination note: changed IDs,
applicability, gaps, evidence and the items each peer owns.

| | |
|---|---|
| Baseline | `9f4438ed` (accepted C23, #251): sha `feef6b38…`, projection `4e35ede4-…`, schema 35, `15b-d20-18`, `15b-manifest-14`; 85 guarded, 121 proved |
| Target | recorded C24 (`review-15d-m1/recording-c24/`, `.claude-pr/c24-scratch/recorded.md`): sha `b7216657…`, projection `6f4cce5b-…`, schema 36, `15b-d20-19`, `15b-manifest-15` |
| Data | `c24_dispositions.py` (every C24 change: AC1 groups, `ADDED`, `NOTE_EDITS`, `DROPPED`, `NEW`, `PARTIAL`, digest pins, negatives) |
| Tool | `migrate.py` (checks, plan, evidence run, verify, write) |
| Unit tests | `tests/test_c24_inventory.py` (45) and `tests/test_c24_refresh.py` (11), synthetic inputs |

The C23 tool (`../../m1-contributors/inventory/`) and the C21 tool
(`../../recording-c21/inventory/`) are read, never changed.

`migrate.py` imports from the C23 tool:
- the AC1 sentence;
- the release label;
- the per-file injection tracer;
- the collect preflight;
- `m1_dispositions` (its AC1 groups, controls, negatives and renames).

It imports the C21 header check and the binding keys.

## Refresh after the write (`refresh.py`, `c24_refresh.py`)

Three peer changes altered behaviour that four written notes document. The
refresh updates exactly those notes and links. It changes no disposition:
86 guarded, 5717 open.

| Row | Source | Change |
|---|---|---|
| Orc Relentless Endurance | `ui.md` Session 2 | A hidden drop follows `relentless_endurance_hidden_drop`, set at setup. Absent: saved. `use`: spent, 1 Hit Point. A shown drop still asks. 9 IDs added, 1 a negative. |
| Heroic Warrior | `ui.md` Session 2 | A hidden turn start follows `heroic_warrior_hidden_turn`. Absent: gained, and carried in the preview. `decline`: not gained. The player's output names neither. The hidden-turn refusal is gone; the dying Champion 10 guard stays. 17 IDs added. |
| Thaumaturge, Magician | `order-final.md` | One extra cantrip, cited as the role's and on the class's own list. New guards: invalid, missing authority, an override of the class. **Open:** the setup repair route (its gap 3). 20 IDs added to each, 2 negatives in all. |

**Roster discovery** (`guards.md` §1) changes no proved claim. Its AC1 keys
are `AC1_OPEN` and link nothing.

**Kept IDs.** `test_champion_c24.py::test_a_hidden_begin_turn_refuses_rather_than_reveal_the_offer`
keeps its node ID; its body now asserts the gain, so its name is stale.

**Not linked, stated:** the level-advancement cases (they run beneath a
patched `gain_refusal`, and Fighter 10 is not admitted) and the untyped (C23)
cases.

**AC1 catalogue text** (no case or ID changed):
- `heroic_warrior` `guard` describes the stored preference;
- its `evidence` lists the two new files;
- `aura_of_authority` `finding` describes roster discovery and keeps its
  outside-encounter residual.

**Rules.** The refresh follows `migrate.py`'s rules:
- exact edits, each found once;
- every AC1 sentence and ID kept;
- the full negatives and mutation-control policy over all linked IDs;
- non-target rows byte-identical.

It runs only the refreshed rows' linked IDs. Every other ID is unchanged from
the written run, which passed (`codex-migration.log`), and is carried, not
rerun. CI runs every link. `inv.check` then runs against `9f4438ed`.

```
venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/refresh.py --dry
venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/refresh.py
```

`migrate.py` reproduces the pre-refresh file only: a rerun from `9f4438ed`
would also need these edits.

## What one run does

1. It checks the regenerated header against C24 and the baseline header
   against C23, and the baseline counts (85 guarded, 121 proved).
2. It partitions the 93 AC1 keys (`ac1_plan`, below).
3. It carries the 121 proved rows and rebinds each proof to the C24 header,
   keeping each proof's own `override_set_uuid`.
   - Every AC1 sentence a note holds is regenerated from the working
     catalogue. The old sentence, regenerated from the catalogue at `BASE`,
     must occur exactly once.
   - Then the C23 label becomes C24's, and only `NOTE_EDITS` change the rest.
   - A note that still says "on the recorded C23" is refused.
4. It credits Heroic Warrior `open` → `guarded_refusal`, and links Gift of
   the Protectors as partial (open, with proof; its note names what is open).
5. It refuses any moved digest unless `DIGEST_REVIEWED` pins the exact
   `(old, new)`, and refuses any unused pin.
6. It enforces the negatives policy. Then it runs each linked ID once, then
   `inv.check` against the baseline and the stale control. Then it writes the
   text it checked, only if the file did not change meanwhile.

## Proof counts (the real run, `.claude-pr/c24-scratch/codex-migration.log`)

```
header 15b-d20-19 15b-manifest-15 | carried 121 | new 1 | partial 1 | linked 1020
linked tests 1020 not passed 0
changed dispositions 1 guarded 85 -> 86
stale control ok False errors 300
wrote …/inventory.json 5803 rows
```

## AC1 partition (93 rows of `tests/pipeline/rpg/ac1_contributors.json`)

| Group | Keys | Rule |
|---|---|---|
| carried (C23's credit, added and partial keys) | 69 | They stay with their row. If the row is guarded, they must stay credit-shaped: no applicable case silent, and one `executed` or `refused_naming`. |
| `AC1_ADDED` | 2 | `thaumaturge`, `magician`, each added to its own Order row. |
| `AC1_CREDIT` | 1 | `heroic_warrior` → its row (`NEW`). |
| `AC1_PARTIAL` | 1 | `gift_of_the_protectors` → its row (`PARTIAL`). |
| `AC1_OPEN` | 20 | Creature trait groups (11, two also with a residual omission); omissions (2); an over-hold only (`greater_magic_resistance`); magic items (1); reviewed with no case (5). |

Each open reason is checked against the cases:
- "an omission" needs a silent applicable case;
- "AC1 reviews it with no case" needs no case;
- "an over-hold" needs cases and no applicable one.

`AC1_CONTROLS` adds the four C24 controls:
- `test_emptying_the_reroll_holders_is_reported` (Halfling Luck, Heroic
  Inspiration);
- `test_bypassing_the_inactive_aura_switch_is_reported`;
- `test_bypassing_creature_evasion_is_reported`;
- `test_dropping_the_order_bonuses_is_reported`.

Keys with `typed_entries` also link
`test_a_grouped_row_has_every_member_typed[<key>]`.

## What C24 changes

C24 adds no identity and retires none. It moves the digest of exactly nine
components. Eight are proved rows: Orc Relentless Endurance, Thaumaturge,
Magician, Remarkable Athlete, Heroic Rally, Slow Fall, Dark One's Blessing
and the Ring of Feather Falling. The ninth is the open Heroic Warrior.
Each has an exact pin naming the fact that moved it and the test that reads
it. Six rows gain a `certificate_inputs` label without a digest move or a
proof: `glossary.bloodied/bloodied` and five `play.damage_and_healing/*`
rows. That label never credits a row.

**`ADDED` (13 carried rows)** appends a sentence and IDs to each row:
- the Champion Initiative and Heroic Rally Turns;
- the Order bonuses (and the delivered Religion check);
- Slow Fall, the Ring and fall damage;
- the Orc's drop to 1;
- Dark One's Blessing;
- the narrowed Sneak Attack and Goliath holds;
- the Paladin's inactive own aura;
- Heroic Inspiration gained at the turn start.

**`NOTE_EDITS` (10 rows, one exact edit each)** rewrite the hand-written C23
claims C24 changes, for example "refused" → "executed", and the Orc's typed
drop.

**`DROPPED` (9 carried IDs)** are IDs that now assert what C24 no longer
does. The seven still present pass only on the superseded C23 index, which
is never C24 evidence:
- the Heroic Rally held-contributor Turn case;
- the dying Paladin's own aura refusal, which classes.md:5623 inverts;
- five `test_order_check_bonus.py` refusals;
- two C22 grant-runtime Orc Turn-guard tests.

**`RENAMED`** is empty.

**`NEW`**: Heroic Warrior. **`PARTIAL`**: Gift of the Protectors.

## Negatives

The policy is C23's:
- every injected linked test must be a declared negative;
- every declared negative must be linked and injected, unless it is dropped;
- no row may be proved by negatives alone.

The declared set is C21's, then C23's, then five IDs of C24's own. They are
the four `test_c24_certification.py` controls that change or remove the
Bloodied rule, the Hit Point ceiling (`[override]`, `[facts-removed]`) or the
no-stacking rule. Each is linked beside the delivered positive evidence.

**Mutation controls** (`MUTATION_CONTROLS`) change a value in memory without
rebuilding an index, which C21's tracer cannot see. They are declared by
hand, must be linked, must not also trace as injected, and count as
negatives, so no row rests on them alone. There is one:
`test_fiend_c24.py::test_the_amount_has_its_minimum` (`minimum=99`). It
sits beside Dark One's Blessing's positive evidence. The note says the
minimum's application is witnessed only by that mutation.

The Fiend suite's six true negatives (removals and overrides, listed in
`fiend-proof.md`) are not linked, so they are not declared.

`test_no_operation_governs_a_component_c24_types` is not linked. It is a
release-level check and now passes. Each row it concerns links its own
evidence.

## Commands (as run)

```
venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/migrate.py --collect 9f4438ed
venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/migrate.py --dry 9f4438ed
venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/migrate.py 9f4438ed
```

The third command is the real run. It runs every linked ID once and writes
`inventory.json` only if all pass and verify holds. `migrate.py` refuses
unless `afterworlds` is imported from this checkout's `src`.

**One write per baseline.** A second run refuses, because Heroic Warrior is
no longer `open`. To change it, restore `inventory.json` from `9f4438ed` and
rerun.

**Same commit.** `tests/pipeline/rpg/test_srd_inventory.py` pins the C24
header and the 86-row guarded set. Both are applied, and each test passes
(focused):
- `test_the_inventory_covers_every_accepted_record_and_component`;
- `test_every_priority_finding_is_an_open_milestone_1_row`.

Commit them with `inventory.json`.

The hidden-preference notes are refreshed (see "Refresh after the write").

## Limits

- The real run is the evidence; the unit tests prove only the tool's rules.
- `--dry` assumes every linked ID passed.
- Unwitnessed clauses are named in their notes, not credited:
  - the Orc's save-effect route;
  - the Blessing on a Graze, and its minimum outside the mutation;
  - the Goliath Storm, Frost, Hill and no-ancestry cases;
  - the Aura holder's own other saves.
