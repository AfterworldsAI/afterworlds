# Teleport on the map: the interface for Claude Duet (Cloud's Jaunt)

**Status:** a hero-lane handoff (#231 M2, CRD Issue 15d), dated 30 December 2026. It is proposed, not agreed with Duet, and no Owner approval is claimed. It follows the split, metric and hidden-thing rules of [`duet-interface.md`](duet-interface.md) (`afterworlds.flight/1`). Where this note is silent, that one governs. Nothing here is deployed, and this lane made no mapper edits.

## Why

* **The rule (C28 `ancestry_benefit`, `clouds_jaunt`).** "As a Bonus Action, you magically teleport up to 30 feet to an unoccupied space you can see." The benefit is typed as `kind: teleport`, `cost: bonus_action`, `distance_ft: 30`. Its uses are Giant Ancestry's: Proficiency Bonus uses, regained on a Long Rest.
* **The gap.** `MoveToken` takes adjacent steps only: "each step adjacent, nothing solid entered, end square free". No update moves a token without a route. So today the RPG refuses Cloud's Jaunt on every map scene, before any spend: `species_traits.refuse_on_map`, `JAUNT_ON_MAP`. Off the map it works now, with the GameMaster's `jaunt_destination` and `jaunt_out_of_reach` statements.

## Not the remove/place hack

`RemoveToken` followed by `PlaceToken` would make a new token. The coarse layer keys on `token_id` (`CoarsePlacement.token_id`, `Relation.subject`/`object`), as do hidden state, the player projection and history. A removal drops or orphans those. **Don't use it.** A teleport is one update that keeps the token's identity.

## 1. The update (asked of Duet)

```json
{"op": "teleport_token", "token_id": "hero", "to": "K7", "z_ft": null, "sharing": []}
```

| Field | Meaning |
|---|---|
| `token_id` | The token moved. **Every other field of the `Token` is kept**: `ref`, `glyph`, `side`, `label`, `footprint`, `carries_light`, `hidden`. |
| `to` | The new top-left square. |
| `z_ft` | The bottom of its space after the teleport, absolute (§1 of the flight note); `null` means on the surface of `to`. It is absent until the flight storage exists; then only `null` is accepted. |
| `sharing` | As `MoveToken.sharing`: tokens the end space may share, as Sojourn judged (a dead creature's body). |

* **No route.** No square between the start and `to` is entered, so nothing in between is a step, a wall crossing, a corner or a pit.
* **Mapper checks (geometry only, as `MoveToken` does):** `to` is on the map and gridded, the footprint enters nothing solid, and the footprint is free at the landing height (with vertical overlap once heights exist), allowing for `sharing`. A failed check rejects the whole transaction.
* **Coarse facts:** treat them exactly as `move_token` treats them today. A teleport must never leave the layer in a state a walk to the same square couldn't.
* **Staging:** the RPG stages it with the Turn, in the Turn's order, like `move_token` and `set_elevation`. **Atomic:** a failed transaction changes neither the position nor the resources. The use, the Bonus Action, any grapple it ends and the token move commit together or not at all.

## 2. What the RPG asks the mapper for (queries, pure over one `Snapshot`)

| Query | Returns | Used for |
|---|---|---|
| `position(snap, token_id)` | As in the flight note: `{"square", "z_ft", "surface_ft"}` | Start and destination for the 3D distance |
| `destination_facts(snap, token_id, to, z_ft)` | `{"on_map", "solid", "occupants": [...], "visible_from_token": true \| false \| "unknown"}` | "Unoccupied" and "you can see" |

* **Visibility belongs to the mapper.** Over the player projection, `visible_from_token` answers whether the teleporting creature sees the destination space, light and sight lines included. `"unknown"` is a question, not a refusal; the GameMaster settles it, as in flight §3.
* **The RPG measures the 30 feet itself** with R1, the flight note's 3D metric, between the start and the destination. It never asks the mapper to judge range.

## 3. Rules on the RPG side (#231)

* **T1, before any spend.** The RPG checks the destination over the player projection: on the map, not solid, no seen occupant (unless in `sharing`), seen by the jaunting creature, and within 30 feet by R1. It refuses otherwise. It also refuses with no Bonus Action or no Giant Ancestry use left, as off the map today.
* **T2, no Opportunity Attack.** Teleporting leaves a reach without moving through it, so nothing provokes (no `leaves_reach_at`). Nothing on a route triggers either: no reactions, no movement spent, Speed untouched. A Grappled creature (Speed 0) can still teleport.
* **T3, hidden things.** The truth is checked after the projection, as for flight (§5 there). The player is never told a hidden thing caused a preview failure.
  * **Proposed reading, needing Owner confirmation:** a destination that is free in the projection but occupied in the truth by an unseen creature fails at commit. The jaunt's use and Bonus Action are spent, the character stays where it was, and the occupant is revealed ("something unseen is there"). Nothing else moves.
* **T4, landing.** Where `z_ft` is above the destination's surface, the creature is aloft. Unless it can fly or hover there, R7 applies: it falls at once, `z_ft − surface_ft`, and the fall is rolled in the same Turn. A teleport never moves a token sideways after it lands.
* **T5, grapples (SRD Grappled: the grapple ends when "the distance between the Grappled target and the grappler exceeds the grapple's range").** After the teleport, the RPG measures each grapple the creature is in with R1 against its range (`grapple_moves._range_ft`). Each one now beyond range ends as a `clear_condition` in the same record. Off the map, the GameMaster states which ones end today (`jaunt_out_of_reach`). On the map, the measurement replaces that statement. The mapper does nothing about grapples.
* **T6, hidden or projected tokens.** If the jaunting token is hidden, the update projects nothing new, as `move_token` behaves for a hidden token. If the destination is outside what the party sees, the projection shows the token leaving, not where it went.
* **T7, recharge.** Uses are Giant Ancestry's counter on the sheet: Proficiency Bonus uses, regained on a Long Rest. The mapper has no part in it.

## 4. Binding (lifting the refusal)

* The RPG lifts `JAUNT_ON_MAP` only when the map scene binds a conforming teleport capability: `teleport_token` plus the queries in §2, checked like `flight.bound`. This is a capability check on a real seam, never a hard-coded flag. The same change binds both and lifts the refusal; until then the refusal stands.

## 5. Joint acceptance examples

| # | Case | Expected |
|---|---|---|
| J1 | Hero at H8 jaunts to K7 (15 ft), free and seen | One `teleport_token`; the token keeps its id and coarse facts; one use and the Bonus Action spent; no Opportunity Attack from the goblin adjacent at H9 |
| J2 | `to` is 35 ft away by R1 | Refused before any spend |
| J3 | `to` is behind a wall the hero can't see past | Refused before any spend (not "you can see") |
| J4 | `to` is held by a seen creature | Refused before any spend |
| J5 | `to` is held by an unseen creature | T3 (pending Owner confirmation) |
| J6 | Grappled by a wolf (reach 5) and jaunts 20 ft away | The Grappled condition is cleared in the same record |
| J7 | Jaunts within 5 ft of the wolf that grapples it | The grapple stays |
| J8 | Jaunts onto a ledge's surface | Lands; no fall |
| J9 | The transaction fails at commit | Neither the position nor the use changes |
