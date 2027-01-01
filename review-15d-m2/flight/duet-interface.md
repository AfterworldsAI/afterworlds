# Flight on the map: the interface for Claude Duet (`afterworlds.flight/1`)

**Status:** handoff for implementation, draft revision 2. It was prepared in the #231 M2 candidate (CRD Issue 15d) and is proposed pending Owner merge; no Owner approval of this text is claimed. Revision 2 folds in [the Codex review](codex-review.md). Its resolutions are **Codex review resolutions, not Owner rulings**. Where this text and that review differ, the review governs.

Nothing here is deployed. A passing contract test on either side proves only that side against the examples (§9). Since #267 the RPG side flies a Sojourner on Duet's map in local delivered Turns (hero lane phase 2, §7); that is not acceptance.

## Why this exists

* **Owner decision B, 30 December 2026** (as relayed to this lane):
  * Mapper changes are reserved for Claude Duet.
  * #231 (CRD Issue 15d) defines this interface and owns the flight rules.
  * M2 stays open until both sides work together.
  * There are no mapper edits from this side and no second geometry store.
* This narrows proposal M-4 ([`../proposals/companion-amendments.md`](../proposals/companion-amendments.md)), which said "No mapper query changes". Flight needs mapper changes, and they are Duet's.

## The split

| | Mapper (Duet) | RPG (#231, `pipeline/rpg`) |
|---|---|---|
| Owns | The single scene record: where things are in three dimensions (altitude, surfaces, headroom, obstacle and wall tops), vertical occupancy as geometry, the player projection and visibility, the drawn-route UI and DTO, staged updates | What it means: Fly Speed and hover sources, legality, cost, Dash, speed switching, landing, falls and their dice, flight loss, Opportunity Attacks, refusals and questions, Writer facts |
| Writes | The revision, via typed updates the RPG stages | Nothing spatial. It stages `move_token` / `set_elevation` with the Turn, as today |
| Decides | Nothing about rules (as `mapper/models.py` says today) | Nothing about geometry. It never stores, infers or invents an altitude |

**Invariant.** Altitude lives only on the mapper's revision. The RPG side never keeps it on a sheet, the coordination document, an `ActiveEffect` or a continuation as a source of truth. A resumed flight checks the revision again (§7).

**Neither side invents missing geometry.** What the map doesn't know is reported as unknown; the GameMaster's existing clarification path settles a material question (§3, §6).

## First integration (Codex review)

Start with the vertical position and step records of §1–§3. Retain the existing ground path and revisions unchanged. Test, through real mapper queries:

1. a straight ascent at one square (fixture I1);
2. two creatures at different heights over the same square (I2);
3. a hidden pit (F4).

Supply the source and destination elevations for every segment, including a purely vertical one. Show only what the character can see. The RPG side binds the returned facts, decides costs and interruptions, and stages the resulting route.

## 1. Storage (extend existing models; Duet owns the shape)

All heights are absolute feet above the map datum: the floor at 0, a `Level` at `+height_ft`, a pit's floor at `-depth_ft`. **Heights are exact.** An existing surface height, pit depth or landing keeps its own value (a 3-ft dais is 3); nothing is rounded to 5 ft. The 5-ft limit applies only to a gridded step (§3).

| Existing symbol | Extension asked for |
|---|---|
| `Token` | `z_ft: int \| None = None`: the bottom of the creature's space. `None` means it stands on the surface of its square, which is every token today, so old revisions read unchanged. Never set for a creature standing on its surface. |
| `Area` (`indoors`) | Headroom: `ceiling_ft: int \| None`, absolute. Indoors with no ceiling recorded is **unknown**, not open; outdoors `None` is open sky. Don't default a number. |
| `Feature` (`blocks_step`, `cover_geometry`) | `top_ft`: the height of its top, `null` for full height (today's meaning), or unknown. Don't default a number for a feature whose height the scene never gave. |
| walls (`hwalls`/`vwalls`) | A wall's top where the scene knows it; full height where it is full; unknown otherwise. Solid `#` is full height. |
| `Pit` (`depth_ft`, `hidden`), `Level` (`height_ft`) | Unchanged. The surface of a pit square is its floor; a hidden pit's squares project as the disguise surface (§5). |

## 2. Updates (extend `mapper/models.py` `SpatialUpdate`)

Each line is an independent message:

```json
{"op": "move_token", "token_id": "hero", "route": ["H8", "H9", "H10"], "z_ft": [0, 5, 10]}
```

```json
{"op": "set_elevation", "token_id": "hero", "z_ft": null}
```

* `MoveToken` gains an optional `z_ft` list, parallel to `route` and of the same length.
  * Absent, it keeps today's ground behaviour for a token on its surface. **It cannot implicitly land an airborne token**: a heightless move of a token aloft is rejected. In play (phase 2) the RPG refuses one first, by walking's own `IN_THE_AIR` in `movement.walk` (`flight.ground_route_refusal`/`AIRBORNE` still has no production caller).
  * `footprint_free` must check vertical overlap: a token aloft doesn't block one on the surface below it.
* `SetElevation` covers take-off or landing in place, and a fall's landing: `null` means on the surface of the token's square. A fall never moves a token sideways.
* Forced movement aloft (R11) is a `move_token` whose `z_ft` repeats the token's height.
* The RPG stages both in the Turn's order, exactly as it stages `MoveToken` and `SetHidden` today. A failed transaction changes neither position nor resources.

## 3. Queries (pure, over one `Snapshot`, truth or player projection)

Extend `mapper/geometry.py` beside `step_facts`. The RPG walks every flight path twice, as `movement.planned` does for walking: once over the player projection (refusals and questions) and once over the truth (hidden things only stop or reveal).

| Query | Returns |
|---|---|
| `position(snap, token_id)` | `{"square", "z_ft", "surface_ft"}` (resolves `None` to the surface) |
| `surface_ft(snap, square)` | The highest standing surface there, or `null` for solid or off the map |
| `flight_steps(snap, path, footprint)` | One step record per pair of points (below) |
| `occupants` | Every token whose squares cover the step's end square, at any height, with its `z_ft` (resolved), `footprint` and `side`. The RPG decides overlap and passage. |

A **path** is a list of points `{"square": "H9", "z_ft": 5}`. Each gridded step moves at most one square sideways (orthogonal or diagonal) and changes height by at most 5 ft, and it moves at least one of the two. Points keep exact heights (a step from 5 down to a 3-ft dais is a step). A step that is not one step is refused by the RPG.

A **step record** reuses `StepFacts` (`crossed`, `corner`, `end_char`, `on_map`, `pit_id`, `occupants`) and adds heights:

```json
{"from": {"square": "H8", "z_ft": 0}, "to": {"square": "H9", "z_ft": 5},
 "on_map": true, "end_char": ".", "wall_crossed": false, "corner_blocked": false,
 "surface_ft": 0, "headroom": {"kind": "open"}, "obstacle": null, "pit_id": null,
 "occupants": [{"token_id": "goblin", "side": "hostile", "z_ft": 0, "footprint": 1}]}
```

* `headroom` is `{"kind": "open"}`, `{"kind": "ceiling", "ceiling_ft": 10}` or `{"kind": "unknown"}`.
* `obstacle` is `null` or `{"feature_id": "boulder", "top_ft": 5}`; `top_ft` is feet, `null` for full height, or `"unknown"`.
* `wall_crossed` and `corner_blocked` are today's `EdgeFact.blocks` and the corner test (`movement._corner_cut`), as geometry. An optional `wall_top_ft` (feet, `null` for full height, or `"unknown"`) gives the crossed wall's top; absent means full height (F21).
* Unknown headroom aloft, or an unknown top met by the path, is a **question**, not a refusal: the RPG returns status `ask` and the GameMaster's clarification path settles it (F6, F20).

**Reach and distance.** `distance_to_token_ft`, `leaves_distance` and `reactions.leaves_reach` are 2D today. Duet supplies positions; the RPG measures 3D gaps itself (§6, R1) and never asks the mapper to judge reach.

**Sight and cover.** Where height affects line of sight, cover or a finite obstacle, the mapper answers with the known geometry, or reports explicitly what it doesn't know. It never silently reuses a flat answer and never discards existing cover. The GameMaster resolves a missing material fact under #231; the mapper owns player visibility.

## 4. The drawn route and the player

* **DTO.** `MovePathDTO` (the mapper's typed seam for route handlers) gains an optional per-vertex `z_ft`. A drawn path with heights is a flight intent; one without is a walk, as today.
* **UI** (Duet; the RPG supplies text and decisions only):
  * a height control while drawing;
  * a height badge on an airborne token (seen tokens only);
  * a "land" action;
  * the RPG's preview cost, refusal or question, shown as today.
* **Spoken and drawn paths are the same intent.**
  * Explicit spoken waypoints ("up to the ledge at D4, then to H11") are kept as spoken.
  * "15 feet up" means 15 ft above the destination's surface.
  * Where no waypoint names a height, the fallback (`flight.canonical_path`) changes height by up to 5 ft on each sideways step from the start, then straight up or down at the destination. It is used **only where no consequential choice remains**: at binding the RPG also prices the climb-first alternative over the player projection (`late=True`) and, when the two differ in anything the player would care about (`flight.choice_matters` on the two plans, plus any change in the Opportunity Attack exits `leaves_reach_at` finds), asks the Sojourner, using only player-visible facts. The helpers exist and are tested; nothing calls them in production yet.
  * A drawn path equal to the spoken one is the same intent byte for byte (F12). A drawn path that differs is used as drawn, with the RPG's warning, as for walking today.

## 5. Hidden things and visibility

* `player_snapshot` projects `z_ft` only for tokens the party sees; an unseen aloft creature is absent, height included.
* A hidden pit projects as its disguise surface (`surface_ft` 0 on the floor). The truth's `surface_ft` is the pit floor.
* Headroom and obstacle and wall tops project only where explored.
* Nothing hidden shapes a preview's cost, warning, question or refusal. **The player is never told a hidden thing caused a preview failure.** In the truth walk a hidden creature or obstacle only stops the flight (at the last point the flier may end, F16, F19) and is revealed; a hidden pit is revealed under a landing (F4). The player hears only "an unseen creature" or "something unseen in the way".
* The truth may differ from the projection only by hidden things. Any other disagreement fails closed (the Turn errors; nothing moves).

## 6. Flight rules (RPG side)

R-readings are implementation readings. R1 and R7 are as the Codex review resolved them; none is an Owner ruling.

The sources are `rules-glossary.md` Flying (:806), Fly Speed (:810), Hover (:899), Falling (:800) and Dash (special speed); Playing the Game lines 923–927 (diagonals); and `character-origins.md`:160 Draconic Flight. In C27 the first three are prose only. The C28 native candidate, frozen at increment 13, types them as six `flight_rule` facts (one sentence stays `out`). `flight.flight_rules` reads those facts and `flight_loss` decides with them: `falls_on_trigger` gives the conditions (Incapacitated, Prone) and Fly Speed 0, `hover_holds_aloft` (on Flying and on Hover) gives the hold, and `aloft_until_land_fall_or_die` keeps a flier with another Fly Speed up. Any of them missing or changed raises `RulesChanged`. There is no fallback: under C27 a loss of flight is not adjudicated. `flight.PROSE` only cites the sentences. C28 types Draconic Flight (`species_activation`: Fly Speed equal to Speed, 10 minutes, ends on Incapacitated or by choice, no hover).

* **R1 metric (Codex resolution).** For a gridded scene the one-square diagonal rule extends to adjacent heights, alike for route cost and range: a step moves at most one square sideways and 5 ft vertically and costs 5 ft. The distance between two creatures is the largest of the two sideways distances and the vertical one, each 5 ft when the spaces touch and the space between them plus 5 ft otherwise, with exact heights. Reach, Opportunity Attacks and cost all use it.
* **R2 space.** A creature's space is a cube: its footprint, `footprint × 5` ft high, from `z_ft` up.
* **R3 cost.** Climbing and descending in flight cost the same. A fall is not movement and costs none.
* **R4 surface terrain and creatures.**
  * A step that ends on the surface pays the surface's Difficult Terrain; deep water at the surface is refused (flying doesn't swim).
  * Another creature whose cube overlaps is passed as walking passes it (`movement._passable`, `_enter_cost`, `_can_end`): an ally passes freely; a non-ally's space is Difficult; an Incapacitated creature or a body passes; a creature two or more sizes apart passes (a 1-square token fixes no size, so it never counts as apart); an entry's through-footprint passes. No flight ends in another creature's space except a body's (F15).
* **R5 landing.** A move ends landed when its last point is on the true surface. A creature with a Fly Speed may end its turn aloft ("stay aloft until you land, fall, or die").
* **R6 hidden pit.** Flying over a hidden pit does nothing. Descending to its disguise surface finds no ground: the move ends aloft there, the pit is revealed, and nothing falls (F4).
* **R7 loss of flight (Codex resolution).** The fall is resolved **when the trigger occurs, including during another creature's turn**, after checking every flight and hover source that remains. It is `z_ft − surface_ft`, exact (Falling: 1d6 per 10 ft, at most 20d6, Prone unless it takes no damage).
  * Prone, Incapacitated or Fly Speed 0: it falls unless a remaining source lets it hover.
  * A source ends (Draconic Flight's 10 minutes, its retraction, or Incapacitated, which also ends Draconic Flight): it falls only if no Fly Speed remains from another source; with Incapacitated, only if what remains doesn't hover (F8).
* **R8 Dash.** Dash adds extra movement equal to the speed the mover chose for it (in the air, the Fly Speed).
* **R9 mixed speeds.** A walk and a flight in one turn are consecutive legs. The flight's budget is the Fly Speed plus any Dash extra, minus all movement already spent (`glossary.speed › switching`); it is never clipped to zero before the Dash is added (F17).
* **R10 Opportunity Attacks and interruptions.** Leaving a reach is measured with R1, so flying straight up out of a reach provokes (F2).
  * The flight stops at the interruption point, as a walking move's `stop` does today. The hit's effects then apply there.
  * A Prone or Incapacitated hit aloft brings the flier down from that point, unless what remains hovers (F14).
* **R11 forced movement.** A creature aloft that is pushed or pulled keeps its height. It spends no movement and needs no Fly Speed.
  * It stops before the first point its space can't take: a wall, an obstacle reaching that high, a ceiling, or a creature (F13).
  * Pushed over a pit, it doesn't fall; only a loss of flight (R7) brings it down.
  * A creature on the surface is moved by the walking rules as today, including a shove off a `Level` into a drop. The grapple lane owns pushes, and `step_facts.rise_ft` already reports the drop.

## 7. The RPG consumer (this candidate; not deployed)

`pipeline/rpg/flight.py`, reading the `FlightGeometry` Protocol. **Since #267 (local merge 13538755, hero lane phase 2, 31 Dec; not accepted):** `SpatialTurnService.flight_geometry` binds Duet's `mapper.flight.MapFlight`, and a Sojourner's flight is priced from Duet's typed `mapper.flight.flight_steps` through `flight.typed_steps` (an RPG adapter that keeps `Obstacle.blocks`, `wall_blocks` and the door size, with `movement._fits_on` for an opening) by `flight.flown`, which `movement.walk` calls for any intent with heights. The rest below is unchanged:

* parses `afterworlds.flight/1` step records and refuses any other version;
* `price(known, truth, flier, rules, dash_ft=)` returns a `FlightPlan`: `completed`, `stopped` (a hidden thing, at the last point the flier may end), `refused`, or `ask` (the GM clarification path). A refused or asked flight stages nothing and spends nothing;
* `FlightPlan.updates()` gives the staged updates; `FlightPlan.outcome()` is the player-safe record, whose `movement_spent_ft` is the meter, to be added at binding to the turn's spent movement exactly as a walk's is, so reload reads it from the record;
* `FlightPlan.interrupted(index, by)` stops a flight at an interruption point; `FlightPlan.continuation(revision=, triggers=)` gives a `FlightContinuation` (dump/load, `remaining`, `resumable`), intent only: on resume the mover's position is read again from the revision, and if it moved (pushed, fallen) the rest is void, then the rest is priced again;
* `flight_loss(z_ft=, surface_ft=, cause=, fly_after=, hover_after=, rules=, flight=flight_rules(lookup))` reads the R7 fall, under the typed rules, into the existing `FallRoll`, which `falls.fall_operation` rolls. Only the loss site reads `flight_rules`; walking and pricing never do;
* `gap_ft`, `leaves_reach_at` (R1, R10), `pushed` (R11), `ground_route_refusal` (§2), `canonical_path` and `choice_matters` (§4).

Fly Speed reaches the mover's profile, limited by conditions (Speed 0, Exhaustion, Prone): from the sheet's Speeds, from a standing Draconic Flight (equal to the Speed), and from a creature's stat block, with hover. Draconic Flight's start, 10-minute timer and ends are the hero lane's (`species_traits`).

In play (phase 2): a Sojourner with a Fly Speed on a bound map flies. Spoken ("I fly to E5", "I fly 10 feet up") flies straight to the named square at the named height above its surface, or up in place; a drawn route with heights flies as drawn; a drawn route with flight words and no heights climbs early or late, and asks (`FLIGHT_CHOICE`) when that changes the move. The flight rides the walking path: `planned`/`resolve` price it on the player map and the truth, Opportunity Attacks read its heights (`reactions.along`), a pause carries `MoveContinuation.z_ft` and resumes with `rest_z()`, and a hidden pit under a landing is revealed. A hero with no Fly Speed, or a map with no bound geometry, is still refused by name. A Turn that leaves the Sojourner aloft without flight falls straight down (R7, `SpatialTurnService.aloft_fall`, recorded as a move's fall), sharing any space involuntarily (`playing-the-game.md:1015`); a fall that can't be staged refuses the Turn. A GameMaster's `creature_move` still walks, and the prompt says so.

Tests: `tests/pipeline/rpg/test_flight_contract.py` loads [`fixtures/flight-v1.json`](fixtures/flight-v1.json), so these examples and the code can't drift apart; `test_flight_mapflight.py` checks the typed path against the wire plan; `tests/pipeline/orchestrator/test_flight_turn.py` covers the unbound refusals and `test_flight_play_turn.py` delivered and resumed Dragonborn Turns (pit, climb, Dash, Opportunity Attack pause and resume, Disengage, R7 fall).

*Still open after phase 2 (history; superseded below):* a fall from flight lost to damage is refused (the existing pairing rule), not fallen; R7 isn't read on sequence or resumed Turns, nor after a move in the same Turn (refused); turn-end Prone for a shared space isn't applied; spoken waypoints aren't flown through; an `ask` reaches the player as a refusal (no GM answer wired); creature and companion flight; Duet's sight gap (3D sight, §3).

**Current integration status (hero lane, phases 3–5, 31 Dec; local, uncommitted, not accepted).** R7 is now read on every delivered Turn, and ADR-015b 15b-50 is the single owner of when the fall lands: the Turn that narrates the hit.

* **Ordinary Turn.** A hit or a save on the Turn, a move first included, brings the flier down after the hit's damage, on the sheet it leaves.
* **A move's pause (the announce Turn).** The fall lands before "Keep going?" is asked.
* **A resumed move's later pause, or its final delivery.** The fall lands on that Turn. This covers a later grounding hit after a non-grounding hit the Sojourner kept going past.

The fall is the sequence's operation after its proposals, on the same ledger. Its die is drawn once. On a resumed delivery the die is committed before narration (`ActionResolutionService.land`), so a failed narration rolls back the Turn but keeps the die, and the retry serves it. The checkpoint, or the final delivery, applies and audits it once. After the fall, the rest of the flight lapses and nothing more is flown. Ends of Draconic Flight on Incapacitated come from any record (hit, save or rider) through `species_traits.ended_in`; the `creature_attacks.py` and `saves.py` flight refusals are gone. A dead flier falls at once (`aloft_until_land_fall_or_die`), with no die and no Prone. Live tests: `tests/pipeline/orchestrator/test_flight_live_turn.py`.

**Holds that remain (each refuses the Turn, keeping nothing):**

* **A fall that would ask a question at a pause or a resumed delivery:** the Sojourner's own fall die in player-rolls mode, a reroll offer, Slow Fall or Relentless Rage. The pause already asks one, and a second question at one pause has no delivery shape yet.
* **A shared landing that would owe the untyped Prone (below).**
* **A loss whose cause predates the Turn** (for example, Draconic Flight's 10 minutes running out between Turns). It falls first on the next Turn. If that Turn also changes Hit Points, it is refused by the existing #211 / ADR-015 Fork B1 pairing.
* **Unchanged from phase 2:** spoken waypoints; `ask` reaching the player as a refusal; creature and companion flight (and a creature's fall die, §8.5); Duet's sight gap (§3).

**M2 dependency: `play.combat › ending_in_occupied_space` (`playing-the-game.md:1015`; inventory milestone M2, disposition open).** The rule says that if you somehow end a turn in a space with another creature, you have the Prone condition, unless you are Tiny or larger than the other creature. C29 doesn't type it: its release has a bare `condition_effect` (Prone applies) with `applies_when: null`, and the trigger and both exceptions stay prose (`no_identified_structured_use`). Nothing reads it, so it needs a reviewed typed trigger and exceptions in a later recording; no data or oracle is invented here.

Only a fall from lost flight can put the Sojourner involuntarily in a living creature's space:

* a flight's own end there is refused (`OCCUPIED_END`, a body excepted);
* a walking fall needs a free footprint.

The fall's landing records `sharing` (`flight.fall_on`). The exact guard is `spatial_turn.shared_landing_owed`, called from both the ordinary Turn and the sequence paths. It holds the Turn only where the result would otherwise be silently wrong. The player reads only the generic movement refusal (`MOVE_REFUSED`, 15b-55) on the initial and resumed paths alike, since the creature there may be unseen; the precise reason (`SHARED_LANDING`) is logged. The guard needs all of:

* a living creature shares the landing space (a body doesn't count);
* the faller isn't dead and isn't Prone after the fall and the hit;
* the faller isn't Tiny;
* the faller isn't provably larger than that creature. A one-square token is Tiny, Small or Medium alike, so a Medium faller is never provably larger than one.

Where the faller ends Prone anyway (a damaging fall, or a Prone hit), nothing is owed and the Turn is delivered.

## 8. Blocked on Duet (M2 stays open)

1. The storage and updates in §1 and §2, the queries in §3, and the projection in §5.
2. *(Bound in phase 2, 31 Dec, to Duet's `MapFlight`; the spoken-flight refusal is lifted for a bound map. Kept for history:)* Binding `FlightGeometry` to the mapper in `SpatialTurnService`, with the flight outcome on the move record and the continuation on the sequence. Until then the spoken-flight refusal stands. **Proposed seam (hero lane, 30 Dec; not agreed with Duet): a `flight_geometry` attribute on `SpatialTurnService`.** Duet may choose another binding, and the orchestrator's one read moves with it. The orchestrator reads it with `flight.bound(...)`: a geometry whose `contract` is `afterworlds.flight/1` and which answers `position`, `surface_ft` and `flight_steps`. It passes the result to the adjudication pass as `map_flight`. While it is unbound, starting Draconic Flight on a map scene refuses before any spend. The same change that binds it must also lift the spoken-flight refusal in `spatial_turn.prepare`; otherwise Flight starts but can't move, and the spend is stranded again.
3. The DTO and UI in §4.
4. Airborne positions, which an in-play flight loss needs. *(Phase 2: tokens are aloft in play and R7 falls on a delivered Turn. Since phase 4 the refusals for a hit or a save that would end a standing Draconic Flight are gone: it ends through `species_traits.ended_in`. See §7's current status.)*
5. A creature's flying move (`creature_move` with heights), and a creature's fall (`creature_moves.NoDice` still refuses its die).
6. 3D sight and cover answers (§3).

**Known limits of this side, to close at binding:**

* **Fingerprint.** The flight rules' records (`glossary.flying`, `.fly_speed`, `.hover`) are cited in `flight.PROSE`, deliberately outside `movement.CITATIONS`, which the move capability's certification fingerprints. Their typed facts are read and checked at the loss site (`RulesChanged`), but they are not in the move capability's fingerprint until binding adds them, together with the final global bump at integration.
* **Draconic Flight (addressed by the hero lane, 30 Dec; proposed, not accepted).** `species_traits.refuse_on_map` refuses starting it on a map scene that binds no flight geometry, before any use or Bonus Action is spent. Off the map, or with a conforming geometry bound, it starts. Cloud's Jaunt refuses on any map scene: no mapper update teleports a token (`MoveToken` is adjacent steps only). That update is Duet's to add if wanted; its proposed interface and examples are in [`teleport-interface.md`](teleport-interface.md).
* **Interrupted between two shared spaces (addressed by the hero lane in `flight.py`, 30 Dec; the party lane's to keep).** `price` now records `FlightPlan.ends`, whether the flier may end at each point (truth occupants, a body excepted). `interrupted` backs down the flown prefix to the last such point, at that point's cost, as `price`'s own stop and `movement.resolve` do. A plan without the flags refuses with `ValueError`.

## 9. Joint acceptance (both sides together)

[`fixtures/flight-v1.json`](fixtures/flight-v1.json) is normative for the wire. Duet's queries must produce each case's `steps` from a map built to match it; the RPG's consumer must produce its `expect`. Wire changes are made in the examples on both sides before integration.

**What counts as acceptance.** The Owner's instruction (30 Dec), verbatim: "any acceptance must require live movement + geometry, not just geometry methods." The rest of this paragraph is the party lane's proposal for applying it; it is not an Owner decision. The fixture runs and the module tests (`test_flight_contract.py`, the typed-rule checks included) are diagnostics of each side's methods, not acceptance. Flight would be accepted only on live delivered Turns. Each one goes through the orchestrator with Duet's `FlightGeometry` bound in `SpatialTurnService`, the spoken-flight refusal lifted, and the move priced, staged and committed with the Turn's coordination: the meter, the continuation, and any fall from flight loss rolled by `falls.fall_operation` under `flight_rules(...)` read from the live index. Until that binding exists, no flight case here is accepted, whatever the module tests show. *(Phase 2, 31 Dec: the binding exists locally and delivered Turns fly; the acceptance set above has not been run as a set, so nothing is accepted yet.)*

| Case | What it proves |
|---|---|
| I1 | A straight ascent at one square, every segment with both elevations |
| I2 | Two creatures at different heights over one square |
| F1 | Take-off and climb; `move_token` with `z_ft` |
| F2 | Straight up out of reach provokes (R1, R10) |
| F3 | Over a known pit, then landing |
| F4 | A hidden pit under a landing: revealed, no fall (R6) |
| F5, F6 | A low ceiling is refused; unknown headroom is asked, not guessed |
| F7 | Over an obstacle's top, and into it |
| F8 | Flight loss with what remains: Prone, hover, Speed 0, a source ended with or without another (R7) |
| F9 | Dash in the air (R8) |
| F10, F17 | Walk then fly, including past the Speed with a Dash (R9) |
| F11 | Above an enemy; through it refused (R2) |
| F12 | Spoken and drawn paths agree (§4) |
| F13 | Pushed aloft: keeps its height over a pit; stops before a pillar (R11) |
| F14 | Hit aloft at the 3D exit; the flight stops there; Prone drops it 10 ft (R10, R7) |
| F15 | Passing creatures aloft as walking does (R4). RPG-only: its records are built by the test, and a multi-square creature's other squares are left out, so it is no map Duet must reproduce |
| F16 | An unseen creature beyond two allies' spaces: stops where it may end |
| F18 | Exact heights: a 3-ft dais, a 13-ft fall |
| F19 | A hidden beam: stopped, revealed, player told only "something unseen" |
| F20 | An unknown top asks the GameMaster |
| F21 | Over a wall's top, not through it |

**Proof of joint delivery (Codex review).** Not before both sides pass these together:

* the same turn by voice or text and by drawing, with the display on and off;
* through real mapper queries, delivery, pause and resume, rollback and reload;
* covering unseen tokens, pits, large footprints, climbing out of reach, loss of flight during another actor's turn, and a safe landing;
* a failed transaction changes neither position nor resources.

**End-to-end (after binding):**

1. A Dragonborn hero starts Draconic Flight.
2. The hero flies over a pit (spoken and drawn) and a goblin's Opportunity Attack is offered at the 3D exit.
3. The hero is knocked Prone aloft on the goblin's attack and falls at once, with its die on the sequence; the revision shows the landing.
4. A reload shows the same position.
