# #231 M1: GameMaster contract for `auras_in_range` holders (prompt v50)

Branch `crd-15d/m1-creature-reactions`, base `51525934`, uncommitted and
unpublished. These are focused diagnostics only, not acceptance or a full
gate. Graphify was not refreshed or queried, because the assignment excluded
a global graph rebuild. M1 guard semantics are unchanged: no runtime file
outside the scene and the tool descriptions was edited.

## Defect (verified before editing)

One `auras_in_range` list serves five runtime ask sites, each with its own
test:

| Ask site | Holder | What naming means |
| --- | --- | --- |
| `bystanders.check_auras` | `save_aura` character | ally within reach; applies the aura |
| `prose_holds.check_covering` | start-turn aura / Aura of Authority combatant | its range, and an ally for Authority; refuses |
| `prose_holds.check_shared_damage` | `damage_cover` (Bound, Confer Fire Resistance) | covers the damaged creature; refuses |
| `hit_reactions.refuse` (BYSTANDER) | Shield Guardian Protection | the same naming as Bound; refuses |
| `burst.check` | Sphinx of Wonder | within 30 ft of any check or save roller; refuses |

What was wrong in v49:

* **Paladin rule applied to everyone.** "Name a holder only when the subject
  is its ally", in the prompt and in caller.py, read as universal. It
  contradicted Bound, and Burst, which has no allegiance or sight condition
  (`monsters-A-Z.md`:15976).
* **No sphinx signal.** The scene did not mark a sphinx, so the GameMaster
  had no reason to name one or to give a list.
* **Misleading ask wording.**
  * "Null when not asked" and "the engine asks for this list" implied a
    re-ask.
  * Only sunlight has a clarification loop (`service.py`:2463), so a null
    list the engine needs fails the Turn.
* **Paladin-only limits read as universal.** The "at most one saver" limit
  and `aura_coverage` read as rules for all holders. `check_auras` rejects a
  creature in `aura_coverage`.

**The scene was verified.** Production `_make_rpg_scene_loader`
(`pipeline_wiring.py`:658) lists every story creature, so a nonparticipating
or unmet sphinx is in the GameMaster's scene with its id. The scene goes only
into the adjudication request (`service.py`:1643).

## Changes

* **`scene._subject`.** A creature for which `burst.holds` is true gets
  `check_save_reaction: "Burst of Ingenuity"`. A spent sphinx is still
  marked; the engine decides whether it can answer.
* **`caller.py`.**
  * A new `_SELECTION_AURAS` description gives each marker its own test. It
    is used on the `weapon_attack`, `creature_attack` and
    `creature_save_effect` `auras_in_range` fields.
  * The top-level `auras_in_range` description scopes "allies only" to
    `save_aura` holders. It requires a list (`[]` if none) on every check,
    contest, `start_encounter`, `join_encounter` and dying `begin_turn` while
    a sphinx is marked. It also says:
    * while the sphinx can answer, its own roll is refused whatever is named;
    * naming never uses or declines;
    * `[]` is never wrong when no one meets a test;
    * a needed null list fails the Turn.

    "Null when not asked" is removed.
  * `_SELECTION_AURAS` also names the unmarked asks on attack routes. These
    are Aura of Authority covering the attacker or a saver, and Aura of
    Courage or Devotion on a Charmed or Frightened attacker or target.
  * `aura_coverage` now says only `save_aura` holders go there.
