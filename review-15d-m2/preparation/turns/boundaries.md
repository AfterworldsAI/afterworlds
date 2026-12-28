# M2 everyday turns: runtime boundaries and shared causes

Baseline: merged #266 at `98469ace`, release C27, adapter `15b-d20-33`, manifest
`15b-manifest-24`. Cause ids (`CA-…`) are defined in
[`vectors.json`](vectors.json) → `causes`.

* **Anchors.** Every code, test and document anchor named in a cause or vector is checked as text by [`check_vectors.py`](check_vectors.py). Symbols named only in this prose are pointers, not checked.
* **Evidence terms** follow `status_terms` in `vectors.json`. "Read" means the test function's body was read.
* **Nothing was run.** No test was run for this packet.

## 1. Who acts: party, participants, control

| Fact today | Anchor | Consequence for M2 |
| --- | --- | --- |
| A story gets exactly one character sheet, created with the story. | `story_bootstrap.ensure_mode_session_state` (`character_sheet_id=sheet.sheet_id`); `models/session.py` `RpgSessionState.character_sheet_id` | No product route makes a second character. (`CA-PARTY`) |
| That sheet is the only actor. The spatial mover is `character:<sheet id>`. | `pipeline_wiring._make_spatial_turn_service` | A second character can't move, attack, Help or rest. |
| The subject loader reads **any** character of the story. | `pipeline_wiring._make_rpg_subject_loader` | A second character can already be a passive target, but only through test seeding: Bram in `test_burst_first_aid_turns.py`, Brin in `test_writer_damage_views_turn.py`. The non-party route today is a dying creature the GameMaster treats like a character (M2-HLP-04). |
| An encounter refuses more than one character before any die. | `encounters.py` ("an encounter has at most one character") | Mixed-party combat is refused (M2-PTY-01). No test node witnesses this refusal. |
| Heroic Inspiration's duplicate is lost without asking. | `inspiration.py` shortcut ("the group is the story's one player character") | Correct under OD-M2-1: the hero is the only player character, so there is no one to give it to (M2-RST-04). |
| The request actor is the account (`deps.get_sojourner_id`). ADR-021 D8 authorizes every `/api/stories/{story_id}` route against the ownership map: one owning account per Story. | ADR-021 D8 | There is no seat or participant model. (`CA-CONTROL`) |
| Controlled subjects are "the Sojourner's character" or "a creature the GameMaster controls". Experience Point helpers may be creature companions. | `capability.DECLINE_REACTION`; `models/rpg.EncounterHelper` | A GameMaster-controlled ally creature is the only companion form today. |

**OD-M2-1, ruled by the Owner on 27 December 2026 (as relayed):** "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."

* **Where it is recorded.** So far it is recorded only in the party lane's planning contract ([../party/contract.md](../party/contract.md)). The governing record is that contract's amendment M-5. These planning files follow the ruling; they do not record it.
* **Who is who.** This packet uses the party lane's contract for everything below.
  * The hero is the session's sheet and the only player character. Only the hero's dice follow the story's `dice_handling`.
  * A classed companion is a character the GameMaster runs: an NPC with its own sheet. It acts through GameMaster proposals that name it as `actor`. Its dice are backend rolls, and every choice its features give "the player" is the GameMaster's. It earns its own XP and gains levels by a GameMaster operation (contract K-03, K-05, K-06, K-09, K-10).
  * A stat-block companion keeps today's policy unchanged: creature operations and a share row only, and it never advances (M2-NPC-01).
* **Out of scope.** There is no multiplayer: no seat and no second account, and the hero stays the only player character. ADR-021 D8 stands unchanged.
* **What the ruling settles in the SRD rules.**
  * Ties: the players order ties among player characters, and there is only one, so every tie involving a companion is the GameMaster's (`playing-the-game.md`:897).
  * Simultaneous effects on a companion's turn are ordered by the GameMaster (`rules-glossary.md`:1297).
  * Help names an ally, and a companion is one (:860–863).
  * Heroic Inspiration:
    * A player character may expend it (:867); a companion never does.
    * A duplicate may be given only to a player character who lacks it (:869). The hero's own duplicate is therefore lost.
    * The GameMaster may direct a companion's duplicate to the hero when the hero lacks it.
