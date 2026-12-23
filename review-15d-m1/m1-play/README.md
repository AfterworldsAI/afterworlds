# M1 playability: over-refusals and wrong answers on delivered routes

CRD Issue 15d (#231 M1). Branch `crd-15d/m1-playability-evidence` on
`4625fc4f` (recorded C26, manifest `15b-manifest-19`; adapter `15b-d20-26`
when these runs began, now `15b-d20-27` from `../m1-cert/`).
Unpublished and uncommitted. Nothing here is a row closure, a playable claim
or Owner acceptance.

Graphify refresh was skipped on instruction (parallel sessions, no graph
rebuild). Orientation used a probe on C26 (`.claude-pr/m1-play-scratch/probe.py`).

## Behaviour changes (runtime)

| # | Finding (source) | Before | Now | Code |
|---|---|---|---|---|
| 1 | **Unmade Weapon Mastery** (`classes.md`:262, :4727, :5570, :6345, :6974) | An attack with a weapon an unmade pick could cover rolled with no mastery (wrong answer). | Refused `MISSING_STATE` before any die, naming the class's choice, the weapon and "make the choice on the sheet first". A covered weapon, a kind the rule can't admit (a Barbarian's Longbow), and a complete choice play. After `mastery_legality.edited` adds the kind, the same attack rolls with its mastery. | `attacks._refuse_unmade_mastery`, called in `attacks._mastery` when the weapon is uncovered. It reads `mastery_legality.choices` (the sheet's own offer). |
| 2 | **Archmage / Vampire Familiar** conditional Charmed Immunity | Any damage refused, because the condition-immunity fact has no damage type, so it matched every type. | Damage plays, and a Topple on the Archmage resolves. The condition side now refuses Charmed by name in `condition_immune`, where it was silently ignored before. The preflight seams (`creature_attacks`:416, `creature_effects`:775) ask every imposed kind. No executable entry imposing Charmed was found: the Pirate's Enthralling Panache refuses first on its own unexecuted mechanics. So the condition side is witnessed at the seam only. | `defense.damage_responses`, `defense.condition_immune` |
| 2b | **Half-Dragon** GameMaster-selected resistance (sibling) | Any damage refused. | Refused only for a type in its vocabulary (Acid, Cold, Fire, Lightning, Poison). Bludgeoning and Slashing play. | `defense.damage_responses` |
| 2d | **Invisible Stalker's standing Invisible** (`monsters-A-Z.md`:10103, "has the Invisible condition"; bound C26 `CreatureConditionGrantFact`). Found in profile integration. | Attacks read recorded conditions only, so with no Invisible recorded a Club on the Stalker (and a creature's attack on it) rolled as if it were seen (wrong answer). | The attacks' shared condition reader (`attacks._conditions`, which serves both attack directions on the weapon and creature routes) reads a creature through `encounters._with_standing`, the existing standing view the Initiative roll already uses, imported locally. The Stalker's Invisible then refuses exactly as a recorded Invisible does: "invisible: sight that depends on a sense's range is not executable here", before any die. Nothing is stored. A recorded Invisible is not doubled. The attacker direction is witnessed at the reader: the Stalker's delivered Wind Swipe refuses earlier on its own unexecuted mechanics. Controls: a wolf, and a wolf with Invisible recorded, behave as before. | `attacks._conditions` (no other `encounters` edit) |
| 3 | **Legendary Resistance** (`monsters-A-Z.md`:75, "If the X fails a saving throw, it can choose to succeed") | Every save by all 32 holders refused. | Refused only when a die can fail the save (`1 + modifier < DC`) or it fails automatically. A natural 1 fails only an attack roll (`playing-the-game.md`:393). Delivered witness: a Str 8 Fighter 1's Topple (DC 9) on the Tarrasque. Death saves are unchanged and still refuse. The schema types only this override shape (`SaveOverrideTrigger` and `SaveOverrideOutcome` have one value each), and a test pins that. | `saves.prepare` (and the `overrides=` flag on `refuse_contributors`) |
| 2c | **Protective Magic** (`monsters-A-Z.md`:10715 Lich, :10817 Mage, :10912 Archmage: "casts _Counterspell_ or _Shield_ in response to the spell's trigger"; Shield: "hit by an attack roll", +5 AC "including against the triggering attack", `spells.md`:4913, :4918). Found in M1 review, reachable through item 2. | The Archmage's hits (newly, through item 2) and the Mage's and Lich's hits (already) dealt damage with Shield silently not offered (wrong answer). The creature route is reachable too: a creature's attack on the Archmage. | An attack roll (a character's weapon attack or a creature's attack) on a holder refuses `UNSUPPORTED_CAPABILITY` before any die: "the target's Protective Magic can answer a hit by this attack roll with a Reaction and is not executable here". The detail names no template, uses or Reaction state. **Silent** where no Reaction can answer: its Reaction is taken (the Turn's coordination), a condition bars Reactions (Incapacitated), it is dead, or its typed 3/Day are spent (Mage, Archmage; the Lich's use is unlimited). Damage with no attack roll (a save effect such as Acid Breath) is untouched. Unrecorded counters are held, because whether a use remains is unknown. | `prose_holds.HIT_REACTIONS` / `refuse_hit_reaction`, called in `damage.preflight` for a creature target when `attack` is set. **New dependency:** `attacks.prepare` takes `coordination` (both adapter calls pass it) and gives `reaction_spent` to `preflight`. |
| 4 | **Relentless Endurance** on a non-acting Orc (`character-origins.md`:323) | A Turn's second operation that could damage it refused outright. | Each later operation is preflighted on the Orc's HP minus the earlier operations' summed preflight bound. It refuses only when that sum could already drop the Orc, or when any earlier bound is unknown. **Seam-level:** the witness loads the second character through a rig loader. The production loader (`pipeline_wiring._make_rpg_subject_loader`) loads any character in the story, but whether play can create a story with a non-acting party character was not checked. **Limit:** the gate `spent >= current HP` ignores Temporary Hit Points, so it still over-refuses where they would absorb. It never under-refuses. | `orc.judging` (context collector) and the `service` Turn loop |

