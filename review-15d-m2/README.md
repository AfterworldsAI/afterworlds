# #231 M2 (CRD Issue 15d, martial party): review index

**Status: open.** Nothing here is accepted. M2 stays open until all of these happen:

* the current batch is integrated and its PR head passes the full gates, CI and Codex review;
* live flight on Duet's merged geometry has passed the Owner's and the joint flight tests;
* the Owner has playtested it.

Every test result named below is a focused local diagnostic, not acceptance or full-gate evidence.

Merged so far:

* **#268** (`5d59a8f5`): the first M2 batch. It added C30, the martial party and flight on #267's geometry.
* **#269** (merge commit `04bbc8d5`, PR head `b9ccdea4`): the C31 batch. It added the shared turn end, GameMaster-established sizes, the held fall, G1 and the extended route. It is kept below as history.

The current batch is on branch `crd-15d/m2-integrated-play`, based on `04bbc8d5`. It is not merged.

## Current batch: M2 integrated play (after #269, branch `crd-15d/m2-integrated-play`)

The release is unchanged. It is still C31: schema 43, projection `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`, selected and not activated in any live store. `capability.py` is untouched, so no adapter or manifest version moved. The batch adds migration **0065** and moves two prompt versions.

Each item below states what the code and its tests do. None is a support claim beyond those tests, and no inventory disposition was edited. Every row named below stays `open`.

### What this batch changes

