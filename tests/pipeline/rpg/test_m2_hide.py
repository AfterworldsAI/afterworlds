"""#231 M2 everyday — the Hide action (:mod:`afterworlds.pipeline.rpg.hide`).
The selected release (C28) records the line-of-sight qualifier on
``hide_check``, the ``stop_hiding`` endings and ``search_check``; removing
them in memory still refuses by name.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    SensoryCapabilityFact,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    HideObserver,
    HideSelection,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import hide, vision
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_pending import _entries, with_pending, without_families
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.pipeline.rpg.test_m2_tactical_mind import Silent
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

pytestmark = pytest.mark.usefixtures("recertified")

SEARCH = ("glossary.search", "search_check")


def typed_index() -> AuthorityIndex:
    """The selected release (C28), which records Hide, Search and vision."""
    return selected_index()


def _without(index: AuthorityIndex, record_key: str, component: str) -> AuthorityIndex:
    """*index* with no fact on *component*: the negative control."""
    record = index.records[record_key]
    return dataclasses.replace(
        index,
        records={
            **index.records,
            record_key: dataclasses.replace(
                record,
                components=tuple(
                    (
                        dataclasses.replace(c, facts=())
                        if c.semantic_key == component
                        else c
                    )
                    for c in record.components
                ),
            ),
        },
    )


def _hero(index: AuthorityIndex | None = None, class_key: str = "classes.rogue") -> Any:
    index = index or typed_index()
    return srd_character(legal_character(index, class_key, 1), index=index)


def _wolf() -> Any:
    return dataclasses.replace(_creature(), index=typed_index())


def _sref(subject: Any) -> SubjectRef:
    kind = "character" if isinstance(subject, TurnCharacter) else "creature"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _hide(
    *enemies: Any,
    concealment: str = "heavily_obscured",
    light: str = "darkness",
    **observed: Any,
) -> RollProposal:
    """A hide from *enemies*; each a creature unable to see the hider (C29's
    wolf: Darkvision 60, so 90 ft off in Darkness) unless *observed*
    overrides its observer facts (``sees=None`` etc.)."""
    facts = {"sees": False, "distance_ft": 90, **observed}
    return RollProposal(
        check_label="Hide",
        subsystem_tag="hide",
        visibility=RollVisibility.SHOWN,
        operation="hide",
        hide=HideSelection(
            concealment=concealment,  # type: ignore[arg-type]
            enemies=tuple(_sref(e) for e in enemies),
            hider_light=light,  # type: ignore[arg-type]
            observers=tuple(HideObserver(enemy=_sref(e), **facts) for e in enemies),
        ),
    )


def _take(hero: TurnCharacter, wolf: Any, face: int, **kw: Any) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        _hide(wolf, **kw),
        hero,
        None,
        Silent([face, face]),
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )


def _reloaded(hero: TurnCharacter, record: Any) -> TurnCharacter:
    after = with_effects(hero, list(record.sheet_effects))
    state = type(after.stored.state).model_validate_json(
        after.stored.state.model_dump_json()
    )
    return dataclasses.replace(
        after, stored=dataclasses.replace(after.stored, state=state)
    )


def test_without_its_endings_hide_refuses_by_name() -> None:
    untyped = without_families(selected_index(), "effect_ends_on")
    assert not hide.typed(untyped)
    with pytest.raises(AdjudicationRefusal) as caught:
        _take(_hero(untyped), dataclasses.replace(_creature(), index=untyped), 15)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "line" in caught.value.detail and "sight" in caught.value.detail


def test_the_selected_release_types_it_as_the_candidate() -> None:
    from afterworlds.ingestion.mechanical.representation import EffectEndsOnFact
    from afterworlds.pipeline.rpg.recovery import typed_facts

    index = selected_index()
    assert hide.typed(index)
    (ends,) = [
        e["fact"]["on"]
        for e in _entries()
        if (e["record_key"], e["component_key"]) == (hide.HIDE, "stop_hiding")
    ]
    (held,) = typed_facts(index, hide.HIDE, "stop_hiding", EffectEndsOnFact)
    assert [vision._v(o) for o in held.on] == ends  # noqa: SLF001
    assert "hide" in COMPANION_OPERATIONS


def test_a_success_records_invisible_with_its_total_and_survives_a_reload() -> None:
    hero, wolf = _hero(), _wolf()
    record = _take(hero, wolf, 15)
    assert record.outcome == "success"
    assert record.dc == 15
    hero = _reloaded(hero, record)
    (hidden,) = hide.standing(hero)
    assert hidden.condition is ConditionKind.INVISIBLE
    assert hidden.recorded_check_total == record.total
    assert hidden.source is not None and hidden.source.record_key == hide.HIDE


def test_a_failure_records_nothing() -> None:
    hero, wolf = _hero(), _wolf()
    record = _take(hero, wolf, 1)
    assert record.outcome == "failure"
    assert not [e for e in record.sheet_effects if e.operation == "apply_condition"]


def test_hiding_again_replaces_the_earlier_total() -> None:
    hero, wolf = _hero(), _wolf()
    hero = _reloaded(hero, _take(hero, wolf, 15))
    (first,) = hide.standing(hero)
    hero = _reloaded(hero, _take(hero, wolf, 20))
    (second,) = hide.standing(hero)
    assert second.instance_id != first.instance_id
    assert second.recorded_check_total == first.recorded_check_total + 5


def _hidden_wizard(wolf: Any = None) -> tuple[TurnCharacter, Any]:
    """A wizard hidden from *wolf* (C29's own by default: Darkvision 60, so
    it can't see the Invisible hider)."""
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker

    wizard = dataclasses.replace(_attacker(CLUB), index=typed_index())
    wolf = wolf or _wolf()
    wizard = _reloaded(wizard, _take(wizard, wolf, 20))
    assert hide.standing(wizard)
    return wizard, wolf


def _club(wolf: Any, **facts: Any) -> RollProposal:
    from tests.pipeline.rpg.test_weapon_attacks import _proposal

    return _proposal(wolf, **facts)


@pytest.mark.parametrize("sees", [False, True])
def test_a_hidden_attacker_has_advantage_unless_seen_and_hiding_ends(
    sees: bool,
) -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _dice, _run

    # Computed on C29: only Blindsight in range sees the Invisible hider.
    wizard, wolf = _hidden_wizard(_feeling_wolf() if sees else None)
    record = _run(wizard, wolf, _club(wolf, distance_ft=5), _dice((15, 3), (2,)))
    modifiers = json.loads(record.modifiers_json)
    assert (hide.INVISIBLE_ATTACKS in json.dumps(modifiers)) is not sees
    (hidden,) = hide.standing(wizard)
    assert {"instance_id": hidden.instance_id} in [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "clear_condition"
    ]
    assert not hide.standing(with_effects(wizard, list(record.sheet_effects)))


def _feeling_wolf() -> Any:
    """C29's wolf with Blindsight 10 beside its Darkvision 60 (a boundary
    no real wolf prints)."""
    return _senses_wolf(("darkvision", 60), ("blindsight", 10))


def test_under_prose_senses_a_hidden_attacker_needs_the_targets_sight() -> None:
    """Negative control: where Senses are prose (C27/C28) the target's sight
    of a hidden attacker is the GameMaster's statement."""
    from tests.pipeline.rpg.test_weapon_attacks import _refused

    wizard, wolf = _hidden_wizard(_prose_wolf())
    caught = _refused(RefusalKind.MISSING_STATE, wizard, wolf, _club(wolf))
    assert "target_sees_attacker" in caught.detail


@pytest.mark.parametrize(
    ("selection", "kind"),
    [
        (None, RefusalKind.MISSING_STATE),
        ("self", RefusalKind.INVALID_SELECTION),
    ],
)
def test_refusals_before_any_die(selection: Any, kind: RefusalKind) -> None:
    hero, wolf = _hero(), _wolf()
    proposal = _hide(wolf)
    if selection is None:
        proposal = proposal.model_copy(update={"hide": None})
    else:
        proposal = proposal.model_copy(
            update={
                "hide": HideSelection(
                    concealment="total_cover",
                    enemies=(SubjectRef(kind="character", subject_id=hero.subject_id),),
                    hider_light="bright",
                )
            }
        )
    dice = Silent([])
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            proposal,
            hero,
            None,
            dice,
            False,
            {("creature", str(wolf.subject_id)): wolf},
        )
    assert caught.value.kind is kind
    assert dice.rolled == []


# -- Search -----------------------------------------------------------------


