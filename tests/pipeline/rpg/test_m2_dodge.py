"""#231 M2 everyday — the Dodge action and Patient Defense (``glossary.dodge``,
``rules-glossary.md``:754).

The selected release (C28) types what ends Dodge's benefits
(``effect_ends_on``) and the sight qualifier on its Disadvantage; removing the
loss in memory refuses the operation by name.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    ConditionKind,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import HitDefense, RollProposal
from afterworlds.pipeline.rpg import creature_attacks, dodge, economy, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_pending import _entries, without_families
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

pytestmark = pytest.mark.usefixtures("recertified")

FOCUS = "classes.monk:focus_points"


def typed_index() -> AuthorityIndex:
    """The selected release (C28): Dodge's loss and sight qualifier, and the
    martial lane's Focus facts (Patient Defense)."""
    return selected_index()


def _hero(
    class_key: str = "classes.fighter", level: int = 1, **kw: Any
) -> TurnCharacter:
    index = typed_index()
    state = legal_character(index, class_key, level, **kw)
    hp = state.hit_points
    assert hp is not None
    fresh = hp.model_copy(update={"current": 30, "maximum": 30})
    return srd_character(state.model_copy(update={"hit_points": fresh}), index=index)


def _ref(subject: Any) -> SubjectReference:
    kind = "character" if isinstance(subject, TurnCharacter) else "creature"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)


def _turn_of(subject: Any) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_ref(subject), instance=1), next_instance=2
    )


def _dodge(by: str | None = None) -> RollProposal:
    return RollProposal(
        check_label="Dodge",
        subsystem_tag="dodge",
        visibility=RollVisibility.SHOWN,
        operation="dodge",
        dodge_by=by,  # type: ignore[arg-type]
    )


def _take(hero: TurnCharacter, by: str | None = None) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        _dodge(by), hero, None, None, False, {}, _turn_of(hero)
    )


def _dodging(hero: TurnCharacter | None = None, by: str | None = None) -> Any:
    hero = hero or _hero()
    record = _take(hero, by)
    after = with_effects(hero, list(record.sheet_effects))
    state = type(after.stored.state).model_validate_json(
        after.stored.state.model_dump_json()
    )  # the persisted reload
    return (
        dataclasses.replace(
            after, stored=dataclasses.replace(after.stored, state=state)
        ),
        record,
    )


def _with_condition(hero: TurnCharacter, kind: ConditionKind) -> TurnCharacter:
    state = hero.stored.state.model_copy(
        update={
            "conditions": (
                ConditionInstance(
                    instance_id=f"c-{kind.value}",
                    condition=kind,
                    visibility="visible",  # type: ignore[arg-type]
                    escape_dc=10 if kind is ConditionKind.GRAPPLED else None,
                ),
            )
        }
    )
    return dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )


def _bitten(hero: TurnCharacter, sees: bool | None) -> Any:
    wolf = _creature(hp=40)
    proposal = _bite(wolf, _ref(hero))
    if sees is not None:
        proposal = proposal.model_copy(
            update={"hit_defense": HitDefense(sees_attacker=sees)}
        )
    return creature_attacks.prepare(
        proposal, hero, {("creature", str(wolf.subject_id)): wolf}
    )


# -- the selected release ---------------------------------------------------


def test_without_its_loss_dodge_refuses_by_name() -> None:
    untyped = without_families(selected_index(), "effect_ends_on")
    assert not dodge.typed(untyped)
    hero = srd_character(legal_character(untyped, "classes.fighter", 1), index=untyped)
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(hero)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "what ends its benefits" in caught.value.detail


def test_the_selected_release_types_it_as_the_candidate() -> None:
    from afterworlds.ingestion.mechanical.representation import EffectEndsOnFact
    from afterworlds.pipeline.rpg.recovery import typed_facts
    from afterworlds.pipeline.rpg.vision import _v

    index = selected_index()
    assert dodge.typed(index)
    (ends,) = [
        e["fact"]["on"]
        for e in _entries()
        if (e["record_key"], e["component_key"]) == (dodge.DODGE, "benefits_lost")
    ]
    (held,) = typed_facts(index, dodge.DODGE, "benefits_lost", EffectEndsOnFact)
    assert [_v(o) for o in held.on] == ends


# -- taking it --------------------------------------------------------------