## Holds confirmed genuine (not lifted)

* **Champion Improved Critical** (`classes.md`:4793). C26 types only
  `ProgressionEntryFact` on it. Executing 19–20 needs a typed successor, so
  the hold cannot narrow before the die. **Every Champion 3+ weapon attack
  refuses**, naming only `improved_critical` (Superior Critical, level 15, is
  not gained). Witnessed to play: a Fighter 2 attack, the Champion's save and
  AC, and a wolf's bite on the Champion. Champion is the only Fighter
  subclass on C26 (checked on the index), and an unchosen subclass refuses
  too, so **every Fighter 3+ weapon attack in play refuses.**
* **Legendary Resistance** beyond the case above. It is the creature's choice
  after a failed save, with per-day uses, which is a new family.
* **Protective Magic: why the hold is template-keyed.** C26 types only the
  usage counter (`CreatureEntryUsageFact`, REACTION, 3/Day on the Mage and
  Archmage). The Lich's `reactions` component is prose-bound, and Shield's
  effect component is untyped (trigger and +5 AC). So the hold uses
  `prose_holds`' reviewed template table, read against that bound usage. A
  test pins the table to the bound facts and the pinned source lines. It is a
  hold, not an execution: Shield's +5 AC is not applied.
* **Unarmed Strike in the Attack action** remains refused by its own guard,
  so it witnesses nothing for item 1.

## Already safe (witnessed)

* **Paladin 2 / Ranger 2 style attacks.** Archery adds +2 on a Longbow shot
  and certifies `source:classes.<cls>.fighting_style`. Without the feat
  there is no +2. Nothing in `ATTACK_CONTRIBUTORS` is gained at level 2. The
  level gains themselves stay unadmitted (setup and sheet only).
* **Relentless Endurance, acting Orc.** It is offered after the dice
  (`test_relentless_endurance_c24`). Only non-acting Orcs went through the
  over-hold.

## Evidence (focused diagnostics only; not gates)

