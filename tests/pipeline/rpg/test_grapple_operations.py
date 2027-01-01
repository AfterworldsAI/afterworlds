"""CRD Issue 15d (#231) M2 P1-04: ending a grapple (``escape_grapple``,
``release_grapple``), the automatic end, and Grapple/Shove as an
Opportunity Attack or a Retaliation (:mod:`.grapple_ops`)."""

from __future__ import annotations

import dataclasses
import json
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import (
    ConditionSourceSight,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg import economy, grapple, grapple_ops, retaliation, service
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg import test_weapon_attacks as attacks_t
from tests.pipeline.rpg.test_grapple import (
    HANDS,
    _character,
    _dice,
    _grappled,
    _on,
    _ref_of,
    untyped,
)
from tests.pipeline.rpg.test_grapple_route import (
    Asking,
    _proposal,
    _resolve,
    _subjects,
    _with_conditions,
    recertified,  # noqa: F401 — the fixture
    wolf,
)


def _end(operation: str, grappled: Any, grappler: Any, skill: str | None = None) -> Any:
    g, r = _ref_of(grappled), _ref_of(grappler)
    return RollProposal.model_validate(
        {
            "check_label": "Escape",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": operation,
            "grapple_end": {
                "grappled": SubjectRef(kind=g.kind, subject_id=g.subject_id),
                "grappler": SubjectRef(kind=r.kind, subject_id=r.subject_id),
                "skill": skill,
            },
        }
    )


def _refused(kind: RefusalKind, call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    return caught.value


def _held_hero(grappler: Any) -> Any:
    return _character(conditions=tuple(_grappled((grappler,))))


def test_untyped_ending_a_grapple_is_refused_by_name() -> None:
    """The no-fallback control (as C27 held it): with the rows untyped the
    binding no longer matches the certified authority, so certification
    refuses before the kernel (whose own refusal is ``test_grapple``'s)."""
    hero = _on(attacks_t._attacker(), untyped())
    foe = _on(attacks_t._creature(), untyped())
    for op in ("escape_grapple", "release_grapple"):
        refusal = _refused(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            lambda o=op: _resolve(hero, _end(o, hero, foe), foe),
        )
        assert op in refusal.detail


@pytest.mark.usefixtures("recertified")
def test_the_heros_escape_check_is_asked_once_and_never_stated() -> None:
    foe = wolf()
    hero = _held_hero(foe)
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _resolve(hero, _end("escape_grapple", hero, foe, "athletics"), foe),
    )
    dice = Asking(20, "acrobatics")
    record = _resolve(hero, _end("escape_grapple", hero, foe), foe, dice=dice)
    (asked,) = dice.asked
    assert asked.decider == ("character", str(hero.subject_id))
    assert [o.option_id for o in asked.options] == ["athletics", "acrobatics"]
    assert dice.rolled == ["1d20"]
    provenance = json.loads(record.modifiers_json)
    assert (provenance["skill"], provenance["skill_chosen_by"]) == (
        "acrobatics",
        "sojourner",
    )
    assert (record.outcome, record.dc) == ("success", 9)
    assert json.loads(record.sheet_effects[0].value_json) == {"instance_id": "g-0"}
    _refused(
        RefusalKind.MISSING_STATE,
        lambda: _resolve(hero, _end("escape_grapple", hero, foe), foe),
    )


@pytest.mark.usefixtures("recertified")
def test_a_frightened_escapee_without_its_typed_qualifier_refuses_before_a_die() -> (
    None
):
    """The escape is the contest check path, which carries the stated source
    sight. Recorded (C28), Frightened's qualifier gives the check
    Disadvantage; with only that qualifier stripped (certified as if, by
    ``recertified``), it refuses before any die."""
    seen = True
    foe = wolf()
    fear = ConditionInstance(
        instance_id="f",
        condition=ConditionKind.FRIGHTENED,
        visibility=ConditionVisibility.VISIBLE,
        referent=_ref_of(foe),
    )
    recorded = _character(conditions=(*_grappled((foe,)), fear))
    hero = _on(
        recorded,
        untyped(
            ("glossary.frightened", "ability_checks_and_attacks_affected"),
            qualifiers_only=True,
        ),
    )
    me, it = _ref_of(hero), _ref_of(foe)
    proposal = _end("escape_grapple", hero, foe).model_copy(
        update={
            "source_sight": (
                ConditionSourceSight(
                    subject=SubjectRef(kind=me.kind, subject_id=me.subject_id),
                    source=SubjectRef(kind=it.kind, subject_id=it.subject_id),
                    in_line_of_sight=seen,
                ),
            )
        }
    )
    dice = Asking(10, "athletics")
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: _resolve(hero, proposal, foe, dice=dice),
    )
    assert dice.rolled == []
    typed = Asking(10, "athletics")
    _resolve(recorded, proposal, foe, dice=typed)
    assert typed.rolled == ["2d20kl1"]


