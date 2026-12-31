# M2 proposal: companion contract amendments M-1 to M-6 (CRD Issue 15d, #231)

**Status: proposal for Codex review and Owner authorization. Nothing here is accepted.** No authority document is edited yet. Each amendment below gives the current anchor, the exact text proposed to land, and what code it authorizes. Dependent code (party S1–S6) starts only after the amendment it depends on is authorized. The amendments land in the one integrated M2 candidate.

* **Ruling implemented:** OD-M2-1 (Owner, 27 December 2026), as written: "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."
* **Design source:** [`../preparation/party/contract.md`](../preparation/party/contract.md) K-01 to K-15 and F-01 to F-12. This file does not restate them; it turns §5's amendment rows into landable text.
* **Base:** `98469ace` (C27, adapter `15b-d20-33`, manifest `15b-manifest-24`, projection `25e1654b…`).

## M-1 — ADR-015c: GameMaster-led companion creation in play

**Anchor** (`docs/decisions/adr-015c-rpg-product-startup.md`:72): "Out of scope: a general character builder, new rulesets or mechanics, in-play rebuild or rebinding, package publication or activation."

**Proposed addition** (a new section before *Consequences*, and the out-of-scope line kept as is):

> ### Amendment (CRD Issue 15d M2, OD-M2-1): classed companions
>
> Setup still creates exactly one hero, the Sojourner's. In play, the GameMaster may bind a **classed companion**: a character with its own 2b sheet, run by the GameMaster, never by the Sojourner (`rules-glossary.md`:1105, :1109). The bind is a GameMaster operation in a delivered Turn (`bind_companion`). It validates the companion exactly as setup validates the hero, under the story's current exact binding: `create_character`, the AC2 sheet-legality checks, readiness and `is_adjudicable`. It also requires the companion's recorded zero-Hit-Point treatment and its starting holdings. Any open choice or missing provenance refuses the bind, which writes nothing. `release_companion` ends the registration and keeps the sheet and its history.
>
> This is not an in-play rebuild or rebinding: the story's binding, the hero and the session are unchanged, and no player route takes a companion's sheet.

