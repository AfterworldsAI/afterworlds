# Hazards on the map: the interface for Claude Duet (Caltrops, Ball Bearings, Oil)

**Status:** a gear-lane handoff (#231 M2 gear, CRD Issue 15d), dated 30 December 2026. It is proposed, not agreed with Duet, and no Owner approval is claimed. It follows the split, metric and hidden-thing rules of [`duet-interface.md`](duet-interface.md) (`afterworlds.flight/1`) and sits beside [`sight-interface.md`](sight-interface.md) and [`teleport-interface.md`](teleport-interface.md). Where this note is silent, those govern. Nothing here is deployed, and this lane made no mapper edits.

## Why

* **The rules (SRD 5.2.1 `equipment.md`; the C28 candidate types them).**
  * Ball Bearings (:1308) and Caltrops (:1352), `area_hazard`: a Utilize action spreads them over a 10-ft (Ball Bearings, level ground) or 5-ft square within 10 or 5 ft of the user. A creature that enters the area **for the first time on a turn** saves (Dex DC 10 / DC 15): Prone, or 1 Piercing and Speed 0 until the start of its next turn. Recovering takes 10 minutes.
  * Oil, *Dousing a Space* (:1566), `burning_area`: a Utilize action pours a flask over a 5-ft square of level ground within 5 ft. If lit, it burns to the end of the turn 2 rounds after it was lit and deals 5 Fire to a creature that **enters it or ends its turn there**, once per turn.
* **Owner decision B (30 Dec):** mapper changes are Duet's; no second geometry store. So where an area lies, who is in it and who steps into it are the map's to answer, not the RPG's to take from a stated square.

## What the RPG does today (`pipeline/rpg/hazards.py`, operation `hazard`)

* **On a map scene: refused before any spend** (`hazards.refuse_on_map`, called beside `species_traits.refuse_on_map`; tested through the orchestrator). No square is ever accepted from the GameMaster.
* **Off the map** (no scene): the GameMaster states the fiction, as for light off the map (sight S3): the area's distance from the placer (checked against the typed reach), level ground where typed, that the Oil is lit, and that a named creature entered the area or ended its turn in lit Oil.
* **RPG state, no geometry:**
  * The placed instance is an `ActiveEffect` `hazard:<id>` on the placer's sheet: source item, item id (Caltrops and Ball Bearings stay owned, marked placed; Oil is spent), placer.
  * Lit Oil carries a turn-edge end (`end` of the turn of whoever was active when lit) and the rounds left; `hazards.burn_on` carries it across one end edge per round.
  * "First time on a turn" / "once per turn" is the entering creature's once-per-turn coordination use `hazard:<id>` on **any** creature's turn (`coordination.ANY_TURN_PREFIXES`).
  * Caltrops' Speed 0 is `hazard_speed:<subject>`, ended by the existing turn-edge expiry at the start of that creature's next turn; read by both movers (`spatial_turn.price_character`, `creature_moves.price_creature`) and Dodge.
* **Entry consequences** are rules (save, damage through `take_damage`, Prone, Speed 0) and stay the RPG's after binding.

## 1. Storage asked of Duet (Duet owns the shape)

| Thing | Meaning |
|---|---|
| Hazard area | A placed area: `hazard_id` (the RPG's instance id, so both sides name it alike), its squares (5 or 10 ft, from the typed `square_ft`), `kind` (`area_hazard` / `burning_area`), lit or not, revealed to the party or not. The RPG supplies the size and kind from the typed facts; Duet stores and draws it. |
| Level ground | Whether a square is level ground (Ball Bearings and Oil need it). Unknown is reported as unknown, not as level. |

## 2. Updates (extend `SpatialUpdate`)

```json
{"op": "place_hazard", "hazard_id": "hazard:…", "anchor": "H9", "size_ft": 5, "kind": "area_hazard"}
{"op": "set_hazard", "hazard_id": "hazard:…", "lit": true}
{"op": "remove_hazard", "hazard_id": "hazard:…"}
```

* Staged by the RPG with the Turn, exactly as `MoveToken`. A failed transaction changes neither the map nor the sheet (the item spend, the instance and the action roll back together).
* `place_hazard`'s anchor comes from the drawn or spoken intent through the mapper's own resolution, never a free GameMaster square. The RPG refuses it unless the map says the area lies within the typed reach of the placer's position (R1 metric) and, where typed, on level ground.
* `remove_hazard` on recovery or burn-out.

## 3. Queries (pure, over one `Snapshot`, truth or projection)

| Query | Returns | RPG use |
|---|---|---|
| `hazard_entries(snap, path, footprint)` | Per step, the hazard ids whose area the mover's space **enters** on that step (not already inside) | Each id triggers once per turn (the coordination use); the save happens at that step, so a failed Caltrops save stops the move there (Speed 0) |
| `hazards_at(snap, token_id)` | The hazard ids the token's space is in now | Lit Oil at a turn's end edge ("ends its turn there") |
| `hazard_area_ok(snap, anchor, size_ft, placer_token)` | `{"within_ft", "level": true \| false \| "unknown"}` | Placement legality before the spend |

* Forced movement (shove, pull) uses `hazard_entries` along the forced path; the creature's own turn or not, the once-per-turn use applies.
* Hidden: an unrevealed hazard area is absent from the projection; a preview never fails or warns because of it. In the truth walk it triggers and is then revealed (the flight note's §5 rule).

## 4. Binding

The RPG lifts `hazards.refuse_on_map` only where the scene binds a conforming capability (the §3 queries plus §1 storage), checked like `flight.bound`; until then every hazard operation on a map scene is refused by name. The off-the-map statements (`distance_ft`, `level_ground`, `enter`, `end_turn`) are then refused on a map scene: the map answers them.

## 5. Joint acceptance (live delivered Turns, per the Owner's instruction of 30 Dec)

| # | Case | Expected |
|---|---|---|
| H1 | Hero spreads Caltrops 5 ft away (drawn) | Utilize action spent, area stored on the revision; 10 ft away refused before the spend |
| H2 | A wolf's move enters the Caltrops | DC 15 Dex save at that step; on a failure 1 Piercing and the move stops there (Speed 0), to the start of its next turn |
| H3 | It leaves and re-enters on the same turn | No second save |
| H4 | Ball Bearings on a stair / unknown floor | Refused / asked, never assumed level |
| H5 | Oil poured and lit; a creature walks in, then ends its turn there | 5 Fire once that turn, not twice |
| H6 | Lit Oil two rounds later | Gone at the end of the lighter's turn two rounds on; `remove_hazard` staged |
| H7 | An unseen hazard under a drawn route | Preview silent; truth triggers and reveals |
| H8 | Recover after 10 attested minutes | `remove_hazard`; refused in combat |

## Related limit to close at binding

* A thrown item's `distance_ft` (Acid, Holy Water, Alchemist's Fire, Oil, Net; `thrown_item`) is still the GameMaster's statement on a map scene too. Binding should answer it from the map (`placement.feet` / the R1 metric) and refuse a stated distance the map contradicts, as sight S1 proposes for light.
* Caltrops' Speed 0 off the map is enforced only by the GameMaster (the scene shows `speed_zero_until_its_next_turn`): both movers price map moves only.
* Placed Caltrops or Ball Bearings and unlit Oil persist as RPG state with no geometry. If a story gains a map while they are placed, every hazard operation (recovery too) is refused there until binding. Whether to clear them then is an Owner call.

## Not in this note

* **Thrown Oil's coating** needs no geometry: it is executed (`thrown.py`, the fire hook in `damage.take_damage`).
* **Destroying a Net** is an object-damage question, not geometry; see the gear progress notes.