def _search(**fields: Any) -> RollProposal:
    from afterworlds.models.rpg import PerceptionSight

    return RollProposal(
        check_label="Search",
        subsystem_tag="search",
        visibility=RollVisibility.SHOWN,
        operation="search",
        **{
            "ability": "wisdom",
            "difficulty": "medium",
            # Looking into a lit space: no Lightly Obscured (vision typed).
            "perception_sight": PerceptionSight(light="bright"),
            **fields,
        },
    )


def test_the_search_action_is_a_wisdom_check_against_the_set_dc() -> None:
    hero = _hero()
    from afterworlds.models.rpg import PerceptionSight

    lit = PerceptionSight(light="bright")
    record = D20RulesSystemAdapter().resolve_roll(
        _search(skill="perception", perception_sight=lit),
        hero,
        None,
        Silent([10]),
        False,
    )
    assert record.dc == 15 and record.outcome in ("success", "failure")
    assert not record.sheet_effects
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _search(ability="dexterity", skill="stealth"),
            hero,
            None,
            Silent([]),
            False,
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _search(skill="perception"),
            _hero(_without(selected_index(), *SEARCH)),
            None,
            Silent([]),
            False,
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def _find(wolf: Any, hider: TurnCharacter, visibility: RollVisibility) -> RollProposal:
    from afterworlds.models.rpg import FindSelection

    return _search().model_copy(
        update={
            "visibility": visibility,
            "find": FindSelection(
                seeker=SubjectRef(kind="creature", subject_id=wolf.subject_id),
                hider=SubjectRef(kind="character", subject_id=hider.subject_id),
            ),
        }
    )


@pytest.mark.parametrize(("face", "found"), [(20, True), (1, False)])
def test_an_enemy_finds_the_hider_against_its_recorded_total(
    face: int, found: bool
) -> None:
    wizard, wolf = _hidden_wizard()
    dice = Silent([face])
    record = D20RulesSystemAdapter().resolve_roll(
        _find(wolf, wizard, RollVisibility.HIDDEN),
        wizard,
        None,
        dice,
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )
    assert dice.rolled == ["1d20"]
    assert record.outcome == ("success" if found else "failure")
    # The hider's total is never carried as the record's DC.
    assert record.dc is None and "recorded_check_total" not in record.modifiers_json
    assert bool(hide.standing(with_effects(wizard, list(record.sheet_effects)))) is (
        not found
    )


def test_a_find_needs_a_hidden_character_and_a_creature_seeker() -> None:
    hero, wolf = _hero(), _wolf()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _find(wolf, hero, RollVisibility.HIDDEN),
            hero,
            None,
            Silent([]),
            False,
            {("creature", str(wolf.subject_id)): wolf},
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


# -- Delivered Turns --------------------------------------------------------


def test_delivered_turns_hide_reload_then_attack_with_advantage_ends_it() -> None:
    """Two delivered Turns through the pass service: the wizard hides on its
    turn; the sheet reloads from stored JSON; on its next turn its club
    attack (the wolf can't see it) has Invisible's Advantage and ends the
    hiding, which a second reload confirms."""
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _dice

    wizard = dataclasses.replace(_attacker(CLUB), index=typed_index())
    wolf = _wolf()
    service = _service(_hero_first(wizard, wolf), wolf)
    first = service.prepare_turn(STORY, wizard, [_hide(wolf)], decisions=True)
    records: list[Any] = []
    service.resolve_turn(first, False, _dice((20,)), records)
    wizard = _reloaded_all(wizard, records)
    assert hide.standing(wizard)
    service = _service(_hero_first(wizard, wolf), wolf)
    second = service.prepare_turn(
        STORY, wizard, [_club(wolf, target_sees_attacker=False)], decisions=True
    )
    records = []
    service.resolve_turn(second, False, _dice((15, 3), (2,)), records)
    (attack,) = [r for r in records if r.expression]
    assert hide.INVISIBLE_ATTACKS in attack.modifiers_json
    assert not hide.standing(_reloaded_all(wizard, records))


class _NoDice:
    """Dice that fail the test if any die is asked for."""

    def roll(self, expression: str) -> Any:
        raise AssertionError(f"no die is rolled, yet {expression} was asked")


def _stop(reason: str) -> RollProposal:
    return RollProposal(
        check_label="Stops hiding",
        subsystem_tag="hide",
        visibility=RollVisibility.SHOWN,
        operation="hide",
        stop_hiding=reason,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "reason", ["makes_sound_louder_than_whisper", "casts_spell_with_verbal_component"]
)
def test_delivered_turns_hide_reload_then_an_attested_ending_rolls_nothing(
    reason: str,
) -> None:
    """Turn one hides; reload; Turn two the GameMaster attests the hider's
    shout (or Verbal spell): no die, the established no-die record, and the
    hiding gone after a second reload."""
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _dice

    wizard = dataclasses.replace(_attacker(CLUB), index=typed_index())
    wolf = _wolf()
    service = _service(_hero_first(wizard, wolf), wolf)
    first = service.prepare_turn(STORY, wizard, [_hide(wolf)], decisions=True)
    records: list[Any] = []
    service.resolve_turn(first, False, _dice((20,)), records)
    wizard = _reloaded_all(wizard, records)
    assert hide.standing(wizard)
    service = _service(_hero_first(wizard, wolf), wolf)
    second = service.prepare_turn(STORY, wizard, [_stop(reason)], decisions=True)
    records = []
    service.resolve_turn(second, False, _NoDice(), records)
    (ended,) = [r for r in records if json.loads(r.modifiers_json).get("stop_hiding")]
    assert (ended.expression, ended.raw_rolls, ended.total, ended.dc) == (
        "",
        (),
        0,
        None,
    )
    assert ended.outcome == "undetermined"
    assert json.loads(ended.modifiers_json)["stop_hiding"] == reason
    assert not hide.standing(_reloaded_all(wizard, records))


def test_an_attested_ending_needs_a_hidden_character() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _stop("makes_sound_louder_than_whisper"), _hero(), None, _NoDice(), False
        )
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_hidden_hide_roll_keeps_its_success_off_the_sojourners_sheet() -> None:
    hero, wolf = _hero(), _wolf()
    record = D20RulesSystemAdapter().resolve_roll(
        _hide(wolf).model_copy(update={"visibility": RollVisibility.HIDDEN}),
        hero,
        None,
        Silent([20]),
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )
    (hidden,) = hide.standing(_reloaded(hero, record))
    assert hidden.visibility.value == "hidden"


@pytest.mark.parametrize("sees", [False, True])
def test_a_bite_at_a_hidden_character_has_disadvantage_unless_it_sees(
    sees: bool,
) -> None:
    from afterworlds.pipeline.rpg import creature_attacks
    from tests.pipeline.rpg.test_creature_attacks import _bite

    # Computed on C29: only Blindsight in range sees the Invisible hider.
    wizard, wolf = _hidden_wizard(_feeling_wolf() if sees else None)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    near = {"distance_ft": 5}
    aimed = {} if sees else {"target_at_aimed_location": True}
    prepared = creature_attacks.prepare(
        _bite(wolf, wizard, **near, **aimed), wizard, subjects, None
    )
    assert (
        hide.INVISIBLE_ATTACKS in json.dumps(list(prepared.disadvantage_sources))
    ) is not sees
    if not sees:
        # A hidden target is neither seen nor heard: where it is aimed is stated.
        with pytest.raises(AdjudicationRefusal) as unaimed:
            creature_attacks.prepare(
                _bite(wolf, wizard, **near), wizard, subjects, None
            )
        assert "target_at_aimed_location" in unaimed.value.detail
        with pytest.raises(AdjudicationRefusal) as missed:
            creature_attacks.prepare(
                _bite(wolf, wizard, target_at_aimed_location=False, **near),
                wizard,
                subjects,
                None,
            )
        assert missed.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    # Negative control: under prose senses the wolf's sight is stated.
    wizard, prose = _hidden_wizard(_prose_wolf())
    with pytest.raises(AdjudicationRefusal) as caught:
        creature_attacks.prepare(
            _bite(prose, wizard),
            wizard,
            {("creature", str(prose.subject_id)): prose},
            None,
        )
    assert "attacker_sees_target" in caught.value.detail