* **What remains.**
  * Every companion operation is a `gap` today. Encounters refuse a second character (M2-PTY-01), and only the hero's XP total moves (M2-CMP-01).
  * There is no companion advance (M2-CMP-02).
  * A foe leaving a companion's reach is refused (M2-CMP-03, the contract's A-44 hold).
  * Zero HP and a companion's Heroic Inspiration are settled in the party contract (§6, K-13, K-15), not left to the Owner. Each companion's zero-HP treatment is recorded at bind by the GameMaster, with "like a character" recommended. A companion's Resourceful grant is recorded on its sheet, only the hero expends it, and a companion's duplicate may go to the hero.

## 2. Turn, checkpoint, reload, retry

| Seam | Today | M2 obligation |
| --- | --- | --- |
| Action-resolution sequence (`sequence.py`) | Each advancement validates against the stored snapshot. It replays the dice-free preflight and commits by CAS. A stale, duplicate or concurrent submission commits nothing (15b-34). | Run Hit Point Dice "after each roll" (M2-RST-01) as a decision loop on this seam. Never add a second loop. |
| Resume after narration (`routes/turns.resume_rpg_sequence`) | A failed or blocked narration keeps the validated results. A retry narrates the same facts; `409 … already_completed` counts as success. | Potions, kits and Second Wind spend once across retry (M2-POT-01, M2-KIT-01, M2-SWD-01). |
| Rest episodes (`rest.py`) | Each step is recorded once, survives reload and credits nothing on replay. Seam-level (read: `test_rest.py::test_the_episode_survives_reload_and_a_replay_credits_nothing`). | Keep. Add Hit Point Dice, Exhaustion and temporary Hit Points (M2-RST-02). |
| Fall Turn refusal (recorded M1 limit) | The drawn fall die is discarded, and a retry rolls it again. | Do not widen this. No M2 operation may draw a die before its preflight passes (`CA-RETRY`). |
| Commit recheck (`RpgTurnHold.recheck`) | A holdings or revision change after the read fails the Turn. | Item use (potion, kit) must ride this CAS, never a separate write. |

## 3. Visibility and narration

* `disclosure.public` is applied once at the player boundary. It redacts creature traits, templates and unseen tokens from refusal text, but can't hide that a refusal happened.
* M2 additions that need it:
  * a hidden creature's token and Hide total (M2-HID-07);
  * a creature's Search against a hidden character (M2-HID-04).
* Hidden and backend rolls follow the existing roll-mode rails (ADR-015b).
* Under OD-M2-1 there is one player audience. A companion's hidden rolls stay off player surfaces, and visible state shows the hero only (party contract K-05).
* Narration must not grant a mechanic. The prompt sends hiding and persuading to "their own operations (or a `difficulty_check`)". A `difficulty_check` creates no Invisible condition, recorded total, attitude or retry lock. No guard stops the Writer from narrating "you are hidden" after one. Neither `rpg_adjudication.md` nor `rpg_mode.md` ties narrated hiding to a recorded condition, and no `glossary.hide` identity is admitted (M2-HID-08, `CA-LABEL`, `gap`).

## 4. Shared causes, ranked by how many vectors they block

The counts are printed by `check_vectors.py` (line `causes`). A vector can
have several causes.

