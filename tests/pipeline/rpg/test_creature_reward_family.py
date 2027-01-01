"""CRD Issue 15d (C16): the creature templates a defeat pays are generated,
not chosen. Every C16 creature profile prints one Experience Points fact;
each is either admitted (:data:`creature_rewards.REVIEWED_TEMPLATES`) or held
here with a reason the pinned SRD 5.2.1 snapshot or the C16 fact shows.

The rule: pay only where the engine's recorded death is the source's final
death and the printed value is unambiguous. Held, by class:

* ``lair``: prints an in-lair alternative (the SRD defines no lair);
* ``prints_zero``: prints 0 XP (the six spell or magic-item creatures, the
  Seahorse and the Shrieker);
* ``table_discrepancy``: the printed value is not the CR table's (the
  Archmage: 8,000 printed, 8,400 for CR 12);
* ``death_replaced``: a trait replaces or conditions death at 0 Hit Points
  (Undead Fortitude, the Troll's and its limb's Regeneration, the Hydra's
  heads), which the damage path does not execute;
* ``revives``: a trait revives or re-forms it after death (every
  *Restoration*, Death Throes' revival);
* ``unexecuted_hit_point_change``: Hit Points the engine never applies
  (Regeneration at 1+ Hit Points, an Absorption, Split), so a recorded death
  can be premature;
* ``on_death_effect``: the creature dies, but its death triggers a
  mandatory effect the kill does not execute (Death Burst): held as an
  engineering choice, not a source ambiguity;
* ``unapplied_defense``: an always-on trait changes attacks against it and
  the attack path did not read it when C16 screened it (the Invisible
  Stalker's Invisibility), so the kill's own resolution could be wrong.

The classes record C16's historical screening, not the engine's current
behaviour. Since C29 types creature senses (#231 M2), an attack on the
Invisible Stalker reads its standing Invisible and resolves correctly; it is
not yet reclassified for the reward (a separate review of the 77 holds), so
its kill still pays nothing
(``tests/ingestion/mechanical/test_creature_reward_family_on_published_release.py``,
``test_a_held_template_kill_pays_nothing[unapplied_defense]``).

Optional reactions (Parry, Redirect Attack, Deflect Missile and the like)
are not held: the creature may decline them, so a kill without them is a
legal outcome.

Review record: ``review-15d-m1/creature-xp-family/FAMILY.md``.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import cache
from pathlib import Path

import pytest

from afterworlds.ingestion.mechanical.oracle import COMMITTED_ORACLE_DIR
from afterworlds.pipeline.rpg import creature_rewards, initiative_roster
from tests.services.dnd5e_state.builders import real_index

_REPO = Path(__file__).resolve().parents[3]
_SNAPSHOT = _REPO / "docs" / "sources" / "community" / "dnd-5e-srd-markdown"
#: The selected C30 successor, which carries C16's XP facts unchanged.
_ORACLE = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
_HEADING = re.compile(r"#{2,4} (.+?)\s*$")
_SECTIONS = {"Traits", "Actions", "Bonus Actions", "Reactions", "Legendary Actions"}
_CR = re.compile(r"\*\*CR\*\* (\S+) \((?:XP )?([\d,]+)")

#: ``monsters.md`` "Experience Points by Challenge Rating".
TABLE: dict[str, tuple[int, ...]] = {
    "0": (0, 10),
    "1/8": (25,),
    "1/4": (50,),
    "1/2": (100,),
    "1": (200,),
    "2": (450,),
    "3": (700,),
    "4": (1100,),
    "5": (1800,),
    "6": (2300,),
    "7": (2900,),
    "8": (3900,),
    "9": (5000,),
    "10": (5900,),
    "11": (7200,),
    "12": (8400,),
    "13": (10000,),
    "14": (11500,),
    "15": (13000,),
    "16": (15000,),
    "17": (18000,),
    "18": (20000,),
    "19": (22000,),
    "20": (25000,),
    "21": (33000,),
    "22": (41000,),
    "23": (50000,),
    "24": (62000,),
    "25": (75000,),
    "26": (90000,),
    "27": (105000,),
    "28": (120000,),
    "29": (135000,),
    "30": (155000,),
}

_LAIR = (
    "monsters.aboleth.aboleth",
    "monsters.black_dragons.adult_black_dragon",
    "monsters.black_dragons.ancient_black_dragon",
    "monsters.blue_dragons.adult_blue_dragon",
    "monsters.blue_dragons.ancient_blue_dragon",
    "monsters.brass_dragons.adult_brass_dragon",
    "monsters.brass_dragons.ancient_brass_dragon",
    "monsters.bronze_dragons.adult_bronze_dragon",
    "monsters.bronze_dragons.ancient_bronze_dragon",
    "monsters.copper_dragons.adult_copper_dragon",
    "monsters.copper_dragons.ancient_copper_dragon",
    "monsters.gold_dragons.adult_gold_dragon",
    "monsters.gold_dragons.ancient_gold_dragon",
    "monsters.green_dragons.adult_green_dragon",
    "monsters.green_dragons.ancient_green_dragon",
    "monsters.kraken.kraken",
    "monsters.lich.lich",
    "monsters.mummies.mummy_lord",
    "monsters.red_dragons.adult_red_dragon",
    "monsters.red_dragons.ancient_red_dragon",
    "monsters.silver_dragons.adult_silver_dragon",
    "monsters.silver_dragons.ancient_silver_dragon",
    "monsters.sphinxes.sphinx_of_lore",
    "monsters.sphinxes.sphinx_of_valor",
    "monsters.vampires.vampire",
    "monsters.white_dragons.adult_white_dragon",
    "monsters.white_dragons.ancient_white_dragon",
)
_ZERO = (
    "animals.seahorse",
    "magic_items.figurine_of_wondrous_power.giant_fly",
    "magic_items.mysterious_deck.avatar_of_death",
    "monsters.fungi.shrieker_fungus",
    "spells.animate_objects.animated_object",
    "spells.find_steed.otherworldly_steed",
    "spells.giant_insect.giant_insect",
    "spells.summon_dragon.draconic_spirit",
)
#: Lifecycle holds: template -> (class, the trait the snapshot prints).
_TRAITS: dict[str, tuple[str, str]] = {
    "monsters.zombies.zombie": ("death_replaced", "Undead Fortitude"),
    "monsters.zombies.ogre_zombie": ("death_replaced", "Undead Fortitude"),
    "monsters.troll.troll": ("death_replaced", "Regeneration"),
    "monsters.troll.troll_limb": ("death_replaced", "Regeneration"),
    "monsters.hydra.hydra": ("death_replaced", "Multiple Heads"),
    "monsters.lemure.lemure": ("revives", "Hellish Restoration"),
    "monsters.hezrou.hezrou": ("revives", "Demonic Restoration"),
    "monsters.marilith.marilith": ("revives", "Demonic Restoration"),
    "monsters.vrock.vrock": ("revives", "Demonic Restoration"),
    "monsters.nalfeshnee.nalfeshnee": ("revives", "Demonic Restoration"),
    "monsters.glabrezu.glabrezu": ("revives", "Demonic Restoration"),
    "monsters.chain_devil.chain_devil": ("revives", "Diabolical Restoration"),
    "monsters.barbed_devil.barbed_devil": ("revives", "Diabolical Restoration"),
    "monsters.bone_devil.bone_devil": ("revives", "Diabolical Restoration"),
    "monsters.pit_fiend.pit_fiend": ("revives", "Diabolical Restoration"),
    "monsters.horned_devil.horned_devil": ("revives", "Diabolical Restoration"),
    "monsters.erinyes.erinyes": ("revives", "Diabolical Restoration"),
    "monsters.ice_devil.ice_devil": ("revives", "Diabolical Restoration"),
    "monsters.solar.solar": ("revives", "Exalted Restoration"),
    "monsters.planetar.planetar": ("revives", "Exalted Restoration"),
    "monsters.deva.deva": ("revives", "Exalted Restoration"),
    "monsters.rakshasa.rakshasa": ("revives", "Fiendish Restoration"),
    "monsters.spirit_naga.spirit_naga": ("revives", "Fiendish Restoration"),
    "monsters.guardian_naga.guardian_naga": ("revives", "Celestial Restoration"),
    "monsters.djinni.djinni": ("revives", "Elemental Restoration"),
    "monsters.efreeti.efreeti": ("revives", "Elemental Restoration"),
    "monsters.balor.balor": ("revives", "Death Throes"),
    "monsters.shield_guardian.shield_guardian": (
        "unexecuted_hit_point_change",
        "Regeneration",
    ),
    "monsters.oni.oni": ("unexecuted_hit_point_change", "Regeneration"),
    "monsters.flesh_golem.flesh_golem": (
        "unexecuted_hit_point_change",
        "Lightning Absorption",
    ),
    "monsters.shambling_mound.shambling_mound": (
        "unexecuted_hit_point_change",
        "Lightning Absorption",
    ),
    "monsters.clay_golem.clay_golem": (
        "unexecuted_hit_point_change",
        "Acid Absorption",
    ),
    "monsters.iron_golem.iron_golem": (
        "unexecuted_hit_point_change",
        "Fire Absorption",
    ),
    "monsters.black_pudding.black_pudding": ("unexecuted_hit_point_change", "Split"),
    "monsters.ochre_jelly.ochre_jelly": ("unexecuted_hit_point_change", "Split"),
    "monsters.mephits.dust_mephit": ("on_death_effect", "Death Burst"),
    "monsters.mephits.ice_mephit": ("on_death_effect", "Death Burst"),
    "monsters.mephits.magma_mephit": ("on_death_effect", "Death Burst"),
    "monsters.mephits.steam_mephit": ("on_death_effect", "Death Burst"),
    "monsters.magmin.magmin": ("on_death_effect", "Death Burst"),
    # "The stalker has the Invisible condition": held by C16's screening,
    # when the attack path read only recorded conditions and a hit could
    # skip its Disadvantage. C29's typed sight now applies it; the hold
    # stays until the reward review reclassifies it (module docstring).
    "monsters.invisible_stalker.invisible_stalker": (
        "unapplied_defense",
        "Invisibility",
    ),
}
#: Every held template and its class.
HELD: dict[str, str] = {
    **{t: "lair" for t in _LAIR},
    **{t: "prints_zero" for t in _ZERO},
    "monsters.mages.archmage": "table_discrepancy",
    **{t: c for t, (c, _) in _TRAITS.items()},
}
#: Wording an admitted stat block must never carry in its own text. A trait
#: named "... Restoration" revives; the spells *Lesser* and *Greater
#: Restoration*, which some cast on others, are not traits.
_LIFECYCLE_WORDS = (
    "reviv",
    "Restoration._**",
    "Regeneration",
    "Absorption",
    "Death Burst",
    "Death Throes",
    "Fortitude",
    "Split",
    "Multiple Heads",
    "dies only if",
    "Misty Escape",
    "Spirit Jar",
    "has the Invisible condition",
)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


@cache
def _blocks() -> dict[str, str]:
    """Each stat block's text by heading slug; a block's own sub-headings
    (Traits, Actions, ...) stay in it."""
    out: dict[str, list[str]] = {}
    for name in initiative_roster.SNAPSHOT_SHA256:
        current: list[str] | None = None
        for line in (_SNAPSHOT / name).read_text(encoding="utf-8").splitlines():
            found = _HEADING.match(line)
            if found and found.group(1) not in _SECTIONS:
                current = out.setdefault(_slug(found.group(1)), [])
            elif current is not None:
                current.append(line)
    return {k: "\n".join(v) for k, v in out.items()}


def test_every_stat_block_sub_heading_is_a_known_section() -> None:
    """A ``####`` heading inside a profile's block is one of the five
    sections, so no stat block text escapes into a stray block unchecked."""
    stems = {stem for stem, _, _ in _printed().values()}
    for name in initiative_roster.SNAPSHOT_SHA256:
        current = None
        for line in (_SNAPSHOT / name).read_text(encoding="utf-8").splitlines():
            found = _HEADING.match(line)
            if not found:
                continue
            title = found.group(1)
            if line.startswith("#### ") and current in stems:
                assert title in _SECTIONS, (current, title)
            elif title not in _SECTIONS:
                current = _slug(title)


@cache
def _printed() -> dict[str, tuple[str, int, int | None]]:
    """Each C16 creature template's semantic key and its one XP fact."""
    oracle = json.loads(_ORACLE.read_text(encoding="utf-8"))
    out: dict[str, tuple[str, int, int | None]] = {}
    for c in oracle["representation"]["components"]:
        facts = [
            f for f in c["facts"] if f.get("family") == "creature_experience_points"
        ]
        if facts:
            assert c["record_key"] not in out and len(facts) == 1, c["record_key"]
            (f,) = facts
            out[c["record_key"]] = (
                c["semantic_key"],
                f["experience_points"],
                f["in_lair"],
            )
    return out