**Authorizes:** F-01 (registration events), F-02 (`open_companions`, `require_companion`, the Turn's `roles` map), F-03 (`bind_companion`, `release_companion`), F-11 (starting holdings at bind).

## M-2 — ADR-015b: a GameMaster-controlled character as actor and reactor

**Anchors** (`docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md`): 15b-39 (:1180–1182) already says "Any other subject's choice is the GameMaster's (15b-44) and is never offered as a pending interaction"; post-roll Reactions already say "Anyone else's Reaction is the GameMaster's choice". 15b-44 (:1267–1268) names only "a creature or cast member".

**Proposed amendment to 15b-44** (replace its first sentence):

> An Opportunity Attack or readied response by a creature, a cast member or a **classed companion** (a character the GameMaster controls, ADR-015c amendment) is resolved in the same adjudication, with no question to the Sojourner.

**Proposed addition** (new paragraph after 15b-39):

> **Amendment (CRD Issue 15d M2): an operation actor other than the hero.** A `RollProposal` may name an `actor`, a character subject that must be an open classed companion of the story; null means the hero. It is admitted only for the operations the manifest lists as companion operations; any other refuses the whole Turn before any die. The sequence's `character_id` stays the hero. A die is the Sojourner's only when its roller is the hero, so every roll a companion makes is a backend roll whatever the story's `dice_handling`, and a hidden one stays off player surfaces. The decision subject decides who chooses: the Sojourner for the hero, the GameMaster for a companion. A companion's choice is never a pending interaction, and no Sojourner standing preference is read from or written to a companion's sheet. A Turn carrying companion operations may still pause for the hero's own eligible Reaction or a shown die the hero rolls; the companion operations before the pause commit with its checkpoint and are not re-run on resume.

**Authorizes:** F-04 (`RollProposal.actor`, companion roller), F-05 (`steps.decide` routes by decider), F-12 `rerolls.py` (Heroic Inspiration expenditure hero-only). Mostly conformance to 15b-39 (A-41).

## M-3 — 2b traceability: a new production caller

**Anchors** (`docs/architecture/issue-2b-character-state.md`): "One schema-versioned document per character or creature." and "**No production creation or request route.**" (with 15d's `create_creature` at combat entry the one exception).

**Proposed addition** to the production-callers list:

> * CRD Issue 15d M2 (`bind_companion`, OD-M2-1): `create_character` and `create_item` for a classed companion, in the GameMaster's delivered Turn. The registration (`rpg_companion_events`, append-only) and the companion's zero-Hit-Point treatment are product state beside the document, not fields of it. Many character documents per story were already allowed; a companion is one more, read through the subject loader like any other.

**Authorizes:** F-01 schema (`rpg_companion_events`; `uq_rpg_sheet_advancements_turn` widened to (`turn_id`, `sheet_id`, `kind`)), F-08 (per-sheet XP credit and `companion_advance`), F-10 (`_as_character` reads the treatment).

## M-4 — #211 boundary: what companion play consumes

**Anchor:** the preparation packet's #211 boundary (from #231 *Mapper dependency*): M2 consumes #211's scene, routes, reach, cover and interruptions and changes no mapper code; map open or closed gives the same adjudication and visibility.

**Proposed record** (in the 15d document's M2 section, with a pointer comment on #211):

> Companion tokens (`character:<companion id>`, placed by narration like the hero's), the GameMaster's companion move (the `creature_move` pattern, priced by `price_character` on the companion's own sheet and holdings), the reactor partition by controller, and the companion Opportunity Attack through the hero's existing weapon Opportunity Attack path with the GameMaster as chooser, are consumption of #211's existing scene and route queries. No mapper query changes. A companion is visible to the player only as far as a seen token and the narration show it.

**Flight (Owner decision B, 30 December 2026, as relayed):** mapper changes are reserved for Claude Duet; #231 defines the interface and the flight rules. Flight is therefore the one place where M2 needs mapper changes. They are Duet's, in [`../flight/duet-interface.md`](../flight/duet-interface.md) (`afterworlds.flight/1`), and M2 stays open until both sides work together.

**Scope point resolved by #231 (review):** RPG-side consumers in `movement.py`, `spatial_turn.py` and `creature_moves.py` of unchanged #211 queries are in M2 scope, including the companion move, the reactor partition and the C28 Jumper consumer. Mapper app changes are not. The companion worker owns these consumers and the registrations.

**As implemented in this candidate (S6; proposed pending Owner merge, no Owner approval claimed):** both directions of an Opportunity Attack between a companion and a GameMaster creature are split at the exit (the GameMaster's reading of 30 December 2026). The move ends at the edge of the reach; the GameMaster answers for the reactor in the same Turn (for a companion, `weapon_attack` or `decline_reaction`; for a creature on a companion's move, `creature_attack` or `decline_reaction` with `reaction_to` the offer for the companion's token); and the next leg carries `after_hit`. Each reactor answers once. A hit that stops the mover lapses the remaining legs. When one exit leaves both the hero's reach and a companion's, the companion's answer comes first; if its hit stops the mover, the Sojourner's offer lapses and is not asked. The hero's Dash or Disengage in an encounter pays its action before any die (the Surged action after Action Surge), or its Bonus Action through a lawful grant (C28 Cunning Action). Adrenaline Rush is refused by name until its uses and Temporary Hit Points are spent; Step of the Wind is untyped in C28 and grants nothing. A companion joining a fight under way stays guarded (A-13, M3).

**Authorizes:** F-07.

## M-5 — the 15d document: record OD-M2-1 and the M2 route

**Anchor** (`docs/architecture/issue-15d-srd-playability.md`): "### M1 exit (issue #231, milestone 1)"; no OD-M2 entry.

**Proposed addition** (new section after the M1 exit):

> ### M2 (issue #231, milestone 2): martial party
>
> * **OD-M2-1 (Owner, 27 December 2026):** "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement." The M2 martial party is the hero plus GameMaster-run classed companions; there is no multiplayer and no other control model.
> * **Lay on Hands (Owner, 27 December 2026):** "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned." Each legal amount is a fixed option on the existing decision protocol; the cure costs 5 points that restore no Hit Points. The general numeric-entry protocol stays the Known Unknown *Parameterized adjustments*.
> * **SRD readings, not Owner decisions:** a companion's zero-Hit-Point treatment is the GameMaster's per individual (`playing-the-game.md`:1215), recorded at bind with no default ("like a character" recommended); a companion's Heroic Inspiration grant is recorded, only the hero expends it, and a companion's duplicate may go to the hero by the GameMaster's choice (`rules-glossary.md`:867, :869).
> * **Owner route:** the hero plus GM-run companions through creation, combat, an exploration or social check, recovery and advancement, then reload.

## M-6 — prompt contract `rpg_adjudication.md`

**Anchor** (`docs/prompts/rpg_adjudication.md`:320): "`start_encounter` — combat starts. Fill `encounter`: every combatant (at most one character, the acting one), …"

**Proposed changes** (next prompt version; the version bump and the contract test move together):

1. `start_encounter`: "every combatant (the hero and any open classed companion; no other character), …"
2. New operations, beside `rest`:
   * `bind_companion` — bring a classed companion into the party. Give the complete sheet, its starting equipment and its zero-Hit-Point treatment (`character` for death saves, recommended for a persistent companion, or `monster`). The engine validates it as setup validates the hero and refuses anything open; correct and propose it again.
   * `release_companion` — the companion leaves the party. Its sheet and history are kept.
   * `companion_advance` — a companion with enough Experience Points gains a level. You make every choice the level takes; the engine validates them and rolls any Hit Point die.
3. A new rule paragraph: "Fill `actor` to make a classed companion act (its own operations only, on its own turn in combat). You choose everything the source gives that companion's player: Rage, Reactions, mastery options, Heroic Inspiration gifts and level picks. Never ask the Sojourner about a companion. A companion cannot spend Heroic Inspiration."

4. (S6, this candidate) Companion movement and both Opportunity Attack directions, as recorded under M-4. The outdated interim limit "or the reach of more than one party member, is refused" is replaced by the same-exit ordering. The hero's paid Dash or Disengage is stated in the Opportunity Attack ledger input. The text is in `docs/prompts/rpg_adjudication.md`, and its strings are pinned in `tests/services/dnd5e_state/test_companion_bind_turn.py`. The prompt version and the manifest and adapter pins move once, with the final roster.

**Authorizes:** F-03 prompt wording and its contract test.

## Order and hard constraints (from the party contract, unchanged)

S1 bind/release → S2 actor and decision routing → S3 encounter fence and reactor partition, landing with S4 XP crediting → S5 advancement, rest, duplicate → S6 move, tokens, companion Opportunity Attack. The encounter fence (A-11) lifts only with A-24/A-25/A-28 (XP) and after A-17/A-41 (no Sojourner question about a companion); A-48 (no companion Heroic Inspiration reroll) holds before any companion rolls; A-33 (treatment read) holds before the bind lands; A-43 (die request by sheet) before the first companion advancement.

## What Codex is asked to check

1. Each amendment's text against its anchor and against OD-M2-1 as written: nothing beyond the ruling (no seats, no player control of a companion, no companion Heroic Inspiration expenditure).
2. That M-2 is conformance to 15b-39 plus the one 15b-44 widening, and adds no new chooser.
3. That K-13 (zero HP) and K-15 (Heroic Inspiration) are stated as SRD readings, not Owner policy.
4. The M-4 open point is surfaced, not decided.
