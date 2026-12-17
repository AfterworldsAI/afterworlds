# CRD Issue 15d (#231) M1: combat protections for falls and drops

Branch `crd-15d/m1-protections`, base `fdf3e992`. Combat runtime only.
Nothing is published or activated. This note is evidence, not acceptance.

## What changed

### 1. Falls no longer bypass the damage preflight

**What was wrong.** Before this change, a fall's damage went to
`take_damage` without the checks a creature's damage gets first
(`damage.preflight`). Falls skipped:

* Gift of the Protectors' hold on a drop;
* a condition's damage response (for example Petrified);
* unexecuted active effects;
* Relentless Rage and Orc readiness.

The pit's die was also drawn before any of the fall's refusals ran:

* Slow Fall in an encounter or with no reader;
* Prone immunity;
* the Ring's depth.

**What changed.**

* `damage.preflight(..., creature=False)`: a fall runs every check except
  the Reactions to *a creature's damage roll* (Cutting Words, Storm's
  Thunder and similar). Applying those to a fall would be over-refusal.
* `falls.fall_preflight` and `falls.slow_fall_ready` run every refusal that
  does not depend on the die, judged on the most the die can show.
* `falls.FallGuard` wraps the move's dice in the orchestrator
  (`_fall_guarded`, on both move paths). It runs those checks for the Turn's
  character before the fall's die. The mapper is unchanged.
* A refusal names nothing: the pit is hidden. The summary reads
  `movement resolution failed: [kind] the move could not be resolved;
  nothing was rolled`. The precise refusal is logged and chained as the
  cause.
* `fall_record` still runs the same checks after the die, as the backstop.

### 2. Dark One's Blessing when someone else drops an enemy within 10 feet (classes.md:9682)

**The new field.** `enemies_within_10_feet` (pairs of `EnemyNear{character,
enemy}`) is added to:

* `WeaponAttackSelection`;
* `CreatureAttackSelection`;
* `CreatureSaveEffectSelection`.

It is also added to the caller schemas, the GM contract
(`docs/prompts/rpg_adjudication.md`, now v46) and retaliation's scene facts.
It is the GameMaster's private statement of proximity and enmity.

**Before any die (`fiend.refuse_before`).**

* If the damage can drop a creature and an eligible holder other than the
  reducer is read for the Turn, the field must be stated. The holders
  include the story's characters, loaded by `_load_blessing_holders`.
* If it is not stated, the operation refuses with MISSING_STATE. The
  refusal names no character or creature.
* Pairs are validated by `fiend.check_near`: the character must be a
  character, the enemy must be a creature this operation damages, no
  self-pair, and no pair twice.
* A non-acting holder that already holds another source's Temporary Hit
  Points refuses before any die. Its keep-or-take belongs to that player,
  whom no route can ask, so no default is invented.
* Each named holder other than the reducer is certified for the operation
  under its own binding (`certify(operation, holder.index)`), as the
  attacker's and target's are. Its gain executes the no-stacking rule under
  that binding, so a holder whose binding changes the rule refuses
  `INCOMPATIBLE_CERTIFICATION` before any die, on the weapon, creature
  attack, creature save effect and Retaliation routes. A holder stated out
  of range is not read and does not refuse.

**After the damage's final outcome (`fiend.bystander_gains`).** This runs
after Undead Fortitude and Relentless Rage.

* Each named holder gains as the reducer would.
* No stacking: the acting holder is asked when the operation is shown. A
  hidden operation keeps what is held.
* The gain is recorded on the operation as `dark_ones_blessing_bystanders`.
* A save effect that drops several creatures applies each holder's gains
  in order, so the second gain is `kept_larger` and there is no double
  grant. A holder that is also caught by the effect takes its damage as
  its gains left it.
* A hidden creature attack or save effect passes `hidden` explicitly, so it
  never asks.
* If the GameMaster states that a holder is not beside the victim, there is
  no question, whether the feature is typed or not. An untyped (C23) holder
  refuses only when it is named.
* A reducer named beside its own kill gains once, under its own clause.
* The service's earlier-damage refusal now also names
  `enemies_within_10_feet`. Retaliation offers carry the field in their
  shared scene (`retaliation._SCENE`).

**Persistence.** The holder's effect is applied by the Turn's per-subject
compare-and-swap (`_apply_subject_effects`).
`fiend.judged_on_hit_points` no longer flags a holder whose facts are
stated.

### 3. Slow Fall in a tracked encounter

This is **not safely supported** in M1, so it still refuses, but now before
the die. Supporting it would need all of these:

* the paused fall's `SequenceStart` would have to carry the post-move
  coordination, because the move commits a coordination change in the same
  Turn;
* `sequence.py` would have to re-prepare and recheck it;
* the Reaction would have to be spent at resume through `_commit_turn_edges`;
* `reactions.material` would need an exclusion.

It stays an open residual (see "Limits").

