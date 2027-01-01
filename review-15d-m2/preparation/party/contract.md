# Classed companions (OD-M2-1): proposed implementation contract

**Planning document only.** It is not an ADR, an Owner Decision or a product change. M1 is not accepted. Nothing here closes a row or earns acceptance credit.

* **Baseline.** Merged #266 at `98469ace`. Release C27, adapter `15b-d20-33`, manifest `15b-manifest-24`.
* **Ruling** (Owner, 27 December 2026): "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."
* **Ids.** `A-xx` ids are in [assumptions.json](assumptions.json): verbatim code anchors with a disposition. `P-xx` ids are in [fixtures.json](fixtures.json).
* **Checks.** [check_party.py](check_party.py) checks both files and this document's ids and links.
* **Evidence.** Code statements were read, not run.

## 1. SRD classification first

A companion is a *character* (it has a class sheet), but it is not a *player character*. The GM controls it, so the SRD treats it as a monster and an NPC.

| Rule | SRD | For a classed companion | Kind |
| --- | --- | --- | --- |
| Who controls | `rules-glossary.md`:1105, :1109, :1167 | The GameMaster. It is an NPC, never a player character. | SRD-fixed, plus the ruling |
| XP and levels | `rules-glossary.md`:788; `character-creation.md`:651–653 | It earns XP and gains levels like any character. | The ruling (SRD character rules) |
| Initiative ties | `playing-the-game.md`:897 | Every tie involving it is the GameMaster's, by `tie_order`. With one player character, no tie is the players'. | SRD-fixed |
| Simultaneous effects | `rules-glossary.md`:1297 | On its turn, the GameMaster orders them. | SRD-fixed |
| Heroic Inspiration grant (Human Resourceful) | `character-origins.md`:303 | Gained on finishing a Long Rest. The grant has no player-character condition, so it is recorded on the companion's sheet and never blocks the rest (A-49). | SRD-fixed |
| Heroic Inspiration expenditure | `rules-glossary.md`:867 ("you (a player character)") | A companion cannot expend it to reroll, so no reroll is offered on its dice (A-48). | SRD-fixed |
| Heroic Inspiration duplicate | `rules-glossary.md`:869 | The hero's duplicate is lost unasked: no other player character exists (A-21, A-22). A companion's duplicate may go to the hero if the hero lacks it. Giving it is the GameMaster's choice, made for the companion (A-21). | SRD-fixed; the give is GM choice |
| Halfling Luck | `character-origins.md`:291 | No player-character limit. A companion keeps it, and the GameMaster chooses its use (A-41, A-48). | SRD-fixed |
| Zero Hit Points | `rules-glossary.md`:684; `playing-the-game.md`:1215 | Monster Death applies unless the GameMaster treats that individual like a character (A-33, K-13). | GM latitude per individual |
| Ally (Help, and the like) | `rules-glossary.md`:200 | It is an ally. | SRD-fixed |

`playing-the-game.md`:419, the Heroic Inspiration sidebar, omits the glossary's "(a player character)". The baseline follows the glossary's specific limit and does not extend expenditure to an NPC.

## 2. Identities

| Identity | Storage | Directed by | Acts | XP | Advances | On player surfaces |
| --- | --- | --- | --- | --- | --- | --- |
| Hero | The session's `character_sheet_id` (A-01) | The Sojourner | Yes (null actor) | Sheet total | Player routes (A-04, A-05) | Fully |
| Classed companion | Its own 2b sheet plus an open `bound` registration (K-01) | The GameMaster | GameMaster proposals with `actor` (K-03) | Sheet total, its own event | GameMaster operation (K-10) | Party label and what narration discloses |
| Stat-block companion | A creature with an open association (A-30) | The GameMaster | Creature operations, as today | Share row only, unchanged (A-32) | Never | As a creature |
| Unregistered character sheet (`bram`) | A 2b sheet with no registration | — | Passive target only | Never | Never | — |
| Cast member (`nessa`) | The Story Bible | — | Never; it is not converted (P-BIND-04) | — | — | Narration |

Nothing converts between these identities. A creature or a cast entry never becomes a classed companion, and its shares are never moved.

`TurnCharacter` carries no role, so pipeline code needs another way to tell hero, companion and unregistered sheet apart. The Turn reads a `roles` map once from the registry (K-01). It is rechecked at commit like any other read (F-02).

