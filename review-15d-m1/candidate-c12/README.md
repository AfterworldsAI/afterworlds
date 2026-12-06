# C12: sunlight Disadvantage for the Shadow, Vampire Spawn and Vampire (CRD Issue 15d)

**Status: raw candidate for Owner decision and independent review. Nothing is accepted, recorded, installed or switched on.** The selector still picks C11. No oracle, pin, schema or selector file is changed by this directory. The native SIMULATED preview is separate work (see "Not done").

## In plain words

Eight SRD stat blocks give their creature Disadvantage "while in sunlight". The accepted Rules Package (C11) already records that rule for five of them (Drider, Kobold Warrior, Specter, Wight, Wraith) as a typed `creature_roll_modifier` fact. For the other three the sentence is still plain prose:

| Stat block | Source line (`monsters-A-Z.md`) | What it prints |
| --- | --- | --- |
| Shadow, *Sunlight Weakness* | 14965 | "While in sunlight, the shadow has Disadvantage on D20 Tests." |
| Vampire Spawn, *Sunlight* | 17606 | "While in sunlight, it has Disadvantage on attack rolls and ability checks." |
| Vampire, *Sunlight* | 17706 | "While in sunlight, it has Disadvantage on attack rolls and ability checks." |

Initiative is an ability check and a D20 Test, so all three rules bear on the Initiative roll. Combat entry (Owner ruling of 6 December 2026, [#231](https://github.com/AfterworldsAI/afterworlds/issues/231#issuecomment-7456565786)) now applies the typed rule from the GameMaster's sunlight determination. Code has nothing typed to apply for these three, so on C11 it lets them roll only when they are determined **not** to be in sunlight, and refuses otherwise before any die (`encounters.SUNLIGHT_PROSE_BOUND`).

This candidate adds the three missing facts, in the family and shape the five already use. With them recorded, the same code applies the Disadvantage and the interim refusal is never reached; no code change is needed (`tests/pipeline/rpg/test_sunlight_at_entry.py` runs combat entry with exactly these three facts).

## The candidate (`c12.json`)

| | |
| --- | --- |
| Base | accepted C11, `srd-5-2-1-corpus-8781d4e0-a3b-c11.json`, SHA-256 `787e3068…28af` |
| Release / projection | `5.2.1-corpus.8781d4e0-a3b` / `b6f63629-5934-50cb-b5fd-169681743dba` |
| Schema | `5d-representation-schema-24`, unchanged: `creature_roll_modifier`, the `subject_in_sunlight` predicate and the `d20_test` context are all accepted already |
| Adds | 3 facts, one on each stat block's `traits` component |
| Handling moves | 1: the Shadow's `traits` goes from `prose_bound` to `mixed` (it gains its first typed fact). The two vampires' `traits` are `mixed` already |
| Batch touched | `monsters` only |

The two vampire facts state exactly what the five accepted Sunlight Sensitivity facts state (Disadvantage on the creature's own ability checks and attack rolls while in sunlight), under the entry name "Sunlight". The Shadow's states Disadvantage on D20 Tests as one effect in the schema's `d20_test` context.

## Checks (`validate_c12.py`, result in `validation.json`)

- The source file and the C11 successor read are the pinned ones.
- A sweep of every SRD source file for a "While in sunlight … Disadvantage" clause finds exactly eight stat blocks: the five C11 types and these three. No ninth.
- Each fact is quoted from its pinned line, decodes as an accepted schema-24 fact, sits on a component C11 holds, and duplicates nothing there.
- The vampire facts equal the accepted Sunlight Sensitivity fact, entry name apart.

## Deliberately left as prose

- "The vampire takes 20 Radiant damage if it starts its turn in sunlight" (same sentence group, both vampires). It is a start-of-turn damage rule with no accepted fact family, and Initiative does not read it.
- The Vampire's Shape-Shift precondition ("isn't in sunlight or running water") and the mist form's resistance exception.

## Not done

- **Native SIMULATED preview.** Not part of this candidate. The C11 method re-accepts the touched batch (`monsters`) on a private copy from the prior successor's rendered proposal, which is a private input outside the repository. A builder for it is being prepared separately under `review-15d-m1/native-c12/` and pins this directory's `c12.json`. Acceptance and recording are the Owner's.
- Attack rolls and saving throws by these eight creatures in sunlight. `attacks.py` and `saves.py` still refuse a `stated` predicate; that is unchanged and outside combat entry.

See `DECISION-EVIDENCE.md` for what the Owner is asked to decide.
