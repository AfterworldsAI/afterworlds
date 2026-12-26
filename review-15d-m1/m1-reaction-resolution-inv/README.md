# C27 Reaction resolution: inventory refresh (CRD Issue 15d, #231)

Branch `crd-15d/m1-reaction-resolution`. **Accepted base:** `87864fde` (the
#262 merge, which holds the m1-choice-inv batch). Every comparison and every
input the tool reads is that commit's; never the PR head or the index.

This is evidence tooling, not acceptance. It makes no git writes, closes no
row, moves no disposition, and records, publishes or activates nothing. A
`--candidate` inventory is an UNVERIFIED local candidate: it credits no test
until the full CI linked proof and the accepted-base check pass on the same
head, and Codex reconciles each credited test against that run.

* `refresh.py`: loads `../m1-choice-inv/refresh.py` by path and runs its
  `main` with this batch's data. Only step 1 is new: `record`, a version
  move, not a recording. The release stays C27:
  * the header moves by `HEADER_CHANGE` exactly (adapter `-29 → -30`,
    manifest `-21 → -22`);
  * the exclusions move by `EXCLUSION_CHANGE` exactly;
  * the release label does not move, and no digest moves;
  * `play.actions/reaction_timing` and `glossary.ready/readied_reaction`
    (unproved) gain `contest`, `start_encounter` and `join_encounter` as
    certificate inputs;
  * every proof is rebound to the header.
  * Every `DRAFTS` entry is reported pending and blocks each write.
* `resinv.py`: reviewed data only. The sentences it replaces come by import,
  not by copy, from `../m1-choice-inv/choiceinv.py` and, for the sphinx
  profile row, `../m1-reactinv/reactinv.py`.
* `test_refresh.py`: a synthetic self-test of `record`, the drafts gate and
  the data wiring.

```
venv/Scripts/python.exe review-15d-m1/m1-reaction-resolution-inv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-reaction-resolution-inv/refresh.py --dry        # + inv.check and the stale control, all IDs assumed passed; writes nothing
venv/Scripts/python.exe review-15d-m1/m1-reaction-resolution-inv/refresh.py --candidate  # LOCAL UNVERIFIED candidate write; no evidence
venv/Scripts/python.exe review-15d-m1/m1-reaction-resolution-inv/refresh.py              # local verification: every linked ID run, then write
```

## What it changes, from `87864fde`

1. **Version move** (above). The stale control is `87864fde`'s inventory on
   the new membership: it fails the binding check (adapter and manifest).
2. **AC1:** m1-reactinv's step. `BASE`'s controls are m1-choice-inv's. The
   moved catalogue rows are `burst_of_ingenuity` (contests, Initiative start
   and join, and several holders now execute) and `creature_attack_reaction`
   (the Parry window). Three new comparison controls join
   `burst_of_ingenuity`:
   * `test_a_total_that_ignores_the_take_is_reported`;
   * `test_narrowing_the_answerable_operations_restores_the_holds`;
   * `test_a_burst_refusal_rolls_no_die`, all seven parameters.
3. **Restated** (every row stays `open` or `guarded_refusal`, as at base):
   * **Parry ×7:** prompt v51 → v52, and the turn-boundary window:
     * a Parry after a turn start in the same delivery binds;
     * a take stays spent across another combatant's turn start, and a
       decline is asked again;
     * the Marilith is asked again on the next turn of combat, and keeps its
       Ready only under Reactive;
     * a later run keeps the earlier take and the window.

     A Parry in an interrupted move is unreachable in play, and its hold is
     kept as the backstop. The window is witnessed for the Knight and the
     Marilith.
   * **Sphinx Reactions:**
     * Burst executes on contests and on Initiative: start, join, newcomer
       (including across a reload), shared group rolls, ties, surprise and
       hidden starts.
     * Several holders may answer one roll. Each adds +2, in a fixed order,
       and one unable holder holds the whole roll.
     * Its own later turn start renews its Reaction within a Turn.
     * Eligibility is judged again per die, as with a Stun lapsing or not.
     * Questions are bounded per roll, under prompt v52.
     * Roll evidence: a GameMaster take stays hidden, and several or
       Initiative takes prove nothing.
     * Still held: the `initiative` operation, first aid, death and fall
       saves, and a GameMaster's choice in a Turn whose move triggers a
       Reaction.
   * **Sphinx profile:** its own Initiative is asked, not refused, where a
     decision can be asked.
   * **Relentless Rage** (appended): the fall's reroll backstop. A sphinx
     5 ft away fails the Turn before any reroll die; one 35 ft away lets it
     play.
4. **Retired** (each is replaced in `ADDED`):
   * `test_unsupported_shapes_stay_held_with_per_roller_range`;
   * `test_initiative_keeps_its_hold_with_sequences`;
   * `test_prompt_v51_states_the_contract` (renamed);
   * `test_a_parry_after_a_renewing_turn_start_holds_before_any_die` (the
     hold is lifted).

## State

Every changed linked test file is pinned by sha256 in `REVIEWED`, with how
far it was read. The AC1 catalogue is pinned in `AC1_CATALOGUE_SHA`. There
are no `DRAFTS`, and `--dry` reports 0 pending.

`--candidate` was run once, as authorized, and wrote the inventory beside
`CANDIDATE-UNVERIFIED.txt`, an untracked marker. The inventory is UNVERIFIED
and credits nothing until the full CI linked proof and the accepted-base
check pass on the same head. Delete the marker only then, or after a no-flag
run here passes.

Unlinked changed files:

* `tests/pipeline/rpg/test_c27_certification.py` and
  `tests/pipeline/orchestrator/test_roll_source_turn.py` changed against
  `BASE`, but no row links them.
* `--dry` lists the other unlinked nodes in changed linked files as a
  diagnostic. Detection audits new functions only, so these are functions
  that already existed at `BASE`. Their parameters were compared with
  `BASE` only for `test_a_precision_refusal_rolls_no_die`: its three
  unlinked parameters are `BASE`'s, on non-Reaction keys.

`tests/pipeline/rpg/test_srd_inventory.py` needs no pin change: its
membership pins are C27's, which do not move.
