# C13 decision evidence (CRD Issue 15d): for the Owner

Nothing here is decided. Each item names the question, the evidence and a recommendation.

## D1. Should a character's Hit Point rules be typed in a successor (C13)?

**Evidence.** Acceptance criterion 2 of #231 requires the maximum to be validated "against the bound rules" before setup or level-up is committed. C12 types none of those rules: the twelve Hit Point Dice, both by-class tables, the gain rule, the Constitution rule, Dwarven Toughness and Draconic Resilience are prose. 2b's own model says so (`ClassLevel.hit_die` is "recorded rather than derived: the class's die is printed in prose, so code does not invent it"). Writing the numbers into the adapter would put mechanical canon outside the Rules Package (invariant 8, AC5).

**Recommendation.** Yes. Authorize the native preview of `c13.json` with the schema-25 delta, then decide acceptance on that preview's digest.

**A consequence to weigh.** Once a successor states these rules, setup refuses a character whose maximum is not the one its build states, and refuses one that records no evidence of how each level's Hit Points were gained. Sheets accepted earlier keep playing; they are asked for that evidence only when they are advanced or repaired. Test fixtures that seed arbitrary maximums through setup will need legal values at the recording.

**Until then.** Under C12, setup still admits any maximum (the priority finding stays open), and an advancement or a change to a stored maximum is refused before any write. The alternative is to refuse character creation outright until C13 is recorded; that would remove character creation from the current release, so it is not recommended.

## D2. Does a roll that code did not generate count as a recorded Hit Point roll?

**Evidence.** AC2 says to accept "recorded HP rolls or the permitted fixed increase". Invariant 10 makes dice generation code-owned. A character pasted in as a completed sheet at level 5 has four rolls made at a table, outside the product. The product has no level-up flow, so no code-rolled Hit Point die exists yet.

**Options.** (a) Accept a die result the Sojourner reports, within the die's range, as recorded evidence; require a code-generated roll only for a level gained inside the product, when that flow exists. (b) Accept only the fixed value for any level the product did not roll. (c) Accept reported rolls everywhere.

**Recommendation.** (a). The delivered check takes a recorded result within the die's range and does not record who rolled it; choosing (a) or (b) later adds an origin to the evidence and changes nothing in this candidate.

## D3. May recorded evidence ever be corrected?

**Evidence.** If a recorded roll could be replaced, a repair could record whatever rolls sum to a wanted maximum. The delivered path therefore lets a sheet with no evidence supply it once, and after that only adds levels.

**Options.** (a) As delivered: recorded evidence is final. (b) Allow a correction through a support or GameMaster path with an audit record.

**Recommendation.** (a) for v1; (b) only if playtests show honest mistakes that need fixing.

## D4. Which operations wait for missing evidence?

**Evidence.** AC2: "request the needed evidence or choice before the affected operation". The maximum is read by damage (death by massive damage), the Bloodied test and healing caps on every turn.

**Options.** (a) As delivered: only an advancement or a repair of the sheet waits; ordinary turns keep using the stored maximum. (b) Every turn of a character with missing evidence waits, once a successor states the rules.

**Recommendation.** (a). (b) would stop every existing character at its next turn.

## D5. Does an attunement increase belong in the stored maximum?

**Evidence.** One magic weapon raises the maximum by 1 per level attained "while you are attuned" (`magic-items.md`:1175). It comes and goes with attunement. ADR-0003 stores the maximum as authoritative, and state already keeps a *reduction* apart from it (`maximum_reduction`).

**Options.** (a) Keep it out of the stored maximum and apply it as an active item effect when items are executed (milestone 4). (b) Fold it into the stored maximum whenever attunement changes.

**Recommendation.** (a). It is left prose in this candidate either way.

## D6. Readings to confirm

Stated in `c13.json` under `readings_to_check`. The two that change a number:

- **The fixed value and the minimum.** "(minimum of 1)" is printed beside the rolled total. The candidate records the minimum on the gain rule, and the check applies it to the fixed value as well, reading the fixed value as standing in for the die roll. The other reading lets a fixed 4 with a modifier of −5 lower the maximum by 1.
- **A minimum followed by a modifier increase.** A level raised to the minimum keeps it, and a later Constitution increase adds 1 per level on top, so the result depends on the modifier when the level was gained. Nothing records that. The check refuses such a sheet as not established instead of guessing; it can arise only for a character with a negative Constitution modifier at some level and a later Constitution increase.
