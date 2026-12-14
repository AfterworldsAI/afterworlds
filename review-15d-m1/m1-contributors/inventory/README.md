# M1 source-to-play inventory migration, C21 → C23 (#231)

**Status (2026-12-14): run and written on C23.** All 863 linked cases passed
on `2063d49e`; the stale C21 control was rejected with 201 errors
(`.claude-pr/inv22-scratch/codex-c23.log`). The written `inventory.json` and
its `test_srd_inventory.py` pins are committed at `31bb5c8b`: 5803 rows,
85 `guarded_refusal` (31 → 85), 5718 `open`, none `playable`, no closures.
Not pushed or published.

C22 was recorded; only its inventory write was not. That real run failed on
all six published Trample cases
(`test_a_trampling_charge_asks_relentless_after_its_dice[*]`), which need
C23's Retaliation. This migration goes straight from C21 to C23. The C22
evidence and notes stay in `review-15d-m1/recording-c22/` and in the C22
sections below. Notes saying "C22 types …" name the release that first typed
a fact, which C23 carries.

| | |
|---|---|
| Baseline | `ada7b45b` (merged C21): sha `53e9da06…`, projection `cb7617d4-…`, schema 33, `15b-d20-17`, `15b-manifest-13`; 31 guarded, 38 proved |
| Target | recorded C23 (`review-15d-m1/recording-c23/`, `.claude-pr/c23-scratch/recorded.md`): sha `feef6b38…`, projection `4e35ede4-…`, schema 35, `15b-d20-18`, `15b-manifest-14` |
| Data | `m1_dispositions.py` (every row, note, linked ID, negative, digest pin, and the `AWAITING` set) |
| Tool | `migrate.py` (checks, plan, evidence run, verify, write) |
| Unit tests | `tests/test_m1_inventory.py` (31, synthetic inputs) |

`../../recording-c21/inventory/` is read, never changed. `migrate.py` imports
its header check, injection tracer, `NEGATIVES` and collect preflight.

## What one run does

1. It checks the inventory header against C23 and the baseline header against
   C21, and the baseline counts (31 guarded, 38 proved).
2. It carries the 38 proved rows and rebinds each proof to the C23 header.
   Each proof keeps its own `override_set_uuid`. Carried notes change only
   by the release label, the reviewed `NOTE_EDITS` and the `ADDED` sentence.
   Linked IDs change only through `RENAMED`, `DROPPED` and `ADDED`.
3. It credits 54 rows `open` → `guarded_refusal`, each with a transition. The
   14 priority rows have a `priority finding:` note prefix.
4. It links 29 partial rows. They stay `open`, with proof, and their notes
   name what is open.
5. It refuses a moved digest on any proof-bearing row unless
   `DIGEST_REVIEWED` pins the exact `(old, new)`. An unused pin is also
   refused.
6. It runs each linked node ID once, then the C21 injection tracer under the
   negative policy, then `inv.check` and the stale control. Then it writes
   the text it checked.

## Proof counts (preflight on `ada7b45b`, C23 selected)

```
header 15b-manifest-14 | carried 38 | new 54 | partial 29 | linked 863
all 863 linked IDs collect; wrote nothing
linked tests 863 not passed {}
changed dispositions 54 guarded 31 -> 85
stale control ok False errors 201
structure only (every linked ID assumed passed); wrote nothing
```

`--dry` assumes every linked ID passed, so "not passed {}" is not evidence.

## C23 (Retaliation, Unarmed Strike, rerolls, Halfling Luck, Gift of the Depths)

All the C23 peer files now read the selected index. Each linked witness below
runs on C23 itself; none uses a simulated positive.

**Linked:**
- *Retaliation* (credited; rewritten for Owner choice A). It links:
  - the six published Trample cases, which ask Retaliation with the Handaxe
    and offer the Unarmed Strike beside it;
  - the published hidden Scimitar hold (the 7th);
  - the damage-guard and reaction tests in `test_c22_grant_runtime.py`;
  - `test_retaliation.py` and the delivered `test_retaliation_turn.py` Bite
    (shown and hidden; strike back with either offer, or let it go);
  - the C23 certification cases, and AC1.
- *Halfling Luck* (credited): `test_rerolls.py`, `test_reroll_turn.py`, the
  C23 certification cases, and AC1 (now executed on save, attack and check).
- *Partial, new:*
  - `play.d20_tests/rerolls` (`test_rerolls.py`, `test_reroll_turn.py`, C23
    certification) is open for other features' rerolls.
  - `play.d20_tests/heroic_inspiration` (`test_rerolls.py`,
    `test_reroll_turn.py`) is open for gaining it, which is the glossary
    row's.
  - `glossary.heroic_inspiration/heroic_inspiration` (AC1 `AC1_PARTIAL` and
    the hidden-save Turn) is now partial. AC1 executes its reroll, but
    gaining it stays open: AC1 `heroic_warrior` records a Champion 10's turn
    start as silent.
  - *Gift of the Depths* (`test_gift_of_the_depths.py`, C23 certification).
    Its exact pin is active.
  - *Unarmed Strike* `definition`, `effect_choice`, `damage_option`
    (`test_retaliation.py`, C23 certification): executed as a Berserker's
    Retaliation; open outside Retaliation and for Grapple and Shove.

