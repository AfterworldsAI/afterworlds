# Creature reward family: source review (CRD Issue 15d, C16)

Branch `crd-15d/solo-creature-xp`, 8 December 2026. The C16 package and the
pinned SRD 5.2.1 snapshot are the inputs. The digests are
`initiative_roster.SNAPSHOT_SHA256` for `animals.md` and `monsters-A-Z.md`.

## Rule

A creature's printed XP is paid only if both hold:

* its stat block was screened for traits that change its death, its Hit
  Points, or attacks against it, and has none that the engine fails to
  execute;
* the printed value is unambiguous.

This is what was reviewed, and no more: the 173 entry names, and the text of
every name that could bear on death, Hit Points or attacks against the
creature. Optional reactions are not held: the creature may decline them,
so a kill without them is a legal outcome.

The engine kills every creature at 0 Hit Points through the generic monster
death (`pipeline/rpg/damage.py`). It has no lifecycle gate. The allowlist is
therefore the only thing keeping an unsupported death from paying.

## How it was reviewed

`inventory.py` (stdlib only; run it with the repository root as its
argument) produces three files:

* `inventory.json`: each of the 336 C16 profiles, with its fact, the source
  CR line, and the line comparison against the oracle and the CR table;
* `flagged.md`: every source line matching death, 0 Hit Point, revival or
  healing wording, 115 profiles in all;
* `entry-names.md`: the 173 distinct trait, reaction and bonus-action names.
  This is the corpus-side pass, so a trait the wording regex missed is still
  reviewed by name.

Results:

* 329 printed values equal the C16 fact and the CR table;
* the Archmage prints 8,000, where the CR 12 table gives 8,400;
* the six spell or magic-item creatures have no `monsters-A-Z.md` block, and
  all six print 0;
* four dragon blocks print `(450 XP; …)` instead of `(XP 450; …)`; they were
  parsed, and they match.

`admitted.py` prints the admitted list from the test's `HELD` map. The pin
is `tests/pipeline/rpg/test_creature_reward_family.py`.

## Held: 77 profiles (259 admitted)

| Class | Members | Why |
|---|---|---|
| `lair` | 27: adult and ancient dragons, Aboleth, Kraken, Lich, Mummy Lord, both Sphinxes of Lore and Valor, Vampire | The SRD defines no lair, so the value is ambiguous |
| `prints_zero` | 8: Otherworldly Steed, Giant Fly, Giant Insect, Animated Object, Draconic Spirit, Avatar of Death, Seahorse, Shrieker | Nothing to pay |
| `table_discrepancy` | Archmage | Printed 8,000; the CR 12 table gives 8,400 |
| `death_replaced` | Zombie, Ogre Zombie (Undead Fortitude); Troll, Troll Limb (Regeneration: "dies only if it starts its turn with 0 Hit Points and doesn't regenerate"); Hydra (Multiple Heads, plus head regrowth and its 20 Hit Points) | The source's 0-HP outcome is not the generic death |
| `revives` | Lemure (Hellish); Hezrou, Marilith, Vrock, Nalfeshnee, Glabrezu (Demonic); seven devils (Diabolical); Solar, Planetar, Deva (Exalted); Rakshasa, Spirit Naga (Fiendish); Guardian Naga (Celestial); Djinni, Efreeti (Elemental); Balor (Death Throes revival) | The death is not final. Several turn on a plane or a condition the engine does not know |
| `unexecuted_hit_point_change` | Shield Guardian, Oni (Regeneration at 1+ HP); Flesh Golem, Shambling Mound (Lightning Absorption); Clay Golem (Acid); Iron Golem (Fire); Black Pudding, Ochre Jelly (Split) | The engine never applies these Hit Points, so its record can show a death too early. Split replaces the creature with two new ones |
| `on_death_effect` | Dust, Ice, Magma, Steam Mephit; Magmin (Death Burst) | The death is final, but the kill does not execute the burst. Held by engineering choice, which is reversible |
| `unapplied_defense` | Invisible Stalker ("has the Invisible condition") | `conditions.effective` reads recorded conditions only, so a hit can skip the Disadvantage the trait imposes |

