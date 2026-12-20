# CRD Issue 15d (#231) M1: masked contributors, the seam beneath each mask

Issue line 97: "If an earlier refusal currently hides a defect, exercise the
underlying seam and require an ordinary-turn regression when that refusal is
lifted." This note covers the four contributors that the M1 status
(`docs/architecture/issue-15d-srd-playability.md`, "Masked, not refused by
their own rule") and `.claude-pr/m1-integrated-scratch/gaps.md` list as
masked.

**Base.** `0f8a5830` (#255), branch `crd-15d/m1-integrated-play`. The working
tree includes uncommitted peer changes under `src/`, and these runs read
them. The Turn tests pass through the peer-modified `adapter.py`,
`service.py` and `caller.py`. The seam modules (`checks.py`, `defense.py`,
`creature_attacks.py`) were not in the modified list when the session
started. Imports resolve to this worktree (`src/afterworlds/...`).

**Binding read.** `CERTIFIED_RELEASE` = projection
`bca371d8-c6cb-56de-a846-c5a08bf1e119` (C25). `selected_index()` asserts it.

**Changes.** Test-only: `tests/pipeline/orchestrator/test_m1_integrated_masks.py`
(new). No runtime, inventory, AC1, mapper or shared-doc edits.

## Method

Each new test first asserts the **ordinary guarded outcome** with production
untouched. It then removes **exactly one** outer guard with `monkeypatch`, as
an explicit diagnostic control, and asserts what runs beneath. A diagnostic
result is not a playable claim, because the outer feature is still
unexecuted. When a guard is lifted for real, the guarded assertion fails.
That failure is the prompt to add the ordinary-turn regression below.

## Results

| Contributor (source) | Outer mask | Guarded outcome (production) | Underlying seam (mask isolated) | Patched in the control | Silent defect? |
|---|---|---|---|---|---|
| Monk 3+ Unarmored Defense (`classes.md`:5072) | Deflect Attacks (`classes.md`:5105), `defense.ARMOR_CLASS_CONTRIBUTORS` | Refused naming `deflect_attacks` before any die, nothing written: `test_m1_priority_defenses.py::test_a_scimitar_reads_a_monks_armor_class[monk-3-deflect-attacks-masks]`. Also the first assertion in each new test. | **New.** `test_m1_integrated_masks.py::test_beneath_deflect_attacks_a_monks_armor_class_reads_unarmored_defense[*]` (Monk 3 and 19, Open Hand, Dex 14, Wis 16): unarmored AC **15** from `classes.monk.unarmored_defense`; Shield **12** (inert, no Shield training); Leather **13**. These match the Monk 2 witness. Turn: `::test_lifting_deflect_attacks_a_monk_3_turn_reads_unarmored_defense`. The refused Turn writes nothing. The same Turn with Deflect isolated is delivered against `target_ac` 15, and the Scimitar's 14 misses. | `defense.ARMOR_CLASS_CONTRIBUTORS - {deflect_attacks}` | None found for Monk 3–19. For Monk 20, see the Body and Mind lead below. |
| Remarkable Athlete, Athletics (`classes.md`:4797) | Tactical Mind (`classes.md`:4741), `checks.CHECK_CONTRIBUTING_FEATURES` | Refused naming `tactical_mind`: `test_champion_c24.py::test_a_champion_3_ordinary_check_is_still_masked_by_tactical_mind` | **Reused (sufficient).** `test_champion_c24.py::test_beneath_tactical_mind_athletics_has_advantage_and_acrobatics_not`: Athletics `2d20kh1` with Remarkable Athlete as its source; Acrobatics `1d20` without it. Bypass control: `::test_bypassing_the_typed_advantage_shows_the_omission`. These run on C25: `c24_index()` is `selected_index()`, with the recorded facts asserted. | `CHECK_CONTRIBUTING_FEATURES - {tactical_mind}` | None found |
| Stroke of Luck on Initiative (`classes.md`:7050) | Thief's Reflexes (`classes.md`:7094), `checks.INITIATIVE_CONTRIBUTORS` | Refused naming `thiefs_reflexes` (first assertion of the new test) | **New.** `::test_beneath_thiefs_reflexes_a_rogue_20s_initiative_rolls_without_stroke_of_luck`: the Rogue 20 Thief's Initiative is `1d20`, `{dexterity_modifier: 2}`, with no Stroke of Luck authority. Pair: the same Rogue's Strength check against a DC still refuses naming `stroke_of_luck`. Bypass control: removing Stroke of Luck from `checks._beyond`'s Initiative exclusion makes Initiative refuse naming it. | `INITIATIVE_CONTRIBUTORS - {thiefs_reflexes}`; for the bypass, `_beyond` | **No.** See the reading below. |
| Shadowy Form in Darkness (`feats.md`, Boon of the Night Spirit) | Sight guard in `creature_attacks` (`_SIGHT_LIGHT`): "sight in darkness ... is not executable here" | Refused before any die, nothing written: `test_m1_priority_defenses.py::test_an_attack_in_darkness_is_refused_by_sight_before_shadowy_form`, and the first Turn in each new test | Seam (reused): `test_m1_priority_defenses.py::test_shadowy_form_in_darkness_or_unstated_light_at_the_seam` (Necrotic resisted; Psychic and Radiant not). **New Turn:** `::test_lifting_the_sight_guard_shadowy_form_resists_in_darkness[mace-radiant\|cudgel-psychic]`. A delivered Turn with `target_light="darkness"`: the Mace deals 5 and 3 is taken (Bludgeoning 3→1, Radiant 2 whole); the Cudgel deals 6 and 4 is taken (Bludgeoning 4→2, Psychic 2 whole). The sheet loses exactly that. | `creature_attacks._SIGHT_LIGHT \| {"darkness"}` (the name is imported there, so patching `attacks` would not reach it) | None in production. See the lift item below. |

**Stroke of Luck reading.** The source says: "If you fail a D20 Test, you can
turn the roll into a 20" (`classes.md`:7050). A D20 Test "succeeds" or
"fails" only by comparison to a target number (`playing-the-game.md`:190).
Initiative is a Dexterity check that "determines their place in the
Initiative order" (`playing-the-game.md`:891), with no target number.
Initiative therefore cannot fail, and Stroke of Luck cannot reach it. This is
the existing `checks._beyond` exclusion, shared with Tactical Mind and
Peerless Skill. It is not a decision made here. The AC1 catalogue already
records this Initiative case as inapplicable (`stroke_of_luck` case 5, masked
by Thief's Reflexes). `gaps.md` lists it as a masked contributor. **For Owner
visibility:** a player-favourable reading that let Stroke of Luck set an
Initiative roll to 20 would change play. The source's "fail" wording does
not support that reading, so nothing was changed.

## Ordinary-turn regressions due at lift

These are required when each outer guard is replaced by execution. None is
due now.

* **Deflect Attacks executes.** A delivered creature-attack Turn against an
  unarmored Monk 3+ must read AC 15 (the new Turn test, with the patch
  removed). Shield and Leather hits must then offer the Deflect Attacks
  Reaction. By code reading (the only reference is `defense.py`:120; not
  run), the diagnostic control would let such damage land without the
  offer. That is an artefact of the control, not a product path.
* **Tactical Mind executes.** A delivered Champion 3 Athletics check must
  roll with Remarkable Athlete's Advantage, with Acrobatics as the flat
  control.
* **Thief's Reflexes executes.** A delivered encounter start must give the
  Rogue 17+ two first-round turns, the second at Initiative minus 10. The
  Initiative roll itself must still not name Stroke of Luck. Under
  `src/afterworlds`, only `checks.py` and `srd_inventory.py` name
  `thiefs_reflexes`; no encounter code reads it. If only the Initiative
  guard were removed, the second turn would be silently omitted.
* **The sight guard admits Darkness.** Only `target_light` is Darkness; the
  test helper leaves the attacker in Bright Light. With the guard isolated,
  the Darkness attack recorded **no** Advantage or Disadvantage
  (`advantage_sources == disadvantage_sources == []` in both cases). That
  observation comes from a one-off temporary probe and no test pins it.
  * That is right for the Grimlock (Blindsight 30 ft.,
    `monsters-A-Z.md`:8656).
  * The Priest Acolyte has no special sense (Passive Perception 12, :13373).
    It cannot see a target in Darkness, so its attack should have
    Disadvantage. Lifting must deliver that alongside the damage above.
  * A Turn witness for Necrotic in Darkness also needs a necrotic creature
    attack. Today it is proven at the seam only.

## Not verified here

* **Lead: Monk 20 Body and Mind may be silently omitted (not masked).**
  Source: "Your Dexterity and Wisdom scores increase by 4, to a maximum of
  25." Scratch probe (`.claude-pr/m1-integrated-scratch/probe_masks.py`):
  * In the selected C25, `classes.monk.body_and_mind/body_and_mind` carries
    **no typed facts**.
  * `legal_character(..., "classes.monk", 20)` records no
    `ability_adjustments`, at Dexterity 14 and Wisdom 12.
  * No `.py` under `src/afterworlds` names `body_and_mind`.
  * A Monk 20's Initiative is **delivered**, not refused, as `1d20` with
    `dexterity_modifier: 2`.
  * Beneath Deflect Attacks, the Monk 20 AC reads 15 on Dexterity 14 and
    Wisdom 16.

  If a legal Monk 20 sheet stores its pre-increase scores, every read of
  Dexterity or Wisdom (Initiative, checks, saves, AC) is 2 too low, with no
  refusal. This was **not confirmed**. It depends on whether sheet legality
  (AC2) admits or requires the increase in the stored scores, and that was
  not examined. Barbarian 20 Primal Champion has the same shape and was not
  probed. This belongs to the ability-score/AC1 owner. It is outside these
  masks and was not fixed here.
* The tests stop at Monk 19 for that reason.
* `gaps.md` says "seam witness not found yet" for Monk 3+ and Remarkable
  Athlete. The Monk 3+ witness is new here. The Remarkable Athlete witness
  already existed. `gaps.md` was not edited.

## Runs (focused diagnostics only)

`scripts/run_focused_tests.py --check`, `venv/Scripts/python.exe`:

| Run | Result |
|---|---|
| Existing witnesses before any edit (Champion ×3, Shadowy Form seam and sight refusal, Monk AC matrix) | 11 passed |
| New file | 10 passed |
| Final: new file + reused Champion ×3 + Shadowy Form ×2 + Monk AC matrix | **21 passed** |
| `ruff check` (new file) | clean |

`mypy` strict is a `src/` gate, and `src/` is unchanged. Running it on the
test file reports only the environment's `import-untyped` errors. Full
gates, CI and Codex review were not run. Graphify was not refreshed, because
writes were scoped to tests and this directory.

**Not claimed:** row closures, inventory links, the M1 exit, Owner acceptance,
publication or activation.
