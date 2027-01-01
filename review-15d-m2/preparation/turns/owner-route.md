# M2 Owner route: one hero and two GameMaster classed companions, level 1 to 5 (proposed)

* **Exit text (#231 M2).** "Run a martial party through creation, combat, an exploration or social check, recovery and advancement. Verify the same party can continue after reload."
* **The party under OD-M2-1.** The Owner ruled on 27 December 2026 (as relayed): "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."
  * The "martial party" is the hero plus classed companions.
  * There is no multiplayer; the hero is the only player character.
* **What this is.** A prospective itinerary for the one integrated M2 candidate. It is not runnable today.
  * The ledger, game times, level gains, rest spacing, encounter budgets and E1 turn budgets are data in [route.json](route.json).
  * `check_vectors.py` checks them (see [README](README.md)).
* **Where the numbers come from.**
  * **Characters.** Hit Points, AC and level choices come from the builds lane's canonical builds ([../builds/vectors.json](../builds/vectors.json)). The cast names `brakka`, `wren` and `oska` are the party lane's ([../party/fixtures.json](../party/fixtures.json)). The checker confirms that each name means the same build and role.
  * **Turn vectors.** [vectors.json](vectors.json) is cited for the rule and today's status only. Its fixtures are isolated rule fixtures with their own values, named `fx_*` so they are never mistaken for this cast.
  * **SRD cross-checks.** SRD facts are cross-checked against the authority lane's examples ([../authority/data/examples.json](../authority/data/examples.json)): EX-03, 04, 05, 06, 07, 08, 09, 10, 11 and 16.
  * **Party contract.** The companion mechanics follow the party lane's proposed contract ([../party/contract.md](../party/contract.md), ids K-xx and A-xx). The checker re-reads its code anchors.

## Short hands-on route (for a future M2 runner)

* **No demo is playable today.**
  * An encounter refuses a second character (M2-PTY-01).
  * The hero cannot roll Initiative (Alert).
  * No companion can be bound (P-BIND-01).
* **This is a plan for the integrated M2 candidate.** The Owner plays the hands-on steps (**H**) by hand. Every other step (**S**) is delivered by scripted production Turns in the **same story**: real encounters, settlements and rests through the delivery path, not seeded XP. Totals reach level 2 only through the ledger.
* **The full 22-encounter route to level 5 below is not a manual requirement.** It is the automated witnesses' ledger, or an optional extended route.

| # | Step (route id) | When | Who plays | What the Owner does or checks | Choices and their prerequisites |
| --- | --- | --- | --- | --- | --- |
| 1 | **H** Create the hero; the GameMaster binds R and B (C1) | D1 07:00 | Owner, then a scripted bind | Create F to the build; see R and B listed as bound companions. | Fighting Style from the 4 offered (Great Weapon Fighting, which the build uses). Weapon Masteries: 3 of the weapons F is proficient with (Greatsword, Flail, Javelin). |
| 2 | **H** Ford ambush, rounds 1–2 (E1), then scripted to the end | D1 08:00 | Owner for F; the GameMaster for R, B and the foes | Play F's two turns and one Reaction (see the E1 tables). Then the scripted Turns finish the fight. Check the settlement: 200 XP, 66 each, 2 unpaid. | **Round 1:** Attack with the Greatsword (Great Weapon Fighting applies to its damage dice). Optionally, Second Wind as the Bonus Action, if F has lost HP (1d10 + 1; 2 uses). **Round 2:** either Shove goblin A Prone (an Unarmed Strike option; goblin A is Small and adjacent; it chooses a Strength or Dexterity save against DC 8 + 2 + 2 = 12), or Ready an attack on goblin C's approach (ALT-5). **Goblin C's turn:** if F's Reaction is unspent, take or decline the Opportunity Attack as goblin C leaves F's reach. After a Ready that fired, there is no Opportunity Attack. |
| 3 | **H** Short Rest (SR1) | D1 08:10 | Owner | See F's Second Wind use return if one was spent. Watch the scripted rest for B. | Spend Hit Point Dice one at a time (d10 + 2 each), only while F is below maximum HP. |
| 4 | **H** Exploration (X1) | D1 12:00 | Owner | F climbs the slick mill wall (M2-EXP-01). | None beyond the check. F is level 1, so Tactical Mind does not apply yet. |
| 5 | **S** Scripted: E2, LR1, E3, E4 | D1 13:00 to D2 11:00 | Scripted Turns | Check the totals: 166 after E2, 266 after E3, 299 after E4. At LR1, F gains Heroic Inspiration (Resourceful). | — |
| 6 | **H** Level offer refused (Q1) | D2 11:30 | Owner | The offer is refused: "Level 2 needs 300 Experience Points; this character has 299." | — |
| 7 | **S** Scripted: E5 | D2 14:00 | Scripted Turns | Check the total: 315. | — |
| 8 | **H** Level 2 (A2F); the GameMaster's A2R and A2B | D2 14:30 | Owner for F; scripted for R and B | Confirm F's `advance`: HP max 12 → 20, current HP unchanged, Action Surge and Tactical Mind gained. See R and B at level 2. | Hit Point method: fixed (6 + 2, as the build) or rolled (a d10 the player enters against the stored request). Rolling leaves the build's numbers. |
| 9 | **H** Reload (RS1) | D2 14:40 | Owner | Restart and compare: 315 XP each, levels 2 / 2 / 2, HP max 20 / 13 / 23, current HP unchanged, both companions still bound, E1–E5 each settled once. | — |
| 10 | **S** Scripted: LR2 | D2 21:00 | Scripted Turns | It starts 16 h after LR1 ended. | — |
| 11 | **H** Social: urge the hesitant Mage (S1) | D3 10:00 | Owner | F urges the Mage. The GameMaster's recorded judgment says the Mage is hesitant. | The GameMaster chooses the check, for example Charisma (Persuasion): F has Cha 8 and is not proficient, so the modifier is −1. The default DC is max(15, the Mage's Int 17) = 17; an override is recorded as such. **The outcome comes from the roll and is not set in advance.** On a failure, F may use Tactical Mind: expend a Second Wind use and add 1d10; the use is kept if the check still fails. A failed urging can't be repeated the same way for 24 h. |

