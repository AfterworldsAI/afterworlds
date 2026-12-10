"""CRD Issue 15d (#231) — Rage and Primal Knowledge in an ordinary turn.

Isolated: the certified C16 binding types none of Rage, so the C17 facts
(entry cost, duration, Strength Advantage, the Primal Knowledge option) are
injected into a copy of its index, and the clauses C17 still leaves as prose
come through the patched :func:`rage.pending_terms` seam. Under the real
binding every Rage operation refuses before any effect.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    ArmorCategory,
    CheckAbilityOptionFact,
    ComponentReference,
    ConditionKind,
    EffectLastsFact,
    RecurrenceBoundary,
    RollActor,
    RollContext,
    RollSpec,
    Skill,
    TurnBoundary,
    TurnOwner,
    TurnWhich,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ActiveTurn,
    ConditionInstance,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import checks, mastery, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, public_label
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

RAGE, PK = rage.RAGE, rage.PRIMAL_KNOWLEDGE
PENDING = rage.Pending(
    spends="rages",
    barring_armor=ArmorCategory.HEAVY,
    ends_on=ConditionKind.INCAPACITATED,
    extension_cost=ActionCost.BONUS_ACTION,
    cap_seconds=600,
    round_seconds=6,
)


def _advantage(context: RollContext) -> AdvantageFact:
    return AdvantageFact(
        state=AdvantageState.ADVANTAGE,
        roll=RollSpec(
            actor=RollActor.SUBJECT, context=context, ability=AbilityScore.STRENGTH
        ),
    )


#: C17's five typed facts (review-15d-m1/candidate-c17), by component.
C17_FACTS: dict[tuple[str, str], tuple[object, ...]] = {
    (RAGE, "rage"): (ActionEconomyFact(cost=ActionCost.BONUS_ACTION),),
    (RAGE, "strength_advantage"): (
        _advantage(RollContext.ABILITY_CHECK),
        _advantage(RollContext.SAVING_THROW),
    ),
    (RAGE, "duration"): (
        EffectLastsFact(
            duration=TurnBoundary(
                until=RecurrenceBoundary.END_OF_TURN,
                turn=TurnWhich.NEXT,
                turn_of=TurnOwner.SUBJECT,
            )
        ),
    ),
    (PK, "primal_knowledge"): (
        CheckAbilityOptionFact(
            ability=AbilityScore.STRENGTH,
            skills=(
                Skill.ACROBATICS,
                Skill.INTIMIDATION,
                Skill.PERCEPTION,
                Skill.STEALTH,
                Skill.SURVIVAL,
            ),
            while_active=ComponentReference(record_key=RAGE, component_key="rage"),
        ),
    ),
}


@lru_cache(maxsize=1)
def c17_index() -> AuthorityIndex:
    """The C16 index with C17's Rage facts added in memory."""
    index = real_index()
    records = dict(index.records)
    for (record_key, component), facts in C17_FACTS.items():
        record = records[record_key]
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        handling=ComponentHandling.MIXED,
                        facts=(
                            *c.facts,
                            *(
                                EffectiveFact(fact_key=f"c17:{component}:{i}", fact=f)  # type: ignore[arg-type]
                                for i, f in enumerate(facts)
                            ),
                        ),
                    )
                    if c.semantic_key == component
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