def test_dodge_records_its_benefits_until_the_dodgers_next_turn() -> None:
    hero, record = _dodging()
    assert record.raw_rolls == () and record.total == 0
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "dodge" and provenance["by"] == "action"
    (effect,) = hero.stored.state.active_effects
    assert effect.source.record_key == dodge.DODGE
    assert effect.ends.turn.boundary == "start"
    assert effect.ends.turn.of == _ref(hero)
    assert effect.instance_id == provenance["instance_id"]


def test_dodge_spends_the_action_on_the_dodgers_own_turn_only() -> None:
    hero = _hero()
    (use,) = economy.costs(_dodge(), hero, {}, _turn_of(hero))
    assert (use.by, use.key) == (_ref(hero), economy.ACTION)
    with pytest.raises(AdjudicationRefusal):
        economy.costs(_dodge(), hero, {}, TurnCoordination())
    assert Operation.DODGE.value in COMPANION_OPERATIONS


def test_taken_again_the_earlier_dodge_is_replaced() -> None:
    hero, _ = _dodging()
    again, record = _dodging(hero)
    (old,) = [
        json.loads(e.value_json)["instance_id"]
        for e in record.sheet_effects
        if e.operation == "end_effect"
    ]
    assert len(again.stored.state.active_effects) == 1
    assert again.stored.state.active_effects[0].instance_id != old


@pytest.mark.parametrize("kind", [ConditionKind.INCAPACITATED, ConditionKind.GRAPPLED])
def test_an_incapacitated_or_speed_0_character_cannot_dodge(
    kind: ConditionKind,
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(_with_condition(_hero(), kind))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


# -- the benefits -----------------------------------------------------------


def test_an_attack_against_a_dodger_that_sees_the_attacker_has_disadvantage() -> None:
    hero, _ = _dodging()
    assert dodge.SOURCE in _bitten(hero, sees=True).disadvantage_sources
    # PR #268: in Bright Light the dodger sees the wolf (computed), so a
    # statement that it doesn't is refused; a really unseen attacker gives no
    # Disadvantage (test_m2_attack_sight_readers.py, Darkness).
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(hero, sees=False)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "sees_attacker" in caught.value.detail
    # Not Dodging: nothing, and no sight is needed.
    assert dodge.SOURCE not in _bitten(_hero(), sees=None).disadvantage_sources


def test_the_sight_must_be_stated_and_not_contradicted() -> None:
    hero, _ = _dodging()
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(hero, sees=None)
    assert "sees_attacker" in caught.value.detail
    blind = _with_condition(hero, ConditionKind.BLINDED)
    with pytest.raises(AdjudicationRefusal) as caught:
        dodge.against(blind, _creature(), HitDefense(sees_attacker=True))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "Blinded" in caught.value.detail


def test_a_dodgers_dexterity_saves_have_advantage_and_no_other() -> None:
    hero, _ = _dodging()
    ids, adv = dodge.on_save(hero, AbilityScore.DEXTERITY)
    assert ids and adv == [dodge.SOURCE]
    assert dodge.on_save(hero, AbilityScore.WISDOM) == (ids, [])
    assert dodge.on_save(_hero(), AbilityScore.DEXTERITY) == (frozenset(), [])


def test_a_dodgers_own_checks_are_not_refused() -> None:
    from afterworlds.models.rpg import PerceptionSight
    from afterworlds.pipeline.rpg import checks
    from tests.pipeline.rpg.test_bounded_checks import _op

    hero, _ = _dodging()
    looked = _op(
        "difficulty_check", ability="wisdom", skill="perception", difficulty="easy"
    ).model_copy(update={"perception_sight": PerceptionSight(light=None)})
    prepared = checks.prepare(looked, hero)  # C28 asks the sight; none relied on
    assert dodge.SOURCE not in prepared.advantage_sources


# -- the loss ---------------------------------------------------------------


@pytest.mark.parametrize(
    "kind",
    [ConditionKind.INCAPACITATED, ConditionKind.STUNNED, ConditionKind.GRAPPLED],
)
def test_no_benefit_while_incapacitated_or_at_speed_0(kind: ConditionKind) -> None:
    hero, _ = _dodging()
    lost = _with_condition(hero, kind)
    assert dodge.lost(lost)
    assert dodge.SOURCE not in _bitten(lost, sees=True).disadvantage_sources
    assert dodge.on_save(lost, AbilityScore.DEXTERITY)[1] == []


def test_steady_aims_speed_0_ends_the_benefits() -> None:
    from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource

    hero, _ = _dodging()
    aim = ActiveEffect(
        instance_id="aim-1",
        source=GrantSource(record_key="classes.rogue.steady_aim", component_key="x"),
        concentration=False,
    )
    state = hero.stored.state.model_copy(
        update={"active_effects": (*hero.stored.state.active_effects, aim)}
    )
    aiming = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )
    assert dodge.lost(aiming)


