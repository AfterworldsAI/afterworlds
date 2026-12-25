# #231 M1 — Burst of Ingenuity (Sphinx of Wonder)

Branch `crd-15d/m1-creature-reactions`, from `51525934`. Uncommitted, unpublished.
Graphify was not refreshed: the assignment excluded a global graph rebuild.

## What the rule is, and where it lives

`monsters-A-Z.md:15976`: *"Burst of Ingenuity (2/Day). Trigger: The sphinx or
another creature within 30 feet makes an ability check or a saving throw.
Response: The sphinx adds 2 to the roll."*

* **C26 types it.** The 2/Day is a `creature_entry_usage` fact (`per_day`, 2,
  section `reaction`) on `monsters.sphinxes.sphinx_of_wonder`. No other
  record carries this entry.
* **Other keys checked.** Find Familiar's "Special form: Sphinx of Wonder"
  points at the same `target_record_key`, so a Find Familiar or Pact of the
  Chain sphinx uses the same template. No other C26 `record_key` or
  `target_record_key` names a Sphinx of Wonder. The bare `sphinx_of_wonder`
  and `monsters/sphinxes.sphinx_of_wonder` strings are slugs and anchors, not
  keys. Both checks are tested.
* **Ownership.** Using the Reaction is the controller's choice, and no route
  offers it. Adding +2 by default would invent a decision with a cost (a use
  and the Reaction), so there is no player-favourable default.

## What is built (M1 precise refusal; the row stays open)

`src/afterworlds/pipeline/rpg/burst.py` (new) and service wiring in
`service.py`:

* **`prepare_turn`.** It calls `_burst` after `_roster_holds` and before
  `_auras`. Two lines are added: the Burst holders join `_auras`' `also` set,
  and each operation's asked holders join `spatial`. The added method is
  `_burst`.
* **`fall_auras`.** It also runs `burst.fall`, so the map decides.
  * `fall_auras` takes two optional parameters: the encounter's `document`
    and the Turn's `records`.
  * The orchestrator (`pipeline/orchestrator/service.py`, the `_with_fall`
    call) passes in the coordination that Slow Fall already reads, plus
    the Turn's records.
* **Resumed sequences.** `_burst` reads story holders for the whole Turn,
  delivered operations included. A sequence resumed past its rolls
  therefore reads the same subjects as when it paused, as `prepare_turn`'s
  *delivered* contract requires.
* **No other areas touched**, apart from the orchestrator's fall call site
  described above. There are no edits to the Orc section,
  attack modules, `prose_holds`, `bystanders`, `scene`, `caller` or the
  prompt. `checks.py`, `saves.py` and `encounters.py` were not edited; they
  are read only.

### Rollers covered

A roller is anyone making an ability check or saving throw:

* `fixed_dc_check`, `difficulty_check`, `tool_check`, `initiative` and
  `stabilize` (the acting character);
* both participants of a `contest`;
* every combatant rolling Initiative at `start_encounter` and
  `join_encounter`. Placed creatures are excluded, read through
  `encounters.prepare_start`;
* forced and zero-HP saves and a dying subject's `begin_turn` death save,
  through `_aura_savers`;
* the fall's Relentless Rage save.

### Who can answer

A Sphinx of Wonder can answer unless one of these holds:

* it is dead;
* it is a familiar recorded `pocket_dimension` or `gone`;
* it cannot take Reactions (`cannot_act(REACTION)`). Two exceptions: with
  turn edges in the Turn, only a settled Incapacitated counts; and when an
  earlier operation of the Turn can wake it (`lifecycle_changes`, e.g. its
  own dying `begin_turn`), its conditions are not counted;
* its Reaction is spent in the turn document that operation reads (the
  `_ledger` `documents`, so a `begin_turn` regain is seen);
* it has 2 of 2 uses recorded spent. Unrecorded counters hold, as for
  Protective Magic.

### Outcomes

