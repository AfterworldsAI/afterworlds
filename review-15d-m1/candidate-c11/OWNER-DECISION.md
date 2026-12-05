# Owner Decision needed: turn order for creatures that effects create (C11)

**What is settled and ready for review.** Every creature stat block's Initiative entry (336 of 336: 332 printed values, and 4 recorded as printing none) and every subclass feature's gain level (58 of 58). See `README.md`. Neither needs a ruling.

**What this decision is, and isn't.** D1 and D2 are design decisions about what this update records. Answering them accepts nothing. Acceptance is a separate, later Owner act on the exact native SIMULATED package (`README.md`, "What comes next", steps 3 and 4).

**What isn't settled.** Some creatures enter a fight only because a spell, item or trait creates them, and the source then fixes when they act. Two questions follow.

## D1: Should this update also record those turn-order rules?

`correspondence.json` › `entry_routes` traces 25 creating effects, in 27 rows (Create Undead and the Mysterious Deck have two each). The source states a placement rule in 15 of them:
- **13** say the creature acts **immediately after its creator**: Animate Objects, Giant Insect, Summon Dragon, Bag of Tricks, the four elemental-commanding items, Elemental Gem, Figurine of Wondrous Power, Staff of the Python, the Treant's Animate Trees and the Troll's Loathsome Limbs.
- **Find Steed** says it **shares the caster's count**, with a branch (D2).
- **Find Familiar** says the familiar **rolls its own Initiative**. Pact of the Chain's special forms (Imp, Pseudodragon and others) are Find Familiar familiars, so the same rule covers them; no separate fact is needed.

The other nine effects say nothing, so the general rule applies: each new combatant rolls. These are Animate Dead, Create Undead, Finger of Death, Phantom Steed, Simulacrum, Feather Token, Horn of Valhalla, Manual of Golems and the Mysterious Deck (Knight and Skull).

The search behind these rows found effects by stat-block wording and bold creature names. The validator proves only that no *placement clause* in the four creature files is untraced. It doesn't prove that every creating effect was found.

**Examples of what changes in play:**
- **Giant Insect** (`spells.md`:2750). Its stat block prints no Initiative. Without the spell's rule it has no legal place in combat at all. The same holds for the Animated Object, Otherworldly Steed and Draconic Spirit.
- **Troll Limb** (`monsters-A-Z.md`:17246). The source says "The limb acts immediately after the troll's turn." Today's code has no path that severs a limb, but the Initiative allowlist admits the limb's own +1. If a GameMaster placed a Troll Limb in a fight, the code would roll it and get the order wrong.
- **Lion.** A lion placed by the GameMaster rolls its own +2. A lion from a Figurine of Wondrous Power acts immediately after its owner. The stat block is the same in both cases; the creating effect decides.

**Options:**
- **A. Record them now, in this update. (Recommended.)** Add a small schema-24 fact on each of the 15 creating effects' components. It holds only what the source prints: act immediately after the creator, share the creator's count, or roll its own. This makes every one of the 336 creatures accountable in milestone 1, and it lets the milestone-1 code place the Troll Limb correctly. It touches components in batches this update already changes (spells, magic items, monsters).
- **B. Record the creatures' own Initiative only.** The 15 rules stay as prose until each effect's own operation is delivered (spells in milestone 3, items in milestone 4). Until then the code precisely refuses the 6 creatures that can enter play only through an effect that fixes their turn: the four spell creatures, the Troll Limb and the Figurine's Giant Fly. Milestone 1's Initiative exit then closes for 330 creatures, and those 6 stay open.

**Why A:** the rules are short, fixed and printed. Milestone 1 asks for "the correct printed result or applicable source rule for each profile". A refusal alone doesn't meet that for these 6. How a GameMaster brings a summoned creature into a fight before casting is delivered is a separate question for the milestone-1 code, not for this data.

## D2 (only if A): Find Steed when nobody rides it

`spells.md`:2315: *"In combat, it shares your Initiative count, and it functions as a controlled mount while you ride it … If you have the Incapacitated condition, the steed takes its turn immediately after yours and acts independently."*

The source fixes the order only for the Incapacitated case. While you ride it, the controlled-mount rule applies: it moves on your turn (`playing-the-game.md`:1112). When nobody rides it and you aren't Incapacitated, the text says only that the steed shares your count.

**Options:**
- **(a) Treat a shared count as a tie. (Recommended.)** The Ties rule decides: "The GM decides the order if the tie is between a monster and a player character" (`playing-the-game.md`:897). This adds nothing the text doesn't say, and the GameMaster's decision is recorded.
- **(b)** Always immediately after the caster, as the sibling summons say. This is simpler, but it imports words this spell doesn't print.

## Readings to check (typed as printed; no ruling needed unless you disagree)

| Creature | Printed | Note |
| --- | --- | --- |
| Archmage | +7 (17) | Dexterity +2 and Proficiency Bonus +4 can't make +7. The excess, 5, equals its Intelligence modifier, but no trait states it. The official PDF prints the same (p.305). The monster rules say "Use the modifier when you roll", so +7 is recorded. |
| Gray Ooze | −2 (13) | The modifier is its Dexterity. Nothing gives it Advantage, yet the score is 5 above 10 − 2. The official PDF prints the same (p.293). Recorded as printed. Today nothing reads the score: Initiative is always rolled. |
| Invisible Stalker | +7 (22) | The score includes +5 for Advantage from its permanent Invisible condition (`rules-glossary.md`:986, 992). When rolled, the code must apply that Advantage, never +5 to the roll. |

**Your reply can be short**, for example: "D1 A, D2 a, readings fine." Neither choice changes the 336 Initiative facts (332 printed values, 4 printing none) or the 58 gain levels. The reply settles design only; it is not acceptance of the later simulated package.
