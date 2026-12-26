"""Burst of Ingenuity on standalone Initiative, first aid and a turn start's
death save (CRD Issue 15d, #231 M1, :mod:`afterworlds.pipeline.rpg.burst`).

*"Trigger: The sphinx or another creature within 30 feet makes an ability
check or a saving throw. Response: The sphinx adds 2 to the roll."*
(``monsters-A-Z.md``:15976.) Initiative is a Dexterity check
(``playing-the-game.md``), first aid's Wisdom (Medicine) check is an ability
check, and a death save is a saving throw whose natural 1 and 20 read the
d20's face (``playing-the-game.md``:1237 "Rolling a 1 or 20"), so the +2 counts
toward the 10 and never makes or unmakes a natural roll.

These routes answer only once their certificates govern the Reaction-answer
rules (``capability._ANSWERING_OPERATIONS``, the integration session's): the
``certified`` fixture adds them as that change will; without it each keeps
its precise hold before any die. Run through the adjudication service as
production wires it (sequences on), the GameMaster answering each forced
``decide_reaction``.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.dnd5e_state import (
    CreaturePresence,
    DeathState,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ReactionCoverage, RollProposal
from afterworlds.pipeline.rpg import burst, capability
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.dice import DiceResult
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_ac1_contributor_comparison import _dying, _edge, _ref
from tests.pipeline.rpg.test_actor_turns import _dying as _dying_wolf
from tests.pipeline.rpg.test_burst_of_ingenuity import _familiar, _sphinx
from tests.pipeline.rpg.test_prose_holds import _stating
from tests.pipeline.rpg.test_shared_damage import _fighter

#: What the integration session adds to ``capability._ANSWERING_OPERATIONS``.
NEEDED = frozenset(
    {
        Operation.INITIATIVE,
        Operation.STABILIZE,
        Operation.BEGIN_TURN,
        Operation.DEATH_SAVING_THROW,
    }
)
_COUNTER = f"{burst.SPHINX_OF_WONDER}/{burst.ENTRY}"

INITIATIVE = RollProposal(
    check_label="Initiative",
    subsystem_tag="check",
    visibility=RollVisibility.SHOWN,
    operation="initiative",
)


def repinned() -> dict[Operation, str]:
    """Each :data:`NEEDED` operation's fingerprint under the current
    ``_ANSWERING_OPERATIONS``, on the selected C27 binding: with them in
    it, the pins the capability change moves to."""
    from tests.pipeline.rpg.test_rage import selected_index

    index = selected_index()
    return {op: capability.governing_fingerprint(index, op) for op in sorted(NEEDED)}


def _governed(monkeypatch: pytest.MonkeyPatch, answering: frozenset[Operation]) -> None:
    """``_ANSWERING_OPERATIONS`` as *answering*, the pins of :data:`NEEDED`
    following it: whichever state the capability module is in, a test sees
    one consistent certification."""
    monkeypatch.setattr(capability, "_ANSWERING_OPERATIONS", answering)
    for op, pin in repinned().items():
        monkeypatch.setitem(
            capability.MANIFEST,
            op,
            dataclasses.replace(capability.MANIFEST[op], fingerprint=pin),
        )


@pytest.fixture
def certified(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The capability change this work needs (the integration session's):
    the operations join the Reaction-answer rules and their pins move."""
    _governed(monkeypatch, capability._ANSWERING_OPERATIONS | NEEDED)  # noqa: SLF001
    yield