def test_a_drop_to_0_hit_points_ends_the_dodge_in_the_same_record() -> None:
    from afterworlds.models.rpg import SheetEffect

    hero, _ = _dodging()
    (mine,) = dodge.ids(hero)
    drop = SheetEffect(
        target="unconscious",
        operation="apply_condition",
        value_json=json.dumps({"condition": "unconscious", "visibility": "visible"}),
        subject_kind="character",
        subject_id=hero.subject_id,
    )
    ended = dodge.ended_by(hero, (drop,))
    assert [json.loads(e.value_json) for e in ended] == [{"instance_id": mine}]
    assert dodge.ended_by(hero, ()) == ()


def test_a_bite_dropping_the_dodger_to_0_ends_its_dodge_in_that_record() -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    hero, _ = _dodging()
    (mine,) = dodge.ids(hero)
    hp = hero.stored.state.hit_points
    assert hp is not None
    state = hero.stored.state.model_copy(
        update={"hit_points": hp.model_copy(update={"current": 1})}
    )
    hero = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )
    wolf = _creature(hp=40)
    proposal = _bite(wolf, _ref(hero)).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=True)}
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        hero,
        None,
        _dice((18, 18), (3,)),
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )
    provenance = json.loads(record.modifiers_json)
    assert dodge.SOURCE in provenance["disadvantage_sources"]
    ended = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "end_effect" and e.subject_id == hero.subject_id
    ]
    assert {"instance_id": mine} in ended


def _hero_first(hero: TurnCharacter, wolf: Any) -> TurnCoordination:
    """An encounter, the hero first and its turn begun."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import InitiativeEntry
    from afterworlds.services.dnd5e_state import coordination

    order = (
        InitiativeEntry(subject=_ref(hero), total=20),
        InitiativeEntry(subject=_ref(wolf), total=1),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", _ref(hero), begun_this_turn=False)
    return doc


def _edge_proposal(subject: Any, kind: str) -> RollProposal:
    from afterworlds.models.rpg import SubjectRef

    sk = "character" if isinstance(subject, TurnCharacter) else "creature"
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation=f"{kind}_turn",
        subject=SubjectRef(kind=sk, subject_id=subject.subject_id),
    )


def _reloaded(hero: TurnCharacter, records: list[Any]) -> TurnCharacter:
    effects = [
        e for r in records for e in r.sheet_effects if e.subject_id == hero.subject_id
    ]
    after = with_effects(hero, effects)
    state = type(after.stored.state).model_validate_json(
        after.stored.state.model_dump_json()
    )
    return dataclasses.replace(
        after, stored=dataclasses.replace(after.stored, state=state)
    )


@pytest.mark.parametrize("by", [None, "patient_defense"])
def test_delivered_turns_dodge_then_after_a_reload_the_wolfs_bite_has_disadvantage(
    by: str | None,
) -> None:
    """Two delivered Turns through the pass service: the hero's Dodge (or
    Patient Defense) on its own turn; the sheet reloaded from its stored JSON;
    then the wolf's turn and bite, stated seen."""
    from tests.pipeline.rpg.test_retaliation import STORY, _encounter, _service
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    hero = _hero("classes.monk", 2) if by else _hero()
    wolf = _creature(hp=40)
    service = _service(_hero_first(hero, wolf), wolf)
    first = service.prepare_turn(STORY, hero, [_dodge(by)], decisions=True)
    records: list[Any] = []
    service.resolve_turn(first, False, _dice((10,)), records)
    hero = _reloaded(hero, records)
    assert dodge.ids(hero)
    bite = _bite(wolf, _ref(hero)).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=True)}
    )
    service = _service(_encounter(hero, wolf), wolf)
    second = service.prepare_turn(STORY, hero, [bite], decisions=True)
    records = []
    service.resolve_turn(second, False, _dice((18, 18), (3,)), records)
    (attack,) = [r for r in records if r.expression]
    assert dodge.SOURCE in json.loads(attack.modifiers_json)["disadvantage_sources"]