* **`docs/prompts/rpg_adjudication.md` v50.**
  * The version line is prepended.
    * **Source for this SOP:** `issue-15d-srd-playability.md`:1634–1644
      ("prepending its entry to the version line … No code pin for the
      prompt").
    * `test_installed_remote_runtime` hashes `docs/prompts` dynamically, and
      no `src/afterworlds/_prompts` copy exists in this checkout.
    * The `git log -S` footprint check of the v49 commit could not run: the
      command needed approval in this session.
  * The "Naming aura holders" paragraph becomes per-marker rules (`save_aura`,
    `damage_cover` incl. Protection, `check_save_reaction`, roster
    combatants), plus shared rules:
    * one list answers all questions;
    * `[]` asserts none applies;
    * naming is position, never use or decline;
    * no second ask;
    * a subject meeting several tests is named for any of them.
  * The dying `begin_turn`, `creature_save_effect` (`aura_coverage`) and
    weapon-attack `auras_in_range` texts are aligned.
    * "At most one saver" is scoped to `save_aura`.
    * "When the engine asks" is replaced with "in the same operation".

## Evidence

All of this is from `venv/Scripts/python.exe scripts/run_focused_tests.py`.

* **`tests/pipeline/rpg/test_m1_gm_contract.py`** (new). Its cases:
  * The marker is on a sphinx, a familiar sphinx and a spent sphinx. It is
    not on a guardian (still `damage_cover: Bound`), a wolf or a Paladin
    (still `save_aura`).
  * **Controlled negative.** With `burst.TEMPLATES` emptied, there is no
    marker.
  * **Drift guard.**
    * Each marker is in both the prompt and the tool.
    * The v50 entry text is present. This is not a version pin: a later
      version prepending its entry still passes.
    * The universal allies sentence and the re-ask promises are gone.
    * Every `auras_in_range` tool description names `check_save_reaction`,
      30 feet and "never uses or declines", and none says "Null when not
      asked".
  * **Named but unable.** A spent and a dead sphinx are each named on a
    check, `start_encounter`, `join_encounter` and a forced save. All 8 roll.
    This matches the contract's "name by range alone; the engine rules it
    out".
  * **An unneeded `[]` is never refused.** A check, start, join, save and
    weapon attack with no holder, each stated `[]`, roll. This backs the
    prompt's rule.
  * **Multi-target through the service.** The breath hits a wizard and a
    wolf, with the Paladin in `aura_coverage` and the sphinx in
    `auras_in_range`.
    * An able sphinx is held before any die.
    * A spent sphinx rolls, with the aura on the wizard only.
    * `[]` rolls with the aura.
    * A sphinx in `aura_coverage` gets INVALID_SELECTION.
  * **One subject, two roles.** The sphinx is a breath target beside another
    target. It is held when named and when `[]`.
  * **Unseen.** An Invisible or a Blinded sphinx is asked when the list is
    unstated, held when named, and rolls on `[]`. Details never disclose it.
* **`tests/pipeline/orchestrator/test_m1_gm_contract_turn.py`** (new). These
  are ordinary delivered Turns with the scene rendered by `scene.render` over
  the sphinx stored in the story DB.
  * The production loader, `_make_rpg_scene_loader`, was tried. It fails in
    this rig with "absent: no package" (no stored rules package), so it is
    not claimed.
  * There are two cases:
    * a spent sphinx **named** in `auras_in_range`, so its id is in the
      proposal: this is the case that could leak;
    * an able sphinx stated `[]`.
  * Each is DELIVERED with one `1d20`. The GameMaster request contains
    `"check_save_reaction": "Burst of Ingenuity"` and the sphinx id.
  * Neither the Writer pass-forward nor the player-facing `writer_views`
    contains the id, the marker or "Ingenuity".
* **Final runs: every case passed.**
  * The last full run: the two new files with `test_burst_of_ingenuity`,
    `test_burst_of_ingenuity_turn`, `test_bounded_checks`,
    `test_sunlight_at_entry` and `test_shared_damage` gave 281 passed and 2
    failed. Both failures were the delivered-Turn test with the production
    loader, rewritten as above.
  * The rewritten file then gave **2 passed**.
  * An earlier run (before the description-only caller edits) added
    `test_auras` and `test_m1_hit_reactions`: 380 passed.
* **Ruff and mypy** are clean on the changed files. Black is applied.

## Assessment: explicit GameMaster opt-out of an eligible optional Reaction

Not implemented, as instructed. Verdict: the **schema shapes exist**, but
**no runtime path admits a GameMaster decline** of Burst, Parry and similar
Reactions, or Protection. Using them would need new trigger vocabulary and
new runtime, a new family, or a bypass.

* **What exists (schema and audit shape).**
  * The `decline_reaction` operation, its `subject` and `reaction_to`.
  * `ReactionRef.taken` (`models/rpg.py`:1015), the audited record of a
    Reaction taken or declined.
* **What is missing (runtime).**
  * Code-minted trigger ids exist only for a move's Opportunity Attacks and
    readied actions.
  * `reactions.decisions`:762–768 admits only Reaction decisions and the
    mover's `end_turn` in such a Turn. Without a move trigger, :739–749
    refuses any decline.
  * No guard (`burst.check`, `hit_reactions.refuse`,
    `prose_holds.refuse_hit_reaction`) consumes a decline.
* **Detail on the existing paths.**
* **`decline_reaction` with `reaction_to` is Opportunity-Attack only.** It
  must name a code-minted `trigger_id` from the scene's `opportunity_attacks`
  (`caller.py`:979–986). With no Opportunity Attack on offer,
  `reactions.decisions`:739–749 refuses any decline. The adapter
  (`_decline_subject`, `adapter.py`:214) forbids a selection beside it, so it
  cannot ride a check or attack.
* **`reaction_to` prefixes are each validated by their own family.** These
  are `opportunity_attack:`, `ready:` and `retaliation:`
  (`retaliation.PREFIX`). Retaliation's decline is the Sojourner's
  (`let_it_go` through the decision source), not the GameMaster's. A
  `burst:`/`parry:` prefix would be new vocabulary: a new family.
* **`auras_in_range: []` is not an opt-out.** It is a spatial attestation,
  consumed into the Turn's `spatial` staleness set (`service.py`:2932–2940).
  Using it to decline would be a false fact and a bypass, and the v50
  contract now says so explicitly.
* **No route takes a decline input.** `burst.check`, `hit_reactions.refuse`
  and `prose_holds.refuse_hit_reaction` have none. The target's own Reaction
  (Parry etc.) and the sphinx's own roll have no list at all.
* **A decline would need the following** (a scope and Owner surface, not
  decided here):
  * a typed per-operation field or prefix naming reactor and entry;
  * schema and prompt text;
  * service validation (eligibility, so a decline can't mask an ineligible
    one);
  * an audit `reaction` event (Invariant 11);
  * a decision on the controller. A familiar or Pact of the Chain sphinx's
    Reaction is the Sojourner's to decline, not the GameMaster's.
* **Timing tradeoff.** A pre-die decline forces the choice before the
  trigger's facts exist. Parry and Protection are "hit by"; Burst is
  normally chosen knowing the roll. Pre-die decline therefore cuts against
  "no forced choices". A post-roll decision route (the m1-hit residual 1
  shape) avoids that, at higher cost.
* **Not read for this assessment.** The `retaliation:` `reaction_to`
  validation body, `capability.py`:64 and :297, and ADR-015b 15b-42/44 were
  read only at the docstring and caller-text level.

## Residuals (not decided in code)

1. **Roster combatants have no scene marker.** These are start-turn auras
   (Ghast, Gibbering Mouther, Hezrou, Pit Fiend, Sea Hag) and Aura of
   Authority. The GameMaster identifies them only by template, and no range
   is given. It is the same defect family, from WS-D's
   `prose_holds.check_covering`.
   * **Why not added here.** A name-only marker needs no number, but it
     would invite naming a holder the service has not loaded. Outside an
     encounter only Turn subjects are loaded, and `check_auras` then refuses
     the unknown name (INVALID_SELECTION). That interaction is WS-D's to
     verify.
   * **Play consequence today.** When such a holder is loaded and asked, a
     null list fails the Turn. A `[]` given while it is in range silently
     omits its aura: a wrong roll that rests on the GameMaster's reading of
     the template.
   * Disposition: open, owner WS-D/integration.
2. **A GameMaster misnaming can disclose an opaque id.** A creature in
   `aura_coverage` is refused with "aura_coverage names creature `<uuid>`
   …", and an unknown name with "`<uuid>` holds no such aura". In a shown
   Turn these reach the summary. They are pre-existing `bystanders`/`auras`
   validators and are not edited.
3. **The sphinx's GameMaster burden is story-wide.** While any living sphinx
   with a use left is stored in the story, every check, save and Initiative
   needs a list. v50 tells the GameMaster to volunteer `[]`. A missed list
   still fails the Turn: there is no re-ask (peer's m1-burst residual).
4. **Peer residuals still stand.**
   * Protection's 5 ft is approximated by Bound's 60 ft naming (m1-hit 6).
   * The fall seam over-holds a spent-Reaction sphinx (m1-burst).
   * The Marilith Reactive dependency remains (m1-hit 5).
5. **Other fields still promise a re-ask.** The same "the engine asks"
   wording remains for `enemies_within_10_feet` and `target_is_enemy`
   (their prompt paragraphs and the `caller.py` `creature_save_effect`
   description). No re-ask exists for them either. They are outside this
   batch and are not edited.
6. **Prompt title mismatch.** The title still reads "Prompt Contract v15"
   while the version is v50. This predates this change and is untouched.

## Required integration changes (not made here)

* **Architecture.** In `issue-15d-srd-playability.md`, the current-status
  prompt version becomes v50. Record the per-marker contract and the
  `check_save_reaction` scene marker. Add Burst's GameMaster dependency to
  the "Discovered optional Reactions" guarded entry.
* **Inventory.** The `monsters.sphinxes.sphinx_of_wonder` reactions
  component gets these two test files as additional evidence. The row stays
  open.
* **AC1 catalogue and certification.** No change from this work: no fact,
  operation, guard or `ADAPTER_VERSION` change. The tool schema change is
  descriptions only. If integration bumps the adapter for the peers' guards
  (m1-hit proposes `-28`), this prompt change rides in the same record.

## Concrete dependencies

* **On the peers' modules.** `scene.py` imports `burst.holds` and
  `burst.ENTRY` from the peer's `burst.py`. The tests import helpers from
  `test_burst_of_ingenuity.py`, `test_burst_of_ingenuity_turn.py`,
  `test_auras.py` and `test_shared_damage.py`. Renaming any of these breaks
  this work.
* **The contract relies on how the peers' code behaves today:**
  * `burst.check` refuses a named able holder and ignores a named spent one;
  * `service._auras` passes `burst.holds` subjects in `also`;
  * `hit_reactions` reads Bound's naming for Protection.

## Files

* **Edited:** `src/afterworlds/pipeline/rpg/scene.py`,
  `src/afterworlds/pipeline/rpg/caller.py` and
  `docs/prompts/rpg_adjudication.md`.
* **New:** `tests/pipeline/rpg/test_m1_gm_contract.py`,
  `tests/pipeline/orchestrator/test_m1_gm_contract_turn.py` and this README.
