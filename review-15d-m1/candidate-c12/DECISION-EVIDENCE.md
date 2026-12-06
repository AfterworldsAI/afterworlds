# C12 decision evidence (CRD Issue 15d): for the Owner

Nothing here is decided. Each item names the question, the evidence and a recommendation.

## D1. Should the three sunlight rules be typed in a successor (C12)?

**Evidence.** The Owner ruling of 6 December 2026 applies to eight stat blocks and says code applies "the creature's source-backed consequence". C11 types the consequence for five. For the Shadow, Vampire Spawn and Vampire it is prose (`monsters-A-Z.md` lines 14965, 17606, 17706), so code has nothing source-backed to apply. Hardcoding the three penalties in the adapter would put mechanical canon outside the Rules Package (invariant 8, AC5).

**Recommendation.** Yes: accept the three facts in `c12.json` as designed, then authorize the native preview and recording. The family and shape are the accepted ones; there is no schema change.

**A consequence to weigh.** Typing the Shadow's rule on D20 Tests also reaches its saving throws and attack rolls, and `saves.py` and `attacks.py` refuse any trait with a stated condition (they do not take a sunlight determination yet). So with C12 recorded, a Shadow's saving throw, which today rolls with no sunlight penalty wherever it stands, would be refused until those paths read the determination. The vampires' facts name ability checks and attack rolls only, so their saves are unaffected. None of the three profiles' attack entries is on the executable roster today, so no attack that works now would stop. Recommendation: accept this trade (a refusal in place of a roll that is wrong in sunlight) and extend the determination to saves and attacks as the next slice; the alternative is to hold C12 until that slice is ready.

**Until then.** On C11 the three roll Initiative only when the GameMaster determines they are not in sunlight. In sunlight, or when the conditions are ambiguous, the entry is refused before any die and nothing is written. This is a guarded refusal: the rows stay open.

## D2. Shadow: one `d20_test` effect, or three?

**Evidence.** The source says "Disadvantage on D20 Tests". The schema's `RollContext.D20_TEST` exists for a rule the source states once about all three kinds of roll, and the Initiative path already reads it (`checks.initiative_contexts`).

**Recommendation.** One effect in `d20_test`, as written in `c12.json`.

## D3. Vampires: entry name and component

**Evidence.** The clause is printed under the bold sub-entry "Sunlight" of the Vampire Weakness trait. C11 keeps both in each profile's `traits` component.

**Recommendation.** Entry "Sunlight" on `traits`. The alternative is entry "Vampire Weakness"; it changes only the label recorded as the Disadvantage's source.

## D4. The 20 Radiant damage at the start of a turn in sunlight

**Evidence.** Same sentence group, both vampires. No accepted family states start-of-turn damage, and combat entry does not need it.

**Recommendation.** Leave it prose-bound in C12 and track it with the creature-trait rows of milestone 4. Adding it here would need a new family and a schema change, which this bounded candidate avoids.