@pytest.mark.usefixtures("recertified")
def test_a_companions_or_creatures_escape_check_is_stated() -> None:
    hero = _character()
    held = _with_conditions(wolf(), _grappled((hero,)))
    _refused(
        RefusalKind.MISSING_STATE,
        lambda: _resolve(hero, _end("escape_grapple", held, hero), held),
    )
    record = _resolve(
        hero, _end("escape_grapple", held, hero, "athletics"), held, dice=_dice(1)
    )
    provenance = json.loads(record.modifiers_json)
    assert (provenance["skill_chosen_by"], record.outcome) == ("gamemaster", "failure")
    assert record.sheet_effects == ()


@pytest.mark.usefixtures("recertified")
def test_a_release_clears_that_grapple_with_no_die() -> None:
    hero = _character()
    held = _with_conditions(wolf(), _grappled((hero,)))
    dice = _dice(1)
    record = _resolve(hero, _end("release_grapple", held, hero), held, dice=dice)
    dice.roll.assert_not_called()
    assert (record.outcome, record.total) == ("undetermined", 0)
    assert json.loads(record.sheet_effects[0].value_json) == {"instance_id": "g-0"}
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _resolve(hero, _end("release_grapple", held, hero, "athletics"), held),
    )


@pytest.mark.usefixtures("recertified")
def test_an_escape_costs_the_escapees_action_on_its_turn_a_release_nothing() -> None:
    foe = wolf()
    hero = _held_hero(foe)
    escape = _end("escape_grapple", hero, foe)
    own = TurnCoordination(
        active=ActiveTurn(subject=_ref_of(hero), instance=2), next_instance=3
    )
    assert [u.key for u in economy.costs(escape, hero, _subjects(foe), own)] == [
        economy.ACTION
    ]
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: economy.costs(escape, hero, _subjects(foe), TurnCoordination()),
    )
    release = _end("release_grapple", foe, hero)
    assert economy.costs(release, hero, _subjects(foe), TurnCoordination()) == []


def _stun(subject: Any) -> SheetEffect:
    ref = _ref_of(subject)
    value = ConditionInstance(
        instance_id="stun",
        condition=ConditionKind.STUNNED,
        visibility=ConditionVisibility.VISIBLE,
    )
    return SheetEffect(
        target="conditions",
        operation="apply_condition",
        value_json=value.model_dump_json(),
        subject_kind=ref.kind,
        subject_id=ref.subject_id,
    )


@pytest.mark.usefixtures("recertified")
def test_a_grapple_ends_when_an_operation_incapacitates_its_grappler() -> None:
    foe, bystander = wolf(), wolf()
    hero = _held_hero(foe)
    ended = grapple_ops.ended((_stun(foe),), hero, _subjects(foe, bystander))
    assert [e.operation for e in ended] == ["apply_condition", "clear_condition"]
    assert json.loads(ended[1].value_json) == {"instance_id": "g-0"}
    # Someone else stunned: the grapple stands.
    same = grapple_ops.ended((_stun(bystander),), hero, _subjects(foe, bystander))
    assert len(same) == 1


