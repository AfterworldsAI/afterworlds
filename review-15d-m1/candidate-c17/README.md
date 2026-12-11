# C17: Rage and Primal Knowledge (CRD Issue 15d, #231)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks recorded C16. No oracle, pin or selector file is changed by this directory.

**This is not the native SIMULATED preview.** That is `../native-c17/`, built from this file by the acceptance machinery on a private copy. Acceptance would be of the preview's digest, not this file's.

**Revision 2 (10 December 2026).** The first revision (`61ccf10d…`) left Rage's uses, rest recovery, early end, extension and cap as prose. The SRD states each of them, so no Owner choice is involved. This revision types them all.

## In plain words

At Barbarian 3, Primal Knowledge lets a raging Barbarian make an Acrobatics, Intimidation, Perception, Stealth or Survival check as a Strength check. #231 delivered the level and the skill choice. In recorded C16, though, Rage is entirely prose:
- all six of its components (`rage`, `strength_advantage`, `duration`, `damage_resistance`, `rage_damage`, `no_concentration_or_spells`) are `prose_bound` with no facts;
- Primal Knowledge's Strength sentence is untyped.

So a reader cannot enter Rage, count or restore its uses, end it, or extend it, and every such roll is refused.

This candidate types what playing the benefit needs, as the SRD prints it:

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.rage` / `rage` | `action_economy {cost: bonus_action}` | `classes.md`:236 "You can enter it as a Bonus Action" |
| `… rage` / `rage` | `feature_uses {count_from: classes.barbarian/progression, entitlement_key: rages, expended_per_use: 1, regain: [short_rest one, long_rest all]}` | :238 |
| `… rage` / `strength_advantage` | `advantage` on the subject's Strength `ability_check` | :246 |
| `… rage` / `strength_advantage` | `advantage` on the subject's Strength `saving_throw` | :246 |
| `… rage` / `duration` | `effect_lasts {until: end_of_turn, turn: next, turn_of: subject}` | :250 "The Rage lasts until the end of your next turn" |
| `… rage` / `duration` | `effect_ends_early {when: [dons_armor heavy, has_condition incapacitated]}` | :250 |
| `… rage` / `duration` | `effect_extension {on_turn: next, turn_of: subject, by_one_of: [attack_roll_against_enemy, force_enemy_saving_throw, bonus_action], lasts: end of the subject's next turn}` | :250, :252–:254, :256 |
| `… rage` / `duration` | `effect_maximum_duration {span: 10 minutes}` | :256 |
| `classes.barbarian.primal_knowledge` / `primal_knowledge` | `check_ability_option {ability: strength, skills: [acrobatics, intimidation, perception, stealth, survival], while_active: classes.barbarian.rage / rage}` | :284 |

Every value is parsed from the line the fact quotes (`derive_c17.py`). The extension is printed across five lines and records each as a source (`more_sources`). Nine facts sit on four components. Three Rage components move from `prose_bound` to `mixed`; Primal Knowledge is already `mixed` (its typed skill choice).

## The candidate (`c17.json`)

| | |
| --- | --- |
| SHA-256 | `0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd` (supersedes `61ccf10d…`) |
| Base | recorded C16, `srd-5-2-1-corpus-8781d4e0-a3b-c16.json`, SHA-256 `6aa3ac8d…a0a5`, projection `ef142713-…`, schema 28 |
| Schema | 28 → **29**, revised in commit `a5565a5f`, hash `ed6ff27f…abcd` (supersedes `abf0de9d…`, commit `64a3b573`). Six new families: `effect_lasts`, `check_ability_option`, `feature_uses`, `effect_ends_early`, `effect_extension`, `effect_maximum_duration`. One new vocabulary, `EffectExtensionMeans` (three members, one per printed means). The families reuse the accepted `TurnBoundary`, `ComponentReference` and `ElapsedSpan`, and the accepted `RestKind`, `ArmorCategory` and `ConditionKind`. No field is added to an accepted family |
| Relational rules | Each family sits only on a class-feature record, at most once per component. `while_active` must resolve to a class-feature component of the same release. `count_from` and `entitlement_key` must resolve to `progression_entry` rows of that key. An early end, extension or cap sits beside its `effect_lasts` |
| Intrinsic rules | `check_ability_option` names each skill once, alphabetically, and no skill its ability already governs. Each `regain` row states exactly one of `uses` and `all_uses`, once per rest, in rest order. Each early-end event states exactly one of armor and condition, without repeats. Extension means are listed once each, in printed order. No duration ends at a day edge, and the cap has no alternative end |
| Reused families | `action_economy` (as Opportunity Attack, Burning) and `advantage` (as Dodge's Dexterity saving throws) |
| Hand-reviewed half | `reviewed.json`: lines left as prose, readings to check, policy settled and open |

**Why new families.** See `reviewed.json` › `nearest_accepted_families`. In short:
- `resource_recovery` cannot say "all", resolves nothing and states no cost.
- `effect_termination` carries no trigger.
- `clause_effect_ends`'s events name no armor or condition.
- `recurring_action_requirement` is compulsory.
- `effect_duration` cannot say "next" or state an elapsed span.

## Readings to check

These are in `reviewed.json` › `readings_to_check`:
- A check made with Strength under Primal Knowledge is a Strength check, so the typed Strength Advantage applies while Rage is active.
- Untrained checks with the five skills are included.
- Each entry spends one use. Only expended uses return, so the count never exceeds the column's row.
- "don" is putting the armor on while raging. Entering while already wearing it is the entry restriction (:236), which stays prose.
- In the extension window, "your next turn" is the turn the current duration ends at, so each extension opens the next window.
- Who is an "enemy" is not typed.
- The cap covers the whole Rage from entry and is stated in minutes.

## Deliberately left as prose (a reader must refuse, never decide)

- **Heavy armor on entry** (:236, "if you aren't wearing Heavy armor"). It was not among the requested facts. The typed early end covers donning Heavy armor while raging, not entering while wearing it.
- **Damage Resistance** (:242), **Rage Damage** (:244; the amounts are already typed in the column) and **No Concentration or Spells** (:248).
- The scope sentence (:240), the headings (:234, :280) and Primal Knowledge's flavor sentence (:284). The skill choice (:282) is already typed and unchanged.
- **Frenzy** (:357), the Path of the Berserker's Barbarian 3 feature. It is untyped and unchanged; the same refusal of a raging character's Strength attack covers it.
- The later features that name Rage (:304–:371) are above Barbarian 3 and unchanged.

## Policy: settled by authority, and genuinely open

**Settled, with no Owner choice needed:**
- **Who is an enemy** for the two extension means: the GameMaster names it in the operation.
  - The SRD makes "designated as your enemy by the rules or GM" part of the definition (`rules-glossary.md`:772).
  - `docs/architecture/issue-15c-bounded-d20.md`:76 says "which named creature is an *enemy* or an *ally* is the GameMaster's identification; no accepted state records allegiance".
  - The prompt contract already has the GameMaster name enemies per operation (`docs/prompts/rpg_adjudication.md`:396, :473).
- **Partial typing of the early end** is moot: both alternatives are typed.

**Genuinely open, with evidence:**
1. **Rage with no turn order (needs the Owner).** Duration, extension and renewal are all turn edges, and no approved authority says what a turn is outside a tracked encounter.
   - OD-15c-2 (`.claude/review-notes/issue-15c-implementation/owner-context-decisions-2026-10-12.md`:13, :21) approves only instance-bound GameMaster timing attestations, "without a general healing/rest-resource engine or story clock". It also rejects "the proposed automatic round-advance rule".
   - ADR-015b 15b-48 (`docs/decisions/adr-015b-structured-rpg-roll-lifecycle.md`:1199–1207) orders turns only inside an encounter.
   - `coordination.py`:12 says "Outside an encounter nothing decides whose turn is next".
   - Until a decision, a reader must refuse entry outside the character's own turn in a tracked encounter.
2. **The 10-minute cap against rounds (a Known Unknown).** `docs/architecture/known_unknowns.md`:541 says "A round and a turn have no length this layer may read". The source prints only "about 6 seconds" (`playing-the-game.md`:875). A reader must refuse to decide the cap is reached rather than convert rounds to minutes. The cap is unreachable before about 100 rounds of continuous extension.
3. **Executing rest recovery (scope, not a rules choice).** The SRD amounts are typed, but no rest operation exists. `capability.py`:817 excludes "general healing, rests and resurrection", and OD-15c-2 excludes a rest-resource engine. Spent uses return only once the Owner authorizes a rest operation.

## Checks

`validate_c17.py` (standard library, independent of the deriver; output in `validation.json`): **31 checks, all passed.** It checks:
- the pins;
- each quote, including every extension line, against its line and section;
- each payload re-read from the source;
- that the Rages column has rows for levels 1–20 in C16;
- each extension member against exactly its own printed line;
- the five skills against the Skills table;
- a sweep showing every non-blank line of both features is typed, left as prose with its clause named, or already typed elsewhere;
- a sweep showing every other line of the chapter that names an active Rage is listed (Frenzy and five later features).

## Not done

Acceptance, recording, any selector or publication change, recertification, and any runtime reader of these facts.
