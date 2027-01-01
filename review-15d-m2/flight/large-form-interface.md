# Resizing a token on the map: the interface for Claude Duet (Large Form)

**Status:** a hero-lane handoff (#231 M2, CRD Issue 15d), dated 31 December 2026. It is proposed and has not been agreed with Duet. No Owner approval is claimed. It follows the split, metric, space and hidden-thing rules of [`duet-interface.md`](duet-interface.md) (`afterworlds.flight/1`); where this note is silent, that note governs. It sits beside [`teleport-interface.md`](teleport-interface.md), which takes the same approach. Nothing here is deployed, and this lane made no mapper edits.

## Why

* **The rule (`character-origins.md`:275, Goliath, Large Form; C29 typed).** From character level 5, as a Bonus Action, you can change your size to Large "if you're in a big enough space". This lasts 10 minutes or until you end it (no action). While it lasts you have Advantage on Strength checks and your Speed increases by 10 feet. It is usable once per Long Rest. The size, the Speed and the Advantage are the RPG's: `species_traits.size`, `speed_bonus_ft` and `check_advantage`.
* **The gap.** A Large creature's space is 2×2 squares (`play.combat › creature_size`), so its token's `footprint` is `2`. No mapper update changes an existing token's footprint. Today the only updates for an existing token are `move_token`, `set_elevation` and `set_hidden`. Before this change, a Large Form started on a map scene left a 1-square token that the RPG priced as Large. The witness is `test_m2_giant_ancestry_turns.py`: a 40-ft walk at 45 ft, footprint still 1.
* **What the RPG does until this exists (#231, the Cloud's Jaunt boundary):**
  * **Starting Large Form on any map scene is refused before anything is spent.** This happens in `species_traits.refuse_on_map` (`LARGE_ON_MAP`): no use, no Bonus Action, no sheet write. Off the map it starts as before.
  * **No move on a token of the wrong size.** `SpatialTurnService._priced` holds the Sojourner's own move with `WRONG_SIZE` when its priced size doesn't fit its token's footprint (`spatial_turn.fits_footprint`: 1 square holds Tiny to Medium, 2 Large, 3 Huge, 4 Gargantuan). The case is a sheet already Large from an off-map Large Form entering map play on a 1-square token, or the reverse. A walk (`movement.walk`) and a flight (`flight.flier`) refuse on that hold, and the view's movement allowance shows no reachable square (`movement.allowance`), so nothing moves. Forced movement by others (a push or a pull) is not checked against the hold. The text names only the player's own size. A correctly sized token (2×2 for a standing Large Form) moves normally.
  * Ending a standing Large Form is never refused, on or off the map. It is the way back to the token's size.

## Not the remove/place hack

Don't use `RemoveToken` followed by `PlaceToken` with a bigger footprint. That would create a new token. The coarse layer keys on `token_id` (`CoarsePlacement.token_id`, `Relation.subject`/`object`), and so do hidden state, the player projection and history. A removal drops those or leaves them orphaned. A resize must be one update that keeps the token's identity.

## 1. The update (asked of Duet)

```json
{"op": "resize_token", "token_id": "hero", "footprint": 2, "to": "B4", "sharing": []}
```

| Field | Meaning |
|---|---|
| `token_id` | The token resized. **Every other field of the `Token` is kept**: `ref`, `glyph`, `side`, `label`, `carries_light`, `hidden`, and `z_ft` once heights exist. |
| `footprint` | The new width in squares: 1 to 4. |
| `to` | The new top-left square. **The new space must contain at least one square of the old space.** A resize never moves the creature away from where it stood; growth chooses which way it spreads. |
| `sharing` | As in `MoveToken.sharing`: tokens the new space may share, as Sojourn judged (a dead creature's body). |

* **Mapper checks (geometry only, as `MoveToken` does).** Every square of the new space is on the map and gridded. None is solid, walled across inside the space, or a pit. The space is free of other tokens at the token's height (with vertical overlap once heights exist, R2: the cube is `footprint × 5` ft high), except for the tokens in `sharing`. If any check fails, the whole transaction is rejected.
* **Shrinking always fits.** A smaller space inside the old one is always free, so `resize_token` to `footprint: 1` with `to` on any square of the current space cannot fail on space.
* **No route and no movement.** A resize is not a move. No step is taken and no movement is spent. Nothing on a route triggers, so no Opportunity Attack is provoked by the change of size itself.
* **Coarse facts:** treat a resize exactly as `move_token` treats an end space today. The zone is the zone of the top-left square, unless Duet keys zones differently. The layer must never end in a state a walk to the same space couldn't produce.
* **Staging:** the RPG stages the resize with the Turn, in the Turn's order, as it stages `move_token` and `set_elevation`. **The transaction is atomic:** a failed transaction changes neither the token nor the sheet. The use, the Bonus Action, the standing effect and the resize commit together or not at all.

## 2. What the RPG asks the mapper for (queries, pure over one `Snapshot`)

| Query | Returns | Used for |
|---|---|---|
| `position(snap, token_id)` | As in the flight note | The current space |
| `space_facts(snap, token_id, footprint, to)` | `{"on_map", "solid", "walled", "pit", "occupants": [...]}` for the would-be space, over the snapshot given | "A big enough space": choosing `to` and deciding before any spend |

* `space_facts` over the **player projection** decides before anything is spent. Over the **truth** it decides at commit, as for flight (§5 there). The player is never told that a hidden thing caused the failure.
* The RPG picks `to`: the first anchor (in a fixed order) whose space is free in the projection, or the one the player draws. When the mapper can answer `space_facts`, it replaces the GameMaster's `space_for_size` statement. Until then, off the map, that statement still decides.

## 3. Restoring the size when Large Form ends (asked of Duet: the same update)

Large Form ends in three ways. Each restores footprint `1` with one `resize_token`, staged in the same Turn as the record that ends the effect:

| Ending | Where the RPG ends it today | Resize |
|---|---|---|
| Ended at will (no action) | `species_trait` `large_form`, step `end` | `resize_token` `footprint: 1`, `to` = the square of the old space the player names, else its top-left |
| 10 minutes elapsed | step `elapsed`, the GameMaster's attested seconds (`LifecycleAttestation`) | The same, in the Turn that attests the time |
| The effect is cleared by any other record that removes it (a rest's reset of the effect, a GameMaster correction) | the sheet's effect removal | The same, in that record's Turn |

* **R-LF1, never left big.** A Turn that ends Large Form on a map scene and cannot stage the restoring resize is refused whole. The effect is not ended while the token keeps the wrong size.
* **R-LF2, a shrink needs no free space** (§1). It cannot fail on occupancy, so an ending is never blocked by the map.
* **R-LF3, hidden tokens.** A hidden token's resize projects nothing new, as `move_token` behaves for a hidden token. If the token is projected, the party sees the size change.
* **R-LF4, a sheet that enters map play already Large** (Large Form taken off the map) must be resized to `footprint: 2` by the first map Turn that places or moves it. Until that resize can be staged, the RPG keeps holding its moves (`WRONG_SIZE`). It may end Large Form at any time.

## 4. Binding (lifting the refusal)

* The RPG lifts `LARGE_ON_MAP` only when the map scene binds a conforming resize capability: `resize_token` plus `space_facts`, checked as `flight.bound` checks flight. This is a capability check on a real seam, never a hard-coded flag. The same change that binds the capability stages the grow on start and the restore on every ending in §3, then lifts the refusal. Until then, the refusal and the `WRONG_SIZE` hold both stand.
* `WRONG_SIZE` stays after binding as a guard against any token whose footprint and sheet size disagree.

## 5. Joint acceptance examples

| # | Case | Expected |
|---|---|---|
| L1 | A Goliath at B5 (1 square) starts Large Form; B4–C5 is free | One `resize_token` (`footprint: 2`, `to: B4`) staged with the use and the Bonus Action; the token keeps its id and coarse facts |
| L2 | Every 2×2 anchor that contains B5 is blocked (a wall, the barrels, a creature it sees) | Refused before any spend |
| L3 | The only free anchor holds an unseen creature in the truth | Refused at commit; nothing is spent, nothing moves, the player is told only that "something unseen is there" |
| L4 | Large, the Goliath walks 40 ft (B5→B1→F1) | Priced at 45 ft on the 2×2 token; staged |
| L5 | Ended at will on the map | One `resize_token` (`footprint: 1`) in the same record; walk Speed back to 35 |
| L6 | 10 minutes attested on the map | As L5, in the attesting Turn |
| L7 | A sheet already Large enters a map scene on a 1-square token | Moves held with `WRONG_SIZE` until resized (R-LF4) or ended |
| L8 | The transaction fails at commit | Neither the token nor the use changes |

Today's RPG-side tests for the boundary: `tests/pipeline/rpg/test_m2_species_map.py` (start refused on a map before any spend, off the map starts, ending allowed) and `tests/pipeline/orchestrator/test_m2_giant_ancestry_turns.py::test_a_goliath_moves_on_the_map_only_at_its_token_s_size` (delivered walks: a Medium Goliath walks, falls short at 35 ft, a Large Goliath on 1 square is held, a Medium one on 2×2 is held, and a Large one on a test-built 2×2 token walks 45 ft).
