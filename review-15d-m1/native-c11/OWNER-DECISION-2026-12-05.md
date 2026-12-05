# Owner Decision, 5 December 2026: C11 created-creature turn rules (D1 A, D2 a)

The Owner subsequently ruled, “Use the original creature’s Initiative count for both Splits.” For Black Pudding and Ochre Jelly, both new creatures inherit the original creature's existing Initiative count. Preserve the SRD wording and label this executable interpretation as the Owner's decision. The reviewed source correspondence at `f1fc72e` identifies 19 explicit effects, including these two Splits, Simulacrum on the caster's turn, and True Polymorph's Object into Creature option immediately after the caster. The native preview must demonstrate those distinct placements before acceptance.

**Recorded for CRD Issue 15d M1 (#231).** This is a design decision about what the C11 update records. It accepts nothing. Acceptance is a separate, later Owner act on the exact native SIMULATED package in this folder, by identity.

## The decision

The Owner chose, on 5 December 2026:

- **D1 A.** Record the source-defined created-creature turn rules now, in this update, as a schema-24 fact on each creating effect. Each fact holds only what the source prints.
- **D2 a.** Find Steed when nobody rides it and the caster is capable: the steed shares the caster's count. That is a tie, ordered by the printed Ties rule by participant type: the GameMaster orders a monster against a player character (`playing-the-game.md`:897). The controlled-mount branch (ridden) and the Incapacitated branch (after the caster, acting independently) are kept.

The question as asked is in `../candidate-c11/OWNER-DECISION.md`.

## How the preview records it

Schema 24 adds `created_creature_turn` on the creating effect's component, never on a creature profile:

| Field | Meaning |
| --- | --- |
| `turn` | `after_creator`, `on_creator_turn`, `shares_creator_count`, `inherits_creator_count` or `own_roll` |
| `controlled_while_ridden` | Find Steed only: a controlled mount while the creator rides it |
| `independent_after_incapacitated_creator` | Find Steed only: if the creator is Incapacitated, it takes its turn immediately after and acts independently |

The two branch fields are legal only with `shares_creator_count`. Under D2 a, `shares_creator_count` carries no order of its own: the existing Ties rule orders it.

**Branch precedence (a reading, stated in the type contract).** Find Steed's text gives no order for a creator who both rides the steed and is Incapacitated. The preview reads the Incapacitated branch as governing. "Acts independently" can't hold for a controlled mount. The native report shows all four cases on the recorded fact.

| Ridden | Incapacitated | Placement |
| --- | --- | --- |
| no | no | tie on the caster's count (Ties rule) |
| yes | no | controlled-mount rule |
| no | yes | immediately after the caster, acting independently |
| yes | yes | immediately after the caster, acting independently |

## Count: 19 recorded

The Owner's D1 A decision named 15 clauses. The source audit (`../candidate-c11/`, `f1fc72e`) found 19 printed placement clauses, and so did this builder's own sweep of every SRD source file. All 19 are recorded:

- **the 15**;
- **Simulacrum** (`spells.md`:5009, "acts on your turn in combat"), as `on_creator_turn`: it has no turn of its own;
- **True Polymorph**, Object into Creature (`spells.md`:5674), as `after_creator`;
- **Black Pudding and Ochre Jelly, Split** (`monsters-A-Z.md`:1936, 12494), as `inherits_creator_count`:
  - the source prints "acts on its Initiative" and is quoted unchanged;
  - the executable interpretation is the Owner's ruling: "Use the original creature's Initiative count for both Splits."

**Pact of the Chain** inherits Find Familiar's clause (`spells.md`:2296) and gets no fact of its own.

`inherits_creator_count` differs from `shares_creator_count`. The original creature is replaced, and the new creatures take its existing place in the order; ties among them follow the Ties rule.

## Not ruled here

The three Initiative readings (Archmage +7 (17), Gray Ooze −2 (13), Invisible Stalker +7 (22)) are typed exactly as printed. The Owner's words did not address them. They stay listed for review, not decided.
