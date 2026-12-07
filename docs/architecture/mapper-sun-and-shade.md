# Sun and shade on the map (#211, the Owner's idea of 7 December 2026)

**Status: Accepted by the Owner (2026-12-07).**

The Owner's words: "have the mapper draw in shade and sunlit patches with light shading on maps (only
when that is a factor). That way the DM can look at the map to know whether a square is in shade or
sunlight", and "the DM could also consult it to modify sneak rolls for rogue characters". It waited for
CRD Issue 15d's sunlight rules (PR #237), merged on 7 December 2026.

## What changes

- **The map can hold sun and shade, square by square.** Each square is sunlit, in shade, or unmarked.
  Nothing is marked unless the story says so, so a cave, a dungeon, a night scene or a sunny meadow
  with no shadow worth noting shows no shading at all.
- **The story marks it, the way it marks rooms and doors today.** When the Writer's prose establishes
  sun or shade in a place ("the west half of the yard lies in the tower's shadow", "sunlight pours
  through the broken roof"), the Extractor reports it, in the same words-not-squares form it already
  uses for rooms: the room, sunlit or shade, and the whole room or one half of it (north, south, east
  or west). The map turns that into squares. When the prose changes it (clouds come over, the sun
  sets, a canopy is cut down), a later report replaces or clears it. Nothing works out where the sun
  is from the time of day; the map holds only what the story established.
- **The GameMaster sees it.** The scene text every pass reads gains one line per place that has any,
  for example `Sun: A1-D4 sunlit; E1-F4 shade`. When the GameMaster makes a sunlight call under CRD
  Issue 15d, or judges whether a creature is hard to see, it reads the squares the creatures stand
  on. Its contract says so in one sentence.
- **The map draws it lightly.** Sunlit squares get a pale warm wash with a fine dot pattern; shade
  gets a cool wash with fine diagonal hatching. Each has a pattern as well as a colour, so it reads
  for colour-blind Sojourners. Both sit under the walls, symbols and tokens and never hide them. A
  small key ("Sun", "Shade") appears under the map only when the map has any. It has a form for each
  look: the Light look as described, and the blueprint look of dark mode with the same patterns in
  colours chosen for the blue.
- **Sojourners see it where they can see.** Like everything else on the player's map, sun and shade
  show only on squares the party can see.
- **Branching Mode gets it too,** from the same reports, since Branching stories keep the same map.

## What it does not decide

- **Code does not decide who is in sunlight.** Under CRD Issue 15d that stays the GameMaster's call,
  made from the established conditions, with the coin only for a call it makes "ambiguous". The map
  is now one of those established conditions; nothing reads a square's mark to set the answer. 15d's
  design note lists this as an open choice for the Owner: keep the GameMaster's reading, or add a
  typed scene fact that code compares. This change adds the fact but keeps the GameMaster's reading.
  Letting code read the mark would be its own decision.
- **Shade is not automatically Dim Light.** In our SRD 5.2.1 text, Dim Light is "also called
  shadows", but "even gloomy days provide Bright Light". Whether a patch of daytime shade is Dim
  Light is the GameMaster's call. The map says "shade", never a light level, and the mapper's
  existing lit or unlit rooms (which decide what the party can see) are unchanged.
- **On sneaking, as our SRD text has it.** Shade alone does not let a Rogue hide: the Hide action
  needs Heavily Obscured or Three-Quarters or Total Cover. Where the GameMaster rules shade to be Dim
  Light, a creature there is Lightly Obscured, so others have Disadvantage on Wisdom (Perception)
  checks to see it. That is where the map helps a sneaking Rogue: it shows at a glance which squares
  that ruling could apply to.

## What it touches

- The map's record gains the sun-and-shade squares, and a new map change sets or clears them. Maps
  with no sun or shade keep their exact content, so existing maps and the scene hash a drawn route is
  sent with are unchanged.
- The Extractor's places contract gains one kind of report (`sun`), and the GameMaster's contract
  one sentence. Both are versioned as usual.
- The API's map view carries the marks, the generated API types follow, and the map draws them.
- No rules, dice, combat or sunlight-determination code changes.

## Later, not in this change

- Sun and shade that follow the clock (a sun that moves across the yard as the afternoon passes).
- Code reading the mark for 15d's sunlight call (the open choice above).