| Cause | Repair kind | Vectors |
| --- | --- | --- |
| `CA-NO-OP` | execution: new operations | 22 |
| `CA-STATE` | state: turn-scoped benefits (including the Sojourner's Dash action use), grapple links, item uses, attitude, pace, hidden objects | 19 |
| `CA-TYPED` | representation: one reviewed successor | 12 |
| `CA-UNARMED` | guard over the Unarmed Strike options | 7 |
| `CA-PARTY` / `CA-CONTROL` | classed-companion registration, actor and crediting (OD-M2-1, party contract) | 10 / 4 |
| `CA-SIGHT` | dependency on #211 scene or contextual facts (sight, light, cover) | 5 |
| `CA-HEAL` | exclusion of general healing | 4 |
| `CA-LABEL` | guard risk: a label without its mechanic | 4 |
| `CA-MAP` | dependency on #211 forced movement and carried tokens | 2 |
| `CA-VISIBILITY` | redaction at the player boundary | 2 |
| `CA-REST-UNTYPED` | guard over untyped rest benefits | 2 |
| `CA-RETRY` | persistence witness | 3 |
| `CA-GM-SCRIPTED` | playtest constraint | 1 |

The same few repairs recur, so they are planned once.

1. **One reviewed typed successor for M2.** These components are `prose_bound` in C27:
   * `glossary.unarmed_strike/shove_option`;
   * `glossary.grappling/{grapple_basis, ending_a_grapple, one_grapple_per_hand}`;
   * `glossary.hit_point_dice/hit_point_dice`;
   * `glossary.short_rest/benefits`;
   * `equipment.adventuring_gear.{potion_of_healing, healers_kit}`;
   * `classes.fighter.{second_wind, extra_attack}`.

   These need fact review against their clauses:
   * `mixed`: `glossary.unarmed_strike/grapple_option`, `glossary.help/assistance`, `glossary.hide/{hide_check, hidden, stop_hiding}`, `glossary.dodge/dodge_benefits` and `glossary.influence/hesitant_check`;
   * `prose_bound`: `glossary.hide/discern_sight`;
   * `structured`: `glossary.dodge/benefits_lost`.

   Class-feature facts are shared with the class lane.
2. **One turn-scoped benefit record.** It covers Help, Dodge, hidden status, the free object interaction and Disengage-like benefits. Each has:
   * a subject and a beneficiary;
   * a source component;
   * an expiry edge (the start of a named subject's next turn) and a consume-once rule.

   It is written in the Turn's transaction and read by attacks, checks and saves.
3. **Grapple link.** Record the grappler, the hand or part, the escape DC and the range. It must end when the grappler is Incapacitated or out of range. The mapper moves a dragged token with its grappler (M2-GRP-06).
4. **Item-use path.** One holdings CAS covers drinking, administering and expending kit uses. It reuses the ammunition expenditure pattern (`capability.WEAPON_ATTACK` effects).
5. **Healing primitive.** Apply the regain ceiling (`play.damage_and_healing/receiving_healing`, which is mixed). It must also:
   * end Unconscious and reset death saves on any regain (M2-POT-02);
   * run before the potion, Second Wind and Hit Point Dice.
6. **Party.** Follow the party lane's contract for classed companions (its sequence S1–S6). The turn families above are built for an `actor` that may be the hero or a companion; the hero is the only player character.

## 5. Former unknowns, resolved by reading runtime and test bodies

No unknown remains. Each resolution was read, not run. Anchors are in `vectors.json` and validated.

| Vector | Finding | Now |
| --- | --- | --- |
| M2-GRP-05 | C27 `glossary.grappled/attacks_affected` is `mixed`. `attacks.py` refuses any weapon attack by a Grappled attacker before any die, including one against the grappler. No test witnesses this. | `guard` |
| M2-HID-07 | No operation takes a creature's Bonus Action Hide. The Scimitar's Advantage-only 1d4 is executed (`test_creature_clauses.py::test_a_goblin_adds_damage_only_with_advantage`). | `gap` (the Hide) |
| M2-HID-08 | No `glossary.hide` identity is admitted, and no prompt rule ties narrated hiding to a condition. | `gap` (`CA-LABEL`) |
| M2-DSH-01 | The Sojourner's Dash doubles the budget (`test_movement.py::test_dash_doubles_the_budget`). No action use was found: the Sojourner's move goes through `record_move` only, and `economy` takes Dash's action for `creature_move` alone. | `gap` (`CA-STATE`) |
| M2-AEC-05 | `MoveIntent` has no stand-up option; a Prone mover only crawls. | `gap` |
| M2-EXP-05 | Light is an attack-selection field only; the check paths read none. C27 dim light and obscurement are `prose_bound`. | `gap` |
| M2-RDY-02 | `ReadySelection.response` is `attack` or `close_door`, and EXCLUSIONS names readied movement. There is no named refusal site. | `gap` |
| M2-NPC-01 | A delivered encounter has a GameMaster Guard take its own turn, kill a Wolf and be paid as a helper (`test_creature_reward_on_published_release.py::test_a_hidden_kill_and_a_companions_kill_are_paid`). Under OD-M2-1 the player never directs a companion, and stat-block companions are unchanged. | `exact` (first expected line only) |

**Vectors added for the route.**
* Three are `exact` for one character:
  * M2-XPA-01: the share, rounded down once;
  * M2-LVL-01: an award never gains a level;
  * M2-RST-05: the 16-hour Long Rest spacing.
* Three cover classed companions, anchored on the party lane's code anchors:
  * M2-CMP-01: crediting a companion's sheet (`gap`, A-24);
  * M2-CMP-02: the GameMaster advancing a companion (`gap`);
  * M2-CMP-03: a foe leaving a companion's reach (`guard`, A-44).

**Fixture identities.** The vectors' fixtures are isolated rule fixtures with their own values. They are named `fx_fighter`, `fx_fighter3`, `fx_fighter5`, `fx_rogue` and `fx_barbarian`, so they cannot be mistaken for the party lane's cast (`brakka`, `wren`, `oska`). That cast is the canonical builds and is used only by the Owner route.
