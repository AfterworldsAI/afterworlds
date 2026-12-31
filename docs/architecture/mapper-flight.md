# Heights and flight on the map (#211)

**Status: Proposed, with the Owner's calls of 30 December 2026 taken up as marked.** This is the
mapper's half of flight. The rules half (what flying costs, who may fly, falls and Opportunity
Attacks) comes in its own change once CRD Issue 15d's flight work is on `main`; see "What the rules
side has to match" below. Nobody starts a flight in RPG Mode until then.

## What the map now holds

Every height is exact feet, measured from the floor of the place (0). Nothing is rounded to squares.

- **Creatures.** A creature's space is a cube on its footprint: 5 ft high for each square across. One
  that stands on its square's surface stores no height, as before. One in the air, or on the floor
  beneath a balcony, stores how high its bottom is.
- **Ceilings.** A room holds how high its ceiling is, or that it is open to the sky. Outdoors is open
  sky. An indoor room nobody has given a ceiling is *unknown*, never open.
- **Doorways** have a width and a height (the Owner: "Doors/doorways should have height and width").
  One the story doesn't size is **5 ft wide and 7 ft high** (the Owner's pick). A door is drawn across
  as many squares as its width rounds to, at least one.
- **Undersides.** A balcony, bridge, beam or hanging thing has an underside as well as a top, so
  creatures go beneath it and over it. A ledge, dais or stage is solid from the floor.
- **Tops** of walls and of things, where the story gives them.

A snapshot with none of these reads, and hashes, exactly as it did before.

## Where heights come from

1. **The story.** The Extractor reports what the prose says: a ceiling, a door's size, a balcony's
   underside, a beam, a creature in the air, and who rises, sinks, lands or falls. A later statement
   replaces an earlier one.
2. **The Planner**, for what a beat brings in for the first time: an optional `heights` list on its
   plan, by the name the Writer will use. It fills only what is still unknown and never overrides
   the story. The Writer reads the plan, so the prose and the map agree. An entry that can't be read
   is dropped; it never fails the Turn.
