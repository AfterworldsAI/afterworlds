# CRD Issue 15d (#231) M1: Slow Fall in a tracked encounter, and fall guards

Branch `crd-15d/m1-playtest-readiness`, base `6512ce5c`. Falls, the fall's sequence and the
orchestrator's fall paths only. No git writes, publication or activation.
This note is evidence, not acceptance.

## What changed

### 1. Slow Fall executes in a tracked encounter (was refused before the die)

The C24 `fall_damage_reduction` and `action_economy{reaction}` facts are read as before. The
new part is reading and spending the mover's actual Reaction.

**One read.** The Reaction is read from the coordination the Turn commits against. It is never
read from the spatial reader's `encounter` flag, which is only a cross-check.

| Where | What is read |
|---|---|
| Plain move (path 1), before the die | A fresh stored read (`_coordination_now`). |
| Triggered move (path 2), before the die | The adjudication's read, with the Turn's records. |
| `_with_fall`, after the die | `adj_result.coordination`. With none read, the orchestrator reads one and sets it, so the Turn's edge commit compares-and-swaps against it, with the move included. |
| Sequence replay | `prepared.coordination`. |

The rule is `falls.reaction_spent_in`. It refuses before any question in four cases:

* no encounter is recorded (the reader and the store disagree);
* the mover is outside the Initiative order;
* another record of this Turn takes the mover's Reaction, whose order against the fall is not
  established;
* otherwise, a spent Reaction means no offer (`not_offered` / `reaction_spent`, full damage,
  delivered with the move's Turn).

**Spend.** When the Sojourner uses Slow Fall, the fall record carries
`ReactionRef(trigger_id="slow_fall:fall", reactor=mover, taken=True)` and
`slow_fall.reaction="spent"`. The delivering Turn's `_commit_turn_edges` replays it as a
`reaction` event: spent until the start of the mover's next turn, and atomic with the fall's
damage, Prone and audit. A decline spends nothing.

**Pause and resume.**
* Outside an encounter the fall's `SequenceStart.reads` still carry no coordination.
* In an encounter they carry it. `_reads_now` re-reads it when the sequence starts, after the
  Turn's own edges.
* `ActionResolutionService._read` attaches a fresh coordination read to a fall plan whose
  reads hold one, because `prepare_turn([])` reads none. It is compared exactly and rechecked
  under the write lock (`_recheck`).
* Delivery commits against it.
* A Reaction spent elsewhere after the question refuses the answer before any effect.

`reactions.py` is unchanged. A fall's sequence holds one record and no continuation, so
`material`, `stopped_by`, `_remainder` and `_creature_rest` never see the fall's `ReactionRef`.
I checked every `.reaction` reader on the resume path.

### 2. Fall rule authority before the die, on both move paths

`falls._certified` runs in `fall_preflight`, which is guarded on both paths through
`_fall_guarded`, and again in `fall_record` as the backstop. It refuses
`INCOMPATIBLE_CERTIFICATION` before the die, with nothing written, in two cases:

* a mover bound to a release or projection other than `CERTIFIED_RELEASE`, as every manifest
  operation's `certify` does (before this, a fall executed on any binding);
* an override of the fall's own rule (`certify_template(index, "glossary.falling")`: its dice
  or Prone on landing).

Slow Fall and the Ring were already certified per subject (`_typed`).

### 3. Opportunity-trigger (path 2) guard witness through the delivered Turn

This closes the earlier limit: path 2 had been covered only at the seam. The new map is the
mill yard with the goblin at C4. The route B5 → C5 → D5 → E5 leaves its reach at D5 and then
falls into the hidden pit at E5.

## Proof (focused diagnostics only; not acceptance; coverage off)

New file: `tests/pipeline/orchestrator/test_falls_encounter_turn.py` (18 tests, all passed).

