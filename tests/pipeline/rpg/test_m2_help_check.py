"""#231 M2 everyday — Help's ability-check option (``assist_ability_check``),
executable because C28 limits its Advantage to the helper's chosen skill or
tool proficiency (``fact_qualifiers``, ``rules-glossary.md``:860-861). The
selected release (C28) records the qualifier; removing it in memory refuses.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import AdvantageFact
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import HelpSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import checks, everyday
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.vision import _v
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from afterworlds.services.dnd5e_state.validation import validate_character
from tests.pipeline.rpg.c28_pending import CANDIDATE
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.pipeline.rpg.test_m2_everyday import _turn_of
from tests.pipeline.rpg.test_m2_tactical_mind import Silent, _fighter, _resolve
from tests.pipeline.rpg.test_rage import selected_index

pytestmark = pytest.mark.usefixtures("recertified")

HELP = ("glossary.help", "assistance", "assist_ability_check")


def qualified() -> AuthorityIndex:
    """The selected release (C28), which qualifies the option's Advantage."""
    return selected_index()


@lru_cache(maxsize=1)
def unqualified() -> AuthorityIndex:
    """The negative control: C28 with that qualifier removed in memory."""
    q = None
    index = selected_index()
    records = dict(index.records)
    record = records[HELP[0]]

    def option(o: Any) -> Any:
        if o.semantic_key != HELP[2]:
            return o
        return dataclasses.replace(
            o,
            facts=tuple(
                (
                    dataclasses.replace(f, qualifier=q)
                    if isinstance(f.fact, AdvantageFact)
                    else f
                )
                for f in o.facts
            ),
        )

    records[HELP[0]] = dataclasses.replace(
        record,
        components=tuple(
            (
                dataclasses.replace(c, options=tuple(option(o) for o in c.options))
                if c.semantic_key == HELP[1]
                else c
            )
            for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


def _pair(index: AuthorityIndex | None = None) -> tuple[TurnCharacter, TurnCharacter]:
    helper = _fighter(1, index=index or qualified())
    ally = dataclasses.replace(
        helper, stored=dataclasses.replace(helper.stored, sheet_id=uuid4())
    )
    return helper, ally


def _skill(character: TurnCharacter) -> str:
    """A skill the fixture helper is proficient in."""
    held = {g.skill.value for g in character.stored.state.skill_proficiencies or ()}
    assert "acrobatics" in held and "athletics" not in held, held
    return "acrobatics"


def _help(ally: Any, **chosen: Any) -> RollProposal:
    return RollProposal(
        check_label="Help",
        subsystem_tag="help",
        visibility=RollVisibility.SHOWN,
        operation="help",
        help=HelpSelection(
            option="ability_check",
            allies=(SubjectRef(kind="character", subject_id=ally.subject_id),),
            **chosen,
        ),
    )


def _take(helper: TurnCharacter, ally: TurnCharacter, **chosen: Any) -> Any:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    return D20RulesSystemAdapter().resolve_roll(
        _help(ally, **chosen),
        helper,
        None,
        None,
        False,
        {("character", str(ally.subject_id)): ally},
        _turn_of(helper),
    )


def _helped(
    pair: tuple[TurnCharacter, TurnCharacter] | None = None, **chosen: Any
) -> tuple[TurnCharacter, TurnCharacter, str]:
    helper, ally = pair or _pair()
    chosen = chosen or {"skill": _skill(helper)}
    record = _take(helper, ally, **chosen)
    instance = json.loads(record.modifiers_json)["instance_id"]
    ally = with_effects(ally, list(record.sheet_effects))
    # The persisted reload: the state round-trips as stored JSON.
    state = type(ally.stored.state).model_validate_json(
        ally.stored.state.model_dump_json()
    )
    ally = dataclasses.replace(
        ally, stored=dataclasses.replace(ally.stored, state=state)
    )
    # The stored validator admits its two selections on the one source.
    failures = validate_character(qualified(), state)
    assert not [f for f in failures if "effect" in str(f)], failures
    return helper, ally, instance


def test_the_selected_qualifier_is_the_candidates() -> None:
    (row,) = [
        r
        for r in json.loads(CANDIDATE.read_text(encoding="utf-8"))["fact_qualifiers"]
        if (r["record_key"], r["component_key"], r["option_key"]) == HELP
    ]
    (c,) = [
        c
        for c in selected_index().records[HELP[0]].components
        if c.semantic_key == HELP[1]
    ]
    (o,) = [o for o in c.options if o.semantic_key == HELP[2]]
    (adv,) = [f for f in o.facts if isinstance(f.fact, AdvantageFact)]
    assert adv.qualifier is not None
    when = adv.qualifier.applies_when
    a = row["applies_when"]
    assert (_v(when.kind), when.negated) == (a["kind"], a["negated"])


def test_without_its_qualifier_the_ability_check_option_refuses() -> None:
    helper, ally = _pair(unqualified())
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(helper, ally, skill="athletics")
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "chosen skill or tool proficiency" in caught.value.detail


def test_help_records_the_chosen_skill_on_the_one_ally() -> None:
    helper, ally, instance = _helped()
    (effect,) = ally.stored.state.active_effects
    assert effect.instance_id == instance
    assert effect.source.record_key == "glossary.help"
    assert effect.targets[0].subject_id == ally.subject_id
    assert effect.ends.turn.of.subject_id == helper.subject_id
    assert [s.model_dump(mode="json") for s in effect.selections] == [
        {"kind": "option", "option_key": "assist_ability_check"},
        {"kind": "vocabulary", "vocabulary": "skill", "value": "acrobatics"},
    ]


def test_the_allys_next_check_with_that_skill_has_advantage_and_spends_it() -> None:
    _, ally, instance = _helped()
    athletics = _op(
        "difficulty_check", ability="dexterity", skill="acrobatics", difficulty="medium"
    )
    record = _resolve(ally, Silent([15]), athletics)
    provenance = json.loads(record.modifiers_json)
    assert "glossary.help/assistance" in json.dumps(provenance)
    assert record.expression.startswith("2d20")
    spent = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "end_effect" and e.subject_id == ally.subject_id
    ]
    assert spent == [{"instance_id": instance}]
    after = with_effects(ally, list(record.sheet_effects))
    assert not after.stored.state.active_effects
    again = checks.prepare(athletics, after)
    assert "glossary.help/assistance" not in again.advantage_sources


def test_a_tool_help_gives_the_allys_tool_check_advantage_and_is_spent() -> None:
    from tests.pipeline.rpg.test_bounded_checks import (
        THIEVES,
        _holding,
        _rogue_with_tools,
    )
    from tests.rpg_characters import srd_character

    helper = srd_character(
        _rogue_with_tools(), index=qualified(), items=_holding(THIEVES)
    )
    ally = dataclasses.replace(
        helper, stored=dataclasses.replace(helper.stored, sheet_id=uuid4())
    )
    _, ally, instance = _helped((helper, ally), tool="/".join(THIEVES))
    (effect,) = ally.stored.state.active_effects
    assert effect.selections[1].model_dump(mode="json") == {
        "kind": "record",
        "record_key": THIEVES[0],
    }
    lock = _op(
        "tool_check", check_identity="/".join(THIEVES), tool_activity="pick_a_lock"
    )
    record = _resolve(ally, Silent([10]), lock)
    assert record.expression.startswith("2d20")
    assert [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "end_effect"
    ] == [{"instance_id": instance}]


def test_the_help_ends_when_the_helpers_next_turn_begins() -> None:
    from afterworlds.models.dnd5e_state import TurnCoordination
    from tests.pipeline.rpg.test_masteries import _edge

    helper, ally, instance = _helped()
    holders = {("character", str(c.subject_id)): c for c in (helper, ally)}
    # The ally's own turn ends nothing; the helper's next begin ends it.
    assert (
        _edge(ally, "begin", holders, TurnCoordination(next_instance=2)).sheet_effects
        == ()
    )
    begun = _edge(helper, "begin", holders, TurnCoordination(next_instance=2))
    assert [json.loads(e.value_json) for e in begun.sheet_effects] == [
        {"instance_id": instance}
    ]


def test_a_check_with_another_skill_neither_gains_nor_spends_it() -> None:
    _, ally, _ = _helped()
    from afterworlds.models.rpg import PerceptionSight

    other = _op(
        "difficulty_check", ability="wisdom", skill="perception", difficulty="medium"
    ).model_copy(update={"perception_sight": PerceptionSight(light=None)})
    prepared = checks.prepare(other, ally)
    assert "glossary.help/assistance" not in prepared.advantage_sources
    assert prepared.help_used is None


def test_a_contest_with_the_helped_skill_has_advantage_and_spends_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On the S1 supplement (the selected release has no contest component):
    the Help is taken under the recertified preview, then that patch is undone
    so the contest certifies against S1 itself."""
    from tests.pipeline.rpg.test_contests import WOLF, _contest, _creature
    from tests.pipeline.rpg.test_contests import _resolve as _contested
    from tests.services.dnd5e_state.builders import s1_index

    _, ally, instance = _helped()
    monkeypatch.undo()
    s1 = s1_index()
    s1 = dataclasses.replace(
        s1, records={**s1.records, HELP[0]: qualified().records[HELP[0]]}
    )
    ally = dataclasses.replace(ally, index=s1)
    foe = _creature(WOLF, s1)
    proposal = _contest(ally, foe, i=("dexterity", "acrobatics"), r=("dexterity", None))
    record = _contested(ally, foe, proposal, 15, 15, 5)
    mine = json.loads(record.modifiers_json)["initiator"]
    assert "glossary.help/assistance" in mine["advantage_sources"]
    assert [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "end_effect" and e.subject_id == ally.subject_id
    ] == [{"instance_id": instance}]


def test_an_escape_with_the_helped_skill_has_advantage_and_spends_it() -> None:
    """The escape is the contest check path (``contests._participant``); the
    selected release has no S1 contest, so the escape is its reachable use."""
    from tests.pipeline.rpg.test_grapple import _grappled, c28
    from tests.pipeline.rpg.test_grapple_operations import _end
    from tests.pipeline.rpg.test_grapple_route import (
        Asking,
        _resolve,
        _with_conditions,
        wolf,
    )

    _, ally, instance = _helped()
    grappled_c28 = c28()
    both = dataclasses.replace(
        grappled_c28,
        records={**grappled_c28.records, HELP[0]: qualified().records[HELP[0]]},
    )
    foe = wolf()
    ally = _with_conditions(dataclasses.replace(ally, index=both), _grappled((foe,)))
    dice = Asking(5, "acrobatics")
    record = _resolve(ally, _end("escape_grapple", ally, foe), foe, dice=dice)
    assert dice.rolled == ["2d20kh1"]
    provenance = json.loads(record.modifiers_json)
    assert "glossary.help/assistance" in provenance["advantage_sources"]
    assert [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "end_effect" and e.subject_id == ally.subject_id
    ] == [{"instance_id": instance}]
    after = with_effects(ally, list(record.sheet_effects))
    assert not after.stored.state.active_effects


def test_the_help_is_not_spent_by_an_attack() -> None:
    helper, ally, _ = _helped()
    assert everyday.help_effects(ally, ally) == ([], [], None)


@pytest.mark.parametrize(
    ("chosen", "kind", "detail"),
    [
        ({}, RefusalKind.INVALID_SELECTION, "a skill or a tool"),
        (
            {
                "skill": "athletics",
                "tool": "equipment.tools.thieves_tools/thieves_tools",
            },
            RefusalKind.INVALID_SELECTION,
            "a skill or a tool",
        ),
        ({"skill": "flying"}, RefusalKind.INVALID_SELECTION, "is not a skill"),
        ({"skill": "athletics"}, RefusalKind.INVALID_SELECTION, "not proficient"),
        (
            {"tool": "equipment.tools/brewers_supplies"},
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "can't be recorded yet",
        ),
        ({"tool": "nothing/here"}, RefusalKind.INVALID_SELECTION, "Tools catalogue"),
    ],
)
def test_help_refuses_a_proficiency_the_helper_cannot_choose(
    chosen: dict[str, Any], kind: RefusalKind, detail: str
) -> None:
    helper, ally = _pair()
    _skill(helper)  # athletics is not the helper's
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(helper, ally, **chosen)
    assert caught.value.kind is kind, caught.value
    assert detail in caught.value.detail


def test_help_refuses_an_enemy_or_two_allies_on_the_check_option() -> None:
    helper, ally = _pair()
    other = dataclasses.replace(
        ally, stored=dataclasses.replace(ally.stored, sheet_id=uuid4())
    )
    two = _help(ally, skill="acrobatics").model_copy(
        update={
            "help": HelpSelection(
                option="ability_check",
                skill="acrobatics",
                allies=(
                    SubjectRef(kind="character", subject_id=ally.subject_id),
                    SubjectRef(kind="character", subject_id=other.subject_id),
                ),
            )
        }
    )
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            two, helper, None, None, False, {}, _turn_of(helper)
        )
    assert "one ally" in caught.value.detail
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(helper, ally, skill="acrobatics", enemy_within_5_feet=True)
    assert "names no enemy" in caught.value.detail
