"""CRD Issue 15d (#231) M2 Owner route: one same-story, hands-on runner.

``review-15d-m2/preparation/turns/owner-route.md`` (read only), played in
one story ("M2 Ford") on the selected release (``CERTIFIED_RELEASE``):

* C1: the hero F (Brakka) through GM-led setup; the GameMaster binds R
  (Wren) and B (Oska) as classed companions in delivered Turns;
* E1: the ford ambush (Initiative and combat);
* SR1: a Short Rest for the hero and for Oska;
* X1: F climbs the mill wall (the player's own d20, the route's
  ``player_rolls``); the GameMaster has Wren pick the cellar lock;
* LR1: a Long Rest for the hero (Resourceful's Heroic Inspiration) and Oska;
* E2-E5, Q1, A2: the XP settlement and level 2;
* RS1: restart over the same store, compare, then continue playing.

The M1 runner's harness (``m1_owner_play``) serves the real ``create_app``,
with the same replacements and nothing more: the scripted provider transport,
the backend dice (companion and foe rolls only) and the in-memory keyring.
Every action is an HTTP request, sent here or by the Owner in the browser.
The one non-HTTP write is the TEST-ONLY hosted entitlement seed. Nothing is
seeded on a sheet. No XP is written, and no GameMaster ``challenge`` award
stands in for the route's settlement.

A step the release refuses is **BLOCKED**, with the refusal verbatim, and
every step that needs it is blocked with it. Neither is ever a PASS: a run
with a blocked step is not a completed route (``failed()``), however many
checks passed. Pending C28/C29 previews cannot be served here. Their
diagnostics are the rig-level ``test_m2_*`` tests, not this runner.

Prompts name their window: ``[THIS WINDOW]`` for this terminal, ``[BROWSER]``
for the app. In browser mode the bound story is re-read after every answer,
and a message that reached another story halts the runner by name.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

import keyring
import pytest
from sqlalchemy import text

from afterworlds.entitlement.enums import EntitlementEventType
from afterworlds.entitlement.payloads import SubscriptionCreditGrantPayload
from afterworlds.models.dnd5e_state import Currency
from afterworlds.persistence.crud.node import list_turns_by_story
from afterworlds.pipeline.rpg import advancement, starting_equipment
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import coordination, holdings
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.authority import (
    authority_index,
    current_binding,
)
from scripts.e2e_memory_keyring import MemoryKeyring
from scripts.e2e_memory_keyring import install as install_memory_keyring
from scripts.scripted_provider import SYNTHETIC_HOSTED_KEY, Reply
from tests.api._spine import Spine
from tests.ingestion.mechanical import m2_owner_sheets as cast
from tests.ingestion.mechanical.m1_owner_play import (
    Ask,
    Halt,
    Out,
    Playtest,
    _free_port,
    _served,
    _sheet_reply,
)
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    _CONFIG,
    PACKAGE,
    _audits,
    _edge_roll,
    _entry,
    _new,
    _op,
    _order,
    _post,
    _ref,
    _sheet,
    _sheet_id,
    _shown,
    _stored,
    _view,
)

TITLE = "M2 Ford"
#: The route's story settings: the hero's dice are the player's own.
CONFIG = {**_CONFIG, "dice_handling": "player_rolls"}
HOUR = 3600
SLEPT = {"sleep_seconds": 6 * HOUR, "light_activity_seconds": 2 * HOUR}
LIGHT = {"beyond_light_activity": False}
GOBLIN = "monsters.goblins.goblin_warrior"
BOSS = "monsters.goblins.goblin_boss"
FROG = "animals.giant_frog"
DIRE_WOLF = "animals.dire_wolf"
WOLF = "animals.wolf"
#: Each foe's attack entry (its stat block's name for it).
ATTACK = {GOBLIN: "Scimitar", BOSS: "Scimitar", FROG: "Bite", DIRE_WOLF: "Bite"}
#: owner-route.md's encounters: id, name, foes, each helper's XP total after.
FIGHTS = {
    "E1": (
        "Ford ambush",
        (
            ("Goblin A", GOBLIN),
            ("Goblin B", GOBLIN),
            ("Goblin C", GOBLIN),
            ("Frog", FROG),
        ),
        66,
    ),
    # ALTERNATE roster (Codex review 03:21, progress.md): owner-route.md's
    # camp is a Goblin Boss (200 XP) and 2 Goblin Warriors, but the Boss's
    # Redirect Attack is an M4 creature-Reaction gap that holds every attack
    # on it. Six Goblin Warriors (6 x 50) keep the same 300 XP, the party and
    # the thresholds; ``boss_hold`` keeps the Boss's refusal visible.
    "E2": (
        "Goblin camp (alternate: six Goblin Warriors, same 300 XP)",
        tuple((f"Goblin {c}", GOBLIN) for c in "DEFGHI"),
        166,
    ),
    "E3": (
        "Wolf pack",
        (("Dire Wolf", DIRE_WOLF), ("Wolf A", WOLF), ("Wolf B", WOLF)),
        266,
    ),
    "E4": ("Goblin scouts", (("Goblin J", GOBLIN), ("Goblin K", GOBLIN)), 299),
    "E5": ("Frog in the reeds", (("Reed Frog", FROG),), 315),
}
OGRE = "monsters.ogre.ogre"
OWLBEAR = "monsters.owlbear.owlbear"
HOBGOBLIN = "monsters.hobgoblins.hobgoblin_warrior"
CAPTAIN = "monsters.hobgoblins.hobgoblin_captain"
ETTIN = "monsters.ettin.ettin"
BUGBEAR = "monsters.bugbears.bugbear_warrior"
ATTACK |= {
    OGRE: "Greatclub",
    OWLBEAR: "Rend",
    HOBGOBLIN: "Longsword",
    CAPTAIN: "Greatsword",
    ETTIN: "Battleaxe",
    BUGBEAR: "Light Hammer",
    WOLF: "Bite",
}


def _roster(*foes: tuple[int, str, str]) -> tuple[tuple[str, str], ...]:
    """Named foes from (count, name, template): a lone foe keeps its name,
    several are lettered (``Ogre A``, ``Ogre B``)."""
    return tuple(
        (name if count == 1 else f"{name} {'ABCDEF'[i]}", template)
        for count, name, template in foes
        for i in range(count)
    )


#: The extended route (``extended``): owner-route.md's E6-E22 ledger to level
#: 5, each foe its printed XP, each total the ledger's. ALTERNATE as E2: each
#: Goblin Boss (200 XP, the M4 Redirect Attack hold) is a Dire Wolf (200 XP),
#: so every pool, share and total is the ledger's. E23 (not in the ledger)
#: is the level-5 party's first fight, paid by its own settlement.
LATER = {
    "E6": ("Ogre at the bridge", _roster((1, "Ogre", OGRE)), 465),
    "E7": (
        "Hobgoblin column (alternate: a Dire Wolf for the Goblin Boss)",
        _roster((1, "Camp Wolf", DIRE_WOLF), (4, "Hobgoblin", HOBGOBLIN)),
        665,
    ),
    "E8": (
        "Ogre and outriders",
        _roster((1, "Ogre", OGRE), (1, "Goblin", GOBLIN), (1, "Wolf", WOLF)),
        848,
    ),
    "E9": ("Dire Wolf on the ridge", _roster((1, "Dire Wolf", DIRE_WOLF)), 914),
    "E10": (
        "Owlbear and Ogre",
        _roster((1, "Owlbear", OWLBEAR), (1, "Ogre", OGRE)),
        1297,
    ),
    "E11": (
        "Hobgoblin warband",
        _roster((1, "Captain", CAPTAIN), (5, "Hobgoblin", HOBGOBLIN)),
        1697,
    ),
    "E12": (
        "Ettin and its wolf",
        _roster((1, "Ettin", ETTIN), (1, "Wolf", WOLF)),
        2080,
    ),
    "E13": (
        "The owlbear's den",
        _roster(
            (1, "Owlbear", OWLBEAR),
            (1, "Bugbear", BUGBEAR),
            (1, "Dire Wolf", DIRE_WOLF),
        ),
        2446,
    ),
    "E14": (
        "Ogre brothers (alternate: a Dire Wolf for the Goblin Boss)",
        _roster((2, "Ogre", OGRE), (1, "Dire Wolf", DIRE_WOLF)),
        2812,
    ),
    "E15": (
        "Ettin's hunt (alternate: a Dire Wolf for the Goblin Boss)",
        _roster((1, "Ettin", ETTIN), (1, "Dire Wolf", DIRE_WOLF), (1, "Wolf", WOLF)),
        3262,
    ),
    "E16": (
        "Owlbears at the mill",
        _roster((2, "Owlbear", OWLBEAR), (2, "Goblin", GOBLIN)),
        3762,
    ),
    "E17": (
        "Captain's ambush",
        _roster(
            (1, "Captain", CAPTAIN), (1, "Owlbear", OWLBEAR), (1, "Goblin", GOBLIN)
        ),
        4245,
    ),
    "E18": ("Ogre camp", _roster((3, "Ogre", OGRE), (3, "Goblin", GOBLIN)), 4745),
    "E19": (
        "Ettin and hobgoblins",
        _roster((1, "Ettin", ETTIN), (4, "Hobgoblin", HOBGOBLIN)),
        5245,
    ),
    "E20": (
        "Two captains",
        _roster((2, "Captain", CAPTAIN), (1, "Wolf", WOLF)),
        5728,
    ),
    "E21": (
        "The ruined keep",
        _roster(
            (1, "Owlbear", OWLBEAR),
            (1, "Ogre", OGRE),
            (1, "Bugbear", BUGBEAR),
            (3, "Goblin", GOBLIN),
        ),
        6228,
    ),
    "E22": (
        "The keep's lord (alternate: a Dire Wolf for the Goblin Boss)",
        _roster((1, "Ettin", ETTIN), (2, "Dire Wolf", DIRE_WOLF)),
        6728,
    ),
    "E23": (
        "Road patrol (after the ledger: the level-5 party)",
        _roster((1, "Ogre", OGRE), (1, "Hobgoblin", HOBGOBLIN)),
        6911,
    ),
}
FIGHTS |= LATER
#: owner-route.md's itinerary after RS1 to the hero's level-5 die request:
#: Long Rests (LR, each night), encounters (E) and levels (A). Two
#: encounters a day from E15, as the route's D8-D11.
SCHEDULE = (
    *("LR2", "E6", "LR3", "E7", "E8", "LR4", "E9", "A3"),
    *("E10", "LR5", "E11", "E12", "LR6", "E13", "E14", "A4"),
    *("LR7", "E15", "E16", "LR8", "E17", "E18", "LR9", "E19", "E20"),
    *("LR10", "E21", "E22", "A5"),
)
#: Each encounter's share: what its settlement adds to each helper's total.
GAIN = {
    eid: total - ([0, *(f[2] for f in FIGHTS.values())][n])
    for n, (eid, (_, _, total)) in enumerate(FIGHTS.items())
}
#: The precise cause the app logs when it refuses an attack on a Goblin Boss.
REDIRECT = "the target's Redirect Attack can answer this attack roll with a Reaction"
#: Foes that strike a party member once (foe name, member), each one that
#: still stands on its first turn: Goblin C on Brakka (his Hit Point Dice at
#: SR1), the Frog on Oska (his at SR1), Goblin F on Brakka (Second Wind).
STRIKES = {
    "E1": (("Goblin C", "Brakka"), ("Frog", "Oska")),
    "E2": (("Goblin F", "Brakka"),),
    # The extended route: a foe strikes where the party's recovery or a
    # level-5 Reaction (Wren's Uncanny Dodge, the GameMaster's choice) shows.
    # The Ogre on full-HP Oska (G1, fixed): see ``BLOWS``. Never the Bugbear
    # Warrior: its Light Hammer's printed rider is a creature special not
    # executed before M4 (G2, a documented limitation).
    "E6": (("Ogre", "Oska"),),
    "E10": (("Owlbear", "Brakka"),),
    "E13": (("Owlbear", "Wren"),),
    "E18": (("Ogre A", "Wren"),),
    "E23": (("Hobgoblin", "Wren"), ("Ogre", "Brakka")),
}
#: A strike whose foe dice (scripted) are a 20 and 8 on each damage die: the
#: Ogre's Critical Hit (4d8 + 4 = 36) drops level-2 Oska (23 HP) to 0, and the
#: GameMaster keeps him at 1 with Relentless Endurance; LR3 restores its use.
BLOWS = {"E6": "Ogre"}
#: owner-route.md's optional events, each at its first legal turn: Oska's
#: Rage in E1 (regained one at SR1); Wren Helps Oska's attack and Brakka uses
#: Second Wind in E2 (owner-route.md rows E1, SR1, E2).
EVENTS = {
    "E1": ("rage",),
    "E2": ("help", "second_wind", "potion"),
    # The extended route's class features, each at its first legal turn:
    # Brakka's 19 (Champion's Improved Critical, then Remarkable Athlete's
    # move) and Oska's Rage with Reckless Attack (Berserker's Frenzy) at
    # level 3; Brakka's Action Surge at 4; at 5 Brakka's and Oska's Extra
    # Attack and Wren's Uncanny Dodge (``STRIKES``), with Oska's Rage again.
    "E10": ("crit", "rage"),
    "E12": ("surge",),
    "E23": ("rage",),
}
#: Each party member's cast id (``m2_owner_sheets``: the builds' vectors,
#: whose levels 2-5 give every level's picks and expected numbers).
MEMBER = {"Brakka": "F", "Wren": "R", "Oska": "B"}
#: An upper bound on one hit's damage with the route's dice (the player's
#: highest faces; backend damage dice show ``Dice.other`` = 2): Brakka's
#: Greatsword (12 + Strength 4, a Critical Hit's dice doubled) and Oska's
#: Greataxe (2 + Strength 4 + Rage 2 + Frenzy's 3d6 at 2). A further attack
#: in the same Turn never names a foe the attacks before may have felled.
BOUND = {"greatsword": 16, "greatsword_critical": 30, "greataxe": 15}


def level_features(state: Any) -> list[str]:
    """The features *state*'s top class level brings, as the product's
    reviewed tables admit them (``advancement.REVIEWED_LEVELS`` and the
    subclass's at that level). Neither the gain's record nor the Writer
    lists features, so each is proved where the route plays it."""
    found: list[str] = []
    for held in state.classes or ():
        key = (held.class_record_key, held.level)
        found += sorted(advancement.REVIEWED_LEVELS.get(key, ()))
        _, subclasses = advancement.REVIEWED_SUBCLASSES.get(key, ("", {}))
        found += sorted(subclasses.get(held.subclass_record_key or "", ()))
    return [f for f in found if "." in f]  # features, not counters


POTION = "equipment.adventuring_gear.potion_of_healing"
#: The GameMaster's anatomy facts an entry needs: a frog grapples with its
#: one mouth (its stat block doesn't print how many parts grapple).
GRASP = {FROG: {"grasp_parts": 1, "grasp_part": 1}}


def name_of(names: dict[str, str], who: str) -> str:
    return next((n for n, w in names.items() if w == who), who)


def _recover(operation: str, **fields: Any) -> dict[str, Any]:
    """A healing operation (Second Wind, a healing item) by the hero."""
    return {
        "check_label": operation.replace("_", " ").title(),
        "subsystem_tag": "healing",
        "visibility": "shown",
        "operation": operation,
        **fields,
    }


def _feature(operation: str, label: str) -> dict[str, Any]:
    """A shown class-feature operation with no selection (Action Surge)."""
    return {
        "check_label": label,
        "subsystem_tag": "feature",
        "visibility": "shown",
        "operation": operation,
    }


def _rage(mode: str) -> dict[str, Any]:
    return {
        "check_label": "Rage",
        "subsystem_tag": "rage",
        "visibility": "shown",
        "operation": "rage",
        "rage": mode,
    }


def _help(enemy: str, ally: str) -> dict[str, Any]:
    """The Help action's attack option: *enemy* (within 5 feet, as the
    GameMaster states) distracted for *ally*'s next attack roll."""
    return {
        "check_label": "Help",
        "subsystem_tag": "help",
        "visibility": "shown",
        "operation": "help",
        "help": {
            "option": "attack_roll",
            "enemy": _ref(enemy),
            "enemy_within_5_feet": True,
            "allies": [_ref(ally, "character")],
        },
    }