* **What the runner records.** For each H step: the choices made, the rolls entered, the result shown, and whether it matched. RS1 counts as passed only if each sheet and settlement is unchanged after reload.

## Labels

* **Accepted** means an Owner decision as recorded, an ADR, or the bound release. The anchors below are validated in `route.json` › `accepted`.
  * **AC-1, policy B.** An encounter's XP is pooled, divided equally among the helpers the GameMaster identifies, and rounded down once. It was approved per the 8 December assignment and is recorded in `issue-15d-srd-playability.md`.
  * **AC-2.** Stat-block NPC companions are helpers when the GameMaster identifies them. Same source; unchanged by OD-M2-1.
  * **AC-3.** An interrupted Long Rest gives Short Rest benefits only after a fresh, uninterrupted hour. Relayed 11 December and recorded in the playability doc; there was no Owner text on #231 at the last check.
  * **AC-4, ADR-021 D8.** A Story has one owning account. The ruling keeps it.
  * **AC-5.** The Primal Knowledge standing hidden-check preference (ruling A). This is a Sojourner preference for a hero Barbarian. **It is not exercised here:** B is a companion, and its choices are the GameMaster's (contract K-06).
  * **AC-6, OD-M2-1** (27 December, as relayed). So far it is recorded only in the party lane's planning contract. The governing record is still pending (that contract's M-5).
* **The party lane's contract.** The details of how companions work (K-01 to K-15) come from that lane's contract. It is a **proposal** under review, not an accepted decision.
* **Proposed** means the route itself and every companion operation.
* **Today** uses the vector terms: `exact`, `guard`, `gap` and `decision`.
  * M1 is not accepted, so `exact` means code and a named test were read here. It is not acceptance.
  * The XP share and level-gain witnesses (M2-XPA-01, M2-LVL-01) run with AI rolls and a fixed HP gain.

## Party and story settings

| Id | Cast | Role and control | Build | L1 HP / AC / Speed | Today's blockers for the build (`route.json` › `today_blockers`) |
| --- | --- | --- | --- | --- | --- |
| F | `brakka` | **Hero**, the only player character, directed by the Sojourner. Dice under the story's `player_rolls`. | `m2b.fighter.human_criminal`: Human, Criminal, Alert, Great Weapon Fighting, Greatsword, Chain Mail | 12 / 16 / 30 | Initiative refused: Alert is an Initiative contributor (TB-ALERT, TB-CONTRIB). From Fighter 2, Tactical Mind is a check contributor, so F's checks are refused (TB-TACTICAL). |
| R | `wren` | **Classed companion**, run by the GameMaster. Its own sheet, XP and advancement. Backend dice; every choice is the GameMaster's. | `m2b.rogue.halfling_criminal`: Halfling, Criminal, Alert, Expertise in Perception and Stealth | 10 / 14 / 30 | Initiative refused (Alert). Sneak Attack refuses Finesse and Ranged attacks: every weapon R carries. |
| B | `oska` | **Classed companion**, as R. | `m2b.barbarian.orc_soldier`: Orc, Soldier, Savage Attacker, Greataxe, Unarmored Defense | 14 / 13 / 30 | Every attack refused: Savage Attacker is an attack contributor and is not exempted (TB-SAVAGE, TB-ATTACK). |

