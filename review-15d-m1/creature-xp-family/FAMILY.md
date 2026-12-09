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

* The reward trusts the delivered attack record. Defensive reactions and
  contributors on the attack path (Parry, Redirect Attack, Deflect Missile,
  Evasion and others) belong to the attack family's own guards and rows.
* Party division and qualifying recipients: SRD 5.2.1 has no rule. The
  competing policies and their source lines are in
  `docs/architecture/issue-15d-srd-playability.md`, "Surfaced for the Owner".
* Neutralization other than a kill (knockout, surrender, capture) remains
  held.
* The held lifecycle creatures' deaths are themselves open rows in the
  damage family. These are the Zombie and Troll priority findings, and
  Death Burst is not executed either. This branch does not touch the damage
  path.

## Handoff to `crd-15d/visible-creature-reward` (via Codex)

When first checked, the branch had no commits ahead of this one. At handoff
it had two: `2cd5eed4` and `188901c3`. Together they change
`creature_rewards.py` (the `SceneSeen` stamp, with `_killed` now requiring
`observed`), the orchestrator, `sequence`, `service` and `steps`, and add
about 240 lines to `test_creature_reward_on_published_release.py`.

What integration needs:

* `creature_rewards.py`: their docstring bullet and imports sit near this
  batch's docstring paragraph and the `REVIEWED_TEMPLATES` / helper edits.
  Expect adjacent hunks and keep both.
* `test_creature_reward_family_on_published_release.py` kills creatures in
  stories with no scene. Under their rule, those kills are never stamped
  `observed`. The CR-spread and threshold tests would then refuse unless
  they adopt the observation branch's scene setup. The held-class tests
  refuse either way, but on "template not reviewed" before the
  observation check, so their logged reason is unchanged.

The merge was not dry-run here, because `git merge-tree` was denied in this
session.

This batch changes only:

* `src/afterworlds/pipeline/rpg/creature_rewards.py`. `REVIEWED_TEMPLATES`
  is widened, and `printed_experience_points` is extracted from
  `creature_reward`. A missing index now logs "authority not resolved".
  `_killed` and `_defeats`, the visibility predicate included, are
  unchanged.
* tests: `tests/pipeline/rpg/test_creature_reward_family.py` and
  `tests/ingestion/mechanical/test_creature_reward_family_on_published_release.py`
  (both new). In `test_creature_reward_on_published_release.py`, only one
  parameter changed: the held-template example moved from Ape to Zombie;
* docs and evidence: `docs/architecture/issue-15d-srd-playability.md`,
  `review-15d-m1/xp-advancement/EVIDENCE.md` and this directory.

It does not change any view, route, the frontend, the Writer's text or the
player-visible surface.
