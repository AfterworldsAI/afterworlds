# C17: Rage and Primal Knowledge (CRD Issue 15d, #231)

**Status: raw candidate for independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks recorded C16. No oracle, pin or selector file is changed by this directory.

**This is not the native SIMULATED preview.** That is `../native-c17/`, built from this file by the acceptance machinery on a private copy. Acceptance would be of the preview's digest, not this file's.

## In plain words

At Barbarian 3, Primal Knowledge lets a raging Barbarian make an Acrobatics, Intimidation, Perception, Stealth or Survival check as a Strength check. #231 delivered the level and the skill choice, but in recorded C16 Rage is entirely prose. All six of its components (`rage`, `strength_advantage`, `duration`, `damage_resistance`, `rage_damage`, `no_concentration_or_spells`) are `prose_bound` with no facts, and Primal Knowledge's Strength sentence is untyped. A reader cannot enter Rage, cannot tell when it ends, and cannot offer the Strength option, so every such roll is refused.

This candidate types the least that playing the benefit needs:

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.rage` / `rage` | `action_economy {cost: bonus_action}` | `classes.md`:236 "You can enter it as a Bonus Action" |
| `… rage` / `strength_advantage` | `advantage` on the subject's Strength `ability_check` | :246 |
| `… rage` / `strength_advantage` | `advantage` on the subject's Strength `saving_throw` | :246 |
| `… rage` / `duration` | `effect_lasts {until: end_of_turn, turn: next, turn_of: subject}` | :250 "The Rage lasts until the end of your next turn" |
| `classes.barbarian.primal_knowledge` / `primal_knowledge` | `check_ability_option {ability: strength, skills: [acrobatics, intimidation, perception, stealth, survival], while_active: classes.barbarian.rage / rage}` | :284 |

Every value is parsed from the line the fact quotes (`derive_c17.py`). Five facts sit on four components. Three Rage components move from `prose_bound` to `mixed`; Primal Knowledge is already `mixed` (its typed skill choice).

## The candidate (`c17.json`)

| | |
| --- | --- |
| SHA-256 | `61ccf10dcb8f12f20b79e0fffbf7d1740dd2074ef96a38d7c5d0795b629f145d` |
| Base | recorded C16, `srd-5-2-1-corpus-8781d4e0-a3b-c16.json`, SHA-256 `6aa3ac8d…a0a5`, projection `ef142713-…`, schema 28 |
| Schema | 28 → **29** (commit `64a3b573`): two new families. `effect_lasts {duration: TurnBoundary}` and `check_ability_option {ability, skills, while_active: ComponentReference}`. Both reuse accepted value shapes; no vocabulary, no field on an accepted family |
| Relational rules | Both sit only on a class-feature record, at most once per component. `while_active` must resolve to a class-feature component of the same release. `check_ability_option` names each skill once, alphabetically, and no skill its ability already governs |
| Reused families | `action_economy` (as Opportunity Attack, Burning) and `advantage` (as Dodge's Dexterity saving throws) |
| Hand-reviewed half | `reviewed.json`: lines left as prose, readings to check, undecided policy |

**Why a new duration family.** `effect_duration {until, whose}` cannot say "next": its accepted Dash and Disengage facts mean the current turn. The accepted `clause_effect_lasts` already carries the needed `TurnBoundary` (Slowing Breath: the target's next turn), but it is a clause family for stat-block entries, with effect ids, branches and pieces that a class feature does not have.

**Why a new option family.** `attack_ability_option` is attack-only. Nothing accepted says "this check may use another ability". "You can" makes it an option: the normal ability stays available, and the fact replaces nothing.

## Readings to check

- A check made with Strength under Primal Knowledge is a Strength check, so the typed Strength Advantage applies while Rage is active. This is read from the two facts together; nothing types it separately.
- "whenever you make an ability check using one of the following skills" requires no proficiency. An untrained check with one of the five skills may use Strength and adds no Proficiency Bonus (`playing-the-game.md`:482).
- None of the five skills is normally Strength (validated against Playing the Game's Skills table).

## Deliberately left as prose (a reader must refuse, never decide)

- **Heavy armor** (:236 entry restriction, :250 early end). No accepted family states an armor restriction on an action.
- **Uses and recovery** (:238). The count is already typed (the Rages column). **Finding:** nothing typed links entering Rage to spending a use. A reader that spends one on entry does so on this prose.
- **Damage Resistance** (:242), **Rage Damage** (:244; amounts already typed in the column), **No Concentration or Spells** (:248).
- **Early end on Incapacitated** and **extension** (:250–:256): the three means, re-extension and the 10-minute cap. Without extension, the typed duration is the whole Rage. That is correct only while no extension means is taken.
- The headings (:234, :280) and Primal Knowledge's flavor sentence (:284). The skill choice (:282) is already typed and unchanged.
- **Frenzy** (:357), the Path of the Berserker's Barbarian 3 feature: extra damage on a Strength-based hit with Reckless Attack while Rage is active. Untyped and unchanged; the same refusal of a raging character's Strength attack covers it.
- The later features that name Rage (Instinctive Pounce, Relentless Rage, Persistent Rage, Mindless Rage, Intimidating Presence: :304–:371) are above Barbarian 3 and unchanged.

**Nearest accepted families, and why none is used** (`reviewed.json` › `nearest_accepted_families`):
- **Uses:** `resource_expenditure` names only spell slots and casting resources, and `usage_limit_rule` covers only the stat-block notations, with no "one" or "all" regain. No class feature links an activation to its use count; Second Wind is `prose_bound` too.
- **Extension:** `recurring_action_requirement` is a compulsory per-turn cost. Nothing accepted states an optional extension or a total cap. The Bonus Action means names no enemy; it stays prose for the family gap alone.
- **Early end:** `effect_termination` fits as Dodge's "benefits lost" uses it, but it carries no trigger, so a reader could not act on it. It was not added; review may ask for it, and it needs no schema change.
- **No Concentration:** `sustained_state_requirement` requires a state; Rage prohibits one.

## Undecided policy (for the Owner)

1. **Rage outside a tracked encounter.** The duration needs turns. Until a decision, a reader must refuse entry outside the character's own turn, so out-of-combat checks get no benefit.
2. **Who is an "enemy"** for the extension means. Not decided; the means are refused, not judged.
3. **Use recovery.** No rest operation is delivered, so expended uses do not return yet.
4. **Partial typing of the early end.** The source's "don Heavy armor or have the Incapacitated condition" is one disjunction.

## Checks

`validate_c17.py` (standard library, independent of the deriver; `validation.json`): **18 checks, all passed.** It checks:

- the pins;
- each quote against its line and section;
- each payload re-read from the source;
- the five skills against the Skills table;
- a sweep showing every non-blank line of both features is typed, left as prose with its clause named, or already typed elsewhere;
- a sweep showing every other line of the chapter that names an active Rage is listed (Frenzy and five later features).

## Not done

Acceptance, recording, any selector or publication change, recertification, and any runtime reader of these facts.