#: How ``caller.choice_question_block`` opens the block it appends.
CHOICE_BLOCK = "[Companion choice] A classed companion you run faces a choice"


def choice_question(texts: list[str]) -> dict[str, Any]:
    """The question of the last appended ``[Companion choice]`` block: the
    JSON line right after its opening line. Instructions or earlier blocks
    elsewhere in the prompt (which may hold their own JSON) are not read."""
    joined = "\n".join(texts)
    at = joined.rfind(CHOICE_BLOCK)
    if at < 0:
        raise ValueError("no [Companion choice] block in the request")
    _, line, *_ = joined[at:].split("\n", 2)
    question: dict[str, Any] = json.loads(line)
    return question


def next_level(texts: list[str], class_record_key: str) -> dict[str, Any]:
    """The open companion's ``next_level`` offer in *class_record_key*, as
    the GameMaster's own request shows it (``scene``: K-10, the keys of every
    choice the level takes). A companion's classes here are distinct."""
    joined = "\n".join(texts)
    decoder = json.JSONDecoder()
    for found in re.finditer(r'"next_level":\s*', joined):
        offers, _ = decoder.raw_decode(joined, found.end())
        for offer in offers:
            if offer.get("class_record_key") == class_record_key:
                return dict(offer)
    raise ValueError(f"no next_level offer for {class_record_key} in the request")


ABILITIES = (
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
)


def prefer(options: list[str], want: list[str], n: int) -> list[str]:
    """The *n* options that best match the build's *want* terms (record keys,
    ability names): each wanted term an option names counts for it, each
    other ability it names against it; ties keep the offered order."""

    def score(option: str) -> int:
        low = option.lower()
        hits = sum(1 for w in want if w and w.lower() in low)
        others = sum(1 for a in ABILITIES if a in low and a not in want)
        return hits - others

    return sorted(options, key=lambda o: -score(o))[:n]


def gm_level_fields(offer: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    """The GameMaster's ``companion_advance`` fields for *offer*, picked as
    the builds' vector *plan* for the level (its subclass, Primal Knowledge
    skill, feat and increases, further mastery), each from the keys offered
    and nothing else; a choice the plan does not name takes the first key."""
    feat = plan.get("feat") or {}
    want = [
        plan.get("subclass") or "",
        plan.get("primal_knowledge") or "",
        feat.get("key") or "",
        *plan.get("add_masteries", ()),
        *(feat.get("increases") or {}),
        *plan.get("want", ()),  # further picks a route names (a Fighting Style)
    ]
    fields: dict[str, Any] = {}
    if "subclass" in offer:
        [fields["subclass"]] = prefer(list(offer["subclass"]), want, 1)
        choices = offer["subclass"][fields["subclass"]]["picks"]
    else:
        choices = offer.get("picks", [])
    if offer.get("primal_knowledge"):
        [fields["primal_knowledge"]] = prefer(offer["primal_knowledge"], want, 1)
    picks: list[str] = []
    for choice in choices:
        # A Fighting Style offers its feat or its option (Blessed Warrior's
        # cantrips), not both: once the feat is picked the option is skipped.
        record = _style_record(choice["options"][0]) if choice["options"] else None
        if record and f"fighting_style:{record}:" in "".join(
            p for p in picks if ":feat:" in p
        ):
            continue
        chosen = prefer(choice["options"], want, choice["remaining"])
        picks += chosen
        for key in chosen:
            for then in choice.get("then", {}).get(key, []):
                picks += prefer(then["options"], want, then["remaining"])
    if picks:
        fields["picks"] = picks
    return fields


def _style_record(key: str) -> str | None:
    """The feature of a Fighting Style option key that is not its feat
    (``fighting_style:<record>:<component>:<verb>:<target>``), else None."""
    parts = key.split(":")
    if parts[0] != "fighting_style" or len(parts) < 5 or parts[3] == "feat":
        return None
    return parts[1]


def _declines(label: str) -> bool:
    """The default for a choice after a roll: keep the roll, spend nothing."""
    return any(
        w in label.lower()
        for w in ("decline", "keep", "don't", "do not", "unwilling", "no_", "no,")
    )


def _default_faces(roll: dict[str, Any], term: dict[str, Any], d20: str) -> str:
    """The player's default faces for one term: a d20 shows *d20*, any other
    die its highest face."""
    count, sides = term["count"], term["sides"]
    if "second wind" in roll["display_label"].lower():
        # A low default leaves Brakka hurt, so the Potion found next has a use.
        return " ".join(["1"] * count)
    # Each d20 of an Advantage roll (2d20kh1: Remarkable Athlete's
    # Initiative) shows *d20* too.
    return " ".join([d20 if sides == 20 else str(sides)] * count)


def _default_option(options: dict[str, dict[str, Any]]) -> str:
    """The default choice (its number): decline, else the first option."""
    return next(
        (i for i, o in options.items() if _declines(o["player_visible_label"])), "1"
    )


def _labelled(ask: Ask) -> Ask:
    """Every prompt names the window to act in."""

    def labelled(key: str, question: str, default: str) -> str:
        where = "[BROWSER]" if key.startswith("browser-") else "[THIS WINDOW]"
        return ask(key, f"{where} {question}", default)

    return labelled


def _check(label: str, ability: str, skill: str, **extra: Any) -> dict[str, Any]:
    """A shown, medium (DC 15) *ability* (*skill*) check."""
    return {
        "check_label": label,
        "subsystem_tag": "check",
        "visibility": "shown",
        "operation": "difficulty_check",
        "ability": ability,
        "skill": skill,
        "difficulty": "medium",
        **extra,
    }


def _rest(step: str, segment: str | None = None, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest_step": step,
        **kw,
    }
    if segment is not None:
        seconds = out.pop("seconds")
        out["attestation"] = {"instance_id": segment, "elapsed_seconds": seconds}
    return out


def _creature_attack(
    attacker: str, entry: str, sheet: str, **facts: Any
) -> dict[str, Any]:
    """*attacker*'s stat-block *entry* against *sheet*, in reach, with any
    GameMaster *facts* the entry needs (a grapple's grasping parts)."""
    return {
        "check_label": entry,
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(attacker),
            "entry": entry,
            "target": _ref(sheet, "character"),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
            **facts,
        },
    }


class _Seen(logging.Handler):
    """The messages a server logger emits (the app runs in this process)."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(record.getMessage())


def _outfit(
    index: Any,
    name: str,
    member: str,
    wielded: tuple[str, ...],
    *,
    sheet: Callable[[str], Any] = cast.sheet,
    options: dict[str, str] | None = None,
) -> tuple[Any, dict[str, Any], Any]:
    """*member*'s sheet (from *sheet*), its starting-equipment choice (each
    source's letter in *options*, else A; *wielded* record-key suffixes worn
    or wielded) and that choice judged under the story's own authority
    *index*; the product judges it again where it is stated (setup Accept,
    companion bind)."""
    state = sheet(member)
    choice: dict[str, Any] = {
        "options": {
            source: (options or {}).get(source, "A")
            for source in starting_equipment.sources(state)
        }
    }
    # The coins are what the chosen options leave (whole Gold Pieces here).
    funds = starting_equipment.judge(index, state, choice, ask=True).funds_gp
    state = state.model_copy(update={"currency": {Currency.GP: int(funds or 0)}})
    given = starting_equipment.judge(index, state, choice, ask=True).grants
    choice["equipped"] = [
        {"record_key": g.record_key, "component_key": g.component_key}
        for g in given
        if g.record_key.endswith(wielded)
    ]
    judged = starting_equipment.judge(index, state, choice, ask=True)
    if judged.problems:
        raise Halt(f"{name}'s starting equipment: {'; '.join(judged.problems)}")
    return state, choice, judged


def _bind(
    index: Any, name: str, member: str, wielded: tuple[str, ...]
) -> dict[str, Any]:
    """The GameMaster's bind of *member* with its starting equipment."""
    state, choice, judged = _outfit(index, name, member, wielded)
    return {
        "rolls": [],
        "companion_bind": {
            "name": name,
            "sheet": cast.dumped(state),
            "picks": list(cast.bind_picks(member)),
            "zero_hit_point_treatment": "character",
            "starting_equipment": choice,
            "holdings": [
                {
                    "record_key": g.record_key,
                    "component_key": g.component_key,
                    "quantity": g.quantity,
                    "equipped": g.equipped,
                }
                for g in judged.grants
            ],
            "reason": f"{name} joins Brakka at the ford",
        },
    }