| Claim | Test |
|---|---|
| Used: asked; the Reaction is not spent while asked; delivered once with one `reaction` event on the delivering Turn, ending at the start of the mover's next turn; 30 HP, no Prone; one die; a stale answer and a second resume change nothing | `test_used_slow_fall_spends_the_reaction_with_the_delivering_turn` |
| Declined: no event, Reaction kept, 24 HP and Prone | `test_declined_slow_fall_keeps_the_reaction` |
| Unavailable (already spent): no question, no pause, full damage, no second spend | `test_a_spent_reaction_offers_nothing_and_the_fall_lands` |
| Rollback and retry, with real sheet effects: a 50-ft fall (5d6 showing 30) less 20 leaves 10 damage and Prone beside the spent Reaction. A delivery failing after its edge commit leaves 30 HP, no Prone, no event and no audit. The retry leaves 20 HP and Prone, with one event, one audit and one `5d6` | `test_a_failed_delivery_spends_nothing_and_the_retry_spends_once` |
| Another paused fall in an encounter (Relentless Endurance) delivers and spends no Reaction; a coordination change after its question refuses the answer | `test_another_paused_fall_in_an_encounter_rests_on_its_coordination` |
| Stale coordination: a Reaction spent after the question refuses the answer | `test_a_reaction_taken_after_the_question_refuses_the_answer` |
| Outside the order refuses; inside, or spent, passes (unit) | `test_outside_the_initiative_order_slow_fall_refuses_before_its_die` |
| An override of `glossary.falling`, or another release's binding, refuses before the die on path 1 (with a control that lands), at the backstop, and on path 2 | `test_an_uncertified_fall_refuses_before_the_die_on_the_plain_move[override/other-release]`, `test_the_fall_record_backstop_refuses_it_too[*]`, `test_a_triggered_move_refuses_an_uncertified_fall_before_its_die[*]` |
| Path 2, guarded versus bypassed (the bypassed die is drawn, then the backstop refuses), plus a landing control | `test_a_triggered_move_refuses_a_droppable_gift_holders_fall_before_its_die[guarded/bypassed]`, `test_a_triggered_move_lands_a_fall_that_cannot_drop_the_holder` |
| Path 2 with Slow Fall: asked, used, Reaction spent once | `test_a_triggered_move_asks_slow_fall_and_spends_the_reaction_once` |
| Path 2: a Turn record taking the mover's Reaction refuses before the die | `test_a_triggered_move_whose_record_takes_the_movers_reaction_refuses_first` |

In `test_falls_c24_turn.py`, every cited node ID is kept. `[in-an-encounter]` still refuses
before the die. It now witnesses a spatial reader that reports an encounter the stored
coordination does not record (docstring updated). `_rig` gained the optional `index=` and
`rig_args=`.

Runs, using `venv/Scripts/python.exe scripts/run_focused_tests.py` against this worktree's
`src`, which was verified:

| Run | Result |
|---|---|
| The five existing fall test files, after the source change and before the new tests | 89 passed |
| The new file, final | 18 passed |
| Neighbours, final (after the release check): orchestrator (falls_c24, falls_encounter, relentless_fall, relentless_endurance_c24, m1_contributor_turns, spatial, encounter_movement, opportunity_attack, character_reaction, retaliation, route_choice, fiend, readied_action) and rpg (falls, falls_c24, ac1_contributor_comparison, sequence_engine) | **491 passed** |

The same neighbour set had earlier given 479 passed and 4 failed. The failures were AC1 rows
`aura_of_devotion`, `holy_nimbus`, `regeneration` and `survivor_defy_death`: save, death-save
and creature-damage probes that do not reach the files changed here. They passed in the final
run with this change in place.

Other engineers edited this shared worktree during the session: `damage.py`, `defense.py`,
`bystanders.py`, `prose_holds.py`, `rpg/service.py`, `advancement.py` and `services/rpg_sheet.py`
all changed at 00:24–00:32. That is the likely cause of the earlier failures. Git needed
approval this session, so nothing was compared against `6512ce5c`. These runs are snapshots of
a moving tree.