def test_the_snapshot_is_the_pinned_one() -> None:
    for name, digest in initiative_roster.SNAPSHOT_SHA256.items():
        assert hashlib.sha256((_SNAPSHOT / name).read_bytes()).hexdigest() == digest


def test_every_profile_is_admitted_or_held_for_a_shown_reason() -> None:
    printed = _printed()
    blocks = _blocks()
    assert len(printed) == 336
    assert set(HELD) <= set(printed)
    assert set(printed) - set(HELD) == creature_rewards.REVIEWED_TEMPLATES
    assert len(creature_rewards.REVIEWED_TEMPLATES) == 259
    for template, why in HELD.items():
        stem, xp, lair = printed[template]
        text = blocks.get(stem, "")
        if why == "lair":
            assert lair is not None, template
        elif why == "prints_zero":
            assert xp == 0, template
        elif why == "table_discrepancy":
            cr, value = _CR.findall(text)[0]
            assert int(value.replace(",", "")) == xp not in TABLE[cr], template
        else:
            trait = _TRAITS[template][1]
            assert f"**_{trait}" in text, (template, trait)
    # Of the two value-based classes, the reader refuses on its own too; the
    # lifecycle classes are refused only because they are not admitted.
    assert {why for why in HELD.values()} == {
        "lair",
        "prints_zero",
        "table_discrepancy",
        "death_replaced",
        "revives",
        "unexecuted_hit_point_change",
        "on_death_effect",
        "unapplied_defense",
    }


