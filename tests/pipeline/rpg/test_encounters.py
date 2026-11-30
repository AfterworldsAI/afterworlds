"""Issue #211 M2, ADR-015b 15b-48 — starting, ending and leaving a tracked
encounter in play.

``start_encounter`` rolls every combatant's Initiative on the dice rails
(one roll for identical creatures, Disadvantage for the surprised) and
records the order, ties settled by the GameMaster's tie order. Everything is
checked before any die.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    Encounter,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, DiceHandling, RollVisibility
from afterworlds.models.rpg import DiceResult, EncounterEvent, RollProposal
from afterworlds.pipeline.rpg import encounters, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

WOLF, GOBLIN, ABOLETH = (
    "animals.wolf",
    "monsters.goblins.goblin_warrior",
    "monsters.aboleth.aboleth",
)


def _ref(subject: Any) -> dict[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return {"kind": kind, "subject_id": str(subject.subject_id)}


def _key(subject: Any) -> tuple[str, str]:
    ref = _ref(subject)
    return ref["kind"], ref["subject_id"]


def _start(
    combatants: list[Any],
    *,
    surprised: list[Any] = (),  # type: ignore[assignment]
    tie_order: list[Any] | None = None,
) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": "Combat",
            "subsystem_tag": "encounter",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "start_encounter",
            "encounter": {
                "combatants": [_ref(c) for c in combatants],
                "surprised": [_ref(c) for c in surprised],
                "tie_order": [
                    _ref(c) for c in (combatants if tie_order is None else tie_order)
                ],
            },
        }
    )


def _plain(operation: str, subject: Any = None) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": operation,
            "subsystem_tag": "encounter",
            "visibility": RollVisibility.SHOWN.value,
            "operation": operation,
            "subject": _ref(subject) if subject is not None else None,
        }
    )


def _dice(*faces: int) -> MagicMock:
    """One face per roll: a 2d20 roll shows the face twice."""
    queue = list(faces)
    dice = MagicMock()
    calls: list[str] = []

    def roll(expression: str) -> DiceResult:
        calls.append(expression)
        face = queue.pop(0)
        raw = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=face)

    dice.roll.side_effect = roll
    dice.calls = calls
    return dice


def _subjects(*others: Any) -> dict[tuple[str, str], Any]:
    return {_key(o): o for o in others}


def _resolve(
    actor: TurnCharacter, proposal: RollProposal, dice: MagicMock, *others: Any
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal, actor, None, dice, False, _subjects(*others)
    )


def _refused(
    kind: RefusalKind, actor: TurnCharacter, proposal: RollProposal, *others: Any
) -> str:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(actor, proposal, dice, *others)
    dice.roll.assert_not_called()
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def _order(record: Any) -> list[tuple[str, int]]:
    event = record.encounter_event
    assert isinstance(event, EncounterEvent) and event.kind == "start"
    return [(str(p.subject.subject_id), p.total) for p in event.order]


# ---------------------------------------------------------------------------
# Rolling the order
# ---------------------------------------------------------------------------


def test_initiative_is_rolled_for_every_combatant_and_the_order_recorded() -> None:
    wizard = _attacker()  # Dexterity 14: +2
    goblin = _creature(GOBLIN)  # Dexterity 15: +2
    wolf = _creature(WOLF)  # Dexterity 15: +2
    dice = _dice(7, 15, 12)
    record = _resolve(wizard, _start([wizard, goblin, wolf]), dice, goblin, wolf)
    assert dice.calls == ["1d20", "1d20", "1d20"]
    assert _order(record) == [
        (str(goblin.subject_id), 17),
        (str(wolf.subject_id), 14),
        (str(wizard.subject_id), 9),
    ]
    assert record.raw_rolls == (7, 15, 12)
    assert record.outcome == "undetermined" and record.sheet_effects == ()
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "start_encounter"
    assert [r["modifier"] for r in provenance["rolls"]] == [2, 2, 2]
    assert provenance["rolls"][1]["templates"]  # the goblin's certified digest
    # The Writer gets the event, never a number.
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert view.player_facing_summary == "Combat begins" and view.total is None


def test_identical_creatures_share_one_roll() -> None:
    wizard = _attacker()
    wolves = [_creature(WOLF) for _ in range(3)]
    dice = _dice(10, 4)
    record = _resolve(wizard, _start([wizard, *wolves]), dice, *wolves)
    assert dice.calls == ["1d20", "1d20"]
    provenance = json.loads(record.modifiers_json)
    assert [len(r["members"]) for r in provenance["rolls"]] == [1, 3]
    assert {total for _, total in _order(record)[:1]} == {12}
    assert [total for _, total in _order(record)[1:]] == [6, 6, 6]


def test_surprise_gives_disadvantage_and_splits_identical_creatures() -> None:
    wizard = _attacker()
    alert, caught = _creature(WOLF), _creature(WOLF)
    dice = _dice(10, 10, 3)
    record = _resolve(
        wizard, _start([wizard, alert, caught], surprised=[caught]), dice, alert, caught
    )
    assert dice.calls == ["1d20", "1d20", "2d20kl1"]
    rolls = json.loads(record.modifiers_json)["rolls"]
    assert rolls[2]["surprised"] and rolls[2]["disadvantage_sources"] == [
        "surprise/surprised"
    ]
    assert not rolls[1]["surprised"]


def test_a_surprised_character_rolls_with_disadvantage() -> None:
    wizard, wolf = _attacker(), _creature(WOLF)
    dice = _dice(10, 10)
    record = _resolve(wizard, _start([wizard, wolf], surprised=[wizard]), dice, wolf)
    assert dice.calls == ["2d20kl1", "1d20"]
    rolls = json.loads(record.modifiers_json)["rolls"]
    assert "surprise/surprised" in rolls[0]["disadvantage_sources"]


@pytest.mark.parametrize("first", ["goblin", "wizard"])
def test_ties_follow_the_gamemasters_tie_order(first: str) -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    order = [goblin, wizard] if first == "goblin" else [wizard, goblin]
    record = _resolve(
        wizard,
        _start([wizard, goblin], tie_order=order),
        _dice(10, 10),
        goblin,
    )
    assert [s for s, _ in _order(record)] == [str(s.subject_id) for s in order]
    tie = json.loads(record.modifiers_json)["tie_order"]
    assert [t["subject_id"] for t in tie] == [str(s.subject_id) for s in order]


def test_an_encounter_of_creatures_alone_needs_no_character() -> None:
    wizard = _attacker()
    goblin, wolf = _creature(GOBLIN), _creature(WOLF)
    record = _resolve(wizard, _start([goblin, wolf]), _dice(3, 3), goblin, wolf)
    assert len(_order(record)) == 2


# ---------------------------------------------------------------------------
# Refusals before any die
# ---------------------------------------------------------------------------


def test_a_creature_whose_printed_initiative_is_not_its_dexterity_refuses() -> None:
    wizard, aboleth = _attacker(), _creature(ABOLETH)
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, aboleth]), aboleth
    )
    assert "Initiative" in detail


def test_a_second_character_refuses() -> None:
    wizard, rival = _attacker(), _attacker()
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, rival]), rival
    )
    assert "players'" in detail


def test_the_character_must_be_the_acting_one() -> None:
    wizard, rival, wolf = _attacker(), _attacker(), _creature(WOLF)
    _refused(RefusalKind.INVALID_SELECTION, wizard, _start([rival, wolf]), rival, wolf)


@pytest.mark.parametrize("case", ["twice", "tie_order", "surprised", "missing"])
def test_an_ill_formed_selection_refuses(case: str) -> None:
    wizard, wolf, goblin = _attacker(), _creature(WOLF), _creature(GOBLIN)
    proposal = {
        "twice": _start([wizard, wolf, wolf]),
        "tie_order": _start([wizard, wolf], tie_order=[wolf]),
        "surprised": _start([wizard, wolf], surprised=[goblin]),
        "missing": _plain("start_encounter"),
    }[case]
    _refused(RefusalKind.INVALID_SELECTION, wizard, proposal, wolf, goblin)


def test_a_condition_on_a_creature_changes_its_roll_and_its_group() -> None:
    """Conditions run through the check procedure: a Poisoned wolf has
    Disadvantage, so it rolls apart from a healthy one."""
    wizard = _attacker()
    poisoned = _creature(WOLF)
    state = poisoned.stored.state.model_copy(
        update={
            "conditions": (
                ConditionInstance(
                    instance_id=str(uuid4()),
                    condition=ConditionKind.POISONED,
                    visibility=ConditionVisibility.VISIBLE,
                ),
            )
        }
    )
    poisoned = TurnCreature(
        dataclasses.replace(poisoned.stored, state=state), (), (), poisoned.index
    )
    healthy = _creature(WOLF)
    dice = _dice(10, 10, 10)
    record = _resolve(
        wizard, _start([wizard, healthy, poisoned]), dice, healthy, poisoned
    )
    assert dice.calls == ["1d20", "1d20", "2d20kl1"]
    assert len(json.loads(record.modifiers_json)["rolls"]) == 3


# ---------------------------------------------------------------------------
# End and leave: no die
# ---------------------------------------------------------------------------


def test_end_and_leave_roll_nothing_and_carry_their_event() -> None:
    wizard, wolf = _attacker(), _creature(WOLF)
    dice = MagicMock()
    ended = _resolve(wizard, _plain("end_encounter"), dice)
    left = _resolve(wizard, _plain("leave_encounter", wolf), dice, wolf)
    dice.roll.assert_not_called()
    assert ended.encounter_event == EncounterEvent(kind="end")
    assert left.encounter_event is not None
    assert left.encounter_event.kind == "leave"
    assert left.encounter_event.subject is not None
    assert left.encounter_event.subject.subject_id == wolf.subject_id
    adapter = D20RulesSystemAdapter()
    assert adapter.to_writer_view(ended).player_facing_summary == "Combat ends"
    assert adapter.to_writer_view(left).player_facing_summary == "Leaves combat"
    _refused(RefusalKind.INVALID_SELECTION, wizard, _plain("leave_encounter"))
    _refused(RefusalKind.INVALID_SELECTION, wizard, _plain("end_encounter", wolf))


# ---------------------------------------------------------------------------
# The service: legality against the tracked encounter, before any die
# ---------------------------------------------------------------------------


def _service(
    document: TurnCoordination, others: list[Any], proposals: list[RollProposal]
) -> tuple[Any, MagicMock]:
    read = StoredCoordination(_STORY_ID, 2, document)
    by_key = _subjects(*others)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_key[(ref.kind, str(ref.subject_id))],
        coordination_loader=lambda _story: read,
        bounded_loader=lambda _story, _ref: [],
    )
    dice = _dice(10, 10, 10)
    result = service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        _ACTOR,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return result, dice


_ACTOR = _attacker()


def _tracked(*subjects: Any) -> TurnCoordination:
    return TurnCoordination(
        encounter=Encounter(
            encounter_id=uuid4(),
            order=tuple(
                InitiativeEntry(
                    subject=SubjectReference(kind=k, subject_id=i), total=10 - n
                )
                for n, (k, i) in enumerate(_key(s) for s in subjects)
            ),
        )
    )


def test_the_service_starts_combat_and_hands_the_event_to_the_commit() -> None:
    wolf = _creature(WOLF)
    result, dice = _service(TurnCoordination(), [wolf], [_start([_ACTOR, wolf])])
    assert dice.calls == ["1d20", "1d20"]
    (record,) = result.proposals
    assert record.encounter_event is not None
    assert result.coordination.revision == 2
    applied, event = encounters.apply(
        result.coordination.document, record.encounter_event
    )
    assert event.kind == "start_encounter" and applied.encounter is not None


@pytest.mark.parametrize(
    "case",
    ["already", "active", "begin_after_start", "end_untracked", "leave_untracked"],
)
def test_an_illegal_encounter_event_refuses_before_any_die(case: str) -> None:
    wolf = _creature(WOLF)
    active = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=wolf.subject_id),
            instance=1,
        ),
        next_instance=2,
    )
    document, proposals = {
        "already": (_tracked(wolf, _ACTOR), [_start([_ACTOR, wolf])]),
        "active": (active, [_start([_ACTOR, wolf])]),
        "begin_after_start": (
            TurnCoordination(),
            [_start([_ACTOR, wolf]), _plain("begin_turn", wolf)],
        ),
        "end_untracked": (TurnCoordination(), [_plain("end_encounter")]),
        "leave_untracked": (TurnCoordination(), [_plain("leave_encounter", wolf)]),
    }[case]
    with pytest.raises(AdjudicationRefusal) as caught:
        _service(document, [wolf], proposals)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_during_an_encounter_only_the_next_combatants_turn_begins() -> None:
    wolf = _creature(WOLF)
    with pytest.raises(AdjudicationRefusal) as caught:
        _service(_tracked(wolf, _ACTOR), [wolf], [_plain("begin_turn", _ACTOR)])
    assert "next in the Initiative order" in caught.value.detail
    result, _ = _service(_tracked(wolf, _ACTOR), [wolf], [_plain("begin_turn", wolf)])
    assert result.proposals[0].turn_edge.kind == "begin"


def test_the_scene_shows_the_order_the_round_and_whose_turn_is_next() -> None:
    wolf = _creature(WOLF)
    rendered = scene.render(_ACTOR, [wolf], _tracked(wolf, _ACTOR))
    shown = json.loads(rendered.split("\n", 1)[1])["encounter"]
    assert shown["round"] == 1
    assert shown["next"] == _ref(wolf)
    assert [e["initiative"] for e in shown["order"]] == [10, 9]
    assert (
        json.loads(scene.render(_ACTOR, [], None).split("\n", 1)[1])["encounter"]
        is None
    )
