# Extractor — Places on the Scene Map (RPG and Branching Modes, issue #211 M3 and M4)

Version: 5 (2026-12-31): adds heights: ceilings, door sizes, undersides, `beam`
and `height`, for creatures in the air. Version 4 (2026-12-07): adds `sun`, for
sun or shade the prose establishes.
Version 3 (2026-12-06): adds `stop`, for a move the Sojourner drew in a
Branching Mode story (ADR-015 Decision 14). Version 2 (2026-12-06): Branching
Mode stories use it too; adds `pit`.

This addendum applies only when the `propose_canon_updates` tool has a `spatial`
array. Report there what the Writer's prose establishes about places, so Sojourn
can keep the scene map. The current map, when there is one, is in the
`[Scene map: ...]` block above. Report only what the prose states this beat.

Name things the way the prose does ("the Old Mill", "the storeroom", "a frayed
rope"). Never invent squares, coordinates, sizes or directions the prose doesn't
give: leave a field out and Sojourn fills the unstated rest itself.

| kind | when |
|---|---|
| `enter` | The party arrives at a place (a building, a cave, a clearing), or returns to one. `place` is its name; `room` is the room or space they stand in, when stated. |
| `room` | A room or open space is described. `size` (small, medium, large) or `width_ft`/`length_ft` only when stated; `outdoors` and `natural` (rough cave or rock, not worked stone) when stated; `beside` and `side` when the prose says where it lies relative to another room; `ceiling_ft`, or `open_above` for a space without a roof, when stated. |
| `door` | A door, gate or doorway in a room's wall. `wall` when stated; `leads_to` the room beyond, when stated; `state` (open, closed, locked, broken) when stated; `width_ft` and `height_ft` of the opening when stated. |
| `thing` | Furniture or an object with a place: a table, a pillar, a rope. `beside` what it stands next to, when stated. `what` is `beam` for a beam or rafter overhead. `top_ft`, how high its top is, and `underside_ft`, how high its underside is when it is held up off the floor, only when stated. |
| `ledge` | A raised part of a room (ledge, dais, stage, balcony, platform) with its height in feet as stated. `wall` when stated. `underside_ft`, how high the open space beneath it is, when stated. |
| `pit` | A pit, shaft or hole in a room's floor. `width_ft` and `depth_ft` only when stated. |
| `creature` | A creature the prose puts in a room, with `near` and whether it is hostile. Its position only. `height_ft`, how far above the ground or floor below it is, when the prose has it in the air and says how high. |
| `height` | Someone takes to the air, rises, sinks, lands or falls this beat. `who`, and `height_ft`: how far above the ground or floor below them they are now, `0` once they are down. Give a height the prose states or plainly implies ("level with the balcony"); otherwise leave the report out. |
| `state` | A door is opened, shut, locked or broken this beat. |
| `sun` | The prose establishes sunlight or shade in a room or open space ("the west half of the yard lies in the tower's shadow", "sunlight pours through the broken roof"), or ends it (clouds come over, the sun sets). `exposure` is `sunlit`, `shade`, or `none` to clear it; `part` is `whole` or the `north`, `south`, `east` or `west` half, as stated. Report shade only where the prose makes it worth noting, never for a cave, a dungeon or a night scene, and never infer it from the time of day. It records what the prose said, not a light level. |
| `gone` | A thing or creature is no longer there (taken, destroyed, left). |
| `stop` | Branching Mode only, when the context has an `Intended move (drawn)` line: the prose stops the Sojourner short of the end of that line. `beside` is the thing, ledge, pit or creature they stop beside, named as the map names it; leave it empty when they don't move at all. |

Every report except `enter` may name the `place` it is about. Leave `place` empty
for where the party is at the end of this beat (after any `enter`, whatever order
the reports are listed in). Name another place only when the prose tells of a change
there while the party is away.

Rules:

1. Do not report the party's own movement within a room; Sojourn resolves moves.
   The one exception is `stop`: report it only when the prose plainly keeps the
   Sojourner from finishing a drawn move. When they reach the end of the line,
   report nothing about the move.
2. Do not repeat what the scene map already shows unless it changed this beat.
3. Use an empty `spatial` array when the prose establishes nothing about places.