@pytest.fixture
def uncertified(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Before that change: the operations do not govern those rules."""
    _governed(monkeypatch, capability._ANSWERING_OPERATIONS - NEEDED)  # noqa: SLF001
    yield


def _first_aid(subject: Any, visibility: RollVisibility = RollVisibility.SHOWN) -> Any:
    return RollProposal(
        check_label="First aid",
        subsystem_tag="help",
        visibility=visibility,
        operation="stabilize",
        subject=_ref(subject),
    )


def _with(subject: Any, **state: Any) -> Any:
    new = subject.stored.state.model_copy(update=state)
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=new)
    )


def _scripted(faces: list[int]) -> Any:
    """The backend dice: each d20 the next of *faces*, any other die 1."""
    dice = MagicMock()
    left = list(faces)

    def roll(expression: str) -> DiceResult:
        if "d20" in expression:
            face = left.pop(0)
            kept = 2 if expression.startswith("2d20") else 1
            return DiceResult(
                expression=expression, raw_rolls=(face,) * kept, chosen=face
            )
        return DiceResult(expression=expression, raw_rolls=(1,), chosen=1)

    dice.roll.side_effect = roll
    return dice


def _turn(
    sheet: TurnCharacter,
    proposals: list[RollProposal],
    *,
    named: tuple[Any, ...] = (),
    stored: tuple[Any, ...] = (),
    document: TurnCoordination | None = None,
    answers: tuple[str, ...] = (),
    faces: tuple[int, ...] = (15,),
) -> dict[str, Any]:
    """One adjudication as production wires it (sequences on, AI rolls), the
    GameMaster answering each forced ``decide_reaction`` with the next of
    *answers*. Returns what was asked and the records."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    asked: list[str] = []
    left = list(answers)

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            asked.append(request.rendered_blocks[-1].text)
            if not left:
                raise AssertionError(f"asked with no scripted answer: {asked[-1]}")
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "burst probe"}]},
            )
            return result.model_copy(update={"content_parts": [part]})

    by_id = {str(s.subject_id): s for s in (sheet, *named, *stored)}
    dice = _scripted(list(faces))
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=(
            actor_turn(sheet)
            if document is None
            else lambda _story: StoredCoordination(_STORY_ID, 1, document)
        ),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, keys: [
            s
            for s in stored
            if isinstance(s, TurnCreature)
            and s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_Deciding(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    out: dict[str, Any] = {
        "asked": asked,
        "unasked": left,
        "records": list(result.proposals),
        "rolled": dice.roll.call_count,
        "provenance": [json.loads(r.modifiers_json or "{}") for r in result.proposals],
    }
    if result.sequence is not None:
        snapshot = result.sequence.pause.decision[0]
        out |= {"paused": snapshot, "chooser": snapshot.chooser}
    return out


def _taken(out: dict[str, Any]) -> list[dict[str, Any]]:
    return [t for p in out["provenance"] for t in p.get("reactions", ())]


def _death_state(record: Any) -> DeathState:
    (effect,) = [e for e in record.sheet_effects if e.target == "death_state"]
    return DeathState.model_validate(json.loads(effect.value_json))


def _spent_use(record: Any, sphinx: Any) -> bool:
    return any(
        e.target == "usage_counter" and e.subject_id == sphinx.subject_id
        for e in record.sheet_effects
    )


def _held(call: Any, kind: RefusalKind = RefusalKind.UNSUPPORTED_CAPABILITY) -> Any:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    if kind is RefusalKind.UNSUPPORTED_CAPABILITY:
        assert caught.value.detail == burst._HELD  # noqa: SLF001
    lowered = caught.value.detail.lower()
    assert "sphinx" not in lowered and "burst" not in lowered
    return caught.value


# ---------------------------------------------------------------------------
# A turn start's death save
# ---------------------------------------------------------------------------


def _death_save(
    face: int,
    answers: tuple[str, ...],
    *,
    sphinx: Any = None,
    death: DeathState | None = None,
    stated: tuple[Any, ...] | None = None,
    document: TurnCoordination | None = None,
    second: Any = None,
    sheet: TurnCharacter | None = None,
) -> tuple[dict[str, Any], Any]:
    sphinx = _sphinx(spent=0) if sphinx is None else sphinx
    holders = (sphinx,) if second is None else (sphinx, second)
    sheet = _dying(_fighter()) if sheet is None else sheet
    if death is not None:
        sheet = _with(sheet, death_state=death)
    proposal = _stating(_edge(sheet), *(holders if stated is None else stated))
    out = _turn(
        sheet,
        [proposal],
        stored=holders,
        document=TurnCoordination() if document is None else document,
        answers=answers,
        faces=(face,),
    )
    return out, sphinx


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize(("answer", "outcome"), [("take", 1), ("decline", 0)])
def test_burst_turns_a_failed_death_save_of_8_into_a_success(
    answer: str, outcome: int
) -> None:
    out, sphinx = _death_save(8, (answer,))
    [record] = out["records"]
    assert len(out["asked"]) == 1 and not out["unasked"]
    assert "Death saving throw" in out["asked"][0]
    after = _death_state(record)
    assert (after.successes, after.failures) == (outcome, 1 - outcome)
    assert record.total == 8 + 2 * outcome and record.dc == 10
    assert record.outcome == ("success" if outcome else "failure")
    # Spent only when taken: one use and the Reaction.
    assert _spent_use(record, sphinx) is bool(outcome)
    reacted = {str(r.subject_id) for r in record.reactions_taken}
    assert reacted == ({str(sphinx.subject_id)} if outcome else set())
    if outcome:
        [taken] = _taken(out)
        assert (taken["added"], taken["chooser"]) == (2, "gamemaster")
        assert out["provenance"][0]["total"] == 10


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_natural_1_stays_two_failures_whatever_the_bonus(answer: str) -> None:
    """3 with the +2 would still fail, but a natural 1 is two failures: the
    face, not the total, decides it."""
    out, _ = _death_save(1, (answer,))
    [record] = out["records"]
    assert _death_state(record).failures == 2
    assert record.outcome == "critical_failure"


@pytest.mark.usefixtures("certified")
def test_a_natural_20_regains_a_hit_point_with_a_take() -> None:
    out, _ = _death_save(20, ("take",))
    [record] = out["records"]
    assert record.outcome == "critical_success"
    hp = [e for e in record.sheet_effects if e.target == "current_hp"]
    assert [json.loads(e.value_json) for e in hp] == [1]


@pytest.mark.usefixtures("certified")
def test_a_take_on_the_third_success_goes_stable_and_draws_the_interval_once() -> None:
    out, _ = _death_save(
        9,
        ("take",),
        death=DeathState(successes=2, failures=0, stable=False, dead=False),
    )
    [record] = out["records"]
    after = _death_state(record)
    assert after.stable and after.stable_recovery is not None
    assert out["rolled"] == 2  # the d20 and the recovery d4, once each


@pytest.mark.usefixtures("certified")
def test_a_natural_1_rerolled_by_luck_then_burst_is_one_success() -> None:
    """A hidden death save: the Halfling's Luck rerolls the natural 1 unasked
    (rerolls settle first), the 8 stands, and the GameMaster's take makes it
    10. The natural 1 no longer counts: one success, not two failures."""
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

    sheet = _dying(
        _character({"cls": "classes.fighter", "level": 1, "species": "halfling"})
    )
    sphinx = _sphinx(spent=0)
    hidden = _edge(sheet).model_copy(update={"visibility": RollVisibility.HIDDEN})
    out = _turn(
        sheet,
        [_stating(hidden, sphinx)],
        stored=(sphinx,),
        document=TurnCoordination(),
        answers=("take",),
        faces=(1, 8),
    )
    [record] = out["records"]
    assert len(out["asked"]) == 1 and "[8]" in out["asked"][0]
    after = _death_state(record)
    assert (after.successes, after.failures) == (1, 0)
    assert record.total == 10
    [rerolled] = out["provenance"][0]["rerolls"]
    assert (rerolled["replaced"], rerolled["face"]) == (1, 8)


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize("answer", ["take", "decline"])
def test_a_creatures_own_death_save_reads_the_bonus(answer: str) -> None:
    """A creature under character treatment, dying at its turn's start."""
    fighter, sphinx, wolf = _fighter(), _sphinx(spent=0), _dying_wolf()
    out = _turn(
        fighter,
        [_stating(_edge(wolf), sphinx)],
        named=(wolf,),
        stored=(sphinx,),
        document=TurnCoordination(),
        answers=(answer,),
        faces=(8,),
    )
    [record] = out["records"]
    took = answer == "take"
    assert _death_state(record).successes == int(took)
    assert record.total == 8 + 2 * took and _spent_use(record, sphinx) is took


@pytest.mark.usefixtures("certified")
def test_two_sphinxes_turn_a_6_into_a_10() -> None:
    second = _sphinx(spent=0)
    out, first = _death_save(6, ("take", "take"), second=second)
    [record] = out["records"]
    assert len(out["asked"]) == 2
    assert record.total == 10 and _death_state(record).successes == 1
    assert {t["holder"]["id"] for t in _taken(out)} == {
        str(first.subject_id),
        str(second.subject_id),
    }


# ---------------------------------------------------------------------------
# Standalone Initiative and first aid
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize("answer", ["take", "decline"])
def test_burst_adds_to_a_standalone_initiative(answer: str) -> None:
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    out = _turn(
        fighter,
        [_stating(INITIATIVE, sphinx)],
        stored=(sphinx,),
        answers=(answer,),
        faces=(12,),
    )
    [record] = out["records"]
    base = out["provenance"][0]["visible_total"]
    assert record.total == 12 + base + (2 if answer == "take" else 0)
    assert _spent_use(record, sphinx) is (answer == "take")


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize("mode", ["stabilizing", "knocking_out"])
@pytest.mark.parametrize("answer", ["take", "decline"])
def test_burst_can_turn_first_aid_into_a_success(mode: str, answer: str) -> None:
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    wolf = _dying_wolf()
    if mode == "knocking_out":
        from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource
        from afterworlds.models.enums import ConditionVisibility

        knocked = ConditionInstance(
            instance_id="ko",
            condition="unconscious",  # type: ignore[arg-type]
            visibility=ConditionVisibility.VISIBLE,
            source=GrantSource(
                record_key="play.damage_and_healing", component_key="knocking_out"
            ),
        )
        state = wolf.stored.state
        assert state.hit_points is not None
        wolf = _with(
            wolf,
            hit_points=state.hit_points.model_copy(update={"current": 1}),
            conditions=(knocked,),
        )
    probe = _turn(
        fighter,
        [_stating(_first_aid(wolf))],
        named=(wolf,),
        stored=(sphinx,),
        faces=(10,),
    )
    modifier = probe["records"][0].total - 10
    face = 10 - modifier - 2  # fails as rolled by 2; the +2 makes the DC
    out = _turn(
        fighter,
        [_stating(_first_aid(wolf), sphinx)],
        named=(wolf,),
        stored=(sphinx,),
        answers=(answer,),
        faces=(face,),
    )
    [record] = out["records"]
    took = answer == "take"
    assert record.total == 8 + (2 if took else 0) and record.dc == 10
    assert record.outcome == ("success" if took else "failure")
    assert _spent_use(record, sphinx) is took
    changed = [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    assert bool(changed) is took


# ---------------------------------------------------------------------------
# Negative controls: who is never asked, and the holds that stand
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("uncertified")
@pytest.mark.parametrize("route", ["death_save", "initiative", "first_aid"])
def test_without_the_certificate_each_route_keeps_its_hold(route: str) -> None:
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    if route == "death_save":
        _held(lambda: _death_save(8, ("take",)))
        return
    wolf = _dying_wolf()
    proposal = _stating(
        INITIATIVE if route == "initiative" else _first_aid(wolf), sphinx
    )
    named = () if route == "initiative" else (wolf,)
    _held(lambda: _turn(fighter, [proposal], named=named, stored=(sphinx,)))


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize(
    "sphinx",
    [
        lambda: _sphinx(spent=2),  # both uses spent
        lambda: _sphinx(spent=0, conditions=["stunned"]),
    ],
    ids=["no_use_left", "stunned"],
)
def test_a_holder_that_cannot_answer_is_never_asked(sphinx: Any) -> None:
    holder = sphinx()
    out, _ = _death_save(8, (), sphinx=holder)
    [record] = out["records"]
    assert not out["asked"] and _death_state(record).failures == 1


@pytest.mark.usefixtures("certified")
def test_a_range_stated_empty_rolls_unasked() -> None:
    out, _ = _death_save(8, (), stated=())
    assert not out["asked"] and _death_state(out["records"][0]).failures == 1


@pytest.mark.usefixtures("certified")
@pytest.mark.parametrize("spent", [True, False], ids=["spent", "unspent"])
def test_a_reaction_spent_in_the_encounter_is_not_asked(spent: bool) -> None:
    """In a tracked fight, a sphinx whose Reaction is spent (and whose own
    turn has not begun since) is not asked; its pair, unspent, is."""
    from afterworlds.models.dnd5e_state import SubjectReference
    from tests.pipeline.rpg.test_encounters import _fight

    sphinx, sheet = _sphinx(spent=0), _dying(_fighter())
    document = _fight((sheet, 20), (sphinx, 10))
    if spent:
        document, _ = coordination.react(
            document, SubjectReference(kind="creature", subject_id=sphinx.subject_id)
        )
    out, _ = _death_save(
        8,
        () if spent else ("take",),
        sphinx=sphinx,
        document=document,
        sheet=sheet,
    )
    assert bool(out["asked"]) is not spent
    assert _death_state(out["records"][0]).successes == (0 if spent else 1)


@pytest.mark.usefixtures("certified")
def test_a_take_earlier_in_the_turn_leaves_no_reaction_for_a_later_roll() -> None:
    """One Reaction: with no turn start of its own between, the sphinx that
    took on the first Initiative is not asked about the second."""
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    rolls = [_stating(INITIATIVE, sphinx), _stating(INITIATIVE, sphinx)]
    out = _turn(fighter, rolls, stored=(sphinx,), answers=("take",), faces=(9, 9))
    assert len(out["asked"]) == 1 and not out["unasked"]
    first, second = out["records"]
    assert first.total == second.total + 2
    assert _spent_use(first, sphinx) and not _spent_use(second, sphinx)


@pytest.mark.usefixtures("certified")
def test_reaction_coverage_on_these_routes_is_refused_before_any_die() -> None:
    fighter, sphinx = _fighter(), _sphinx(spent=0)
    cover = ReactionCoverage.model_validate(
        {"holder": _ref(sphinx), "rollers": [_ref(fighter)]}
    )
    claim = _stating(INITIATIVE, sphinx).model_copy(
        update={"auras_in_range": None, "reaction_coverage": (cover,)}
    )
    _held(
        lambda: _turn(fighter, [claim], stored=(sphinx,)),
        RefusalKind.INVALID_SELECTION,
    )


@pytest.mark.parametrize(
    ("chooser", "hidden"),
    [(("character", "me"), False), (None, False), (("character", "me"), True)],
    ids=["mine", "gm", "mine_hidden"],
)
def test_a_familiars_question_before_a_creatures_move_is_refused(
    chooser: tuple[str, str] | None, hidden: bool
) -> None:
    """A GameMaster creature's turn opening with a death save beside the
    Sojourner's familiar: its question would pause the Turn before the move,
    which only a pause after the last move can hold. The GameMaster's own
    holder asks in the same adjudication, and a hidden roll never asks the
    Sojourner, so neither is refused here."""
    from types import SimpleNamespace

    from afterworlds.pipeline.rpg import reaction_choices, service

    fighter, wolf = _fighter(), _dying_wolf()
    plan = reaction_choices.Answering(
        ("creature", "familiar"), frozenset({("creature", "w")}), chooser
    )
    opening = _edge(wolf)
    if hidden:
        opening = opening.model_copy(update={"visibility": RollVisibility.HIDDEN})
    prepared = SimpleNamespace(
        moves={1: object()},
        sheet=fighter,
        subjects={},
        proposals=[opening, _edge(wolf)],
        answering={0: (plan,)},
    )
    run = lambda: service._moves_alone(  # noqa: E731, SLF001
        prepared, D20RulesSystemAdapter(), False, ()  # type: ignore[arg-type]
    )
    if chooser is None or hidden:
        run()
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        run()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "Reaction choice before a creature's move" in caught.value.detail


@pytest.mark.usefixtures("certified")
def test_a_hidden_first_aid_never_asks_the_sojourners_familiar() -> None:
    """A hidden roll never asks the Sojourner, and the use is kept."""
    fighter = _fighter()
    familiar = _familiar(fighter, CreaturePresence.PRESENT)
    wolf = _dying_wolf()
    out = _turn(
        fighter,
        [_stating(_first_aid(wolf, RollVisibility.HIDDEN), familiar)],
        named=(wolf,),
        stored=(familiar,),
        faces=(8,),
    )
    assert "paused" not in out and not _taken(out)
    [record] = out["records"]
    assert not _spent_use(record, familiar)


@pytest.mark.usefixtures("certified")
def test_a_shown_first_aid_pauses_for_the_sojourners_familiar() -> None:
    fighter = _fighter()
    familiar = _familiar(fighter, CreaturePresence.PRESENT)
    wolf = _dying_wolf()
    out = _turn(
        fighter,
        [_stating(_first_aid(wolf), familiar)],
        named=(wolf,),
        stored=(familiar,),
        faces=(8,),
    )
    assert out["chooser"] == "sojourner"
    prompt = out["paused"].prompt
    assert "d20 shows 8" in prompt and "DC" not in prompt
