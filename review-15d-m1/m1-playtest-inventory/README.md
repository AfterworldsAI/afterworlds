# CRD Issue 15d (#231) M1 playtest readiness: inventory rebind and transitions

Branch `crd-15d/m1-playtest-readiness`, base `6512ce5c` (#253 merged). This is
evidence, not acceptance. No row is `playable` and no M1 exit is claimed.
`inventory.json` is **not written yet**; only the real run below writes it.
Nothing is committed, published or activated.

## Scripts

* `playtest_refresh.py`: the reviewed data, no logic. It holds:
  * the version and exclusion change;
  * `NOTE_EDITS`, `APPENDS`, `ADDED` and `TRANSITIONS`;
  * `AC1_NEW`, `AC1_CONTROLS_NEW`, `AC1_CONTROLS_UNLINKED` and `AC1_OPEN_CHANGED`;
  * `NEGATIVES` and `UNLINKED`.
* `refresh.py`: the tool. Its rules are in the module docstring.
  * Its input is always `6512ce5c`'s inventory (`git show`), plus the working
    AC1 catalogue. Reruns are reproducible, and catalogue edits are picked up.
  * It imports the #253 and C24 tools (`protections_refresh`, `c24_refresh`,
    `migrate`) without changing them.
  * It refuses to refresh a row that carries no proof. It mints no proofs.
    This is a scope choice made here, not a tool limit: the C24 migration
    minted them (`../m1-combat-contributors/inventory/migrate.py:284`).
  * A proved row whose linked AC1 key gains a control gets the derived AC1 ID,
    and may change for that alone. This relaxes the phase-2 rule, which
    required "a refresh target", to "carries a proof".
  * A control of an unlinked key must stay unlinked.
* `tests/pipeline/rpg/test_srd_inventory.py`: the pinned guarded set gains the
  three transitioned rows. It fails until the real run writes the file.

## Commands

```powershell
venv\Scripts\python.exe review-15d-m1/m1-playtest-inventory/refresh.py --dry      # structure only, writes nothing
venv\Scripts\python.exe review-15d-m1/m1-playtest-inventory/refresh.py --collect  # every linked ID collects, writes nothing
venv\Scripts\python.exe review-15d-m1/m1-playtest-inventory/refresh.py            # real run: all 1279 linked IDs, checks, writes
```

The real run carries **no** evidence. The runtime of `saves`, `defense`,
`damage`, `bystanders`, `service`, `prose_holds`, `falls`, `fiend`, `grants`
and others changed since `6512ce5c`, so every linked ID runs once
(`inv.run_evidence`).

It writes only if all of these hold:

* every ID passes;
* `inv.check` against `6512ce5c` is clean;
* the `6512ce5c` inventory fails against the new header (the stale control);
* `inventory.json` did not change during the run.

## Results here (18 December 2026; structural only)

All runs used `venv/Scripts/python.exe`, with `afterworlds` imported from this
worktree's `src`.

| Run | Result |
|---|---|
| `--dry` (final data) | Header `15b-d20-21` / `15b-manifest-17`. **30 rows touched.** Linked IDs 1113 → **1279**. The stale control fails as required. Dispositions: **89 `guarded_refusal`, 5714 `open`**, 5803 rows, id set unchanged. Wrote nothing |
| `--collect` (earlier data, 1224 IDs) | All 1224 collect. **Not rerun** for the 55 IDs added since, as directed. The real run refuses if any is absent |

The earlier `--dry` refused undeclared injected evidence. That is resolved
below.

**Not run:**

* the real refresh;
* the linked suite;
* `test_srd_inventory.py`;
* `--collect` on the final 1279 IDs;
* every other gate.

## Header and generated fields

* `adapter_version` `15b-d20-20` → `-21` and `manifest_version`
  `15b-manifest-16` → `-17`. Every proof is rebound to them. The other binding
  keys were checked to be unchanged.
* One exclusion changed. "...Slow Fall outside a tracked encounter" now reads
  "...Slow Fall; Slow Fall where the Turn's other records take the mover's
  Reaction".
* **No generated row field moved.** `certificate_inputs` reads `MANIFEST`
  only, and no operation's governing set moved (`../m1-playtest-cert/`).
  * The fall pins (`capability.FALL_RULES`: `fall`, `fall_damage`,
    `slow_fall_reaction`) are therefore invisible to the inventory's
    certificate inputs.
  * The notes of the fall, Slow Fall and Ring rows state them instead.
  * Showing them as generated inputs would need an `srd_inventory.py` change.
    That was not made here (non-blocking gap).

## Row transitions (`open` → `guarded_refusal`): exactly three

Each recorded reason says that no applicable case is silent and that the row is
not playable. The tool refuses unless the changed dispositions equal this set
exactly.

