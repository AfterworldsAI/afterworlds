# Schema 24 delta: `creature_initiative` (CRD Issue 15d, candidate C11)

**Plan only. Nothing here is implemented, accepted or recorded.** Main stays on accepted C10 at schema 23. Following the C9 precedent (`../../.claude/review-notes/issue-15b-contest-authority/candidate-c9/schema-22-delta.md`), the schema code lands only with a recorded successor. Moving `REPRESENTATION_SCHEMA_VERSION` earlier would stop C10 validating as current authority and would move `CERTIFIED_RELEASE`.

Part B (subclass gain levels) needs **no** schema change. It uses the accepted schema-3 `progression_entry` family, which has no record-kind restriction (`representation._check_progression_entry`; `validation.py` constrains no placement for it).

## Type surface

| Element | Shape | Invariant |
| --- | --- | --- |
| `CreatureInitiativeFact`, family `creature_initiative` | `modifier: int \| None`, `score: int \| None` | Both present, or both absent. Both absent is a positive statement: the stat block prints no Initiative entry (`rules-glossary.md`:1347). It is not a missing fact. |

The values are printed totals only. They are never decomposed into Dexterity, Proficiency Bonus or Advantage, the same rule as `creature_skills`. `score` is not checked against `10 + modifier`, because the official SRD prints two scores that differ from it by +5 (`README.md`, readings to check).

**Relational rule** (`validation.validate_representation`, on the C9 `creature_skills` terms): a `creature_initiative` fact sits only on a creature profile, meaning a component of a `creature` record that carries `creature_size`, and at most once per profile. A fact that fails its own invariant isn't judged relationally; that failure is the finding.

**Completeness is content, not schema.** The schema doesn't require every profile to carry the fact. `validate_c11.py` proves it for this release (336 of 336).

**The lift** is `5d-lift-schema-23-to-24`. It moves nothing:
- one new family;
- no new value shape;
- no field on any accepted family;
- no component key;
- no vocabulary member.

`verify_lift` must prove byte identity element by element. The introduction manifest must refuse a schema-23 declaration carrying `creature_initiative`.

The Owner selected D1 A and D2 a on 2026-12-05. Schema 24 also records turn placement on the creating effect. Preserve the three Find Steed branches. An unmounted steed with a capable caster shares the caster's count, with ties settled by the SRD's participant-type rule. The reviewed route count is subject to source verification. In particular, Simulacrum acts on the caster's turn (`spells.md`, line 5009), and True Polymorph's object-to-creature option places the new creature immediately after the caster (`spells.md`, line 5674). Preserve these distinctions in the preview and reconcile the finalized raw correspondence before seeking acceptance.

## Consumer contract (dependent execution, not in this candidate)

| Situation | Initiative |
| --- | --- |
| Profile carries the fact with values | Roll a Dexterity check (the typed `play.combat` › `initiative_roll`) with the printed `modifier`. Contributors (surprise, Invisible, traits) apply or refuse as they do today. The +5 in a printed score is never added to a roll. |
| GameMaster uses scores instead of rolling (`monsters.md`:83) | The printed `score`. No current path does this. |
| Fact present, values absent (four spell summons) | Placement comes from the creating effect (D1). Until that exists: a precise refusal before any die. |
| No fact | `MISSING_AUTHORITY` refusal before any die. |

When the successor is recorded, `initiative_roster.DEXTERITY_ONLY` becomes redundant: every one of its 220 members carries a typed modifier equal to its Dexterity modifier. Retiring it is dependent execution. It is not done here.
