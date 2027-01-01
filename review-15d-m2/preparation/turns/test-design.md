# M2 everyday turns: test design for future acceptance

* **Scope.** M2's everyday actions: Grapple, Shove, Hide, Help, exploration and social checks, recovery and healing, rests and resources, and the action economy with reactions.
* **Other lanes.** Advancement and origins are covered there. Class features appear here only where they spend an action or a resource.
* **What this is.** A design for **one integrated M2 candidate**, with no PR per workstream. Nothing here is runnable gameplay, and nothing is added to any suite.

Each scenario is a vector in [`vectors.json`](vectors.json). That file holds:

* exact preconditions, inputs and dice faces;
* recomputed arithmetic;
* SRD line anchors;
* C27 components and inventory rows.

A future test **imports nothing from this folder**. It restates its vector's
id in the docstring and asserts the vector's `expected` lines against the
production path.

## Rules for every M2 test

1. **SRD first.** The expected value comes from the quoted clause. A choice the source gives a participant is a vector **input**, never an expected outcome:
   * the target's Strength or Dexterity save;
   * the shover's push or Prone;
   * the GameMaster's attitude judgment, check and "final say".
2. **Pairs.** Each applicable case has an inapplicable twin that would expose over-refusal. Examples are M2-HID-01 with M2-HID-03, and M2-GRP-01 with M2-GRP-02.
3. **Refusals.** A refusal is asserted before any die and any write, by its `RefusalKind` and the clause it names.
4. **Lifted guards.** Where a guard is lifted, the old refusal test flips deliberately in the same change. The vector's `today.tests` names it.
5. **Labels.** A label is not evidence. Assert state (condition, recorded total, benefit, uses) and not narration words. Assert separately that narration cannot claim a state code did not write (M2-HID-08).

## Families

| Family | Vectors | Seam proof (pipeline/rpg) | Delivered-Turn proof (orchestrator) |
| --- | --- | --- | --- |
| Grapple | GRP-01…06 | DC formula; size limit; free hand; escape check and ending; Disadvantage except against the grappler; drag cost | A grapple, then an escape on a later Turn, then a reload; the frog's grapple (executed today) escaped by the character |
| Shove | SHV-01, 02 | Save choice as an input; Prone or push; no Opportunity Attack on the push | Shove plus Extra Attack plus Prone's Advantage in one Turn (cross-family); map open and closed |
| Unarmed Strike | UNA-01, 02 | Attack action and Opportunity Attack routes | Opportunity Attack offered to an unarmed character |
| Hide and Search | HID-01…08 | Preconditions (cover or obscurement, line of sight); DC 15; recorded total; stop conditions; creature Search against the total; passive comparison only after the GameMaster's recorded judgment | Hide, attack from hiding, hiding ends, all on reload; a creature hides and its token is redacted (disclosure) |
| Help | HLP-01…04 | Skill must be proficient; one benefit, consumed once, expiring at the helper's next turn start; attack-assist target binding | The benefit survives reload and expires on the turn edge. First aid is reused as is |
| Dodge | DOD-01, 02 | Disadvantage only against a seen attacker; Dexterity save Advantage; lost at Speed 0 or when Incapacitated | Dodge, then a grapple, then an attack (cross-family) |
| Action economy | AEC-01…05, DSH-01 | One Bonus Action; Extra Attack by level; one Reaction a round; free interaction then Utilize; standing costs half Speed | Second Wind, then a potion refused, then the potion on the next turn |
| Influence | INF-01…03 | Default DC `max(15, Int)` with a recorded GameMaster override; Hostile Disadvantage; no die when Willing or Unwilling; retry lock | Lock survives reload; a repeated urging is refused |
| Rests and resources | RST-01…04, SWD-01 | Hit Point Dice decision loop (minimum 1, cap at maximum); Long Rest returns Hit Point Dice, Exhaustion and temporary Hit Points; feature uses on Short and Long Rests | Hit Point Dice on a player-rolled sequence with a reload between dice |
| Exploration | EXP-01…05 | Fixed-DC and tool checks are reused as they are. Hidden-object reveal is tied to the searched place. The recorded pace's Disadvantage applies to the three skills only. Light and obscurement reach Perception | Search in the wrong and the right place; Dim Light paired with Darkvision |
| Ready and other Reactions | RDY-01, 02, AEC-03, UNA-02 | A move response; one Reaction; restoration at the reactor's turn start (also the Sojourner's) | The readied attack is reused. Add the readied move and the Sojourner-side spent Reaction |
| Healing items | POT-01, 02, KIT-01 | Healing ceiling; regaining at 0 ends Unconscious and resets death saves; item uses | A potion given to a dying ally (two subjects, one transaction) |
| Hero and companions (OD-M2-1) | PTY-01, RST-04, HLP-01, NPC-01, CMP-01…03 | The hero is the only player character. Companion operations name an `actor` and are GameMaster proposals with backend dice; a player submission for a companion is refused. Ties involving a companion are the GameMaster's. A companion's Resourceful grant is recorded; only the hero expends Heroic Inspiration; a companion's duplicate may go to the hero who lacks it (party contract K-15). Each companion's zero-HP treatment is recorded at bind (K-13). A stat-block companion is unchanged | The hero and two classed companions in one encounter; each companion's turn, Rage and choices are the GameMaster's and never pause the Sojourner; a foe leaving a companion's reach is answered (A-44) |
| XP, levels and rest spacing | XPA-01, LVL-01, RST-05, CMP-01, CMP-02; `route.json` | Share rounded down once per settlement, not on the sum (route ALT-3); the hero gains one level per confirmed `advance`, and a companion by the GameMaster's advance; 16-hour spacing | The route's ledger with the hero and two companions as helpers, each credited by its own event; levels 2–5 per the builds after a reload |