* **Dice.**
  * `player_rolls` governs the hero's dice only. The hero's rolled Hit Point gain at level 5 is a stored request that the player answers once, with 7.
  * A companion's dice are backend rolls (contract K-05, A-42). The route gives R's level-2 face as 1 and B's level-3 face as 4 because the builds do. Those faces are **illustrative**: if a live backend die differs, that companion's HP from then on differs from the build, and the route must be recomputed for it.
* **Encounters are illustrative GameMaster inputs.** Each XP value is valid only while it equals the XP its stat block prints. The checker reads each stat block; if one differs, the ledger is invalid.
* **Scripted GameMaster** (`CA-GM-SCRIPTED`). These are labelled script inputs:
  * the side and helper attributions;
  * Help's "final say" (EX-11);
  * the Mage's attitude;
  * the potion found at E2;
  * the time attestations;
  * every companion decision;
  * any use of passive Perception (decision HID-05).

## Creation (C1)

| Who | How | Level-1 choices (the builds) | Today |
| --- | --- | --- | --- |
| F, the hero | Story setup, as today | Human, Criminal, Alert. Fighting Style: Great Weapon Fighting. Weapon Masteries: Greatsword, Flail, Javelin. | The builds lane's product probe ([../builds/setup_probe.json](../builds/setup_probe.json), read, not re-run): the product's level-1 sheet checks give "no finding", and the edit path accepts the masteries and the Fighting Style. Only those checks are verified. No setup conversation and no full setup run is claimed. |
| R and B, the companions | The GameMaster's `bind_companion` in a delivered Turn, validated as setup validates the hero. It also records each companion's zero-HP treatment and starting holdings (contract K-01). | R: Halfling, Criminal, Alert, Expertise in Perception and Stealth, masteries Shortsword and Dagger. B: Orc, Soldier, Savage Attacker, masteries Greataxe and Handaxe, Rage 2. | **`gap`:** there is no in-play creation (P-BIND-01). The same probe finds no fault in either level-1 sheet. Zero HP is the GameMaster's choice per individual, recorded at bind with no default (contract K-13). This route records "like a character" (death saves) for R and B (`route.json` › `party`). |

## Itinerary

* **Times** are game times, written `D<day> hh:mm`.
* **Levels** are gained one at a time, only once the sheet's XP reaches the threshold, and outside any turn in progress. No award and no narration gains a level (M2-LVL-01). Current HP do not move.
  * The hero's level is the player's confirmed `advance`.
  * A companion's level is the GameMaster's `companion_advance` in a delivered Turn, with the GameMaster's picks (contract K-10; M2-CMP-02, `gap`).
* **Budgets.** Every pool is at most the SRD High XP budget × 3 at the party's lowest level (`gameplay-toolbox.md` 840–869, checked).