@pytest.mark.parametrize("face", [20, 2])
def test_one_turn_a_cunning_action_hide_then_an_attack_with_advantage(
    face: int,
) -> None:
    """A Rogue 2 hides with its Cunning Action's Bonus Action, then attacks
    in the same delivered Turn, the wolf computed not to see it; should the
    hide fail, the wolf sees it in bright light and the attack still rolls."""
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _dice

    index = typed_index()  # C28 records Cunning Action's grants
    rogue = srd_character(
        legal_character(index, "classes.rogue", 2), index=index, items=(CLUB,)
    )
    wolf = _wolf()
    hiding = _hide(wolf)
    assert hiding.hide is not None
    hiding = hiding.model_copy(
        update={"hide": hiding.hide.model_copy(update={"by": "bonus_action"})}
    )
    service = _service(_hero_first(rogue, wolf), wolf)
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    # C29: the wolf's sight of the rogue is computed from its printed senses
    # (Darkvision 60 never sees the Invisible), so nothing is stated.
    prepared = service.prepare_turn(
        STORY, rogue, [hiding, _club(wolf, distance_ft=5)], decisions=True
    )
    records: list[Any] = []
    service.resolve_turn(prepared, False, _dice((face, face), (2,)), records)
    hid, attack = [r for r in records if r.expression]
    assert (hid.outcome == "success") is (face == 20)
    assert (hide.INVISIBLE_ATTACKS in attack.modifiers_json) is (face == 20)
    assert not hide.standing(_reloaded_all(rogue, records))


# -- Per-observer sight -----------------------------------------------------


def _seer(*senses: tuple[str, int]) -> TurnCharacter:
    """An enemy character with exactly *senses* recorded."""
    from tests.pipeline.rpg.test_m2_vision import _hero as with_senses

    return with_senses(*senses, index=typed_index())  # type: ignore[no-any-return]


def _try(hero: TurnCharacter, proposal: RollProposal, *others: Any) -> Any:
    dice = Silent([15, 15])
    subjects = {(_sref(o).kind, str(o.subject_id)): o for o in others}
    try:
        record = D20RulesSystemAdapter().resolve_roll(
            proposal, hero, None, dice, False, subjects
        )
    except AdjudicationRefusal as refusal:
        assert dice.rolled == []  # refused before any die
        return refusal
    return record


@pytest.mark.parametrize(
    ("light", "concealment", "facts", "kind", "phrase"),
    [
        # Bright light behind Three-Quarters Cover: the wolf sees the hider.
        ("bright", "three_quarters_cover", {"sees": None}, "invalid", "can see"),
        ("bright", "three_quarters_cover", {"sees": False}, "invalid", "contradicts"),
        # C29: the wolf's printed Darkvision 60 decides Darkness by range.
        (
            "darkness",
            "heavily_obscured",
            {"sees": None, "distance_ft": None},
            "missing",
            "distance",
        ),
        (
            "darkness",
            "heavily_obscured",
            {"sees": None, "distance_ft": 30},
            "invalid",
            "can see",
        ),
        ("darkness", "heavily_obscured", {"sees": True}, "invalid", "contradicts"),
        # Concealment must match the stated light and cover.
        ("bright", "heavily_obscured", {"sees": False}, "invalid", "Heavily"),
        (
            "darkness",
            "three_quarters_cover",
            {"sees": False, "cover": None},
            "missing",
            "cover",
        ),
        ("dim", "total_cover", {"cover": "three_quarters"}, "invalid", "total"),
    ],
)
def test_a_creature_enemy_who_can_or_may_see_the_hider_refuses_before_any_die(
    light: str, concealment: str, facts: dict[str, Any], kind: str, phrase: str
) -> None:
    hero, wolf = _hero(), _wolf()
    if "cover" not in facts and concealment != "heavily_obscured":
        facts = {**facts, "cover": "three_quarters"}
    refusal = _try(
        hero, _hide(wolf, concealment=concealment, light=light, **facts), wolf
    )
    assert isinstance(refusal, AdjudicationRefusal)
    expected = {
        "invalid": RefusalKind.INVALID_SELECTION,
        "missing": RefusalKind.MISSING_STATE,
    }
    assert refusal.kind is expected[kind]
    assert phrase in refusal.detail


@pytest.mark.parametrize(
    ("light", "facts", "phrase"),
    [
        ("darkness", {"sees": None}, "observers"),
        ("heavily_obscured", {"sees": None}, "sees"),
    ],
)
def test_a_prose_senses_binding_still_asks_whether_the_creature_sees(
    light: str, facts: dict[str, Any], phrase: str
) -> None:
    """Negative control (C27/C28 bound Senses as prose): the statement path
    stays for a release that types no stat-block grant."""
    hero, wolf = _hero(), _prose_wolf()
    refusal = _try(hero, _hide(wolf, light=light, distance_ft=None, **facts), wolf)
    assert isinstance(refusal, AdjudicationRefusal)
    assert refusal.kind is RefusalKind.MISSING_STATE and phrase in refusal.detail


def test_total_cover_hides_even_in_bright_light_from_any_creature() -> None:
    hero, wolf = _hero(), _wolf()
    record = _try(
        hero,
        _hide(
            wolf, concealment="total_cover", light="bright", sees=None, cover="total"
        ),
        wolf,
    )
    assert record.outcome == "success"


@pytest.mark.parametrize(
    ("senses", "distance", "facts", "result"),
    [
        ((), 30, {}, "hides"),  # ordinary sight in Darkness sees nothing
        (((vision.DARKVISION, 60),), 30, {}, "can see"),
        (((vision.DARKVISION, 60),), 90, {}, "hides"),  # beyond its range
        (((vision.DARKVISION, 60),), None, {}, "distance"),  # never defaults
        (((vision.DARKVISION, 60),), 30, {"sees": False}, "contradicts"),
        (((vision.BLINDSIGHT, 10),), 10, {}, "can see"),
        (((vision.TRUESIGHT, 120),), 60, {}, "can see"),
    ],
)
def test_a_character_enemys_sight_is_computed_from_its_senses_and_range(
    senses: tuple[tuple[str, int], ...],
    distance: int | None,
    facts: dict[str, Any],
    result: str,
) -> None:
    hero, enemy = _hero(), _seer(*senses)
    proposal = _hide(enemy, light="darkness", sees=None, distance_ft=distance)
    if facts:
        proposal = _hide(enemy, light="darkness", distance_ft=distance, **facts)
    outcome = _try(hero, proposal, enemy)
    if result == "hides":
        assert outcome.outcome == "success"
    else:
        assert isinstance(outcome, AdjudicationRefusal)
        assert result in outcome.detail


def test_opaque_fog_hides_from_truesight_but_not_from_blindsight() -> None:
    hero = _hero()
    truesight, blindsight = _seer((vision.TRUESIGHT, 120)), _seer(
        (vision.BLINDSIGHT, 30)
    )
    fog = {"light": "heavily_obscured", "sees": None, "distance_ft": 20}
    assert _try(hero, _hide(truesight, **fog), truesight).outcome == "success"
    refused = _try(hero, _hide(blindsight, **fog), blindsight)
    assert isinstance(refused, AdjudicationRefusal) and "can see" in refused.detail


def test_a_same_turn_hide_makes_every_later_attack_state_its_sight() -> None:
    """Each side of a later attack: the hider attacking, or attacked."""
    from tests.pipeline.rpg.test_creature_attacks import _bite

    hero, wolf = _hero(), _wolf()
    mine, its = [_hide(wolf)], [_creature_hide(wolf, hero)]
    cases = [
        (mine, _club(wolf), "weapon_attack.target_sees_attacker"),
        (mine, _bite(wolf, hero), "creature_attack.attacker_sees_target"),
        # The hero's own sight is computed; a hidden wolf is aimed at.
        (its, _club(wolf), "weapon_attack.target_at_aimed_location"),
    ]
    for earlier, attack, field in cases:
        with pytest.raises(AdjudicationRefusal) as caught:
            hide.same_turn(attack, earlier, hero)
        assert field in caught.value.detail
    hide.same_turn(_bite(wolf, hero), its, hero)  # the hero's sight: computed
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.same_turn(_club(wolf, target_at_aimed_location=False), its, hero)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    # Blindsight would decide whether the hidden wolf is seen: its range
    # needs the distance before the hide's die.
    keen = _seer((vision.BLINDSIGHT, 10))
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.same_turn(
            _club(wolf, target_at_aimed_location=True),
            [_creature_hide(wolf, keen)],
            keen,
        )
    assert "weapon_attack.distance_ft" in caught.value.detail
    hide.same_turn(_club(wolf), [], hero)  # no hide: nothing asked
    hide.same_turn(_club(wolf, target_sees_attacker=False), mine, hero)
    # A companion's hide: the hero's own attack is not the hider's; the
    # companion's attack, and a bite at the companion, are.
    pal = _seer()
    theirs = [_hide(wolf).model_copy(update={"actor": _sref(pal)})]
    hide.same_turn(_club(wolf), theirs, hero)
    for attack, field in [
        (
            _club(wolf).model_copy(update={"actor": _sref(pal)}),
            "weapon_attack.target_sees_attacker",
        ),
        (_bite(wolf, pal), "creature_attack.attacker_sees_target"),
    ]:
        with pytest.raises(AdjudicationRefusal) as caught:
            hide.same_turn(attack, theirs, hero)
        assert field in caught.value.detail