class Route(Playtest):
    #: The story, its hero, the hero's class and the GameMaster's companions,
    #: with each member's cast id and vectors (``m2_alt_play`` overrides them).
    title = TITLE
    hero_name = "Brakka"
    hero_class = "classes.fighter"
    companion_names: tuple[str, ...] = ("Wren", "Oska")
    cast_ids = MEMBER
    strikes = STRIKES
    vector = staticmethod(cast.vector)
    #: The level-5 features E23 must show (``event`` kinds).
    level_five_kinds: tuple[str, ...] = ("extra", "oska_extra")

    def __init__(self, db: Path, port: int, ask: Ask, out: Out) -> None:
        super().__init__(db, port, _labelled(ask), out)
        self.blocked: list[tuple[str, str]] = []
        self.waiting: str | None = None  # the refused step later XP needs
        #: Scripted browser mode (e2e_server only): the app is driven by a
        #: spec that enters each suggested default, verified in the ledger.
        #: Off for a person in the browser, whose own dice go unchecked.
        self.follows_hints = False
        self.watch = False  # record each Turn's starting point (E2-HOLD)
        self.records: dict[str, Any] = {}
        self.members: list[str] = []  # the party's sheets, for ``_records``
        #: The extended route (levels 3-5, ``levels``) after RS1; off, the
        #: quick route ends at RS1 as before.
        self.extended = False
        self.resume_at = 0  # SCHEDULE's first step (a store saved before it)
        self.shown: set[str] = set()  # level-5 features checked once
        self.lines: list[str] = []  # the last Turn's Writer lines
        self._frenzy = False
        self._captains: list[str] = []
        self._endured = ""  # who spent Relentless Endurance, until a Long Rest
        self._gain: dict[str, Any] | None = None  # the hero's last level_gain
        self.provider.responders["decide_companion_choice"] = self._companion_choice

    def _companion_choice(self, texts: list[str]) -> Reply:
        """The scripted GameMaster's choice for a companion it runs (#231 M2:
        companion choices are the GameMaster's, never the Sojourner's): keep,
        decline or stay put where offered, else the first option. Its
        exceptions, as they would: a hit on Wren is halved by her Uncanny
        Dodge, and Oska dropped to 0 stays up at 1 (Relentless Endurance)."""
        question = choice_question(texts)
        options = question["options"]
        dodge = [
            o
            for o in options
            if "uncanny_dodge" in str(o["option_id"])
            or o["option_id"] == "relentless_endurance"
        ]
        pick = (
            dodge[0]
            if dodge
            else next((o for o in options if _declines(json.dumps(o))), options[0])
        )
        self.out(
            f"    The GameMaster decides for a companion: {question.get('prompt')}"
            f" -> {pick['option_id']}"
        )
        return Reply(
            tool_input={"option_id": pick["option_id"], "basis": "as she would"}
        )

    def failed(self) -> bool:
        """A failed check or any blocked step: the route did not complete."""
        return bool(self.blocked) or any(ok is False for _, ok in self.results)

    def block(self, step: str, why: str) -> None:
        self.blocked.append((step, why))
        self.out(f"    [BLOCKED] {step}: {why}")

    # -- acting ------------------------------------------------------------

    def _elsewhere(self, story: str) -> dict[str, int]:
        """Transcript lengths of every other story (browser wrong-story check)."""
        stories = self.s.client.get("/api/stories").json()["stories"]
        return {
            str(x["story_id"]): self._turns(str(x["story_id"]))
            for x in stories
            if str(x["story_id"]) != story
        }

    def _turns(self, story: str) -> int:
        """How many Turns *story* has delivered (backend read: the
        transcript API pages, and the long route passes a page)."""
        with self.s.session_factory() as session:
            return len(list_turns_by_story(session, UUID(story), limit=10**6))

    def _pending(self, story: str) -> dict[str, Any] | None:
        """The pending roll or decision a delivered Turn opened, if any."""
        found = self._interaction(story)
        if found.get("pending_roll") or found.get("pending_decision"):
            return found
        return None

    def _interaction(self, story: str) -> dict[str, Any]:
        """The pending roll or decision, if any (what the app's panel shows)."""
        resp = self.s.client.get(f"/api/stories/{story}/rpg/pending-interaction")
        assert resp.status_code == 200, resp.text
        found: dict[str, Any] = resp.json().get("interaction") or {}
        return found

    def _default_choice(self, options: dict[str, dict[str, Any]]) -> str:
        """The player's default for a choice the rules offer (its number)."""
        return _default_option(options)

    @staticmethod
    def _hint(
        now: dict[str, Any],
        d20: str,
        default: Callable[[dict[str, dict[str, Any]]], str] = _default_option,
    ) -> str:
        """What the terminal would enter for the panel's current step, for
        the browser spec: ``faces <term> | <term>``, ``choose <label>`` or
        ``narrate``. *default*: the route's default choice."""
        if roll := now.get("pending_roll"):
            return "faces " + " | ".join(
                _default_faces(roll, t, d20) for t in roll["terms"]
            )
        if asked := now.get("pending_decision"):
            options = {str(i): o for i, o in enumerate(asked["options"], 1)}
            return "choose " + options[default(options)]["player_visible_label"]
        return "narrate"

    def _ledger(self, story: str) -> dict[str, dict[str, Any]]:
        """The story's accepted rolls and choices (the action-resolution
        event ledger, a backend read): event id -> payload."""
        with self.s.session_factory() as session:
            rows = session.execute(
                text(
                    "SELECT event_id, payload_json FROM action_resolution_events"
                    " WHERE story_id = :story"
                ),
                {"story": story},
            ).all()
        return {str(e): json.loads(p) for e, p in rows}

    def _hit_defenses(self, story: str) -> list[dict[str, Any]]:
        """Every ``hit_defense`` record in the story's roll audit."""
        with self.s.session_factory() as session:
            rows = session.execute(
                text("SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"),
                {"s": story},
            ).scalars()
            found: list[dict[str, Any]] = []

            def walk(node: Any) -> None:
                if isinstance(node, dict):
                    if isinstance(node.get("hit_defense"), dict):
                        found.append(node["hit_defense"])
                    for v in node.values():
                        walk(v)
                elif isinstance(node, list):
                    for v in node:
                        walk(v)

            for raw in rows:
                walk(json.loads(raw or "null"))
        return found

    def _stored_text(self, story: str) -> str:
        """The story's accepted events and audited rolls, as one text (a
        backend read, for a rider's dice wherever the product keeps them)."""
        with self.s.session_factory() as session:
            audit = session.execute(
                text(
                    "SELECT check_label, modifiers_json, sheet_effects_json"
                    " FROM rpg_roll_audit WHERE story_id = :story"
                ),
                {"story": story},
            ).all()
        return json.dumps([self._ledger(story), [list(r) for r in audit]])

    def _entered_default(
        self, story: str, now: dict[str, Any], d20: str, seen: dict[str, Any]
    ) -> bool:
        """Whether the step the panel showed (*now*) was answered in the app
        with exactly the terminal's default: the faces of each term, or the
        default option. Read from the events accepted since *seen*."""
        new = [p for e, p in self._ledger(story).items() if e not in seen]
        if roll := now.get("pending_roll"):
            want = [
                {
                    "term_id": t["term_id"],
                    "values": [int(f) for f in _default_faces(roll, t, d20).split()],
                }
                for t in roll["terms"]
            ]
            got = [
                json.loads(p["raw_input_json"])
                for p in new
                if p.get("pending_roll_request_id") == roll["pending_roll_request_id"]
                and p.get("raw_input_json")
            ]
            ok = got == [want]
        elif asked := now.get("pending_decision"):
            options = {str(i): o for i, o in enumerate(asked["options"], 1)}
            want_id = options[self._default_choice(options)]["option_id"]
            got = [
                p["accepted_decision_option_id"]
                for p in new
                if p.get("kind") == "mechanical_decision"
                and p["decision_snapshot"].get("chooser", "sojourner") == "sojourner"
            ]
            ok = got == [want_id]
        else:
            # Ready for narration: nothing to enter; the narration must land.
            got, ok = [], not self._interaction(story)
        if not ok:
            self.out(f"    The app's entry differs from the default: {got}")
        return ok

    def _player_roll(
        self, key: str, story: str, opened: dict[str, Any], face: str
    ) -> str | None:
        """The player's own dice for *roll* and every roll or choice that
        follows it in the same action (attack, damage, Heroic Inspiration, a
        knockout): entered here, or in the app's roll panel. Each prompt is
        keyed ``<key>-<n>``. Returns the refusal, if any."""
        if self.browser:
            roll = opened.get("pending_roll")
            asked = (
                f"{roll['display_label']} ({roll['display_expression']})"
                if roll
                else opened["pending_decision"]["prompt"]
            )
            followed = True
            while now := self._interaction(story):
                seen = self._ledger(story)
                self.ask(
                    f"browser-roll-{key}",
                    f'In "{self.title}", the roll panel asks for {asked}:'
                    " roll your dice, enter them there and answer any choice it"
                    " offers; press Enter here when the result shows"
                    " (the terminal's default:"
                    f" {self._hint(now, face, self._default_choice)})",
                    "",
                )
                if self.follows_hints:
                    followed &= self._entered_default(story, now, face, seen)
            if self.follows_hints:
                # Scripted browser (e2e_server only): the spec entered each
                # suggested default, and the ledger shows exactly that, so the
                # route's default-dependent checks stay checked.
                self.check(
                    f"{key}: the app entered each default (ledger read)", followed
                )
            else:
                self.defaults = False  # the Owner's own dice: totals are not checked
            return None
        state: dict[str, Any] = dict(opened)
        n = 0
        while True:
            n += 1
            if pending := state.get("pending_roll"):
                body = {
                    "source": "physical_self_report",
                    "pending_roll_request_id": pending["pending_roll_request_id"],
                    "expected_instruction_revision": pending["instruction_revision"],
                    "term_results": [
                        {
                            "term_id": t["term_id"],
                            "values": self._faces(key, n, pending, t, face),
                        }
                        for t in pending["terms"]
                    ],
                }
                resp = self.s.client.post(f"/api/stories/{story}/rpg/rolls", json=body)
            elif asked := state.get("pending_decision"):
                # A choice the rules offer (Heroic Inspiration, a knockout).
                options = {str(i): o for i, o in enumerate(asked["options"], 1)}
                listed = "; ".join(
                    f"[{i}] {o['player_visible_label']}" for i, o in options.items()
                )
                default = self._default_choice(options)
                pick = self.choose(
                    f"{key}-{n}",
                    f"{asked['prompt']} {listed}",
                    default,
                    "|".join(options),
                )
                resp = self.s.client.post(
                    f"/api/stories/{story}/rpg/decisions",
                    json={
                        "decision_request_id": asked["decision_request_id"],
                        "expected_decision_revision": asked["decision_revision"],
                        "option_id": options[pick]["option_id"],
                    },
                )
            else:
                break
            if resp.status_code != 200:
                return f"refused: {resp.status_code} {resp.text}"
            state = resp.json()
        if state.get("interaction_phase") != "ready_for_narration":
            return f"the action still awaits the player: {state}"
        seq = state["sequence_id"]
        resp = self.s.client.post(f"/api/stories/{story}/rpg/sequences/{seq}/resume")
        if resp.status_code != 200:
            return f"resume refused: {resp.status_code} {resp.text}"
        body = resp.json()
        if body.get("disposition") != "delivered":
            return str(body.get("pipeline_error_summary"))
        return None

    def _faces(
        self, key: str, n: int, roll: dict[str, Any], term: dict[str, Any], d20: str
    ) -> list[int]:
        """The faces the player rolled for one term: a d20 defaults to *d20*,
        any other die to its highest face."""
        count, sides = term["count"], term["sides"]
        default = _default_faces(roll, term, d20)
        one = "(?:" + "|".join(str(i) for i in range(sides, 0, -1)) + ")"
        answer = self.choose(
            f"{key}-{n}",
            f"{roll['display_label']} ({roll['display_expression']}): your"
            f" {count}d{sides}, each face separated by a space",
            default,
            one + rf"(?: {one}){{{count - 1}}}",
        )
        return [int(f) for f in answer.split()]

    def act(
        self,
        key: str,
        story: str,
        tool_input: dict[str, Any] | Callable[[list[str]], dict[str, Any]],
        said: str,
        *,
        d20: tuple[int, ...] = (),
        face: str = "12",
    ) -> str | None:
        """The GameMaster's proposal for one player message (sent here, or by
        the Owner in the browser), then any player roll it asks for. None when
        a Turn was delivered, else the refusal verbatim. Backend dice (foes,
        companions) take *d20*. A callable *tool_input* is the GameMaster
        answering from its own request (the scene it is shown), once."""
        if self.watch:
            self.records = self._records(story)  # this Turn's starting point
        if callable(tool_input):
            read = tool_input

            def once(texts: list[str]) -> Reply:
                del self.provider.responders["rpg_adjudication"]
                return Reply(tool_input=read(texts))

            self.provider.responders["rpg_adjudication"] = once
        else:
            self.provider.push("rpg_adjudication", Reply(tool_input=tool_input))
        self.dice.d20[:] = list(d20)
        calls = len(self.provider.calls_for("rpg_adjudication"))
        before = self._turns(story)
        summary: str | None = None
        if self.browser:
            others = self._elsewhere(story)
            title = self.title
            question = f'In the story "{title}", send: {said} (press Enter here after)'
            while len(self.provider.calls_for("rpg_adjudication")) == calls:
                answer = self.ask(f"browser-{key}", question, "")
                question = f'Nothing reached the GameMaster yet. In "{title}", send it'
            if self.follows_hints and answer:
                # The spec's capture of the app's /turns response for an
                # undelivered Turn: the player-safe summary the app showed.
                summary = json.loads(answer).get("pipeline_error_summary")
        else:
            self.out(f"    You say: {said}")
            resp = self.s.client.post(
                f"/api/stories/{story}/turns", json={"user_input": said}
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            # An undelivered Turn with no pipeline error names its disposition
            # (hosted credits exhausted, for one), never a bare "not delivered".
            summary = body.get("pipeline_error_summary") or (
                None
                if body.get("disposition") == "delivered"
                else f"{body.get('disposition')}: {json.dumps(body)[:400]}"
            )
        if self.provider._queues.get(
            "rpg_adjudication"
        ) or self.provider.responders.pop(  # noqa: SLF001
            "rpg_adjudication", None
        ):
            raise RuntimeError("the GameMaster's queued proposal was not consumed")
        roll = self._pending(story)
        if roll is not None:
            # The "Roll needed" Turn is already delivered; the result must be too.
            refused = self._player_roll(key, story, roll, face)
            if refused is not None:
                return refused
            if any(x.startswith("Roll needed") for x in _shown(self.s)):
                return "the roll's result was not delivered"
        if self._turns(story) > before:
            return None
        if self.browser:
            moved = {k for k, n in self._elsewhere(story).items() if n != others.get(k)}
            if moved:
                raise Halt(
                    f"the message went to story {sorted(moved)}, not {story}"
                    f' ("{self.title}"). Play only in "{self.title}"'
                )
        return str(summary or f'not delivered in "{self.title}" (the app shows why)')

    def must(
        self, key: str, story: str, tool_input: dict[str, Any], said: str, **kw: Any
    ) -> None:
        """A step the rest of the route stands on: refused ends the run."""
        refused = self.act(key, story, tool_input, said, **kw)
        kept, self.defaults = self.defaults, True  # delivery is checked whatever
        self.check(f"{key}: delivered", refused is None)
        self.defaults = kept
        if refused is not None:
            raise Halt(refused)

    # -- the route ---------------------------------------------------------

    def run(self) -> None:
        self.out(f"Store: {self.db}")
        self.out(
            f'This is the M2 route (story "{self.title}", port {self.port}), not M1.'
        )
        self.out(
            "Prompts start with [THIS WINDOW] (answer here) or [BROWSER] (act in"
            f" the app at http://127.0.0.1:{self.port}, then press Enter here)."
        )
        self.browser = (
            self.ask("mode", "Play the hero from the [t]erminal or the [b]rowser?", "t")
            == "b"
        )
        try:
            self.story()
        except Halt as halt:
            self.results.append(("the route ran to the end", False))
            self.out(f"    Refused: {halt}")
            self.out("    The route cannot continue from here. Run play.py again.")

    def story(self) -> None:
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            story, sheet = self.create()
            party = self.bind(story)

            def fight(eid: str) -> None:
                self.encounter(story, sheet, party, eid, *FIGHTS[eid])

            fight("E1")
            self.short_rest(story, sheet, party)
            self.explore(story, party)
            self.boss_hold(story, sheet, party)
            self.potion(story, sheet)
            fight("E2")
            self.long_rest(story, sheet, party)
            fight("E3")
            fight("E4")
            self.level_offer(story)
            fight("E5")
            self.level_two(story, sheet, party)
            kept = self.snapshot(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.reload(story, sheet, party, kept)
            if not self.extended:
                return
            pending = self.to_level_five(story, sheet, party)
        # RS-DIE: a restart between the hero's stored die request and its face.
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.level_five(story, sheet, party, pending)
            kept = self.snapshot(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.reload_at_five(story, sheet, party, kept)

    def create(self) -> tuple[str, str]:
        self.step("C1. Create the hero: Brakka, Human Criminal Fighter 1")
        s = self.s
        s.seed_hosted("100000")  # TEST-ONLY: hosted entitlement on the temp store
        self.bound = None
        if self.here("create", f'Create an RPG story "{TITLE}", character Brakka'):
            resp = s.client.post(
                "/api/stories",
                json={"title": TITLE, "mode": "rpg", "character_name": "Brakka"},
            )
            assert resp.status_code == 201, resp.text
            self.bound = str(resp.json()["story_id"])
        else:
            stories = s.client.get("/api/stories").json()["stories"]
            found = [str(x["story_id"]) for x in stories if x["title"] == TITLE]
            if len(found) != 1:
                raise Halt(f"{len(found)} stories titled {TITLE!r}, not one: {found}")
            self.bound = found[0]
        story = self.bound
        self.setup_say(
            story, "A river ford on the old trade road; goblins in the reeds."
        )
        self.world(story)
        sheet = _sheet_id(s, story)
        # The scripted setup Writer reads the message as the builds' sheet,
        # with the starting equipment the Sojourner chose: option A from each
        # source, Chain Mail worn and the Greatsword wielded (AC 16).
        now = datetime.now(UTC).isoformat()
        with s.session_factory() as session:
            index = authority_index(
                session, current_binding(session, PACKAGE, now=now), now=now
            )
        state, choice, judged = _outfit(
            index, "Brakka", "F", ("chain_mail", "greatsword")
        )
        reply = _sheet_reply(state)
        reply.tool_input["result"]["starting_equipment"] = choice
        s.provider.push("rpg_setup_writer", reply)
        self.out(
            f"    You choose {choice['options']}; {len(judged.grants)} holdings,"
            f" {dict(state.currency or {})} in coin"
        )
        self.setup_say(
            story, "Brakka: a Human Criminal Fighter, Great Weapon Fighting."
        )
        candidate = _view(s, story)["candidate"]
        if candidate is None:
            raise Halt(f'no character proposed in "{TITLE}" (sent to another story?)')
        for problem in candidate["problems"]:
            self.out(f"    Setup names: {problem}")
        self.check("setup names no problem", candidate["problems"] == [])
        if self.here("accept", "Accept character"):
            _op(
                s,
                story,
                "accept-character",
                {"expected_candidate_revision": candidate["revision"]},
            )
        self.check("character accepted", _stored(s, sheet) is not None)
        with s.session_factory() as session:
            held = holdings.items_held_by(
                session, holdings.Holder(holdings.HolderKind.CHARACTER, UUID(sheet))
            )
        self.check(
            f"Brakka holds the {len(judged.grants)} chosen items (backend read)",
            len(held) == len(judged.grants),
        )
        self.wears("Brakka", sheet, ("chain_mail", "greatsword"))
        if self.here(
            "configure",
            "Save configuration (Campaign, Gritty, Player rolls, no GM cheating,"
            " content boundaries: no gore)",
        ):
            resp = s.client.post(
                f"/api/stories/{story}/setup",
                json={
                    "mode": "rpg",
                    **{k: v for k, v in CONFIG.items() if v is not None},
                    "expected_configuration_revision": _view(s, story)[
                        "configuration_revision"
                    ],
                },
            )
            assert resp.status_code == 200, resp.text
        self.setup_say(story, "Ready to confirm settings.")
        if self.here("complete", "Complete setup"):
            revision = _view(s, story)["configuration_target"]["configuration_revision"]
            _op(s, story, "complete", {"expected_configuration_revision": revision})
        done = _view(s, story)
        self.check(
            "in play", (done["phase"], done["play_status"]) == ("complete", "in_play")
        )
        saved = s.client.get(f"/api/stories/{story}/setup").json()["setup_state"]
        self.check("player_rolls saved", saved.get("dice_handling") == "player_rolls")
        created = _stored(s, sheet)
        self.check(
            "bound to the selected release's projection",
            created.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2],
        )
        self.reads(story)
        self.check(
            f"maximum {cast.level_1_maximum('F')} (the build's)",
            created.state.hit_points.maximum == cast.level_1_maximum("F"),
        )
        return story, sheet

    def _bound(self, proposal: dict[str, Any]) -> dict[str, Any]:
        bind = proposal["companion_bind"]
        self.out(
            f"    The GameMaster chooses {bind['starting_equipment']['options']};"
            f" {len(bind['holdings'])} holdings,"
            f" {bind['sheet'].get('currency')} in coin"
        )
        return proposal

    def bind(self, story: str) -> dict[str, str]:
        self.step("C1. The GameMaster binds Wren (Rogue 1) and Oska (Barbarian 1)")
        binding = _stored(self.s, _sheet_id(self.s, story)).binding
        with self.s.session_factory() as session:
            index = authority_index(session, binding, now=datetime.now(UTC).isoformat())
        for name, member, held in (
            ("Wren", "R", ("leather_armor", "shortsword")),
            ("Oska", "B", ("greataxe",)),
        ):
            self.must(
                f"bind-{name.lower()}",
                story,
                self._bound(_bind(index, name, member, held)),
                f"{name} joins us at the ford.",
            )
            self.writer()
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        party = {v.label: str(k) for k, v in found.items()}
        self.out(f"    Open companions (backend read): {sorted(party)}")
        self.out("    No player surface lists companions yet; the transcript says so.")
        self.check("Wren and Oska bound", sorted(party) == ["Oska", "Wren"])
        for name, member in (("Wren", "R"), ("Oska", "B")):
            if name in party:
                hp = _stored(self.s, party[name]).state.hit_points.maximum
                self.check(
                    f"{name}: maximum {cast.level_1_maximum(member)} (the build's)",
                    hp == cast.level_1_maximum(member),
                )
        if sorted(party) != ["Oska", "Wren"]:
            raise Halt("the party is not bound")
        self.wears("Wren", party["Wren"], ("leather_armor", "shortsword"))
        self.wears("Oska", party["Oska"], ("greataxe",))
        return party

    def wears(self, name: str, holder: str, suffixes: tuple[str, ...]) -> None:
        """Each of *suffixes* is an item *holder* holds equipped (backend read)."""
        with self.s.session_factory() as session:
            items = holdings.items_held_by(
                session, holdings.Holder(holdings.HolderKind.CHARACTER, UUID(holder))
            )
        for suffix in suffixes:
            on = [i.equipped for i in items if i.record_key.endswith(suffix)]
            self.check(f"{name} wears or wields {suffix} (backend read)", any(on))

    def encounter(
        self,
        story: str,
        sheet: str,
        party: dict[str, str],
        eid: str,
        title: str,
        foes: tuple[tuple[str, str], ...],
        total: int,
    ) -> bool:
        """Route encounter *eid*: Initiative, every turn until no foe stands,
        then its settlement. True when each party member's XP total is now
        *total*; a refusal is BLOCKED, verbatim, with what needs it."""
        names = ", ".join(n for n, _ in foes)
        self.step(f"{eid}. {title}: {names}")
        refs = [
            _ref(sheet, "character"),
            *(_ref(party[n], "character") for n in self.companion_names),
        ]
        newcomers = tuple(_new(n, t) for n, t in foes)
        everyone = [*refs, *(f["subject"] for f in newcomers)]
        entry = _entry("start_encounter", everyone, everyone, newcomers)
        refused = self.act(
            f"{eid.lower()}-start",
            story,
            {"rolls": [entry]},
            f"{title}!",
            d20=(10,) * len(everyone),
        )
        if refused is not None:
            self.check("nothing started", _order(self.s, story) is None)
            return self.stop(f"{eid} Initiative", refused)
        self.writer()
        self.out(f"    Initiative order (backend read): {_order(self.s, story)}")
        admitted = _audits(self.s, story, "start_encounter")[-1]["admitted"]
        ids = {a["name"]: str(a["subject_id"]) for a in admitted}
        members = {self.hero_name: sheet, **party}
        strikes = {
            ids[foe]: (dict(foes)[foe], members[member])
            for foe, member in self.strikes.get(eid, ())
        }
        refused = self.fight(eid, story, sheet, party, ids, strikes)
        if refused is not None:
            self.stop(f"{eid} rounds", refused)
            self.break_off(eid, story, sheet)
            return False
        return self.settle(eid, story, sheet, party, list(ids.values()), total)

    def break_off(self, eid: str, story: str, sheet: str) -> None:
        """Not won, so no XP: the GameMaster ends the encounter (the foes break
        off). Refused, the run ends: no rest is tried while combat goes on."""
        self.step(f"{eid} not won: the GameMaster ends it, no XP awarded")
        self.must(
            f"{eid.lower()}-broken-off",
            story,
            {
                "rolls": [
                    _edge_roll("end_encounter", sheet, "character") | {"subject": None}
                ]
            },
            "The rest break off and flee.",
        )
        self.check("the encounter ended", _order(self.s, story) is None)

    def boss_hold(self, story: str, sheet: str, party: dict[str, str]) -> None:
        """Regression for an existing M4 gap (Codex review 03:21): the Goblin
        Boss's Redirect Attack holds every attack on it, before any die. The
        refusal must stay visible, with its precise cause, until M4 types it;
        no XP is awarded and route E2 is played with the alternate roster."""
        self.step("E2-HOLD. Expected refusal (M4 creature-Reaction gap): a Goblin Boss")
        handler = _Seen()
        seen = handler.seen
        log = logging.getLogger("afterworlds.pipeline.rpg.disclosure")
        log.addHandler(handler)
        try:
            refs = [
                _ref(sheet, "character"),
                *(_ref(party[n], "character") for n in ("Wren", "Oska")),
            ]
            newcomers = (_new("Goblin Boss", BOSS),)
            everyone = [*refs, *(f["subject"] for f in newcomers)]
            before = {w: self._xp(w) for w in (sheet, *party.values())}
            refused = self.act(
                "boss-start",
                story,
                {"rolls": [_entry("start_encounter", everyone, everyone, newcomers)]},
                "A Goblin Boss blocks the path!",
                d20=(10,) * len(everyone),
            )
            if refused is not None:
                self.block("E2-HOLD Initiative", refused)
                return
            self.writer()
            admitted = _audits(self.s, story, "start_encounter")[-1]["admitted"]
            ids = {a["name"]: str(a["subject_id"]) for a in admitted}
            self.members, self.watch = [sheet, *party.values()], True
            try:
                refused = self.fight("boss", story, sheet, party, ids, {})
            finally:
                self.watch = False
        finally:
            log.removeHandler(handler)
        precise = [m for m in seen if REDIRECT in m]
        for line in precise[:1]:
            self.out(f"    Precise cause (server log): {line}")
        self.out(f"    The party is told: {refused}")
        # Server records from the refused Turn's start: nothing was written,
        # no die thrown, nothing pending, no creature or sheet changed.
        after = self._records(story)
        changed = sorted(k for k in after if after[k] != self.records.get(k))
        if changed:
            self.out(f"    Changed by the refused Turn: {changed}")
        self.check(
            "the refused attack recorded nothing: no Turn, roll, die or state change"
            " (backend read)",
            refused is not None and not changed,
        )
        if self.browser and not self.follows_hints:
            # A person in the browser: the runner never sees the app's reply.
            kept, self.defaults = self.defaults, False
        else:
            kept = self.defaults
        self.check(
            "an attack on the Goblin Boss is refused before any die",
            refused is not None and "[unsupported_capability]" in refused,
        )
        self.check(
            "the party is not told the hidden cause",
            refused is not None and "Redirect" not in refused,
        )
        self.defaults = kept
        self.check("the refusal's cause is the Boss's Redirect Attack", bool(precise))
        self.break_off("E2-HOLD", story, sheet)
        self.check(
            "no XP for the Boss",
            all(self._xp(w) == xp for w, xp in before.items()),
        )

    def _xp(self, who: str) -> int:
        return int(_stored(self.s, who).state.experience_points or 0)

    def stop(self, step: str, why: str) -> bool:
        """*step* is refused: it and everything that needs its XP is blocked."""
        self.block(step, why)
        self.waiting = step
        return False

    # -- E1: one action per turn, in the stored Initiative order -----------

    def _items(self, holder: str, kind: str = "character") -> list[Any]:
        with self.s.session_factory() as session:
            return list(
                holdings.items_held_by(
                    session, holdings.Holder(holdings.HolderKind(kind), UUID(holder))
                )
            )

    def _held(self, holder: str, kind: str, record: str) -> str:
        """The item id of *holder*'s *record* (backend read: the GameMaster's
        context names held items by id)."""
        items = self._items(holder, kind)
        for item in items:
            if item.record_key == record:
                return str(item.item_id)
        raise Halt(f"{holder} holds no {record}: {[i.record_key for i in items]}")

    def _records(self, story: str) -> dict[str, Any]:
        """What a refused Turn must leave untouched (backend reads): the
        transcript, the roll audit, the action-resolution ledger, the dice
        thrown, the pending interaction and every creature's stored state."""
        with self.s.session_factory() as session:
            counts = {
                table: session.execute(
                    text(
                        f"SELECT COUNT(*) FROM {table} WHERE story_id = :s"
                    ),  # noqa: S608
                    {"s": story},
                ).scalar_one()
                for table in ("rpg_roll_audit", "action_resolution_events")
            }
            creatures = session.execute(
                text("SELECT creature_id, document FROM dnd5e_creatures")
            ).all()
        return {
            "turns": self._turns(story),
            **counts,
            "dice thrown": len(self.thrown),
            "pending": self._interaction(story),
            "creatures": {str(c): str(d) for c, d in creatures},
            "sheets": {
                who: _stored(self.s, who).state.model_dump(mode="json")
                for who in self.members
            },
        }

    def _hp(self, creature: str) -> int:
        with self.s.session_factory() as session:
            [document] = session.execute(
                text("SELECT document FROM dnd5e_creatures WHERE creature_id = :c"),
                {"c": creature},
            ).one()
        found = document if isinstance(document, dict) else json.loads(document)
        return int(found["hit_points"]["current"])

    def _encounter(self, story: str) -> Any:
        with self.s.session_factory() as session:
            return coordination.read(session, UUID(story)).document.encounter

    def _swing(
        self, holder: str, record: str, target: str, hands: int, actor: bool
    ) -> dict[str, Any]:
        item = self._held(holder, "character", record)
        roll: dict[str, Any] = {
            "check_label": f"{record.rsplit('.', 1)[-1].title()} attack",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "weapon_attack",
            "weapon_attack": {
                "weapon_item_id": item,
                "target": _ref(target),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {
                    "held": [{"item_id": item, "hands": hands}],
                    "free_hands": 2 - hands,
                },
            },
        }
        if actor:
            roll["actor"] = _ref(holder, "character")
        # The GameMaster's statement (code derives no allegiance): every foe
        # the party swings at is its enemy (an attack on one extends Rage).
        roll["weapon_attack"]["target_is_enemy"] = True
        if self._captains:
            # The GameMaster's aura statement: a Hobgoblin Captain's Aura of
            # Authority covers only its allies, never the party's attacks.
            roll["weapon_attack"]["auras_in_range"] = []
        if record.endswith("shortsword"):  # Finesse: Wren uses her Dexterity
            roll["weapon_attack"]["ability"] = "dexterity"
            # The GameMaster's scene facts for Sneak Attack: in reach, and no
            # ally it places beside the target (the route models no positions).
            roll["weapon_attack"]["target_within_5_feet"] = True
            roll["weapon_attack"]["allies_within_5_feet_of_target"] = []
        return roll

    def fight(
        self,
        eid: str,
        story: str,
        sheet: str,
        party: dict[str, str],
        foes: dict[str, str],
        strikes: dict[str, tuple[str, str]],
    ) -> str | None:
        """Every combatant's turn in order until no foe stands: Brakka's
        greatsword (your dice), the GameMaster's companions (backend dice),
        each of *strikes* (foe id: its attack entry, the member it hits) once,
        the other foes holding. *eid*'s ``EVENTS`` are played where they are
        legal: Oska's Rage on his first turn, Wren's Help for Oska on hers,
        Brakka's Second Wind on his first turn below maximum. Returns the
        first refusal, verbatim."""
        key = eid.lower()
        events = set(EVENTS.get(eid, ()))
        weapons = {
            party["Wren"]: ("equipment.weapons.shortsword", 1),
            party["Oska"]: ("equipment.weapons.greataxe", 2),
        }
        opening: list[dict[str, Any]] = []
        helped = ""  # the foe Wren's Help is held on, until Oska attacks it
        self._oska = party["Oska"]
        self._captains = [f for n, f in foes.items() if n.startswith("Captain")]
        for turn in range(1, 201):
            standing = [f for f in foes.values() if self._hp(f) > 0]
            if not standing:
                self.must(
                    f"{key}-end",
                    story,
                    {
                        "rolls": [
                            *opening,
                            _edge_roll("end_encounter", sheet, "character")
                            | {"subject": None},
                        ]
                    },
                    "The last foe falls. It is over.",
                )
                self.check("the fight ended", _order(self.s, story) is None)
                for missed in sorted(events):  # never silently skipped
                    self.block(f"{eid} {missed}", "the fight ended before its turn")
                return None
            encounter = self._encounter(story)
            who = encounter.next_subject
            subject = str(who.subject_id)
            after: tuple[str, str, int] | None = None  # an event to check
            also: tuple[str, str, int] | None = None  # a second one
            name = next((n for n, f in foes.items() if f == subject), None)
            self.out(f"    Round {encounter.round}: {name or subject}'s turn")
            face = "15"
            if subject == sheet:
                labels = {str(i): f for i, f in enumerate(standing, 1)}
                names = {f: n for n, f in foes.items()}
                pick = self.choose(
                    f"{key}-target-{turn}",
                    "Brakka attacks with the greatsword. Which foe? "
                    + "; ".join(f"[{i}] {names[f]}" for i, f in labels.items()),
                    "1",
                    "|".join(labels),
                )
                rolls = [*opening, _edge_roll("begin_turn", sheet, "character")]
                said = f"I swing my greatsword at {names[labels[pick]]}."
                hp = _stored(self.s, sheet).state.hit_points
                if "second_wind" in events and hp.current < hp.maximum:
                    events.discard("second_wind")
                    rolls.append(_recover("second_wind"))
                    said = "I catch my breath (Second Wind), then " + said[2:]
                    after = ("second_wind", sheet, hp.current)
                elif "potion" in events and hp.current < hp.maximum:
                    events.discard("potion")  # the Bonus Action, on his own turn
                    item = self._held(sheet, "character", POTION)
                    rolls.append(_recover("healing_item", healing_item_id=item))
                    said = "I gulp the potion, then " + said[2:]
                    after = ("potion", sheet, hp.current)
                bound = BOUND["greatsword"]
                if "crit" in events:
                    events.discard("crit")  # a 19: Champion's Improved Critical
                    face, bound = "19", BOUND["greatsword_critical"]
                    after = ("crit", sheet, 0)
                # Extra Attack (Fighter 5): two attacks in the Attack action;
                # Action Surge (the player's choice) takes one more action.
                swings = 2 if self._level(sheet) >= 5 else 1
                surge = "surge" in events and self.choose(
                    f"{key}-surge-{turn}",
                    "Use Action Surge for one more action this turn? [y/n]",
                    "y",
                    "[yn]",
                )
                if surge:
                    events.discard("surge")
                if surge == "y":
                    rolls.append(_feature("action_surge", "Action Surge"))
                    said = "I surge forward: " + said
                    after = ("surge", sheet, self._used(sheet, "action_surge"))
                    swings *= 2
                aimed = self._aim(
                    [labels[pick], *(f for f in standing if f != labels[pick])],
                    swings,
                    bound,
                )
                if swings > 1 and after is None and "extra" not in self.shown:
                    after = ("extra", sheet, len(aimed))
                rolls += [
                    self._swing(sheet, "equipment.weapons.greatsword", t, 2, False)
                    for t in aimed
                ]
                opening = [_edge_roll("end_turn", sheet, "character")]
                d20: tuple[int, ...] = ()
            elif subject in weapons:
                if opening:  # the hero acts in a Turn of its own
                    refused = self.act(
                        f"{key}-{turn}-done", story, {"rolls": opening}, "Your go."
                    )
                    if refused is not None:
                        return f"Brakka's end of turn {turn}: {refused}"
                    self.writer()
                record, hands = weapons[subject]
                me = {"actor": _ref(subject, "character")}
                # Extra Attack (Barbarian 5): Oska's two attacks.
                swings = (
                    2 if subject == party["Oska"] and self._level(subject) >= 5 else 1
                )
                act: list[dict[str, Any]] = [
                    self._swing(subject, record, t, hands, True)
                    for t in self._aim(standing, swings, BOUND["greataxe"])
                ]
                said = "The party fights on."
                if swings > 1 and "oska_extra" not in self.shown:
                    also = ("oska_extra", subject, len(act))  # beside any Rage
                if subject == party["Oska"] and "rage" in events:
                    events.discard("rage")
                    act.insert(0, _rage("enter") | me)
                    said = "Oska roars into a Rage and swings."
                    after = ("rages", subject, self._used(subject, "rages"))
                    if eid in LATER and self._level(subject) >= 3:
                        # Reckless Attack while raging: Berserker's Frenzy.
                        act[1]["weapon_attack"]["reckless_attack"] = True
                        said = "Oska roars into a Rage and swings recklessly."
                        self._frenzy = True
                elif subject == party["Wren"] and "help" in events:
                    events.discard("help")
                    act = [_help(standing[0], party["Oska"]) | me]
                    said = f"Wren distracts {name_of(foes, standing[0])} for Oska."
                    after = ("help", standing[0], 0)
                elif subject == party["Oska"] and helped in standing:
                    act = [self._swing(subject, record, helped, hands, True)]
                    after = ("helped", helped, 0)
                    helped = ""
                rolls = [
                    _edge_roll("begin_turn", subject, "character") | me,
                    *act,
                    _edge_roll("end_turn", subject, "character") | me,
                ]
                # Later fights: two d20s for each of Extra Attack's attacks
                # (Reckless Attack's Advantage).
                opening, d20 = [], (15, 15) if eid not in LATER else (15,) * 4
            elif subject in strikes and self._hp(subject) > 0:
                template, target = strikes.pop(subject)
                facts = GRASP.get(template, {})
                strike = _creature_attack(subject, ATTACK[template], target, **facts)
                if target == party["Wren"] and self._level(target) >= 5:
                    # The GameMaster's scene fact for Uncanny Dodge (in bright
                    # light, face to face); taking it is the GameMaster's call.
                    strike["hit_defense"] = {"sees_attacker": True}
                    after = ("dodge", target, self._hp_of(target))
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    strike,
                    _edge_roll("end_turn", subject),
                ]
                hit = "me" if target == sheet else name_of(party, target)
                said = f"{name} attacks {hit}."
                after = after or ("struck", target, self._hp_of(target))
                opening, d20 = [], (18,)
                if BLOWS.get(eid) == name:
                    # The foe's dice (scripted): a 20, then 8 on each damage die.
                    d20, self.dice.other = (20,), 8
                    after = ("endured", target, self._hp_of(target))
            else:
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    _edge_roll("end_turn", subject),
                ]
                said = "The fight goes on."
                opening, d20 = [], ()
            refused = self.act(
                f"{key}-{turn}", story, {"rolls": rolls}, said, d20=d20, face=face
            )
            self.dice.other = 2  # after a ``BLOWS`` strike's 8s
            if refused is not None:
                return f"{name or subject}'s turn {turn}: {refused}"
            self.lines = self.writer()
            if after is not None:
                self.event(*after)
                if after[0] == "help":
                    helped = after[1]
            if also is not None:
                self.event(*also)
        return "no foe fell within 200 turns"

    def event(self, kind: str, who: str, before: int) -> None:
        """The stored effect of one optional event (backend reads)."""
        if kind == "second_wind":
            now = self._hp_of(who)
            self.out(f"    Brakka: {before} -> {now} HP (Second Wind)")
            self.check("Second Wind healed Brakka", now > before)
            self.check("a Second Wind use spent", self._used(who, "second_wind") == 1)
        elif kind == "help":
            helps = self._helps(who)
            self.check(
                "Wren's Help is held on the foe, for Oska (backend read)",
                [[str(t.subject_id) for t in h.targets] for h in helps]
                == [[self._oska]],
            )
        elif kind == "helped":
            self.check("Oska's attack spent Wren's Help", self._helps(who) == [])
        elif kind == "potion":
            now = self._hp_of(who)
            self.out(f"    Brakka: {before} -> {now} HP (Potion of Healing)")
            self.check("the Potion healed Brakka", now > before)
            left = [i for i in self._items(who) if i.record_key == POTION]
            self.check("the Potion is used up", all(i.quantity == 0 for i in left))
        elif kind == "rages":
            self.check(
                "Oska's Rage spent a use", self._used(who, "rages") == before + 1
            )
            if self._frenzy:
                self._frenzy = False
                self.check(
                    "Frenzy: Oska's reckless raging hit rolled its dice (stored"
                    " records)",
                    # its dice (``"frenzy": {"dice": ...}``) or their roll's
                    # label, not Frenzy's mere citation
                    re.search(
                        r"frenzy\W+dice|Frenzy damage",
                        self._stored_text(self.bound or ""),
                    )
                    is not None,
                )
        elif kind == "crit":
            self.check(
                "a 19 is a critical success (Champion's Improved Critical)",
                any(
                    "Greatsword attack" in x and "critical success" in x
                    for x in self.lines
                ),
            )
            self.check(
                "Remarkable Athlete's move was offered and answered (ledger read)",
                any(
                    p.get("kind") == "mechanical_decision"
                    and "athlete" in json.dumps(p).lower()
                    for p in self._ledger(self.bound or "").values()
                ),
            )
        elif kind == "surge":
            self.check(
                "Action Surge spent its use",
                self._used(who, "action_surge") == before + 1,
            )
            self.check(
                "two Greatsword attacks in the surged Turn (Writer's lines)",
                sum("Greatsword attack" in x for x in self.lines) >= 2,
            )
        elif kind in ("extra", "oska_extra"):
            self.shown.add(kind)
            weapon = "Greatsword" if kind == "extra" else "Greataxe"
            name = "Brakka" if kind == "extra" else "Oska"
            self.out(f"    {name} aims {before} attacks (Extra Attack)")
            self.check(
                f"{name}'s Extra Attack: two {weapon} attacks in one Attack action"
                " (Writer's lines)",
                before == 2 and sum(f"{weapon} attack" in x for x in self.lines) >= 2,
            )
        elif kind == "dodge":
            now = self._hp_of(who)
            self.out(f"    Wren: {before} -> {now} HP (Uncanny Dodge)")
            # A companion's Reaction is the attack's record (the roll audit's
            # ``hit_defense``), not a ledger decision as the hero's is.
            taken = [
                d
                for d in self._hit_defenses(self.bound or "")
                if d.get("chooser") == "gamemaster"
                and d.get("decision") == "take:classes.rogue.uncanny_dodge"
            ]
            self.out(f"    Uncanny Dodge (roll audit): {taken}")
            self.check(
                "the GameMaster took Wren's Uncanny Dodge (roll audit)", bool(taken)
            )
            self.check(
                "the hit's damage was halved, rounded down (roll audit)",
                bool(taken) and taken[-1]["after"] == taken[-1]["before"] // 2,
            )
            self.check("Wren's Hit Points fell by the halved damage", now < before)
        elif kind == "endured":
            now = self._hp_of(who)
            self.out(f"    Oska: {before} -> {now} HP (Relentless Endurance)")
            self.check(
                "the Ogre's attack on Oska at full Hit Points is resolved, not"
                " refused before any die (G1)",
                now < before,
            )
            self.check("the GameMaster keeps Oska up at 1 Hit Point", now == 1)
            self.check(
                "Relentless Endurance's use is spent",
                self._used(who, "relentless_endurance") == 1,
            )
            self._endured = who
        elif kind == "struck":
            now = self._hp_of(who)
            self.out(f"    Struck: {before} -> {now} HP (backend read)")
            self.check("the strike landed (Hit Points fell)", now < before)

    def _helps(self, creature: str) -> list[Any]:
        """The Help effects *creature*'s stored state holds."""
        with self.s.session_factory() as session:
            stored = state_store.get_creature(session, UUID(creature))
        effects = stored.state.active_effects or () if stored else ()
        return [e for e in effects if e.source.record_key == "glossary.help"]

    def _hp_of(self, who: str) -> int:
        return int(_stored(self.s, who).state.hit_points.current)

    def _used(self, who: str, counter: str) -> int:
        """Expended uses of *who*'s counter whose id or entitlement names it."""
        found = [
            c.expended
            for c in _stored(self.s, who).state.usage_counters or ()
            if counter in (c.counter_id or "") or c.entitlement_key == counter
        ]
        return int(found[0]) if found else -1

    def settle(
        self,
        eid: str,
        story: str,
        sheet: str,
        party: dict[str, str],
        foes: list[str],
        total: int,
    ) -> bool:
        gain = GAIN[eid]
        self.step(f"{eid} settlement: each helper gains {gain} (route total {total})")
        members = ((self.hero_name, sheet), *party.items())
        before = {
            who: _stored(self.s, who).state.experience_points or 0 for _, who in members
        }
        award = {
            "basis": "creatures",
            "defeated": [
                {**_ref(f), "outcome": "killed", "rationale": "slain in the fight"}
                for f in foes
            ],
            "helpers": [
                {**_ref(x, "character"), "contribution": "fought beside the party"}
                for x in (sheet, *(party[n] for n in self.companion_names))
            ],
            "reason": f"{eid}: the foes are dead",
        }
        refused = self.act(
            f"{eid.lower()}-xp",
            story,
            {"rolls": [], "experience_award": award},
            "We catch our breath.",
        )
        if refused is not None:
            return self.stop(f"{eid} settlement", refused)
        self.writer()
        after = {}
        for name, who in members:
            after[who] = _stored(self.s, who).state.experience_points or 0
            self.out(f"    {name}: {after[who]} XP (backend read)")
            self.check(
                f"{name}: {before[who]} + {gain} XP", after[who] == before[who] + gain
            )
        if self.waiting is None:  # no earlier encounter was refused
            self.check(
                f"each helper's route total is {total}",
                set(after.values()) == {total},
            )
        return all(after[w] == before[w] + gain for w in after)

    def short_rest(self, story: str, sheet: str, party: dict[str, str]) -> None:
        self.step("SR1. Short Rest, one hour: Brakka, then Oska as its own subject")
        oska = _ref(party["Oska"], "character")
        finish = {"seconds": HOUR, "hit_point_dice": "decline", "rest_activity": LIGHT}
        hp = _stored(self.s, sheet).state.hit_points
        # owner-route.md: spend Hit Point Dice (d10 + 2) only while below maximum.
        spend = hp.current < hp.maximum
        self.out(
            f"    Brakka: {hp.current}/{hp.maximum} HP; "
            + ("you spend Hit Point Dice" if spend else "nothing to spend")
        )
        self.must(
            "rest",
            story,
            {"rolls": [_rest("start", rest="short")]},
            "We rest by the ford.",
        )
        self.must(
            "rest-end",
            story,
            {
                "rolls": [
                    _rest(
                        "finish",
                        "rest-1.1",
                        **finish | {"hit_point_dice": "spend" if spend else "decline"},
                    )
                ]
            },
            "The hour passes.",
        )
        self.writer()
        healed = _stored(self.s, sheet).state.hit_points.current
        self.out(f"    Brakka: {healed}/{hp.maximum} HP after the rest (backend read)")
        if spend:
            self.check("Hit Point Dice healed Brakka", healed > hp.current)
        self.must(
            "oska-rest",
            story,
            {
                "rolls": [
                    _rest("start", rest="short") | {"actor": oska, "subject": oska}
                ]
            },
            "Oska rests too.",
        )
        # The GameMaster spends Oska's Hit Point Die (d12 + 2, backend die) only
        # while he is below maximum; a Short Rest returns one expended Rage.
        who = party["Oska"]
        hp, rages = _stored(self.s, who).state.hit_points, self._used(who, "rages")
        hurt = hp.current < hp.maximum
        self.out(f"    Oska: {hp.current}/{hp.maximum} HP, {rages} Rage spent")
        self.must(
            "oska-rest-end",
            story,
            {
                "rolls": [
                    _rest(
                        "finish",
                        "rest-1.1",
                        **finish | {"hit_point_dice": "spend" if hurt else "decline"},
                    )
                    | {"actor": oska, "subject": oska}
                ]
            },
            "Oska's hour passes.",
        )
        self.writer()
        now, back = self._hp_of(who), self._used(who, "rages")
        self.out(f"    Oska: {now}/{hp.maximum} HP, {back} Rage spent (backend read)")
        if hurt:
            self.check("Oska's Hit Point Die healed him", now > hp.current)
        if rages > 0:
            self.check("the Short Rest returned one Rage", back == rages - 1)
        self.check(
            "Brakka's Second Wind unspent (none used before SR1)",
            self._used(sheet, "second_wind") == 0,
        )

    def potion(self, story: str, sheet: str) -> bool:
        """owner-route.md E2: a Potion of Healing is found at the goblin camp
        (the GameMaster's ``item_grant``). Brakka drinks it in the fight, a
        Bonus Action on his own turn, once he is hurt (``EVENTS``)."""
        self.step("E2 loot. A Potion of Healing is found at the camp's edge")
        grant = {
            "check_label": "Gear received",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "item_grant",
            "item_grant": {
                "grant_key": "e2-camp-potion",
                "reason": "found in a goblin's pack at the camp's edge",
                "recipient": _ref(sheet, "character"),
                "items": [{"record_key": POTION}],
            },
        }
        refused = self.act(
            "potion-found", story, {"rolls": [grant]}, "I search the goblin's pack."
        )
        if refused is not None:
            self.block("E2 Potion found", refused)
            return False
        self.writer()
        held = any(i.record_key == POTION for i in self._items(sheet))
        self.check("Brakka holds the Potion (backend read)", held)
        return held

    def explore(self, story: str, party: dict[str, str]) -> None:
        self.step("X1. Brakka climbs the slick mill wall (your d20, DC 15)")
        climb = _check("Athletics check", "strength", "athletics")
        self.must("climb", story, {"rolls": [climb]}, "I climb the slick mill wall.")
        lines = self.writer()
        self.check(
            "Strength (Athletics) vs DC 15, +4 (Str 15, proficient)",
            any("Athletics" in x and "DC 15" in x and "rolled 16" in x for x in lines),
        )
        self.step("X1. The GameMaster has Wren pick the cellar lock (backend die)")
        wren = _ref(party["Wren"], "character")
        lock = _check("Pick the lock", "dexterity", "sleight_of_hand", actor=wren)
        said = "Wren picks the cellar lock."
        refused = self.act("lock", story, {"rolls": [lock]}, said, d20=(12,))
        if refused is not None:
            self.block("X1 Wren's lock check", refused)
            return
        lines = self.writer()
        self.check(
            "Wren's own check, backend d20 12 + Dex 3 + 2",
            any("Sleight of hand" in x and "rolled 17" in x for x in lines),
        )

    def long_rest(self, story: str, sheet: str, party: dict[str, str]) -> None:
        self.step("LR1. Long Rest, eight hours: Brakka, then Oska")
        oska = _ref(party["Oska"], "character")
        finish = {
            "seconds": 8 * HOUR,
            "rest_options": "decline",
            "rest_activity": SLEPT,
        }
        self.must(
            "long-rest",
            story,
            {"rolls": [_rest("start", rest="long")]},
            "We make camp for the night.",
        )
        self.must(
            "long-rest-end",
            story,
            {"rolls": [_rest("finish", "rest-2.1", **finish)]},
            "Dawn comes.",
        )
        self.writer()
        self.check(
            "Brakka gains Heroic Inspiration (Resourceful)",
            _stored(self.s, sheet).state.heroic_inspiration is True,
        )
        hp = _stored(self.s, sheet).state.hit_points
        self.check("Brakka's Hit Points restored", hp.current == hp.maximum)
        self.check(
            "Brakka's Second Wind use returned",
            self._used(sheet, "second_wind") == 0,
        )
        self.must(
            "oska-long-rest",
            story,
            {"rolls": [_rest("start", rest="long") | {"actor": oska, "subject": oska}]},
            "Oska sleeps by the fire.",
        )
        self.must(
            "oska-long-rest-end",
            story,
            {
                "rolls": [
                    _rest("finish", "rest-2.1", **finish)
                    | {"actor": oska, "subject": oska}
                ]
            },
            "Oska wakes.",
        )
        self.writer()

    def _advance(self, story: str, confirm: bool) -> Any:
        view = _sheet(self.s, story)
        body = {
            "expected_sheet_revision": view["sheet_revision"],
            "class_record_key": self.hero_class,
            "method": "fixed",
            "confirm": confirm,
        }
        return _post(self.s, story, "advance", body)

    def level_offer(self, story: str) -> None:
        if self.waiting is not None:
            self.block("Q1 level offer refused at 299", f"needs {self.waiting}")
            return
        self.step(f"Q1. {self.hero_name} has 299 XP: the level offer is refused")
        view = _sheet(self.s, story)
        self.check("no level offered", view["advancement_available"] is False)
        refused = self._advance(story, False)
        detail = refused.json().get("detail")
        self.out(f"    Level up: {refused.status_code} {detail}")
        self.check(
            "refused naming 300 and 299",
            refused.status_code == 422
            and "300" in str(detail)
            and "299" in str(detail),
        )

    def level_two(self, story: str, sheet: str, party: dict[str, str]) -> None:
        if self.waiting is not None:
            self.block("A2F, A2R, A2B (level 2)", f"needs {self.waiting}")
            return
        self.step("A2F. Brakka reaches level 2 (fixed Hit Points)")
        hp = _stored(self.s, sheet).state.hit_points.current
        self.check("level up offered", _sheet(self.s, story)["advancement_available"])
        # The preview (confirm false), in every mode: offered, and it changes
        # nothing. In the browser the app shows its own preview first.
        at = _sheet(self.s, story)["sheet_revision"]
        kept = _stored(self.s, sheet).state.model_dump(mode="json")
        preview = self._advance(story, False)
        self.out(f"    Preview: {preview.status_code} {preview.text[:300]}")
        gain = preview.json().get("level_gain") if preview.status_code == 200 else None
        self.check(
            "a preview is offered: Fighter 2, maximum 12 -> 20, nothing rolled",
            bool(gain)
            and (gain["class_level"], gain["maximum_from"], gain["maximum_to"])
            == (2, 12, 20)
            and gain["roll"] is None,
        )
        self.check(
            "the preview changes nothing (backend read)",
            _sheet(self.s, story)["sheet_revision"] == at
            and _stored(self.s, sheet).state.model_dump(mode="json") == kept,
        )
        if self.here("level-up", "Level up, choose fixed Hit Points, Confirm level"):
            gained = self._advance(story, True)
            if gained.status_code != 200:
                self.stop("A2F", f"{gained.status_code} {gained.text}")
        self.reads(story)
        after = _stored(self.s, sheet).state.hit_points
        self.check("maximum 12 -> 20", after.maximum == 20)
        self.check("current HP unchanged", after.current == hp)
        for name, cls, method, face, maximum in (
            ("Wren", "classes.rogue", "rolled", 1, 13),
            ("Oska", "classes.barbarian", "fixed", 2, 23),
        ):
            self.step(f"A2. The GameMaster levels {name} ({method} Hit Points)")
            who = party[name]
            hp = _stored(self.s, who).state.hit_points.current
            self.dice.other = face  # the backend die, when rolled
            advance = {
                "subject": _ref(who, "character"),
                "class_record_key": cls,
                "hit_points": method,
                "reason": f"{name} has 315 Experience Points",
            }
            refused = self.act(
                f"advance-{name.lower()}",
                story,
                {"rolls": [], "companion_advance": advance},
                f"{name} has grown stronger.",
            )
            self.dice.other = 2
            if refused is not None:
                self.block(f"A2 {name}", refused)
                continue
            self.writer()
            after = _stored(self.s, who).state.hit_points
            self.out(f"    {name}: maximum {after.maximum} (backend read)")
            self.check(f"{name}: maximum {maximum}", after.maximum == maximum)
            self.check(f"{name}: current HP unchanged", after.current == hp)

    def snapshot(self, story: str, sheet: str, party: dict[str, str]) -> dict[str, Any]:
        return {
            "visible": self.s.visible(story),
            "sheet": _sheet(self.s, story),
            "stored": {
                n: _stored(self.s, x).state.model_dump(mode="json")
                for n, x in {self.hero_name: sheet, **party}.items()
            },
            "turns": self._turns(story),
        }

    def reload(
        self, story: str, sheet: str, party: dict[str, str], kept: dict[str, Any]
    ) -> None:
        self.step("RS1. Restart the server over the same store; reload; continue")
        self.out("    The server restarted. Reload the browser and open the story.")
        if self.browser:
            self.ask(
                "browser-reload", f'Reload the app and open "{TITLE}"; press Enter', ""
            )
        self.reads(story)
        now = self.snapshot(story, sheet, party)
        self.check("same sidebar", now["visible"] == kept["visible"])
        self.check("same hero sheet", now["sheet"] == kept["sheet"])
        for name in kept["stored"]:
            self.check(
                f"{name}'s stored sheet unchanged",
                now["stored"][name] == kept["stored"][name],
            )
        self.check("same transcript", now["turns"] == kept["turns"])
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        self.check(
            "both companions still bound",
            {v.label: str(k) for k, v in found.items()} == party,
        )
        climb = _check("Athletics check", "strength", "athletics")
        self.must(
            "climb-again", story, {"rolls": [climb]}, "After the reload, I climb on."
        )
        lines = self.writer()
        self.check(
            "play continues: the same climb, the same +4",
            any("Athletics" in x and "rolled 16" in x for x in lines),
        )
        self.check(
            "Heroic Inspiration offered, kept and still held",
            _stored(self.s, sheet).state.heroic_inspiration is True,
        )

    # -- the extended route: levels 3-5 (owner-route.md E6-E22, RS2) --------

    def _level(self, who: str) -> int:
        return len(_stored(self.s, who).state.level_history or ())

    def _aim(self, standing: list[str], swings: int, bound: int) -> list[str]:
        """Targets for *swings* attacks in one Turn, in *standing*'s order:
        the next attack moves on once the ones before could have felled the
        foe (*bound* damage each), and none is aimed past the last foe."""
        left = {f: self._hp(f) for f in standing}
        aimed: list[str] = []
        for _ in range(swings):
            alive = [f for f in standing if left[f] > 0]
            if not alive:
                break
            aimed.append(alive[0])
            left[alive[0]] -= bound
        return aimed

    def to_level_five(self, story: str, sheet: str, party: dict[str, str]) -> bool:
        """owner-route.md after RS1: every encounter settled through the
        delivered path, a Long Rest each night, levels 3 and 4 for all three,
        then E22's 6,728 XP and the hero's level 5 die request. True when
        that request is stored for the player to answer after a restart."""
        members = {self.hero_name: sheet, **party}
        # TEST-ONLY: a hosted top-up on the temp store for the long route's
        # several hundred Turns (as C1's seed; exhaustion stops play).
        self.s._events(  # noqa: SLF001
            (
                EntitlementEventType.SUBSCRIPTION_CREDIT_GRANT,
                SubscriptionCreditGrantPayload(hosted_credit_delta=Decimal(10**7)),
            )
        )

        pending = False
        for step in SCHEDULE[self.resume_at :]:
            if step.startswith("LR"):
                self.night(story, step, members)
            elif step.startswith("E"):
                self.encounter(story, sheet, party, step, *FIGHTS[step])
            else:  # A3, A4, A5
                pending = self.level_up(story, sheet, party, int(step[1:]))
        return pending

    def level_five(
        self, story: str, sheet: str, party: dict[str, str], pending: bool
    ) -> None:
        """After RS-DIE: the hero's stored level-5 request answered with the
        player's face, the companions' level 5, LR11, then E23 with the
        level-5 features."""
        if pending:
            self.hero_die(story, sheet, 5)
        for name in self.companion_names:
            self.companion_level(story, party[name], name, 5)
        self.night(story, "LR11", {self.hero_name: sheet, **party})
        self.encounter(story, sheet, party, "E23", *FIGHTS["E23"])
        for kind in self.level_five_kinds:
            if kind not in self.shown:
                self.block(f"E23 {kind}", "no turn with two attacks came")

    def night(self, story: str, label: str, members: dict[str, str]) -> None:
        """Each member's Long Rest as its own subject, eight hours, six
        asleep. A later one starts 16 hours (the route's nights, 21:00) after
        the member's last Long Rest ended, the GameMaster attesting that time
        naming it (the rest the member's sheet records)."""
        self.step(f"{label}. Long Rest, eight hours, each member its own subject")
        if self.waiting is not None:
            self.block(label, f"needs {self.waiting}")
            return
        for name, who in members.items():
            anchors = _stored(self.s, who).state.rest_anchors
            begun = anchors.begun if anchors else 0
            last = anchors.last_long_rest_marker if anchors else None
            ref = _ref(who, "character")
            me = {} if name == self.hero_name else {"actor": ref, "subject": ref}
            start = _rest("start", rest="long") | me
            if last is not None:
                start["attestation"] = {
                    "instance_id": last,
                    "elapsed_seconds": 16 * HOUR,
                }
            tag = f"{label.lower()}-{name.lower()}"
            self.must(tag, story, {"rolls": [start]}, f"{name} beds down.")
            finish = _rest(
                "finish",
                f"rest-{begun + 1}.1",
                seconds=8 * HOUR,
                rest_options="decline",
                rest_activity=SLEPT,
            )
            self.must(f"{tag}-end", story, {"rolls": [finish | me]}, f"{name} wakes.")
            self.writer()
            hp = _stored(self.s, who).state.hit_points
            self.check(f"{name}'s Hit Points restored", hp.current == hp.maximum)
            if who == self._endured:
                self._endured = ""
                self.check(
                    "the Long Rest restores Relentless Endurance's use",
                    self._used(who, "relentless_endurance") == 0,
                )

    def _plan(self, name: str, level: int) -> dict[str, Any]:
        """The builds' vector for *name* at *level*: its picks and numbers."""
        plan: dict[str, Any] = self.vector(self.cast_ids[name])["levels"][level - 1]
        assert plan["level"] == level, plan
        return plan

    def level_up(
        self, story: str, sheet: str, party: dict[str, str], level: int
    ) -> bool:
        """Level *level* for the hero (the player's advance) and, in
        delivered Turns, each companion (the GameMaster's). True when the
        hero's level waits on the player's own die (a stored request)."""
        if self.waiting is not None:
            self.block(f"A{level}F, A{level}R, A{level}B", f"needs {self.waiting}")
            return False
        pending = self.hero_level(story, sheet, level)
        if level < 5:  # level 5's companions follow the restart (level_five)
            for name in self.companion_names:
                self.companion_level(story, party[name], name, level)
        return pending

    def _one_of(self, key: str, what: str, options: list[str], want: list[str]) -> str:
        """The player's pick of one of *options* (record keys); the default
        is the build's (*want*)."""
        labels = {str(i): o for i, o in enumerate(options, 1)}
        [best] = prefer(options, want, 1)
        default = next(i for i, o in labels.items() if o == best)
        pick = self.choose(
            key,
            f"{what}: " + "; ".join(f"[{i}] {o}" for i, o in labels.items()),
            default,
            "|".join(labels),
        )
        return labels[pick]

    def hero_level(self, story: str, sheet: str, level: int) -> bool:
        """The player's level *level* for Brakka on the sheet: preview, then
        confirm with the level's choices (subclass, a further mastery kind),
        then any feat the level opens, made on the sheet. Under
        ``player_rolls`` a rolled gain stores the die request first (True)."""
        hero, tag = self.hero_name, self.cast_ids[self.hero_name]
        plan = self._plan(hero, level)
        self.step(f"A{level}{tag}. {hero} reaches level {level} (the player's choices)")
        view = _sheet(self.s, story)
        self.check(f"level {level} offered", bool(view["advancement_available"]))
        offers = [o for o in view["offers"] if o["class_record_key"] == self.hero_class]
        if not offers or offers[0]["refusal"] is not None:
            self.stop(f"A{level}{tag}", str(offers and offers[0]["refusal"]))
            return False
        [offer] = offers
        want = [
            plan.get("subclass") or "",
            *plan.get("add_masteries", ()),
        ]
        body: dict[str, Any] = {
            "expected_sheet_revision": view["sheet_revision"],
            "class_record_key": self.hero_class,
            "method": plan["hp"]["method"],
        }
        if offer["subclass_options"]:
            body["subclass"] = self._one_of(
                f"a{level}-subclass",
                f"{hero}'s subclass",
                list(offer["subclass_options"]),
                want,
            )
        choose: list[str] = []
        for n, choice in enumerate(offer["gain_choices"]):
            keys = {o["key"]: o["label"] for o in choice["options"]}
            for _ in range(choice["remaining"]):
                left = [k for k in keys if k not in choose]
                choose.append(
                    self._one_of(
                        f"a{level}-choice-{n}",
                        f"{choice['source']} ({choice['kind']})",
                        left,
                        want,
                    )
                )
        body["choose"] = choose
        method = self.choose(
            f"a{level}-method",
            "Hit Points: [fixed] or [rolled] (your own die)?",
            plan["hp"]["method"],
            "fixed|rolled",
        )
        body["method"] = method
        hp, at = self._hp_of(sheet), view["sheet_revision"]
        kept = _stored(self.s, sheet).state.model_dump(mode="json")
        preview = _post(self.s, story, "advance", {**body, "confirm": False})
        self.out(f"    Preview: {preview.status_code} {preview.text[:400]}")
        label = self.hero_class.rsplit(".", 1)[-1].title()
        self.check(
            f"a {label} {level} preview is offered and changes nothing (backend read)",
            preview.status_code == 200
            and _sheet(self.s, story)["sheet_revision"] == at
            and _stored(self.s, sheet).state.model_dump(mode="json") == kept,
        )
        if self.here(
            f"level-{level}",
            f"Level up: {body.get('subclass') or ''} {choose}, {method}",
        ):
            gained = _post(self.s, story, "advance", {**body, "confirm": True})
            if gained.status_code != 200:
                self.stop(f"A{level}{tag}", f"{gained.status_code} {gained.text}")
                return False
            self._gain = gained.json().get("level_gain")
        if method == "rolled":
            request = _sheet(self.s, story)["die_request"]
            self.out(f"    Stored die request (the sheet's view): {request}")
            self.check(
                f"level {level} waits on the player's die, nothing gained yet",
                request is not None and self._level(sheet) == level - 1,
            )
            return request is not None
        self.gained(story, sheet, level, hp)
        return False

    def hero_die(self, story: str, sheet: str, level: int) -> None:
        """After the restart: the player's face against the one stored
        request; the level, with the choices stored with the request."""
        hero, tag = self.hero_name, self.cast_ids[self.hero_name]
        plan = self._plan(hero, level)
        self.step(f"A{level}{tag}. After the restart, {hero}'s stored die is answered")
        view = _sheet(self.s, story)
        request = view["die_request"]
        self.check("the die request survived the restart", request is not None)
        if request is None:
            self.stop(f"A{level}{tag} die", "no stored request after the restart")
            return
        face = self.choose(
            f"a{level}-die",
            f"Your {request.get('die') or 'd10'}: the face rolled",
            str(plan["hp"]["roll"]),
            "10|[1-9]",
        )
        hp = self._hp_of(sheet)
        if self.here(f"level-{level}-die", f"enter {face} in the level panel"):
            gained = _post(
                self.s,
                story,
                "advance",
                {
                    "expected_sheet_revision": view["sheet_revision"],
                    "class_record_key": self.hero_class,
                    "method": "rolled",
                    "confirm": True,
                    "roll": int(face),
                },
            )
            if gained.status_code != 200:
                self.stop(f"A{level}{tag} die", f"{gained.status_code} {gained.text}")
                return
            self._gain = gained.json().get("level_gain")
            self.check(
                f"the level used the player's {face} (the gain's record)",
                (self._gain or {}).get("roll") == int(face),
            )
        self.gained(story, sheet, level, hp)

    def gained(self, story: str, sheet: str, level: int, hp: int) -> None:
        """What the hero's level *level* left: the builds' numbers, then any
        feat it opens, made on the sheet (backend reads)."""
        hero = self.hero_name
        plan = self._plan(hero, level)
        self.reads(story)
        after = _stored(self.s, sheet).state
        self.check(f"{hero} is level {level}", self._level(sheet) == level)
        self.check("current HP unchanged", after.hit_points.current == hp)
        self.out(f"    {hero}'s level {level} brings: {level_features(after)}")
        self._gain = None
        if plan.get("feat"):
            self.hero_feat(story, sheet, plan)
            after = _stored(self.s, sheet).state
        expect = plan["expect"]
        self.out(f"    {hero}: maximum {after.hit_points.maximum} (backend read)")
        self.check(
            f"{hero}: maximum {expect['hp_max']} (the build's)",
            after.hit_points.maximum == expect["hp_max"],
        )
        if plan.get("subclass"):
            self.check(
                f"{hero} is a {plan['subclass'].rsplit('.', 1)[-1].title()}",
                (after.classes or ())[0].subclass_record_key == plan["subclass"],
            )

    def hero_feat(self, story: str, sheet: str, plan: dict[str, Any]) -> None:
        """Level 4's feat on the sheet (the sheet's repair, as in the app):
        the player's feat, then each choice it opens (its increase)."""
        feat = plan["feat"]
        want = [feat["key"], *(feat.get("increases") or {})]
        for n in range(4):
            view = _sheet(self.s, story)
            open_ = [
                c
                for c in view["grant_choices"]
                if "feat" in c["kind"] or "ability score" in c["kind"]
            ]
            if not open_:
                break
            choice = open_[0]
            labels = {o["label"]: o["key"] for o in choice["options"]}
            [best] = prefer(list(labels.values()), want, 1)
            label = self._one_of(
                f"a4-feat-{n}",
                f"On the sheet, {choice['source']} ({choice['kind']})",
                list(labels),
                [next(k for k, v in labels.items() if v == best)],
            )
            repair = {
                "expected_sheet_revision": view["sheet_revision"],
                "choose": [labels[label]],
            }
            if self.here(f"a4-feat-{n}", f"on the sheet, pick {label}, Confirm repair"):
                preview = _post(self.s, story, "repair", {**repair, "confirm": False})
                self.out(f"    Preview: {preview.status_code} {preview.text[:300]}")
                fixed = _post(self.s, story, "repair", {**repair, "confirm": True})
                if fixed.status_code != 200:
                    self.stop("A4F feat", f"{fixed.status_code} {fixed.text}")
                    return
        view = _sheet(self.s, story)
        self.check(
            "level 4's feat made: no feat or increase left open, no problems",
            not [
                c
                for c in view["grant_choices"]
                if "feat" in c["kind"] or "ability score" in c["kind"]
            ]
            and view["problems"] == [],
        )
        feats = [f.feat_record_key for f in _stored(self.s, sheet).state.feats or ()]
        self.check(f"{self.hero_name} took {feat['key']}", feat["key"] in feats)

    def companion_level(self, story: str, who: str, name: str, level: int) -> None:
        """The GameMaster's ``companion_advance`` for *name*: its fields read
        from the ``next_level`` offer in its own request (the scene), picked
        as the builds' vector; a backend die where the vector rolls."""
        plan = self._plan(name, level)
        cls = self.vector(self.cast_ids[name])["class_key"]
        self.step(
            f"A{level}{self.cast_ids[name]}. The GameMaster levels {name} to {level}"
        )
        hp = self._hp_of(who)

        def propose(texts: list[str]) -> dict[str, Any]:
            offer = next_level(texts, cls)
            fields = gm_level_fields(offer, plan)
            self.out(f"    The GameMaster's scene offers: {json.dumps(offer)[:600]}")
            self.out(f"    The GameMaster picks: {fields}")
            return {
                "rolls": [],
                "companion_advance": {
                    "subject": _ref(who, "character"),
                    "class_record_key": cls,
                    "hit_points": plan["hp"]["method"],
                    "reason": f"{name} has {self._xp(who)} Experience Points",
                    **fields,
                },
            }

        self.dice.other = int(plan["hp"].get("roll") or 2)  # the backend die
        try:
            refused = self.act(
                f"advance-{name.lower()}-{level}",
                story,
                propose,
                f"{name} has grown stronger.",
            )
        except ValueError as exc:  # nothing offered in the scene
            refused = str(exc)
        finally:
            self.dice.other = 2
        if refused is not None:
            self.block(f"A{level} {name}", refused)
            return
        self.writer()
        after = _stored(self.s, who).state
        self.out(f"    {name}'s level {level} brings: {level_features(after)}")
        expect = plan["expect"]
        self.out(f"    {name}: maximum {after.hit_points.maximum} (backend read)")
        self.check(f"{name} is level {level}", self._level(who) == level)
        self.check(
            f"{name}: maximum {expect['hp_max']} (the build's)",
            after.hit_points.maximum == expect["hp_max"],
        )
        self.check(f"{name}: current HP unchanged", after.hit_points.current == hp)
        if plan.get("subclass"):
            self.check(
                f"{name} takes {plan['subclass'].rsplit('.', 1)[-1]}",
                (after.classes or ())[0].subclass_record_key == plan["subclass"],
            )
        if plan.get("primal_knowledge"):
            skill = plan["primal_knowledge"]
            self.check(
                f"{name}'s Primal Knowledge: {skill} (the build's)",
                any(
                    g.skill.value == skill
                    and g.source.record_key == "classes.barbarian.primal_knowledge"
                    for g in after.skill_proficiencies or ()
                ),
            )

    def reload_at_five(
        self, story: str, sheet: str, party: dict[str, str], kept: dict[str, Any]
    ) -> None:
        """RS2: the level-5 party after a restart, then play continues."""
        self.step("RS2. Restart at level 5 over the same store; reload; continue")
        if self.browser:
            self.ask(
                "browser-reload-5",
                f'Reload the app and open "{TITLE}"; press Enter',
                "",
            )
        self.reads(story)
        now = self.snapshot(story, sheet, party)
        self.check("same sidebar at level 5", now["visible"] == kept["visible"])
        self.check("same hero sheet at level 5", now["sheet"] == kept["sheet"])
        for name in kept["stored"]:
            self.check(
                f"{name}'s level-5 sheet unchanged",
                now["stored"][name] == kept["stored"][name],
            )
        members = {self.hero_name: sheet, **party}
        for name, who in members.items():
            self.check(f"{name} is level 5 after the restart", self._level(who) == 5)
        total = FIGHTS["E23"][2]
        if self.waiting is None:
            self.check(
                f"each member has {total} XP after the restart",
                {self._xp(w) for w in members.values()} == {total},
            )
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        self.check(
            "both companions still bound at level 5",
            {v.label: str(k) for k, v in found.items()} == party,
        )
        climb = _check("Athletics check", "strength", "athletics")
        self.must("climb-at-5", story, {"rolls": [climb]}, "I climb the keep's wall.")
        lines = self.writer()
        self.check(
            "play continues at level 5: the climb is delivered",
            any("Athletics" in x for x in lines),
        )