| Step | When | What happens | Today |
| --- | --- | --- | --- |
| C1 | D1 07:00 | Create the hero; the GameMaster binds R and B (see above). | Hero: the builds probe's level-1 sheet checks and edit-path checks pass. That is not a full setup. Companions: `gap`. |
| E1 | D1 08:00 | Ford ambush: 3 Goblin Warriors and a Giant Frog. See the turn and Reaction tables. | **Impossible.** An encounter refuses a second character (M2-PTY-01), and the hero cannot roll Initiative. |
| SR1 | D1 08:10 | Short Rest, 60 min. F regains a Second Wind use if one was spent. B, as its own rest subject, spends one Hit Point Die (d12 + 2) and regains 1 Rage. | Second Wind: `gap` (M2-SWD-01, EX-04). Hit Point Dice: `guard` (M2-RST-01, EX-07). A companion as rest subject: `gap` (M2-RST-04, contract K-11). |
| X1 | D1 12:00 | Exploration. F climbs the slick mill wall (M2-EXP-01). The GameMaster has R pick the cellar lock (M2-EXP-02). | F: `exact` (F is still level 1, before Tactical Mind). R's check is a companion operation, so `gap`. |
| E2 | D1 13:00 | Goblin camp: a Goblin Boss and 2 Goblin Warriors. The GameMaster has R Help B's attack (M2-HLP-03, EX-11). F uses Second Wind as a Bonus Action. A Potion of Healing is found. | Help: `gap`. Second Wind: `gap`. |
| LR1 | D1 21:00 | First Long Rest, 8 h, each member as its own subject. HP restored; B's spent Hit Point Die and Rage return. F gains Heroic Inspiration (Human Resourceful). | F's rest and Resourceful: `exact`. B's return of a spent Hit Point Die is refused by name (M2-RST-02 `guard`, EX-06). Companion rest: `gap`. |
| E3 | D2 09:00 | Wolf pack: a Dire Wolf and 2 Wolves. Afterwards F drinks the potion (2d4 + 2, capped at maximum HP). | As E1. Potion: `gap` (M2-POT-01). |
| E4 | D2 11:00 | Goblin scouts: 2 Goblin Warriors. Each total is now **299**. | As E1. |
| Q1 | D2 11:30 | The player opens the hero's level offer. It is refused: "Level 2 needs 300 Experience Points; this character has 299." The GameMaster cannot advance R or B either. | Hero: `exact`. |
| E5 | D2 14:00 | A Giant Frog in the reeds. Each total is now **315**. | As E1. |
| A2F, A2R, A2B | D2 14:30 | **Level 2.** F (the player): fixed HP, 12 → 20; Action Surge and Tactical Mind. R (the GameMaster): a backend die, illustrative face 1, 10 → 13; Cunning Action. B (the GameMaster): fixed HP, 14 → 23; Reckless Attack and Danger Sense. | F: `exact` (Fighter 2). R and B: levels admitted by the table, but the operation is a `gap` (M2-CMP-02). |
| RS1 | D2 14:40 | Restart the application; see the restart table. | Hero parts: `exact`. |
| LR2 | D2 21:00 | Long Rest, starting 16 h (57,600 s) after LR1 ended. The attestation names LR1. | `exact` (M2-RST-05). |
| S1 | D3 10:00 | Social: F urges the Mage, which the GameMaster judged hesitant (M2-INF-01). The GameMaster chooses the check. The default DC is max(15, Int 17) = 17. The outcome comes from the roll and is not set in advance. The Mage is never a threat, so it is never defeated and pays no XP. | `gap`: no default DC and no attitude. F's check is refused at Fighter 2 (TB-TACTICAL). |
| E6 | D3 14:00 | An Ogre at the bridge. Total 465. | As E1. |
| LR3 | D3 21:00 | Long Rest. | As LR2. |
| E7, E8 | D4 10:00, 15:00 | First a Goblin Boss with 4 Hobgoblin Warriors; then an Ogre, a Goblin Warrior and a Wolf. Totals 665, then 848. | As E1. |
| LR4 | D4 21:00 | Long Rest. | As LR2. |
| E9 | D5 10:00 | A Dire Wolf. Each total is now **914**. | As E1. |
| A3F, A3R, A3B | D5 10:30 | **Level 3.** F (the player) becomes a Champion: fixed HP, 28. R (the GameMaster) becomes a Thief: fixed HP, 20. B (the GameMaster) takes Path of the Berserker and Primal Knowledge (Animal Handling): a backend die, illustrative face 4, 29 HP, 3 Rages. B's hidden-check handling is the GameMaster's, not a Sojourner preference (K-06). | F and R: **refused**; neither class has level 3 in `REVIEWED_LEVELS`. The builds probe records the product's refusal: "Level 3 in this class brings fighter subclass, second wind, weapon mastery, which needs a choice or a sheet change this sheet cannot record yet." B: admitted by the table; the operation is a `gap`. |
| E10 | D5 15:00 | An Owlbear and an Ogre. Total 1,297. | As E1. |
| LR5, E11, E12, LR6, E13 | D5 21:00 to D7 10:00 | E11: a Hobgoblin Captain and 5 Hobgoblin Warriors. E12: an Ettin and a Wolf. E13: an Owlbear, a Bugbear Warrior and a Dire Wolf. Totals 1,697, 2,080 and 2,446. | As E1. |
| E14 | D7 15:00 | 2 Ogres and a Goblin Boss. Each total is now **2,812**. | As E1. |
| A4F, A4R, A4B | D7 15:30 | **Level 4.** F (the player) takes Grappler (Str +1 to 16) and Dagger mastery: 36 HP. R (the GameMaster) takes an ASI, Dex +2 to 19: 27 HP, AC 15. B (the GameMaster) takes an ASI, Str +1 and Con +1, which adds 1 HP for each earlier level, and Spear mastery: 42 HP, AC 14. | B: **refused** (ASI). F and R: **unreachable** (level 3 was refused). |
| LR7 … LR10, E15–E21 | D7 21:00 to D11 10:00 | Two encounters a day, with a Long Rest each night; the foes are in `route.json`. Totals 3,262, 3,762, 4,245, 4,745, 5,245, 5,728 and 6,228. | As E1. |
| E22 | D11 15:00 | An Ettin, a Dire Wolf and a Goblin Boss. Each total is now **6,728**. | As E1. |
| A5F, A5R, A5B | D11 15:30 | **Level 5,** Proficiency Bonus +3. F (the player) gains Extra Attack (EX-03); a player-rolled die, 7, gives 45 HP. R (the GameMaster) gains Uncanny Dodge and Cunning Strike: 34 HP. B (the GameMaster) gains Extra Attack and Fast Movement (Speed 40): 52 HP. | All **unreachable**. Fighter 5 and Rogue 5 are in `REVIEWED_LEVELS`, but no one reaches them. |
| LR11 | D11 21:00 | Long Rest. | As LR2. |
| RS2 | D12 05:10 | Restart. The hero and both companions continue at level 5 with 6,728 XP each. | Companions: `gap`. Levels 3–5: refused or unreachable. |