def test_the_map_refuses_a_stated_cover_or_distance_it_contradicts() -> None:
    """A wall between them screens every line (Total Cover); an open floor
    screens none. A clear line is never read as sight."""
    from afterworlds.pipeline.rpg.aura_reach import _GENERIC
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    hero, wolf = _hero(), _wolf()

    def check(cover: str, distance: int, *, wall: bool, hidden: bool = False) -> Any:
        snap = _snap(
            _token(hero, (0, 1)),
            _token(wolf, (5, 1), hidden=hidden),
            wall=3 if wall else None,
        )
        proposal = _hide(wolf, concealment="total_cover", cover=cover)
        proposal = proposal.model_copy(
            update={
                "hide": proposal.hide.model_copy(  # type: ignore[union-attr]
                    update={
                        "observers": (
                            HideObserver(
                                enemy=_sref(wolf), cover=cover, distance_ft=distance
                            ),
                        )
                    }
                )
            }
        )
        try:
            hide.check_map(proposal, hero, [wolf], _placement(snap))
        except AdjudicationRefusal as refusal:
            return refusal.detail
        return None

    assert check("total", 25, wall=True) is None
    assert "cover" in check("total", 25, wall=False)  # an open line
    assert "cover" in check("three_quarters", 25, wall=True)  # all screened
    assert "25 feet" in check("total", 30, wall=True)
    assert check("total", 25, wall=False, hidden=True) == _GENERIC


# -- A creature hides -------------------------------------------------------


def _mine(subject: Any, record: Any) -> Any:
    return with_effects(
        subject,
        [e for e in record.sheet_effects if e.subject_id == subject.subject_id],
    )


def _creature_hide(wolf: Any, hero: TurnCharacter) -> RollProposal:
    proposal = _hide(hero, sees=None, distance_ft=30)
    assert proposal.hide is not None
    return proposal.model_copy(
        update={
            "visibility": RollVisibility.HIDDEN,
            "hide": proposal.hide.model_copy(update={"hider": _sref(wolf)}),
        }
    )


def test_a_creature_hides_hidden_then_its_attack_has_advantage_and_ends_it() -> None:
    from afterworlds.pipeline.rpg import creature_attacks
    from tests.pipeline.rpg.test_creature_attacks import _bite

    hero, wolf = _seer(), _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    record = D20RulesSystemAdapter().resolve_roll(
        _creature_hide(wolf, hero), hero, None, Silent([20]), False, subjects
    )
    assert record.source == "hidden" and record.dc == 15
    assert record.outcome == "success"
    wolf = _mine(wolf, record)
    (hidden,) = hide.standing(wolf)
    assert hidden.visibility.value == "hidden"
    assert hidden.recorded_check_total == record.total
    # The hero's sheet is untouched: nothing reveals the hiding.
    assert all(e.subject_id == wolf.subject_id for e in record.sheet_effects)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    prepared = creature_attacks.prepare(
        _bite(wolf, hero, target_sees_attacker=False), hero, subjects, None
    )
    assert hide.INVISIBLE_ATTACKS in prepared.advantage_sources
    # The hero's sight is computed from its senses: no statement needed, and
    # a stated one never overrides it.
    for stated in ({}, {"target_sees_attacker": True}):
        computed = creature_attacks.prepare(
            _bite(wolf, hero, **stated), hero, subjects, None
        )
        assert hide.INVISIBLE_ATTACKS in computed.advantage_sources
        assert computed.sight is not None
        assert computed.sight["target"]["sees"] is False
    effects = D20RulesSystemAdapter().preview_effects(
        _bite(wolf, hero, target_sees_attacker=False), hero, subjects, None
    )
    assert not hide.standing(with_effects(wolf, list(effects)))


def test_a_creature_hide_must_be_rolled_hidden() -> None:
    hero, wolf = _seer(), _wolf()
    proposal = _creature_hide(wolf, hero).model_copy(
        update={"visibility": RollVisibility.SHOWN}
    )
    refusal = _try(hero, proposal, wolf)
    assert isinstance(refusal, AdjudicationRefusal)
    assert refusal.kind is RefusalKind.INVALID_SELECTION


def test_a_darkvision_hero_sees_the_wolf_so_it_cannot_hide() -> None:
    hero, wolf = _seer((vision.DARKVISION, 60)), _wolf()
    refusal = _try(hero, _creature_hide(wolf, hero), wolf)
    assert isinstance(refusal, AdjudicationRefusal) and "can see" in refusal.detail


@pytest.mark.parametrize(("face", "found"), [(20, True), (1, False)])
def test_the_hero_searches_for_the_hidden_wolf_with_no_dc_shown(
    face: int, found: bool
) -> None:
    from afterworlds.models.rpg import FindSelection

    hero, wolf = _seer(), _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    wolf = _mine(
        wolf,
        D20RulesSystemAdapter().resolve_roll(
            _creature_hide(wolf, hero), hero, None, Silent([11]), False, subjects
        ),
    )
    assert hide.standing(wolf)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    dice = Silent([face])
    record = D20RulesSystemAdapter().resolve_roll(
        _search().model_copy(
            update={
                "find": FindSelection(seeker=_sref(hero), hider=_sref(wolf)),
                "ability": None,
                "difficulty": None,
            }
        ),
        hero,
        None,
        dice,
        False,
        subjects,
    )
    assert dice.rolled == ["1d20"]
    assert record.outcome == ("success" if found else "failure")
    assert record.dc is None and "recorded_check_total" not in record.modifiers_json
    assert bool(hide.standing(_mine(wolf, record))) is not found


def test_delivered_turn_a_companion_hides_on_its_own_sheet() -> None:
    """On the companion's turn the GameMaster has it hide: its own sheet
    records the hiding (surviving a reload); the hero's records nothing."""
    from afterworlds.models.dnd5e_state import ZeroHitPointTreatment
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _dice

    hero, wolf = _hero(), _wolf()
    companion = dataclasses.replace(
        _attacker(CLUB),
        index=typed_index(),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="character"),
    )
    service = _service(_hero_first(companion, wolf), wolf, companion)  # type: ignore[arg-type]
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    hiding = _hide(wolf).model_copy(update={"actor": _sref(companion)})
    prepared = service.prepare_turn(STORY, hero, [hiding], decisions=True)
    records: list[Any] = []
    service.resolve_turn(prepared, False, _dice((20,)), records)
    (hid,) = [r for r in records if r.expression]
    assert hid.outcome == "success"
    assert hide.standing(_reloaded(companion, _only(companion, hid)))
    assert not hide.standing(_reloaded(hero, _only(hero, hid)))


def _only(subject: Any, record: Any) -> Any:
    return record.model_copy(
        update={
            "sheet_effects": tuple(
                e for e in record.sheet_effects if e.subject_id == subject.subject_id
            )
        }
    )


def test_a_hidden_hide_applies_primal_knowledges_stored_preference() -> None:
    """A raging Barbarian 3 opted Stealth into Strength at gain: its hidden
    Hide never asks, and rolls Strength with Rage's Advantage."""
    from afterworlds.ingestion.mechanical.representation import Skill
    from tests.pipeline.rpg.test_rage import _Deciding, _rage_effect, _with_state
    from tests.services.dnd5e_state.test_primal_hidden_preference import _barbarian_3

    state = _barbarian_3().model_copy(
        update={"primal_strength_skills": (Skill.STEALTH,)}
    )
    barbarian = srd_character(state, index=typed_index())
    barbarian = _with_state(barbarian, active_effects=(_rage_effect(barbarian),))
    wolf = _wolf()
    dice = _Deciding("dexterity", 6, 14)
    record = D20RulesSystemAdapter().resolve_roll(
        _hide(wolf).model_copy(update={"visibility": RollVisibility.HIDDEN}),
        barbarian,
        None,
        dice,
        False,
        {("creature", str(wolf.subject_id)): wolf},
    )
    assert dice.asked == []
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["ability_chosen_by"] == "standing_preference"
    assert dice.rolled == ["2d20kh1"]


def _reloaded_all(hero: TurnCharacter, records: list[Any]) -> TurnCharacter:
    from tests.pipeline.rpg.test_m2_dodge import _reloaded as reload

    return reload(hero, records)  # type: ignore[no-any-return]


# -- Attack sight, both ways ------------------------------------------------