@pytest.mark.parametrize("template", sorted(creature_rewards.REVIEWED_TEMPLATES))
def test_an_admitted_template_prints_one_ordinary_value(template: str) -> None:
    """Its source block exists, carries no lifecycle wording, and prints the
    C16 fact, which is the CR table's value and pays at least 1."""
    stem, xp, lair = _printed()[template]
    text = _blocks()[stem]
    assert lair is None and xp >= 1
    [(cr, value)] = _CR.findall(text)
    assert int(value.replace(",", "")) == xp and xp in TABLE[cr]
    assert not [w for w in _LIFECYCLE_WORDS if w in text], template


def test_admitting_a_lifecycle_template_would_fail_the_word_check() -> None:
    """Negative control: each lifecycle-held stat block carries wording the
    admitted check rejects, so moving one into the family fails the pin
    even if the held map were edited with it."""
    printed, blocks = _printed(), _blocks()
    for template in _TRAITS:
        text = blocks[printed[template][0]]
        assert [w for w in _LIFECYCLE_WORDS if w in text], template


def test_every_admitted_template_pays_its_printed_value_on_the_bound_index() -> None:
    """The reader's authority path, for every admitted template on the C16
    index: the template certifies and pays exactly its printed value."""
    index = real_index()
    printed = _printed()
    for template in sorted(creature_rewards.REVIEWED_TEMPLATES):
        digest, xp = creature_rewards.printed_experience_points(index, template)
        assert digest and xp == printed[template][1], template


@pytest.mark.parametrize(
    "template",
    [
        "monsters.lich.lich",  # lair: refused by the value check as well
        "animals.seahorse",  # prints 0
    ],
)
def test_a_value_held_template_is_refused_by_the_value_check_too(
    template: str,
) -> None:
    with pytest.raises(creature_rewards.Unproved):
        creature_rewards.printed_experience_points(real_index(), template)


def test_a_missing_fact_is_refused_as_missing_authority(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An index whose template states no XP fact (a binding older than C16
    behaves so) pays nothing."""
    monkeypatch.setattr(creature_rewards, "facts_of", lambda *_a: ())
    with pytest.raises(
        creature_rewards.Unproved,
        match="^no single printed value without a lair variant$",
    ):
        creature_rewards.printed_experience_points(real_index(), "animals.wolf")