Always-on traits screened and not held:

* Corrosive Form (Gray Ooze) and the Fire Auras: these harm the attacker or
  its weapon after the hit, and they do not change whether the hit kills.
* Amorphous, Air Form, Water Form, Earth Glide, Incorporeal Movement:
  movement only.
* Transparent (Gelatinous Cube): noticing it is a Perception question, not
  an attack modifier.
* Reflective Carapace (Tarrasque): spells only.
* Shadow Stealth and the Imp's, Quasit's and Sprite's Invisibility: actions
  the creature takes, not always-on.

## Names reviewed and admitted

These are not lifecycle traits:

* Shape-Shift: lycanthropes, Doppelganger, Mimic, hags, Imp, Quasit, Oni,
  Incubus, Succubus. The text changes form only. None reverts on death.
* Stake to the Heart (Vampire Spawn): an additional destruction route,
  never a survival.
* Sunlight and Running Water: these deal damage the engine does not apply.
  That can make the Hit Point ledger too high, so a death comes late; it is
  never premature.
* Swarm: "can't regain Hit Points".
* The curses that make a target "instead" become a lycanthrope, the Wight's
  and the Shadow's risen dead, the Phase Spider's and the Vampire Familiar's
  Stable target, and the Gibbering Mouther's absorption. Each concerns the
  target, not this creature.
* The Ghost's Possession and the Night Hag's Soul Bag. These concern another
  body or an object.
* Legendary Resistance and Legendary Actions on non-lair blocks (the
  Tarrasque, the Unicorn). These are not death or Hit Point effects.
* Divine Aid and Unicorn's Blessing (*Lesser* and *Greater Restoration*):
  spells cast on others.

Self-healing actions are refused by the roster, not skipped:

* Vampire Spawn Bite and Will-o'-Wisp Consume Life are not in
  `roster.EXECUTABLE`.
* Will-o'-Wisp Shock is executable and does not heal.

## Boundaries (not decided here)

* The reward trusts the delivered death record, whoever caused it.
  Defensive reactions and contributors on the attack path (Parry, Redirect
  Attack, Deflect Missile, Evasion and others) belong to the attack
  family's own guards and rows.
* The held lifecycle creatures' deaths are themselves open rows in the
  damage family. These are the Zombie and Troll priority findings, and
  Death Burst is not executed either. This family does not touch the damage
  path.

## Integration into `crd-15d/encounter-xp-pool` (8 December 2026)

This family (`crd-15d/solo-creature-xp` at `4dc13601`) was integrated into
the encounter settlement, not merged as a git merge: the merge command was
not available in that session, so each file was taken from `4dc13601`
(`git diff --stat 4dc13601 HEAD` shows only the edits below) and the
overlaps were resolved by hand. `4dc13601` is therefore not an ancestor of
this branch: do not merge `crd-15d/solo-creature-xp` again.

* `creature_rewards.py`: this family's `REVIEWED_TEMPLATES` (259) and
  `printed_experience_points` are kept. The proof around them is the
  settlement's: party division and the Owner's decisions relayed in
  `docs/architecture/issue-15d-srd-playability.md` ("Encounter
  settlement"). There is no visibility predicate or character-only kill any
  more; a defeat is any delivered record that set the creature dead within
  its encounter, or a GameMaster-determined neutralization. Refusals inside
  the module raise `Unproved`; the settlement logs one reason.
* `crd-15d/visible-creature-reward` (the observed-kill stamp) is obsolete
  under the Owner's decision that payment has no observation or
  roll-visibility prerequisite, and is not merged.
* `test_creature_reward_family_on_published_release.py`: each witness now
  fights a tracked encounter (a club kill) and settles it. The CR spread,
  the held-class kills and the Fighter 1 threshold path keep their
  assertions.
* `test_creature_reward_family.py`: unchanged except that the value check
  raises `Unproved` instead of logging.
* `admitted.txt` stays deleted (as at `adcc7184`); `admitted.py` prints the
  list.

The same 259/77 split gates a `neutralized` defeat, although most lifecycle
holds concern a death.