def _wizard(*senses: tuple[str, int], **state: Any) -> TurnCharacter:
    """A Wizard 3 holding a Club, with exactly *senses* recorded."""
    from afterworlds.models.dnd5e_state import GrantSource, SenseGrant
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker

    grants = tuple(
        SenseGrant(sense_record_key=k, range_feet=r, source=GrantSource(record_key=k))
        for k, r in senses
    )
    return dataclasses.replace(
        _attacker(CLUB, senses=grants, **state), index=typed_index()
    )


def _swing(attacker: TurnCharacter, wolf: Any, **facts: Any) -> Any:
    from afterworlds.pipeline.rpg import attacks

    subjects = {("creature", str(wolf.subject_id)): wolf}
    return attacks.prepare(_club(wolf, **facts), attacker, subjects, None)


def _sources(prepared: Any) -> tuple[str, str]:
    return (
        json.dumps(list(prepared.advantage_sources)),
        json.dumps(list(prepared.disadvantage_sources)),
    )


def test_an_attack_into_darkness_is_judged_on_each_sides_senses() -> None:
    wolf = _wolf()
    dark = {"target_light": "darkness", "distance_ft": 10}
    # Ordinary sight: the wolf in Darkness is unseen (Disadvantage); the
    # wizard, lit, is seen by it (no Advantage). Heard, so nothing aimed.
    plain = _swing(_wizard(), wolf, **dark)
    advantage, disadvantage = _sources(plain)
    assert "play.combat/unseen_target" in disadvantage
    assert "unseen_attacker" not in advantage
    assert plain.sight["attacker"]["sees"] is False
    # Darkvision in range sees it, in gray.
    keen = _swing(_wizard((vision.DARKVISION, 60)), wolf, **dark)
    assert "unseen_target" not in _sources(keen)[1]
    side = keen.sight["attacker"]
    assert (side["sees"], side["by"], side["gray"]) == (True, vision.DARKVISION, True)
    assert side["observer"]["kind"] == "character"
    # Its range needs the distance: never defaulted to seen.
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(_wizard((vision.DARKVISION, 60)), wolf, target_light="darkness")
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # The wizard in Darkness: C29's wolf (Darkvision 60) needs the distance;
    # beyond its range it is computed blind (Advantage), never asked.
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(_wizard(), wolf, attacker_light="darkness")
    assert "distance" in caught.value.detail
    far = _swing(_wizard(), wolf, attacker_light="darkness", distance_ft=90)
    assert "play.combat/unseen_attacker" in _sources(far)[0]
    assert far.sight["target"]["by"] != "gamemaster"
    # Negative control: under prose senses its sight is the statement.
    prose = _prose_wolf()
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(_wizard(), prose, attacker_light="darkness")
    assert "target_sees_attacker" in caught.value.detail
    unseen = _swing(
        _wizard(), prose, attacker_light="darkness", target_sees_attacker=False
    )
    assert "play.combat/unseen_attacker" in _sources(unseen)[0]
    assert unseen.sight["target"]["by"] == "gamemaster"