## 3. Contract

* **K-01 Registration.**
  * Bound by the GameMaster's `bind_companion` in a delivered Turn. Ended by `release_companion`.
  * Both are append-only events in `rpg_companion_events` (Invariant 11). The open set is "bound with no later release".
  * A bind validates exactly as setup validates the hero (`create_character` under the story's current exact binding, the AC2 legality checks, readiness and `is_adjudicable`). It also requires:
    * the companion's explicitly recorded zero-HP treatment (K-13);
    * the companion's starting holdings (A-45).
  * Any open choice or missing provenance refuses the bind, as AC2 guards do. A companion is therefore never stored in a state that only a player repair could fix.
  * A rejection writes nothing. The repair is the GameMaster's corrected resubmission (P-BIND-02).
  * Refused: the hero, a foreign or unknown id (the same text, ADR-021 D8), a creature id, and an already-bound sheet (P-BIND-03).
  * Release keeps the sheet and its history.
* **K-02 Control.**
  * The Sojourner directs the hero only. The player's text is input to the GameMaster and authorizes nothing about a companion.
  * No player route takes a sheet id (A-04, A-05). No account or seat is added (A-40).
* **K-03 Actor.**
  * `RollProposal.actor` (`SubjectRef`, kind `character`) is optional; null means the hero (A-10).
  * A non-null actor must be an open companion of the story, read through the subject loader (A-09).
  * It is admitted only for operations in `COMPANION_OPERATIONS`. Any other refuses the whole Turn before any die (P-CTL-02, P-ATOM-03).
  * M2 minimum set: `weapon_attack`; the check, save and contest operations the hero has; `rage`; the companion move (K-08).
  * In an encounter, the actor acts only on its own turn. Outside initiative, on a turn the GameMaster began.
  * Turn edges check the role: the hero or an open companion may take a turn; an unregistered sheet may not (A-46).
* **K-04 The Turn's sheet stays the hero.** This covers `PreparedTurn.sheet`, the dice's sequence `actor`, the Writer views, `disclosure.public`'s `own` and a sequence's `character_id` (A-34 to A-38).
  * Three roles are kept apart:
    * the **operation actor**, the 15b-39 step actor, which is the companion for its own operations;
    * the **sequence character**, always the hero;
    * the **decision subject and its controller**: the Sojourner for the hero, the GameMaster for a companion or creature.
  * A companion is a read subject. The resume preparation compares every read subject's revision and holdings before any die (`sequence._read`), and the write transaction rechecks them (`sequence._recheck`).
* **K-05 Dice and visibility.**
  * A die is the player's only when its roller is the sequence actor (A-42). So a companion operation whose roller is the companion rolls on the backend, whatever the story's `dice_handling`.
  * Hidden companion rolls stay off player surfaces. Visible state shows the hero only (A-37).
  * Refusal text names a companion by party label, never by uuid (A-36).
* **K-06 Choices.**
  * Every choice the source gives "the player" is the GameMaster's for a companion: Rage, knockout, mastery options, Reactions, Relentless Endurance, Halfling Luck, the Hit Point method, level picks and hidden-roll preferences.
  * ADR-015b 15b-39 already requires this. A decision's snapshot records its subject. A subject the Sojourner does not control is the GameMaster's and is never a pending interaction. Post-roll Reactions say the same: "Anyone else's Reaction is the GameMaster's choice".
  * The code does not conform yet. `steps.decide` must route by `decider`: a companion decider goes to `decide_gm`, and any other non-hero character refuses (A-41).
  * Such a choice is never a pending interaction. No Sojourner standing preference is read from or written to a companion sheet (A-07).
  * **This does not forbid pauses in a Turn that carries companion operations.** The rule keys on the decision subject and the die's roller, not on the operation actor.
    * The hero's own eligible Reaction (an Opportunity Attack or a Ready) is the Sojourner's, as are the shown dice the hero rolls. Either can pause such a Turn (15b-39; `test_character_reaction_turn.py`, `test_readied_action_turn.py`).
    * The companion's operations before the pause commit with the announce checkpoint and are not re-run or re-asked on resume.
    * Example: P-PAUSE-01.
* **K-07 Encounter.**
  * `start_encounter` admits the hero and open companions. It refuses any other character (A-11, A-12; P-ENC-01, P-BIND-04).
  * A character joining mid-fight stays guarded (A-13).
  * A companion is a GameMaster reactor (A-17). Sides come from map tokens, so every foe move out of a companion's reach is refused by name until a companion Opportunity Attack is executed (A-44).
    * That is an M2 playability hold.
    * The smallest closure is the GameMaster's choice through the hero's existing weapon Opportunity Attack path.
  * Persistent Rage applies per roller (A-14). It needs a seam test: no level 1–5 fixture can show it.
* **K-08 Mapper** (#211).
  * A companion's token is `character:<companion id>`, placed by narration like the hero's (A-16).
  * The GameMaster's companion move follows the `creature_move` pattern, priced by `price_character` on the companion's own sheet and holdings (A-15).
  * The same state gives the same adjudication with the map open or closed.
* **K-09 XP** (#231 policy B, unchanged).
  * Helpers can be the hero, open companions and stat-block companions. The divisor is the number of named helpers, rounded down once. The remainder is recorded and not paid (P-XP-01, P-XP-02).
  * Each character helper is credited in the Turn's transaction: its own `awarded` event and its own revision compare-and-swap (A-24 to A-28).
  * Stat-block shares are unchanged (A-32). A companion can never be a priced defeat (A-31).
  * Disclosure skips the hero only (A-29). Only the hero's share reaches the Writer.
* **K-10 Advancement.**
  * The GameMaster's `companion_advance` runs in a delivered Turn. It uses `rpg_sheet.advance`'s validation (`REVIEWED_LEVELS`, blockers, the 2b validator).
  * The GameMaster supplies the picks. Hit Points are the fixed value or a backend die drawn only after validation.
  * One `advanced` event names the companion and the Turn (A-26, A-27).
  * The hero's open die request is found by sheet, not by story (A-43).
  * Refusals and stale revisions write nothing (P-ADV-01, P-ADV-02). There is no held-correction flow for companions.
* **K-11 Rest.** A rest step may name an open companion as its subject, with its own episode under its own sheet (A-20, P-REST-01). Its species gains apply to its own sheet (A-49, K-15).
* **K-12 Atomicity, replay and resume.** Retry follows the two cases U-4 establishes; nothing beyond them is claimed.
  * Everything happens in the delivered Turn's transaction. A refused, blocked or stale Turn writes nothing for any participant (P-ATOM-01 to P-ATOM-03).
  * **Before a commit**, including a stale recheck, a refusal or a failed Turn with no checkpoint: nothing is recorded, so nothing is reused. The resubmission is a new adjudication that spends once (P-ATOM-01, P-PER-01 a). A redraw is witnessed only for a refused fall (U-4).
  * **After a recorded checkpoint or answer:** a failed narration rolls back only that Turn. The retry reuses the recorded mechanics, draws no die and spends nothing again (P-PER-01 b).
  * Uniqueness on settlements and events stops a duplicate. A replayed resume is refused and changes nothing (P-RES-01).
  * **Resume.** It rechecks every read subject, including a companion that is neither the actor nor the snapshot's subject.
    * `sequence._read` re-prepares the Turn and requires the stored reads unchanged before any die: each subject's revision and holdings, the coordination and the discovery.
    * `sequence._recheck` repeats this inside the write transaction.
    * A Reaction spent after the question refuses the answer (`test_falls_encounter_turn.py`). A GameMaster take stays spent across the durable replay (`test_reaction_spend_replay_turn.py`) (P-RES-01, P-PAUSE-01).
* **K-13 Zero Hit Points.** This is GameMaster latitude per individual (`playing-the-game.md`:1215), not Owner policy.
  * The bind records each companion's treatment explicitly: "like a character" (death saves) or "monster". There is no default, and a bind without a treatment is refused.
  * `_as_character` reads the treatment the way a creature's `zero_hit_point_treatment` is read (A-33, P-ZERO-01).
  * **Recommendation**, for the GameMaster prompt and setup guidance: treat a persistent companion like a character. It has its own sheet, XP and advancement, so death saves are the clear player-favorable choice. It stays a recommendation; nothing forces it.
* **K-14 Out of scope for M2.**
  * Seats or accounts; player control of a companion.
  * Conversion of creatures or cast members.
  * A companion joining mid-fight, Ready, summons and spells (M3).
  * A party-wide rest action; a companion sheet UI.
  * Companions expending Heroic Inspiration (a house rule; K-15).
* **K-15 Heroic Inspiration.** Grant, expenditure and duplicate are separate (§1).
  * **Grant.** Recorded on the companion's sheet, sourced to Resourceful. The rest is never blocked (A-49).
  * **Expenditure.** Hero only.
    * There is no GameMaster spend proposal today: the reroll is code-offered after a holder's die. `rerolls.holder_of` gives `heroic` to the hero alone.
    * A companion roller is offered no Heroic Inspiration reroll, and its flag stays (A-48).
  * **Duplicate.**
    * The hero's is lost unasked (A-21, P-HI-01).
    * A companion's may go to the hero if the hero lacks it, by the GameMaster's choice in the same adjudication. The Sojourner is never asked (A-21, P-HI-02).
    * Nothing moves from the hero to a companion.
  * **Optional house rule.** Letting companions expend Heroic Inspiration is outside the baseline. It needs its own recorded ruling and fixture.

## 4. Minimum file changes (one integrated candidate)

| Id | Where | Change | Covers |
| --- | --- | --- | --- |
| F-01 | `migrations/content/versions/0062_*`, `persistence/orm/dnd5e_state.py` | `rpg_companion_events`. `uq_rpg_sheet_advancements_turn` becomes unique on (`turn_id`, `sheet_id`, `kind`). The turn check admits a Turn-made `advanced`. | A-26, A-27, K-01 |
| F-02 | `services/` (2b-owned module) | `open_companions` and `require_companion`; the Turn's `roles` map and its commit recheck; bind/release writing in the Turn's transaction | K-01, K-03, A-46 |
| F-03 | `pipeline/rpg/capability.py`, `caller.py`, `service.py`; prompt v55 | `bind_companion`, `release_companion` and `companion_advance` operations; a `COMPANION_OPERATIONS` table; the tool-schema wording ("at most one character") | K-01, K-03, K-10 |
| F-04 | `models/rpg.py`, `pipeline/rpg/service.py`, `adapter.py` | `RollProposal.actor`, resolved through the subject loader with `require_companion`; the companion as roller; the role check on turn edges | A-10, A-42, A-46 |
| F-05 | `pipeline/rpg/steps.py` | `decide` routes by `decider` | A-41 |
| F-06 | `pipeline/rpg/encounters.py`, `adapter.py` | The fence admits the hero and companions. Persistent Rage per roller. | A-11, A-12, A-14 |
| F-07 | `pipeline/rpg/spatial_turn.py`, `creature_moves.py`, `api/pipeline_wiring.py` | The reactor partition by controller; the companion move; party placement; companion Opportunity Attack or an accepted hold | A-15 to A-17, A-44 |
| F-08 | `services/rpg_sheet.py`, `pipeline/orchestrator/service.py` | Credit every character helper with a per-sheet compare-and-swap and event; the `companion_advance` service; the die request filtered by sheet | A-24, A-25, A-28, A-43 |
| F-09 | `pipeline/rpg/encounter_rewards.py` | Disclosure skips the hero only | A-29 |
| F-10 | `pipeline/rpg/rest.py`, `damage.py` | A companion as the rest subject; `_as_character` reads the companion's treatment | A-20, A-33 |
| F-11 | `services/dnd5e_state/holdings.py` caller | Starting holdings at bind, planned once with the hero's starting equipment | A-45 |
| F-12 | `rest.py`, `inspiration.py`, `rerolls.py` | The companion's duplicate goes through the GameMaster's give-or-lose choice; Heroic Inspiration expenditure is hero-only; the comments cite OD-M2-1 | A-21, A-22, A-48 |

Unchanged, and fences to keep: the session, setup, player sheet routes, visible state, disclosure ownership, sequence ownership and `rpg_parties` (A-01 to A-06, A-34 to A-38).

The candidate adds operations, so the manifest and adapter versions move and certification runs. No new Rules Package fact is required: the zero-HP treatment is a GameMaster input, and the XP table is the recorded C14.

## 5. Amendments and sequencing

Every row's quoted anchor is in `assumptions.json` under `authority`, and the checker verifies it against this checkout.

| Id | Authority (anchor) | What it already says | Amendment needed |
| --- | --- | --- | --- |
| M-1 | [ADR-015c](../../../docs/decisions/adr-015c-rpg-product-startup.md), line 72 | Setup only. "in-play rebuild or rebinding" is out of scope. | Record GameMaster-led companion creation in play (A-08). Owner acceptance. |
| M-2 | [ADR-015b](../../../docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md) (#127): 15b-39 at lines 1173–1182, 15b-44 at 1267–1271, post-roll "Who chooses" at 1495–1498 | 15b-39: a step records its actor, and a decision snapshot records its subject. A subject the Sojourner does not control is the GameMaster's and never a pending interaction. Post-roll Reactions: "Anyone else's Reaction is the GameMaster's choice". | Mostly conformance (A-41), not new authority. Extend 15b-44, which names only "a creature or cast member", to a GameMaster-controlled character reactor. State that a companion's dice are backend rolls. |
| M-3 | [2b traceability](../../../docs/architecture/issue-2b-character-state.md) (#185), lines 16, 43–44 and 186 | One document per character or creature, so many sheets per story are already allowed. F11 `death_state` and F12 `heroic_inspiration` are per-sheet. "No production creation or request route", except 15d's `create_creature` at combat entry. | Record the bind as a new production caller of `create_character` and `create_item`. Registration and the zero-HP treatment are product state beside the document. |
| M-4 | The [#211 boundary](../README.md) of the preparation packet, from [#231](https://github.com/AfterworldsAI/afterworlds/issues/231), *Mapper dependency* | M2 consumes #211's scene, routes, reach, cover and interruptions, and changes no mapper code. Map open or closed must give the same adjudication and visibility. | Companion tokens, the companion move, the reactor partition and the companion Opportunity Attack fall within that consumption. Record them in #211's scope or this document, and give no player visibility of a companion beyond what a seen token shows. |
| M-5 | #231 issue and [the 15d document](../../../docs/architecture/issue-15d-srd-playability.md) | It records M1 state. No OD-M2 entry yet. | Record OD-M2-1. The M2 "martial party" is the hero plus classed companions. Restate the Owner route. |
| M-6 | [rpg_adjudication.md](../../../docs/prompts/rpg_adjudication.md), line 320 | "(at most one character, the acting one)" | `actor`; the bind, advance and release tools; the encounter wording; the K-13 recommendation; the K-15 limits. |

ADR-021 needs no amendment (A-40).

**Order inside the one candidate.** Each step depends on the one before.

1. S1: registration, roles, bind and release, with holdings and the zero-HP treatment read (F-01 to F-03, F-11, F-10 `damage.py`).
2. S2: the actor and decision routing, with K-04 to K-06 invariants, and Heroic Inspiration expenditure limited to the hero (F-04, F-05, F-12 `rerolls.py`).
3. S3: the encounter fence, the reactor partition and per-roller Rage (F-06, F-07), landing together with S4.
4. S4: XP crediting (F-08, F-09).
5. S5: advancement, rest and the companion's duplicate (F-08, F-10 `rest.py`, F-12 `rest.py`).
6. S6: the mapper move, tokens and companion Opportunity Attack (F-07).

Hard constraints:
* A-11 must not lift before A-24, A-25 and A-28 hold. Otherwise a companion would silently get a share with no XP.
* A-17 and A-41 must hold before A-11 lifts. Otherwise the Sojourner would be asked about a companion's Reaction or feature.
* A-43 must hold before the first companion advancement.
* A-48 must hold before a companion is ever a roller. A companion can be bound already holding Heroic Inspiration.
* A-33 must hold before the bind lands. Otherwise a companion recorded as "monster" would still get death saves.

## 6. Resolved by the planning review (not Owner decisions)

* **OD-M2-2, zero Hit Points.** The SRD leaves this to the GameMaster per individual (`playing-the-game.md`:1215), so it is not Owner policy.
  * The treatment is recorded explicitly at bind, and there is no unrecorded default.
  * The recommendation is "like a character" for persistent companions (K-13; P-ZERO-01, P-BIND-01).
* **OD-M2-3, Heroic Inspiration.** The SRD settles the baseline: the grant is recorded, expenditure is the hero's only, and only a companion's duplicate can go to the hero (K-15; P-HI-01, P-HI-02). Letting companions spend it would be a separate optional house rule.

No Owner decision is open in this packet. Some points are engineering readings for review rather than Owner decisions:
* backend dice for companions;
* companion sheets kept off player surfaces;
* a release keeps the sheet;
* the companion Opportunity Attack hold (A-44).

## 7. Unknowns (settle by dry diagnostic before claiming)

* **U-1. Several combatants' turns in one delivered Turn.** Narrowed by evidence.
  * Established, out of combat only: one delivered Turn carries the Sojourner's move plus one creature's `begin_turn`, operations and `end_turn`, with no encounter. A Bite on a mover who fell in that Turn is refused before the Bite's dice, and without the Bite the Turn is delivered. These are the fall and Bite tests in `tests/pipeline/orchestrator/test_m1_fall_beside_damage_turn.py`, lines 1–131; the docstring says "Out of combat".
  * Not established:
    * inside initiative, the hero's `end_turn` followed by the next combatant's `begin_turn` in one Turn;
    * a companion's edges in any chain. Turn edges have no role check (A-46).
  * Sibling consequence: a companion's operation in the same Turn that changes a falling hero's Hit Points (an attack or healing) is refused like the Bite. Plan the companion's turn as its own Turn, or accept that refusal.
* **U-2. Other routes to the Sojourner.** Paths other than `steps.decide` (A-41) that could ask the Sojourner about a sheet were not enumerated: standing-preference readers (A-07) and route choices (`route_choice.py`). Grep every `decider=` and preference read before S2.
* **U-3. Pauses in a Turn carrying companion operations.** Corrected: an earlier draft said that under K-06 such a Turn must not pause. That contradicted ADR-015b 15b-39 and P-RES-01. Resolved by reading the sequence code (K-04, K-06):
  * A companion's own choices never pause.
  * The hero's eligible Reaction, or a shown die the hero rolls, may pause such a Turn. The sequence's `character_id` stays the hero, and the pending snapshot's subject is the hero.
  * Read but not found: a path by which a companion's *own* operation gives the hero a Reaction or a die at M2 levels. The code skips a mover on the reactor's side for an Opportunity Attack (`creature_moves.py`, A-44) and for a Ready (`reactions.py`:783, `spatial_turn.py`:2397). The hero's Ready check runs only on a GameMaster creature's move (`spatial_turn.py` around 2015), and its trigger may name only a GameMaster creature (`adapter.py`:326), and hero Fighting Style Reactions are not executed.
  * The realistic pause is therefore a GameMaster creature's move after or beside the companion's operations (P-PAUSE-01).
  * The companion move (K-08) must keep the same-side skip. A move-side question that remains is whether an open hero Ready ("a creature enters D6") fires on a companion's move. The code says no. The SRD's Ready trigger is the player's perceivable circumstance, so keep the code's reading unless the GameMaster contract states otherwise.
* **U-4. Dice on retry.** Split into two cases by evidence. No guarantee of the same dice is claimed beyond them.
  * **Recorded mechanics.** After a sequence's checkpoint or a committed answer, a failed narration rolls back only that Turn. The retry reuses the record and draws no die. Sources: ADR-015b lines 1463–1468 and 1533–1536; the door tests in `test_m1_delivered_gap_turns.py` assert `world.drawn == []`, and a resume that lost its checkpoint refuses rather than spend again.
  * **Nothing recorded.** A failure before the commit commits nothing, and the retry runs afresh. Such failures include a provider failure, stale state, a refused fall and a failed announce Turn.
    * The failed-announce door test retries and takes the Reaction once. It draws no die, so it says nothing about dice.
    * The only redraw evidence is for a refused fall: the 15d document says its retry "draws a fresh fall die".
  * **Still open.**
    * A redraw is not witnessed for a Writer failure or a stale commit in a Turn without a sequence.
    * ADR-015b 15b-33 (lines 730–731) says failed final narration "does not authorize rerolling". How it applies to a Turn with no recorded mechanics was not read closely.
    * No test witnesses either case for a companion's spend or for `start_encounter`'s Initiative. P-ATOM-01 and P-PER-01 are written to these cases and stay gaps.