@pytest.fixture
def typed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pending clauses, as the C17 revision is asked to type them."""
    monkeypatch.setattr(rage, "pending_terms", lambda _index: PENDING)


def _me(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _rage_effect(
    character: TurnCharacter, created: int | None = 1, extensions: int | None = None
) -> ActiveEffect:
    me = _me(character)
    return ActiveEffect(
        instance_id="rage-1",
        source=GrantSource(record_key=RAGE, component_key="rage"),
        concentration=False,
        caster=me,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(boundary="end", of=me, created_in_turn=created),
        ),
        extensions=extensions,
    )


def _with_state(character: TurnCharacter, **update: Any) -> TurnCharacter:
    state = character.stored.state.model_copy(update=update)
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _barbarian(
    *,
    level: int = 3,
    index: AuthorityIndex | None = None,
    raging: bool = False,
    created: int | None = 1,
    extensions: int | None = None,
    expended: int = 0,
    items: tuple[Any, ...] = (),
    conditions: tuple[ConditionInstance, ...] = (),
) -> TurnCharacter:
    """A Barbarian *level* (Strength 16), its Rages counter at *expended*."""
    index = index or c17_index()
    base = legal_character(real_index(), "classes.barbarian", level)
    assert base.ability_scores is not None
    counters = tuple(
        (
            c.model_copy(update={"expended": expended})
            if c.entitlement_key == "rages"
            else c
        )
        for c in base.usage_counters or ()
    )
    state = base.model_copy(
        update={
            "ability_scores": base.ability_scores.model_copy(update={"strength": 16}),
            "usage_counters": counters,
            "conditions": conditions,
        }
    )
    character = srd_character(state, items=items, index=index)
    if raging:
        character = _with_state(
            character,
            active_effects=(_rage_effect(character, created, extensions),),
        )
    return character


def _rage(mode: str = "enter") -> RollProposal:
    return RollProposal(
        check_label="Rage",
        subsystem_tag="rage",
        visibility=RollVisibility.SHOWN,
        operation="rage",
        rage=mode,  # type: ignore[arg-type]
    )


def _coordination(character: TurnCharacter, instance: int = 2) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_me(character), instance=instance),
        next_instance=instance + 1,
    )


def _resolve(
    character: TurnCharacter,
    proposal: RollProposal,
    coordination: TurnCoordination | None = None,
    dice: Any = None,
) -> Any:
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, character, {})
    return adapter.resolve_roll(
        proposal,
        character,
        None,
        dice or MagicMock(),
        gm_cheating=False,
        coordination=coordination,
    )


def _refused(
    kind: RefusalKind,
    character: TurnCharacter,
    proposal: RollProposal,
    coordination: TurnCoordination | None = None,
) -> AdjudicationRefusal:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(character, proposal, coordination or _coordination(character), dice)
    dice.roll.assert_not_called()
    assert caught.value.kind is kind, caught.value
    return caught.value


def _applied(character: TurnCharacter, record: Any) -> TurnCharacter:
    state = apply_effects(character.stored.state, record.sheet_effects)
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _standing(character: TurnCharacter) -> ActiveEffect:
    found = rage.active(character)
    assert found is not None
    return found


def _rages(character: TurnCharacter) -> Any:
    (counter,) = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.entitlement_key == "rages"
    ]
    return counter


# ---------------------------------------------------------------------------
# Entering, extending and ending
# ---------------------------------------------------------------------------


def test_entering_spends_a_use_and_records_a_turn_bounded_rage(typed: None) -> None:
    barbarian = _barbarian(expended=1)
    record = _resolve(barbarian, _rage(), _coordination(barbarian, 4))
    assert record.raw_rolls == () and record.outcome == "undetermined"
    after = _applied(barbarian, record)
    effect = _standing(after)
    assert effect.ends is not None and effect.ends.turn is not None
    assert effect.ends.turn.boundary == "end"
    assert effect.ends.turn.of == _me(barbarian)
    assert effect.ends.turn.created_in_turn == 4
    assert effect.extensions is None
    assert (_rages(after).expended, _rages(after).maximum) == (2, 3)
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "rage" and provenance["rage"] == "enter"
    assert provenance["uses"] == {
        "counter": "classes.barbarian:rages",
        "expended_before": 1,
        "expended_after": 2,
        "maximum": 3,
    }
    assert provenance["lasts_until_end_of_turn_after"] == 4
    assert set(provenance["authorities"]) == {f"feature:{RAGE}"}
    assert public_label(record) == "Rages"


def test_the_rage_lapses_at_the_end_of_the_next_turn_unless_extended(
    typed: None,
) -> None:
    barbarian = _barbarian(raging=True, created=4)
    me = _me(barbarian)
    # The end of the turn it began in leaves it standing.
    assert mastery.expiring(barbarian, "end", me, 4) == []
    # The end of the character's next turn ends it.
    [ended] = mastery.expiring(barbarian, "end", me, 6)
    assert ended.operation == "end_effect"
    assert json.loads(ended.value_json) == {"instance_id": "rage-1"}
    # Extended on that next turn, it survives that turn's end.
    record = _resolve(barbarian, _rage("extend"), _coordination(barbarian, 6))
    extended = _applied(barbarian, record)
    effect = _standing(extended)
    assert effect.instance_id == "rage-1" and effect.extensions == 1
    assert mastery.expiring(extended, "end", me, 6) == []
    assert len(mastery.expiring(extended, "end", me, 8)) == 1
    assert _rages(extended).expended == 0  # extending spends no use
    assert json.loads(record.modifiers_json)["extensions"] == 1


def test_extension_stops_at_the_ten_minute_cap(typed: None) -> None:
    # 10 minutes is 100 of its turns: entry covers 2, each extension 1 more.
    last = _barbarian(raging=True, created=1, extensions=97)
    record = _resolve(last, _rage("extend"), _coordination(last, 3))
    assert json.loads(record.modifiers_json)["extensions"] == 98
    capped = _barbarian(raging=True, created=1, extensions=98)
    refusal = _refused(RefusalKind.INVALID_SELECTION, capped, _rage("extend"))
    assert "10 minutes" in refusal.detail


def _incapacitated() -> ConditionInstance:
    return ConditionInstance(
        instance_id="inc",
        condition=ConditionKind.INCAPACITATED,
        visibility=ConditionVisibility.VISIBLE,
    )


PLATE = dataclasses.replace(item("equipment.armor.plate_armor"), equipped=True)


@pytest.mark.parametrize(
    ("kwargs", "mode", "kind", "detail"),
    [
        ({"raging": True}, "enter", RefusalKind.INVALID_SELECTION, "already active"),
        ({"expended": 3}, "enter", RefusalKind.INVALID_SELECTION, "no Rage left"),
        ({"items": (PLATE,)}, "enter", RefusalKind.INVALID_SELECTION, "plate"),
        (
            {"conditions": (_incapacitated(),)},
            "enter",
            RefusalKind.INVALID_SELECTION,
            "Bonus Action",
        ),
        ({}, "extend", RefusalKind.INVALID_SELECTION, "no Rage to extend"),
        (
            {"raging": True, "items": (PLATE,)},
            "extend",
            RefusalKind.MISSING_STATE,
            "ended early",
        ),
    ],
)
def test_refusals_come_before_any_effect(
    typed: None, kwargs: dict[str, Any], mode: str, kind: RefusalKind, detail: str
) -> None:
    refusal = _refused(kind, _barbarian(**kwargs), _rage(mode))
    assert detail in refusal.detail


def test_a_barbarian_1_enters_on_its_two_uses(typed: None) -> None:
    barbarian = _barbarian(level=1, expended=1)
    record = _resolve(barbarian, _rage(), _coordination(barbarian))
    assert _rages(_applied(barbarian, record)).expended == 2
    _refused(RefusalKind.INVALID_SELECTION, _barbarian(level=1, expended=2), _rage())


def test_a_character_without_rage_or_its_counter_is_refused(typed: None) -> None:
    wizard = srd_character(index=c17_index())
    _refused(RefusalKind.INVALID_SELECTION, wizard, _rage())
    countless = _with_state(_barbarian(), usage_counters=())
    _refused(RefusalKind.MISSING_STATE, countless, _rage())


def test_rage_is_its_own_turns_bonus_action(typed: None) -> None:
    barbarian = _barbarian()
    other = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=uuid4()),
            instance=2,
        ),
        next_instance=3,
    )
    _refused(RefusalKind.INVALID_SELECTION, barbarian, _rage(), other)
    with pytest.raises(AdjudicationRefusal):
        _resolve(barbarian, _rage(), None)


def test_rage_names_nothing_else() -> None:
    proposal = _rage().model_copy(update={"skill": "athletics"})
    _refused(RefusalKind.INVALID_SELECTION, _barbarian(), proposal)


def test_untyped_rage_refuses_under_the_certified_binding() -> None:
    # Real C16: none of Rage is typed.
    barbarian = _barbarian(index=real_index())
    refusal = _refused(RefusalKind.MISSING_AUTHORITY, barbarian, _rage())
    assert "not typed" in refusal.detail


def test_typed_facts_alone_do_not_spend_a_use() -> None:
    # The C17 facts without the pending clauses: a Rages column is no
    # authority to spend.
    refusal = _refused(RefusalKind.MISSING_AUTHORITY, _barbarian(), _rage())
    assert rage.PENDING_CLAUSES[0] in refusal.detail


# ---------------------------------------------------------------------------
# Checks while raging
# ---------------------------------------------------------------------------


def _check(skill: str, ability: str, hidden: bool = False) -> RollProposal:
    return RollProposal(
        check_label=f"{skill} check",
        subsystem_tag="check",
        visibility=RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
        operation="difficulty_check",
        ability=ability,
        skill=skill,
        difficulty="medium",
    )


class _Deciding:
    """Dice that roll *faces* and answer the ability choice with *choice*."""

    def __init__(self, choice: str | None, *faces: int) -> None:
        self.choice, self.faces = choice, faces
        self.asked: list[Any] = []
        self.rolled: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        pick = max(self.faces) if expression == "2d20kh1" else self.faces[0]
        return DiceResult(expression=expression, raw_rolls=self.faces, chosen=pick)

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.choice


def test_the_player_makes_an_option_check_with_strength(typed: None) -> None:
    """Intimidation (Primal Knowledge's proficiency) as a Strength check:
    Strength modifier, its ordinary training and Rage's Advantage."""
    dice = _Deciding("strength", 4, 12)
    record = _resolve(
        _barbarian(raging=True), _check("intimidation", "charisma"), dice=dice
    )
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == ["charisma", "strength"]
    assert asked.source_refs == (f"{PK}/primal_knowledge",)
    assert dice.rolled == ["2d20kh1"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["breakdown"] == {"strength_modifier": 3, "proficiency_bonus": 2}
    assert provenance["ability_options"] == ["charisma", "strength"]
    assert provenance["ability_chosen_by"] == "player"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert record.total == 12 + 5
    assert {f"feature:{RAGE}", f"feature:{PK}"} <= set(provenance["authorities"])


def test_the_player_keeps_the_usual_ability_without_advantage(typed: None) -> None:
    dice = _Deciding("wisdom", 9)
    record = _resolve(
        _barbarian(raging=True), _check("perception", "wisdom"), dice=dice
    )
    assert dice.rolled == ["1d20"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "wisdom"
    assert provenance["ability_chosen_by"] == "player"
    assert f"{RAGE}/strength_advantage" not in provenance.get("advantage_sources", [])


def test_the_gamemaster_proposal_stands_without_a_decision(typed: None) -> None:
    # A hidden check cannot ask; a plain dice source cannot either.
    for proposal, dice in (
        (_check("stealth", "strength", hidden=True), _Deciding("dexterity", 7, 15)),
        (_check("stealth", "strength"), MagicMock()),
    ):
        if isinstance(dice, MagicMock):
            dice.roll.side_effect = lambda e: DiceResult(
                expression=e, raw_rolls=(7, 15), chosen=15
            )
        record = _resolve(_barbarian(raging=True), proposal, dice=dice)
        provenance = json.loads(record.modifiers_json)
        assert provenance["ability"] == "strength"
        assert provenance["ability_chosen_by"] == "gamemaster"
        if isinstance(dice, _Deciding):
            assert dice.asked == []


def test_athletics_has_rage_advantage_and_no_choice(typed: None) -> None:
    dice = _Deciding("strength", 3, 11)
    record = _resolve(
        _barbarian(raging=True), _check("athletics", "strength"), dice=dice
    )
    assert dice.asked == [] and dice.rolled == ["2d20kh1"]
    provenance = json.loads(record.modifiers_json)
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert "ability_options" not in provenance


@pytest.mark.parametrize(
    ("kwargs", "skill"),
    [
        pytest.param({}, "perception", id="not-raging"),
        pytest.param({"raging": True, "level": 2}, "perception", id="no-option"),
        pytest.param({"raging": True}, "insight", id="not-an-option-skill"),
    ],
)
def test_a_strength_check_outside_the_option_is_refused(
    typed: None, kwargs: dict[str, Any], skill: str
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(_barbarian(**kwargs), _check(skill, "strength"))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_non_raging_barbarian_checks_once_rage_is_typed() -> None:
    proposal = _check("athletics", "strength")
    dice = _Deciding(None, 10)
    record = _resolve(_barbarian(), proposal, dice=dice)
    provenance = json.loads(record.modifiers_json)
    assert dice.rolled == ["1d20"] and "ability_options" not in provenance
    # The certified C16 binding keeps the contributor hold.
    with pytest.raises(AdjudicationRefusal):
        _resolve(_barbarian(index=real_index()), proposal)


def test_a_raging_check_refuses_once_the_rage_ended_unrecorded(typed: None) -> None:
    barbarian = _barbarian(raging=True, conditions=(_incapacitated(),))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(barbarian, _check("athletics", "strength"))
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_raging_contest_with_the_option_is_refused(typed: None) -> None:
    barbarian = _barbarian(raging=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.contest_check(
            barbarian,
            AbilityScore.WISDOM,
            Skill.PERCEPTION,
            MagicMock(),
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


# ---------------------------------------------------------------------------
# Through the adjudication turn service
# ---------------------------------------------------------------------------


def _turn(
    character: TurnCharacter,
    *proposals: RollProposal,
    dice: Any = None,
    instance: int = 5,
    sequences: bool = False,
) -> Any:
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    document = _coordination(character, instance)
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: None,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        character,
        dice or _Deciding(None, 10),
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=sequences,
    )


def test_with_a_sequence_the_turn_pauses_for_the_players_choice(
    typed: None,
) -> None:
    """Production persists an action-resolution sequence: the Turn enters
    the Rage, then pauses to ask the player which ability the check uses;
    nothing is rolled before the answer."""
    dice = MagicMock()
    result = _turn(
        _barbarian(),
        _rage(),
        _check("perception", "wisdom"),
        dice=dice,
        sequences=True,
    )
    start = result.sequence
    assert start is not None
    snapshot, operation, _ = start.pause.decision
    assert operation == 1
    assert "Primal Knowledge" in snapshot.prompt
    [entered] = start.records
    assert json.loads(entered.modifiers_json)["rage"] == "enter"
    dice.roll.assert_not_called()


def test_entering_then_checking_in_one_turn(typed: None) -> None:
    """The preflight checks the Strength-option check against the Rage the
    same Turn enters; the player then chooses Strength."""
    dice = _Deciding("strength", 6, 14)
    result = _turn(_barbarian(), _rage(), _check("intimidation", "charisma"), dice=dice)
    entered, check = result.proposals
    assert [u.key for u in entered.turn_uses] == ["play.actions/one_bonus_action"]
    assert len(dice.asked) == 1 and dice.rolled == ["2d20kh1"]
    provenance = json.loads(check.modifiers_json)
    assert provenance["ability"] == "strength"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]


def test_a_strength_option_check_before_the_rage_is_refused(typed: None) -> None:
    dice = _Deciding("strength", 10)
    with pytest.raises(AdjudicationRefusal):
        _turn(_barbarian(), _check("perception", "strength"), _rage(), dice=dice)
    assert dice.rolled == []


def test_one_bonus_action_a_turn(typed: None) -> None:
    dice = _Deciding(None, 10)
    with pytest.raises(AdjudicationRefusal):
        _turn(_barbarian(raging=True, created=3), _rage("extend"), _rage("extend"))
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(_barbarian(raging=True, created=5), _rage("extend"), dice=dice)
    assert "next turn" in caught.value.detail
    assert dice.rolled == []
    result = _turn(_barbarian(raging=True, created=3), _rage("extend"))
    [record] = result.proposals
    assert [u.key for u in record.turn_uses] == ["play.actions/one_bonus_action"]


def test_attacks_and_saves_while_raging_stay_refused(typed: None) -> None:
    """Rage Damage, Damage Resistance and the save Advantage are not
    executed: a raging character's attacks and saves refuse before any die
    (``mastery.other_effects``)."""
    from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal

    wolf = _creature(hp=40)
    club = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
    barbarian = _barbarian(raging=True, items=(club,))
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _proposal(wolf, club),
            barbarian,
            None,
            dice,
            gm_cheating=False,
            subjects={("creature", str(wolf.subject_id)): wolf},
            coordination=_coordination(barbarian),
        )
    dice.roll.assert_not_called()
    assert f"active effect {RAGE}" in caught.value.detail