| Row | Supported claim (witnesses) | Clauses still open (named in the note) |
|---|---|---|
| `classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion` | <ul><li>Paladin 3-6 saves.</li><li>From Paladin 7, the Charmed save names Aura of Devotion (AC1 case 0).</li><li>A no-save charm on a Paladin 7 holder fails the delivered Turn closed before any die; a Paladin 6 is charmed.</li><li>An ally named in the aura is refused (AC1 case 5).</li><li>Unchosen-subclass Paladin 7 bystander refuses (`test_unchosen_subclass_play`).</li><li>AC1 control `test_dropping_aura_of_devotion_is_reported`.</li></ul> | <ul><li>The Immunity is not executed.</li><li>The ally refusal is seam-only.</li><li>Over-refusal risk once Aura of Protection executes.</li><li>Clause-borne charms are refused first by another refusal.</li><li>Range is not checked against the map (#211).</li></ul> |
| `classes.paladin.aura_of_protection/aura_of_protection` | <ul><li>Refused before any die wherever it could change a save: allies, death saves (delivered Turn) and the holder's own save (AC1 cases 0-1 and 7-8).</li><li>Out of range and Paladin 5 roll.</li></ul> | <ul><li>The bonus is not executed.</li><li>The holder's own save has no delivered-Turn node.</li><li>Map range (#211).</li></ul> |
| `monsters.troll.troll/traits` | <ul><li>Regeneration executes.</li><li>Loathsome Limbs is guarded by a Slashing cap before any die (delivered Turns, `test_regeneration`, `test_prose_holds`).</li><li>AC1 `loathsome_limbs` and its bypass control.</li></ul> | <ul><li>Loathsome Limbs is not executed.</li><li>Accepted over-holds: d8+ Slashing never runs; d6 only at +2 or less; all Slashing is held after any damage; a second operation needs a later turn.</li></ul> |

**Conditional.** The Troll flip rests on
`test_the_code_matches_the_reviewed_outcome[loathsome_limbs]` passing in the
real run. If any linked ID fails, nothing is written.

**Not transitioned:**

* **Heroic Inspiration stays `open`.** The GameMaster's award has no route and
  no refusal witness.
* **The Shield Guardian's traits stay `open`.** Spell Storing is neither
  executed nor refused.
* **Superior Defense stays `open`.** It has no proof (see blockers).

## Changed rows (30)

### Phase 2 (22 rows)

**Note edits and links:**

* Slow Fall executes in a tracked encounter. The stale "Superseded…" sentence
  was removed: the catalogue's finding is gone, so its swapped AC1 sentence no
  longer carries it.
* `glossary.falling/fall_damage`: the `FALL_RULES` certification, the path-2
  delivered witness and the release check.
* Ring: the fall set is certified under the Ring.
* Gift of the Protectors: path 2.
* Defensive Tactics: a delivered Scimitar attack.
* Thaumaturge and Magician: the stale Order note is repaired, and the
  `order_roles.py` tests are linked.
* Heroic Inspiration: Resourceful.

**Appended witnesses:**

* Dwarf;
* Shadowy Form;
* Monk Unarmored Defense;
* Stroke of Luck;
* Goliath;
* Mindless Rage;
* Fast Movement and Unarmored Movement.

**AC1 sentence swaps only:** Aura of Courage, Holy Nimbus (`holy_ward`) and
Survivor (`defy_death`).

### Phase 3 (8 new rows, plus 4 rows changed again)

The 8 rows new to the list are:

* the Shield Guardian;
* Dark One's Blessing;
* the four Champion rows (Remarkable Athlete, Heroic Warrior, Heroic Rally and
  Improved Critical);
* Studied Attacks;
* Superior Critical.

These phase-2 rows changed again:

* `glossary.falling/fall_damage`;
* Aura of Devotion, which gains its unchosen-subclass sentence and 2 IDs;
* Slow Fall, which loses the stale sentence and gains its new AC1 control;
* Holy Nimbus and Defy Death, whose stale notes were fixed.

**Stale "no witness isolates it" sentences replaced.** The final AC1 sentences
for Superior Critical, Holy Nimbus (`holy_ward`) and Defy Death now say
"refused before any die, naming it". That contradicted each note's "Open: no
witness isolates it / reached through Indomitable first". Each note now says
that the AC1 cases name it, and that the row stays `open` pending the
disposition review. **They are not transitioned** (see blockers).

* `monsters.shield_guardian.shield_guardian/traits` (stays `open`).
  * Its stale "Open: Bound … neither executed nor refused" is replaced: Bound is
    now **guarded, not executed**.
  * It refuses on the weapon, creature-attack, save-effect and fall routes.
  * Its inapplicable cases are named.
  * Its open clauses are named:
    * Bound itself;
    * Spell Storing;
    * the route-wide 60 ft over-refusal;
    * a guardian on another map;
    * one list per operation, so an area effect refuses as a whole;
    * a guardian created between prepare and commit is not seen;
    * the GameMaster's statement.
  * Linked: 18 `test_shared_damage` IDs, the loader test, the wiring test and
    12 `test_shared_damage_fall_turn` IDs.
* `glossary.falling/fall_damage`.
  * An appended sentence covers Bound on a damaging fall, with the
    over-refusal named.
  * Linked: 11 shared-fall IDs (the same ones as on the Guardian's row). **Guardian falls checked**:
    * refused before the die, unnamed;
    * coarse or undetailed routes are asked;
    * the Ring and off-map cases land;
    * the opportunity-triggered move refuses.
* `classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing`.
  * The **fiend guard is checked**: an unchosen-subclass Warlock 3+ is a
    possible bystander holder.
  * It refuses before any die when the field is unstated or names that Warlock.
  * It rolls when stated elsewhere, when the hit cannot drop, or at Warlock 2.
  * A multi-operation drop needs a later turn.
  * With unresolved authority, a Warlock 3 refuses. That is the only level
    witnessed; the peer's "any level" is not claimed.
  * Its open clauses are named:
    * no delivered Turn;
    * no real-database read;
    * no multi-operation Turn naming the Warlock;
    * no Warlock recording another class's subclass.
  * Linked: 8 IDs plus the gain-levels test.
* `classes.fighter.champion.remarkable_athlete/remarkable_athlete`.
  * A Fighter 3 with no subclass refuses Initiative and points to the repair.
  * A Fighter 1-2 rolls plain. A recorded Champion has Advantage. A class
    feature recorded as the subclass is refused.
  * `test_subclass_pick`: the repair offers the Champion, then Initiative has
    Advantage.
* `classes.fighter.champion.heroic_warrior/heroic_warrior`.
  * The Fighter 10 turn start in combat is refused.
  * `test_subclass_pick` records the hidden-turn preference with the pick.
* `classes.fighter.champion.survivor/heroic_rally`: a Bloodied Fighter 18 is
  refused.
* `classes.fighter.champion.improved_critical/improved_critical`: the attack
  contributors refuse at the seam, and Armor Class reads. No delivered attack
  is linked, and the note says so.
* `classes.fighter.studied_attacks/studied_attacks` and
  `classes.fighter.champion.superior_critical/superior_critical`: final AC1
  sentence swaps. Studied Attacks also gains its new control.

### Final AC1 catalogue integration

* **Re-diffed against `6512ce5c`.** Added key: `loathsome_limbs`. No keys were
  removed. 8 linked sentences changed, and each is swapped automatically.
* **New controls:**
  * `test_dropping_aura_of_devotion_is_reported`, linked;
  * `test_bypassing_loathsome_limbs_is_reported`, linked;
  * `test_dropping_studied_attacks_is_reported`, linked;
  * `test_the_encounter_slow_fall_turns_on_the_read`, linked to Slow Fall;
  * `test_bypassing_shared_damage_is_reported` and
    `test_bypassing_superior_defense_is_reported`, **not linked**, because
    their keys are unlinked (`AC1_CONTROLS_UNLINKED`, enforced).
* **Unlinked reasons rewritten** (`AC1_OPEN_CHANGED`):
  * `damage_side_effects`: refused, not executed. The Guardian's row links the
    witnesses. The Nightmare's row has no proof.
  * `superior_defense`: no proof to link.

## Controls separated from proof

No check was weakened.

* **`NEGATIVES` (18, unchanged since phase 2), with reasons.** These are the
  injected fall-certification override and removal tests and
  `test_dropping_aura_of_devotion_is_reported`.
  * They stay linked as controls.
  * The policy still refuses any row proved by negatives alone.
  * The tracer named no new injected ID among the phase-3 links.
* **Monkeypatch AC1 controls.** These are the drop and bypass controls for
  `loathsome_limbs` and `studied_attacks`, and the Slow Fall read.
  * The tracer does not flag them, because they edit no index. They are linked
    as AC1 IDs, as the 14 earlier `AC1_CONTROLS` were.
  * `d.MUTATION_CONTROLS` holds none of those.
  * So the negatives-alone check counts them as linked evidence. No row rests
    on them: each such row also links
    `test_the_code_matches_the_reviewed_outcome[key]` and its own witnesses.
* **`UNLINKED` (8, stated):**
  * the untyped (C23) Order bonus and older-binding role tests;
  * the `[bypassed]` halves of the two fall bypass controls;
  * `test_shared_damage::test_dropping_the_table_entry_lets_covered_damage_run_silently[*]`,
    a bypass control;
  * `test_unchosen_fiend_bystander::test_unloaded_it_would_be_silently_omitted`,
    a bypass control;
  * `test_unchosen_subclass_play::test_a_binding_stating_no_subclass_plays_as_before`,
    which uses a binding not in C24's shape;
  * `test_unchosen_subclass_play::test_only_a_check_the_feature_reaches_refuses`,
    a seam probe with Tactical Mind's hold patched out. No Fighter 2+ check
    reaches it in play.

## Stale links and stale text

* **Stale linked IDs: none known.**
  * The 1224 phase-2 IDs collected.
  * Of the 55 phase-3 IDs, 53 match this session's `pytest --collect-only`
    output of the peer files exactly (`collect_peer.txt`, checked by script).
  * The other 2 are `test_dropping_studied_attacks_is_reported` and
    `test_the_encounter_slow_fall_turns_on_the_read`. They are checked against
    their `def` lines only.
  * None of the 55 was rerun through `--collect`.
* **Inventory notes.** The final notes of all 30 touched rows were produced by
  running `refresh()` in memory and read
  (`.claude-pr/m1-end-scratch/inventory/final_notes.txt`). These
  peer-superseded texts were found and replaced:
  * Slow Fall's "Superseded…";
  * the Shield Guardian's Bound "neither executed nor refused";
  * the Order gap 3;
  * the "no witness isolates it" sentences of Superior Critical, Holy Nimbus
    and Defy Death.

  Rows that were not touched were checked only by a phrase grep ("Confer
  Fire", "Falls do not", "unchosen", "records no subclass"), which found
  nothing.
* **Stale AC1 catalogue text** is quoted here because the catalogue is
  read-only:
  * `damage_side_effects`: "Falls do not call the check (falls owner)." This is
    outdated, because `prose_holds.fall_shared` now guards damaging falls.
  * `stroke_of_luck`'s guard says Sneak Attack is named first, but the
    delivered attack names Stroke of Luck. This text is not in the inventory
    note.
* **Stale peer note** (`../m1-playtest-bystanders/README.md`, not edited
  here): its residual "Opportunity-triggered fall … has no delivered-Turn
  witness" contradicts its own follow-up (2) and
  `test_an_opportunity_triggered_move_refuses_the_fall_before_its_die`.

## Limits and remaining blockers

1. **The real run is not done.**
   * It covers all 1279 IDs, including about 10 published-store files that
     take minutes each.
   * It also covers the DB-backed `test_subclass_pick` tests.
   * The flips and the write depend on it, and on all 55 phase-3 IDs
     collecting.
   * **Last-known failures** in linked files. These come from the peer notes in
     `../m1-playtest-bystanders/README.md` and were **not re-verified here**:
     * 11 failures in `test_prose_holds.py`, from the unchosen-subclass refusal
       at `grants.py:200`;
     * AC1 `superior_critical` and `superior_defense`, which failed in a
       combined run but passed alone. `run_evidence` runs everything together,
       so the real run may hit the same result;
     * AC1 `relentless_rage`, `stroke_of_luck` and `studied_attacks`, which
       failed in the integration run.

     If any of these is still failing, the real run refuses and writes nothing.
2. **Further transitions are your decision; none are made here.**
   * **Superior Critical, Holy Nimbus (`holy_ward`) and Defy Death** are
     proved, `open` rows. Their AC1 cases now name them, so they are
     credit-shaped. Each transition would add a `TRANSITIONS` entry and a
     pinned guarded-set line.
   * **Superior Defense** (`classes.monk.superior_defense/superior_defense`)
     now refuses naming itself, and its bypass control exists. It needs:
     * a minted proof;
     * an AC1 link, which moves `superior_defense` out of `AC1_OPEN_CHANGED`;
     * a transition;
     * a pinned-set line.
   * **The Nightmare** (`monsters.nightmare.nightmare/traits`): Confer Fire
     Resistance is refused (`test_shared_damage`: fire beside a steed, and its
     non-fire and own-fire controls), but the row has no proof. Linking it
     needs a minted proof. It would stay `open`, since nothing executes.
3. **Open priority clauses:**
   * Heroic Inspiration: the GameMaster's award;
   * Shadowy Form: Psychic or Radiant in Darkness on a delivered Turn;
   * Goliath: use or decline;
   * Stroke of Luck: the replacement;
   * the aura bonus and Immunities: they need a typed successor;
   * Bound and Confer Fire Resistance: execution;
   * Dark One's Blessing: the non-acting holder's choice and map range (#211).
4. `srd_inventory._certificate_inputs` does not see `FALL_RULES` (above).
5. **No M1 exit or playable claim.** These are untouched:
   * shared docs;
   * the AC1 catalogue;
   * `ci_test_shards.py` weights.
6. The Graphify refresh was denied by the permission layer.
