"""CRD Issue 15d (#231) milestone 1: Initiative for every one of the 336
creature profiles, checked against the pinned SRD 5.2.1 text rather than the
fact the engine reads.

Each profile's expected Initiative is parsed from its own stat block in the
pinned markdown (``**Initiative** +7 (17)``, at the inventory row's anchor),
then compared with the selected C27 fact and with what the production adapter
rolls when that creature enters an encounter beside the Sojourner's wizard, at
Initiative and on joining at the start of a round. Each profile is its own
parametrized node, so the inventory links one node per row and a missing
member is visible.

This is adapter-level membership and parameter evidence (AC6's "generated
membership and parameter checks"). Delivered-Turn witnesses of the same shapes
live elsewhere: ``test_combat_entry_correction_on_published_release.py`` and
``test_sunlight_at_entry_on_published_release.py``. The four stat blocks that
print no Initiative entry are created only by spells that have no cast route
yet, so here their evidence is the source itself. Their refusals and their
creator-count placement are proved at the seam in ``test_printed_initiative.py``.

The omission control scans every profile's block for prose that could change
its own Initiative roll, independently of any runtime list. Each hit must have
a reviewed disposition (``REVIEWED``). The Invisible Stalker "has the Invisible
condition" (``monsters-A-Z.md``:10103), and an Invisible creature has
Advantage on Initiative (``rules-glossary.md``:992; its printed score of 22 is
10 + 7 + 5). Combat entry reads that typed trait (``encounters._with_standing``),
so a narrated or stored Stalker rolls two d20s keeping the higher at both
doors; a control removes the reading and sees the Stalker reported.
"""

from __future__ import annotations

import dataclasses
import json
import re
from functools import cache
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    CreatureAbilityScoreFact,
    CreatureInitiativeFact,
    RecordKind,
)
from afterworlds.ingestion.source import community_compare as cc
from afterworlds.models.rpg import NewCombatant
from afterworlds.pipeline.rpg import encounters
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE, AdjudicationRefusal
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.srd_inventory import INVENTORY_PATH, REPO_ROOT
from tests.pipeline.rpg.test_bounded_checks import _condition
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _ref,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_sunlight_at_entry import TYPED as SUNLIGHT_ENTRY
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import real_index

SOURCE = REPO_ROOT / cc.PIN_DIR
#: ``**AC** 13 **Initiative** +1 (11)``; the source prints U+2212 for minus.
PRINTED = re.compile(r"\*\*Initiative\*\* ([+\-−])(\d+) \((\d+)\)")
HEADING = re.compile(r"^(#+) ")

STALKER = "monsters.invisible_stalker.invisible_stalker"
#: The glossary rule an Invisible creature's Initiative Advantage names.
INVISIBLE_SURPRISE = "glossary.invisible/surprise"
#: Printed by a magic item's card, with "HP Half the HP maximum of its
#: summoner": it enters as a continuing creature, never as a newcomer.
AVATAR = "magic_items.mysterious_deck.avatar_of_death"
#: Each unprinted stat block, its creating spell's line and the turn it states.
UNPRINTED = {
    "spells.animate_objects.animated_object": (406, "shares your Initiative count"),
    "spells.find_steed.otherworldly_steed": (2315, "shares your Initiative count"),
    "spells.giant_insect.giant_insect": (2750, "shares your Initiative count"),
    "spells.summon_dragon.draconic_spirit": (5275, "shares your Initiative count"),
}
SUNLIGHT = frozenset(SUNLIGHT_ENTRY)


@cache
def _profiles() -> dict[str, dict[str, Any]]:
    rows = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))["rows"]
    return {
        r["id"]: r for r in rows if r["kind"] == "creature" and r["component"] is None
    }


@cache
def _file(name: str) -> tuple[str, ...]:
    return tuple((SOURCE / name).read_text(encoding="utf-8").splitlines())