**Exact digest pins.** C23 adds eight active exact pins: Luck, Retaliation,
Heroic Inspiration, rerolls, Gift of the Depths and the Unarmed Strike's
three components. All 23 C22 pins still match on C23 (31 in all). The
glossary Heroic Inspiration row's digest did not move.

**Positive and negative fixtures are separate.** `test_retaliation.typed_index()`
is the selected C23, unchanged, after its Retaliation and Unarmed Strike
facts are checked. The fact-stripped variant is
`untyped_unarmed_index()`, reached only by
`test_without_typed_unarmed_strike_facts_the_offer_is_refused`. C21's tracer,
unchanged, flags that one test and no other in `test_retaliation.py` or
`test_retaliation_turn.py`; it is a declared negative linked beside the
positive Unarmed Strike evidence. Nothing waits.

**Unlinked, failing on C23 (peer-owned).** Two tests in
`test_c22_grant_runtime.py` fail on C23: they match lowercase `retaliation`,
while C23 refuses for a missing sequence and capitalizes it:
- `test_a_reaction_spent_in_the_encounter_reaches_the_damage_guard`;
- `test_a_hidden_hit_holds_an_eligible_retaliation_before_any_die`.

The Trample control `test_without_typed_retaliation_…` skips on C23, so it is
not linked.

## AC1 partition (91 rows of `tests/pipeline/rpg/ac1_contributors.json`)

`ac1_plan` refuses a key in two groups, a key in no group, a key that no
longer exists, and a credit whose cases do not support it.

| Group | Keys | Rule |
|---|---|---|
| `AC1_CREDIT` | 53 → 51 rows | No applicable case is silent, and one is `executed` or `refused_naming`. An unpaired row is credited and noted "refused holder-wide". |
| `AC1_ADDED` | 12 | Added to a carried row's proof. A masked-only case is allowed only while that row stays open. |
| `AC1_PARTIAL` | 4 | Tiefling resistance, Holy Nimbus and Superior Critical, refused only through another contributor (masked); Heroic Inspiration, executed but open for gaining it. All are linked but stay open. |
| `AC1_OPEN` | 22 | 10 omissions AC1 records (an applicable case is silent); 5 creature trait groups; 1 magic-item group; 6 reviewed with no case. Each is open with a named reason. |

Each credited AC1 row links every case of that row:
`test_the_code_matches_the_reviewed_outcome[<key>]` and
`test_each_row_cites_its_source[<key>]`. It also links the bypass and drop
controls that name the key, and the two completeness tests. Each note gets
a generated sentence for its applicable and inapplicable cases, plus the AC1
finding.

## Credited (`NEW`, 54)

* **15 rows with their own notes and tests:**
  * Dwarven Resilience, Shadowy Form and Monk Unarmored Defense (now a typed
    base), each with the C22 grant certification cases: an override refuses
    wherever the grant is read, and a removed grant refuses rather than
    playing without it;
  * Ring of Feather Falling, Slow Fall and fall damage (AC1, the delivered
    fall Turn and the ordinary falls);
  * Sneak Attack, Heroic Rally, Thief's Reflexes and Fiendish Resilience
    (delivered held-contributor Turns plus the unrelated control);
  * Dragonborn damage resistance (C22 types the ancestry; the unrecorded
    breath refuses before any die);
  * Orc Relentless Endurance (the C22 grant runtime tests);
  * Berserker Retaliation and Halfling Luck, executed on C23 (see the C23
    section above). No hidden-hit exemption.
  * `monsters.parts_of_a_stat_block/initiative`: all the creature Initiative
    profiles, through the stat-block placement and creature-turn tests.
* **39 more rows credited from AC1 alone.** Among them: Alert's Initiative
  proficiency, Brave, Stroke of Luck, Goliath giant ancestry
  (3 AC1 keys), Evasion ×2, Uncanny Dodge, and Divine Strike / Primal Strike.

None is `playable`, and nothing closes in 15d.

`glossary.heroic_inspiration/heroic_inspiration` is a priority finding that
stays open, now as a partial row (see the C23 section). The earlier Owner
tradeoff (refuse every roll while it is held) no longer arises, because the
reroll executes.

## Partial (`PARTIAL`, 29 rows, open with proof)

The table lists the 22 pre-C23 rows. The C23 section above covers the other
seven.

A move names the records its Speed rests on, and an override of any of them
holds the move. Each Speed row keeps open only what is still unwitnessed.

| Rows | Open |
|---|---|
| Nine species `/speed` | The override is witnessed on a Human only; no removal of a species Speed grant is witnessed. |
| Elven Lineage | No override or removal of the Wood Elf's Speed grant is witnessed; the lineages' spells are not cast. |
| Unarmored Movement | The level 9 movement; no override or removal of a held Unarmored Movement is witnessed. |
| Roving | No override or removal of a held Roving is witnessed. |
| Fast Movement, Climber | No clause is unwitnessed (see below). |
| Draconic Resilience | The HP increase. |
| Tiefling Fiendish Legacy, Holy Ward, Superior Critical | Masked in AC1 (refused only through another contributor). |
| Animate Objects, Find Steed, Giant Insect, Summon Dragon `/effect` | The spell itself is not cast. |

