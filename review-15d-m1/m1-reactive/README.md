# #231 M1: Marilith Reactive and Hydra Reactive Heads, Reaction eligibility (`crd-15d/m1-creature-reactions`)

## Round 4: player-facing redaction of unseen reactors' guards (this update)

**The boundary.** `spatial_turn.opportunities` evaluates `opportunity_triggers` against `scene.truth`. That runs before any hidden-proposal protection. When it raises, the refusal goes to the player as `orchestrator/service.py` (~:1494) `"movement resolution failed: {exc}"`. The three M1 guards could therefore name a token the party doesn't see, along with its trait and its Reaction status:
- spent Reactive;
- Reactive Heads, spent or more than one trigger;
- a Ready holder with either trait.

**Change (minimal, no mapper edits):**
- `reactions.ReactorRefusal(AdjudicationRefusal)` carries `token_id`. It is raised at only the two guard sites, with the kind (UNSUPPORTED_CAPABILITY) and the precise detail unchanged.
- `spatial_turn.opportunities` catches it around the `opportunity_triggers` call. Visibility uses the existing test from `gamemaster_map` (`scene.player.token(id) is None`):
  - If the party sees the reactor, it re-raises unchanged, so the shown controls and the AC1 `refused_naming` row are unaffected.
  - If not, it raises a generic `AdjudicationRefusal(kind, "this move can't be resolved here yet; choose another route")` `from exc`, so the precise refusal stays on `__cause__` for internal evidence.
- No other reaction rule changed. Nothing is committed on either path, as before.

**Regression** (`tests/pipeline/orchestrator/test_m1_reactive_turn.py::test_an_unseen_reactor_s_guard_is_not_named_to_the_player`, parametrized over a Marilith spent on an earlier turn and a Hydra spent this turn):
- **Setup:** the real delivered Turn, with the mill yard's G8 token marked `hidden=True` (a test wrapper over `fixture.build`; the mapper is untouched).
- **Result:** `PIPELINE_ERROR` with the generic reason.
- **Absent from the summary:** `goblin` (the token id), `marilith`, `hydra`, `reactive`, `reaction`.
- **No side effects:** no trigger is offered, and the revisions and coordination kinds are unchanged.
- **Shown controls:** the existing tests are kept unchanged and still assert the named detail.

**Evidence (FOCUSED DIAGNOSTICS ONLY):**
- `test_m1_reactive_turn.py`: 8 passed.
- Siblings: 377 passed, over `test_m1_reactive.py`, `test_m1_creature_provokers.py`, `test_opportunity_attack_turn.py`, `test_reactions.py` and `test_ac1_contributor_comparison.py`.
- Black, ruff and mypy are clean on `reactions.py`, `spatial_turn.py` and the test file.

**Residuals (out of scope, not changed):**
- Pre-existing refusals in the same path also name tokens from truth. They predate M1 and are the same defect family, so they need a separate decision on whether to redact them:
  - the darkness refusals in `opportunity_triggers` (:478) and `ready_triggers` (:687);
  - the unmeasurable-distance refusal (:714);
  - the MISSING_STATE refusals for an unread creature (:443, :640).

  The readied-door refusals in `opportunities` name no token.
- The creature-move path (`provokers`, Round 3) is the GM's or creature's move, where the reactor is normally a party member. It is not redacted.

## Round 3: `creature_moves.provokers`

* **The omission.** When a GameMaster creature moved, `creature_moves._can_react`
  dropped any reactor whose Reaction was recorded spent. A Marilith spent on
  another turn, or any spent Hydra, was therefore silently not a provoker,
  and the route went through.
* **The fix.**
  * The rule now lives in one public helper,
    `reactions.may_still_react(document, ref, creature)`. It is true for a
    Hydra (`EXTRA_OPPORTUNITY`), and for a Marilith (`EVERY_TURN`) unless
    `reaction_spent_this_turn`.
  * `_can_react` keeps such a spent creature as able. Every other check is
    unchanged: dead, 0 HP, Incapacitated, Blinded, in the order, on another
    side, reach left.
  * The caller then refuses the route with its existing provoker refusal
    (`spatial_turn`:1703). No Opportunity Attack is executed on this route,
    as before.
  * `opportunity_triggers` uses the same helper, with identical behaviour.