### XP ledger (three helpers every time; each share rounded down once per encounter)

The foes are illustrative GameMaster inputs. Each value is the XP its stat block prints (checked).

| Encounter | Defeated (SRD XP each) | Pool | High budget × 3 | Share | Unpaid | Each total |
| --- | --- | --- | --- | --- | --- | --- |
| E1 | 3 Goblin Warrior (50), Giant Frog (50) | 200 | 300 (L1) | 66 | 2 | 66 |
| E2 | Goblin Boss (200), 2 Goblin Warrior | 300 | 300 | 100 | 0 | 166 |
| E3 | Dire Wolf (200), 2 Wolf (50) | 300 | 300 | 100 | 0 | 266 |
| E4 | 2 Goblin Warrior | 100 | 300 | 33 | 1 | 299 |
| E5 | Giant Frog | 50 | 300 | 16 | 2 | **315 → level 2** |
| E6 | Ogre (450) | 450 | 600 (L2) | 150 | 0 | 465 |
| E7 | Goblin Boss, 4 Hobgoblin Warrior (100) | 600 | 600 | 200 | 0 | 665 |
| E8 | Ogre, Goblin Warrior, Wolf | 550 | 600 | 183 | 1 | 848 |
| E9 | Dire Wolf | 200 | 600 | 66 | 2 | **914 → level 3** |
| E10 | Owlbear (700), Ogre | 1,150 | 1,200 (L3) | 383 | 1 | 1,297 |
| E11 | Hobgoblin Captain (700), 5 Hobgoblin Warrior | 1,200 | 1,200 | 400 | 0 | 1,697 |
| E12 | Ettin (1,100), Wolf | 1,150 | 1,200 | 383 | 1 | 2,080 |
| E13 | Owlbear, Bugbear Warrior (200), Dire Wolf | 1,100 | 1,200 | 366 | 2 | 2,446 |
| E14 | 2 Ogre, Goblin Boss | 1,100 | 1,200 | 366 | 2 | **2,812 → level 4** |
| E15 | Ettin, Goblin Boss, Wolf | 1,350 | 1,500 (L4) | 450 | 0 | 3,262 |
| E16 | 2 Owlbear, 2 Goblin Warrior | 1,500 | 1,500 | 500 | 0 | 3,762 |
| E17 | Hobgoblin Captain, Owlbear, Goblin Warrior | 1,450 | 1,500 | 483 | 1 | 4,245 |
| E18 | 3 Ogre, 3 Goblin Warrior | 1,500 | 1,500 | 500 | 0 | 4,745 |
| E19 | Ettin, 4 Hobgoblin Warrior | 1,500 | 1,500 | 500 | 0 | 5,245 |
| E20 | 2 Hobgoblin Captain, Wolf | 1,450 | 1,500 | 483 | 1 | 5,728 |
| E21 | Owlbear, Ogre, Bugbear Warrior, 3 Goblin Warrior | 1,500 | 1,500 | 500 | 0 | 6,228 |
| E22 | Ettin, Dire Wolf, Goblin Boss | 1,500 | 1,500 | 500 | 0 | **6,728 → level 5** |