The four spell rows link their creature's placement and the certification
case where an override of the placement refuses entry to combat. Find Steed
also links the BEGIN_TURN cases:
- a steed's turn start reads Find Steed's placement and no other spell's;
- an override or omission of that placement refuses `begin_turn`;
- a missing effect is missing authority.

**For review: Fast Movement and Climber.** The linked evidence now witnesses
every clause: execution, and an override and a removal holding the move. The
tool does not credit them, because that would change the reviewed guarded set
and its pin, which this follow-up does not do. Their notes say they stay open
pending the disposition review. Crediting them would make the counts 56
credited, 27 partial, and guarded 31 → 87, and would add both rows to the pin
in `test_srd_inventory.py`.

## Carried-row changes (reviewed, exact)

- `RENAMED`:
  - `test_a_shield_that_ends_unarmored_defense_is_not_executed` → `…_makes_it_inert`;
  - base-AC `…writes_nothing[monk-unarmored-defense]` → `[the-barbarians-for-a-monk]`.
- `DROPPED`: `test_monk_unarmored_defense_still_refuses` (C22 types the Monk
  base).
- `NOTE_EDITS` and `ADDED`, both on Barbarian Unarmored Defense:
  - the "a Monk Unarmored Defense also held" clause goes;
  - a sentence and one test (an unrecorded choice between differing bases
    refuses in play) are added.

## Negatives

Every injected linked test must be a declared negative, and every declared
negative must be linked and injected. No row may be proved by negatives
alone.

The declared set is C21's `NEGATIVES` (keys renamed through `RENAMED`) plus
60 of this migration's own:
- three AC1 controls that edit a registry (`test_bypassing_regeneration_…`,
  `test_dropping_a_feature_…_omission`, `test_dropping_a_species_trait_…`);
- 18 C22 grant controls in `test_c22_grant_certification.py` (removed
  grants, override and bare; the retargeted save Advantage);
- 8 placement controls in `test_certification.py`: the four spells'
  placement overrides, and the four Find Steed BEGIN_TURN changes;
- 31 C23 controls:
  - in `test_c23_certification.py`, a changed or removed Retaliation, Luck,
    reroll rule, Unarmed Strike or Gift Swim, the unexecuted Grapple option,
    a missing reroll rule, and the other `d20_tests` rule leaving its
    operations certified;
  - in `test_retaliation.py`, the fact-stripped Unarmed Strike offer;
  - in `test_reroll_turn.py`, a changed S1 or governing component, and the
    stripped-Luck check and attack;
  - in `test_gift_of_the_depths.py`, the five drifted sources and the
    reviewed-text control.

Each linked control sits beside positive evidence for the same row. `--dry`
enforces the policy over all 863 linked IDs.

**The tracer runs once per file.** C21's `unusable_evidence` shares one
cache across files and reads a file in an open import cycle as clean.
`test_bounded_checks.py` and `test_certification.py` import each other, so a
single pass taints `_with_component` or misses it, depending on which file it
visits first. That order comes from a hash-seeded set. `migrate.injected`
traces each file in a fresh call, starting at that file, and takes the union.
The cache can only under-report, so the union loses nothing. The unit test
`test_the_trace_does_not_depend_on_which_file_of_a_cycle_comes_first`
reproduces the miss and the fix.

Some tests are never linked:
- `test_every_stat_block_is_accounted_for_and_the_inventory_agrees`, because
  it reads the checked-in inventory;
- any test that uses `c21_index`, because that is a superseded release.

## Digest pins (`DIGEST_REVIEWED`, 31 active)

Eight pins are C23's own (see the C23 section). Each of the 23 C22 pins
records the full old and new digest and the C22 fact that moved it:
- a `speed_grant` or `speed_increase`;
- a `damage_response_grant` or `condition_save_advantage`;
- an `unarmored_armor_class`.

Each reason names the test that reads the new fact.

## Commands

```
venv/Scripts/python.exe review-15d-m1/m1-contributors/inventory/migrate.py --collect ada7b45b
venv/Scripts/python.exe review-15d-m1/m1-contributors/inventory/migrate.py --dry ada7b45b
venv/Scripts/python.exe review-15d-m1/m1-contributors/inventory/migrate.py ada7b45b
```

The third command is the real run. It runs all 863 linked IDs and writes
`inventory.json` only if every one passes and verify holds.

**One write per baseline.** A second run refuses, because the credited rows
are no longer `open`. To change the credit, restore `inventory.json` from
`ada7b45b` and rerun the whole command.

**Same commit.** `tests/pipeline/rpg/test_srd_inventory.py` pins the C23
header and the 85-row guarded set; it was committed with `inventory.json` at
`31bb5c8b`.

## Limits

- The real run is the evidence for the published-release proofs (the six
  Trample cases and the hidden Scimitar among them).
- The unit tests prove only the tool's rules, not the inventory.