def test_one_turn_with_the_dodge_and_a_later_bite_is_admitted() -> None:
    """The Dodge and the wolf's bite in one adjudication: the bite's stated
    sight is admitted at preflight although the Dodge is not yet written."""
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    hero, wolf = _hero(), _creature(hp=40)
    bite = _bite(wolf, _ref(hero)).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=True)}
    )
    service = _service(_hero_first(hero, wolf), wolf)
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    prepared = service.prepare_turn(
        STORY,
        hero,
        [
            _dodge(),
            _edge_proposal(hero, "end"),
            _edge_proposal(wolf, "begin"),
            bite,
        ],
        decisions=True,
    )
    records: list[Any] = []
    service.resolve_turn(prepared, False, _dice((18, 18), (3,)), records)
    (attack,) = [r for r in records if r.expression]
    assert dodge.SOURCE in json.loads(attack.modifiers_json)["disadvantage_sources"]


def test_one_turn_dodge_then_a_bite_without_sight_refuses_before_any_die() -> None:
    """Preflight reads the same-Turn Dodge: a bite at the Dodger with no
    stated sight refuses at prepare_turn, so no die is ever asked for."""
    from tests.pipeline.rpg.test_retaliation import STORY, _service

    hero, wolf = _hero(), _creature(hp=40)
    service = _service(_hero_first(hero, wolf), wolf)
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    with pytest.raises(AdjudicationRefusal) as refused:
        service.prepare_turn(
            STORY,
            hero,
            [
                _dodge(),
                _edge_proposal(hero, "end"),
                _edge_proposal(wolf, "begin"),
                _bite(wolf, _ref(hero)),
            ],
            decisions=True,
        )
    assert refused.value.kind is RefusalKind.MISSING_STATE


def test_the_dodge_ends_when_the_dodgers_next_turn_begins() -> None:
    from tests.pipeline.rpg.test_masteries import _edge

    hero, _ = _dodging()
    (mine,) = dodge.ids(hero)
    holders = {("character", str(hero.subject_id)): hero}
    begun = _edge(hero, "begin", holders, TurnCoordination(next_instance=2))
    assert {"instance_id": mine} in [
        json.loads(e.value_json) for e in begun.sheet_effects
    ]


# -- Patient Defense --------------------------------------------------------


def test_patient_defense_spends_focus_a_bonus_action_and_disengages() -> None:
    monk = _hero("classes.monk", 2)
    before = next(
        c.expended
        for c in monk.stored.state.usage_counters or ()
        if c.counter_id == FOCUS
    )
    hero, record = _dodging(monk, "patient_defense")
    (counter,) = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.target == "usage_counter"
    ]
    assert counter["counter_id"] == FOCUS and counter["expended"] == before + 1
    assert dodge.ids(hero)
    uses = economy.costs(_dodge("patient_defense"), monk, {}, _turn_of(monk))
    assert {u.key for u in uses} == {economy.BONUS_ACTION, economy.DISENGAGED}


def test_a_monk_2s_free_halves_are_bonus_action_grants() -> None:
    from afterworlds.pipeline.rpg import everyday

    monk = _hero("classes.monk", 2)
    grants = everyday.bonus_action_grants(typed_index(), monk.stored.state)
    assert grants == {
        "classes.monk.monks_focus": frozenset({"glossary.disengage", "glossary.dash"})
    }
    early = _hero("classes.monk", 1)
    assert everyday.bonus_action_grants(typed_index(), early.stored.state) == {}


def test_patient_defense_needs_a_monk_with_focus() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(_hero(), "patient_defense")
    assert "Patient Defense" in caught.value.detail


def test_a_dodger_still_moves_patient_defenses_disengage_included() -> None:
    from afterworlds.pipeline.rpg.spatial_turn import price_character

    hero, _ = _dodging()
    priced = price_character(hero)
    assert priced is not None
    assert priced[0].held is None and priced[0].walk_ft > 0


def test_the_save_route_gives_a_dodgers_dexterity_save_advantage() -> None:
    """Through :func:`.saves.prepare`: executed there, not refused as unknown."""
    hero, _ = _dodging()
    dex = saves.prepare(hero, AbilityScore.DEXTERITY, 12, "test")
    assert dodge.SOURCE in dex.advantage_sources
    assert dex.expression == "2d20kh1"
    wis = saves.prepare(hero, AbilityScore.WISDOM, 12, "test")
    assert dodge.SOURCE not in wis.advantage_sources
    lost = saves.prepare(
        _with_condition(hero, ConditionKind.GRAPPLED), AbilityScore.DEXTERITY, 12, "t"
    )
    assert dodge.SOURCE not in lost.advantage_sources
