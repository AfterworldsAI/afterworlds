# ruff: noqa: E501  -- source quotes and digests must stay verbatim
"""Derive raw candidate C11 (CRD Issue 15d milestone 1): creature Initiative
authority for every accepted creature profile, and the gain level of every
subclass feature. REVIEW MATERIAL ONLY: nothing is accepted, minted, recorded or
published. The accepted C10 successor, the C10 raw correspondence and every
source file are digest-checked and only read. Run from the repository root:

    python -X utf8 review-15d-m1/candidate-c11/derive_c11.py

Writes ``c11.json`` (the candidate), ``correspondence.json`` (one row per
creature profile, subclass feature, excluded option record and creature entry
route) and ``inventory.json`` (the counts). Byte-identical across runs.

Part A, ``creature_initiative`` (proposed schema 24, see ``schema-24-delta.md``):
the printed Initiative entry, modifier and score, as printed and never
decomposed; a profile that prints no Initiative entry carries the fact with
both values absent, a positive statement (the ``creature_skills`` precedent).

Part B, ``progression_entry`` (an accepted schema-3 family, no schema change):
one fact per subclass feature on the feature's own component, at the class
level its ``Level N:`` heading prints, keyed by the feature's record key.

Part C, the turn placement an effect fixes for the creature it creates, is
traced in ``correspondence.json`` and not typed in ``c11.json``. The Owner
approved D1 A and D2 a (2026-12-05): explicit placements are recorded by the
native schema-24 build from these rows.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path.cwd()
sys.path.insert(0, str(REPO / "src"))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    representation_schema_hash,
)
from afterworlds.pipeline.rpg import initiative_roster  # noqa: E402

assert Path(afterworlds.__file__).resolve().is_relative_to(REPO / "src"), (
    "afterworlds must import from this worktree's src/",
    afterworlds.__file__,
)

HERE = REPO / "review-15d-m1/candidate-c11"
SRC = REPO / "docs/sources/community/dnd-5e-srd-markdown"
ORACLE = (
    REPO
    / "src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
)
C10_CORRESPONDENCE = (
    REPO
    / ".claude/review-notes/issue-211-creature-speed/candidate-c10/correspondence.json"
)
PINS: dict[Path, str | None] = {
    ORACLE: "ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3",  # pragma: allowlist secret
    C10_CORRESPONDENCE: "5a238253a09e32849a2398bc1e23bce126e2caebbcdedf83cbcb88092d98210c",  # pragma: allowlist secret
    REPO / "src/afterworlds/pipeline/rpg/initiative_roster.py": None,
    SRC / "monsters-A-Z.md": None,
    SRC / "animals.md": None,
    SRC / "spells.md": None,
    SRC / "magic-items.md": None,
    SRC / "classes.md": None,
    SRC / "monsters.md": None,
    SRC / "rules-glossary.md": None,
    SRC / "playing-the-game.md": None,
}
BASELINE = {
    "release_version": "5.2.1-corpus.8781d4e0-a3b",
    "successor": "C10",
    "oracle_sha256": PINS[ORACLE],
    "projection": "7670c4b3-6ec0-51a7-b4c4-481858459af5",
    "schema": "5d-representation-schema-23",
    "schema_hash": "22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461",  # pragma: allowlist secret
    "adapter": "15b-d20-8",
    "manifest": "15b-manifest-8",
    "code_revision": "a3bcf86252cc1ae9b18bced87a1648472031d6a1",
}
TEMPLATE_FILES = ("monsters-A-Z.md", "animals.md", "spells.md", "magic-items.md")

INITIATIVE = re.compile(
    r"^\*\*AC\*\* \d+ \*\*Initiative\*\* (?P<sign>[+−])(?P<n>\d+) \((?P<score>\d+)\)(?: <br>)?$"
)
CR_LINE = re.compile(r"^\*\*CR\*\* (?P<cr>[\d/]+|None) \((?P<inner>[^)]*)\)")
PB = re.compile(r"PB \+(?P<pb>\d+)")
SUBCLASS = re.compile(r"^### (?P<cls>[A-Z][a-z]+) Subclass: (?P<name>.+)$")
FEATURE = re.compile(r"^#### Level (?P<level>\d+): (?P<name>.+)$")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lines(file: str) -> list[str]:
    return (SRC / file).read_text("utf-8").split("\n")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower().replace("'", "")).strip("_")


def _src(file: str, line: int, quote: str) -> dict[str, Any]:
    got = lines(file)[line - 1]
    assert quote in got, (file, line, quote, got[:200])
    return {"file": file, "line": line, "quote": quote}


# ---------------------------------------------------------------------------
# Part A readings
# ---------------------------------------------------------------------------

INTERPRETATIONS = {
    "as_printed": {
        "claim": "A stat block's Initiative entry is typed as printed: the "
        "modifier the GameMaster rolls with and the score the GameMaster may use "
        "instead of rolling. Neither is decomposed into Dexterity, Proficiency "
        "Bonus or anything else, and nothing is derived from the ability grid. "
        "The decomposition in correspondence.json is explanation only.",
        "evidence": [
            _src(
                "monsters.md",
                81,
                "Use the modifier when you roll to determine a monster's Initiative.",
            ),
            _src(
                "monsters.md",
                81,
                "some monsters have additional modifiers, such as Proficiency Bonus, applied to that number",
            ),
            _src(
                "monsters.md",
                83,
                "use the Initiative score as the monster's Initiative in combat",
            ),
        ],
    },
    "prints_none": {
        "claim": "A profile that prints no Initiative entry carries the fact "
        "with modifier and score both absent. That is a positive statement that "
        "the stat block has no Initiative information, distinct from a missing "
        "fact. All four such profiles are spell summons whose spell fixes their "
        "place in the turn order (Part C).",
        "evidence": [
            _src(
                "rules-glossary.md",
                1347,
                "Some creatures that are created by magic lack Hit Dice and Initiative information.",
            ),
        ],
    },
    "situational_score": {
        "claim": "A printed score can include a situational adjustment the "
        "modifier does not (the Invisible Stalker's +5 from its permanent "
        "Invisible condition). The roll path applies the same rule as a roll "
        "contributor (Advantage), never by adding 5 to the modifier.",
        "evidence": [
            _src(
                "rules-glossary.md",
                986,
                "If you have Advantage on Initiative rolls, increase your Initiative score by 5.",
            ),
            _src(
                "rules-glossary.md",
                992,
                "If you're Invisible when you roll Initiative, you have Advantage on the roll.",
            ),
        ],
    },
}

#: Printed values no ordinary decomposition explains. Each is typed as printed
#: and listed for the reviewer (OWNER-DECISION.md, "readings to check").
READINGS_TO_CHECK = {
    "monsters.mages.archmage": {
        "printed": "+7 (17)",
        "observed": "Dexterity +2 and PB +4 give +2, +6 or +10; the excess over "
        "Dexterity is 5, equal to the printed Intelligence modifier. No trait "
        "states it. Typed as printed (+7, 17).",
        "official_pdf": "p.305 'AC 17 Initiative +7 (17)', DEX 14",
    },
    "monsters.gray_ooze.gray_ooze": {
        "printed": "−2 (13)",
        "observed": "The modifier is the Dexterity modifier; the score is 5 above "
        "10 + modifier, the Advantage adjustment, but nothing in the stat block "
        "gives Advantage on Initiative. The official PDF prints the same (p.293). "
        "Typed as printed (−2, 13). No current path reads the score: Initiative "
        "is always rolled with the modifier.",
        "official_pdf": "p.293 'AC 9 Initiative −2 (13)'",
    },
    "monsters.invisible_stalker.invisible_stalker": {
        "printed": "+7 (22)",
        "observed": "Dexterity +4 plus PB +3; the score includes +5 for Advantage "
        "from the Invisibility trait (the Invisible condition). Explained; typed "
        "as printed. A roll must apply that Advantage as a contributor.",
        "official_pdf": "p.301 'AC 14 Initiative +7 (22)'",
        "trait": "monsters-A-Z.md:10103 '**_Invisibility._** The stalker has the Invisible condition.'",
    },
}

# ---------------------------------------------------------------------------
# Part C: effects that bring a statted creature into play (evidence only)
# ---------------------------------------------------------------------------

#: (effect record, file, line, clause quote, placement kind, created profiles).
#: Kinds are in ``PLACEMENT_KINDS`` below. Profiles are named only where the
#: effect names them.
ROUTES: list[tuple[str, str, int, str, str, tuple[str, ...]]] = [
    (
        "spells.animate_objects",
        "spells.md",
        406,
        "In combat, it shares your Initiative count and takes its turn immediately after yours.",
        "after_creator",
        ("spells.animate_objects.animated_object",),
    ),
    (
        "spells.find_steed",
        "spells.md",
        2315,
        "In combat, it shares your Initiative count, and it functions as a controlled mount while you ride it",
        "shares_creator_count_branched",
        ("spells.find_steed.otherworldly_steed",),
    ),
    (
        "spells.giant_insect",
        "spells.md",
        2750,
        "In combat, the creature shares your Initiative count, but it takes its turn immediately after yours.",
        "after_creator",
        ("spells.giant_insect.giant_insect",),
    ),
    (
        "spells.summon_dragon",
        "spells.md",
        5275,
        "In combat, the creature shares your Initiative count, but it takes its turn immediately after yours.",
        "after_creator",
        ("spells.summon_dragon.draconic_spirit",),
    ),
    (
        "magic_items.bag_of_tricks",
        "magic-items.md",
        970,
        "it acts immediately after you on your Initiative count",
        "after_creator",
        (
            "animals.weasel",
            "animals.panther",
            "animals.giant_rat",
            "animals.giant_badger",
            "animals.badger",
            "animals.dire_wolf",
            "animals.boar",
            "animals.giant_elk",
            "animals.rat",
            "animals.giant_goat",
            "animals.owl",
            "animals.giant_boar",
            "animals.mastiff",
            "animals.lion",
            "animals.goat",
            "animals.brown_bear",
            "animals.jackal",
            "animals.black_bear",
            "animals.ape",
            "animals.giant_weasel",
            "animals.baboon",
            "animals.giant_hyena",
            "monsters.axe_beak.axe_beak",
            "animals.tiger",
        ),
    ),
    (
        "magic_items.bowl_of_commanding_water_elementals",
        "magic-items.md",
        1225,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        ("monsters.water_elemental.water_elemental",),
    ),
    (
        "magic_items.brazier_of_commanding_fire_elementals",
        "magic-items.md",
        1245,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        ("monsters.fire_elemental.fire_elemental",),
    ),
    (
        "magic_items.censer_of_controlling_air_elementals",
        "magic-items.md",
        1390,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        ("monsters.air_elemental.air_elemental",),
    ),
    (
        "magic_items.elemental_gem",
        "magic-items.md",
        1939,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        (
            "monsters.air_elemental.air_elemental",
            "monsters.earth_elemental.earth_elemental",
            "monsters.fire_elemental.fire_elemental",
            "monsters.water_elemental.water_elemental",
        ),
    ),
    (
        "magic_items.figurine_of_wondrous_power",
        "magic-items.md",
        2094,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        (
            "monsters.griffon.griffon",
            "magic_items.figurine_of_wondrous_power.giant_fly",
            "animals.lion",
            "animals.giant_goat",
            "animals.riding_horse",
            "animals.elephant",
            "monsters.nightmare.nightmare",
            "animals.mastiff",
            "animals.giant_owl",
            "animals.raven",
        ),
    ),
    (
        "magic_items.staff_of_the_python",
        "magic-items.md",
        4526,
        "shares your Initiative count, taking its turn immediately after yours",
        "after_creator",
        ("animals.giant_constrictor_snake",),
    ),
    (
        "magic_items.stone_of_controlling_earth_elementals",
        "magic-items.md",
        4615,
        "takes its turn immediately after you on your Initiative count",
        "after_creator",
        ("monsters.earth_elemental.earth_elemental",),
    ),
    (
        "monsters.treant.treant",
        "monsters-A-Z.md",
        17176,
        "The tree takes its turn immediately after the treant on the same Initiative count",
        "after_creator",
        ("monsters.treant.treant",),
    ),
    (
        "monsters.troll.troll",
        "monsters-A-Z.md",
        17246,
        "The limb acts immediately after the troll's turn.",
        "after_creator",
        ("monsters.troll.troll_limb",),
    ),
    (
        "spells.find_familiar",
        "spells.md",
        2296,
        "It rolls its own Initiative and acts on its own turn.",
        "own_roll",
        (
            "animals.bat",
            "animals.cat",
            "animals.frog",
            "animals.hawk",
            "animals.lizard",
            "animals.octopus",
            "animals.owl",
            "animals.rat",
            "animals.raven",
            "animals.spider",
            "animals.weasel",
        ),
    ),
    (
        "spells.animate_dead",
        "spells.md",
        386,
        "a **Skeleton** if you chose bones or a **Zombie** if you chose a corpse",
        "silent",
        ("monsters.skeletons.skeleton", "monsters.zombies.zombie"),
    ),
    (
        "spells.finger_of_death",
        "spells.md",
        2433,
        "rises at the start of your next turn as a **Zombie**",
        "silent",
        ("monsters.zombies.zombie",),
    ),
    (
        "spells.phantom_steed",
        "spells.md",
        4080,
        "The steed uses the Riding Horse stat block",
        "silent",
        ("animals.riding_horse",),
    ),
    (
        "magic_items.feather_token",
        "magic-items.md",
        2031,
        "The bird has the statistics of a **Roc**",
        "silent",
        ("monsters.roc.roc",),
    ),
    (
        "magic_items.horn_of_valhalla",
        "magic-items.md",
        2447,
        "Each spirit uses the **Berserker** stat block",
        "silent",
        ("monsters.berserker.berserker",),
    ),
    (
        "magic_items.mysterious_deck",
        "magic-items.md",
        2925,
        "You gain the service of a **Knight**",
        "silent",
        ("monsters.knight.knight",),
    ),
    (
        "magic_items.mysterious_deck",
        "magic-items.md",
        2937,
        "An **Avatar of Death** (see the accompanying stat block) appears",
        "silent",
        ("magic_items.mysterious_deck.avatar_of_death",),
    ),
    (
        "spells.create_undead",
        "spells.md",
        1537,
        "Each one becomes a **Ghoul** under your control",
        "silent",
        ("monsters.ghoul.ghoul",),
    ),
    (
        "spells.create_undead",
        "spells.md",
        1543,
        "two **Ghasts** or **Wights**",
        "silent",
        (
            "monsters.ghoul.ghoul",
            "monsters.ghast.ghast",
            "monsters.wight.wight",
            "monsters.mummies.mummy",
        ),
    ),
    (
        "magic_items.manual_of_golems",
        "magic-items.md",
        2666,
        'See "Monsters" for the golem\'s stat block.',
        "silent",
        (
            "monsters.clay_golem.clay_golem",
            "monsters.flesh_golem.flesh_golem",
            "monsters.iron_golem.iron_golem",
            "monsters.stone_golem.stone_golem",
        ),
    ),
    (
        "spells.simulacrum",
        "spells.md",
        5009,
        "It obeys your commands and acts on your turn in combat.",
        "on_creator_turn",
        (),
    ),
    (
        "spells.true_polymorph",
        "spells.md",
        5674,
        "In combat, it takes its turns immediately after yours",
        "after_creator",
        (),
    ),
    (
        "monsters.black_pudding.black_pudding",
        "monsters-A-Z.md",
        1936,
        "Each new pudding is one size smaller than the original pudding and acts on its Initiative.",
        "acts_on_its_initiative",
        ("monsters.black_pudding.black_pudding",),
    ),
    (
        "monsters.ochre_jelly.ochre_jelly",
        "monsters-A-Z.md",
        12494,
        "Each new jelly is one size smaller than the original jelly and acts on its Initiative.",
        "acts_on_its_initiative",
        ("monsters.ochre_jelly.ochre_jelly",),
    ),
    (
        "magic_items.efreeti_bottle",
        "magic-items.md",
        1908,
        "an **Efreeti** appears in an unoccupied space within 30 feet of you",
        "silent",
        ("monsters.efreeti.efreeti",),
    ),
    (
        "magic_items.ring_of_djinni_summoning",
        "magic-items.md",
        3499,
        "summon a particular **Djinni** from the Elemental Plane of Air",
        "silent",
        ("monsters.djinni.djinni",),
    ),
    (
        "magic_items.hat_of_many_spells",
        "magic-items.md",
        2367,
        "on a **1**, a **Camel**; on a **2**, a **Constrictor Snake**; on a **3**, an **Elephant**; on a **4**, a **Mule**",
        "silent",
        (
            "animals.camel",
            "animals.constrictor_snake",
            "animals.elephant",
            "animals.mule",
        ),
    ),
    (
        "magic_items.wand_of_wonder",
        "magic-items.md",
        4923,
        "On a 1, a Rhinoceros appears; on a 2, an Elephant appears; and on a 3–4, a Rat appears.",
        "silent",
        ("animals.rhinoceros", "animals.elephant", "animals.rat"),
    ),
    (
        "magic_items.bag_of_beans",
        "magic-items.md",
        899,
        "A Treant sprouts.",
        "silent",
        ("monsters.treant.treant",),
    ),
    (
        "magic_items.bag_of_beans",
        "magic-items.md",
        911,
        "Three Shrieker Fungi sprout.",
        "silent",
        ("monsters.fungi.shrieker_fungus",),
    ),
    (
        "magic_items.bag_of_beans",
        "magic-items.md",
        919,
        "A hungry Bulette burrows up and attacks.",
        "silent",
        ("monsters.bulette.bulette",),
    ),
    (
        "monsters.troll.troll_limb",
        "monsters-A-Z.md",
        17331,
        "On a 12, the limb turns into a **Troll**.",
        "silent",
        ("monsters.troll.troll",),
    ),
    (
        "classes.warlock.eldritch_invocation_options.pact_of_the_chain",
        "classes.md",
        9126,
        "**Imp, Pseudodragon, Quasit, Skeleton, Sphinx of Wonder, Sprite,** or **Venomous Snake**",
        "own_roll",
        (
            "monsters.imp.imp",
            "monsters.pseudodragon.pseudodragon",
            "monsters.quasit.quasit",
            "monsters.skeletons.skeleton",
            "monsters.sphinxes.sphinx_of_wonder",
            "monsters.sprite.sprite",
            "animals.venomous_snake",
        ),
    ),
]

#: Notes on how a route's profiles were read, by (effect, line).
ROUTE_NOTES = {
    (
        "magic_items.figurine_of_wondrous_power",
        2094,
    ): "The figurine list (magic-items.md "
    "2098-2122) names Griffon, Giant Fly, Lion, Giant Goat (Goat of Terror), Riding Horse "
    "(Goat of Traveling, 'the same statistics as a Riding Horse'), Elephant, Nightmare, "
    "Mastiff, Giant Owl and Raven. Goat of Travail prints 'a Giant **Goat**' (line 2110): "
    "the bold cue (line 580) points at Goat while the words say Giant Goat. It is read as "
    "Giant Goat; either way it acts after its owner.",
    (
        "spells.find_familiar",
        2296,
    ): "Also 'another Beast that has a Challenge Rating of 0' "
    "(line 2290), bounded by the accepted SRD-only familiar source decision; only the named "
    "forms are listed.",
    (
        "classes.warlock.eldritch_invocation_options.pact_of_the_chain",
        9126,
    ): "Special forms of the Find Familiar familiar: the familiar rolls its own Initiative "
    "(spells.md:2296).",
    (
        "spells.simulacrum",
        5009,
    ): "Any Beast or Humanoid; no profile is named. The simulacrum acts on the "
    "creator's own turn: it has no turn of its own, unlike 'immediately after yours'. "
    "Corrected from silent (the prior row cited line 5007 and missed this clause).",
    (
        "spells.true_polymorph",
        5674,
    ): "Object into Creature only: any creature no larger than the object, CR 9 or lower; "
    "no profile is named. Creature into Creature (line 5666) is a transformation (general rule).",
    (
        "monsters.black_pudding.black_pudding",
        1936,
    ): "Split. 'its Initiative' has two readings: the original pudding's Initiative "
    "(the new puddings take its place in the order) or each new pudding's own. Typed as "
    "printed; a reading to check (OWNER-DECISION.md). Official PDF p.265 prints the same.",
    (
        "monsters.ochre_jelly.ochre_jelly",
        12494,
    ): "Split. Same wording and the same two readings as the Black Pudding's Split. "
    "Official PDF p.312 prints the same.",
    (
        "magic_items.hat_of_many_spells",
        2367,
    ): "'isn't under your control and acts as it normally would': not a placement clause.",
    (
        "magic_items.wand_of_wonder",
        4923,
    ): "'isn't under your control, acts as it normally would': not a placement clause.",
    (
        "monsters.troll.troll_limb",
        17331,
    ): "Troll Spawn: after 24 hours, outside combat; no placement is stated.",
    (
        "spells.create_undead",
        1543,
    ): "Higher-level slots: Ghouls, Ghasts or Wights, Mummies.",
}

#: Placement kinds. ``on_creator_turn`` (Simulacrum) is distinct from
#: ``after_creator``: the creature acts during the creator's turn, not on a turn
#: of its own. ``acts_on_its_initiative`` is typed as printed (antecedent open).
PLACEMENT_KINDS = {
    "after_creator": "takes its turn immediately after the creator, on the creator's Initiative count",
    "on_creator_turn": "acts on the creator's turn; no turn of its own",
    "shares_creator_count_branched": "shares the creator's count; see branches (D2 a)",
    "own_roll": "rolls its own Initiative",
    "acts_on_its_initiative": "as printed, 'acts on its Initiative'; antecedent is a reading to check",
    "silent": "nothing printed; the general rule (each combatant rolls) governs",
}

#: How a row's placement is grounded. ``explicit``: the cited clause prints it.
#: ``inherited``: the effect creates a creature under another effect that prints
#: it (no separate fact). ``general_rule``: nothing printed.
INHERITS = {
    "classes.warlock.eldritch_invocation_options.pact_of_the_chain": "spells.find_familiar",
}

#: Find Steed, as approved (D1 A, D2 a; Owner, 2026-12-05).
FIND_STEED_BRANCHES = [
    {
        "when": "ridden_by_creator",
        "placement": "controlled_mount",
        "basis": "explicit_by_reference",
        "source": [
            _src(
                "spells.md",
                2315,
                "it functions as a controlled mount while you ride it (as defined in the rules on mounted combat)",
            ),
            _src(
                "playing-the-game.md",
                1112,
                "It moves on your turn as you direct it",
            ),
        ],
    },
    {
        "when": "creator_incapacitated",
        "placement": "after_creator",
        "basis": "explicit",
        "source": [
            _src(
                "spells.md",
                2315,
                "If you have the Incapacitated condition, the steed takes its turn immediately after yours and acts independently",
            )
        ],
    },
    {
        "when": "otherwise",
        "placement": "shares_creator_count_tie",
        "basis": "owner_decision_D2a",
        "source": [
            _src("spells.md", 2315, "In combat, it shares your Initiative count"),
            _src(
                "playing-the-game.md",
                897,
                "The GM decides the order if the tie is between a monster and a player character.",
            ),
        ],
        "note": "The shared count is treated as a tie and the GameMaster's ordering is "
        "recorded. Decision-derived, not printed: the source fixes no order for this case.",
    },
]

#: Effects that move an existing creature rather than create one: not entry routes.
NOT_ENTRY_ROUTES = {
    "spells.gate": "transports a named existing creature",
    "spells.planar_binding": "binds an existing creature to service",
    "magic_items.iron_flask": "releases a creature trapped earlier",
}

DECISIONS = {"D1": "A", "D2": "a", "by": "Owner", "date": "2026-12-05"}

#: General rules that change a profile's place without a creating effect.
GENERAL_ROUTES = [
    {
        "rule": "controlled_mount",
        "source": _src(
            "playing-the-game.md",
            1112,
            "The Initiative of a controlled mount changes to match yours when you mount it.",
        ),
        "applies_to": "any profile ridden as a controlled mount",
        "disposition": "context rule, not profile authority; owner: mounted-combat delivery (milestone 2/4)",
    },
    {
        "rule": "independent_mount",
        "source": _src("playing-the-game.md", 1114, "an independent mount"),
        "applies_to": "any profile ridden as an independent mount",
        "disposition": "keeps its own place: the profile's printed Initiative governs",
    },
    {
        "rule": "transformation",
        "source": _src(
            "classes.md",
            3505,
            "Your game statistics are replaced by the Beast's stat block",
        ),
        "applies_to": "Wild Shape, Polymorph, True Polymorph, Shapechange and Shape-Shift traits",
        "disposition": "not a new combatant: the subject keeps its place in an order already rolled. "
        "Which modifier a transformed subject rolls with if combat starts later is open; owner: "
        "transformation delivery (milestones 3/4). Not decided here.",
    },
    {
        "rule": "group_roll",
        "source": _src(
            "playing-the-game.md",
            891,
            "For a group of identical creatures, the GM makes a single roll",
        ),
        "applies_to": "every profile",
        "disposition": "already executed by encounters.py (identical groups share one roll)",
    },
]

# ---------------------------------------------------------------------------
# Part B readings: what inside a subclass feature is gained later, chosen, or
# depends on another feature. Traced, not typed: the gain level is.
# ---------------------------------------------------------------------------

LATER_LEVELS = {
    "classes.cleric.life_domain.life_domain_spells": (
        "table",
        [3, 5, 7, 9],
        "Cleric Level",
        "always-prepared spells by Cleric level",
        3,
    ),
    "classes.druid.circle_of_the_land.circle_of_the_land_spells": (
        "table",
        [3, 5, 7, 9],
        "Druid Level",
        "four tables, one per land type, by Druid level",
        3,
    ),
    "classes.paladin.oath_of_devotion.oath_of_devotion_spells": (
        "table",
        [3, 5, 9, 13, 17],
        "Paladin Level",
        "always-prepared spells by Paladin level",
        3,
    ),
    "classes.sorcerer.draconic_sorcery.draconic_spells": (
        "table",
        [3, 5, 7, 9],
        "Sorcerer Level",
        "always-prepared spells by Sorcerer level",
        3,
    ),
    "classes.warlock.fiend_patron.fiend_spells": (
        "table",
        [3, 5, 7, 9],
        "Warlock Level",
        "always-prepared spells by Warlock level",
        3,
    ),
    "classes.druid.circle_of_the_land.lands_aid": (
        "scaling",
        [10, 14],
        None,
        "damage and healing 3d6 at Druid 10, 4d6 at 14",
        3,
    ),
    "classes.sorcerer.draconic_sorcery.draconic_resilience": (
        "scaling",
        [],
        None,
        "Hit Point maximum +3, then +1 per later Sorcerer level; unarmored base AC 10 + Dex + Cha (sheet legality, AC2)",
        3,
    ),
    "classes.wizard.evoker.evocation_savant": (
        "scaling",
        [],
        None,
        "one free Evocation spell whenever a new spell-slot level is gained",
        3,
    ),
    "classes.bard.college_of_lore.magical_discoveries": (
        "scaling",
        [],
        None,
        "may replace one spell whenever a Bard level is gained",
        6,
    ),
    "classes.druid.circle_of_the_land.natural_recovery": (
        "scaling",
        [],
        None,
        "slot levels recovered up to half Druid level, rounded up",
        6,
    ),
    "classes.cleric.life_domain.preserve_life": (
        "scaling",
        [],
        None,
        "pool of five times Cleric level",
        3,
    ),
    "classes.monk.warrior_of_the_open_hand.quivering_palm": (
        "scaling",
        [],
        None,
        "vibrations last days equal to Monk level",
        17,
    ),
    "classes.warlock.fiend_patron.dark_ones_blessing": (
        "scaling",
        [],
        None,
        "Temporary Hit Points of Charisma modifier plus Warlock level",
        3,
    ),
}

CHOICES = {
    "classes.bard.college_of_lore.bonus_proficiencies": "three skills of the player's choice (sheet legality, AC2)",
    "classes.bard.college_of_lore.magical_discoveries": "two spells from the Cleric, Druid or Wizard lists",
    "classes.druid.circle_of_the_land.circle_of_the_land_spells": "one land type at each Long Rest",
    "classes.druid.circle_of_the_land.natures_ward": "Resistance follows the current land choice",
    "classes.fighter.champion.additional_fighting_style": "one Fighting Style feat",
    "classes.monk.warrior_of_the_open_hand.open_hand_technique": "Addle, Push or Topple on each Flurry of Blows hit",
    "classes.ranger.hunter.hunters_prey": "Colossus Slayer or Horde Breaker; swappable on a Short or Long Rest",
    "classes.ranger.hunter.defensive_tactics": "Escape the Horde or Multiattack Defense; swappable on a Short or Long Rest",
    "classes.rogue.thief.fast_hands": "Sleight of Hand or Use an Object as the Bonus Action",
    "classes.sorcerer.draconic_sorcery.elemental_affinity": "Acid, Cold, Fire, Lightning or Poison (sheet legality, AC2)",
    "classes.warlock.fiend_patron.fiendish_resilience": "any damage type except Force, at each Short or Long Rest",
    "classes.wizard.evoker.evocation_savant": "two level 1-2 Evocation spells, then one per new slot level",
}

DEPENDS_ON = {
    "classes.barbarian.path_of_the_berserker.frenzy": [
        "classes.barbarian.reckless_attack",
        "classes.barbarian.rage",
    ],
    "classes.barbarian.path_of_the_berserker.mindless_rage": ["classes.barbarian.rage"],
    "classes.bard.college_of_lore.cutting_words": ["classes.bard.bardic_inspiration"],
    "classes.bard.college_of_lore.peerless_skill": ["classes.bard.bardic_inspiration"],
    "classes.cleric.life_domain.preserve_life": ["classes.cleric.channel_divinity"],
    "classes.druid.circle_of_the_land.lands_aid": ["classes.druid.wild_shape"],
    "classes.druid.circle_of_the_land.natures_sanctuary": ["classes.druid.wild_shape"],
    "classes.monk.warrior_of_the_open_hand.open_hand_technique": [
        "classes.monk.monks_focus"
    ],
    "classes.monk.warrior_of_the_open_hand.fleet_step": ["classes.monk.monks_focus"],
    "classes.paladin.oath_of_devotion.sacred_weapon": [
        "classes.paladin.channel_divinity"
    ],
    "classes.paladin.oath_of_devotion.aura_of_devotion": [
        "classes.paladin.aura_of_protection"
    ],
    "classes.paladin.oath_of_devotion.smite_of_protection": [
        "classes.paladin.aura_of_protection"
    ],
    "classes.paladin.oath_of_devotion.holy_nimbus": [
        "classes.paladin.aura_of_protection"
    ],
    "classes.rogue.thief.supreme_sneak": ["classes.rogue.cunning_strike"],
}

EXCLUDED_OPTION_PARENTS = {
    "classes.sorcerer.metamagic_options": "Metamagic option catalogue: chosen through the Sorcerer's "
    "Metamagic feature and its typed metamagic_options progression, not a subclass feature",
    "classes.warlock.eldritch_invocation_options": "Eldritch Invocation catalogue: chosen through the "
    "Warlock's Eldritch Invocations feature, its typed eldritch_invocations progression and each "
    "option's own prerequisite, not a subclass feature",
}


def main() -> None:
    assert (
        BASELINE["schema"] == REPRESENTATION_SCHEMA_VERSION
    ), REPRESENTATION_SCHEMA_VERSION
    assert representation_schema_hash() == BASELINE["schema_hash"]
    for path, want in PINS.items():
        got = sha(path)
        if want is not None:
            assert got == want, path
        PINS[path] = got
    oracle = json.loads(ORACLE.read_bytes())
    assert oracle["release_binding"]["release_version"] == BASELINE["release_version"]
    rep = oracle["representation"]
    records = {r["semantic_key"]: r for r in rep["records"]}
    components: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for c in rep["components"]:
        components[c["record_key"]].append(c)
    assert not any(
        f["family"] == "creature_initiative"
        for cs in components.values()
        for c in cs
        for f in c["facts"]
    ), "the accepted package already types a creature Initiative"
    c10 = json.loads(C10_CORRESPONDENCE.read_bytes())
    profiles = {(r["record_key"], r["component_key"]): r for r in c10}
    sized = sorted(
        (c["record_key"], c["semantic_key"])
        for cs in components.values()
        for c in cs
        if any(f["family"] == "creature_size" for f in c["facts"])
    )
    assert sorted(profiles) == sized and len(sized) == 336

    # ---------------- Part A -------------------------------------------------
    roster = initiative_roster.DEXTERITY_ONLY
    route_index: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for effect, file, line, _quote, kind, created in ROUTES:
        assert effect in records, effect
        for p in created:
            assert p in {k[0] for k in sized}, (effect, p)
            route_index[p].append(
                {"effect": effect, "source": f"{file}:{line}", "placement": kind}
            )
    a_facts: list[dict[str, Any]] = []
    a_rows: list[dict[str, Any]] = []
    explain: collections.Counter[str] = collections.Counter()
    claimed: set[tuple[str, int]] = set()
    for key in sized:
        row = profiles[key]
        src = lines(row["file"])
        header, (first, last) = row["header_line"], row["stat_block_lines"]
        block = [(n, src[n - 1]) for n in range(header, last + 1)]
        ini = [(n, x) for n, x in block if "**Initiative**" in x]
        crs = [x for _, x in block if x.startswith("**CR**")]
        assert len(crs) == 1, (key, crs)
        cm = CR_LINE.match(crs[0])
        assert cm, crs[0]
        pbm = PB.search(cm.group("inner"))
        pb = int(pbm.group("pb")) if pbm else None
        comp = next(c for c in components[key[0]] if c["semantic_key"] == key[1])
        dex = next(
            f
            for f in comp["facts"]
            if f["family"] == "creature_ability_score" and f["ability"] == "dexterity"
        )
        dmod = (
            dex["modifier"] if dex["modifier"] is not None else (dex["score"] - 10) // 2
        )
        routes = route_index.get(key[0], [])
        if not ini:
            fact = {"family": "creature_initiative", "modifier": None, "score": None}
            category, adjust, line_no, quote = "prints_none", None, None, None
            assert key[0].startswith("spells."), key
            assert any(r["placement"] != "silent" for r in routes), key
        else:
            assert len(ini) == 1, (key, ini)
            line_no, quote = ini[0]
            assert first <= line_no <= last, key
            m = INITIATIVE.match(quote)
            assert m, quote
            mod = int(m.group("n")) * (-1 if m.group("sign") == "−" else 1)
            score = int(m.group("score"))
            fact = {"family": "creature_initiative", "modifier": mod, "score": score}
            claimed.add((row["file"], line_no))
            extra = mod - dmod
            if extra == 0:
                category = "dexterity"
            elif pb and extra == pb:
                category = "dexterity_plus_pb"
            elif pb and extra == 2 * pb:
                category = "dexterity_plus_twice_pb"
            else:
                category = "unexplained_additional"
                assert key[0] in READINGS_TO_CHECK, key
            adjust = score - 10 - mod
            assert adjust in (0, 5), (key, adjust)
            if adjust:
                assert key[0] in READINGS_TO_CHECK, key
        explain[category] += 1
        if adjust:
            explain[f"score_plus_{adjust}"] += 1
        a_facts.append(
            {
                "record_key": key[0],
                "component_key": key[1],
                "fact": fact,
                "source": (
                    {"file": row["file"], "line": line_no, "quote": quote}
                    if line_no
                    else {"file": row["file"], "header_line": header, "quote": None}
                ),
            }
        )
        a_rows.append(
            {
                "record_key": key[0],
                "component_key": key[1],
                "batch": row["batch"],
                "file": row["file"],
                "header_line": header,
                "stat_block_lines": [first, last],
                "initiative_line": line_no,
                "quote": quote,
                "typed": fact,
                "dexterity": {
                    "score": dex["score"],
                    "printed_modifier": dex["modifier"],
                    "modifier": dmod,
                },
                "cr_line": crs[0],
                "proficiency_bonus": pb,
                "explanation": category,
                "score_adjustment": adjust,
                "reading_to_check": READINGS_TO_CHECK.get(key[0]),
                "entry_routes": routes,
                "allowlist_before": key[0] in roster,
                "claim_spans": row["claim_spans"],
            }
        )
    # Bijection: every printed Initiative line in a template file belongs to
    # exactly one profile.
    every = {
        (f, n + 1)
        for f in TEMPLATE_FILES
        for n, x in enumerate(lines(f))
        if "**Initiative**" in x
    }
    assert claimed == every, sorted(claimed ^ every)
    # The production allowlist is the "dexterity" set restricted to the two
    # files it was generated from; report every difference.
    dex_set = {r["record_key"] for r in a_rows if r["explanation"] == "dexterity"}
    allowlist_delta = {
        "allowlist_size": len(roster),
        "dexterity_typed": len(dex_set),
        "dexterity_not_on_allowlist": sorted(dex_set - roster),
        "on_allowlist_not_dexterity": sorted(roster - dex_set),
        "on_allowlist_with_fixed_placement": sorted(
            r["record_key"]
            for r in a_rows
            if r["allowlist_before"]
            and any(x["placement"] == "after_creator" for x in r["entry_routes"])
        ),
        "previously_refused_now_typed": len(sized)
        - len(roster)
        - sum(1 for r in a_rows if r["explanation"] == "prints_none"),
        # A stat block defined inside the effect that creates it: its only way
        # into play is that effect, so the effect's placement rule governs.
        "enters_only_through_its_effect": {
            r["record_key"]: sorted({x["placement"] for x in r["entry_routes"]})
            for r in a_rows
            if r["record_key"].startswith(("spells.", "magic_items."))
            or r["record_key"] == "monsters.troll.troll_limb"
        },
    }

    # ---------------- Part B -------------------------------------------------
    src = lines("classes.md")
    bindings = collections.defaultdict(list)
    for b in rep["prose_bindings"]:
        bindings[(b["record_key"], b["component_key"])].append(b)
    progression = collections.defaultdict(list)
    for cs in components.values():
        for c in cs:
            for f in c["facts"]:
                if f["family"] == "progression_entry":
                    progression[c["record_key"]].append(f)
    headings: list[tuple[int, str, str, int, str]] = []
    sub = None
    for n, x in enumerate(src, 1):
        if x.startswith("#"):
            sm = SUBCLASS.match(x)
            if sm:
                sub = (sm.group("cls"), sm.group("name"))
                continue
            if sub and re.match(r"^#{1,3} ", x):
                sub = None
            fm = FEATURE.match(x)
            if sub and fm:
                headings.append(
                    (n, sub[0], sub[1], int(fm.group("level")), fm.group("name"))
                )
    b_facts: list[dict[str, Any]] = []
    b_rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    span_batch: dict[str, str] = {}
    for r in oracle["acceptance"]["records"]:
        assert span_batch.setdefault(r["span_id"], r["batch_id"]) == r["batch_id"]
    for n, cls, name, level, feature in headings:
        cls_key = f"classes.{cls.lower()}"
        sub_key = f"{cls_key}.{slug(name)}"
        key = f"{sub_key}.{slug(feature)}"
        assert sub_key in records and key in records, (sub_key, key)
        assert records[key]["kind"] == "class_feature", key
        assert key not in seen, key
        seen.add(key)
        heading_text = src[n - 1]
        # The heading span is bound to exactly one component of the feature;
        # the fact goes there, so no binding is widened.
        hits = [
            (c, b["span_id"])
            for c in components[key]
            for b in bindings[(key, c["semantic_key"])]
            if b["chunk_char_start"] == 0 and b["chunk_char_end"] == len(heading_text)
        ]
        assert len(hits) == 1, (key, [(c["semantic_key"], s) for c, s in hits])
        comp, span = hits[0]
        spans = [span]
        assert not any(
            f["family"] == "progression_entry"
            for c in components[key]
            for f in c["facts"]
        ), key
        existing = sorted({f["family"] for f in comp["facts"]})
        # Any accepted statement of a level for this feature must agree.
        stated = sorted(
            {
                (f["family"], f["eligibility"]["minimum_class_level"])
                for c in components[key]
                for f in c["facts"]
                if isinstance(f.get("eligibility"), dict)
                and "minimum_class_level" in f["eligibility"]
            }
        )
        for family, minimum in stated:
            assert minimum == level, (key, family, minimum, level)
        before = comp["handling"]
        assert before in ("prose_bound", "mixed"), (key, before)
        prog = progression[cls_key]
        subclass_level = [
            f["level"]
            for f in prog
            if f["entitlement_key"] == f"{cls_key}.{cls.lower()}_subclass"
        ]
        later = sorted(
            f["level"] for f in prog if f["entitlement_key"] == "subclass_feature"
        )
        assert subclass_level == [3], (cls_key, subclass_level)
        assert level == 3 or level in later, (key, level, later)
        fact = {
            "family": "progression_entry",
            "level": level,
            "entitlement_key": key,
            "quantity": None,
        }
        b_facts.append(
            {
                "record_key": key,
                "component_key": comp["semantic_key"],
                "fact": fact,
                "handling": {"before": before, "after": "mixed"},
                "existing_fact_families": existing,
                "existing_level_statements": [
                    {"family": fam, "minimum_class_level": lv} for fam, lv in stated
                ],
                "source": {"file": "classes.md", "line": n, "quote": heading_text},
                "heading_span": spans[0],
                "heading_span_match": "binding whose chunk length equals the heading "
                "line's length; the native builder must confirm the span text",
                "batch": span_batch[spans[0]],
            }
        )
        b_rows.append(
            {
                "record_key": key,
                "component_key": comp["semantic_key"],
                "other_components": sorted(
                    c["semantic_key"] for c in components[key] if c is not comp
                ),
                "class": cls_key,
                "subclass": sub_key,
                "heading_line": n,
                "heading": heading_text,
                "level": level,
                "class_table_check": (
                    "subclass level 3"
                    if level == 3
                    else f"class subclass_feature level {level}"
                ),
                "later_levels": _later(key),
                "choice": CHOICES.get(key),
                "depends_on": DEPENDS_ON.get(key, []),
            }
        )
    for table in (LATER_LEVELS, CHOICES, DEPENDS_ON):
        assert set(table) <= seen, sorted(set(table) - seen)
    for deps in DEPENDS_ON.values():
        for d in deps:
            assert d in records, d
    subclass_feature_records = {
        k
        for k, r in records.items()
        if r["kind"] == "class_feature" and k.count(".") == 3
    }
    excluded = sorted(subclass_feature_records - seen)
    assert all(
        k.rsplit(".", 1)[0] in EXCLUDED_OPTION_PARENTS for k in excluded
    ), excluded
    excluded_rows = [
        {
            "record_key": k,
            "reason": EXCLUDED_OPTION_PARENTS[k.rsplit(".", 1)[0]],
            "owner": "class-option delivery (milestones 3/4)",
        }
        for k in excluded
    ]
    for key, (kind, levels, column, _, gain) in LATER_LEVELS.items():
        row = next(r for r in b_rows if r["record_key"] == key)
        assert row["level"] == gain, key
        if kind == "table":
            start = row["heading_line"]
            end = next(
                n for n, x in enumerate(src[start:], start + 1) if x.startswith("#### ")
            )
            printed = [
                int(m)
                for m in re.findall(r"<td>(\d+)</td>", "\n".join(src[start : end - 1]))
            ]
            assert f"<th>{column}</th>" in "\n".join(src[start : end - 1]), key
            per = len(printed) // len(levels)
            assert printed == levels * per, (key, printed)

    # ---------------- Outputs ------------------------------------------------
    assert all(r[4] in PLACEMENT_KINDS for r in ROUTES)
    assert set(NOT_ENTRY_ROUTES) <= set(records), NOT_ENTRY_ROUTES
    route_rows = []
    for effect, file, line, quote, kind, created in ROUTES:
        basis = (
            "inherited"
            if effect in INHERITS
            else "general_rule" if kind == "silent" else "explicit"
        )
        route_rows.append(
            {
                "effect": effect,
                "source": _src(file, line, quote),
                "placement": kind,
                "basis": basis,
                "inherits_from": INHERITS.get(effect),
                "branches": (
                    FIND_STEED_BRANCHES if effect == "spells.find_steed" else None
                ),
                "profiles": list(created),
                # D1 A: an explicit placement is recorded on the creating effect's
                # component by the native schema-24 build; this raw file only traces it.
                "record_under_d1a": basis == "explicit",
                "typed_here": False,
                "note": ROUTE_NOTES.get((effect, line)),
            }
        )
    for effect, parent in INHERITS.items():
        assert any(
            r["effect"] == parent and r["basis"] == "explicit" for r in route_rows
        ), (effect, parent)
    assert set(ROUTE_NOTES) <= {(r[0], r[2]) for r in ROUTES}
    by_batch: dict[str, int] = collections.Counter(r["batch"] for r in a_rows)
    inventory = {
        "candidate_id": "15d-C11-initiative-and-subclass-levels",
        "baseline": BASELINE,
        "part_a_creature_initiative": {
            "profiles": len(a_rows),
            "printed_initiative_lines": len(every),
            "typed_with_values": sum(1 for r in a_rows if r["initiative_line"]),
            "typed_prints_none": explain["prints_none"],
            "explanation": dict(sorted(explain.items())),
            "readings_to_check": sorted(READINGS_TO_CHECK),
            "touched_components_by_batch": dict(sorted(by_batch.items())),
            "allowlist": allowlist_delta,
            "schema": "proposed 5d-representation-schema-24 (schema-24-delta.md)",
        },
        "part_b_subclass_gain_levels": {
            "subclasses": len({r["subclass"] for r in b_rows}),
            "subclass_features": len(b_rows),
            "typed_progression_entries": len(b_facts),
            "by_level": dict(
                sorted(
                    collections.Counter(str(r["level"]) for r in b_rows).items(),
                    key=lambda kv: int(kv[0]),
                )
            ),
            "features_with_later_levels": len(LATER_LEVELS),
            "features_with_choices": len(CHOICES),
            "features_with_dependencies": len(DEPENDS_ON),
            "excluded_option_records": len(excluded_rows),
            "heading_span_batches": dict(
                sorted(collections.Counter(f["batch"] for f in b_facts).items())
            ),
            "existing_level_statements_agreeing": sum(
                len(f["existing_level_statements"]) for f in b_facts
            ),
            "schema": "accepted progression_entry (schema 3); no schema change",
        },
        "part_c_entry_routes": {
            "route_rows": len(ROUTES),
            "distinct_effects": len({r[0] for r in ROUTES}),
            "by_placement": dict(
                sorted(collections.Counter(r[4] for r in ROUTES).items())
            ),
            "by_basis": dict(
                sorted(collections.Counter(r["basis"] for r in route_rows).items())
            ),
            "effects_recorded_under_d1a": sorted(
                {r["effect"] for r in route_rows if r["record_under_d1a"]}
            ),
            "find_steed_branches": [b["when"] for b in FIND_STEED_BRANCHES],
            "readings_to_check": sorted(
                r["effect"]
                for r in route_rows
                if r["placement"] == "acts_on_its_initiative"
            ),
            "not_entry_routes": NOT_ENTRY_ROUTES,
            "general_rules": len(GENERAL_ROUTES),
            "typed_in_c11_json": 0,
            "decisions": DECISIONS,
        },
        "held": 0,
    }
    candidate = {
        "candidate_id": inventory["candidate_id"],
        "status": "RAW CANDIDATE: not accepted, minted, recorded or published",
        "anchored_successor_sha256": PINS[ORACLE],
        "baseline": BASELINE,
        "pins": {
            str(p.relative_to(REPO)).replace("\\", "/"): h for p, h in PINS.items()
        },
        "part_a": {
            "family": "creature_initiative (proposed CreatureInitiativeFact: modifier, score; both absent = prints none)",
            "schema": "5d-representation-schema-24 (proposed), lift 5d-lift-schema-23-to-24",
            "interpretations": INTERPRETATIONS,
            "readings_to_check": READINGS_TO_CHECK,
            "facts": a_facts,
        },
        "part_b": {
            "family": "progression_entry (accepted ProgressionEntryFact: level, entitlement_key, quantity)",
            "reading": "A subclass feature's 'Level N:' heading is the class level at which a "
            "character of that class with that subclass gains it. One fact on the feature's own "
            "component, keyed by the feature's record key, with contextual provenance on the "
            "heading span already bound to that component. The component's handling moves from "
            "prose_bound to mixed; its prose bindings are unchanged.",
            "facts": b_facts,
        },
    }
    corr = {
        "creature_profiles": a_rows,
        "subclass_features": b_rows,
        "excluded_option_records": excluded_rows,
        "entry_routes": route_rows,
        "general_routes": GENERAL_ROUTES,
    }
    for name, data in (
        ("c11.json", candidate),
        ("correspondence.json", corr),
        ("inventory.json", inventory),
    ):
        text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (HERE / name).write_bytes(text.encode("utf-8"))
        print(name, hashlib.sha256(text.encode("utf-8")).hexdigest())


def _later(key: str) -> dict[str, Any] | None:
    if key not in LATER_LEVELS:
        return None
    kind, levels, column, what, _ = LATER_LEVELS[key]
    return {
        "kind": kind,
        "levels": levels,
        "column": column,
        "what": what,
        "typed_here": False,
    }


if __name__ == "__main__":
    main()