def run(
    store: Path,
    ask: Ask,
    out: Out,
    work: Path,
    port: int | None = None,
    *,
    follows_hints: bool = False,
    extended: bool = False,
    route: type[Route] = Route,
) -> Route:
    """Play the M2 route on a copy of the published *store* in the empty
    directory *work* (the caller disposes of it). Everything else this
    changes (environment, dice, keyring, provider transport) is restored on
    return. *follows_hints* is for ``e2e_server.py`` only: the browser is a
    spec entering every suggested default, which the runner verifies.
    *extended* plays on from RS1 to level 5 (``Route.to_level_five``).
    *route* is the story played (``m2_alt_play.Vale``: the alternate party)."""
    db = work / "store.db"
    shutil.copyfile(store, db)
    mp = pytest.MonkeyPatch()
    previous = keyring.get_keyring()
    game = route(db, port or _free_port(), ask, out)
    game.follows_hints = follows_hints
    game.extended = extended
    try:
        for name in (
            "AFTERWORLDS_FAKE_PROVIDER",
            "AFTERWORLDS_CI",
            "OPENROUTER_API_KEY",
        ):
            mp.delenv(name, raising=False)
        mp.setenv("ANTHROPIC_API_KEY", SYNTHETIC_HOSTED_KEY)
        mp.setenv("AFTERWORLDS_RETRIEVAL_PERSIST_DIRECTORY", str(work / "chroma"))
        install_memory_keyring()
        if not isinstance(keyring.get_keyring(), MemoryKeyring):
            raise RuntimeError("refusing to serve: the in-memory keyring is not active")
        game.provider.install()
        game.thrown = scripted_dice(mp, game.dice.faces)
        game.run()
    finally:
        game.provider.uninstall()
        keyring.set_keyring(previous)
        mp.undo()
    passed = sum(1 for _, ok in game.results if ok)
    failed = [label for label, ok in game.results if ok is False]
    unchecked = sum(1 for _, ok in game.results if ok is None)
    out("")
    out(f"Selected release: projection {CERTIFIED_RELEASE[2]}")
    out(f"Checks: {passed} passed, {len(failed)} failed, {unchecked} not checked.")
    for label in failed:
        out(f"  FAILED: {label}")
    out(f"Blocked steps: {len(game.blocked)}")
    for step, why in game.blocked:
        out(f"  BLOCKED: {step}: {why}")
    if game.failed():
        out("ROUTE NOT COMPLETE. This run is not M2 acceptance.")
    return game
