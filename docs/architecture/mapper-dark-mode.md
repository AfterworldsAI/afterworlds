# Dark mode for the map and the app (#211, deferred item)

**Status: Accepted by the Owner (2026-12-07).** Issue #211 listed dark mode as out of scope for
the mapper's milestones; the Owner asked for it on Dec 7, as its own change, front end only.

## What changes

- **One setting, three choices: Match device, Light, Dark.** Match device is the default: the app
  follows the light or dark setting of the phone or computer and changes with it. The choice sits in
  the header beside "Account & BYOK" and is kept in this browser, like "Open the map automatically".
  Nothing is stored on the server and nothing about play changes.
- **The whole app follows it.** The app has no colours of its own today: its pages, text, buttons and
  fields are the browser's own. So dark mode for the app is the browser's own dark styling, switched
  on by the setting; no page gets new colours of ours.
- **The map turns to a blueprint look,** as the graph-paper look design note foresaw: deep blue paper,
  pale lines and pale ink, with every symbol the same. Walls, doors, rock hatching, pits, water, rough
  ground, tokens, the drawn route, the reachable squares, a route choice's lettered paths and the
  pencilled outline of a sketched room all keep their shape, dash and size; only their colours change,
  each chosen to stand out on the blue at least as well as today's do on white. Every state still has
  a shape or a word as well as a colour, so the map reads for colour-blind Sojourners in both looks.
- **The light look stays exactly as it is.** Every colour of today's map is kept for Light.

## Not changed

- No server, API, database or rules change. The map's record, its player view, the scene hash a drawn
  route is sent with, and what a Turn does are untouched; a route drawn in one look is the same route
  in the other.
- The generated API types, the mapper's back-end files and the sunlight rules are not touched, so this
  change stays clear of the rules work in PR #237.

## Later, not in this change

- **Shade and sunlit squares** (the Owner's idea, Dec 7): light shading on the map, only where it
  matters, so the GameMaster can read whether a square is in sun or shade, and consult it when judging
  a Rogue's sneaking. It waits until the sunlight rules in PR #237 are merged, so the shading follows
  the rule rather than a guess at it. When it comes, the shading needs a form for each look.