def test_untyped_no_automatic_end_is_executed() -> None:
    foe = _on(attacks_t._creature(), untyped())
    hero = _on(attacks_t._attacker(), untyped())
    held = _with_conditions(hero, _grappled((foe,)))
    effects = (_stun(foe),)
    assert grapple_ops.ended(effects, held, _subjects(foe)) == effects


@pytest.mark.usefixtures("recertified")
def test_a_grapple_or_prone_shove_is_an_opportunity_attack_a_push_is_not() -> None:
    hero, foe = _character(), wolf()
    plan = SimpleNamespace(mover=SimpleNamespace(subject_id=foe.subject_id))
    pause = SimpleNamespace(distance_ft=5, reach_ft=5)
    service._check_offer(_proposal(foe), plan, pause, hero)  # type: ignore[arg-type]
    far = SimpleNamespace(distance_ft=10, reach_ft=5)
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: service._check_offer(_proposal(foe), plan, far, hero),  # type: ignore[arg-type]
    )
    push = _proposal(foe, grapple.SHOVE, shove_outcome="push", push_ft=5)
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: service._check_offer(push, plan, pause, hero),  # type: ignore[arg-type]
    )


@pytest.mark.usefixtures("recertified")
def test_a_retaliation_offers_every_typed_unarmed_strike_option() -> None:
    hero, foe = _character(), wolf()

    def sel(option: str, outcome: str | None = None, **kw: Any) -> Any:
        facts = {"shove_outcome": outcome, "push_ft": 5 if outcome == "push" else None}
        return _proposal(foe, option, save_ability=None, **facts, **kw).weapon_attack

    every = [
        sel("damage_option"),
        sel(grapple.SHOVE, "push"),
        sel(grapple.SHOVE, "prone"),
        sel(grapple.GRAPPLE),
    ]
    assert retaliation._incomplete(hero, every) is None
    missing = retaliation._incomplete(hero, every[:3])
    assert missing is not None and "grapple_option" in missing
    assert retaliation._incomplete(hero, [*every, sel(grapple.GRAPPLE)]) == (
        "offers each way to strike back once"
    )
    no_hand = [
        sel("damage_option", hands=HANDS.model_copy(update={"free_hands": 0})),
        sel(grapple.SHOVE, "push"),
        sel(grapple.SHOVE, "prone"),
    ]
    assert retaliation._incomplete(hero, no_hand) is None


@pytest.mark.usefixtures("recertified")
@pytest.mark.parametrize(
    "class_key",
    [
        "classes.barbarian",
        "classes.fighter",
        "classes.monk",
        "classes.paladin",
        "classes.ranger",
        "classes.rogue",
        "classes.wizard",
    ],
)
def test_which_martial_classes_can_escape_at_level_3(class_key: str) -> None:
    """Every class's escape resolves, but a level 3 Fighter's: its check
    refuses as any ability check of a Fighter with no subclass chosen does
    (Remarkable Athlete, ``checks._refuse_contributors``). Not this route's
    to decide. A level 2 Fighter's resolves: Tactical Mind is recorded (C28)."""
    foe = wolf()
    hero = _character(class_key, 3, conditions=tuple(_grappled((foe,))))
    dice = Asking(20, "athletics")
    escape = _end("escape_grapple", hero, foe)
    if class_key == "classes.fighter":
        refusal = _refused(
            RefusalKind.MISSING_STATE, lambda: _resolve(hero, escape, foe, dice=dice)
        )
        assert "remarkable_athlete" in refusal.detail
        two = _character(class_key, 2, conditions=tuple(_grappled((foe,))))
        record = _resolve(two, _end("escape_grapple", two, foe), foe, dice=dice)
        assert record.outcome == "success"
        return
    assert _resolve(hero, escape, foe, dice=dice).outcome == "success"


def _other_character(**state: Any) -> Any:
    me = _character(**state)
    return dataclasses.replace(
        me, stored=dataclasses.replace(me.stored, sheet_id=uuid.uuid4())
    )


def _beside(proposal: Any, hero: Any, subjects: Any) -> Any:
    return hero, subjects