* **Unchanged, and why:**
  * **Disengage, and entry terms exempting the move:** `spatial_turn`:1682
    `spared` skips `provokers` entirely.
  * **`reach_left`** (the Sojourner's own Opportunity Attack) shares
    `_can_react`, but the new branch needs a `TurnCreature`, so a spent
    character is still spent (tested).
* **No conflicting duplicate result.** On the creature-move path,
  `provokers` raises first. `_creature_readies_met` (a Ready set off by the
  move) refuses on its own and never reads a spent Reaction, and it runs only
  after `provokers` returns empty. The character pause comes after both. So
  at most one typed refusal results, and the Ready refusal is unchanged.
* **Evidence.** `tests/pipeline/rpg/test_m1_creature_provokers.py` (new):
  **16 passed**.
  * Unspent Marilith, Hydra and goblin each provoke (ordinary).
  * A Marilith spent on an earlier or unrecorded turn provokes. Spent in
    this turn, it doesn't.
  * A Hydra spent in this, an earlier or an unrecorded turn provokes.
  * A goblin spent in any of those turns doesn't (control).
  * An Incapacitated or 0-HP Marilith or Hydra, and a route that stays in
    reach, provoke nothing.
  * Controlled negative: with both tables emptied, the spent holders are
    silent again (the omission).
  * `reach_left` for a spent Sojourner still gives `None`.
* **Siblings:** `test_creature_moves`, `test_m1_reactive`, `test_reactions`,
  `test_opportunity_attacks`, `test_ac1_contributor_comparison`, orchestrator
  `test_creature_move_turn`, `test_character_reaction_turn`,
  `test_creature_ready_turn`, `test_trampling_charge_turn` and
  `test_m1_reactive_turn`: **475 passed**. Ruff, mypy and Black are clean
  (`creature_moves.py`, `reactions.py`, new test).
* **Not done:**
  * I did not add a delivered GameMaster-creature-move Turn test. No existing
    harness drives creature reactors through `provokers`, and the seam plus
    the caller's ordering were checked instead.
  * The AC1 catalogue has no `provokers` case. Integration may add one.
* Dependency 2 is **resolved**, and its sibling-audit rows are patched.

## Round 2

* **Saved-sequence regression fixed.** A record naming no turn
  (`taken_in_turn is None`) now serializes exactly as it was stored before
  the field. It is omitted from `model_dump` and JSON alike, through a wrap
  `model_serializer` on `ReactionSpent` (`models/dnd5e_state.py`).
  * Pydantic 2.14.4 is installed and has `Field(exclude_if=…)`. But
    `pyproject.toml` pins only `pydantic>=2.7`, which doesn't guarantee it,
    so I used the wrap serializer, which works across that whole range.
  * The exact comparison (`sequence.py`:1121) is unchanged. A record that
    names a turn still dumps `taken_in_turn`.
* **Hydra Reactive Heads guarded** (:9765) at `reactions.opportunity_triggers`.
  Details in "What changed" item 5.
* The refusal details now name the trait, as a target's Parry and Protective
  Magic already are. A Ready is never named. AC1's comparator expects this
  for a guarded refusal (`refused_naming`). A hidden Turn withholds the
  detail anyway (AC6).

Base `51525934`, uncommitted, on top of the M1-hit lane's uncommitted work
(`hit_reactions.py`). These are focused diagnostics only. Nothing here is a
full suite, CI, Codex review, acceptance, recording, publication or
activation, and no row closes. Graphify was not run, because the assignment
allows no global rebuild.

## Source

* `monsters-A-Z.md`:11143: "**_Reactive._** The marilith can take one
  Reaction on every turn of combat."
* What was actually checked:
  * the tracked file is unchanged from `51525934` (`git diff --stat` is
    empty);
  * its sha256 is `E6581E2A…64C2`;
  * the line is pinned by
    `test_m1_hit_reactions.py::test_every_attack_roll_reaction_in_the_source_is_held`.
* I did **not** check that hash against a C26 pin. Integration should
  confirm it.
* Governing text read: `current231.md` (Creatures and Encounter rows), the
  M1 list (`issue-15d-srd-playability.md`:3484–3499) and
  `known_unknowns.md` (encounter-state entry, resolved by 15b-48). None of
  them records an Owner decision on Reaction regain or Reactive.
* Holders: I scanned for "Reactive", "extra/additional/another Reaction" and
  "Reaction on each/every turn". There are only two hits:
  * the **Marilith** (:11143), which is this lane;
  * the **Hydra**'s "Reactive Heads" (:9765): "For each head the hydra has
    beyond one, it gets an extra Reaction that can be used only for
    Opportunity Attacks." Multiple Heads (:9763) starts it with five heads.
    Its Bite (reach 10 ft) is on the roster (`roster.py`:274), so the Hydra
    is served Opportunity Attacks today.
* Marilith Reactions in its stat block: **Parry** only (:11165).

## Requirements as read

* **Same turn.** Reactive gives one Reaction "on every turn", so a Reaction
  taken in the active turn is spent for that turn, exactly like anyone's.
* **Next turn.** On any later turn the Marilith has a Reaction again. The
  record cannot represent that. ADR-015b 15b-42 records a spent Reaction
  "until the start of the reactor's next turn ... with the existing
  `TurnBoundEnd(boundary="start", of=reactor)`" and has no Reactive
  exception. `Encounter._consistent` allows one record per combatant and
  forbids a Ready holder from also being a spender. `take_reaction` refuses
  a second take and drops the holder's Ready.
* **Ready.** A Marilith that takes an Opportunity Attack on turn A could
  still fire a Ready on turn B. Today, taking any Reaction ends the Ready.

## What changed

1. **Model (additive).** `ReactionSpent.taken_in_turn: int | None` (ge 1) is
   the active turn instance when the Reaction was taken. It is `None` when no
   turn was active, or when the record was stored before this field (legacy
   JSON reads as `None`). Expiry, the one-record rule and the validators are
   unchanged, so this is no drift from 15b-42/48. A `None` value is omitted
   when dumped (round 2), so legacy documents and sequence reads keep their
   exact stored form.
   * Why not `TurnBoundEnd.created_in_turn` (M1-hit's suggestion)? That
     field is documented as the *`of` subject's own* turn instance and is
     read that way by end-of-next-turn logic (`economy`, `mastery`, `rage`).
     A Reaction is usually taken on someone else's turn, so reusing it would
     overload its meaning.
2. **Service.** `coordination.take_reaction` fills `taken_in_turn` from the
   coordination's own active instance. That is the same value the logged
   `reaction` edge carries as `instance`, so `replay` reproduces it (tested).
   The edge payload is unchanged. A new
   `coordination.reaction_spent_this_turn(document, subject)` returns true
   only when the record names the active turn.
3. **`hit_reactions._can_react`: the EVERY_TURN exception only.**
   * A Marilith whose Reaction was recorded in the active turn is ruled out,
     and the attack rolls.
   * One from an earlier or unrecorded turn is still held by name (Parry), as
     before.
   * Mechanically, the signature now takes `coordination`, so its two call
     lines inside `refuse` changed, along with one import and the module
     docstring. Nothing else in the lane changed.
4. **`reactions.opportunity_triggers`.** Before this change, :366 silently
   skipped any spent combatant. Now:
   * An ordinary creature's spent Reaction is passed over, unchanged. It is
     still skipped before the `creatures.get` check, so no new MISSING_STATE
     appears.
   * A Marilith spent **in the active turn** is passed over. This is correct.
   * A Marilith spent on an **earlier or unrecorded turn**, or one **holding
     a Ready** that taking this attack would end, goes through every other
     check (side, dead, Incapacitated, Blinded, eligible attack, reach left,
     sight, darkness first). It **refuses UNSUPPORTED only where it would be
     offered**, before any die or commit.
   * The detail is "`{token}`'s Reactive may give it a Reaction for an
     Opportunity Attack at `{square}`, which is not executable here". It
     never names a Ready.
   * The template is read as `hit_reactions` reads it: the recorded key in
     `EVERY_TURN` and equal to the certified `defense.template`.
5. **Hydra Reactive Heads** (round 2, `reactions.EXTRA_OPPORTUNITY`).
   * **Before:** the Hydra was silently passed over once its one recorded
     Reaction was spent, in this turn or any other. It still has up to four
     extra Reactions for Opportunity Attacks.
   * **Why a guard:** neither its heads nor those extra Reactions are
     recorded, and `Encounter._consistent` allows one spent record per
     combatant. So no count is executed, and no head count is assumed.
   * **Guarded (refuses UNSUPPORTED, by name, only where the trigger would be
     offered, after every other check):**
     * its Reaction recorded spent (any turn, or no turn recorded);
     * it holds a Ready that taking this attack would end;
     * one move gives it more than one trigger (it could take several, and
       the record keeps one).
   * **Unchanged:**
     * an unspent Hydra's single trigger is offered exactly as before;
     * the ordinary action economy (one Reaction spent on taking, renewed at
       its turn);
     * Multiattack and Multiple Heads (`prose_holds.MULTIPLE_HEADS`);
     * every other creature.
   * Details: "`{token}`'s Reactive Heads may give it an extra Reaction for
     an Opportunity Attack at `{square}` …" and "… may give it more than one
     Opportunity Attack on this move …".

## Evidence (focused diagnostics, `venv/Scripts/python.exe scripts/run_focused_tests.py`)

### Round 2

* `tests/ingestion/mechanical/test_m1_reactive_sequence.py` (new, real
  sequence stack, `build_orchestrator`): **4 passed**.
  * A record naming no turn dumps without the key (`model_dump` and JSON),
    and one naming a turn keeps it. Both round-trip.
  * The paused sequence's setup:
    * an encounter whose wolf took its Reaction on the other wolf's turn;
    * a player-rolled Club attack on it, paused for its die;
    * the stored reads carry `taken_in_turn: 1`.
  * **Resumes:** current form, and **legacy**, where the key is stripped from
    both the coordination row and the sequence's `reads_json`, as if both
    were stored before the field. The die is accepted and a `player_roll`
    event is written.
  * **Still conflicts:** only the coordination row's record changes, to
    `taken_in_turn: 2`, with the revision untouched. Submitting the die then
    raises `ActionSequenceStateConflictError` ("changed"), with no die
    drawn, no event and the same sequence revision.
  * **Negative control (run, then reverted):** with the omission disabled,
    the legacy resume fails with `ActionSequenceStateConflictError`, the
    regression the assignment named.
* `tests/pipeline/rpg/test_m1_reactive.py` and
  `tests/pipeline/orchestrator/test_m1_reactive_turn.py` with the Hydra
  added: **30 passed**.
  * Source: the :9765 line and the `### Hydra` heading are pinned, and
    `EXTRA_OPPORTUNITY == {hydra}`.
  * Served ordinary example: an unspent Hydra is offered its one trigger
    (`Bite`).
  * Spent this turn, an earlier turn or an unrecorded turn: each refuses by
    name.
  * Holding a Ready: refuses. Two triggers on one move (leaving the 10-ft
    reach, coming back and leaving it again): refuses with "more than one".
  * Precision: an Incapacitated Hydra (it is immune to Blinded), or a move
    that stays in reach, gives nothing.
  * Controlled negative: with `EXTRA_OPPORTUNITY` emptied, the spent Hydra is
    silently passed over and the double trigger is offered. That is the
    pre-guard behaviour, so the finding is shown.
  * Delivered Turn, Hydra at G8, route to D9:
    * unspent, the trigger is offered and taken (`start_encounter, begin,
      move, reaction`);
    * with its Reaction committed spent in the hero's turn, the move gives
      `PIPELINE_ERROR` naming Reactive Heads, with nothing offered and no new
      revision or edge.
* Siblings: `test_ac1_contributor_comparison`, `test_reactions`,
  `test_opportunity_attacks` and orchestrator `test_opportunity_attack_turn`,
  together with the two files above: **392 passed**.
  * The AC1 `reactive_heads` row was updated by integration during this
    round, so the applicable cases now expect `refused_naming` and an
    Incapacitated case is the control. It passes on this code.
  * An earlier run in this round, before the trait naming, gave 608 passed
    and 1 failed. The one failure was that row reporting `refused_other`.
    The 3 failures listed in round 1 did not recur in that run.
* Ruff and mypy are clean (`reactions.py`, `dnd5e_state.py`,
  `coordination.py`, `hit_reactions.py`). Black is clean on every changed
  file.

### Round 1

* `tests/pipeline/rpg/test_m1_reactive.py` (new),
  `test_m1_hit_reactions.py` (the Marilith test is now parametrised:
  this, earlier and unrecorded turn) and
  `tests/services/dnd5e_state/test_encounter_state.py` (the record
  expectation gains `taken_in_turn=1`): **94 passed**.
  * Record:
    * the turn is recorded and equals the edge instance;
    * `reaction_spent_this_turn` is true in the turn, and false after its end
      and in the next one;
    * the second take is still refused in both (control);
    * replay equals the document;
    * a Reaction between turns records `None`;
    * legacy JSON without the key validates equal;
    * `taken_in_turn=0` is rejected.
  * Opportunity Attacks:
    * an unspent Marilith is offered (ordinary);
    * spent this turn, it is passed over;
    * spent on an earlier or unrecorded turn, it refuses;
    * holding a Ready, it refuses;
    * Blinded or Incapacitated, or a move that leaves no reach, gives
      nothing (precision);
    * controls: a goblin spent (this, earlier or unrecorded turn) is passed
      over, and a goblin holding a Ready is still offered;
    * controlled negative: with `EVERY_TURN` emptied, the spent Marilith is
      silently passed over and the Ready goes unguarded.
  * Hit route: in the same turn the Club's damage lands; on an earlier or
    unrecorded turn it is refused naming Parry.
  * **Turn edge inside the delivered Turn**
    (`test_a_turn_begun_in_the_same_delivered_turn_is_read_for_the_parry`).
    The Marilith reacted in the fighter's turn. The same Turn then carries
    `end_turn` fighter, `begin_turn` rat and the rat's Bite. The result is a
    refusal naming Parry before any die, so `prepare` reads the post-edge
    document, not a stale one. Control: with no edge, the fighter's Club
    rolls.
  * The Opportunity Attack route cannot go stale. Admission: in an encounter,
    `spatial_turn._priced` → `spent_ft` admits a Sojourner's move only when
    the stored active turn is the mover's (otherwise `NOT_YOUR_TURN`). So
    the document `opportunity_triggers` reads is the move's own turn.
* After adding the turn-edge test and pinning the delivered disposition, I
  reran `test_m1_reactive.py` and `test_m1_reactive_turn.py`: **20
  passed**.
* A peer then changed `hit_reactions.py` on disk. My `_can_react` edit is
  intact. I reran `test_m1_hit_reactions.py`, `test_m1_reactive.py` and
  `test_m1_reactive_turn.py` on the current file: **77 passed**, Black and
  mypy clean. The sibling run predates that peer change.
* `tests/pipeline/orchestrator/test_m1_reactive_turn.py` (new, delivered
  Turn through the orchestrator's mill yard with a Marilith): **4 passed**.
  * Ordinary delivery: the Opportunity Attack is offered and taken. The edges
    are `start_encounter, begin, move, reaction`, and the stored record's
    `taken_in_turn` equals the active instance.
  * Earlier turn, both as stored and with `taken_in_turn` stripped from the
    stored row (legacy persistence): `PIPELINE_ERROR`, the summary carries
    the refusal, nothing is offered, and there are no new revisions or
    edges.
  * Same turn: delivered, no trigger, and the move ends at E9.
* Siblings: `test_reactions`, `test_opportunity_attacks`,
  `test_creature_ready`, `test_creature_ready_door`, `test_retaliation`,
  `test_m1_playability`, `test_character_offer`, `test_creature_moves`,
  orchestrator `test_opportunity_attack_turn`, `test_readied_action_turn`,
  `test_creature_ready_turn`, `test_falls_encounter_turn`,
  `test_ac1_contributor_comparison` and `test_relentless_persistent_rage`:
  **622 passed, 3 failed**. All three failures were already documented by
  other lanes and are not caused by this change:
  * `[creature_attack_reaction]` and `test_bypassing_shared_damage_is_reported`
    are M1-hit's items 1 and 2;
  * `[split]` belongs to the Split lane.
* Black, Ruff and mypy (the four `src` files) are clean.

## Sibling audit (defect family: a spent-Reaction read that ignores Reactive)

| Site | Disposition |
| --- | --- |
| `reactions.opportunity_triggers` (:366 before) | **patched** (guarded refusal; precise) |
| `hit_reactions._can_react` | **patched** (same-turn rules out) |
| `reactions.ready_triggers` (:532) | **already safe**. Admission: `Encounter._consistent` rejects a Ready holder that is also a spender, so the spent check never meets a holder. The Ready's loss is guarded where it would happen, at the Opportunity Attack offer (taking a Reaction drops it). Firing the Ready itself correctly ends it. |
| `creature_moves._can_react` → `provokers` (:448/:526) | **patched (round 3)**: a spent Marilith (other turn) or Hydra stays a provoker, so the route is refused. |
| `retaliation` (:344, :557, :713), `falls.reaction_spent_in` | **already safe**: the reactor is the Sojourner's character (Berserker Retaliation, Slow Fall), never a creature template. |
| `damage.reaction_gone` → `prose_holds.refuse_hit_reaction`, `split._reacts` | **already safe**: their tables (Protective Magic, Split) hold no Marilith. Admission is the table membership of the certified template. |
| `take_reaction` second take, Ready drop (`coordination`) | **owner decision needed**: dependency 1. |
| Hydra Reactive Heads (:9765), at `opportunity_triggers` | **patched (round 2)**: guarded refusal where it would be offered (spent, Ready held, more than one trigger on a move). Admission is the certified template in `EXTRA_OPPORTUNITY`. |
| Hydra at `creature_moves.provokers` | **patched (round 3)**, with the same helper. |
| `creature_moves.reach_left` (shares `_can_react`) | **already safe**: the new branch needs a `TurnCreature`, and the reactor here is the Sojourner's character. |
| `spatial_turn._creature_readies_met` | **already safe**: it refuses on the Ready alone, reads no spent Reaction, and runs only after `provokers` returns empty. |

## Required certification and inventory changes (integration-owned, not edited)

* Runtime behaviour changed (a new refusal on the Opportunity Attack route,
  and the Marilith's same-turn Parry now rolls). `capability.ADAPTER_VERSION`
  should move with a comment, sequenced after M1-hit's `-28`.
* The document schema gains an optional field. No migration is needed (JSON
  default `None`), and no fact, operation, governing set or pin moved.
* Inventory/M1 list: the Marilith Reactive (:11143) row becomes a **guarded
  refusal (row open)**, linking `test_m1_reactive.py` and
  `test_m1_reactive_turn.py`. Parry (:11165) for the Marilith becomes
  "held unless spent in the active turn".
* AC1 catalogue: add a Reactive case (an Opportunity Attack trigger with a
  Marilith spent on an earlier turn → `refused_naming`; inapplicable: spent
  this turn → silent). Also add a bypass test that empties
  `hit_reactions.EVERY_TURN` and expects the applicable case omitted (my
  file has the seam-level control).

## Concrete dependencies

1. **Executing Reactive's regain (owner decision and out-of-lane call
   sites).** Correct regain needs all of the following:
   * (a) an ADR-015b 15b-42/48 reconciliation, allowing a per-turn Reaction
     whose record ends with its turn, so that a Ready survives a non-Ready
     Reaction for that holder;
   * (b) the Reactive fact at every take site:
     * `pipeline/rpg/service.py`:403 and :3345 (that file has concurrent
       edits);
     * `orchestrator/service.py`:6146;
     * `ReactionRef` as built in `adapter.py`:1395 and :1474;
   * (c) the fact carried in the `reaction` edge payload, absent for
     ordinary creatures, so that `replay` rebuilds it.
   Until then the guarded refusal stands.
2. ~~`creature_moves._can_react`~~: resolved in round 3.
3. **Sequencing.** This lane's `hit_reactions` edit sits on M1-hit's
   uncommitted file. Land them together. This lane supersedes these parts of
   `m1-hit/README.md`:
   * lines 41–44 and 82–83 (the Marilith is now ruled out when its Reaction
     was spent in the active turn);
   * residual 5 (its dependency is met by `taken_in_turn`, and its silent
     omission is guarded here).
4. **Hydra Reactive Heads, executing it.** The guard stands until there is a
   typed head count in creature state (Multiple Heads, also held by
   `prose_holds`) and an Opportunity-Attack-only Reaction count in the
   encounter record. That record change needs the same 15b-42/48
   reconciliation as dependency 1.
5. **AC1 / ADAPTER_VERSION.** The new Opportunity Attack refusals (Hydra
   included) are runtime behaviour, so `ADAPTER_VERSION` should move, as
   noted above. The `reactive_heads` row has already been updated.

## Residuals (open, not decided in code)

1. **Over-hold.** Every earlier-turn Marilith Opportunity Attack and Parry
   refuses, until dependency 1 is resolved.
2. **Legacy records** (no `taken_in_turn`) count as an unknown turn and
   refuse. The logged edge's `instance` would recover the turn, and
   `coordination.replay` now fills it. But `replay` has no production
   caller, only tests, so a story mid-encounter at upgrade keeps `None` in
   storage while a replay of its log would give the instance. The
   difference is disclosed, not reconciled.
3. **Transition for in-flight sequences: fixed in round 2.** A record naming
   no turn dumps in its stored form, so a sequence paused before deploy
   resumes (tested, with a negative control). A sequence paused *after*
   deploy whose reads carry a named turn compares exactly as before.
4. **Field exposure.** `reactions_spent` is not in the scene's encounter
   view (`scene._encounter`) or the frontend. It travels only in stored
   documents and sequence `reads`.
5. **Ready lost before this change.** A Marilith Ready already dropped by an
   earlier take, in stored state, cannot be recovered or detected.
6. **Hydra over-hold.** Every Opportunity Attack of a spent or Ready-holding
   Hydra refuses, even with one head left, until dependency 4.
7. **Earlier Hydra records cannot be audited.** Before round 2, a spent
   Hydra was silently passed over. Moves already delivered that way stay in
   history.

## Files

* New:
  * `tests/pipeline/rpg/test_m1_reactive.py`
  * `tests/pipeline/orchestrator/test_m1_reactive_turn.py`
  * `tests/ingestion/mechanical/test_m1_reactive_sequence.py` (round 2)
  * `tests/pipeline/rpg/test_m1_creature_provokers.py` (round 3); edited
    `src/afterworlds/pipeline/rpg/creature_moves.py` (`_can_react` only)
  * this README
* Edited:
  * `src/afterworlds/models/dnd5e_state.py` (`ReactionSpent`)
  * `src/afterworlds/services/dnd5e_state/coordination.py`
  * `src/afterworlds/pipeline/rpg/reactions.py`
  * `src/afterworlds/pipeline/rpg/hit_reactions.py` (`_can_react` and its
    two calls)
  * `tests/pipeline/rpg/test_m1_hit_reactions.py` (the Marilith test)
  * `tests/services/dnd5e_state/test_encounter_state.py` (one expectation)

**Architecture Notes:** the model change is additive, with no drift. The
Reactive regain is **not** executed, because 15b-42 states a spent Reaction
lasts until its taker's next turn with no exception. That is surfaced as
dependency 1, not coded around.
