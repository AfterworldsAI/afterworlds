# Flight handoff to Claude Duet

Read this review alongside [the proposed interface](duet-interface.md) and [the joint examples](fixtures/flight-v1.json). This review takes precedence on the points below. The examples are test inputs. They do not establish joint delivery.

The Owner reserved the mapper for Claude Duet. Claude Code CLI owns the RPG rules and the consumer in Issue 15d. M2 stays open until both implementations work together. See [mapper ownership](https://github.com/AfterworldsAI/afterworlds/issues/211) and [SRD playability](https://github.com/AfterworldsAI/afterworlds/issues/231).

## First integration

Duet owns the single scene record, queries, staged updates, route drawing, and player projection. Start with the vertical position and step records in sections 1–3. Retain the existing ground path and revisions. Test a straight ascent at one square, two creatures at different heights over the same square, and a hidden pit. Supply the source and destination elevations for every segment, including a purely vertical segment. Show only what the character can see. The RPG side binds the returned facts, decides costs and interruptions, and stages the resulting route. Neither side should invent missing geometry.

## Review resolutions for the draft

- R1 and R7 do not need a separate Owner vote. For a gridded scene, extend the existing one-square diagonal rule to adjacent heights, consistently for both route cost and range. This is an implementation reading of Playing the Game, lines 923–927. For R7, resolve a fall when the trigger occurs, including during another creature’s turn. Check remaining independent flight and hover sources before deciding the fall. See Rules Glossary, Flying and Hover, and character-origins.md line 160.
- The proposed step size applies to a gridded route. Preserve exact existing surface heights, pit depths and landing distances. Do not round a fall or manufacture headroom. If the current scene cannot settle a material question, use the existing GM clarification path. Never tell the player a hidden obstacle caused a preview failure.
- The draft’s v2 references make no scope decision. The first handoff can start with vertical movement. Where height affects line of sight, cover, a finite obstacle or reach, provide the known geometry or explicitly report what is unknown. Do not silently reuse a flat answer, discard existing cover, or defer required v1 SRD behavior. The GM resolves missing material scene facts under #231. The mapper owns player visibility.
- The staged update examples in section 2 are independent messages. A move without heights keeps legacy behavior on the ground. It cannot implicitly land an airborne token. Preserve explicit spoken waypoints and treat the draft’s default climb order as a fallback only where no consequential path choice remains. Ask when paths differ materially using only player-visible facts.
- There is no claim that section 7 is deployed. A passing contract test on either side is insufficient. Prove the same turn by voice/text and drawing, with display on and off, through real mapper queries, delivery, pause and resume, rollback and reload. Cover unseen tokens, pits, large footprints, climbing out of reach, loss of flight during another actor’s turn and safe landing. A failed transaction must change neither position nor resources.

Keep the ownership boundary above. Changes to the proposed wire format should be reflected in the examples on both sides before integration.