@pytest.mark.usefixtures("recertified")
def test_the_heros_choice_refuses_before_a_die_where_it_cant_be_asked() -> None:
    foe = wolf()
    hero = _held_hero(foe)
    escape = _end("escape_grapple", hero, foe)
    around = _subjects(foe)
    grapple_ops.check_asks([escape], hero, around, True, _beside)
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: grapple_ops.check_asks([escape], hero, around, False, _beside),
    )
    hidden = RollProposal.model_validate(
        {**escape.model_dump(mode="json"), "visibility": "hidden"}
    )
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: grapple_ops.check_asks([hidden], hero, around, True, _beside),
    )
    # The hero as a Grapple's target with no stated save asks; stated, refused
    # elsewhere; a creature's escape the GameMaster states asks nothing.
    attacker = wolf()
    against_hero = _proposal(hero, save_ability=None)
    assert grapple_ops.asks_sojourner(against_hero, attacker, _subjects(hero))  # type: ignore[arg-type]
    held = _with_conditions(wolf(), _grappled((hero,)))
    stated = _end("escape_grapple", held, hero, "athletics")
    grapple_ops.check_asks([stated], hero, _subjects(held), False, _beside)


@pytest.mark.usefixtures("recertified")
def test_a_character_ends_only_its_own_grapple() -> None:
    hero, companion = _character(), _other_character()
    held = _with_conditions(wolf(), _grappled((companion,)))
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _resolve(
            hero, _end("release_grapple", held, companion), held, companion
        ),
    )
    assert "acting character" in refusal.detail
    held_companion = _with_conditions(companion, _grappled((held,)))
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _resolve(
            hero,
            _end("escape_grapple", held_companion, held, "athletics"),
            held,
            held_companion,
        ),
    )


@pytest.mark.usefixtures("recertified")
def test_an_ending_names_its_grapple_only() -> None:
    hero = _character()
    held = _with_conditions(wolf(), _grappled((hero,)))
    release = _end("release_grapple", held, hero)
    mixed = release.model_copy(update={"weapon_attack": _proposal(held).weapon_attack})
    refusal = _refused(
        RefusalKind.INVALID_SELECTION, lambda: _resolve(hero, mixed, held)
    )
    assert "weapon_attack" in refusal.detail


@pytest.mark.usefixtures("recertified")
def test_a_grapple_ends_when_its_grappler_drops_to_0_hit_points() -> None:
    foe = wolf()
    hero = _held_hero(foe)
    ref = _ref_of(foe)
    drop = SheetEffect(
        target="current_hp",
        operation="delta",
        value_json=json.dumps(-foe.stored.state.hit_points.current),
        subject_kind=ref.kind,
        subject_id=ref.subject_id,
    )
    ended = grapple_ops.ended((drop,), hero, _subjects(foe))
    assert [e.operation for e in ended] == ["delta", "clear_condition"]


@pytest.mark.usefixtures("recertified")
def test_one_of_two_grapplers_dropping_ends_only_its_own_grapple() -> None:
    first, second = wolf(), wolf()
    hero = _character(conditions=tuple(_grappled((first, second))))
    ref = _ref_of(first)
    drop = SheetEffect(
        target="current_hp",
        operation="delta",
        value_json=json.dumps(-first.stored.state.hit_points.current),
        subject_kind=ref.kind,
        subject_id=ref.subject_id,
    )
    ended = grapple_ops.ended((drop,), hero, _subjects(first, second))
    cleared = [json.loads(e.value_json) for e in ended if e.operation != "delta"]
    assert cleared == [{"instance_id": "g-0"}]  # the second's g-1 stands


def test_untyped_a_retaliation_still_offers_the_damage_option_alone() -> None:
    hero = _on(attacks_t._attacker(), untyped())
    foe = _on(attacks_t._creature(), untyped())
    damage = _proposal(foe, "damage_option", save_ability=None).weapon_attack
    assert retaliation._incomplete(hero, [damage]) is None
    shove = _proposal(foe, grapple.SHOVE, save_ability=None, shove_outcome="prone")
    assert retaliation._incomplete(hero, [damage, shove.weapon_attack]) is not None