def test_blinded_or_deafened_attackers_target_by_hearing_or_aim() -> None:
    from tests.pipeline.rpg.test_m2_dodge import _with_condition

    wolf = _wolf()
    blind = _with_condition(_wizard(), ConditionKind.BLINDED)
    # Typed vision decides a Blinded attacker's sight; heard, it still rolls.
    assert "unseen_target" in _sources(_swing(blind, wolf, distance_ft=5))[1]
    deaf = _with_condition(_wizard(), ConditionKind.DEAFENED)
    # Unseen and unheard: where it is aimed is stated, a wrong guess narrated.
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(deaf, wolf, target_light="darkness", distance_ft=5)
    assert "target_at_aimed_location" in caught.value.detail
    aimed = _swing(
        deaf,
        wolf,
        target_light="darkness",
        distance_ft=5,
        target_at_aimed_location=True,
    )
    assert "unseen_target" in _sources(aimed)[1]
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(
            deaf,
            wolf,
            target_light="darkness",
            distance_ft=5,
            target_at_aimed_location=False,
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    # Lit, the deaf wizard sees it: nothing aimed.
    _swing(deaf, wolf, distance_ft=5)


def test_the_writer_is_told_gray_only_for_darkvision_in_darkness() -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _dice, _run

    wolf = _wolf()
    adapter = D20RulesSystemAdapter()

    def told(wizard: TurnCharacter, light: str, actor: bool = True) -> str:
        record = _run(
            wizard,
            wolf,
            _club(wolf, target_light=light, distance_ft=10),
            _dice((15, 15), (2,)),
        )
        view = adapter.to_writer_view(record, wizard.subject_id if actor else None)
        return view.player_facing_summary

    keen = _wizard((vision.DARKVISION, 60))
    assert "shades of gray" in told(keen, "darkness")
    assert "shades of gray" not in told(keen, "dim")
    # Any character's Darkvision (a companion's too), whoever the hero is.
    assert "shades of gray" in told(keen, "darkness", actor=False)
    assert "shades of gray" not in told(_wizard((vision.TRUESIGHT, 60)), "darkness")


def test_the_map_refuses_an_attacks_stated_distance_it_measures_otherwise() -> None:
    from afterworlds.pipeline.rpg.aura_reach import _GENERIC
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    hero, wolf = _wizard(), _wolf()

    def check(distance: int, hidden: bool = False) -> str | None:
        snap = _snap(_token(hero, (0, 1)), _token(wolf, (5, 1), hidden=hidden))
        try:
            vision.check_map(
                _club(wolf, distance_ft=distance), hero, [wolf], _placement(snap)
            )
        except AdjudicationRefusal as refusal:
            return refusal.detail
        return None

    assert check(25) is None
    assert "25 feet" in (check(30) or "")
    assert check(30, hidden=True) == _GENERIC


def test_a_raging_hidden_barbarians_attack_extends_rage_and_ends_hiding() -> None:
    """Rage and hiding are independent: the attack roll from hiding has
    Advantage, extends the elected Rage, and ends the hiding after it."""
    from tests.pipeline.rpg.test_rage_combat import (
        _ATTACK_ROLL,
        _attack,
        _Dice,
        _elected,
        _rage_effects,
        _raging,
        _turn_of,
    )

    wolf = _wolf()
    barbarian = _elected(_raging(index=typed_index()), _ATTACK_ROLL)
    barbarian = _reloaded(barbarian, _take(barbarian, wolf, 20))
    assert hide.standing(barbarian)
    record = _attack(
        barbarian,
        _Dice(15),
        _turn_of(barbarian),
        wolf=wolf,
        target_sees_attacker=False,
    )
    assert hide.INVISIBLE_ATTACKS in record.modifiers_json
    assert _rage_effects(record)
    assert not hide.standing(_reloaded(barbarian, record))


# -- Perception sight, companions, carried light, the map -------------------


def _look(hero: TurnCharacter, **sight: Any) -> Any:
    from afterworlds.models.rpg import PerceptionSight
    from afterworlds.pipeline.rpg import checks

    return checks.prepare(
        RollProposal(
            check_label="Perception",
            subsystem_tag="check",
            visibility=RollVisibility.SHOWN,
            operation="difficulty_check",
            ability="wisdom",
            skill="perception",
            difficulty="medium",
            perception_sight=PerceptionSight(**sight) if sight else None,
        ),
        hero,
    )


def test_a_perception_check_into_dim_light_has_disadvantage_unless_seen_clearly() -> (
    None
):
    plain, keen = _wizard(), _wizard((vision.DARKVISION, 60))
    assert vision.LIGHTLY_OBSCURED in _look(plain, light="dim").disadvantage_sources
    assert not _look(keen, light="dim", distance_ft=30).disadvantage_sources
    # Darkvision sees Darkness as Dim Light: Lightly Obscured to it.
    assert vision.LIGHTLY_OBSCURED in (
        _look(keen, light="darkness", distance_ft=30).disadvantage_sources
    )
    assert not _look(plain, light="bright").disadvantage_sources
    assert not _look(plain, light=None).disadvantage_sources  # listening
    with pytest.raises(AdjudicationRefusal) as caught:
        _look(plain)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    with pytest.raises(AdjudicationRefusal) as caught:
        _look(plain, light="darkness")  # it can't see there at all
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    with pytest.raises(AdjudicationRefusal) as caught:
        _look(keen, light="darkness")  # its range needs the distance
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_without_light_levels_no_perception_sight_is_asked() -> None:
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker

    unlit = without_families(selected_index(), "light_level")
    hero = dataclasses.replace(_attacker(CLUB), index=unlit)
    assert not _look(hero).disadvantage_sources


def test_a_companions_blindsight_asks_the_distance_before_a_same_turn_hide() -> None:
    hero, wolf = _hero(), _wolf()
    pal = _seer((vision.BLINDSIGHT, 10))
    swing = _club(wolf, target_at_aimed_location=True).model_copy(
        update={"actor": _sref(pal)}
    )
    earlier = [_creature_hide(wolf, hero)]
    hide.same_turn(swing, earlier, hero)  # the companion's sheet unread
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.same_turn(swing, earlier, hero, [pal, wolf])
    assert "weapon_attack.distance_ft" in caught.value.detail


def test_a_burning_torch_refuses_a_darker_stated_light_at_its_holders_space() -> None:
    from tests.pipeline.rpg.test_m2_light import GEAR, TORCH, _gear, _op
    from tests.pipeline.rpg.test_m2_light import _hero as holder
    from tests.pipeline.rpg.test_m2_light import _run as act

    torch, box = _gear(*TORCH), _gear(GEAR, "tinderbox")
    hero = holder(torch, box, index=typed_index())  # C28 types the gear's light
    vision.check_own_light(hero, "darkness", "attacker_light")  # unlit
    hero, _ = act(hero, _op(torch, "light", tinderbox_item_id=box.item_id))
    for stated in ("darkness", "dim"):
        with pytest.raises(AdjudicationRefusal) as caught:
            vision.check_own_light(hero, stated, "attacker_light")
        assert caught.value.kind is RefusalKind.INVALID_SELECTION
    for stated in ("bright", "magical_darkness", "heavily_obscured"):
        vision.check_own_light(hero, stated, "attacker_light")


def test_the_map_supplies_an_unstated_distance_and_never_a_hidden_one() -> None:
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    keen, wolf = _wizard((vision.DARKVISION, 60)), _wolf()

    def filled(proposal: RollProposal, hidden: bool = False) -> RollProposal:
        snap = _snap(_token(keen, (0, 1)), _token(wolf, (5, 1), hidden=hidden))
        return vision.with_map_distance(proposal, keen, [wolf], _placement(snap))

    swing = filled(_club(wolf, target_light="darkness"))
    assert swing.weapon_attack is not None and swing.weapon_attack.distance_ft == 25
    stated = filled(_club(wolf, distance_ft=30))
    assert stated.weapon_attack is not None
    assert stated.weapon_attack.distance_ft == 30  # stated: the check judges it
    unfilled = filled(_club(wolf), hidden=True)
    assert unfilled.weapon_attack is not None
    assert unfilled.weapon_attack.distance_ft is None
    seen = filled(_hide(wolf, sees=None, distance_ft=None))
    assert seen.hide is not None and seen.hide.observers[0].distance_ft == 25


def test_a_delivered_turn_measures_the_distance_and_tells_the_writer_gray() -> None:
    """On a placed scene the Darkvision wizard's attack into Darkness gets
    its distance from the map, rolls without the unseen Disadvantage, and
    the Writer is told gray; a wrong stated distance refuses before a die."""
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service
    from tests.pipeline.rpg.test_weapon_attacks import _dice

    keen, wolf = _wizard((vision.DARKVISION, 60)), _wolf()
    placement = _placement(_snap(_token(keen, (0, 1)), _token(wolf, (5, 1))))
    service = _service(_hero_first(keen, wolf), wolf)
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    with pytest.raises(AdjudicationRefusal) as caught:
        service.prepare_turn(
            STORY,
            keen,
            [_club(wolf, target_light="darkness", distance_ft=10)],
            decisions=True,
            placement=placement,
        )
    assert "25 feet" in caught.value.detail
    prepared = service.prepare_turn(
        STORY,
        keen,
        [_club(wolf, target_light="darkness")],
        decisions=True,
        placement=placement,
    )
    records: list[Any] = []
    views = service.resolve_turn(prepared, False, _dice((15, 15), (2,)), records)
    (attack,) = [r for r in records if r.expression]
    sight = json.loads(attack.modifiers_json)["sight"]
    assert sight["attacker"]["by"] == vision.DARKVISION
    assert "unseen_target" not in attack.modifiers_json
    assert any("shades of gray" in v.player_facing_summary for v in views)


# -- Printed creature senses (C29 seam), Passive Perception, finds by sight --


def _header_of(index: AuthorityIndex, record_key: str) -> tuple[str, str]:
    """*record_key*'s stat-block header: the component typing its XP."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureExperiencePointsFact,
    )

    record = index.record(record_key)
    assert record is not None
    (component,) = [
        c.semantic_key
        for c in record.components
        if any(isinstance(f.fact, CreatureExperiencePointsFact) for f in c.facts)
    ]
    return record_key, component


def _without_grants(index: AuthorityIndex, *keys: str) -> AuthorityIndex:
    """*index* without the printed Senses grants on the stat-block headers of
    *keys* (every stat block when none is named)."""
    keys = keys or tuple(k for k in index.records if vision._header(index, k))
    records = dict(index.records)
    for key in keys:
        _, header = _header_of(index, key)
        record = records[key]
        records[key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        facts=tuple(f for f in c.facts if not vision._grant(f.fact)),
                    )
                    if c.semantic_key == header
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def _prose_wolf() -> Any:
    """Negative control: the wolf under a binding that types no stat-block
    Senses line (as C27 and C28 bound them, prose)."""
    return dataclasses.replace(_wolf(), index=_without_grants(typed_index()))


def _grants(*senses: tuple[str, int], unimpeded: bool = False) -> list[Any]:
    from afterworlds.ingestion.mechanical.representation import Sense

    return [
        SensoryCapabilityFact(
            sense=Sense(s),
            can_perceive=True,
            range_feet=r,
            unimpeded_by_magical_darkness=unimpeded and s == "darkvision",
        )
        for s, r in senses
    ]


def _senses_wolf(*senses: tuple[str, int], unimpeded: bool = False) -> Any:
    """The wolf with exactly *senses* printed on its stat block's header in
    place of C29's own (Darkvision 60): a boundary the real blocks lack."""
    from afterworlds.pipeline.rpg.defense import template

    wolf = _wolf()
    bare = _without_grants(typed_index(), template(wolf))
    header = _header_of(bare, template(wolf))
    index = with_pending(bare, {header: _grants(*senses, unimpeded=unimpeded)})
    return dataclasses.replace(wolf, index=index)


def _as_block(creature: Any, record_key: str) -> Any:
    """*creature* read as C29's stat block *record_key* (its printed senses)."""
    state = creature.stored.state.model_copy(update={"template_record_key": record_key})
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _plain_wolf_in_c29() -> Any:
    """The wolf read as a real C29 stat block printing no named sense (one of
    the 79: Passive Perception only)."""
    index = typed_index()
    plain = next(
        k
        for k in index.records
        if vision._header(index, k) is not None
        and not [f for f in vision._header(index, k) or () if vision._grant(f)]
    )
    return _as_block(_wolf(), plain)


def test_a_creatures_typed_printed_senses_decide_its_sight() -> None:
    assert vision.creature_senses(_prose_wolf()) is None  # prose: stays stated
    wolf = _wolf()  # C29's own wolf: Darkvision 60 ft
    assert vision.creature_senses(wolf) == ((vision.DARKVISION, 60),)
    dark = vision.sees(wolf, light="darkness", distance_ft=30)
    assert (dark.sees, dark.by, dark.gray) == (True, vision.DARKVISION, True)
    # Beyond its range, computed unseen: no other printed sense sees there.
    assert not vision.sees(wolf, light="darkness", distance_ft=90).sees
    assert vision.sees(wolf, light="dim", distance_ft=30).lightly_obscured is False
    # Tremorsense is printed but is no sight.
    tremor = _senses_wolf(("tremorsense", 30))
    assert not vision.sees(tremor, light="darkness", distance_ft=10).sees


def _hidden_wolf(hero: TurnCharacter, face: int = 11) -> tuple[Any, int]:
    wolf = _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    record = D20RulesSystemAdapter().resolve_roll(
        _creature_hide(wolf, hero), hero, None, Silent([face]), False, subjects
    )
    return _mine(wolf, record), record.total


def _finding(hero: TurnCharacter, wolf: Any, **sel: Any) -> RollProposal:
    from afterworlds.models.rpg import FindSelection, PerceptionSight

    sight = sel.pop("light", "bright")
    return _search().model_copy(
        update={
            "find": FindSelection(seeker=_sref(hero), hider=_sref(wolf), **sel),
            "ability": None,
            "difficulty": None,
            "visibility": RollVisibility.HIDDEN,
            "perception_sight": PerceptionSight(light=sight, distance_ft=20),
        }
    )


@pytest.mark.parametrize("face", [11, 20])
def test_passive_perception_notices_a_hidden_wolf_without_a_die(face: int) -> None:
    hero = _seer()
    wolf, total = _hidden_wolf(hero, face)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    proposal = _finding(hero, wolf, passive=True)
    _, _, _, check = hide.prepare_find(proposal, hero, subjects)
    passive = hide.passive_perception(check)
    assert passive == 10 + check.modifier  # no edge either way
    dice = Silent([])
    record = D20RulesSystemAdapter().resolve_roll(
        proposal, hero, None, dice, False, subjects
    )
    assert dice.rolled == [] and record.expression == "" and record.raw_rolls == ()
    assert record.total == passive and json.loads(record.modifiers_json)["passive"]
    found = passive >= total
    assert record.outcome == ("success" if found else "failure")
    assert bool(hide.standing(_mine(wolf, record))) is not found


def test_a_find_into_dim_light_has_disadvantage_and_passive_minus_five() -> None:
    hero = _seer()
    wolf, _ = _hidden_wolf(hero)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    _, _, _, lit = hide.prepare_find(_finding(hero, wolf), hero, subjects)
    _, _, _, dim = hide.prepare_find(_finding(hero, wolf, light="dim"), hero, subjects)
    assert vision.LIGHTLY_OBSCURED in dim.disadvantage_sources
    assert hide.passive_perception(dim) == hide.passive_perception(lit) - 5
    # C29's wolf: its Darkvision lifts Dim Light within 60 ft (20 here).
    sight = _finding(hero, wolf, light="dim").perception_sight
    assert vision.perception_sources(_wolf(), sight) == ()
    # Negative control: under prose senses its Darkvision would decide.
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.perception_sources(_prose_wolf(), sight)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_a_passive_find_must_be_hidden_and_never_uses_a_help() -> None:
    from types import SimpleNamespace

    from afterworlds.pipeline.rpg.everyday import HELP

    hero = _seer()
    wolf, _ = _hidden_wolf(hero)
    subjects = {("creature", str(wolf.subject_id)): wolf}
    shown = _finding(hero, wolf, passive=True).model_copy(
        update={"visibility": RollVisibility.SHOWN}
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        hide.prepare_find(shown, hero, subjects)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    helped = SimpleNamespace(
        advantage_sources=(HELP,), disadvantage_sources=(), modifier=3
    )
    assert hide.passive_perception(helped) == 13


def test_typed_creature_senses_judge_attacks_and_hides_without_statements() -> None:
    hero = _wizard()
    wolf = _senses_wolf(("darkvision", 60))
    # The wizard in Darkness, 10 ft off: the wolf's Darkvision sees it.
    sight = vision.attack_sight(
        hero,
        wolf,
        attacker_light="darkness",
        target_light="bright",
        distance_ft=10,
        attacker_sees_target=None,
        target_sees_attacker=None,
        target_at_aimed_location=None,
    )
    assert sight is not None and sight.target_sees and not sight.advantage
    # Typed senses need the distance; never the statement's fallback.
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.attack_sight(
            hero,
            wolf,
            attacker_light="darkness",
            target_light="bright",
            distance_ft=None,
            attacker_sees_target=None,
            target_sees_attacker=False,
            target_at_aimed_location=None,
        )
    assert "distance" in caught.value.detail
    subjects = {("creature", str(wolf.subject_id)): wolf}
    near = _try(_hero(), _hide(wolf, sees=None, distance_ft=30), wolf)
    assert isinstance(near, AdjudicationRefusal) and "can see" in near.detail
    far = D20RulesSystemAdapter().resolve_roll(
        _hide(wolf, sees=None, distance_ft=90),
        _hero(),
        None,
        Silent([15, 15]),
        False,
        subjects,
    )
    assert far.outcome == "success"


def test_a_carried_torch_lights_the_other_subjects_space_within_its_radii() -> None:
    from tests.pipeline.rpg.test_m2_light import GEAR, TORCH, _gear, _op
    from tests.pipeline.rpg.test_m2_light import _hero as holder
    from tests.pipeline.rpg.test_m2_light import _run as act

    torch, box = _gear(*TORCH), _gear(GEAR, "tinderbox")
    hero = holder(torch, box, index=typed_index())
    hero, _ = act(hero, _op(torch, "light", tinderbox_item_id=box.item_id))
    wolf = _wolf()

    def swing(target_light: str, distance: int) -> Any:
        return vision.attack_sight(
            hero,
            wolf,
            attacker_light="bright",
            target_light=target_light,  # type: ignore[arg-type]
            distance_ft=distance,
            attacker_sees_target=None,
            target_sees_attacker=None,
            target_at_aimed_location=None,
        )

    for light, distance in (("darkness", 10), ("dim", 20), ("darkness", 40)):
        with pytest.raises(AdjudicationRefusal) as caught:
            swing(light, distance)
        assert caught.value.kind is RefusalKind.INVALID_SELECTION
    swing("dim", 30)  # Dim Light beyond the 20 feet of Bright
    swing("darkness", 50)  # beyond both radii


def test_a_delivered_turn_notices_the_hidden_wolf_passively() -> None:
    """The hero's Turn: a hidden passive find, no die and no action; the
    wolf found (its hiding cleared) when the passive reaches its total."""
    from tests.pipeline.rpg.test_m2_dodge import _hero_first
    from tests.pipeline.rpg.test_retaliation import STORY, _service

    hero = _seer()
    wolf, total = _hidden_wolf(hero)
    service = _service(_hero_first(hero, wolf), wolf)
    service._bounded_loader = lambda _story, _ref: []  # noqa: SLF001 - edge reader
    prepared = service.prepare_turn(
        STORY, hero, [_finding(hero, wolf, passive=True)], decisions=True
    )
    records: list[Any] = []
    dice = Silent([])
    service.resolve_turn(prepared, False, dice, records)
    (noticed,) = [r for r in records if json.loads(r.modifiers_json).get("passive")]
    assert dice.rolled == [] and noticed.expression == ""
    found = noticed.total >= total
    assert noticed.outcome == ("success" if found else "failure")
    assert bool(hide.standing(_mine(wolf, noticed))) is not found


# -- C29 completeness, Tremorsense, fog, carried and sacred light ------------


def test_a_c29_block_printing_no_sense_sees_by_ordinary_sight_unstated() -> None:
    from afterworlds.models.rpg import PerceptionSight

    wolf = _plain_wolf_in_c29()
    assert vision.senses_typed(wolf.index) and vision.creature_senses(wolf) == ()
    assert not vision.sees(wolf, light="darkness", distance_ft=None).sees
    assert vision.sees(wolf, light="dim", distance_ft=None).lightly_obscured is True
    dim = PerceptionSight(light="dim")
    assert vision.perception_sources(wolf, dim) == (vision.LIGHTLY_OBSCURED,)
    # The wizard in Darkness: computed unseen, no statement asked.
    unseen = _swing(_wizard(), wolf, attacker_light="darkness")
    assert "play.combat/unseen_attacker" in _sources(unseen)[0]
    assert unseen.sight["target"]["by"] != "gamemaster"
    # Negative controls: prose senses (as C27/C28) keep the statement path;
    # a binding without light levels asks nothing.
    assert vision.creature_senses(_prose_wolf()) is None
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.perception_sources(_prose_wolf(), dim)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    unlit = without_families(selected_index(), "light_level")
    c27 = dataclasses.replace(_wolf(), index=unlit)
    assert vision.perception_sources(c27, None) == ()


def test_unimpeded_darkvision_sees_magical_darkness_as_darkness_in_range() -> None:
    """Codex 23:15: a printed "(unimpeded by magical Darkness)" Darkvision
    sees magical Darkness as ordinary Darkvision sees Darkness, within its
    own range only; better senses and cover still decide; no other
    Darkvision gains it."""
    from afterworlds.models.rpg import PerceptionSight

    plain = _senses_wolf(("darkvision", 120))
    assert not vision.sees(plain, light="magical_darkness", distance_ft=10).sees
    keen = _as_block(_wolf(), "monsters.imp.imp")  # C29: Darkvision 120, unimpeded
    edge = vision.sees(keen, light="magical_darkness", distance_ft=120)
    assert (edge.sees, edge.by, edge.lightly_obscured, edge.gray) == (
        True,
        vision.DARKVISION,
        True,
        True,
    )
    assert not vision.sees(keen, light="magical_darkness", distance_ft=125).sees
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.sees(keen, light="magical_darkness", distance_ft=None)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # Cover and the Invisible still decide; ordinary Darkness as before.
    assert not vision.sees(
        keen, light="magical_darkness", distance_ft=10, total_cover=True
    ).sees
    assert not vision.sees(
        keen, light="magical_darkness", distance_ft=10, invisible=True
    ).sees
    assert vision.sees(keen, light="darkness", distance_ft=10).gray
    # Fog is no Darkness: the exception does not reach it.
    assert not vision.sees(keen, light="heavily_obscured", distance_ft=10).sees
    # Better senses are kept.
    both = _senses_wolf(("darkvision", 120), ("truesight", 30), unimpeded=True)
    assert vision.sees(both, light="magical_darkness", distance_ft=10).by == (
        vision.TRUESIGHT
    )
    felt = _senses_wolf(("darkvision", 120), ("blindsight", 30), unimpeded=True)
    assert vision.sees(felt, light="magical_darkness", distance_ft=10).by == (
        vision.BLINDSIGHT
    )
    # Never the GameMaster's statement: computed in judge, Hide and Perception.
    seen, how = vision.judge(
        keen,
        light="magical_darkness",
        distance_ft=10,
        seen_invisible=False,
        stated=False,
        field="f",
    )
    assert seen and how is not None and how.gray
    looking = PerceptionSight(light="magical_darkness", distance_ft=10)
    assert vision.perception_sources(keen, looking) == (vision.LIGHTLY_OBSCURED,)
    # The wizard in magical Darkness is seen by it: no Unseen Attacker.
    sight = vision.attack_sight(
        _wizard(),
        keen,
        attacker_light="magical_darkness",
        target_light="bright",
        distance_ft=10,
        attacker_sees_target=None,
        target_sees_attacker=None,
        target_at_aimed_location=None,
    )
    assert sight is not None and sight.target_sees and not sight.advantage
    assert sight.record["target"]["gray"] is True
    dark = {"light": "magical_darkness", "sees": None}
    near = _try(_hero(), _hide(keen, distance_ft=30, **dark), keen)
    assert isinstance(near, AdjudicationRefusal) and "can see" in near.detail
    far = _try(_hero(), _hide(keen, distance_ft=130, **dark), keen)
    assert not isinstance(far, AdjudicationRefusal)


#: C29's seven printed "(unimpeded by magical Darkness)" Darkvision grants.
UNIMPEDED = {
    "monsters.barbed_devil.barbed_devil": 120,
    "monsters.bearded_devil.bearded_devil": 120,
    "monsters.bone_devil.bone_devil": 120,
    "monsters.chain_devil.chain_devil": 120,
    "monsters.horned_devil.horned_devil": 150,
    "monsters.imp.imp": 120,
    "monsters.lemure.lemure": 120,
}


def test_the_seven_c29_exceptions_see_magical_darkness_to_their_printed_range() -> None:
    index = typed_index()
    found = {
        k: f.range_feet
        for k in index.records
        for f in vision._header(index, k) or ()
        if vision._grant(f) and f.unimpeded_by_magical_darkness
    }
    assert found == UNIMPEDED
    for key, reach in UNIMPEDED.items():
        devil = _as_block(_wolf(), key)
        assert vision.creature_senses(devil) == ((vision.DARKVISION, reach),)
        edge = vision.sees(devil, light="magical_darkness", distance_ft=reach)
        assert (edge.sees, edge.by, edge.gray) == (True, vision.DARKVISION, True)
        beyond = vision.sees(devil, light="magical_darkness", distance_ft=reach + 5)
        assert not beyond.sees
        assert vision.sees(devil, light="darkness", distance_ft=reach).sees
        assert not vision.sees(devil, light="heavily_obscured", distance_ft=5).sees
    # No other C29 Darkvision gains it: the wolf's 60 ft stays blind there.
    assert not vision.sees(_wolf(), light="magical_darkness", distance_ft=5).sees


def test_tremorsense_pinpoints_an_unheard_target_on_the_surface_never_sees() -> None:
    from tests.pipeline.rpg.test_m2_dodge import _with_condition

    wolf = _wolf()
    deaf = _with_condition(_wizard((vision.TREMORSENSE, 30)), ConditionKind.DEAFENED)
    dark = {"target_light": "darkness", "distance_ft": 10}
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(deaf, wolf, **dark)
    assert "target_on_shared_surface" in caught.value.detail
    located = _swing(deaf, wolf, target_on_shared_surface=True, **dark)
    assert "unseen_target" in _sources(located)[1]  # located, still unseen
    assert located.sight["located_by"] == vision.TREMORSENSE
    assert located.sight["attacker"]["sees"] is False
    # In the air, or beyond its range: aimed as before.
    for facts in ({"target_on_shared_surface": False}, {"distance_ft": 40}):
        with pytest.raises(AdjudicationRefusal) as caught:
            _swing(deaf, wolf, **{**dark, **facts})
        assert "target_at_aimed_location" in caught.value.detail


def test_fog_between_them_asks_each_sides_sight_unless_blindsight_reaches() -> None:
    from afterworlds.models.rpg import PerceptionSight

    wolf = _wolf()
    fog = {"through_heavily_obscured": True, "distance_ft": 10}
    with pytest.raises(AdjudicationRefusal) as caught:
        _swing(_wizard(), wolf, **fog)
    assert "attacker_sees_target" in caught.value.detail
    stated = _swing(
        _wizard(), wolf, attacker_sees_target=False, target_sees_attacker=False, **fog
    )
    advantage, disadvantage = _sources(stated)
    assert "unseen_target" in disadvantage and "unseen_attacker" in advantage
    assert stated.sight["through_heavily_obscured"] is True
    blind = _swing(
        _wizard((vision.BLINDSIGHT, 30)), wolf, target_sees_attacker=True, **fog
    )
    assert blind.sight["attacker"]["by"] == vision.BLINDSIGHT
    # A computed "unseen" stands: a statement never lifts it across fog.
    dark = _swing(
        _wizard(),
        wolf,
        target_light="darkness",
        attacker_sees_target=True,
        target_sees_attacker=False,
        **fog,
    )
    assert "unseen_target" in _sources(dark)[1]
    from tests.pipeline.rpg.test_m2_dodge import _with_condition

    blinded = _with_condition(_wizard(), ConditionKind.BLINDED)
    eyeless = _swing(
        blinded, wolf, attacker_sees_target=True, target_sees_attacker=False, **fog
    )
    assert eyeless.sight["attacker"]["sees"] is False
    # A hide: every enemy's sight across the fog is stated.
    hiding = _hide(wolf, sees=None, distance_ft=30)
    assert hiding.hide is not None
    across = hiding.hide.observers[0].model_copy(
        update={"through_heavily_obscured": True}
    )
    foggy = hiding.model_copy(
        update={"hide": hiding.hide.model_copy(update={"observers": (across,)})}
    )
    refused = _try(_hero(), foggy, wolf)
    assert isinstance(refused, AdjudicationRefusal)
    assert "hide.observers[].sees" in refused.detail
    # A Perception check through it is narrated, unless it doesn't need sight.
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.perception_sources(
            _seer(), PerceptionSight(light="bright", through_heavily_obscured=True)
        )
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_a_lowered_hood_dims_only_five_feet_and_sacred_weapon_reaches_far(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from afterworlds.pipeline.rpg import channel_divinity
    from tests.pipeline.rpg.test_m2_light import GEAR, _gear, _op
    from tests.pipeline.rpg.test_m2_light import _hero as holder
    from tests.pipeline.rpg.test_m2_light import _run as act

    lantern, oil = _gear(GEAR, "lantern_hooded"), _gear(GEAR, "oil")
    box = _gear(GEAR, "tinderbox")
    hero = holder(lantern, oil, box, index=typed_index())
    lit = _op(lantern, "light", tinderbox_item_id=box.item_id, fuel_item_id=oil.item_id)
    hero, _ = act(hero, lit)
    hero, _ = act(hero, _op(lantern, "lower_hood"))
    with pytest.raises(AdjudicationRefusal):
        vision.check_own_light(hero, "darkness", "target_light", 5)
    vision.check_own_light(hero, "dim", "target_light", 5)
    vision.check_own_light(hero, "darkness", "target_light", 10)

    paladin = _wizard()
    rows = [{"bright_radius_ft": 20, "dim_beyond_ft": 20}]
    # A lit Sacred Weapon's row (Bright 20, Dim 20 beyond), as the Paladin
    # lane's shown() gives it.
    monkeypatch.setattr(channel_divinity, "shown", lambda s: rows)
    with pytest.raises(AdjudicationRefusal):
        vision.check_own_light(paladin, "dim", "target_light", 15)
    with pytest.raises(AdjudicationRefusal):
        vision.check_own_light(paladin, "darkness", "target_light", 35)
    vision.check_own_light(paladin, "dim", "target_light", 35)
    vision.check_own_light(paladin, "darkness", "target_light", 45)
