# #231 M1 combat completion (`crd-15d/m1-playtest-readiness`, base `6512ce5c`)

This is the combat engine slice of CRD Issue 15d, milestone 1.

* The binding is unchanged: the selected C24 (schema 36, projection
  `6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57`).
* No change is made here to the rules package, recording, manifest or adapter
  version, inventory or certification.
* Nothing is published or activated, and no inventory row closes.

## What changed

| Priority gap | Before (verified on `6512ce5c`) | Now |
| --- | --- | --- |
| Aura of Devotion isolation | The holder's Charmed save refused, but named only Aura of Protection (`found[0]`). A Sprite's Enchanting Bow charms on a hit with **no save**, so Aura of Protection cannot mask it. It applied `charmed` to a Devotion Paladin 7 and to an ally in the aura: a silent wrong answer | A save refusal names every relevant contributor (`saves.refuse_contributors`). A no-save condition on a holder of an untyped Immunity refuses before any die (`defense.refuse_feature_immunity`, via `condition_immune`). For an ally, the service's aura check asks the GameMaster which holders cover the hit's target; a covering Aura of Devotion refuses before any die, by name (`bystanders.condition_targets`, `check_auras(what=...)`) |
| Aura of Protection | Refused, bonus not executed. The holder's own save had no route witness | Still refused. C24 types nothing for the aura (`prose_bound`, no facts), so executing the bonus has no authority and needs a package successor. New witness: a Ghoul's Claw save on a Paladin 6 refuses before any die, naming it; a Paladin 5 rolls |
| Troll | Regeneration executed. Loathsome Limbs (`monsters-A-Z.md:17246`) was silent, dispositioned as an end-of-turn trigger | Guarded by a **Slashing cap** (`prose_holds.refuse_limbs`), before the die and again on the rolled hit. Slashing runs only on a Troll at its maximum with a bound under 15 (Critical Hit counted), so a turn's executed Slashing stays under 15 and the trigger cannot be reached. Damage of other types is never held by it. A second damaging operation on a Troll in one Turn needs a later turn (the service's `state_held` check, before any die). Over-holds are recorded below |
| Heroic Inspiration | Reroll and spending executed; Heroic Warrior's gain executed | No code change. Resourceful already executes (`rest._resourceful`), and its tests are now in the row's evidence: `tests/pipeline/rpg/test_rest.py` (`test_human_resourceful_gives_heroic_inspiration_in_the_same_record`, `test_resourceful_fails_safe_on_its_authority_and_state`) and `tests/ingestion/mechanical/test_rage_on_published_release.py`. The GameMaster's award has no route (see Residuals) |
| Mindless Rage (same defect family, found by the sibling audit) | A raging Berserker 6 hit by the Sprite's bow was charmed | Refused before any die, by name. A Berserker who is not raging is charmed |
| Aura of Courage (same family) | An Oni's Nightmare Ray (Frightened on a hit, no save) frightened a Paladin 10 and an ally in its aura | Refused before any die, by name, on the holder and on a covered ally. A Paladin 9, or a holder out of range, lets the ray run |

### Sibling audit

Defect family: a character's Immunity to a condition that another creature's
effect applies. Each row below gives its disposition and the mechanism that
admits it.

* **Hit riders** (`creature_attacks`): patched.
  * The pre-die check is `creature_attacks.py:410`. It covers the rider
    condition, the linked condition and the rider save's failure condition.
  * Resolution then calls `condition_immune` again at lines 1071, 1081 and 1102.
* **Save effects** (`creature_effects`): already safe.
  * The pre-die check at `creature_effects.py:767` covers each imposed condition.
  * `prepare_save` also carries the imposed conditions to
    `saves.refuse_contributors`.
* **Clause-borne Charmed/Frightened save effects**: masked, not silent.
  * Lamia Corrupting Touch, Doppelganger Unsettling Visage and Quasit Scare
    refuse before any die, for holders and non-holders alike. The reason is
    `... prints mechanics not executed here`.
  * Probe: `.claude-pr/m1-end-scratch/combat/clause_charm_probe.py`.
* **Rage entered earlier in the same Turn**: already safe.
  * `adapter.preview_effects` (`adapter.py:736`) applies it to the sheet that
    later preflights read.
* **Prone callers** (`attacks`, `falls`): unaffected. `CONDITION_IMMUNITY_FEATURES`
  maps only Charmed and Frightened.

Scans: `.claude-pr/m1-end-scratch/combat/charm_scan.py` and
`condition_scan.py frightened`.

