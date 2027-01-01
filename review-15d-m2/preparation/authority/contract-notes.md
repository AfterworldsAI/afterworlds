# Proposed M2 contract notes (CRD Issue 15d, #231)

**Proposals only.** Nothing here is accepted, implemented or recorded, and none of it is acceptance credit. M1 is not accepted. The details, quotes, examples and test names are in [`data/readiness.json`](data/readiness.json); `tools/m2_probe.py --check` verifies them against the checkout. Ids: R-* readiness items and their derived readings (R-TM-1 …), P-* proposals ([`data/proposed-facts.json`](data/proposed-facts.json)).

## 1. Disposition review

What changed against the earlier plan:

| Item | Before | Now | Why |
| --- | --- | --- | --- |
| Elf and Tiefling at 3/5, Dragonborn and Goliath at 5 (`advancement.SPECIES_LEVEL_GRANTS`) | "guard"; P3-03 asked whether to keep refusing | **Over-refusal**, no guard credit. Admit the levels (P0-02). | Each grant is fixed by the recorded species choice and the level. Only its use needs M3 or an operation. |
| Paladin and Ranger levels | "No level gain is admitted"; P3-01 a scope decision | Admit nonspell advancement. Spell entitlements stay **unchosen** and casting refuses by name. | Deferring casting must not make a legal sheet illegal. Precedent: an unchosen subclass is legal and held only where it could apply (`checks.refuse_unchosen_subclass`). |
| Tactical Mind | "holders' checks refuse; scope not re-traced" | Traced: **every non-Initiative check of a Fighter 2+** refuses (R-TM) | `checks.py` `_beyond` excludes only Initiative. `ac1_contributors.json` says so. |
| Spending Hit Point Dice (P1-07) | "may avoid the Known Unknown" | A parameterless mechanical decision (15b-35) with fixed one-die options (R-HPD). Not a roll adjustment, and no parameter. | The source decides one die at a time, and the amount is rolled, not chosen. |
| Lay on Hands (P3-02) | "Owner decision first" | In M2 scope. Owner decision 27 Dec 2026: existing choices, any legal amount, separate 5-point Poisoned cure. | #231 and the Owner require all SRD content, and Lay on Hands is not a spell. The cure follows the source (§2). |
| Grapple/Shove size (P1-04) | "meets a Known Unknown" | The rule is settled by the source. The known-unknowns entry "Counterpart establishment outside transport" tracks only the validation widening needed to type it. | `rules-glossary.md:1499`, `:1501`: "no more than one size larger than you" |
| Inventory tags | "their tags should move", "reviewer re-tag" | **No re-tag.** M2 scope is defined by this plan. Mismatching tags are reported in `m2_rows_outside_probe` and left untouched. | The canonical inventory is not edited by preparation work. |

## 2. Recovery mechanics: two contracts, kept apart

ADR-015b has two distinct player-choice contracts:

| | Roll adjustment (Group 3, 15b-8…13) | Mechanical decision (15b-35) |
| --- | --- | --- |
| What it acts on | A pending roll, before or after it is rolled and before its outcome (the reroll amendment) | A sequence step, through a stored `MechanicalDecisionSnapshot` |
| What is chosen | A parameterless `option_id` on `PlayerRollInstructionView`. "V1 adjustment options are parameterless selections by stable `option_id`"; a typed parameter needs an ADR-015b amendment (15b-10). | One option of the snapshot. Validation: at least one option, unique `option_id`s, adapter approval of the decision kind ("no arbitrary option execution"), membership, and `decision_revision` staleness. Both read only the stored snapshot. |
| Revision | `instruction_revision` | `decision_revision` / `expected_decision_revision` |

`known_unknowns.md` ("Parameterized adjustments", lines 755–789) names a "typed `RollAdjustmentOption` extension". Its subject is a value the player supplies, such as a casting level or a variable resource amount, that a fixed `option_id` cannot carry.