* **Class languages on C31.** See `pipeline/rpg/proficiency_legality.py` and `tests/services/dnd5e_state/test_class_languages.py`.
  * **Rows.** `classes.rogue.thieves_cant/thieves_cant` (Thieves' Cant plus one language) and `classes.ranger.deft_explorer/languages` (two languages, from Ranger 2). These are C31's typed `LanguageGrantFact`s.
  * **Tables.** The offer is drawn from the two tables, `character_creation.create_your_character/standard_languages` and `/rare_languages`. It is the whole `Language` vocabulary, minus Common, the feature's fixed language and anything already recorded.
  * **Shared paths.** Languages now go through the same legality as proficiencies. Setup, the sheet review and repair, a hero's level gain, companion bind and `companion_advance` therefore all name an open language choice and list its legal values (`; legal: …`).
  * **Fail closed.** Each of these refuses with `MISSING_AUTHORITY`, and nothing is offered or accepted:
    * a fact citing tables other than exactly those two;
    * a table component missing from the binding;
    * an override of `character_creation.create_your_character`.

    The override and suppression tests are synthetic: they mutate the index in memory. No real override was applied.
  * **Who chooses.** The Sojourner chooses the hero's languages: setup prompt **v8** asks, and never chooses for them. The GameMaster chooses a companion's (OD-M2-1): adjudication prompt **v61**.
  * **Sheet view.** The sheet shows a read-only "Languages" line (`RpgSheetViewDTO.languages`, `RpgSheetPanel`, with its vitest case).
  * **Legacy behaviour.**
    * A stored hero sheet is not blocked. A revision is refused only for a failure it introduces, and the legal list is ignored when failures are compared.
    * A language cited to the bare class record is read as that feature's grant when the character is single-class and has gained exactly one such feature. The sheet is not rewritten.
    * The same citation is refused by name on a multiclass, a class the character lacks, or Ranger 1.
    * A stored companion Rogue, or a Ranger 2 or higher, without its languages can be completed (below). Otherwise its next advance asks for them.
  * **Still open, untyped.**
    * Base creation languages (Common plus two Standard, `character_creation.create_your_character/languages`) are typed nowhere, so they are recorded as stated and not judged.
      * The class checks depend on them, because a class pick must be a language the character doesn't already know. An untyped base language only counts as already known.
      * They need a reviewed rules-package successor fact.
    * Druidic is for M3.
    * A character who already knows every language would get an empty offer. This is not reachable in M2, and no rule was added.
* **Companion bind matches hero Accept.** See `services/companions.py` and `tests/services/dnd5e_state/test_companion_bind_parity.py`.
  * **F1, `classes.paladin.lay_on_hands/lay_on_hands`.** Bind now creates the full pool, as Accept does.
  * **F2, `play.d20_tests` component `only_one_base_ac`.** Bind takes one `base_armor_class:<choice>` pick wherever the calculations differ, with the ordinary base among the options. The pick is required.
  * **Route fixture.** It now binds Oska on Unarmored Defense, at AC 13 (F2b).
* **The GameMaster completes a companion's stored sheet.** This is `companion_advance` with `completion: true`. It has no class, Hit Point or level fields and gains no level.
  * **What it completes.** The keys the GameMaster's scene lists under `sheet_completion`: a base AC, a missing fixed grant such as Thieves' Cant, or an open choice such as languages.
  * **Recorded choices.** A recorded legal choice is listed separately under `recorded_choices`, and it stands. A legacy `default` base AC is honoured until the GameMaster changes it.
  * **Guards.** Completion uses compare-and-set on the Turn's revision. It refuses while a sequence is unresolved and refuses a pick that changes nothing.
  * **Audit (invariant 11).** Each completion appends one row to the new table `rpg_companion_completions` (**migration 0065**, `down_revision` 0064).
    * The row holds the picks, the reason, the changed fields and their values before and after, in the Turn's transaction.
    * Downgrade refuses while any rows exist.
    * No player route reads the table.
  * **Writer.** It is told that the companion "gains no level", and never that it gains a level.
  * **Tests.** `test_companion_completion_turn.py`, `test_companion_completion_writer.py` and `tests/persistence/test_migration_0065_companion_completions.py`. The head pin is now 0065 in `test_action_resolution_migration.py`.
  * **Stores.** A store copy must be upgraded to 0065 before it plays.
* **A companion's ammunition (B1, `equipment.weapons.ammunition/ammunition`).** The Turn's preflight now counts each shot against its own attacker's items (`rpg/service.py` `_ammunition_supply`). Before, it counted them against the Sojourner's, so a companion's arrows "held 0".
  * **Tests.** `tests/pipeline/orchestrator/test_companion_ammunition_turn.py` covers shots that hit and miss, a failed delivery, the retry and reload.
  * **Still not executed.** Recovering ammunition after a fight (half the expended ammunition, by searching) is not executed. `capability.py` keeps the source rule but doesn't run it. Spent ammunition therefore never returns, and the Vale route rations Kesh's shots.
* **Falls and shared turn ends** (ADR-015b 15b-50 implementation note). These are engineering readings, not Owner-approved. They change limitations 2–5 of the #269 batch; the current list is below.
* **Second party route, "M2 Vale."** Sorrel is the Monk hero; Tova (Paladin) and Kesh (Ranger) are companions. Files: `tests/ingestion/mechanical/m2_alt_sheets.py`, `m2_alt_play.py` and `test_m2_alt_play.py`; see [m2-owner-play/](m2-owner-play/README.md).
  * The level-5 run is opt-in with `M2_ALT_EXTENDED=1`. It restarts the server at level 2 and at level 5.
  * The "M2 Ford" route and its pins are unchanged, apart from Oska's corrected AC.
* **CI shard weights.** `scripts/ci_test_shards.py` refreshes `WEIGHTS` only, from #269's run 53213253004. The algorithm and the shard count are unchanged.
  * The longest shard drops by about 900 s in-sample, against a model error of about ±340 s. On held-out runs it drops by 200–400 s, which is inside those runs' own error.
  * Both gains are estimates, not observed.
  * `test_m2_alt_play.py` is weighted provisionally.

### Evidence (focused local diagnostics; not acceptance or full-gate evidence)

* **Owner route "M2 Ford," extended** (F/R/B to level 5, both server restarts): passed in 1,894 s, with Oska's corrected AC.
* **Owner route, browser:** 126 checks passed, 0 failed and 0 blocked. It ran on a disposable copy of the configured C31 store, upgraded to migration 0065.
* **"M2 Vale."** Both runs used disposable copies on C31, projection `89a0913e-…`.
  * The quick route passed in 281 s.
  * The extended route passed on 2 Jan in 928 s: 386 checks passed, 0 failed, 0 not checked and 0 blocked. It included both restarts and Archery on Kesh's longbow. The log is local (`.claude-pr/m2-integration/classes/tmp-ext/test_the_alternate_party_reach0/transcript.log`), not in the repo.
  * An earlier extended attempt ran out of arrows. That was the unexecuted ammunition recovery above, not a product defect. The route now rations the shots.
* **Frontend.** tsc, lint and prettier passed, and vitest passed 35 tests in one file.
* **Lanes.** Each lane's focused pytest sets passed, with `--no-cov`.
  * Lanes: languages, bind, completion, ammunition, falls and shared space, shard tests.
  * Their own checks were clean: ruff, black and mypy on the changed source.
  * The counts are in each lane's local progress note under `.claude-pr/m2-integration/`, which is not in the repo.
* **Not run.** The full suite, coverage, pip-audit, the inventory development check, CI and Codex review. The Owner's flight test and the joint live flight tests with Duet have not been run either.

### Limitations (current; each refuses by name and keeps nothing unless stated)

1. **A fall that asks, at a pause that already asks:** still refused (`_TWO_QUESTIONS`). No reachable witness was found, so the guard is kept.
2. **A predated fall that asks** now delivers alone.
   * It is the Turn's only operation. No model is asked.
   * The player is told that the stated action hasn't happened and that their turn and action are still theirs ("Your action waits"). Nothing of the turn is spent.
   * The resume's Writer narrates only the fall.
   * This replaces the earlier refusal.
3. **Shared landing order.** This covers a flight-loss fall where turn ends came after the record that grounded the flier. Two mechanisms apply, in this order.
   * **First, rejudgment** (`orchestrator/service.py` `_landed_ends`).
     * **What it does.** Every judged turn end after the grounding is judged again, whoever's end it is: the flier's, a creature's or a companion's. Each end is judged on the map as it stood then, with the flier's token on its landing square.
     * **Where it runs.** It runs at three sites, each with its own outcomes.
     * **An ordinary Turn whose fall resolves after the records** (`_fall_before_ends`). The map includes the Turn's landed moves.
       * If no verdict changes, nothing is rewritten.
       * If a verdict changes and no operation between the grounding and the fall changed the flier, the changed ends are replaced. The fall is moved to right after the grounding record, and the Writer is told it there.
       * If an operation did change the flier in between and only an end's status changes (no Prone added or removed), that status is corrected in place. The fall stays where it resolved. If a Prone changes, the Turn is withheld.
     * **An ordinary Turn whose fall asks** (its die or choice waits on the sequence).
       * An end whose Prone would turn on the fall's outcome is withheld.
       * An end whose status alone changes is left as judged.
       * A Turn paused for another question isn't judged again.
     * **A resumed delivery's fall** (`_delivery_landed_ends`). The ends that delivery resolved after the grounding are judged again on the map the delivery stands on. This happens before the fall's die goes on the ledger.
       * A changed end is replaced in place, and the fall keeps its place on the ledger.
       * Where the fall asks (the held fall), a changed Prone is withheld, and a change of status alone is left.
       * A delivery that moved another token has no map this can rebuild, so it is withheld where an end follows the grounding.
     * **Withheld at any site.** The Turn gets the generic movement refusal (15b-55) and keeps nothing where:
       * no landed map can be rebuilt, or the flier has no token;
       * a move landed after the grounding moves the flier, or enters a square sharing its landing;
       * an end's Prone changes and a later non-edge record resolved without it;
       * the grounding record can't be identified and any end changes;
       * the judgment itself refuses on the landed map.
   * **Then, the fallback hold** (`_shared_landing_held`). This applies where rejudgment finds no end to judge or changes nothing. A landing that would owe the Prone is held only in one case: the record that grounded the flier comes before the Sojourner's own `end_turn` in those records (`_grounded_before`). The Turn then gets the same generic refusal and keeps nothing. Under C30 every such landing is held.
   * **Witnesses** (`tests/pipeline/orchestrator/test_flight_live_turn.py`):
     * **Turn edges only:** a creature's end after the landing is judged on the landed map, owed for a wolf and exempt for a rat or a horse (`test_a_creatures_end_after_the_fliers_landing_is_judged_on_the_landed_map`).
     * **The flier's own end:** judged on the landed map too (`test_a_fall_before_the_fliers_own_end_in_one_turn_lands_before_that_end`).
     * **Moves after the grounding:**
       * the Lich steps clear of the landing, its end stays `alone`, and the Turn is delivered (`test_a_creatures_end_after_it_steps_clear_of_the_landing_is_unchanged`);
       * the Lich steps into the landed flier's square, and the Turn is withheld (`test_a_creatures_move_into_the_landed_fliers_square_is_withheld`).
     * **A step followed by the hero's own end:** held by the fallback (`test_a_fall_before_the_fliers_own_end_after_another_operation_is_held`).
     * **An effect on the flier between:**
       * the wolf bites the grounded hero before its own end, which would now owe Prone, so the Turn is withheld (`test_a_creatures_end_after_the_landing_and_its_bite_on_the_flier_is_withheld`);
       * a Tiny rat doing the same only changes its status to `exempt`, and the Turn is delivered (`test_a_tiny_creatures_end_after_its_bite_on_the_landed_flier_is_exempt`).
     * **A fall that asks:** with a wolf the Turn is withheld; with a rat it is delivered, and the fall's die is asked (`test_a_creatures_end_after_a_landing_whose_die_waits`).
   * **Not covered by a dedicated Turn test:** the resumed-delivery site (`_delivery_landed_ends`), and a later non-edge record that resolved without an end's changed Prone.
4. **Shared space on resume.** A resumed end in a Turn where nothing moves (`shared_space.fixed_map`) is now judged in operation order on the story's active map.
   * The map is read with `mapper.store.active_scene`, read-only. The delivery refuses if the map has moved since (`_Plan.judged_on`).
   * `LATER` still refuses after a move, a push, a Withdraw or a paused move. Those cases are constructed only, not reached in play.
   * The ADR note calls this an architecture change. It is not Owner-approved.
5. **Sizes and several moves.**
   * A shared end is judged on every course the Turn's moves can take: every combination of moves and Withdraws, times each push course consistent with the earlier pushes' branches.
   * A size the GameMaster establishes survives a lapsed `end_turn`.
   * An unknown size, or a token with no instance, still refuses.
6. **No mount binding:** unchanged (the #269 list, item 6).
7. **G2, the Bugbear Warrior's Light Hammer:** deferred to M4, unchanged.
8. **Base creation languages and Druidic** are untyped (above). The class language checks read base languages only as already known.
9. **Ammunition recovery after a fight** is not executed (above). Spent ammunition never returns.
10. **Companions in the app.** The app has no player surface that lists companions, and no player surface shows a completion.

### Remaining before M2 can close

* **The batch's PR.** Its final head must pass the full gates, pip-audit, the inventory development check, CI and Codex review.
* **The inventory.** Its links are updated separately, so no totals are given here.
* **Flight.** The Owner's flight test and the joint live flight tests with Duet (#211), on Duet's geometry ([flight/duet-interface.md](flight/duet-interface.md) §7).
* **Owner amendments and the version note.** Both are still proposed (the #269 list below, items 2–3). The new ADR-015b 15b-50 paragraphs are not Owner-approved either.
* **The Owner's playtest** on that head.

### Boundary

* **Duet (#211).** This batch makes no mapper edits. It adds one read-only call to an existing mapper API (`mapper.store.active_scene`, at replay). Remembered sizes and completions live in RPG state. Geometry, the map's storage, the UI, a Large Form footprint, teleport and creature or companion flight stay Duet's.
* **Nothing accepted.** Nothing here claims acceptance, merge, publication or activation.

## Historical: the C31 batch (#269, merged as `04bbc8d5`; kept as written except where marked)

*Limitations 2–5 below are superseded in part by the current batch above. Every count and timing in this section is a #269 figure, kept as history; none is re-measured for the current batch.*

### Release

* **Selected and certified: C31.** It is not published to, or activated in, any live store.
  * Schema 43, projection `89a0913e-2c1d-5c0c-a9ad-f3fdb9884120`, oracle file `srd-5-2-1-corpus-8781d4e0-a3b-c31.json` (sha `5c662d23…`).
  * Codex recorded it on 2027-01-01T07:48:41Z, approving it under the Owner's delegation for verified SRD data. The receipt is [recording-c31/codex-approval-2026-12-31.md](recording-c31/codex-approval-2026-12-31.md). That is not personal Owner approval, publication, activation, gameplay acceptance or merge.
  * C30 (`b3f831e1…`) is superseded in `oracle.py` and excluded from the package. `capability.CERTIFIED_RELEASE` names C31, so a story bound to C30 is refused on its projection.
* **What C31 changes.** C31 is C30 plus one typed clause: `play.combat/ending_in_occupied_space` (`playing-the-game.md`:1015) gains the trigger `ends_turn_in_occupied_space` and its "unless Tiny or larger" exception.
  * Schema 43 adds that trigger and lets it establish the "other creature" for its own component. This is Owner decision A (31 Dec), recorded in ADR-005d Decision 4 and narrowing the Known Unknown "Counterpart establishment outside transport". Other establishing structures stay unresolved.
  * Against C30, 1 rule, 163 records and 5 review units changed. Of 3956 components, only this one moved.
  * No component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved.
* **Controls.** Each native negative control fires exactly its own finding, untruncated ([native-c31/controls/](native-c31/controls/)).
* **Versions.** The manifest and adapter versions, and the reason each moved, are recorded in the [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md) version note and `capability.py`. They are not repeated here. The note is not an Owner-approved version change.
* **Prompt.** `docs/prompts/rpg_adjudication.md` states the GameMaster's role (below). Its own header records its version.

### What this batch adds (code; not a support claim beyond its tests)

* **Ending a turn in another creature's space** (`pipeline/rpg/shared_space.py`).
  * **Timing.** A creature ending its **own** turn in a space with another living creature has the Prone condition unless it is Tiny or larger than that creature. It is applied at its own `end_turn`, on the map as that turn leaves it, not on landing or entry and not on another creature's turn. A creature that moved clear owes nothing.
  * **Sizes.** Each creature is judged on its true size (`grapple.sizes_of`), never its token footprint.
  * **Sizes the GameMaster establishes** (Owner decision A, 1 Jan 2027: "Have the GM privately establish and remember the bystander's size when needed"; ADR-015b 15b-56).
    * **When it asks.** The verdict can turn on a size nothing typed settles: a token the story placed with no creature instance, or a stat block that prints more than one size (the sharer's or the subject's own). The engine then asks the GameMaster once, before any die, in a private clarification (`determine_sizes`). It lists only those tokens and only the sizes that could decide.
    * **What the answer must be.** Each answer goes on the `end_turn` it decides; the map and token ref are code-owned. An answer that is missing, malformed, for a token not asked, given twice, or outside the listed sizes is the pass's typed failure, naming no token.
    * **Remembered.** The Turn's commit records the size in the story's coordination as a `size` event (migration 0064). It applies to that token on that map while the token keeps its ref, and it survives the end of an encounter. A remembered size is reused and never asked again, and it cannot change.
    * **Pauses and refusals.** A paused sequence resumes on the answer it carries. A refused Turn commits nothing, so the next Turn asks again.
    * **Privacy.** The Sojourner is never asked. Records, views, the Writer, logs and error texts name no token, size or basis. The engine applies the Prone.
  * **Sharers.** The engine reads these sharers as Turn subjects (`_load_sharers`) and rechecks them at commit:
    * the encounter's order;
    * every creature or character instance of the story standing on the Turn's map (`_name_bystanders`; the list is code-owned and kept with the proposals, so a resume reads the same ones).

    A story token counts as a living creature. An unreadable instance fails closed before any die. A token whose ref names no instance of the story stays unknown and refuses (`MISSING_STATE`) where it would decide.
  * **Before any die.** An end that could only refuse later is refused before any die (`shared_space.preflight`). That includes a resume that would owe the Prone while later operations resolve without it (`LATER`).
  * **Hidden sharers.** A hidden sharer is never named: the refusal reads as the generic movement refusal (15b-55).
  * **Certification.** Every judged end records its status under `ending_in_occupied_space`. The clause is read exactly per use, because `component_schema_id` does not hash `applies_when` or qualifiers.
  * **Under C30** a shared end refuses by name.
* **Flight.** The full status is [flight/duet-interface.md](flight/duet-interface.md) §7.
  * **The fall's die is the mover's.** In a player-rolled story a shown hero fall is the Sojourner's die, and their reroll of it is theirs too. The foe's dice, hidden or backend dice, and walking falls are unchanged.
  * **No "keep going?" after a grounding hit,** on the announce Turn or on resume (`MoveContinuation.aloft`).
  * **Held fall.** At a resumed move's final delivery, a fall that asks a question (the die, a reroll, Slow Fall, Relentless Rage) is held (`hold_fall`). That Turn becomes a checkpoint that narrates the hit and the question. A failed narration keeps nothing new and draws no die. The retry asks the same question, and the answer applies the fall once. Codex reviewed this intermediate hold against ADR-015b 15b-34; it is not an Owner decision.
  * **Shared landing.** On C31 a landing in another creature's space is left to the faller's own turn end. The one order still held is listed under Limitations.
* **GameMaster choices (OD-M2-1, A-41).** Every choice of a classed companion is the GameMaster's, asked in the same adjudication when its rule offers it, never of the Sojourner.
  * **Relentless Endurance (G1).** An Orc companion's Relentless Endurance is now the GameMaster's to take or decline, shown or hidden. It is reached through a creature's attack, a save effect and a Deflect Attacks redirect.
    * A companion bound `monster` dies outright at 0 Hit Points, so it holds none. One bound `monster` but treated as a character keeps it.
    * Where the GameMaster can't be asked (an interrupted move), or the sheet is unregistered, the earlier refusal stands, before any die.
    * The use returns on a Long Rest.
  * **Rest answers.** A companion's rest answers (Hit Point Dice, optional changes) are the GameMaster's, and a refusal now says "the GameMaster decides", not "ask the player".
  * **Tests.** `tests/pipeline/orchestrator/test_m2_companion_relentless_endurance_turn.py`, 17 cases.
* **Owner route to level 5** ([m2-owner-play/](m2-owner-play/README.md)). A terminal-only `extended` mode plays the same party from level 1 to 5 (`play.py --to-level-5`; the test is opt-in with `M2_EXTENDED_ROUTE=1`, about 35 minutes), with two server restarts. It covers:
  * the player's Champion, level-4 feat and player-rolled level-5 Hit Point die;
  * the GameMaster's `companion_advance` (Thief, Berserker and Primal Knowledge);
  * Extra Attack, Uncanny Dodge (the GameMaster's) and Improved Critical.
  * E6 now strikes Oska with the Ogre again, exercising G1: a Critical Hit leaves him at 1 Hit Point and the use is spent, then restored on the next Long Rest.
  * Oska's level-1 class skills now follow the build (Perception and Survival), because the generic cohort repeated the background's Athletics.

### Milestone snapshot (#269 figures; focused local evidence; not acceptance)

The GameMaster-established sizes above are now implemented: ADR-015b 15b-56, with prompt v60 stating the clarification. The snapshot in the next list predates that change and is kept as recorded. The current evidence after it follows.

**Current evidence, after the bystander-size change:**

* **Owner route, browser.** On a disposable copy of the C31 store, upgraded to migration 0064, the quick route in the built app gave 126 checks passed, 0 failed and 0 blocked.
* **Bystander sizes.** After the "when needed" fix, Codex independently checked the G8 and H8 cases:
  * G8: no size is asked where Medium Wren already decides the Prone;
  * H8: the size is asked where the bystander alone decides.
* **Inventory.** At #269, the row `play.combat/ending_in_occupied_space` linked 142 tests. The row remains open.

**Earlier snapshot (before the bystander-size change):**

* **Release.** The C31 recording was verified after selection, and the native gate verification passed.
* **Certification.** Adapter `15b-d20-35` with manifest `15b-manifest-25` was certified against C31. This is a certification record, not acceptance.
* **Store.** A C31 play store was built for the Owner route. The route only ever plays disposable copies of it.
* **Owner route, terminal.** `tests/ingestion/mechanical/test_m2_owner_play.py` passed 10 of 10 on the C31 store. This covered the quick route and the extended route to level 5 (`M2_EXTENDED_ROUTE=1`), both server restarts, G1 at E6, and Oska's corrected skills.
* **Owner route, browser.** The quick route in the built app gave 126 checks passed, 0 failed and 0 blocked on C31. The extended route is terminal only.
* **Shared space.** The shared-space regression set passed 1753 tests.
* **Not claimed.** No overall pass is claimed. Still required:
  * the full gates, pip-audit, the inventory development check, CI, and Codex review on the combined PR's final head;
  * the Owner's flight test and the joint live flight tests with Duet;
  * the Owner's playtest (see Status).

### Limitations (supported behaviour: each refuses by name and keeps nothing)

*As of #269. Items 2–5 are changed by the current batch (its Limitations 2–5 above). Items 1, 6 and 7 stand.*

1. **A fall that asks, at a pause that already asks** (an announce Turn, or a resumed later pause) is refused: one pause carries one question.
2. **A fall whose cause predates the Turn, which asks a question, on a Turn whose records change the flier's Hit Points,** is refused before any die.
   * In a player-rolled story every such fall asks (the die is the Sojourner's).
   * A Turn that changes no Hit Points lands the flier and asks.
3. **Shared landing: the one order still held** (`_shared_landing_held`). When the release types the rule (C31), a flight-loss fall is held only when all of these are true:
   * The Turn's records already contain an `end_turn` whose subject is the Sojourner's own character.
   * The fall lands after those records. A fall resolved first, before the records, is never held for this.
   * That end was therefore judged before the landing. The Turn is refused with the generic movement refusal (15b-55), and the precise reason is logged.
   * Even then it is held only where the landing would owe the Prone:
     * a living creature shares the landing space;
     * the faller isn't dead and isn't Prone after the Turn's records;
     * the faller isn't Tiny;
     * the faller isn't provably larger than each creature there by its token.

   Under a release that doesn't type the rule (C30), every such landing is held.
4. **Shared space on resume.** A resumed Turn end that would owe the Prone while later operations in the same delivery resolve without it is refused before any die, on the Turn that starts the move.
5. **Shared space, sizes and several moves.**
   * A size the GameMaster can't establish is never defaulted, and the Turn refuses where it would decide. Examples are a sharer whose token ref names no instance of the story, or an instance that can't be read.
   * Where several of a Turn's moves could bring creatures into one space, the engine judges each single move landed and all of them landed, not every combination. An end that some combination leaves unsettled refuses, fail closed.
6. **No mount binding.** Nothing binds a rider to its mount: the ridden-steed fact names only the steed, and a ridden mount's turn is refused. So no Mounted Combat exception exists, and a rider sharing its mount's space is judged like any other creature at its own turn end. A trait that lets a creature share or stop in another's space (Swarm, Air Form) is not a Prone immunity; the general rule applies.
7. **G2, the Bugbear Warrior's Light Hammer** (deferred to M4). It is a creature special and is not executable; its attack is refused before any die.

## Historical: the C30 batch (#268, merged; kept as written except where marked)

### Binding (C30)

* **Release then selected: C30** (superseded by C31 above), schema 42, projection `47a65e5a-ddde-50d2-9429-46f00ee1d200`: [recording-c30/](recording-c30/), [native-c30/](native-c30/).
  * C30 is C29 under the schema-only lift `5d-lift-schema-41-to-42`: 113 manifest rows now render their enumeration. No fact or acceptance changes. No component schema id, template digest, operation, fall, award, grapple, flight or S1 pin moved, so it stays within the single M2 bump. Only the projection changed, and a store bound to C29 is refused on its projection.
  * C29 (schema 41, `a79a4d5d-…`) is recorded in commit `7d40fa2d` ([recording-c29/](recording-c29/), [native-c29/](native-c29/)). It added only typed creature Senses to C28 ([recording-c28/](recording-c28/), [native-c28/](native-c28/), [c28-source/](c28-source/)); the C28 projection is refused as superseded.
* **Rogue 3.** Rogue 3 (Thief) is now verified in the recorded rules, Jumper included ([native-c28/README.md](native-c28/README.md)).
* **Versions.** `15b-manifest-25` / `15b-d20-34` were proposed in a version note in [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md). They are on `main` since #268, and the combined PR supersedes them (above). Codex reviewed that note for technical consistency with the verified recording. It is not an Owner-approved version change, and it changes no decision.
* **Prompt.** `rpg_adjudication` was v58 in this batch: the Fighter's half-Speed moves (Remarkable Athlete, Tactical Shift). It has since moved on (above).

### Implementation in the C30 batch (still what the code does, unless the C31 batch above changes it; not a support claim beyond its tests)

* **One hero per Sojourner (OD-M2-1).** The GameMaster runs classed companions, each with its own persistent sheet: `companion_bind`, `companion_release`, `companion_resume`, `companion_advance` (`services/companions.py`). A companion levels through the same `rpg_sheet.advance` legality as the hero, and the GameMaster answers its choices.
* **XP policy B.** An encounter's XP is pooled and split equally among the helpers, companions included. The player sees only the hero's share (`encounter_rewards.py`).
* **Grappled by several sources (decision A, [grapple/decision.md](grapple/decision.md)).** Each grapple is checked on its own, and the Disadvantage applies once.
* **Lay on Hands (Owner ruling).** The player picks from a fixed list of legal amounts. Curing Poisoned is a separate 5-point choice that restores no Hit Points (`recovery.lay_on_hands`).
* **Armor on checks (R-ARMOR).** Worn armor is read from typed facts.
  * Untrained armor gives Disadvantage on Strength and Dexterity checks, Initiative included.
  * Armor with the Stealth flag affects Stealth only.
  * A Shield changes no check, and an unrelated ability never reads armor.
* **The Fighter's half-Speed moves (AC3; prompt v58).** After a Critical Hit (Remarkable Athlete, Champion 3) or Second Wind (Tactical Shift, Fighter 5), the holder is asked Move or Stay; a companion's choice is the GameMaster's. The move is up to half the Speed and provokes no Opportunity Attacks (`pipeline/rpg/athlete.py`). Limits:
  * **On a map,** the squares are named before the die, and an eligible operation that names neither a route nor an advance decline is refused before any die.
  * **The route takes no proposal** of the five-roll bound. But an operation with squares must be the Turn's last, so with Extra Attack, a later attack goes in the next Turn, or the earlier attacks decline the move.
  * **Not offered** on a hidden roll (the move would reveal the hit, as Withdraw's `withdraw.py:207`), on a Reaction's attack, or on a Grapple or Shove. Each record names why.
  * **Off the map,** the distance is half the walking Speed. No turn movement is spent, as with Withdraw.
* **Flight.** Duet's #267 geometry is merged into this branch (`dd672a30`, reconciled in `13538755`). The RPG consumer (`pipeline/rpg/flight.py`, the `FlightGeometry` protocol) is bound in production through `SpatialTurnService.flight_geometry`, so a Sojourner with a Fly Speed flies through the Turn on the map. A hero's flight is certified by `capability.certify_flight` (the pinned `flight` set; [ADR-015b](../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md) version note). Evidence is bounded to the hero lane's phase 5 (31 Dec): focused live-store tests in `tests/pipeline/orchestrator/test_flight_live_turn.py`. ADR-015b 15b-50 alone decides when a flier's fall lands: on the Turn that narrates the hit that grounds it, at every delivery.
  * **Ordinary Turn.** A hit or a save brings the flier down after its damage.
  * **A move's pause.** The fall lands on that paused Turn, as one more operation of the sequence.
  * **A resumed move's later pause, or its final delivery.** The fall lands there too, including a later grounding hit after a hit the Sojourner kept going past.
  * **Dice.** The fall's die is drawn once. On a resumed delivery it is put on the sequence's ledger before narration, so a failed narration keeps nothing else and the retry reuses the die. The fall is applied and audited once, and the rest of the flight lapses.
  * **Ending the flight.** A save that ends it (a Ghast's Claw → Paralyzed) makes the flier fall. A flier killed outright falls as a corpse, with no die and no Prone, and flies no more.

  * *Superseded in part by the C31 batch:* the fall's die is now the mover's (the Sojourner's in a player-rolled story), and a resumed fall that asks is held to a checkpoint.

  All map geometry belongs to Claude Duet (#211). The interface is [flight/duet-interface.md](flight/duet-interface.md) (§7 has the current status and holds); the Large Form footprint is proposed in [flight/large-form-interface.md](flight/large-form-interface.md).
* **Sight for one attack (PR #268 Codex P2).** Uncanny Dodge, Dodge, Redirect Attack and the hit-defense shortcut all read the attack's own resolved sight (`vision.attack_sight`). A `sees_attacker` statement that contradicts it is refused before any die, without saying which way; where vision is untyped, each keeps its earlier reading (`tests/pipeline/rpg/test_m2_attack_sight_readers.py`).
* **Invisible Stalker.** With C29's senses, an attack on it by an attacker who can't see it rolls with computed Disadvantage (no longer the M1 refusal); its own attack has Advantage where the target can't see it, but its Wind Swipe still refuses. Its creature-XP hold (`unapplied_defense`, from the historical C16 screening) stands until the held templates are reviewed, so a kill of it still pays nothing.
* **Long Rest (AC3).** A delivered Long Rest restores Hit Points and also ends temporary Hit Points, ends a maximum's reduction, regains spent Hit Point Dice and ends a reduced ability score, keeping raises. The result survives a fresh read of the store, and a replayed finish is refused. Untyped, a reduced score refuses by name and writes nothing. These are focused tests on C29; the node list is in `.claude-pr/m2-owner/rest-ac3.md`. Spell slots (M3) and Exhaustion from dehydration or malnutrition (M4) are not built here.
* **Adjudication output budget.** The main adjudication ask allows 4096 output tokens, room for a companion bind's complete sheet. The four short clarification asks keep 512. An answer the provider cuts off at its limit is refused before anything it names is applied. The details are in the playability doc's M2 section.

### Owner route harness (C30 evidence)

[m2-owner-play/](m2-owner-play/README.md) plays `preparation/turns/owner-route.md` on one story, "M2 Ford", with the same party from creation through level 2 and a server restart.

* **Current evidence (C30, integrated working tree on a disposable store, 31 Dec, Pacific).** Both local logs are under `.claude-pr/m2-owner/`, not in the repo.
  * **Terminal:** 105 checks passed, none failed, unchecked or blocked (`terminal-integration30.log`).
  * **Browser:** 126 checks passed in the built app, none failed, unchecked or blocked (`browser-integration30.log`). The Playwright spec passed.
  * The only refusal in either run is the expected Goblin Boss refusal (E2-HOLD).
  * They supersede the C29 integrated runs (`terminal-integration.log`, `browser-integration.log`, 31 Dec 14:03–14:09, with the #267 integration, the half-Speed moves, the Goliath work and the phase-4 flight edits present), the merged-#267 runs (`terminal267.log`, `browser267.log`) and the pre-merge runs (`run29f.log`, `browser29d.log`), all with the same counts.
  * Both runs include four events beyond the route's first pass:
    * Oska's Rage and his Hit Point Die at a Short Rest;
    * Second Wind;
    * Wren helping Oska;
    * the Potion of Healing, drunk in combat, where the rules allow it.
  * The browser spec ([m2-owner-play/e2e_server.py](m2-owner-play/e2e_server.py), `frontend/e2e/m2-owner-play.spec.ts`, `frontend/playwright.m2-owner-play.config.ts`) enters the terminal's default dice and choices. The runner confirms each one against the server's record of accepted rolls and choices. A person playing in the browser keeps their own dice, which leaves those checks unchecked.
  * The route itself plays no flight; flight is covered by its own tests and still needs the Owner's and the joint flight tests.
  * Nobody on the route reaches Champion (Fighter 3) or Tactical Shift (Fighter 5). The half-Speed moves never apply there, so these runs are not invalidated by them.
* **Alternate camp roster.** E2 uses six Goblin Warriors, keeping the same 300 XP. The Goblin Boss's refusal is kept as a regression: it is refused before any die and nothing is recorded, and the party is never told the hidden cause.
* **Regression test.** `tests/ingestion/mechanical/test_m2_owner_play.py` pins these checks. *Now re-pinned to C31* (projection `89a0913e-…`; the C31 result is in the snapshot above).
* **Levels 3–5.** *Superseded:* the extended route now plays them (the C31 batch above).
* **M2 stays open** (see Status).

### Known gaps (C30 batch; each reconciled against the current code)

* **Map work beyond flight.** Flight is live (above). There is no teleport, drag, hazard or map sight yet; they wait on their Duet handoffs.
* **Flight holds.** Each refuses the Turn and keeps nothing.
  * **Ending a turn in another creature's space.** *Lifted on C31* (above), except for the unsupported order. C29 and C30 had only a bare `play.combat/ending_in_occupied_space` fact with no typed trigger, so every fall from lost flight that would owe that Prone was held. The player read only the generic movement refusal (15b-55).
  * **A fall that would ask its own question at a pause or a resumed delivery.** *Narrowed by the C31 batch:* at a resumed move's final delivery it is now held to a checkpoint, and the player's die is theirs. Still refused: two questions at one pause (Limitations 1 above).
  * **A loss whose cause predates the Turn** (Draconic Flight running out between Turns) falls on the next Turn. That Turn is refused if it also changes Hit Points; in a player-rolled story that is now every such fall that asks (Limitations 2 above).
  * **Draconic Flight on a corpse** is left to its own end, since nothing typed ends a timed trait on death; it gives no flight.
* **Hiding the player's own roll.** *Closed in the contract (prompt v58).*
  * The code refuses before any die a hidden melee attack by the acting character (`rpg/service.py` `_decisions_offered`) and a hidden hero Second Wind (`athlete.py`).
  * The prompt also says their ordinary ranged attacks are shown, hidden only for an outcome beyond their notice, which then offers no move. No code check enforces that ranged rule; it rests on the GameMaster.
* **Goblin Boss (deferred M4).** A Goblin Boss's Redirect Attack (a Reaction answering an attack roll) is refused before any die. It is an M4 creature-Reaction gap, deferred to milestone 4.
* **The Net.** Escaping a Net is typed and tested: a check against the Net's typed DC frees the creature (`pipeline/rpg/thrown.py`, `net_escape`; `tests/pipeline/orchestrator/test_m2_gear_turns.py`). Destroying a Net, and throwing at objects, are still refused by name: no attack on an object is executed (the gear notes; `docs/prompts/rpg_adjudication.md`).
* **Survival.** The survival gear's hazards (malnutrition, dehydration, extreme cold) are deferred to M4 (prep `inventory/m2-scope-findings.md`, S-survival-gear). This includes the Exhaustion they cause.
* **Casting and other holds.** Casting (M3) and the other named holds stay refused by name; the dated snapshot in [proposals/README.md](proposals/README.md) lists them.
* **Companions in the app.** The app has no player surface that lists companions; only the transcript shows them. *Still true in the current batch.*
* **G1, Orc Relentless Endurance on a companion** (found by the party route at E6). *Fixed in the C31 batch* (above).
* **G2, the Bugbear Warrior's Light Hammer.** A creature special, deferred to M4 (Limitations 7 above).

### Remaining dependencies (updated for the C31 batch; the current list is under the current batch above)

1. **Duet (#211).**
   * Flight: #267's geometry is merged and bound ([flight/duet-interface.md](flight/duet-interface.md)).
   * Still needed from Duet's API: a Large Form footprint ([flight/large-form-interface.md](flight/large-form-interface.md)), map teleport, and the remaining geometry (drag, sight, hazard). Those handoffs in [flight/](flight/) are proposed, not agreed.
   * Acceptance needs the Owner's flight test and joint live flight tests with Duet.
2. **Owner amendments, still proposed** ([proposals/companion-amendments.md](proposals/companion-amendments.md)):
   * M-2 (ADR-015b actor);
   * 15b-44;
   * the ADR-015c classed-companions amendment;
   * M-3 (2b companion create);
   * M-4 (the #211 boundary, now narrowed by flight).
3. **Version note.** The ADR-015b version note records the combined PR's versions. It is not Owner-approved.
4. **Inventory.** The SRD inventory's C31 rebind, including the row `play.combat/ending_in_occupied_space`, belongs to the combined PR. *History:* the C30 regeneration named oracle `b3f831e1…`. [inventory/README.md](inventory/README.md) still describes the C29 regeneration.
5. **Required before merge:** the full gates, CI, and Codex review on the combined PR's final head.
6. **Owner playtest** on that head.

### Boundary

* **#268 (merged)** carried the live party (one hero, classed companions, XP policy B), the C28/C29 rules on C30, and live flight on #267's merged geometry.
* **The combined PR after #268** (merged as #269) carried:
  * C31's typed clause and its runtime, with the GameMaster-established sizes (above);
  * the flier's own fall die and the held fall;
  * G1;
  * the extended route.
* **The Duet #211 boundary.** All map geometry, storage, queries and UI are Duet's. This PR makes no mapper edits and consumes only existing mapper APIs (`heights.sharing_space`, `Snapshot`, `MapFlight`). The remembered sizes live in the RPG coordination, not on the map.
  * Still Duet's, and not carried: a Large Form footprint ([flight/large-form-interface.md](flight/large-form-interface.md)), map teleport, creature and companion flight, and the remaining geometry (drag, 3D sight, hazard).

M2 acceptance stays open (see Status).

### Older material (kept as written)

* [preparation/](preparation/) is the reviewed preparation (`3317ccd6`) and describes the base. It is not current.
* [proposals/](proposals/) and [recovery-c28/](recovery-c28/) are snapshots from their date. [proposals/README.md](proposals/README.md) still lists work as "not started" that later landed.
