# #231 M1: Paladin auras and Mindless Rage on recorded C25

**Status (2026-12-19).** This is working-tree evidence only, on
`crd-15d/m1-inspiration-c25` (base `fb8428f3`).
- No git writes, no publication, no activation.
- Nothing here is acceptance. These are focused diagnostics, not full gates.
- C25 is recorded and selected in the worktree (`../recording-c25/`). Codex
  approved it under the Owner's standing delegation; the Owner did not
  approve it personally.
- `CERTIFIED_RELEASE` names C25. That is the certification worker's change
  (`.claude-pr/m1-award-scratch/cert.md`).

Coordination, contract and node changes are in
`.claude-pr/m1-award-scratch/auras.md`.

## What executes (SRD 5.2.1, `classes.md`)

| Feature | Effect | Where |
|---|---|---|
| Aura of Protection (Paladin 6) | +Cha modifier (min +1) to the holder's own saves and those of covered allies; the highest bonus applies, never summed; inactive while the holder is Incapacitated | `auras.save_bonus` → `saves.prepare`, `lifecycle` (death saves: the bonus adds to the total; natural 1 and 20 stay the face's) |
| Aura Expansion (18) | 30-ft reach. Stated in the GameMaster's question; Protection is not executed if Expansion is held but not executable | `auras.reach`, `executable` |
| Aura of Courage (10) / Devotion (Devotion 7) | Immunity to Frightened / Charmed for the holder and covered allies. An ally's existing condition has no effect while covered (`conditions.effective`) and is never cleared | `auras.immune`, `defense.condition_immune` |
| Mindless Rage (Berserker 6) | Immunity while raging; entering Rage ends Charmed or Frightened | `auras.immune`, `auras.mindless_entry` → `rage.resolve` |

**Coverage.** The GameMaster's `auras_in_range` names the holders. A named
holder covers only the subjects the list was asked about: the savers, a
no-save condition's target, and a conditioned roller (`auras.cover`,
`service._aura_asked`). One list asked about two or more other subjects
refuses. A holder the Turn could change, or one Incapacitated by a timed
condition, still refuses before any die. Falls keep the map-based refusal.