def block(anchor: str) -> tuple[str, int, tuple[str, ...]]:
    """The stat block at *anchor* (``file:line``): its heading line through
    the line before the next heading at the same or a higher level."""
    name, at = anchor.split(":")
    text, start = _file(name), int(at)
    heading = HEADING.match(text[start - 1])
    assert heading, f"{anchor} is not a heading"
    end = start
    while end < len(text):
        nxt = HEADING.match(text[end])
        if nxt and len(nxt.group(1)) <= len(heading.group(1)):
            break
        end += 1
    return name, start, text[start - 1 : end]


def printed_in(lines: tuple[str, ...]) -> tuple[int, int] | None:
    """The (modifier, score) a block prints, or ``None``; never two."""
    found = [m for m in map(PRINTED.search, lines) if m]
    assert len(found) <= 1, f"{len(found)} Initiative entries in one block"
    if not found:
        return None
    sign, digits, score = found[0].groups()
    return (int(digits) if sign == "+" else -int(digits)), int(score)


def _source_printed(key: str) -> tuple[int, int] | None:
    return printed_in(block(_profiles()[key]["anchor"]["source"])[2])


def _fact(key: str) -> CreatureInitiativeFact:
    (fact,) = (
        f for f in facts_of(real_index(), key) if isinstance(f, CreatureInitiativeFact)
    )
    return fact


def _classes() -> dict[str, frozenset[str]]:
    """Every profile by what the source prints and its block's own text."""
    unprinted = {k for k in _profiles() if _source_printed(k) is None}
    rest = set(_profiles()) - unprinted - SUNLIGHT - {STALKER}
    return {
        "ordinary": frozenset(rest),
        "sunlight": SUNLIGHT,
        "always_invisible": frozenset({STALKER}),
        "unprinted": frozenset(unprinted),
    }


ORDINARY = sorted(_classes()["ordinary"])


def partition_problems(
    classes: dict[str, frozenset[str]], profiles: set[str]
) -> list[str]:
    """Every profile in exactly one class, and no class member that is not a
    profile."""
    problems = []
    seen: dict[str, str] = {}
    for name, members in classes.items():
        for key in members:
            if key in seen:
                problems.append(f"{key} is in {seen[key]} and {name}")
            seen[key] = name
    problems += [f"{k} is in no class" for k in sorted(profiles - seen.keys())]
    problems += [f"{k} is not a profile" for k in sorted(seen.keys() - profiles)]
    return problems


def _entry(
    operation: str, wizard: Any, key: str, sunlight: str | None = None
) -> tuple[Any, Any]:
    """*key* entering beside the wizard as production makes it: a newcomer
    read from its stat block, or (the Avatar) a continuing creature."""
    if key == AVATAR:
        creature, newcomers = _creature(AVATAR), []
    else:
        new = NewCombatant.model_validate(
            {
                "subject": {"kind": "creature", "subject_id": str(uuid4())},
                "name": key,
                "template": key,
            }
        )
        creature = encounters.newcomer(uuid4(), new, wizard)
        newcomers = [new.model_dump(mode="json")]
    proposal = (
        _start([wizard, creature])
        if operation == "start_encounter"
        else _join([creature], [wizard, creature])
    )
    assert proposal.encounter is not None
    calls = (
        []
        if sunlight is None
        else [{"subjects": [_ref(creature)], "exposure": sunlight, "basis": "noon"}]
    )
    selection = {
        **proposal.encounter.model_dump(mode="json"),
        "newcomers": newcomers,
        "sunlight": calls,
    }
    return creature, proposal.model_copy(
        update={"encounter": type(proposal.encounter).model_validate(selection)}
    )