Static checks: Black clean, Ruff clean on all changed source and tests, `mypy` (strict) clean on
`falls.py`, `sequence.py` and `orchestrator/service.py`. Not run: the full suite, pip-audit,
detect-secrets, CI.

## Limits

* **Path 1 refuses after the die in one case.** The plain move rolls before adjudication. If
  that Turn's later records also take the mover's Reaction, the refusal comes after the die
  (`_with_fall`), and the Turn fails closed with nothing written. Path 2 refuses before the die.
* **The guard's path-1 read is advisory.** The committed decision rests on the Turn's own read,
  which is compared-and-swapped at commit.
* **`glossary.falling` is certified, but its digest is not recorded** on the fall record.
  Recording it would change the record's JSON, which other pins read.
* **`glossary.reaction` is not certified on this path.** The Reaction's timing ("until the start
  of its next turn") is code-owned coordination (`take_reaction`), as it is for Opportunity
  Attacks and Retaliation.
* **A story with no coordination row reads as "no encounter".** Against a reader that reports
  one, that refuses rather than guesses.
* **Every paused fall in an encounter now rests on the stored coordination**, Relentless Rage,
  Relentless Endurance and rerolls included. A coordination change between the question and
  the answer refuses the answer, as any sequence's reads do. That is witnessed for Relentless
  Endurance. Relentless Rage and rerolls in an encounter have no separate witness.
* **The release check is new behaviour for every fall.** A character bound to a release other
  than `CERTIFIED_RELEASE` (an older campaign binding) can no longer take fall damage; the fall
  refuses before its die, as its attacks and saves already do.
* **Graphify could not run.** `.local-tools/aw-graphify.ps1 refresh` needed approval this
  non-interactive session could not give. Orientation used Grep and direct reads.

## Integration needs (owned elsewhere; not edited here)

1. **Capability owner (`capability.py`).**
   * Runtime behaviour changed: Slow Fall executes in an encounter, and a fall now refuses an
     uncertified release or an override of `glossary.falling` before the die. `ADAPTER_VERSION` (`15b-d20-20`) should move, and the comment at
     `capability.py:146` should note the new fall certification.
   * The manifest exclusion text "feature Reactions other than Berserker Retaliation and Slow Fall
     outside a tracked encounter" (`capability.py:1226`) is now stale. Slow Fall is executed in
     a tracked encounter too.
   * Governing dependencies for certification: `glossary.falling` (all components),
     `classes.monk.slow_fall` (`fall_damage_reduction`, `action_economy{reaction}`), its source
     `classes.monk`, and `magic_items.ring_of_feather_falling` (`slowed_descent`). The Reaction's
     timing is code (`coordination.take_reaction`). A fall is still certified by no manifest
     operation.
2. **AC1 owner (`ac1_contributors.json`, `test_ac1_contributor_comparison.py`).**
   * The `slow_fall` row's `guard`, `finding` and `owner` text, and its encounter case's `note`,
     describe the old refusal.
   * The `_fall` probe calls `slow_fall_ready` with no `read`, so its `encounter: true` case
     still refuses (now "does not record"). To witness execution, pass a coordination reader.
   * Check the 4 failing rows above.
3. **Inventory, playability doc and shared docs.** The Slow Fall row (`inventory.json:900`,
   2175) and `docs/architecture/issue-15d-srd-playability.md` should cite
   `test_falls_encounter_turn.py` and close the encounter residual. The path-2 guard limit in
   `../m1-fall-drop/README.md` ("Limits", second bullet) is now closed. The `ci_test_shards.py`
   weight for the new file is unset.
4. **ADR-015b.** Group 18 describes Opportunity Attack Reactions. Spending a Sojourner feature
   Reaction during their own move's fall, at resume, follows the same edge-commit path. Whether
   that needs a line in the ADR is for the ADR owner.