Shared mechanics, as `sequence.py` implements them:
* Each roll and each answer is one append-only event under compare-and-swap; a stale or duplicate submission commits nothing.
* Effects stay provisional and settle once, at delivery (AC6).
* Resume replays recorded dice and re-serves the stored snapshot.

**Hit Point Dice (R-HPD): a parameterless mechanical decision.** "You can decide to spend an additional Hit Point Die after each roll" (`rules-glossary.md:1283`). After the finish is attested and `spend` is chosen:
1. Code rolls one die. It is a pending roll in a player-rolled story.
2. A mechanical decision offers `spend another (N left)` or `stop`.
3. Steps 1 and 2 repeat until `stop` or no die is left.

Each option is a fixed one-die spend and the amount is rolled, so no roll adjustment and no parameter is involved. An abandoned or failed sequence changes no Hit Points and spends no dice.

**Lay on Hands (R-LOH): in M2 scope, decided.** Owner, 27 December 2026 (final): "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned."

Source (`classes.md:5546–5550`, `playing-the-game.md:1205`, `rules-glossary.md:672`): pool 5 × Paladin level, refilled on a Long Rest; a Bonus Action touch on a creature (or yourself) restores any number up to the points remaining; 5 points may remove Poisoned and don't also restore Hit Points; Hit Points above the maximum are lost; a dead creature can't regain them.