def entry_discrepancy(
    key: str,
    operation: str,
    modifier: int,
    *,
    sunlight: str | None = None,
    creature: Any = None,
) -> object | None:
    """``None`` if *key* entering by *operation* rolls one d20 (two, keeping
    the lower, in sunlight; two, keeping the higher, for the always-Invisible
    Stalker) plus exactly *modifier*; otherwise what it did."""
    wizard = _attacker()
    joining = operation == "join_encounter"
    face = 13 if joining else 7
    dice = _dice(*([face] if joining else [12, face]))
    try:
        if creature is None:
            creature, proposal = _entry(operation, wizard, key, sunlight)
        else:
            proposal = (
                _start([wizard, creature])
                if not joining
                else _join([creature], [wizard, creature])
            )
        record = D20RulesSystemAdapter().resolve_roll(
            proposal,
            wizard,
            None,
            dice,
            False,
            _subjects(creature),
            _fight((wizard, 30)) if joining else None,
        )
    except AdjudicationRefusal as refusal:
        return f"refused: {refusal.detail}"
    event = record.encounter_event
    assert event is not None
    totals = {str(p.subject.subject_id): p.total for p in event.order}
    mine = [r for r in json.loads(record.modifiers_json)["rolls"] if r["templates"]]
    got = (
        dice.calls[-1],
        totals[str(creature.subject_id)],
        [r["modifier"] for r in mine],
        [r["breakdown"] for r in mine],
        [r["advantage_sources"] for r in mine],
    )
    invisible = key == STALKER
    want_die = (
        "2d20kh1" if invisible else "2d20kl1" if sunlight == "sunlight" else "1d20"
    )
    want = (
        want_die,
        face + modifier,
        [modifier],
        [{"initiative_modifier": modifier}],
        [[INVISIBLE_SURPRISE] if invisible else []],
    )
    return None if got == want else got


# ---------------------------------------------------------------------------
# Binding and membership
# ---------------------------------------------------------------------------


def test_the_evidence_runs_on_the_selected_c26() -> None:
    """The selected release is now C31 (``89a0913e-…``, schema 43). The node
    ID keeps its C26 name because the inventory links it; no successor since
    C26 changed an Initiative fact (C27 Reactions, C28 martial/species/gear,
    C29 Senses, C30 schema only, C31 shared space)."""
    header = json.loads(INVENTORY_PATH.read_text(encoding="utf-8"))["header"]
    projection = str(real_index().binding.mechanical_projection_uuid)
    assert projection == str(CERTIFIED_RELEASE[2]) == header["projection_uuid"]
    assert projection == "89a0913e-2c1d-5c0c-a9ad-f3fdb9884120"
    assert header["oracle_file"].endswith("-c31.json")


def test_every_profile_is_classified_once_from_its_source_block() -> None:
    """The 336 rows, the binding's creature records and the classes agree.
    The source's own count of printed Initiative entries (332, over every
    pinned file) equals the number of blocks that print one, so no entry is
    read twice or belongs to no profile."""
    index = real_index()
    creatures = {k for k in index.records if index.kind(k) is RecordKind.CREATURE}
    profiles = set(_profiles())
    assert profiles == creatures and len(profiles) == 336
    classes = _classes()
    assert partition_problems(classes, profiles) == []
    assert classes["unprinted"] == set(UNPRINTED)
    assert {k: len(v) for k, v in classes.items()} == {
        "ordinary": 323,
        "sunlight": 8,
        "always_invisible": 1,
        "unprinted": 4,
    }
    in_source = sum(
        1
        for path in SOURCE.glob("*.md")
        for line in _file(path.name)
        if PRINTED.search(line)
    )
    assert in_source == 332
    reading = {k: r["initiative"] for k, r in _profiles().items()}
    assert {k for k, v in reading.items() if v == "unprinted"} == classes["unprinted"]
    assert {k for k, v in reading.items() if v == "sunlight"} == SUNLIGHT
    assert {k for k, v in reading.items() if v == "admitted"} == (
        classes["ordinary"] | {STALKER}
    )


@pytest.mark.parametrize("key", sorted(_profiles()))
def test_the_source_and_the_binding_print_the_same_initiative(key: str) -> None:
    """Each block's printed pair is C27's fact, and the heading is the
    profile's own."""
    name, start, lines = block(_profiles()[key]["anchor"]["source"])
    title = _profiles()[key]["anchor"]["heading"].split(" > ")[-1]
    assert lines[0].lstrip("#").strip() == title
    printed = printed_in(lines)
    fact = _fact(key)
    assert (fact.modifier, fact.score) == (printed or (None, None))
    assert any("**AC**" in line for line in lines), f"{name}:{start} is no stat block"


