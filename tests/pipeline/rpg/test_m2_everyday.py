"""#231 M2 everyday actions — Help's attack option (``glossary.help``), on the
selected C27 authority; its ability-check option refused by name; the C28
Bonus Action grant reader empty under C27.

The Help is recorded on the enemy, ends at the start of the helper's next
turn, and is spent by the first weapon attack roll a named ally makes against
that enemy (hit or miss); the helper, a non-ally and another target get
nothing (``review-15d-m2/preparation/turns`` M2-HLP-03).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    SubjectReference,
    TurnCoordination,
    TurnUse,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import HelpSelection, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import economy, everyday
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_masteries import _edge
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
)
from tests.services.dnd5e_state.builders import real_index


def _ref(subject: Any) -> SubjectRef:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _sref(subject: Any) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)


def _another(base: TurnCharacter) -> TurnCharacter:
    """A second character (an ally), its own subject."""
    return dataclasses.replace(
        base, stored=dataclasses.replace(base.stored, sheet_id=uuid4())
    )


def _help(
    enemy: Any, *allies: Any, option: str = "attack_roll", within: Any = True
) -> RollProposal:
    return RollProposal(
        check_label="Help",
        subsystem_tag="help",
        visibility=RollVisibility.SHOWN,
        operation="help",
        help=HelpSelection(
            option=option,  # type: ignore[arg-type]
            enemy=_ref(enemy),
            enemy_within_5_feet=within,
            allies=tuple(_ref(a) for a in allies),
        ),
    )


def _turn_of(subject: Any, instance: int = 1) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_sref(subject), instance=instance),
        next_instance=instance + 1,
    )


def _resolve_help(helper: TurnCharacter, proposal: RollProposal, *others: Any) -> Any:
    subjects = {(_ref(s).kind, str(s.subject_id)): s for s in others}
    return D20RulesSystemAdapter().resolve_roll(
        proposal, helper, None, MagicMock(), False, subjects, _turn_of(helper)
    )


def _applied(subject: Any, record: Any) -> Any:
    """*subject* with *record*'s effects on it applied, through a JSON round
    trip of its state (the persisted reload)."""
    mine = tuple(e for e in record.sheet_effects if e.subject_id == subject.subject_id)
    state = apply_effects(subject.stored.state, mine)
    state = type(state).model_validate_json(state.model_dump_json())
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def _helped(helper: TurnCharacter, ally: TurnCharacter) -> tuple[Any, Any]:
    wolf = _creature(hp=40)
    record = _resolve_help(helper, _help(wolf, ally), wolf, ally)
    return _applied(wolf, record), record


# ---------------------------------------------------------------------------
# Taking the Help action
# ---------------------------------------------------------------------------


def test_help_records_the_distraction_on_the_enemy_until_the_helpers_turn() -> None:
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf, record = _helped(helper, ally)
    assert record.raw_rolls == () and record.total == 0
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "help"
    assert provenance["option"] == "assist_attack_roll"
    assert provenance["certificate"]["operation"] == "help"
    (effect,) = wolf.stored.state.active_effects
    assert effect.source.record_key == "glossary.help"
    assert effect.caster == _sref(helper)
    assert effect.targets == (_sref(ally),)
    assert effect.ends.turn.boundary == "start"
    assert effect.ends.turn.of == _sref(helper)
    assert effect.ends.turn.created_in_turn == 1


@pytest.mark.parametrize(
    ("case", "kind"),
    [
        # C28 types the option: an enemy named with it is the wrong shape.
        ("ability_check", RefusalKind.INVALID_SELECTION),
        ("not_within_5_feet", RefusalKind.INVALID_SELECTION),
        ("within_unstated", RefusalKind.INVALID_SELECTION),
        ("no_allies", RefusalKind.INVALID_SELECTION),
        ("helper_as_ally", RefusalKind.INVALID_SELECTION),
        ("creature_ally", RefusalKind.INVALID_SELECTION),
        ("ally_twice", RefusalKind.INVALID_SELECTION),
        ("unread_enemy", RefusalKind.MISSING_STATE),
        ("other_selection", RefusalKind.INVALID_SELECTION),
    ],
)
def test_help_refuses_before_any_effect(case: str, kind: RefusalKind) -> None:
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf, other = _creature(hp=40), _creature(hp=40)
    read: tuple[Any, ...] = (wolf, ally, other)
    proposal = {
        "ability_check": lambda: _help(wolf, ally, option="ability_check"),
        "not_within_5_feet": lambda: _help(wolf, ally, within=False),
        "within_unstated": lambda: _help(wolf, ally, within=None),
        "no_allies": lambda: _help(wolf),
        "helper_as_ally": lambda: _help(wolf, helper),
        "creature_ally": lambda: _help(wolf, other),
        "ally_twice": lambda: _help(wolf, ally, ally),
        "unread_enemy": lambda: _help(_creature(), ally),
        "other_selection": lambda: _help(wolf, ally).model_copy(
            update={"subject": _ref(wolf)}
        ),
    }[case]()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve_help(helper, proposal, *read)
    assert caught.value.kind is kind, caught.value
    if case == "ability_check":
        assert "names no enemy" in caught.value.detail


def test_an_incapacitated_helper_cannot_help() -> None:
    from afterworlds.models.dnd5e_state import ConditionInstance, ConditionKind

    helper = _attacker(CLUB)
    stunned = helper.stored.state.model_copy(
        update={
            "conditions": (
                ConditionInstance(
                    instance_id="stun-1",
                    condition=ConditionKind.INCAPACITATED,
                    visibility="visible",  # type: ignore[arg-type]
                ),
            )
        }
    )
    helper = dataclasses.replace(
        helper, stored=dataclasses.replace(helper.stored, state=stunned)
    )
    ally, wolf = _another(helper), _creature(hp=40)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve_help(helper, _help(wolf, ally), wolf, ally)
    assert "cannot act" in caught.value.detail


# ---------------------------------------------------------------------------
# Payment
# ---------------------------------------------------------------------------


def test_help_spends_the_helpers_action_on_its_own_turn_only() -> None:
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf = _creature(hp=40)
    proposal = _help(wolf, ally)
    (use,) = economy.costs(proposal, helper, {}, _turn_of(helper))
    assert (use.by, use.key) == (_sref(helper), economy.ACTION)
    with pytest.raises(AdjudicationRefusal):
        economy.costs(proposal, helper, {}, _turn_of(ally))
    with pytest.raises(AdjudicationRefusal):
        economy.costs(proposal, helper, {}, TurnCoordination())
    # After Action Surge, a spent action leaves the surged one.
    doc = _turn_of(helper)
    doc = doc.model_copy(
        update={
            "uses": (
                TurnUse(subject=_sref(helper), instance=1, key=economy.ACTION),
                TurnUse(subject=_sref(helper), instance=1, key=economy.SURGE),
            )
        }
    )
    (surged,) = economy.costs(proposal, helper, {}, doc)
    assert surged.key == economy.SURGED_ACTION


def test_a_classed_companion_may_help() -> None:
    assert Operation.HELP.value in COMPANION_OPERATIONS


# ---------------------------------------------------------------------------
# The helped attack
# ---------------------------------------------------------------------------


def _attack(attacker: TurnCharacter, target: Any, faces: tuple[int, ...]) -> Any:
    return _run(attacker, target, _proposal(target), _dice(faces, (3,)))


def test_the_first_allys_attack_against_that_enemy_has_advantage_and_spends_it() -> (
    None
):
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf, record = _helped(helper, ally)
    instance = json.loads(record.modifiers_json)["instance_id"]
    attack = _attack(ally, wolf, (4, 15))
    provenance = json.loads(attack.modifiers_json)
    assert provenance["advantage_sources"] == ["glossary.help/assistance"]
    assert attack.expression == "2d20kh1" if hasattr(attack, "expression") else True
    spent = [
        json.loads(e.value_json)
        for e in attack.sheet_effects
        if e.operation == "end_effect" and e.subject_id == wolf.subject_id
    ]
    assert spent == [{"instance_id": instance}]
    # Spent: the ally's next attack gets nothing.
    after = _applied(wolf, attack)
    assert not after.stored.state.active_effects
    again = json.loads(_attack(ally, after, (15,)).modifiers_json)
    assert again["advantage_sources"] == []


def test_a_miss_still_spends_the_help() -> None:
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf, _ = _helped(helper, ally)
    attack = _attack(ally, wolf, (1, 2))
    assert attack.outcome == "failure"
    assert any(e.operation == "end_effect" for e in attack.sheet_effects)


def test_the_helper_a_non_ally_and_another_target_get_nothing() -> None:
    helper = _attacker(CLUB)
    ally, stranger = _another(helper), _another(helper)
    wolf, _ = _helped(helper, ally)
    for attacker, target in (
        (helper, wolf),
        (stranger, wolf),
        (ally, _creature(hp=40)),
    ):
        attack = _attack(attacker, target, (15,))
        assert json.loads(attack.modifiers_json)["advantage_sources"] == []
        assert not [e for e in attack.sheet_effects if e.operation == "end_effect"]


# ---------------------------------------------------------------------------
# Expiry
# ---------------------------------------------------------------------------


def test_the_help_ends_when_the_helpers_next_turn_begins() -> None:
    helper = _attacker(CLUB)
    ally = _another(helper)
    wolf, record = _helped(helper, ally)
    instance = json.loads(record.modifiers_json)["instance_id"]
    # The helper and the enemy are both subjects the turn edge reads.
    holders = {
        ("creature", str(wolf.subject_id)): wolf,
        ("character", str(helper.subject_id)): helper,
    }
    # The enemy's own turn ends nothing; the helper's next begin ends it.
    assert (
        _edge(wolf, "begin", holders, TurnCoordination(next_instance=2)).sheet_effects
        == ()
    )
    begun = _edge(helper, "begin", holders, TurnCoordination(next_instance=2))
    assert [json.loads(e.value_json) for e in begun.sheet_effects] == [
        {"instance_id": instance}
    ]


def test_a_helped_enemy_still_moves_and_attacks() -> None:
    """Help changes no other roll or Speed: it is not an unexecuted effect."""
    from afterworlds.pipeline.rpg.mastery import other_effects

    helper = _attacker(CLUB)
    wolf, _ = _helped(helper, _another(helper))
    assert wolf.stored.state.active_effects
    assert other_effects(wolf) == ()


# ---------------------------------------------------------------------------
# Bonus Action grants (C28 consumer)
# ---------------------------------------------------------------------------


def test_without_bonus_action_grants_none_is_typed() -> None:
    from tests.pipeline.rpg.c28_pending import without_families
    from tests.services.dnd5e_state.builders import complete_character

    index = without_families(real_index(), "bonus_action_grant")
    rogue = complete_character(index, "classes.rogue", 2)
    assert everyday.bonus_action_grants(index, rogue) == {}


def test_the_c28_cunning_action_grants_dash_disengage_and_hide_to_a_rogue_2() -> None:
    """As the selected release (C28) records it."""
    from tests.services.dnd5e_state.builders import complete_character

    index = real_index()
    rogue = complete_character(index, "classes.rogue", 2)
    assert everyday.bonus_action_grants(index, rogue) == {
        "classes.rogue.cunning_action": frozenset(
            {"glossary.dash", "glossary.disengage", "glossary.hide"}
        )
    }
    # Not gained before Rogue 2, nor by another class.
    assert (
        everyday.bonus_action_grants(
            index, complete_character(index, "classes.rogue", 1)
        )
        == {}
    )
    assert (
        everyday.bonus_action_grants(
            index, complete_character(index, "classes.fighter", 2)
        )
        == {}
    )


def test_the_endings_dodge_and_hide_read_are_the_candidates() -> None:
    """C27 did not type what ends Dodge's benefits or hiding
    (``m2-native/everyday-missing-facts.md`` rows 2-3); the selected C28
    does (``effect_ends_on``), beside the prose ending. Dodge and Hide read
    its list. A changed trigger list fails here: re-check
    ``m2-everyday/progress.md``."""
    from afterworlds.ingestion.mechanical.representation import EffectEndsOnFact
    from afterworlds.pipeline.rpg.recovery import typed_facts
    from afterworlds.pipeline.rpg.vision import _v
    from tests.pipeline.rpg.c28_pending import _entries

    index = real_index()
    typed = {
        ("glossary.dodge", "benefits_lost"): [
            "has_incapacitated_condition",
            "speed_is_zero",
        ],
        ("glossary.hide", "stop_hiding"): [
            "makes_sound_louder_than_whisper",
            "found_by_enemy",
            "makes_attack_roll",
            "casts_spell_with_verbal_component",
        ],
    }
    for (record, component), on in typed.items():
        families = {
            type(f.fact).__name__ for f in index.component(record, component).facts
        }
        assert "EffectTerminationFact" in families, (record, families)
        (held,) = typed_facts(index, record, component, EffectEndsOnFact)
        assert [_v(o) for o in held.on] == on
        candidate = [
            e["fact"]
            for e in _entries()
            if (e["record_key"], e["component_key"]) == (record, component)
        ]
        assert [(f["family"], f["on"]) for f in candidate] == [("effect_ends_on", on)]
    assert {o.value for o in Operation} & {"dodge", "hide"} == {"dodge", "hide"}


# ---------------------------------------------------------------------------
# The map contradicts a stated "within 5 feet" (#211)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("far", "refused"), [(1, False), (2, True)])
def test_the_map_refuses_help_on_an_enemy_beyond_5_feet(
    far: int, refused: bool
) -> None:
    from tests.pipeline.rpg.test_m1_protection_reach import _placed

    helper = _attacker()
    ally, wolf = _another(helper), _creature(hp=40)
    proposal = _help(wolf, ally)
    placement = _placed((helper, (0, 0)), (wolf, (far, 0)))
    if not refused:
        everyday.check_map(proposal, helper, [ally, wolf], placement)
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        everyday.check_map(proposal, helper, [ally, wolf], placement)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "places the enemy 10 feet from the helper" in str(caught.value)
    # Unplaced, or no map: the GameMaster's statement stands.
    everyday.check_map(proposal, helper, [ally, wolf], _placed((helper, (0, 0))))
    everyday.check_map(proposal, helper, [ally, wolf], None)