| Case | Result |
| --- | --- |
| The sphinx's own check, save or Initiative | `unsupported_capability` before any die, whatever the range |
| Another roller, `auras_in_range` unstated | `missing_state` asking for `auras_in_range` (the `check_covering` contract) |
| Stated `[]` | Rolls |
| Sphinx named | `unsupported_capability` |
| Fall | Map decides: no token means out of range; coarse placement means `missing_state`; within 30 ft means refused. The fall's position among the Turn's records is not recorded, so the Reaction is read conservatively: spent in the encounter document lets the save roll, unless a record could give it back first (the sphinx's own `begin` edge, or any encounter event). With no encounter it is never treated as spent. A turn edge counts only a settled Incapacitated, and a record touching the sphinx (which may wake it) ignores its conditions |
| Attack or damage roll beside it | Silent (not a check or save) |

Holders are found story-wide through the template loader, as Bound is, and
the result is filtered by `burst.holds`. That covers the nonparticipating
bystander. They are also found among the Turn's
subjects (newcomers, named combatants) and added to `subjects`, so their
revisions are rechecked at commit.

Refusal details never name the holder, the trait, "30 feet" or "+2". The
detail can reach the player's error summary.

## Evidence (focused diagnostics only; not acceptance or full-gate)

* **Follow-up run, on the current head: 44 passed.** That is 38 in the
  rules file and 6 in the delivered-Turn file.
  * New rules tests:
    * the fall's Reaction read: spent; unspent; no encounter; a `begin`
      edge; an encounter event; a settled Stunned; a healed down sphinx.
      Each of these has the sphinx placed 5 ft away, and the `begin`-edge
      control shows the placement counts.
    * The service passes the document through.
    * **Resume reads.** A sequence resumed past its two checks has the same
      reads as when it paused. Shown by a temporary revert: with the old
      slice order the resumed reads lack the sphinx (`{'subjects': {}}`).
    * **Multi-target.**
      * A breath on two wolves beside a stored sphinx: unstated is asked
        (exact `_ASKED`), named is held, and `[]` rolls 2 d20s.
      * The sphinx caught in the same breath is held with no range
        question.
    * **`aura_coverage`.** Stating a Paladin's coverage alone still asks
      the sphinx's range. A creature named in `aura_coverage` is refused
      by `auras.coverage` (`invalid_selection`), so the sphinx cannot be
      stated there.
    * **Residual witness.** A list naming only the Paladin lets the save
      roll beside an able sphinx.
  * New delivered Turn: a raging Barbarian falls into the mill's hidden pit
    during a tracked encounter, with the sphinx in the Initiative order.
    * **Spent Reaction, 5 ft:** the save is asked and answered. On resume
      it rolls once (`1d6`, `1d20`), and the fall check is not repeated.
    * **Able, 5 ft:** `PIPELINE_ERROR` before the question, with Burst's
      exact `_HELD` detail. The summary does not disclose the sphinx;
      there is no sequence, revision, HP change or audit row, and no save
      die.
    * **35 ft:** the save is asked. This control shows the mover's token
      is found.
    * **Regained before the answer:** spent and asked, then the sphinx's
      turn begins (committed to the coordination). The answer is refused
      (`ActionResolutionError`), with no save die and HP unchanged.
    * In every case `fall_auras` received the encounter document.
  * **Fall and hold siblings: 309 passed.** Files: `test_relentless_fall_turn`,
    `test_shared_damage_fall_turn`, `test_falls_encounter_turn`,
    `test_falls_c24_turn`, `test_falls`, `test_rage_target_provenance`,
    `test_shared_damage`, `test_encounters`, `test_auras`,
    `test_prose_holds` and `test_fall_certification`.
  * **`test_sequence_engine` and `test_rage_combat`: 124 passed.** These
    runs predate only test edits and the revert-and-restore, so the source
    they ran on is identical to the current head.
  * **Rerun on the current head:**
    * `test_profile_initiative_evidence`: **687 passed**.
    * `test_ac1_contributor_comparison`: **266 passed, 3 failed**. These
      are the same three as before (Parry, Split and the shared-damage
      bypass), which belong to the peers.
  * ruff is clean on the 6 changed files. mypy is clean on the 3 changed
    source files.
* `tests/pipeline/rpg/test_burst_of_ingenuity.py` (first round): **33 passed**. Every
  `unsupported_capability` case asserts Burst's exact detail, so another
  hold cannot stand in for it.
  * Source line and C26 fact. The fact is read through the bound index. The
    alias and other-key check reads the pinned C26 artifact (the bound index
    does not expose Find Familiar's form list). Only one key holds the
    entry or is referenced for it, and the familiar form is included.
  * A check beside a stored, unnamed sphinx: asked, held and rolled.
  * Spent, one use left, unrecorded, dead, Incapacitated, Stunned and Prone.
  * A familiar that is present, dismissed or gone.
  * An attack beside it stays silent.
  * Controlled negative: removing `TEMPLATES` lets the stated check roll
    silently.
  * An unreadable story creature fails closed.
  * The sphinx's own save, and a bystander's forced save in the asked, held
    and empty-list states.
  * A Paladin and the sphinx in one list: no "holds no such aura".
  * A spent Reaction rolls and an unspent one holds. Through the service,
    with `[end_turn fighter, begin_turn sphinx, check]` the check reads the
    regained Reaction and is held; with another creature's `begin_turn`
    instead, it rolls.
  * A sphinx down under character treatment: a check beside it rolls. When
    its own turn begins earlier in the Turn (its death save can wake it),
    the check is held.
  * Replay: the story sphinx is a read subject, and two `prepare_turn` calls
    give equal reads.
  * The `service.fall_auras` tail with a template loader: within range it
    refuses; an empty story rolls; an unreadable story fails closed.
  * A newcomer sphinx at `start_encounter` holds its own Initiative; a
    newcomer wolf rolls.
  * Initiative at `start_encounter` for itself (held, or 2 d20s when spent)
    and as a nonparticipating bystander (asked, held, empty, spent).
  * `join_encounter` for itself and as a bystander.
  * Contest rollers.
  * Fall at 30 ft, 35 ft, coarse placement and off the map, plus a spent
    sphinx.
* `tests/pipeline/orchestrator/test_burst_of_ingenuity_turn.py`: **2 passed**.
  These are delivered Turns with the sphinx stored in the story DB and named
  by no proposal.
  * The Fighter's Athletics check gets `PIPELINE_ERROR`: no die, revisions
    unchanged, summary undisclosed.
  * Restated with `auras_in_range: []`, it is DELIVERED with one 1d20.
  * With the sphinx at 2/2 it is DELIVERED unasked.
* **Sibling regressions: 229 passed.** Files: `test_shared_damage`,
  `test_encounters`, `test_auras`, `test_prose_holds`,
  `test_fall_certification` and `orchestrator/test_shared_damage_fall_turn`.
* **ruff and mypy** are clean on `burst.py` and `service.py`. Black is
  applied.
* **`test_profile_initiative_evidence.py`: 687 passed, unchanged.** The
  hold is service-level.
* **`test_ac1_contributor_comparison.py`: 266 passed, 3 failed. None are
  Burst's.**
  * `creature_attack_reaction` and `split`: the details name Parry and
    Split, the peers' new holds (`hit_reactions.py`, `split.py`).
  * `test_bypassing_shared_damage_is_reported`: cases `[4]` and `[5]`
    (wolf Bite routes) still refuse with Bound bypassed.
    `attribute_shared_damage.py` in this directory reruns the comparison
    with `_burst` stubbed out and gets the same outcome, so a peer's
    damage-path hold causes it.

## Overridden authority (m1-reactcert residuals 1 and 2, fixed)

* **Residual 1: fall beside a spent sphinx.** `burst.fall` calls
  `capability.certify_fall(mover.index, "slow_fall_reaction")`, but only
  when the sphinx bears on the fall's save and its spent Reaction is the
  only thing letting the save roll.
  * "Bears on" means it is placed within 30 ft, or its position is coarse.
  * The spent Reaction is read before its uses, as `answers` does on the
    check path.
  * This reuses Slow Fall's existing set, which is exactly
    `glossary.reaction/reaction`. No set, pin, fingerprint or version moves.
  * Nothing more is certified when the sphinx is off the map, beyond
    30 ft, has both uses spent, or is absent, or when an able sphinx is held
    anyway.
* **Residual 2: house-ruled sphinx.** `answers` re-raises
  `INCOMPATIBLE_CERTIFICATION` from `cannot_act` and
  `creature_effects.remaining`. Other refusals keep their meaning: an
  unread condition is no answer, and unrecorded counters mean a use may be
  left.
  * `standing` returns that refusal per holder instead of raising it.
  * `check` and `fall` raise it only for the holder's own roll, or where
    the holder is named or placed in range. Unstated range is still asked
    first. Out of range, the roll is unaffected.
  * The detail is replaced with an undisclosing one (`burst._RULED`); the
    original is chained as the cause.
* **Over-refusal found and fixed.** `prepare_turn`'s `also` set called
  `prose_holds.roster_holder(s)` before `burst.holds(s)`. That runs a
  certified template read on every subject, the story sphinxes Burst
  loads included, so a house-ruled sphinx refused even a roll stated out of
  range. The order is now `burst.holds(s) or …`, a raw key match.
* **Evidence (focused, current head).**
  * New `tests/pipeline/rpg/test_m1_burst_overrides.py`: **14 passed.**
    * The reused set is exactly the Reaction rule.
    * A spent sphinx at 5 ft, or placed coarsely, under an overridden
      Reaction rule is refused by certification; on the source it rolls.
    * Controls under the same override: off the map, 35 ft, uses spent,
      no holder; an able sphinx is held, not refused by certification. The
      service path is covered too.
    * A house-ruled sphinx is refused by certification for its own save,
      for a check that names it, and for one with both uses spent and named.
    * Unstated range is asked, and a range stated `[]` rolls.
    * A second, unnamed house-ruled sphinx leaves the named able one with
      Burst's hold.
    * The fall refuses only within range. Spent, it rolls with the
      Reaction rule certified. At 35 ft or off the map it is unaffected.
  * **Siblings in the same run: 635 passed, 1 failed.** These are the Burst
    rules and delivered-Turn files, `test_fall_certification`,
    `test_relentless_fall_turn`, `test_falls_encounter_turn`,
    `test_shared_damage_fall_turn`, `test_prose_holds`, `test_shared_damage`,
    `test_encounters`, `test_auras` and `test_ac1_contributor_comparison`.
    The AC1 comparison now passes in full.
  * Initiative evidence: **687 passed.** ruff and mypy are clean.
  * **The one failure is the expected pin of the old behaviour, in the
    cert owner's file (not edited here).**
    `test_m1_reactcert_certification.py::test_a_house_ruled_sphinx_is_never_read_as_spent`
    asserts `UNSUPPORTED_CAPABILITY` and `burst._HELD`. It should now assert
    `RefusalKind.INCOMPATIBLE_CERTIFICATION` and `burst._RULED`, and its
    docstring should drop "not a certificate refusal". My new file covers
    the same case with the new expectation.
* **Controlled negative.** I did not rerun the pre-fix code; I read it.
  Before the fix the fall never certified the Reaction rule, and
  `answers` returned `True` for a house-ruled sphinx. The reactcert pin
  above is direct evidence of that old behaviour.

## #261 P2: the discovery snapshot behind Burst's story scan (fixed)

* **Defect.** `prepare_turn` took the story snapshot only when the Turn had
  turn edges or forced saves (`_aura_savers`). `_burst` also scans the story
  for every check, contest and Initiative roller, and finding no sphinx is
  what lets those rolls play. A sphinx added between that read and the
  commit therefore went undetected.
* **Fix (`service.py`).** The snapshot is also taken, before any scan and
  even if no holder is found, when a story reader is wired and a proposal
  `burst.may_roll`.
  * `may_roll` is the operation and contest half of `burst.rollers`: the
    sheet checks, `stabilize`, a contest, `start_encounter` and
    `join_encounter`. It reads no subject, so it adds no
    `encounters.prepare_start` call, no early refusal on entry subjects
    not yet loaded, and no dice.
  * Forced saves stay with `_aura_savers`, so other scans are unchanged.
    An attack with no forced save still takes no snapshot.
* **Fall sibling: same regression, fixed.** `fall_auras` scans the story
  (Paladin auras, and Burst) at fall time, after `prepare_turn`.
  * `fall_auras` now takes the snapshot before those scans and returns it.
  * The orchestrator's `_with_fall` call keeps it, and sets it as the
    Turn's `discovery` when `prepare_turn` took none, so the commit
    rechecks it.
  * Test stubs returning `None` are unaffected.
* **Paused fall (fixed, round 5).** A fall paused on the Relentless Rage
  question used to store `SequenceStart` reads with `discovery: None`, so
  the resume never rechecked the scan.
  * `_with_fall`'s caller now marks the paused sequence's reads with the
    fall's discovery when it has one. `ActionResolutionService.start`
    stores it as the story stands after the announce Turn
    (`sequence._reads_now`).
  * On answer and on resume, `sequence._prepared` reads the story's
    current revisions for a fall whose stored reads carry discovery. The
    existing reads comparison then refuses a change before any die, and
    the delivery commit rechecks the same snapshot.
  * Sequences stored with no discovery (legacy, or a fall with no story
    reader) are read as before. The post-move coordination read is
    unchanged.
* **Evidence.** New `tests/pipeline/orchestrator/test_burst_discovery_turn.py`:
  **9 passed** (focused).
  * **Paused fall, three cases.** Unchanged: the answer rolls `1d20` once
    and the resume is DELIVERED (HP 22). Sphinx added before the answer:
    `ActionSequenceStateConflictError`, no `1d20`, HP unchanged. Sphinx
    added after the answer: resume `PIPELINE_ERROR`, HP unchanged.
    Negative control: with both round 5 edits disabled, both stale cases
    fail (the answer succeeds and the resume is DELIVERED). The edits are
    restored. Fall, sequence and Burst regression: **159 passed**.
  * **Concurrent addition, check.** A delivered Climb with no sphinx: a
    sphinx added by another writer after the read and before the commit
    gives `PIPELINE_ERROR` ("changed during the turn"); the control is
    delivered.
  * **Concurrent addition, fall.** Same for the raging fall Turn (creature
    added after the fall's scan); the control is delivered.
  * **Service predicate.** The check and `start_encounter` take a
    snapshot, with no sphinx in the story. An attack and an unwired
    service take none.
  * **`fall_auras`** returns its snapshot, or `None` when unwired.
  * **Negative control.** With both fixes temporarily reverted, both
    added-creature Turns were DELIVERED; the fixes are restored and no
    marker remains.
  * **Regression.** The Burst, override, fall-Turn, sequence-engine, aura,
    holds, encounters, shared-damage and AC1 comparison files, plus
    `test_m1_contributor_turns`: **664 passed**. Initiative evidence and
    reactcert: **696 passed**.
  * ruff and mypy are clean on the changed files.

## Required integration changes (not made here)

1. **AC1 catalogue** (`tests/pipeline/rpg/ac1_contributors.json`, row
   `burst_of_ingenuity`).
   * Replace `not_probed` and the "presumed omission" finding with cases:
     * applicable `refused_naming`: a check beside a stored sphinx, stated in
       range;
     * applicable: the sphinx's own save;
     * inapplicable `silent`: spent 2/2;
     * inapplicable `silent`: Incapacitated;
     * inapplicable `silent`: an attack roll beside it.
   * The hold is service-only, so adapter-seam probes (`check`,
     `creature_save`) still roll. These cases need a new probe kind
     modelled on `_shared_damage`: holder stored in the story via
     `test_shared_damage._play`; route `check` | `creature_save_effect` |
     `start_encounter`; `stated` unset | `named` | `empty`.
   * Evidence: the two test files above.
   * Guard text: "service `_burst` → `burst.check`, before any die … row
     open".
2. **Initiative evidence** (`test_profile_initiative_evidence.py` `REVIEWED`
   `"Burst of Ingenuity (2/Day)"`). Move it from `optional_unoffered`
   ("never offered … Open (M4 traits)") to a held disposition. The
   adapter-level 336-profile parameter run is unchanged, because the hold is
   in the service.
3. **Delivered Initiative for this profile.** A Sphinx of Wonder with a use
   left now refuses its own `start_encounter`/`join_encounter` Initiative
   (precise refusal). With uses spent it rolls (tested). Update
   `m1-integrated-play/initiative-336.md`, `m1-profiles/README.md` and
   `m1-playtest/initiative-336.md`. The pinned 323 / 8 / 1 / 4 counts are
   adapter-level and should not move; recount if any delivered tally is
   pinned.
4. **Architecture list** (`issue-15d-srd-playability.md`, "Discovered
   optional Reactions"). Move Burst of Ingenuity from silent to "guarded
   (precise refusal), row open".
5. **Inventory.** `monsters.sphinxes.sphinx_of_wonder` reactions component:
   evidence links to the two test files; disposition still open.
6. **Certification.** No operation or `ADAPTER_VERSION` change and no new
   authoritative fact; the hold reads C26's existing usage fact.

## Residuals and dependencies

* **GameMaster guidance: a required dependency for playability, not
  edited.**
  * The service has no re-ask loop. A `missing_state` ends the Turn as
    `PIPELINE_ERROR` (shown by the delivered-Turn test).
  * The `auras_in_range` description in `caller.py` says "Null when not
    asked", so the GameMaster will not volunteer it.
  * As a result, while a living, present Sphinx of Wonder with a use left is
    anywhere in the story (a familiar included), every check, save and
    Initiative fails until the GameMaster states the list. That is correct
    M1 protection, but costly in play.
  * Reusing the field is the judgement call against "no new GM protocol".
    The refusal wording mirrors `check_covering`'s.
  * Exact proposed additions:
    * `scene._subject`: add `out["roll_reaction"] = "Burst of Ingenuity"`
      for a creature with `burst.holds(subject)`.
    * `caller.py` `auras_in_range` description: append "For any check, save
      or Initiative while a creature marked roll_reaction is in the scene:
      also name each such creature within 30 feet of a roller, whatever its
      allegiance (an empty list if none)."
    * `docs/prompts/rpg_adjudication.md`: add the same sentence under
      "Naming aura holders".
* **Fall seam: resolved.** The encounter document and the Turn's records
  now reach `fall_auras`, so a spent Reaction rolls. What remains holds
  conservatively:
  * a fall outside a tracked encounter;
  * a Turn whose records could give the Reaction back.
* **Paused fall save (partly rechecked).** A Relentless Rage save
  reconstructed on resume is not put through Burst again; the check was
  settled before the pause.
  * **Rechecked:** in an encounter the fall's `SequenceStart.reads` hold
    the coordination. A change to it before the answer, such as the
    sphinx's turn beginning, refuses the answer before the save's die
    (tested).
  * **Rechecked (round 5):** when the fall scanned the story, its
    discovery is carried in the reads. A creature or character added, or
    one whose revision moved (uses, death), refuses the answer before the
    die and fails the delivery (see #261 above).
  * **Not rechecked (residual):** map positions are not in the discovery
    snapshot, so a sphinx moved into range while the sequence waits is
    not detected. The Paladin fall-aura check has the same shape. Closing
    it would mean adding the map to the fall's reads; that is left for
    integration to decide.
* **False-negative review.**
  * **Rollers.** `saving_throw` and `death_saving_throw` are never named
    alone; their causing operations cover them (forced saves,
    `begin_turn`).
  * **Save targets.** `adapter.savers` covers:
    * every target of a multi-target `creature_save_effect`;
    * a creature attack's rider save;
    * Topple, Retaliation offers included (they are `weapon_attack`
      proposals);
    * Undead Fortitude and Relentless Rage drops, through
      `zero_hp_savers`.
  * **Omitted range.** Leaving `auras_in_range` unstated is asked, never
    rolled.
  * **Map cross-check (residual).** A list stated `[]` or without the
    sphinx is taken as the GameMaster's spatial fact, as in
    `check_covering`. The service has no map at `prepare_turn`. Checking
    the list against the map would need a new orchestrator→service map
    interface, which the M1 scope here excludes.
* **Unwired story reader.** Without one (test rigs) only the Turn's subjects
  are seen; this is marked as `shortcut:`. Production wires
  `_make_rpg_template_loader`.
* **Unread conditions.** `cannot_act` refusing on an unread condition is
  treated as "can react", so the roll holds.
* **Executing the +2 is not built.** It needs a controller decision route
  (GameMaster or summoner), the use and Reaction spend, and an ordering
  against other post-roll alterations. The row stays open for M4.
* **Peer interfaces.** None needed.
  * **Shared `service.py` edits:** the `_burst` call, the `also` and
    `spatial` additions, the `_burst` method and the `fall_auras` tail with
    its two optional parameters. All are clear of the Orc section.
  * **Orchestrator:** only the `_with_fall` call site's `auras` lambda. The
    signature of `_with_fall` is unchanged.
  * **Tests:** `test_relentless_fall_turn._Prepares.fall_auras` accepts the
    new optional arguments.
* **Scratch files.** `probe_c26.py` (read-only C26 probe) and
  `attribute_shared_damage.py` (the attribution rerun) are in this
  directory. The session could not delete them; they can be removed or
  kept as evidence.