New: `tests/pipeline/rpg/test_m1_playability.py`, and
`tests/pipeline/rpg/test_m1_standing_attacks.py` (item 2d). Fixture updates:
`test_masteries._fighter` pads to a full choice (`pad=False` for partial),
and `test_weapon_attacks._fighter` gets 3 kinds it does not carry. One pin
moved: `test_c22_grant_runtime` "second hit on an orc" now asserts the
summed bound (40 HP rolls, 25 HP refuses).

### Runs

All runs used `scripts/run_focused_tests.py` (FOCUSED DIAGNOSTICS ONLY, no
coverage) on 22 December 2026.

After runs 1–4, three edits followed:
* a typing-only change to `service.py`;
* the ruff import sort in `defense.py`;
* a comment in `saves.py` (its logic is as run).

Runs 5–7 cover the files those edits touched, but runs 1–4 were not
repeated on the final source.

| Run | Files | Result |
|---|---|---|
| 1 | `test_m1_playability`, `test_masteries`, `test_weapon_attacks`, `test_c22_grant_runtime` | 201 passed |
| 2 | `test_magic_resistance`, `test_fighting_style_play`, `test_fighting_style_controls`, `test_relentless_endurance_c24`, `test_creature_attacks`, `test_creature_effects`, `test_rage_combat`, `test_shared_damage`, `test_retaliation` | 342 passed |
| 3 | `test_rest`, `test_sunlight_at_roll`, `test_troll_limbs`, `test_roll_source_certification` | 152 passed (18 min) |
| 4 | `test_saves`, `test_save_contributor_discovery`, `test_ac1_contributor_comparison` | 301 passed |
| 5 | `test_m1_playability` and the C22 Orc test, rerun after a typing-only change to `service.py` | 24 passed |
| 6 | `test_m1_playability`, `test_magic_resistance`, `test_relentless_endurance_c24`, `test_rage`, `test_rage_stored_boundary`, `test_relentless_persistent_rage`, `test_champion_c24`, `test_movement_conditions`, `test_prose_holds` | 420 passed, 1 failed (a wrong fixture entry in the new Charmed witness, since rewritten) |
| 7 | the rewritten Charmed witness, `test_turn_sequencing`, `test_adjudication_service`, `test_zero_hp_lifecycle` | 33 passed |
| 8 (item 2c, final source of `prose_holds`, `damage`, `attacks`, `adapter`) | `test_m1_playability`, `test_prose_holds`, `test_c22_grant_runtime`, `test_retaliation`, `test_created_creature_turns`, `test_ac1_contributor_comparison`, `test_creature_attacks`, `test_weapon_attacks` | 642 passed, 3 failed (the expected AC1 catalogue rows below) |
| 9 (same source; the two new witnesses added) | `orchestrator/test_created_creature_turn`, `test_multiattack_compositions`, `test_creature_reward_family`, `test_rage_combat`, `test_creature_effects`, `test_masteries`, `test_m1_playability` | 501 passed |
| 10 (item 2d, final `attacks`) | `test_m1_standing_attacks`, `test_standing_invisible`, `test_m1_evidence_certification`, `test_creature_attacks`, `test_weapon_attacks`, `test_m1_playability` | 205 passed |

* A first combined run of runs 1–3 was stopped at the 20-minute limit and
  is not evidence.
* Ruff and mypy are clean on the five changed source files, and on
  `prose_holds`, `damage`, `attacks` and `adapter` after item 2c. Black was run
  on changed files only.
* **Not run:** the full suite with coverage, `tests/services` (sheet tests,
  whose files are unchanged), `test_certification.py`,
  `test_srd_inventory.py`, pip-audit, detect-secrets and CI.

## For integration (not done here)

* **Pins and versions.** *Resolved:* `m1-cert` moved the adapter to
  `15b-d20-27` (manifest unchanged) and recertified.
* **Certification gap (item 1).** An uncovered attack by a mastery class
  now rests on that class's Weapon Mastery count (the refusal reads it),
  but that component is not added to the attack's `relied` templates.
  *Dispositioned by `m1-cert`:* an override refuses through the recorded
  choice's schema (tested), and a runtime certificate there was redundant.