# ---------------------------------------------------------------------------
# Ordinary, sunlight, Invisible and unprinted profiles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("key", ORDINARY)
def test_an_ordinary_profile_rolls_its_source_printed_modifier_at_both_doors(
    key: str,
) -> None:
    printed = _source_printed(key)
    assert printed is not None
    for operation in ("start_encounter", "join_encounter"):
        assert entry_discrepancy(key, operation, printed[0]) is None, operation


@pytest.mark.parametrize("key", sorted(SUNLIGHT))
def test_a_sunlight_profile_rolls_its_printed_modifier_by_the_gamemasters_call(
    key: str,
) -> None:
    """In the shade one d20; in sunlight two, keeping the lower, naming the
    stat block's own sunlight trait. Its block prints that trait."""
    printed = _source_printed(key)
    assert printed is not None
    _, _, lines = block(_profiles()[key]["anchor"]["source"])
    assert any("in sunlight" in line for line in lines)
    for operation in ("start_encounter", "join_encounter"):
        for exposure in ("none", "sunlight"):
            got = entry_discrepancy(key, operation, printed[0], sunlight=exposure)
            assert got is None, (operation, exposure, got)


def _recorded_invisible(creature: Any) -> Any:
    state = creature.stored.state.model_copy(
        update={"conditions": (_condition(ConditionKind.INVISIBLE),)}
    )
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


@pytest.mark.parametrize("form", ["narrated", "stored", "recorded"])
@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_the_invisible_stalker_rolls_with_advantage_at_both_doors(
    operation: str, form: str
) -> None:
    """Its trait says "The stalker has the Invisible condition", so its
    Initiative has Advantage (``rules-glossary.md``:992) whether it is a
    narrated newcomer, a stored creature, or already records Invisible, and
    the one Advantage is named once. 22 = 10 + 7 + 5."""
    assert _source_printed(STALKER) == (7, 22)
    creature = {
        "narrated": None,
        "stored": _creature(STALKER),
        "recorded": _recorded_invisible(_creature(STALKER)),
    }[form]
    assert entry_discrepancy(STALKER, operation, 7, creature=creature) is None