* In the selected binding, the only creature *attacks* that apply these
  conditions with no save are the Sprite's Enchanting Bow (Charmed) and the
  Oni's Nightmare Ray (Frightened).

### Loathsome Limbs: why a cap

* **The earlier rule deadlocked.** It held damage that could leave a damaged
  Troll Bloodied, so a party could chip a Troll to about 59 and no further.
* **The cap cannot deadlock.** Damage of other types always runs. Tests in
  `test_regeneration.py::test_loathsome_limbs_caps_slashing_and_never_holds_other_damage`:
  * 14 Slashing from maximum, then 60 Bludgeoning into Bloodied, runs.
  * 15 Slashing from maximum refuses.
  * Slashing on a damaged Troll refuses.
  * A hit whose Slashing is a secondary part refuses at resolution.
* **Creature attacks** check every damage term before the die, against the
  whole hit's bound.

## Starting findings verified against the code

* **A dying Champion 10** in an encounter is refused at turn start, before the
  death save.
  * The refusal names **Indomitable** (Fighter 9: a death save is a saving
    throw), not Heroic Warrior. The refusal is precise.
  * Heroic Warrior's dying turn stays masked until Indomitable executes (M2).
* **Holy Nimbus** (Paladin 20) and **Survivor** (Champion 18 death save) were
  masked by Aura of Protection and Indomitable. The refusal now names them too.
* **`superior_defense[0]`** is the only applicable-silent case left (an
  unoffered optional activation; M4 proposed).
  * `damage_side_effects[0]` damaged the Shield Guardian itself, which Bound
    never changes, so it is now `inapplicable`.
  * The real Bound and Confer Fire Resistance paths are recorded as
    `not_probed`, with the obstacle (see Residuals).
  * No M1 priority row is silent.

## AC1 catalogue

**Totals:**
* 94 rows (+1, `loathsome_limbs`).
* 309 hits, unchanged. `monsters-A-Z.md:17246` moves from `-end_turn` to the
  new row.
* 302 cases (+22): 43 executed, 111 refused naming the contributor, 6 refused
  by another named refusal, 142 silent.

Cases are appended, so controls that address them by index keep their meaning.
Some were relabelled in place:
* `damage_side_effects[0]` is now inapplicable.
* `loathsome_limbs[1]`, Bludgeoning on a damaged Troll, is now
  inapplicable/silent.
* `loathsome_limbs[3]` (16 Slashing from maximum) and `[6]` (a Longsword on an
  unhurt Troll) are now applicable/refused, since later damage that turn could
  complete the trigger.

Changed expectations:
* `aura_of_devotion[0]`, `holy_nimbus[0]` and `survivor_defy_death[0]` go from
  `refused_other` to `refused_naming`.
* `regeneration[4]` gains its route's bound (`most: 6`).

**Over-holds recorded with finding and owner** (inapplicable, `refused_naming`):
* `loathsome_limbs[7]`, plus three that were already there.

**New controlled negatives:**
* `test_dropping_aura_of_devotion_is_reported`. With Aura of Devotion dropped
  from the save contributors, the Charmed save still refuses through Aura of
  Protection but stops naming it (reported). With its Immunity also dropped,
  the Sprite charms the holder and the ally (reported as omissions).
* `test_bypassing_loathsome_limbs_is_reported`.

## Residuals (open; owners)

* **Aura of Protection's bonus, and Aura of Devotion's and Aura of Courage's
  Immunities** need typed facts in a reviewed successor (package and recording
  owners).
* **Ally-path relevance.** For a *forced save*, the aura check still uses every
  aura (`AURAS`), not only those relevant to the save's ability and condition.
  * While Aura of Protection refuses, this changes nothing.
  * Once it executes, an ally's non-Charmed save with a Devotion Paladin in
    range would over-refuse.
  * The refusal now names the auras it used.
* **Loathsome Limbs over-holds** for want of a per-turn Slashing record. This
  matters for playtests.
  * A d8 or larger Slashing weapon never runs against a Troll: the bound counts
    a Critical Hit.
  * A d6 Slashing weapon runs only with a modifier of +2 or less.
  * After any damage, all Slashing is held until the Troll regenerates to its
    maximum.
  * A second damaging operation on a Troll in one Turn needs a later turn.
  * Owner: `#231` combat engine (an M2 successor's per-turn record). Executing
    the trait also needs limb, Exhaustion and use state, and creation of the
    Troll Limb.
* **Bound and Confer Fire Resistance** are nonparticipant effects on another
  subject's damage, and no state or GameMaster fact names a wearer or rider.
  * The `auras_in_range` contract (`models/rpg.py:686`) does not cover them,
    and guarding them needs a GameMaster fact. That is a prompt-contract change
    for the orchestrator owner; it was not built here.
* **Heroic Inspiration, the GameMaster's award** (`playing-the-game.md:423`,
  prose under C24): no proposal, prompt field or operation awards it.
  * A route needs a prompt-contract and manifest change, which belong to the
    orchestrator and certification owners.