* **Known limit (item 1).** An offered Opportunity Attack or Retaliation
  made with an uncovered weapon refuses its Turn before any die, like any
  attack. It was not witnessed separately.
* **AC1 catalogue** `tests/pipeline/rpg/ac1_contributors.json`:
  * `magic_resistance` finding text ("the Archmage's damaging routes refuse
    naming its conditional condition immunity") and the
    `legendary_resistance` note are now partly stale.
  * Its Balor/Third Roar (DC 20) case still refuses as before.
* **AC1 catalogue rows now contradicted by item 2c.** *Resolved by
  `m1-ac`* (a `protective_magic` row; `conditional_creature_defense[2]`
  spends the Archmage's uses; 269 passed). As found:
  * `creature_attack_reaction` case 2 (Archmage Club, `"expect": "silent"`):
    it now refuses naming Protective Magic.
  * `conditional_creature_defense` case 2 (Archmage `weapon_attack`,
    `silent`): it now refuses on Protective Magic. Use a holder whose uses
    are spent, or the seam, to keep witnessing the defense fix.
  * Run 8 confirms that `test_ac1_contributor_comparison` fails exactly
    these three tests until the catalogue moves:
    * `test_the_code_matches_the_reviewed_outcome`, parametrized on
      `conditional_creature_defense`;
    * `test_the_code_matches_the_reviewed_outcome`, parametrized on
      `creature_attack_reaction`;
    * `test_bypassing_the_conditional_defenses_is_reported`, whose bypass
      set now contains `conditional_creature_defense[2]`.
* **Changed behaviour, character targets (item 2c dependency).** A
  character's weapon attack on a *character* now passes that target's spent
  Reaction to `preflight`, as the creature routes already do. A spent
  Reaction no longer holds Retaliation, Cutting Words and similar Reactions
  there.
* **Item 2c details for review:**
  * **Witnesses.**
    * Delivered Turn: a Club on the Archmage refuses before any die, and
      with its uses spent the Turn rolls.
    * A Reaction taken in coordination is witnessed through
      `resolve_roll` and `require_supported`, not through a full Turn.
  * **Siblings reviewed.**
    * The Vampire Familiar and Half-Dragon (the other newly admitted
      targets) have no `reactions` component.
    * The one creature attack with no hit damage, the Roper's Tentacle,
      skips `preflight`. It refuses earlier on its own unexecuted mechanics.
    * `attacks.prepare` has no other callers.
  * **Not in `relied`.** The silent path reads the usage counter and the
    coordination's Reaction state, and neither is in the attack's `relied`
    templates.
  * **Over-refusal limit.** The hold holds every hit, including one that
    +5 AC could not turn. The holder may still cast Shield for later
    attacks.
  * **Secret information.**
    * A hidden creature attack was not tested for detail withholding.
    * Refusal versus silence itself reveals whether a Reaction or use is
      left.
  * **Decided: keep all three holds** (Archmage, Mage, Lich), on
    instruction. The Lich's hold rests only on the template table, since no
    typed fact exists. The Mage's and Lich's hits now refuse where they
    played before this PR.
* **M1 open, not touched (non-new optional Reactions):**
  * Parry ×7, Riposte, Whirlwind of Sand, Redirect Attack, Reflexive
    Antennae, Protection and Deflect Missile (the catalogue's
    `creature_reactions`), Split and Burst of Ingenuity;
  * Counterspell (by way of Protective Magic) against a character's spell;
  * Shield against Magic Missile.

  None of these routes was newly admitted by this PR.
* **Inventory rows to relink:** the `classes.*.weapon_mastery` rows,
  `monsters.mages.archmage`, `monsters.vampires.vampire_familiar`,
  `monsters.half_dragon.half_dragon`, `monsters.mages.mage`,
  `monsters.lich.lich` (Protective Magic hold), the 32 Legendary Resistance
  holders, `monsters.invisible_stalker.invisible_stalker` (item 2d) and
  `character_origins.orc/relentless_endurance`.
* **Stale docstring in a peer file:** *fixed* (`mastery_legality.py`:29–33
  now names the play guard).
* **Architecture doc:** *restated* in "M1 current status (playability
  evidence …)".