def test_reading_no_standing_condition_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Remove the trait reading: the narrated Stalker rolls one d20 and is
    reported, while a recorded Invisible still rolls with Advantage."""
    monkeypatch.setattr(encounters, "_with_standing", lambda c, i, t: c)
    for operation in ("start_encounter", "join_encounter"):
        got = entry_discrepancy(STALKER, operation, 7)
        assert isinstance(got, tuple) and got[0] == "1d20", got
        recorded = _recorded_invisible(_creature(STALKER))
        assert entry_discrepancy(STALKER, operation, 7, creature=recorded) is None


@pytest.mark.parametrize("key", sorted(UNPRINTED))
def test_an_unprinted_profile_prints_none_and_its_spell_states_its_turn(
    key: str,
) -> None:
    """No Initiative entry in the block, the null pair in C27, and the
    creating spell's own sentence placing it on its creator's count."""
    assert _source_printed(key) is None
    assert _fact(key) == CreatureInitiativeFact(modifier=None, score=None)
    line, phrase = UNPRINTED[key]
    assert phrase in _file("spells.md")[line - 1]


# ---------------------------------------------------------------------------
# Omission control: prose that could change a profile's own Initiative
# ---------------------------------------------------------------------------

#: What is scanned in every profile's block (stat lines excepted).
SCAN = re.compile(
    r"Initiative|ability checks?|Dexterity checks?|D20 Tests?|"
    r"checks? (it|the \w+) makes?|Surprise|surprised|"
    r"adds? \d+ to (the|its|that) roll|roll(s)? \d?d\d+ and (adds?|subtracts?)|"
    r"Advantage on (all |its )?(rolls|checks|Dexterity)|"
    r"Disadvantage on (all |its )?(rolls|checks|Dexterity)|"
    r"(has|have) the Invisible condition",
    re.IGNORECASE,
)
_NOT_ITS_ROLL = "no_effect_on_its_own_initiative"
#: Each trait the scan finds: (disposition, reason, the profiles holding it).
REVIEWED: dict[str, tuple[str, str, frozenset[str]]] = {
    "Spider Climb": (
        _NOT_ITS_ROLL,
        "climbing without needing an ability check; no roll is changed",
        frozenset(
            {
                "animals.giant_lizard",
                "animals.giant_spider",
                "animals.giant_wolf_spider",
                "animals.lizard",
                "animals.spider",
                "animals.swarm_of_insects",
                "monsters.black_pudding.black_pudding",
                "monsters.drider.drider",
                "monsters.ettercap.ettercap",
                "monsters.ochre_jelly.ochre_jelly",
                "monsters.phase_spider.phase_spider",
                "monsters.roper.roper",
                "monsters.vampires.vampire",
                "monsters.vampires.vampire_spawn",
                "spells.giant_insect.giant_insect",
            }
        ),
    ),
    "Ice Walk": (
        _NOT_ITS_ROLL,
        "moving on ice without an ability check; no roll is changed",
        frozenset(
            {
                "monsters.white_dragons.adult_white_dragon",
                "monsters.white_dragons.ancient_white_dragon",
                "monsters.white_dragons.white_dragon_wyrmling",
                "monsters.white_dragons.young_white_dragon",
            }
        ),
    ),
    "Training": (
        _NOT_ITS_ROLL,
        "Advantage on checks using one skill; Initiative uses no skill",
        frozenset({"monsters.commoner.commoner"}),
    ),
    **{
        name: (
            _NOT_ITS_ROLL,
            "an action's effect on its targets' rolls, not this creature's "
            "entry; a target's own Initiative is a character-side contributor",
            holders,
        )
        for name, holders in (
            ("Cacophony (Recharge 6)", frozenset({"animals.swarm_of_ravens"})),
            (
                "Giggling Magic",
                frozenset(
                    {
                        "monsters.copper_dragons.adult_copper_dragon",
                        "monsters.copper_dragons.ancient_copper_dragon",
                    }
                ),
            ),
            (
                "Weakening Breath",
                frozenset(
                    {
                        "monsters.gold_dragons.adult_gold_dragon",
                        "monsters.gold_dragons.ancient_gold_dragon",
                        "monsters.gold_dragons.gold_dragon_wyrmling",
                        "monsters.gold_dragons.young_gold_dragon",
                    }
                ),
            ),
            ("Adhesive (Object Form Only)", frozenset({"monsters.mimic.mimic"})),
            ("Pseudopod", frozenset({"monsters.mimic.mimic"})),
        )
    },
    **{
        name: (
            "executed",
            "typed 'while in sunlight' Disadvantage, applied from the "
            "GameMaster's call (encounters._in_sunlight; the sunlight test here)",
            holders,
        )
        for name, holders in (
            (
                "Sunlight Sensitivity",
                frozenset(
                    {
                        "monsters.drider.drider",
                        "monsters.kobold.kobold_warrior",
                        "monsters.specter.specter",
                        "monsters.wight.wight",
                        "monsters.wraith.wraith",
                    }
                ),
            ),
            ("Sunlight Weakness", frozenset({"monsters.shadow.shadow"})),
            (
                "Sunlight",
                frozenset(
                    {"monsters.vampires.vampire", "monsters.vampires.vampire_spawn"}
                ),
            ),
        )
    },
    "Aversion to Fire": (
        "state_never_reached",
        "Disadvantage on ability checks after Fire damage: every Fire damage to "
        "the golem refuses before any die (prose_holds.DAMAGE_TRIGGERED, "
        "refuse_damage), so no recorded state reaches the trigger. Open: Fire "
        "damage outside the engine has no route to be recorded",
        frozenset({"monsters.flesh_golem.flesh_golem"}),
    ),
    "Vanish": (
        "recorded_condition",
        "Invisible until its Concentration ends: a recorded Invisible condition "
        "gives Advantage on Initiative (checks._advantage, the typed glossary "
        "fact; test_bounded_checks)",
        frozenset({"monsters.will_o_wisp.will_o_wisp"}),
    ),
    "Burst of Ingenuity (2/Day)": (
        "held_before_any_die",
        "a Reaction adding 2 to its own or a nearby creature's ability check, "
        "Initiative included; not executed (#231 M1 m1-burst): while it can "
        "answer (a use left or uncounted, its Reaction available, present and "
        "able to react) the service refuses its own start_encounter or "
        "join_encounter Initiative before any die, and asks or refuses a "
        "nearby roller's through auras_in_range (service._burst, burst.check; "
        "test_burst_of_ingenuity). With both uses spent it rolls its printed "
        "Initiative. The adapter-level run here is unchanged: the hold is the "
        "service's. Open (row open; execution M4)",
        frozenset({"monsters.sphinxes.sphinx_of_wonder"}),
    ),
    **{
        name: (
            "created_placement",
            "creates other creatures and states their turn; their placement is "
            "an adapter exclusion. This profile's own entry is unchanged",
            holders,
        )
        for name, holders in (
            (
                "Split",
                frozenset(
                    {
                        "monsters.black_pudding.black_pudding",
                        "monsters.ochre_jelly.ochre_jelly",
                    }
                ),
            ),
            ("Animate Trees (1/Day)", frozenset({"monsters.treant.treant"})),
        )
    },
    "Invisibility": (
        "executed",
        "always has the Invisible condition, so Advantage on Initiative "
        "(rules-glossary.md:992; printed 22 = 10 + 7 + 5): the typed "
        "CreatureConditionGrantFact is read at entry (encounters._with_standing)",
        frozenset({STALKER}),
    ),
}
DISPOSITIONS = {
    _NOT_ITS_ROLL,
    "executed",
    "state_never_reached",
    "recorded_condition",
    "optional_unoffered",
    "held_before_any_die",
    "created_placement",
}


def _trait(line: str) -> str:
    named = re.match(r"\W*\*?\*?_([^_]+?)\.?_", line)
    return named.group(1).rstrip(".") if named else line[:40]


def source_hits(
    texts: dict[str, tuple[str, ...]],
) -> dict[str, set[str]]:
    """Trait name -> the profiles whose block has a scanned phrase in it."""
    hits: dict[str, set[str]] = {}
    for key, lines in texts.items():
        for line in lines:
            if "**AC**" in line or not SCAN.search(line):
                continue
            hits.setdefault(_trait(line), set()).add(key)
    return hits


def review_problems(
    hits: dict[str, set[str]], reviewed: dict[str, tuple[str, str, frozenset[str]]]
) -> list[str]:
    problems = [f"unreviewed: {t} on {sorted(hits[t])}" for t in hits.keys() - reviewed]
    problems += [f"stale review: {t}" for t in reviewed.keys() - hits.keys()]
    for trait in hits.keys() & reviewed.keys():
        disposition, reason, holders = reviewed[trait]
        if hits[trait] != holders:
            problems.append(f"{trait}: found on {sorted(hits[trait])}")
        if disposition not in DISPOSITIONS or not reason:
            problems.append(f"{trait}: no reviewed disposition")
    return problems


def _texts() -> dict[str, tuple[str, ...]]:
    return {k: block(r["anchor"]["source"])[2] for k, r in _profiles().items()}


def test_every_scanned_phrase_in_a_profile_has_a_reviewed_disposition() -> None:
    assert review_problems(source_hits(_texts()), REVIEWED) == []


def test_only_the_stalker_prints_a_score_its_traits_explain_as_advantage() -> None:
    """A printed score is 10 + the modifier, +5 with Advantage. Two differ:
    the Stalker (Advantage, explained by its Invisibility) and the Gray Ooze
    (-2 (13), no trait grants Advantage; the score never enters play, since
    a creature rolls with the modifier)."""
    odd = {
        k: s - 10 - m
        for k in _profiles()
        if (p := _source_printed(k)) is not None
        for m, s in [p]
        if s != 10 + m
    }
    assert odd == {STALKER: 5, "monsters.gray_ooze.gray_ooze": 5}


# ---------------------------------------------------------------------------
# Negative controls: each check sees what it is for
# ---------------------------------------------------------------------------


def test_an_unreviewed_phrase_a_stale_review_and_a_new_holder_are_reported() -> None:
    hits = source_hits(_texts())
    without = {t: v for t, v in REVIEWED.items() if t != "Burst of Ingenuity (2/Day)"}
    assert review_problems(hits, without) == [
        "unreviewed: Burst of Ingenuity (2/Day) on "
        "['monsters.sphinxes.sphinx_of_wonder']"
    ]
    extra = {**REVIEWED, "Keen Smell": (_NOT_ITS_ROLL, "x", frozenset({"a"}))}
    assert review_problems(hits, extra) == ["stale review: Keen Smell"]
    wolf = _texts()["animals.wolf"]
    added = {**_texts(), "animals.wolf": (*wolf, "**_Ice Walk._** no ability check")}
    assert review_problems(source_hits(added), REVIEWED) == [
        "Ice Walk: found on ['animals.wolf', "
        "'monsters.white_dragons.adult_white_dragon', "
        "'monsters.white_dragons.ancient_white_dragon', "
        "'monsters.white_dragons.white_dragon_wyrmling', "
        "'monsters.white_dragons.young_white_dragon']"
    ]


def test_a_profile_dropped_or_doubled_is_reported() -> None:
    classes = _classes()
    profiles = set(_profiles())
    dropped = {**classes, "ordinary": classes["ordinary"] - {"animals.wolf"}}
    assert partition_problems(dropped, profiles) == ["animals.wolf is in no class"]
    doubled = {**classes, "sunlight": classes["sunlight"] | {"animals.wolf"}}
    assert partition_problems(doubled, profiles) == [
        "animals.wolf is in ordinary and sunlight"
    ]
    stray = {**classes, "unprinted": classes["unprinted"] | {"spells.fireball"}}
    assert partition_problems(stray, profiles) == ["spells.fireball is not a profile"]


def test_a_mistyped_source_line_is_reported_against_the_binding() -> None:
    _, _, lines = block(_profiles()["animals.wolf"]["anchor"]["source"])
    fact = _fact("animals.wolf")
    assert printed_in(lines) == (fact.modifier, fact.score)
    shifted = tuple(
        PRINTED.sub("**Initiative** +9 (19)", line) if PRINTED.search(line) else line
        for line in lines
    )
    assert printed_in(shifted) == (9, 19) != (fact.modifier, fact.score)
    assert printed_in(tuple(x for x in lines if not PRINTED.search(x))) is None


def _dexterity(key: str) -> int:
    (row,) = (
        f
        for f in facts_of(real_index(), key)
        if isinstance(f, CreatureAbilityScoreFact)
        and f.ability is AbilityScore.DEXTERITY
    )
    return row.modifier if row.modifier is not None else (row.score - 10) // 2


def test_reading_dexterity_instead_of_the_printed_modifier_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bypass the printed contributor: combat entry sees the Dexterity
    modifier in place of the printed one. Exactly the ordinary profiles whose
    source modifier differs from Dexterity are reported."""
    real = facts_of  # the reader encounters imports

    def dexterity_instead(index: Any, key: str) -> Any:
        return tuple(
            (
                CreatureInitiativeFact(modifier=_dexterity(key), score=f.score)
                if isinstance(f, CreatureInitiativeFact) and f.modifier is not None
                else f
            )
            for f in real(index, key)
        )

    monkeypatch.setattr(encounters, "facts_of", dexterity_instead)
    printed = {k: _source_printed(k) for k in ORDINARY}
    reported = {
        k
        for k, p in printed.items()
        if p is not None and entry_discrepancy(k, "start_encounter", p[0]) is not None
    }
    expected = {k for k, p in printed.items() if p and p[0] != _dexterity(k)}
    assert reported == expected and len(expected) > 100
    assert "monsters.mages.archmage" in reported


def test_dropping_the_sunlight_reading_is_detected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the typed reading the trait is an unexecuted modifier again,
    so every sunlight profile is reported (refused)."""
    monkeypatch.setattr(encounters, "_in_sunlight", lambda index, template: ())
    for key in sorted(SUNLIGHT):
        printed = _source_printed(key)
        assert printed is not None
        got = entry_discrepancy(key, "start_encounter", printed[0], sunlight="none")
        assert isinstance(got, str) and got.startswith("refused"), key