3. **The GameMaster's answer.** A question the map can't settle comes back as a named missing fact
   (`Missing`: a ceiling, an underside, a top, a wall's top). `heights.answered` turns the answer into
   the update that saves it, for the whole of a wall, so it is asked once.

Unknown stays unknown until one of these gives it. The map never guesses a height.

## Going over, under and through

- **Two creatures share a square** when their spaces don't overlap up and down. Touching is fine.
- **Walking** goes to the surface nearest the last, so a walker passes beneath a balcony. Climbing onto
  it is chosen: with the map's "On top of" choice, or by saying so ("I climb onto the gallery"). RPG
  Mode prices the climb by the existing rule. A climb goes up or down beside it, never through it: from
  the middle of the space beneath, a walker first comes out from under it.
- **Standing** takes the whole height of a body above the surface: a balcony overhead, a beam, and above
  the floor the ceiling. Everyone placed on the map is given a square, and a side of what is raised
  there, with that space. A walk goes beneath a balcony with no room on top of it, and is refused where
  neither has it. A creature wider than a square stands on the highest surface under any of its squares.
- **A low wall** whose top is known is walked over by someone above it on both sides (a bridge), straight
  or at its corner. A wall of unknown height stops a walk.
- **Above a doorway** is wall: someone on a balcony at that height doesn't walk through it, open door or
  not, unless the opening reaches up to them. Whoever is on its threshold passes, however tall: squeezing
  is the rules'.
- **A bridge across a pit** is walked like any floor. It is stepped onto from no more than 5 ft above or
  below, or when chosen; otherwise a walker meets the pit beneath it, to jump (RPG Mode) or to say how
  they cross it (Branching Mode). A long jump lands no more than 5 ft above or below where it
  starts. Something solid down to the pit's floor leaves no pit there.
- **Flying** steps rise or sink at most 5 ft for each square, or straight up and down. Each step is
  checked at its height against walls, corners, things, ceilings and doorways.
- **Distance** between two creatures is between their spaces: the larger of the grid distance and the
  height between them (0 where they overlap up and down, 5 ft where one is just above the other, the
  space between plus 5 ft otherwise). On level ground it is the grid distance, unchanged. Reach is
  measured with it (the Owner: "Reach should apply in 3 dimensions"): so are range claims, Opportunity
  Attacks, a Ready's reach, and auras.
- **Sight and cover** follow lines from the viewer's eyes to four heights on the target. What a wall, a
  ledge or a thing of known height stops of the four gives none, half, three-quarters or full, in place
  of the thing's stated cover. With no heights on the map, sight is computed exactly as before, and a wall
  told to be very high hides exactly what one of unknown height does. A balcony or bridge
  whose underside nobody gave hides no one past it, as on a flat map; the line of sight names that
  underside as unknown.
- **A height told later** never leaves someone inside what it changes. Whoever a thing, a level or a pit
  would cut through goes to the nearest place they fit; where there is none the change is refused and
  noted. A ceiling lower than a ledge or a creature in the air already there is refused, and so is a ledge
  above a known ceiling. What one Turn tells is taken together: a ceiling refused because of a creature
  that lands or leaves in the same Turn is tried again after it.
- **Landing** over someone brings a creature down on the nearest free square beside them.

## What the player is shown

Heights reach the player view only for what the party sees or has explored. A hidden pit, creature or
beam is in no preview, badge, warning, refusal or text. A creature standing over a hidden pit reads as
standing, prose that lands someone there leaves them standing on what looks like floor, and a creature
down inside one isn't shown at all. The view shows every seen creature over a square side by side, a height tag on each one in the
air, dashed outlines for what has space beneath it, wide doors at their width, and the known heights in
words.

## Each mode

- **RPG Mode** plays balconies, reach up and down, sight and cover now. It offers no flying controls, and
  a drawn route that leaves a surface is refused before the Turn ("moving through the air isn't on the
  map yet"). `flight_geometry` is deliberately not bound on `SpatialTurnService`: that is the switch the
  rules side checks for.
- **Branching Mode** can draw flights today: the engine judges them, without dice (ADR-015 Decisions 13
  and 14). The view offers the height controls; the pre-check refuses only what the map knows to be in
  the way; every pass is told that whether the Sojourner can fly the line, from what the story has
  established of them, is the story's to judge. The move goes as far as the prose lets it, and the prose
  brings them down.

## What the rules side has to match

The queries answer the `afterworlds.flight/1` shape of the 30 December handoff (`position`, `surface_ft`,
`flight_steps`) and its examples, copied to `tests/mapper/fixtures/flight-v1.json`. `mapper.flight.MapFlight`
is the object to bind. It adds to that shape and changes nothing in it:

| Where | What | Why |
|---|---|---|
| `obstacle.bottom_ft` | A thing's underside | A flier passes under a beam; without it every beam reaches the floor |
| `door` on a step | The doorway passed: `feature_id`, `width_ft`, `height_ft` | Whether a creature squeezes through is the rules' to say |
| `missing` on a step | The facts the step turned on and the map lacks | So the question names the thing, and the answer can be saved |
| `surface_ft` | The highest surface *at or below* the point | Under a balcony, the floor is the surface, not the balcony |
| `move_token.judged`, `set_elevation.judged` | A move the story already judged | Unknown heights don't refuse it. The rules side never sets it |

Also to match:

- A line crossed while climbing needs both ends' heights clear of it: a wall 10 ft high is crossed from
  10 ft, not from 5 ft up to 10 ft.
- Whoever walks into something of unknown height is blocked by it whatever its height is, so nothing is
  asked. Only a creature above floor level raises the question.
- A thing's top is not a place to stand: landing on a table is not offered. Raised *levels* are.
- The record checks the steps on foot of a move with heights that isn't `judged`: walls, corners, things
  and the height to stand. Mark a move `judged` only when its walk was already checked on what the mover
  knew, so that something unseen doesn't fail the Turn.
- A walk with no heights is refused for a creature in the air (`AIRBORNE`), as the handoff asks. A
  Branching line drawn without heights keeps the height the Sojourner is at.

### Opportunity Attacks, up and down

Distance is ready; who provokes is the rules side's. From this repository's SRD 5.2.1 text
(`docs/sources/community/dnd-5e-srd-markdown/`):

| Case | Provokes? | Source |
|---|---|---|
| Flies out of reach, up or across, by its action, Bonus Action, Reaction or a Speed | Yes | `rules-glossary.md:1121` |
| Hovers, then flies out of reach | Yes. Hover gives no exemption | `rules-glossary.md:897`, `:1121` |
| Took Disengage | No | `rules-glossary.md:750` |
| Teleports | No | `rules-glossary.md:1459` |
| Falls, or is pushed or carried | No | `playing-the-game.md:1096` |
| Has Flyby | No | `animals.md:1638`, `:2955`, `:3631`, `:4800`, `:5233`; `monsters-A-Z.md:6587`, `:9365` |
| Roc's Swoop, up to half its Fly Speed | No | `monsters-A-Z.md:14314` |
| Moves itself with Levitate "as part of your move" | Yes (inferred: it is its own movement) | `spells.md:3496` |
| Is moved by someone else's Levitate | No (inferred: it isn't its own movement) | `spells.md:3496`, `playing-the-game.md:1096` |

**Left open, not decided here:** whether a creature that can hover falls when it is Paralyzed, Unconscious
or killed. The Owner's call of 1 December 2026 leaves it to the GameMaster; the handoff decides it by rule.
The map takes either: it only records where the creature ends.

## Known limits

- A creature's body is a cube, so a Medium creature is 5 ft high for passing and 10 ft for a Large one.
- A Ready's door is reached on the grid, without height.
- What a burst or a fall-sharing trait *might* reach is still gathered on the grid, which only ever takes
  in more than the true distance does; the exact check follows it.