## Proof (focused diagnostics only; not acceptance)

| Claim | Test |
|---|---|
| A fall refused before its die: nothing drawn or written, no disclosure, cause logged | `test_falls_c24_turn.py::test_the_turn_refuses_slow_fall_where_its_reaction_is_not_handled[*]`, `test_relentless_fall_turn.py::test_the_turn_refuses_the_fall_and_leaves_nothing_pending` |
| Gift of the Protectors on a fall, guarded vs bypassed (the bypassed case draws the die, then the backstop refuses) | `test_falls_c24_turn.py::test_a_fall_that_could_drop_a_gift_holder_refuses_before_its_die[guarded/bypassed]` |
| Inapplicable controls: a fall that cannot drop lands; no Slow Fall in an encounter; Ring; non-fall dice pass the guard | `test_a_fall_that_cannot_drop_the_gift_holder_lands`, `test_the_pre_die_checks_pass_falls_they_do_not_concern`, `test_the_turn_delivers_a_ring_fall_with_no_damage_and_no_prone` |
| Petrified movers refused before the die; control passes | `test_a_petrified_movers_fall_refuses_before_its_die` |
| Bystander, part 1: unstated asks (names nothing); stated gains; an empty list or a survivor gains nothing; malformed pairs refuse | `test_fiend_c24.py` (bystander section) |
| Bystander, part 2: the actor is asked; a hidden operation keeps what is held (weapon and creature routes); a non-acting holder with others held refuses; the breath route grants once; a holder hit by the breath spends its gain first | `test_fiend_c24.py` (bystander section) |
| Bystander, part 3: an untyped holder stated elsewhere rolls; the reducer named beside its own kill gains once; `judged_on_hit_points` (unstated or unaskable waits, stated resolves); Retaliation beside a story holder (unstated refused before any die, stated gains) | `test_fiend_c24.py` (bystander section) |
| A named holder's own binding: a changed no-stacking rule refuses before any die (weapon, bite, breath; Retaliation at preparation); the same holder stated out of range is not refused and gains nothing | `test_fiend_c24.py::test_a_named_holder_on_a_changed_no_stacking_rule_refuses_before_any_die[*]`, `::test_a_holder_on_a_changed_rule_stated_out_of_range_is_not_refused[*]`, `::test_a_retaliation_beside_a_holder_on_a_changed_rule_refuses_first` |
| A story holder's gain persists after reload; a writer failure rolls back; a retry grants once with no redraw; a replay is refused; a stale holder revision rolls back the whole Turn; unstated is refused before any die | `test_fiend_turn.py::test_a_story_holders_bystander_gain_persists_once`, `::test_a_holder_changed_before_delivery_rolls_the_whole_turn_back`, `::test_another_characters_drop_unstated_is_refused_before_any_die` |
| AC1 catalogue: new `bystander_drop` probe; `_fall` probe runs the pre-die seam; Gift fall cases; Slow Fall and Blessing rows updated | `test_ac1_contributor_comparison.py`, `ac1_contributors.json` |

Checks run: Black, Ruff and mypy are clean on every changed module. Focused
pytest results are in `results.md`.

## Limits

* **Path 1 guard reads the sheet before adjudication.** If the same Turn's
  own records lower the mover's Hit Points before the fall, the
  `fall_record` backstop can still refuse after the die. The Turn still
  fails closed, but in that case the refusal is not before rolling.
* **Path 2 (opportunity-trigger moves) has no delivered-Turn test of the
  guard.** It uses the same `_fall_guarded` with `_fall_mover`, and is
  covered only at that seam.
* **The earlier-damage refusal is generic.** It tells the GM to state
  `enemies_within_10_feet` even when it is already stated, which happens
  when the holder's keep-or-take cannot be asked. It also names the victim
  creature's id, in the existing format; it never names the holder.
* Death Burst and Hydra on a fall cannot happen: only the Turn's character
  falls.
* The 10-ft attestation is the GameMaster's statement. It is not
  cross-checked against the map (#211).
* The bystander gain is recorded on the operation's own visibility. A
  hidden operation keeps what is held, by the existing hidden default.
* A Ring fall deeper than 60 ft still refuses (later rounds are not
  tracked).

## Integration

Done on this branch: the creature-attack and save-effect routes govern the
no-stacking rule (manifest `15b-manifest-16`, adapter `15b-d20-20`), and the
inventory notes, the playability doc and the AC1 comparison describe this
change (`../m1-protections/README.md`).

Still open:
1. **Slow Fall in a tracked encounter.** Refused before the die; supporting
   it needs the sequence and coordination work in section 3.
2. **Map cross-check.** `enemies_within_10_feet` is the GameMaster's
   statement; it is not checked against #211 positions.
3. **A non-acting holder's keep-or-take.** No route asks that player, so the
   operation refuses before any die. No default has been decided.
4. **Fall refusal wording.** The generic pre-die fall refusal's
   player-facing text is unchanged.