M2 contract (parameterless mechanical decisions, 15b-35; no typed parameter, no ADR-015b amendment):
* **One use, one Bonus Action**, R points remaining before it. Everything settles once, at delivery.
* **Optional cure**: offered only when the creature is Poisoned and R ≥ 5 — `cure Poisoned (5)` / `no cure` / `do not use`. It costs exactly 5 and restores nothing.
* **Any legal amount**: `restore:1` … `restore:R'` (R' = R − 5 after a cure, else R), plus `restore none` after a cure. Each label shows the Hit Points actually gained, `min(N, max − current)`; the excess is lost, never banked.
* **No forced spend**: `do not use`, abandonment or failure spend no points and no Bonus Action. No points left refuses by name before any choice; out-of-set options are rejected.
* **Chooser**: the Sojourner for the hero; for a GM-run companion (OD-M2-1) the GameMaster names both choices in its adjudication, validated against the same set.
* **Atomicity**: pool revision compare-and-swapped at commit; resume replays accepted choices; a stale or duplicate submission commits nothing.

Future test vectors LOH-1…9 in `data/readiness.json`: exactly 5 poison-only, below 5, max 25 mixed, healing-only, declined, stale, insufficient, GM companion with resume, HP cap.

**M3, separate:** a generalized amount-entry contract (a typed parameter by ADR-015b amendment, e.g. upcast slot level) remains the Known Unknown "Parameterized adjustments". It must not change the M2 behavior above.

## 3. Progression with casting deferred (P0-02, P3-01, P3-03)

* **Species.** Admit character levels 3 and 5 for Elf and Tiefling and level 5 for Dragonborn and Goliath. Each grant is recorded at the gain. Which spell or use it is follows from `species.choice_ids` and the level, so the player makes no new choice. Its use refuses by name until M3 or its operation exists, so the once-per-Long-Rest use starts unspent.
  * Falsifier: a level gain that leaves the grant unrecorded, or any route that casts or activates one before M3.
* **Paladin and Ranger.** Admit levels 1–5 with their nonspell features. Prepared-spell and slot entitlements are recorded as unchosen. Play refuses only what they could reach (casting, Divine Smite, Hunter's Mark).
* **Existing sheets stay legal.** Lineage and legacy choices already recorded keep validating.
  * To verify before building: does creation record the lineage's spellcasting-ability choice (`character-origins.md:194`, `:339`)? If it does not, M3 adds it as an unchosen choice and does not invalidate the sheet.
* **Nonspell save DCs (R-CD-1, derived reading).** A Channel Divinity effect's DC is "the spell save DC from this class's Spellcasting feature", which is 8 + Charisma modifier + Proficiency Bonus. Compute it through that reference, with no casting prerequisite (no slot, no prepared spell, no casting operation), so it is never held for M3. At Paladin 1–5 no Channel Divinity effect forces a save: Divine Sense and Sacred Weapon have none.
  * Anchor check before a fact cites it: in the Markdown the sentence sits inside the "Breaking Your Oath" sidebar (`classes.md:5599`).

## 4. Highest-priority readiness

Full contracts, falsifiers and test lists are in [`data/readiness.json`](data/readiness.json). In summary:

| | Tactical Mind (R-TM) | Sneak Attack (R-SA) | Extra Attack (R-EA) |
| --- | --- | --- | --- |
| Today | Guard: every Fighter 2+ non-Initiative check refuses | Guard: a Finesse or Ranged attack by a Rogue refuses. Inventory: M1, `guarded_refusal`, 14 proofs | Guard: a second roll in one Attack action refuses |
| C27 reusable | Second Wind column (2,2,2,3,3); `feature_uses` family | `critical_damage` already doubles every damage die of the attack | `action_allowance` count 1 on `glossary.attack`; `movement_interleave` |
| Required data (C28) | `feature_uses` on Second Wind (existing family). One **new family**: a 1d10 added after a failed ability check, costing one use, refunded if the check still fails. | Column `sneak_attack` 1,1,2,2,3 (to 10 at 20). One **new family** or widened `ConditionalDamage`: d6s, once per turn, Finesse or Ranged, the weapon's type, Advantage **or** (a non-Incapacitated ally within 5 ft of the target **and** no Disadvantage), optional. | `action_allowance` count 2 on five components. A **schema widening**: a scope "the Attack action on your own turn" and an "instead of" reference. It must also hold 3 and 4 (Fighter 11, 20). |
| Runtime | A post-failure decision (use / keep), code-rolled 1d10, use expended only on success | Apply / decline after a hit and before damage; once-per-turn use; ally from #211 positions | Read the holder's allowance on its own turn; count per Attack-action instance before Action Surge |
| Hand-checked example | Fighter 2, DC 15, total 12 + 1d10 4 = 16: success, 1 of 2 uses left | Rogue 3, Dagger with Advantage, critical: 2d4 + 4d6 + Dex | Fighter 5: 2 rolls, a third refuses; Fighter 4: second refuses; Readied: 1 |
| Published tests that flip | 4 (incl. the M1 owner-play and published-release playtests) | 4 | none |
| Tests that must keep passing | 1 | 3 | 3 |
| Certificates | `difficulty_check`, `fixed_dc_check`, `tool_check`; `rest`. Not `contest` (R-TM-1). | `weapon_attack` | `weapon_attack`; check the shared allowance reader before claiming the other six `glossary.attack` consumers unchanged |
| Derived readings (not decisions) | **R-TM-1:** only an actual failed check, a total below its DC (`playing-the-game.md:190`). A generic contest defines only win or tie, so a loss is not offered; a check against an escape DC is. **R-TM-2:** on a visible failure the Sojourner chooses. On a hidden check there is no prompt: the preference set at Fighter 2 decides, and with none recorded the use is kept, never forced. **R-TM-3:** the GameMaster chooses for a GM-run companion (OD-M2-1, 15b-44). | **R-SA-1:** on a visible eligible hit the Sojourner chooses apply or decline. On a hidden result there is no prompt: the preference set at Rogue 1 decides, and with none recorded it is not applied. The GameMaster chooses for a companion. **R-SA-2:** "within 5 feet" comes from #211 geometry, identical with the map open or closed. A missing material fact uses #231's clarification path or a named refusal before any die. | none |

**Recertification scope.**
* All three items, and Second Wind, add certified inputs that no certificate lists today.
* `glossary.attack/attack_roll` is already an input of seven operations, and `critical_hits` of three.
* One C28 successor carries all of it.
* The flips in the M1 playtest tests change M1 acceptance evidence. They must land after M1 acceptance, in the integrated M2 candidate, never as a patch to M1.
