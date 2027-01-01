# Sight on the map: the interface for Claude Duet (light, obscurement, distance)

**Status:** a hero-lane handoff (#231 M2 everyday, CRD Issue 15d), dated 30 December 2026. It is proposed, not agreed with Duet, and no Owner approval is claimed. It follows the split, metric and hidden-thing rules of [`duet-interface.md`](duet-interface.md) (`afterworlds.flight/1`) and sits beside [`teleport-interface.md`](teleport-interface.md), whose `visible_from_token` it would answer. Where this note is silent, those govern. Nothing here is deployed, and this lane made no mapper edits.

## Why

* **The rules (SRD 5.2.1 glossary; C28 candidate types them).** Bright Light, Dim Light (Lightly Obscured) and Darkness (Heavily Obscured); Heavily Obscured blinds only for *seeing into* it; Darkvision, Blindsight and Truesight each by range; Total Cover blocks every sense.
* **What the RPG does today** (`pipeline/rpg/vision.py`): it judges sight per observer from the light *at the seen space*, the distance, the character's recorded senses and conditions. Hide (every enemy unable to see), attacks (both directions, Unseen Attacker/Target), Wisdom (Perception) checks (Lightly Obscured) and finds all use it.
* **What the map gives today.** `placement.feet(a, b)` (now used to fill an unstated `distance_ft`, never for a hidden token) and `sight_line(...).obstruction` (walls and features: cover). Nothing about light or obscurement. So every light level is the GameMaster's statement, checked only against what the subject itself carries (a burning Torch, Lamp or Lantern, a lit Sacred Weapon).

## 1. Storage asked of Duet (Duet owns the shape)

| Thing | Meaning |
|---|---|
| Emitter per token (`carries_light` exists) | Bright radius and Dim-beyond radius in feet, `cone` with facing; the RPG supplies the numbers from the typed gear (`light.shown`) and Sacred Weapon, Duet stores and draws them. |
| Light areas | Fixed areas lit Bright or Dim (daylight, a lit room), and the scene's ambient level. |
| Darkness areas | Ordinary Darkness and **magical** Darkness kept distinct (Darkvision sees through the first only; Truesight both). |
| Obscurement areas | Heavily or Lightly Obscured that is not light (fog, dense foliage), distinct from walls: it does not block a line or give cover. |

Hidden areas (an unseen magical Darkness) follow §5 of the flight note: the projection never shows them and no preview fails because of them.

## 2. Queries asked of Duet (pure over one `Snapshot`, truth or projection)

| Query | Returns | RPG use |
|---|---|---|
| `light_at(snap, square)` | `"bright" \| "dim" \| "darkness" \| "magical_darkness" \| "heavily_obscured"` (the `LightLevel` the RPG already accepts) | Replaces stated `attacker_light`, `target_light`, `hide.hider_light`, `perception_sight.light`; a stated one that differs refuses (generic text when hidden). |
| `distance_ft(snap, a, b)` | As `placement.feet`, 3D once heights exist (flight R1) | Already consumed; listed so the 3D metric is shared. |
| `line_facts(snap, a, b)` | `{"obstruction", "through_obscured": bool, "shared_surface": bool}` | Cover as today. `through_obscured` replaces the GameMaster's `through_heavily_obscured` (attacks, `hide.observers[]`, `perception_sight`), which the RPG now accepts. `shared_surface` (both tokens on the same ground, neither airborne) replaces `target_on_shared_surface`, which Tremorsense needs (flight R1 heights). |

* **Sight stays the RPG's.** The mapper returns light and geometry, never "sees". Senses, ranges, conditions and Invisible are rules (`vision.sees`), and a creature's printed senses come from typed stat-block facts (the native C29 lane), not the map. Under C29 a stat block that prints no named sense sees by ordinary sight alone. Under C27 and C28 the Senses line is prose, so a creature's sight stays the GameMaster's statement.
* **Tokens' own emitters count.** `light_at` includes every token's emitter, so a Torch's holder stands in Bright Light.

## 3. Rules on the RPG side

* **S1, preflight.** On a map scene the RPG reads `light_at` for every space it judges, before any die; a GameMaster statement is then a check, not an input.
* **S2, hidden.** A hidden token's emitter and a hidden area shape no refusal the player sees; truth only changes the roll's inputs (as for flight).
* **S3, off the map.** Unchanged: the GameMaster states the light; the RPG refuses only what the carried light contradicts.

## 4. Binding

The RPG reads light from the map only where the scene binds a conforming capability (`light_at` plus §1 storage), checked like `flight.bound`; until then the statements stand. No hard-coded flag.

## 5. Joint acceptance

| # | Case | Expected |
|---|---|---|
| L1 | Hero with a lit Torch, GM states `attacker_light: darkness` | Refused before any die (already RPG-side) |
| L2 | Wolf in an unlit room 25 ft away, hero without Darkvision attacks | `light_at` darkness; Disadvantage (Unseen Target), distance 25 from the map |
| L3 | Same, hero with Darkvision 60 | Seen, gray-only line to the Writer |
| L4 | Fog cloud between hero and a lit target | `through_obscured` true. SRD 5.2.1 types Blinded only for seeing *into* a Heavily Obscured space, so the RPG computes no "unseen" through it. Each side's sight is the GameMaster's statement unless Blindsight reaches; a Perception check by sight through it is refused (narrated). |
| L7 | Deafened wolf with Tremorsense 30 ft, hidden hero 10 ft away on the same floor | `shared_surface` true; located (no aimed square), still Unseen Target; airborne or beyond 30 ft, aimed as before |
| L5 | Magical Darkness on the target, hero with Darkvision | Unseen; with Truesight 120, seen |
| L6 | Hidden magical Darkness area | Preview shows nothing; the roll uses truth, the player told nothing extra |