* **Helpers.** In every encounter the GameMaster names F, R and B as materially helping. A helper who dealt no damage still helps when named (AC-1).
* **Crediting.**
  * Each character helper is credited in the Turn's transaction with its own awarded event (contract K-09).
  * Today only the hero's total moves (M2-CMP-01, `gap`).
  * Only the hero's share reaches the Writer.
* **Budget level.** The budget uses the party's prospective levels. While levels 3–5 stay refused, the later encounters are above budget for the real sheets.
* **Sources.**
  * Each template is in `REVIEWED_TEMPLATES`.
  * The thresholds come from `character-creation.md` 666–690.
  * The share rule is witnessed for one character with two creature helpers (M2-XPA-01: 100 / 3 = 33, remainder 1).
* **No award skips a level.** No award crosses two thresholds.

### E1 turns, rounds 1 and 2 (one row per turn; Reactions are separate)

| Round | Who | Directed by | Action | Bonus Action | Move (ft used / budget) | Vectors and today |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | R | GameMaster (actor R) | Hide behind the wagon (DC 15) | none (no Cunning Action at level 1) | 25 / 30 | HID-01 `gap` (EX-10) |
| 1 | F | Sojourner | Attack: Greatsword, one attack | none | 30 / 30 | Great Weapon Fighting is exempt from the contributor refusal |
| 1 | goblin A | GameMaster | Attack: Scimitar on F | none | 10 / 30 | |
| 1 | goblin B | GameMaster | Attack: Shortbow | none | 0 / 30 | |
| 1 | goblin C | GameMaster | Dash | none | 60 / 60 | DSH-01 `gap` for the Sojourner; a creature's Dash is executed |
| 1 | B | GameMaster (actor B) | Attack: Greataxe | Rage, the GameMaster's choice (EX-05) | 30 / 30 | Attack **refused** (TB-SAVAGE) |
| 1 | frog | GameMaster | Bite; B is Grappled (escape DC 11) | none | 20 / 30 | |
| 2 | R | GameMaster (actor R) | Attack: Shortbow from hiding | none | 0 / 30 | HID-06 `gap`; Ranged attack refused by Sneak Attack |
| 2 | F | Sojourner | Attack: Unarmed Strike, Shove goblin A Prone (Shove needs no free hand) | none | 0 / 30 | SHV-01 `guard` (EX-09) |
| 2 | goblin A | GameMaster | Stands up (15 ft), then Attack: Scimitar on F | none | 15 / 30 | AEC-05 `gap` |
| 2 | goblin B | GameMaster | Attack: Shortbow | none | 0 / 30 | |
| 2 | goblin C | GameMaster | Attack: Scimitar on F, then moves away, **leaving F's reach** (and no companion's) | none | 30 / 30 | |
| 2 | B | GameMaster (actor B) | Escape the grapple (Athletics vs DC 11) | Extend Rage (`classes.md` 250–256: the Rage is still active on B's turn, and B makes no attack roll and forces no save this turn, so a Bonus Action extends it) | 0 / 0 (Speed 0 while Grappled) | GRP-04 `gap` |
| 2 | frog | GameMaster | Bite | none | 0 / 30 | |

**Reactions.**
* A creature has one Reaction until the start of its next turn. The checker keys this on the span between the reactor's own turns.
* Every move out of a reach must be answered. For the hero, the Opportunity Attack is taken or declined. For a companion, the move must cite M2-CMP-03, because today such a move is refused (the contract's A-44 hold).
* In E1, no foe leaves a companion's reach.

| Round | Reactor | During | Trigger | Use | Today |
| --- | --- | --- | --- | --- | --- |
| 2 | F, the Sojourner's decision | goblin C's turn. It comes after F's round-2 turn, so it spends F's Reaction until F's round-3 turn. | goblin C leaves F's reach without Disengage | Opportunity Attack, Greatsword | Weapon Opportunity Attack offered to the Sojourner (AEC-03 `exact`) |

## Rest path

| Rest | Gap since the last Long Rest ended | Benefits | Today |
| --- | --- | --- | --- |
| SR1 | n/a | B spends 1 Hit Point Die and regains 1 Rage. F regains 1 Second Wind use. | Hit Point Dice: `guard` (RST-01). Second Wind: `gap`. Companion subject: `gap`. |
| LR1 | none (first) | All lost HP; B's spent Hit Point Die; Rage and Second Wind; F gains Heroic Inspiration. | F's rest: `exact`. B's Hit Point Die return is refused by name (RST-02 `guard`, EX-06). Companion subject: `gap`. |
| LR2–LR11 | 16 h (57,600 s), each attested naming the previous rest | as LR1. **Heroic Inspiration duplicates:** if F still holds Heroic Inspiration when Resourceful grants it again, the new one is lost. F is the only player character, and it is never given to R or B (`rules-glossary.md` 869). | Spacing: `exact` (M2-RST-05). Losing the duplicate: `exact` (`test_rest.py::test_an_inspired_humans_duplicate_is_lost_unasked`). Exhaustion is never gained, so EX-16 does not apply. |

## Restarts (what must be identical after reload)

| Point | State | Today |
| --- | --- | --- |
| RS1 | Each sheet has 315 XP and level 2, with maximum HP 20 / 13 / 23 and current HP unchanged. Both companion registrations are open. E1–E5 are each settled once; a repeated claim is refused. | Hero: `exact` (M2-LVL-01, M2-XPA-01). Companions: `gap`. |
| During A2F | Under `player_rolls`, the hero's die request is stored as `pending` before any result. After reload the player enters the face against that one request. | `exact` for the hero's request (`test_sheet_advancement.py::test_a_player_rolled_die_is_requested_first_and_used_once`). |
| During A2R, A3B | A companion's level gain is one Turn. A refused or stale Turn writes nothing, and a backend die is drawn only after validation (contract K-10, K-12). | `gap` (M2-CMP-02). |
| During any Long Rest | The episode and its segment survive. A replayed step credits nothing. | `exact`, hero (`test_rest.py::test_the_episode_survives_reload_and_a_replay_credits_nothing`). |
| RS2 | The hero and two companion sheets at level 5 with 6,728 XP each, with every choice and both registrations recorded. | Companions: `gap`. Levels 3–5: refused or unreachable. |

## Alternative scenes (each separate; none enters the main ledger)

| Id | Scene | Expected | Today |
| --- | --- | --- | --- |
| ALT-1 | E1 with a stat-block companion (a Mastiff) also helping. Existing policy, unchanged. | 200 / 4 = 50 each, nothing unpaid. The Mastiff's 50 is a share row by its identity. It never advances and is never converted into a classed companion. | Creature helper and kill: `exact` (M2-NPC-01, AC-2). |
| ALT-2 | A Long Rest started at D2 19:00 | Refused: only 14 h have passed since LR1 ended. | `exact` (M2-RST-05). |
| ALT-3 | Pools summed before flooring | 316, which is wrong. The rule gives 315 (66 + 100 + 100 + 33 + 16). | Code floors per settlement. |
| ALT-4 | Round 2: the GameMaster has B attack the frog while Grappled, instead of escaping | An attack with no Disadvantage against the grappler | Refused before any die: Grappled (M2-GRP-05 `guard`) and Savage Attacker. |
| ALT-5 | Round 2: F Readies an attack ("goblin C comes within reach") instead of Shoving | On goblin C's turn the readied attack fires and uses F's Reaction. When goblin C then leaves F's reach in the same turn, F makes **no** Opportunity Attack. | `exact` (M2-RDY-01, AEC-03). |
| ALT-6 | Round 1: goblin A, after attacking F, moves away and leaves B's reach | The GameMaster decides B's Opportunity Attack; the Sojourner is never asked. | Refused today by name (M2-CMP-03 `guard`, the contract's A-44 hold). |
| ALT-7 | LR3 is interrupted after 70 min, then resumed | Short Rest benefits only after a fresh, uninterrupted hour since the resumption (AC-3) | `exact` for the hero (M2-RST-03). |
| ALT-8 | Round 1: a goblin hides with Nimble Escape | Hidden at its total; its next Scimitar attack with Advantage adds 1d4 | Hide: `gap`. Rider: `exact` (M2-HID-07). |

## Linked decisions

* **OD-M2-1: ruled.** One hero; GameMaster-run classed companions. Its governing record is pending (party contract M-5).
* **Settled in the party contract (§6), not Owner decisions.**
  * Zero HP (former OD-M2-2): the GameMaster's choice per individual, recorded at bind (K-13). The recommendation for a classed companion is "like a character"; this route records it for R and B.
  * Heroic Inspiration (former OD-M2-3, K-15): a companion's Resourceful grant is recorded on its sheet; only the hero expends it; a companion's duplicate may go to the hero when the hero lacks it, by the GameMaster's choice; a duplicate is given only to a player character who lacks it.
  * Neither companion in this route is Human, so no companion gains Heroic Inspiration here.
* **F 4: Grappler.** It depends on Grapple (M2-GRP-01 `guard`) and on Punch and Grab executing first (EX-08).
* **R 2: Cunning Action.** The GameMaster's Bonus Action Hide or Dash depends on M2-HID-01 and M2-DSH-01.
* **R 5: Uncanny Dodge.** A companion Reaction, decided by the GameMaster (contract A-17).
* **Passive Perception against Hide: HID-05.** The source leaves it to the GameMaster's judgment, captured as a scripted input (vector status `decision`). It is not an Owner question.

## As played by the M2 runner (`play.py --to-level-5`, C31)

The party lane's scripted runner plays this route in one story on the selected release. This section records where that play departs from the plan above; `route.json` and the ledger above are unchanged. Evidence and counts are in [../../m2-owner-play/README.md](../../m2-owner-play/README.md).

* **The Goblin Boss is never fought.** Its Redirect Attack is an M4 creature-Reaction gap, so an attack on it is refused before any die (kept as the E2-HOLD regression). E2 uses six Goblin Warriors (300 XP). E7, E14, E15 and E22 replace each Goblin Boss with a Dire Wolf worth the same 200 XP. Every pool, share and total above is unchanged.
* **E23 follows the ledger:** a road patrol (an Ogre and a Hobgoblin Warrior, 550 XP, 183 each) played by the level-5 party. RS2 therefore compares 6,911 XP each, not 6,728.
* **S1 is not played.** The product still has no typed default DC or attitude for the Influence check.
* **Level-1 skills as bound.** Skill picks come from the test builders' legal cohort (`m2_owner_sheets`), except where a cohort class pick would repeat another source's skill.
  * **F:** Acrobatics and Animal Handling (class); Sleight of Hand and Stealth (Criminal); Arcana (Human, Skillful); Athletics, Deception and History (Skilled). The build plans Athletics and Perception, Insight, and Arcana, History and Investigation.
  * **R:** Acrobatics, Athletics, Deception and Insight (class); Sleight of Hand and Stealth (Criminal); Expertise in Acrobatics and Athletics. The build plans Acrobatics, Deception, Investigation and Perception, with Expertise in Perception and Stealth.
  * **B:** Perception and Survival (class, the build's picks); Athletics and Intimidation (Soldier). The cohort's picks were Animal Handling and Athletics, which repeated the Soldier's Athletics. SRD 5.2.1 doesn't forbid the repeat, but it gains nothing (`playing-the-game.md` 474). The build's picks are on the Barbarian list (`classes.md` 23) and repeat nothing. So at A3, Primal Knowledge takes Animal Handling, as planned.
* **E6 exercises Relentless Endurance (G1, fixed).** The Ogre's Greatclub on full-HP B is resolved, not refused before any die. The foe's scripted dice make it a Critical Hit for 36, which drops B to 0. The GameMaster takes Relentless Endurance: B stays at 1 HP and the use is spent. LR3 restores it.
* **The Bugbear Warrior never attacks (G2, a kept limitation).** Its Light Hammer is refused as "prints mechanics not executed here". It is a creature special scheduled for M4. The party still fights and defeats the Bugbears in E13 and E21, and the E13 strike on R is the Owlbear's.
* **The Hobgoblin Captain:** on the party's attacks the GameMaster states `auras_in_range: []`, because Aura of Authority covers only the Captain's allies.
* **Not exercised:** Tactical Mind, Tactical Shift's half-Speed move, Fast Movement's Speed, Cunning Strike, a companion Opportunity Attack, and the browser mode of the extended route.

## What the Owner can exercise today

* **There are no companions today.** No in-play bind exists, so the Owner plays the hero F alone.
* **F cannot start any encounter:** its Initiative is refused (Alert). A stat-block companion cannot change that.
* **F can:**
  * make the X1 climb (before level 2);
  * see the 299 refusal, then gain level 2 from an XP award the GameMaster makes outside combat;
  * take Short and Long Rests with their spacing, and Resourceful's Heroic Inspiration, with a duplicate lost unasked;
  * go through the hero restarts above.
