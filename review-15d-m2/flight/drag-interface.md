# Dragging a grappled creature on the map: the interface for Claude Duet

**Status:** an integration-lane handoff (#231 M2, CRD Issue 15d), dated 30 December 2026. It is proposed, not agreed with Duet, and no Owner approval is claimed. It follows the split, metric and hidden-thing rules of [`duet-interface.md`](duet-interface.md) (`afterworlds.flight/1`). Where this note is silent, that one governs. Nothing here is deployed.

**Ownership.** The Owner reserved mapper edits for Claude Duet, including `frontend/src/MapView.tsx` and `MapView.test.tsx`. A drag select that this lane briefly added to MapView has been reverted exactly; those two files match the branch head again. The drag **control** is Duet's to build. The RPG keeps the request field and the rules.

## 1. What exists (RPG side, kept)

| Piece | Where | Meaning |
|---|---|---|
| `MovePathDTO.drag: str \| None` (1–64 chars) | `api/dto.py`; in the regenerated `frontend/src/api/schema.ts` | The Sojourner's drawn route may name the **token id** of a creature their character drags along it. Absent or null: nothing dragged. |
| `drawn_route(...)` passes it through | `api/scene.py` → `spatial_turn.DrawnRoute.drag` | No interpretation in the API layer. |
| `CreatureMoveSelection.drag` (`{kind, subject_id}`) | `models/rpg.py`; caller schema; prompt v56 | The GameMaster's drag for a creature or companion it runs. It never stands for the Sojourner. |
| Eligibility and pricing | `grapple_moves.dragging`, `grapple_moves.drag_surcharge` | The rules (below). |
| Walk and staging | `movement.resolve` (`MoverProfile.dragging`, `drag_extra_per_ft`, `_drag_refused`) | Geometry checks and the dragged token's `MoveToken`. |

A drag is never inferred from the player's words. Only the drawn route's explicit `drag` field asks for one.

## 2. Validated eligibility (server, before anything moves)

The checks run at the route pre-check (`SpatialTurnService.check`) and **again** when the Turn plans the move (`_hero_drags`). The client's own view of eligibility is never trusted.

1. **Visible token.** The id must name a token in the **player projection** (`player_snapshot`) whose ref is a character or creature. Otherwise it is refused with `DRAG_WHOM` ("the drag names no creature you can see on this map"). An unseen token and a nonexistent one get the same answer, so nothing hidden is told apart.
2. **Grappled by the mover.** The held subject must carry `grappled` with the mover as its referent, or the move is refused (`INVALID_SELECTION`, "the mover drags only a creature it grapples").
3. **On the map.** Both tokens must have a square.
4. **One square each.** A drag by or of a creature filling more than one square is refused (UNSUPPORTED, `shortcut:` in code).
5. **Beside the mover.** The tokens must be at Chebyshev distance 1 or less. A grapple held from beyond 5 feet is not dragged here (UNSUPPORTED, `shortcut:`).

Refusal text reaches the player as `DRAG_REFUSED: <detail>`, which is player-safe by construction. Leaving a grapple's range **without** a drag is refused separately, naming the choice.

## 3. Stale routes

* The drawn route's `view_hash` is checked first, in `_drawn_intent`. The drag is priced only after the view's own check passes. A route drawn on an older revision is refused as stale before any drag logic runs.
* Eligibility is not cached. If the grapple ended, the creature moved or became unseen between draw and send, the send is refused with the reasons in §2. The UI must not assume an earlier pre-check still holds.
* No partial move happens. A refused drag moves neither token and spends no movement.

## 4. Geometry and cost (RPG decides; the mapper applies staged updates)

* **Path.** The dragged token steps from its square onto the mover's start, then along the mover's squares, and ends where the mover was last before its end. It is staged as one `MoveToken` (`route = (its square, *travelled[:-1])`) beside the mover's, at the same `base_revision`, in one transaction.
* **End square.** No other token may occupy the dragged creature's end square, or the move is refused.
* **No jump or climb.** A walk with a jump or climb step is refused (`shortcut:`: those feet aren't surcharged).
* **Cost.** Each foot costs 1 extra foot (`drag_surcharge`). It costs nothing when the dragged creature is Tiny or two or more sizes smaller, and nothing with Fast Wrestler (Grappler) for a creature the grappler's size or smaller. A route too long for the movement left is refused (for example, 30 ft of Speed drags three squares, not four).
* **Provokes nothing.** The dragged creature is moved without its own movement, so it provokes no Opportunity Attacks.
* **Not carried past an interruption.** A GameMaster drag on a route with a Reaction pause, Opportunity Attack exits, foe triggers or a committed `entry` is refused (UNSUPPORTED, `shortcut:`, `spatial_turn.py` GameMaster path). The Sojourner's drawn drag whose route triggers an Opportunity Attack or a Ready is refused too, before adjudication or any die. It is checked at `SpatialTurnService.opportunities`, the one place the Turn learns of triggers, and again in the adjudication pass. The text is `grapple_moves.DRAG_INTERRUPTED`; where a reactor is unseen it is the generic `MOVE_REFUSED`, so nothing hidden is told apart. Covered by `test_grapple_drag.py::test_the_sojourners_drag_past_an_opportunity_attack_refuses_before_any_die`. Carrying the drag past a resolved Opportunity Attack needs the paused continuation to carry it, and is not built.
* **Ground only.** There is no altitude for drags; flight and teleport have their own notes.

## 5. Asked of Duet: the control (proposed)

**Never list unrelated creatures.** A control that offers every visible token invites a request the server must refuse, and it advertises who is on the map in a way that isn't about the move. Proposal:

1. **The RPG supplies the candidates.** Add a field to the scene allowance the RPG already returns for the mover, for example `allowance.drag_candidates: list[str]`. It holds the token ids that pass §2 checks 1–5 against the current revision, computed with the same `grapple_moves.dragging` predicate, so UI and server can't diverge. It is empty when nothing can be dragged. *(RPG-side change; not made yet; needs Duet's agreement on the shape.)*
2. **Duet renders from it alone.** Show no drag control when the list is empty. Otherwise show the candidates, labelled as the projection labels them, defaulting to none. Send `drag` only when the Sojourner chooses one, and clear it after a send or a route reset.
3. **Preview.** Where Duet previews a route, also show the dragged token's trailing path and the surcharged cost. The authoritative price stays the server's (`check`).
4. **Errors.** Show the server's `DRAG_WHOM` / `DRAG_REFUSED` text as is. Never retry with another candidate automatically.

## 6. Tests

**Existing RPG coverage** (`tests/pipeline/rpg/test_grapple_drag.py`, diagnostics):

* a companion drags the creature it grapples, at double cost;
* moving away without the drag refuses and names the choice;
* only a creature the mover grapples is dragged;
* the surcharge and its size exemption are the typed facts;
* the Sojourner's drawn drag moves both tokens (G8→G7→G6) and refuses an unseen or unknown token with `DRAG_WHOM`;
* a drag too far for the movement left is refused;
* the Sojourner's drag on a route that triggers an Opportunity Attack is refused before any die (the same route undragged is offered).

Related coverage: `test_grapple_moves.py` and `test_m2_grappler.py` (Fast Wrestler at 0).

**Asked of Duet** (UI plus one delivered Turn):

1. No control when `drag_candidates` is empty; no unrelated, hidden or mover token is ever listed.
2. Default none; a route sent without choosing carries no `drag`.
3. Choosing a candidate sends `drag` with the route and its `view_hash`, and the choice is cleared after a successful send.
4. A stale `view_hash` with a drag is refused as stale, with nothing moved.
5. A grapple ended between draw and send shows the server's refusal, with nothing moved.
6. A delivered Turn on a real map revision: both tokens move in one revision, the surcharge is spent, and the dragged token ends behind the mover.

**Pin on the RPG side when the candidates field lands:** a test that `drag_candidates` equals the set accepted by `_hero_drags` on the same revision.

## 7. Prompt

`docs/prompts/rpg_adjudication.md` v56 tells the GameMaster that the Sojourner's character drags only when the Sojourner sends it with their own drawn route, and that the GameMaster never states it for them. It also documents `creature_move.drag` for creatures and companions the GameMaster runs.