**Admission.**
- Each feature executes only if it is certified (no override; the
  certification worker's `_certified`) and typed in exactly the recorded
  shape.
- An uncertified or untyped feature is left to the holds, which refuse it by
  name before any die.
- A sheet whose subclass is unchosen refuses `missing_state` wherever an
  unchosen aura or Mindless Rage could change the outcome. That now includes
  the roller's own existing Charmed or Frightened, and entering Rage.

## The 11 failures in `.claude-pr/m1-award-scratch/pipeline.log`

| Test | Class | Disposition |
|---|---|---|
| `test_save_contributor_discovery::test_aura_of_devotion_holds_again_from_level_7` | stale: expected C24's refusal | C24 refusal kept on the superseded index; C25: the save rolls with the aura, Immunity from 7 and not 6 |
| `…::test_a_death_save_an_aura_covers_refuses_before_any_die[holder-unsupported_capability]` | stale | same ID on an unexecuted (overridden) Aura of Protection; new `[executed-None]`: the ally's death save carries the bonus and its holder |
| `…::test_relentless_rages_save_an_aura_covers_refuses_before_any_die[holder-…]` | stale | same ID, unexecuted holder; the executed save takes the bonus (`test_auras.py` §8, through the service) |
| `…::test_undead_fortitudes_save_…[holder-…-zombie]`, `[…-ogre_zombie]` | stale | same IDs, unexecuted holder. No executed positive is added: it would credit an enemy with the bonus (see Open) |
| `…::test_a_dying_paladins_own_aura_is_inactive_at_its_death_save` | stale | C25: no own bonus; with the Incapacitated switch bypassed, the bonus appears (the switch's); the removal control now runs on an unexecuted aura |
| `test_prose_holds::test_a_dying_paladins_own_death_save_rolls` | stale | death save rolls with no aura; awake, the save takes the aura; unexecuted, it refuses naming it |
| `test_creature_effects::test_a_save_another_creatures_aura_could_change[paladin-…]` | stale | same ID, unexecuted holder; new `[executed-None]`: the covered wizard's save carries the bonus |
| `test_shared_damage::…without_collision[paladin-…]`, `[both-…]` | stale | same IDs, unexecuted holder; new `[executed-None]` and `[executed_both-…]` (only the Bound trait refuses) |
| `test_unchosen_subclass_play::test_a_paladin_7_in_range_without_a_subclass_refuses_a_charmed_save` | stale in its chosen half; it exposed a **genuine gap** next to it | as a bystander, the unchosen Paladin 7 still refuses `missing_state` on C24 and C25; chosen, it refuses on C24 and executes on C25. The gap, fixed: the unchosen Paladin's *own* existing Charmed (and an unchosen raging Barbarian's) played unasked, and an unchosen Barbarian 6 entering Rage kept its condition |

No test was weakened. Every C24 refusal still runs, on the superseded index
or on an aura that is not executable on C25, under the same ID.

**Retired:**
`test_m1_contributor_turns::test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die[aura-of-devotion|mindless-rage]`.
The delivered replacements keep the same param IDs in
`tests/pipeline/orchestrator/test_aura_turns.py`. Two inventory proof rows
link the retired IDs; see `auras.md`.

## Evidence (focused diagnostics; `scripts/run_focused_tests.py` or plain pytest without coverage)

* After the fixes:
  * the 11 failing nodes' files, plus `test_auras.py`: **182 passed**;
  * callers of the changed source (`auras.py`, `bystanders.py`), which were
    `test_auras`, `test_rage`, `test_rage_entry_guards`, `test_rage_combat`,
    `test_ac1_contributor_comparison`, `test_award_aura_certification`,
    `test_aura_turns`, `test_m1_contributor_turns`, `test_rage_turn` and the
    creature-effects aura test: **515 passed**.
* Positive behaviour checked on recorded C25 (`test_auras.py`, 44 tests, and
  `test_aura_turns.py`, 3 delivered Turns):
  * Protection: own bonus for Cha 8, 12, 16 and 20 (+1, +1, +3, +5); an ally
    covered by the higher of two auras; a creature ally; incapacitated
    holders give nothing; a Paladin 5 has no aura.
  * Courage: own and covered-ally Immunity; a Paladin 9 does not cover.
    Devotion: Immunity on its own sheet and on a covered ally.
  * Reach 10 and 30 ft.
  * Death saves: an ally's face 8 + 3 succeeds; uncovered, face 1 and face 6
    fail; a dying holder's own aura is off.
  * Relentless Rage: covered, through the service.
  * Mindless Rage: immune while raging; entry clears the condition on the
    sheet.
  * Suppression resumes when the cover ends.
  * Delivered Turns: the Sprite's Enchanting Bow on a Devotion 7 and on a
    raging Berserker 6 hits, records no Charmed, and audits the damage. The
    Paladin 6 breath save carries the aura through the orchestrator and the
    real pass. That rig never stores the dragon, so committing its recharge
    fails afterwards; this limit predates the aura work.
* Ruff and Black are clean on the changed files.
* Mypy on `pipeline/rpg`: one error, `service.py:1857`
  (`BaseModel.visibility`), in the Heroic Inspiration award block. It is not
  this slice's, and I did not edit it.
* Earlier (before C25's selection): mypy on all of `src/` was clean, and the
  `rpg` a–d chunk gave 1659 passed.
* Not run, per instruction: no further broad pass, no full gates (coverage,
  pip-audit, detect-secrets), no CI.

## Open

* **Allegiance.** An aura covers whoever the GameMaster names it for;
  nothing records allies. The prompt owner should state "name only allies".
* **Per-saver coverage.** One `auras_in_range` per operation. An area save
  with two or more other savers refuses precisely.
* **Inventory.** The retired IDs and C25 rebinding belong to the inventory
  owner. `test_srd_inventory` drift is expected (`cert.md` item 4).
* **Immunity provenance.** `immune()` returns a bool, so no record carries
  Courage's, Devotion's or Mindless Rage's digest when an Immunity or a
  suppression changes an outcome (`cert.md` item 2). The save bonus and the
  Mindless end do carry theirs.
* Not touched: the 4 M1 regressions owned by another engineer
  (`../m1-c25-regressions/`).