* **Prompt wording.** The aura check's MISSING_STATE message now says what the
  aura changes: "cover this save" or "cover this condition, in auras_in_range".
  * The prompt contract should tell the GameMaster that `auras_in_range` also
    answers a no-save condition on an ally (orchestrator / prompt-contract
    owner).
* **Inventory links to add** (inventory owner):
  * The new AC1 node IDs.
  * The Resourceful tests above, for
    `glossary.heroic_inspiration/heroic_inspiration`.
  * `monsters.troll.troll/traits` for Loathsome Limbs.
  * The runtime behaviour of `saves`, `defense`, `bystanders`, `service`,
    `prose_holds` and `damage` changed, so their linked evidence is
    invalidated. The inventory owner reruns it.
* **Version bumps.** Any adapter or manifest version bump for these runtime
  changes is the certification owner's call.

## Turn witnesses (orchestrator + the real adjudication pass)

`tests/pipeline/orchestrator/test_m1_contributor_turns.py`:
* `test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die`
  (`aura-of-devotion`, `mindless-rage`): no die, no sheet revision, no audit row.
* `test_a_longsword_on_a_troll_and_loathsome_limbs`:
  * `[longsword-bloodied]` and `[longsword-unhurt]` are refused before any die,
    by name.
  * `[sickle-unhurt]` (at most 8 + modifier on a Critical Hit) is rolled by the
    pass.
* `test_a_paladin_6_is_charmed_by_the_same_turn`: the pass rolls and records
  the rider.

The positive controls stop at commit, because this rig never stores the foe
creature (a condition names it as referent, and its Hit Points must be stored).
That is a fixture limit, so those controls assert that the pass rolled, not
that the Turn was delivered.

`tests/pipeline/rpg/test_prose_holds.py::test_a_second_hit_on_a_held_target_needs_a_later_turn`
now includes a Troll. It runs through the service with real proposals.

## Test adjustments

`tests/pipeline/rpg/test_regeneration.py`:
* The drops that only witness Regeneration now use Bludgeoning, because Slashing
  on a damaged Troll is now held by Loathsome Limbs. Slashing was incidental to
  these tests:
  * `_down`;
  * "reduced to 0" and "damage at 0";
  * the independent marks;
  * the typed-hold preflight.
* The held Slashing variant has its own test,
  `test_slashing_that_can_set_up_loathsome_limbs_is_held[5|0]`, before the die
  and at resolution.

## Runs (focused diagnostics only, `venv/Scripts/python.exe`)

Earlier runs (baseline, then under the superseded Bloodied rule):
* Baseline on `6512ce5c`: `test_ac1_contributor_comparison.py`, 205 passed.
* 22 files under the superseded rule: 2082 passed, 20 failed (the Troll
  Slashing drops). That evidence is stale.

Final runs, after the Slashing cap and the last catalogue edits:

1. **Combat units, 15 files: 1055 passed.**
   * AC1 comparison, prose holds, Regeneration, Undead Fortitude.
   * Save discovery, shape negatives, creature rewards, created creature turns.
   * Multiattack, creature attacks, creature effects, Rage combat.
   * Weapon attacks, creature clauses.
2. **Orchestrator Turns: 63 passed.**
   * M1 contributor, relentless-fall, created-creature and falls C24 Turns.
   * Rerun after renaming a parametrize argument that shadowed the `rolled`
     fixture.
3. **Published-release tests: 904 passed.** Undead Fortitude/Troll on the
   published release, and subclass refusal at authority seams.
4. **Certification and Resourceful: 502 passed.** `test_certification.py`,
   `test_rest.py`, and Rage on the published release.
5. **Lint and types: clean.** Ruff on every changed file, and mypy (strict
   config) on the six changed source files.

The AC1 probe-versus-catalogue diff
(`.claude-pr/m1-end-scratch/combat/diff_all.py`) reports no mismatches.

Not run: the full suite, coverage, pip-audit, detect-secrets, CI and Codex
review. The inventory's linked-evidence check was not run here; the inventory
owner reruns it. Graphify refresh was denied by the session's permissions.
Peers were editing the same worktree during these runs.