## Production-path witnesses (AC6), once per materially different path

| # | Path | Vector | Must show |
| --- | --- | --- | --- |
| W1 | Player decision loop on the action-resolution sequence | RST-01 | Pending "spend another?" survives reload; a stale resubmission rolls nothing; backend and player dice match |
| W2 | Item consumption under the holdings CAS | POT-01, KIT-01 | One use per Turn across a blocked narration and its retry |
| W3 | Turn-scoped benefit across turn edges | HLP-01, DOD-01, HID-01 | Written with the Turn, read by a later operation, expired by `begin_turn`, consumed once |
| W4 | Two subjects mutated atomically | POT-02, GRP-01 | Both or neither after a failed delivery |
| W5 | Hidden roll and redaction | HID-04, HID-07 | No face, total, trait or unseen token on player surfaces or in refusal text |
| W6 | Map open and closed | SHV-02, GRP-06 | Identical adjudication and visibility |
| W7 | Label without a mechanic | HID-08, INF-03, EXP-03 | No state from a `difficulty_check`; no unbacked claim in narration |

Persistence cases run once per path, and the other members reuse the seam
proofs. This follows AC6: "Run persistence, visibility, interruption and rollback
cases once per materially different production path."

## Sequencing inside the one candidate

1. The typed successor covering the M2 components (boundaries §4.1). Codex reviews it, and it needs Owner acceptance before any dependent execution is credited.
2. Shared state: the turn-scoped benefit, the grapple link, item uses and the healing primitive (boundaries §4.2–4.5).
3. Operations, with seam tests per family, then the W1–W7 delivered witnesses.
4. Prompt-contract updates for the new operations. `rpg_adjudication.md` is a governing prompt document, outside this preparation lane.
5. Classed companions, following the party lane's contract sequence S1–S6 (registration, actor, encounter, XP, advancement and rest, mapper). The turn operations above take an `actor` from the start, so they need no rework when companions land.

The release identity, inventory rebinding, certification fingerprints and CI belong to that candidate's
PR, not to this packet.
