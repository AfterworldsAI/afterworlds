"""CRD Issue 15d (#231 M1): the GameMaster awards Heroic Inspiration in an
ordinary delivered Turn, and the Sojourner spends it on a later roll.

The real orchestrator, adjudication pass and action-resolution sequence on a
real database (``test_reroll_turn``'s rig); the GameMaster is scripted. The
award executes on recorded, certified C25 with nothing patched, and refuses
by name on recorded C24's content; over HTTP on the published C25:
``tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py``.

What is proved: the award comes after the Turn's operations, in the Turn
where it is earned. With no roll, and beside a roll that resolves without
pausing, it is delivered once, audited last with the Turn, the Writer told
code's words and never the reason; reloaded, a later roll offers the reroll
and spending it clears the flag. A hidden reroll that spends it in the same
Turn is followed by the award (gained, not lost), told without telling the
outcome apart. A Turn that pauses for the Sojourner (a reroll taken or
declined) keeps it pending on the sequence's backend plan; the resume gives
it once after the last die, and a failed resume rolls it back with the rest.
A fall moves it after the fall, or onto the fall's own sequence. A contest
refuses it; a duplicate is lost; untyped or malformed, the Turn fails and
nothing is written.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
import sqlalchemy as sa

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.models.enums import RollVisibility, RpgInteractionPhase
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderCallRequest
from afterworlds.pipeline.rpg import capability, inspiration, rerolls
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.models import AdjudicationPassResult
from tests.pipeline.orchestrator import test_relentless_fall_turn as fallen
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator.test_relentless_fall_turn import rolled
from tests.pipeline.orchestrator.test_reroll_turn import (
    HEROIC_AT_0,
    _attack_turn,
    _audit,
    _breath_turn,
    _delivered,
    faces,
    opened,
    typed_index,
)
from tests.pipeline.rpg import test_rage as rage_state
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_inspiration_award import (
    C24_AWARD_PIN,
    C25_AWARD_PIN,
    _release,
    c24_lifted,
    c25_selected,
)

__all__ = ["c25_selected", "faces", "opened", "rolled"]  # fixtures used by pytest

REASON = "Held the collapsing bridge so the villagers could cross"
MARKER = "gm-only-award-marker-4c1e"
GIVEN = "The GameMaster gives the character Heroic Inspiration."


class _Awarding(_FakeProvider):
    """The scripted GameMaster, with ``EXTRA`` beside its rolls."""

    extra: dict[str, Any] = {}

    def call(self, request: ProviderCallRequest) -> Any:
        result = super().call(request)
        [part] = result.content_parts
        part.tool_input.update(type(self).extra)  # type: ignore[union-attr]
        return result


@pytest.fixture()
def gm(monkeypatch: pytest.MonkeyPatch) -> type[_Awarding]:
    monkeypatch.setattr(reroll, "_FakeProvider", _Awarding)
    monkeypatch.setattr(_Awarding, "extra", {})
    return _Awarding


def _awarding(reason: str = REASON) -> dict[str, Any]:
    return {"heroic_inspiration_award": {"reason": reason}}


def _told(world: Any) -> str:
    writer = world.rig.orch._writer_service  # noqa: SLF001
    return "\n".join(e.content for e in writer.calls[-1][0].pass_forward_ledger.entries)


def _awards(world: Any) -> list[dict[str, Any]]:
    rows = [(json.loads(r.modifiers_json), r) for r in _audit(world)]
    return [
        {**m, "effects": json.loads(r.sheet_effects_json)}
        for m, r in rows
        if isinstance(m, dict) and m.get("operation") == inspiration.AWARD
    ]


def _stored_nowhere(world: Any, marker: str) -> None:
    with world.rig.session_factory() as s:
        metadata = sa.MetaData()
        metadata.reflect(s.get_bind())
        for t in metadata.sorted_tables:
            assert marker not in repr(s.execute(sa.select(t)).all()), t.name


def test_an_award_is_delivered_reloaded_and_spent_on_a_later_roll(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    world = opened(index=typed_index(c25_selected), species="human")
    assert world.state().heroic_inspiration is False
    gm.extra = _awarding()
    world.adjudication.rolls = []
    result = _delivered(world.rig.turn("I hold the bridge until the last one is over."))
    # Code's words reach the Writer and the Turn's result; the reason never.
    told = _told(world)
    assert GIVEN in told
    assert REASON not in told
    views = result.rpg_adjudication_result.writer_views
    assert [v.check_label for v in views] == ["Heroic Inspiration"]
    assert REASON not in json.dumps([v.model_dump(mode="json") for v in views])
    assert world.drawn == []  # no die
    # Audited once with the Turn; reloaded from the store, it is held.
    [award] = _awards(world)
    assert (award["outcome"], award["before"], award["reason"]) == (
        "gained",
        False,
        REASON,
    )
    assert [e["target"] for e in award["effects"]] == ["heroic_inspiration"]
    assert world.state().heroic_inspiration is True
    # A later Turn's attack offers the reroll; spending it clears the flag.
    gm.extra = {}
    faces[:] = [4, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing my club at the wolf."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert HEROIC_AT_0 in [o.option_id for o in view.pending_decision.options]
    ready = world.answer(HEROIC_AT_0)
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    _delivered(world.resume(ready.sequence_id))
    assert world.state().heroic_inspiration is False
    assert len(_awards(world)) == 1


def test_beside_a_roll_it_lands_after_it_in_the_same_turn(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    """The Turn where it is earned: no extra Turn, and never spent on the
    Turn's own die (not held at its start, the attack offers no reroll)."""
    world = opened(index=typed_index(c25_selected), species="human")
    gm.extra = _awarding()
    faces[:] = [4, 15]
    world.adjudication.rolls = _attack_turn(world)
    result = _delivered(world.rig.turn("I swing at the wolf, heroically."))
    assert world.sequences.current(world.rig.story_id) is None  # never paused
    labels = [v.check_label for v in result.rpg_adjudication_result.writer_views]
    assert labels[-1] == "Heroic Inspiration" and len(labels) > 1
    rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    assert rows[-1]["operation"] == inspiration.AWARD  # audited last
    assert rows[-1]["outcome"] == "gained"
    assert world.state().heroic_inspiration is True
    assert GIVEN in _told(world) and REASON not in _told(world)


def test_a_hidden_spend_in_the_same_turn_is_followed_by_the_award(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    """Spent by the standing preference on a hidden natural 1, then given:
    gained, and the Writer cannot tell that apart from a duplicate."""
    world = opened(
        index=typed_index(c25_selected),
        species="human",
        heroic_inspiration=True,
        heroic_inspiration_hidden_reroll=rerolls.HIDDEN_NATURAL_1,
    )
    gm.extra = _awarding()
    world.adjudication.rolls = _breath_turn(world, "hidden")
    faces[:] = [1, 20]
    result = _delivered(world.rig.turn("I brace."))
    assert world.drawn.count("1d20") == 2  # the hidden reroll was taken
    [award] = _awards(world)
    assert (award["outcome"], award["before"]) == ("gained", False)
    assert world.state().heroic_inspiration is True
    [view] = [
        v
        for v in result.rpg_adjudication_result.writer_views
        if v.check_label == inspiration.LABEL
    ]
    assert "lost" not in view.player_facing_summary
    assert "holds at most one" in view.player_facing_summary
    assert "reroll" not in _told(world).lower()


#: The backend tables that hold the GameMaster's reason: the award's audit
#: row and, while pending, the sequence's plan.
BACKEND = {"rpg_roll_audit", "action_resolution_sequences"}


def _stored_only_backend(world: Any, marker: str) -> None:
    with world.rig.session_factory() as s:
        metadata = sa.MetaData()
        metadata.reflect(s.get_bind())
        for t in metadata.sorted_tables:
            if t.name not in BACKEND:
                assert marker not in repr(s.execute(sa.select(t)).all()), t.name


def _paused_award(world: Any, gm: type[_Awarding], faces: list[int]) -> None:
    """Held, a shown attack's 4 offers the reroll: the Turn pauses, and its
    award waits with the sequence, given nowhere yet."""
    gm.extra = _awarding(MARKER)
    faces[:] = [4, 15]
    world.adjudication.rolls = _attack_turn(world)
    _delivered(world.rig.turn("I swing at the wolf, heroically."))
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert MARKER not in view.model_dump_json()  # the player's view of it
    assert world.state().heroic_inspiration is True and _awards(world) == []
    assert GIVEN not in _told(world) and MARKER not in _told(world)
    gm.extra = {}


@pytest.mark.parametrize(
    ("answer", "outcome", "held"),
    [(HEROIC_AT_0, "gained", False), (rerolls.KEEP, "lost", True)],
    ids=["reroll_taken", "reroll_declined"],
)
def test_a_paused_turn_gives_it_once_after_its_last_roll(
    opened: Any,
    faces: list[int],
    gm: type[_Awarding],
    c25_selected: Any,
    caplog: pytest.LogCaptureFixture,
    answer: str,
    outcome: str,
    held: bool,
) -> None:
    """The award is not lost to the pause: the resume gives it after the
    attack's last die, on the holding it leaves (the reroll spends the one
    held, so it is gained; kept, the new one is lost). Never spent on the
    Turn's own die; delivered once; a replayed resume adds nothing."""
    world = opened(
        index=typed_index(c25_selected), species="human", heroic_inspiration=True
    )
    with caplog.at_level(logging.DEBUG):
        _paused_award(world, gm, faces)
        ready = world.answer(answer)
        assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
        resumed = _delivered(world.resume(ready.sequence_id))
    [award] = _awards(world)
    assert (award["outcome"], award["before"], award["reason"]) == (
        outcome,
        held,
        MARKER,
    )
    rows = [json.loads(r.modifiers_json) for r in _audit(world)]
    assert rows[-1]["operation"] == inspiration.AWARD  # after the ledger's rows
    assert {r.turn_id for r in _audit(world)} == {str(resumed.turn_id)}
    assert world.state().heroic_inspiration is True
    told = _told(world)
    assert (GIVEN if outcome == "gained" else "this one is lost") in told
    assert MARKER not in told
    views = resumed.rpg_adjudication_result.writer_views
    assert MARKER not in json.dumps([v.model_dump(mode="json") for v in views])
    again = world.resume(ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert len(_awards(world)) == 1
    _stored_only_backend(world, MARKER)
    assert MARKER not in caplog.text


def test_a_resume_whose_award_certification_moved_fails_and_keeps_it(
    opened: Any,
    faces: list[int],
    gm: type[_Awarding],
    c25_selected: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-checked on the final delivery: a pin that moved meanwhile fails
    the delivery before the Writer, nothing lands (the spend neither), and
    the sequence stays ready; once certified again, it gives it once."""
    world = opened(
        index=typed_index(c25_selected), species="human", heroic_inspiration=True
    )
    _paused_award(world, gm, faces)
    ready = world.answer(HEROIC_AT_0)
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C24_AWARD_PIN)
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "[incompatible_certification]" in (failed.pipeline_error_summary or "")
    assert _awards(world) == [] and _audit(world) == []
    assert world.state().heroic_inspiration is True
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C25_AWARD_PIN)
    _delivered(world.resume(ready.sequence_id))
    assert [a["outcome"] for a in _awards(world)] == ["gained"]


def test_a_failed_resume_rolls_back_and_the_retry_awards_once(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    world = opened(
        index=typed_index(c25_selected), species="human", heroic_inspiration=True
    )
    _paused_award(world, gm, faces)
    ready = world.answer(HEROIC_AT_0)
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert _awards(world) == []
    assert world.state().heroic_inspiration is True  # the spend rolled back too
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert [a["outcome"] for a in _awards(world)] == ["gained"]
    assert world.state().heroic_inspiration is True


def test_a_failed_delivery_rolls_back_and_the_retry_awards_once(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    world = opened(index=typed_index(c25_selected), species="human")
    gm.extra = _awarding()
    world.adjudication.rolls = []
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.rig.turn("I hold the bridge.")
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.state().heroic_inspiration is False and _audit(world) == []
    writer.raise_exc = None
    _delivered(world.rig.turn("I hold the bridge."))
    # A later Turn with no award changes nothing.
    gm.extra = {}
    _delivered(world.rig.turn("I catch my breath."))
    assert world.state().heroic_inspiration is True
    assert [a["outcome"] for a in _awards(world)] == ["gained"]


def test_a_duplicate_is_lost_not_stacked(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    world = opened(
        index=typed_index(c25_selected), species="human", heroic_inspiration=True
    )
    gm.extra = _awarding()
    world.adjudication.rolls = []
    _delivered(world.rig.turn("I hold the bridge again."))
    [award] = _awards(world)
    assert (award["outcome"], award["effects"]) == ("lost", [])
    assert world.state().heroic_inspiration is True
    assert "this one is lost" in _told(world)


def test_on_c24_the_award_refuses_by_name_and_writes_nothing(
    opened: Any,
    faces: list[int],
    gm: type[_Awarding],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recorded C24's content, certified as C24 was: the award is prose."""
    index = typed_index(c24_lifted())
    monkeypatch.setattr(
        capability,
        "CERTIFIED_RELEASE",
        _release(index.binding.mechanical_projection_uuid),
    )
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C24_AWARD_PIN)
    world = opened(index=index, species="human")
    gm.extra = _awarding()
    for rolls in ([], _attack_turn(world)):
        world.adjudication.rolls = rolls
        result = world.rig.turn("I hold the bridge.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        assert "[missing_authority]" in summary and inspiration.AWARD_REF in summary
        assert world.drawn == [] and world.wolf_hp() == 40  # before any die
        assert world.state().heroic_inspiration is False and _audit(world) == []
    assert world.rig.orch._writer_service.calls == []  # noqa: SLF001


def test_beside_a_contest_it_is_refused_before_any_die(
    opened: Any, faces: list[int], gm: type[_Awarding], c25_selected: Any
) -> None:
    """A contest is audited from its event ledger (Group 17), which a
    die-less record does not join: refused, nothing rolled or written."""
    world = opened(index=reroll._s1_typed())
    me = {"subject": reroll._ref(world.me), "ability": "strength", "skill": "athletics"}
    wolf = {
        "subject": reroll._ref(world.foe),
        "ability": "strength",
        "skill": "athletics",
    }
    gm.extra = _awarding()
    world.adjudication.rolls = [
        {
            "check_label": "Arm wrestling",
            "subsystem_tag": "contest",
            "visibility": "shown",
            "operation": "contest",
            "contest": {
                "initiator": me,
                "resister": wolf,
                "stakes": "the bone",
                "counterpart_perceived": True,
            },
        }
    ]
    result = world.rig.turn("I wrestle the bone from the wolf.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "with a contest" in (result.pipeline_error_summary or "")
    assert world.drawn == [] and _audit(world) == []
    assert world.state().heroic_inspiration is False


class _AwardsBesideTheFall(fallen._Prepares):
    """The fall rig's adjudication surface, with the GameMaster's award as
    ``adjudicate`` returns it: the Turn's last record and view."""

    def adjudicate(self, *args: Any, **__: Any) -> AdjudicationPassResult:
        sheet = args[2]
        award = inspiration.record(
            sheet, MARKER, inspiration.check(sheet), held=False, gm_cheating=False
        )
        return AdjudicationPassResult(
            proposals=(award,),
            writer_views=(inspiration.writer_view(award),),
            heroic_inspiration_award=award,
        )


class _SpendsHiddenThenAwards(fallen._Prepares):
    """A hidden save whose reroll spent the held Heroic Inspiration, then
    the award, told neutrally beside it, as the pass returns them."""

    def adjudicate(self, *args: Any, **__: Any) -> AdjudicationPassResult:
        sheet = args[2]
        spent = fallen.CHARMED.model_copy(
            update={
                "visibility": RollVisibility.HIDDEN,
                "sheet_effects": (
                    SheetEffect(
                        target="heroic_inspiration",
                        operation="set",
                        value_json="false",
                        subject_kind="character",
                        subject_id=sheet.sheet_id,
                    ),
                ),
            }
        )
        award = inspiration.record(
            sheet,
            MARKER,
            inspiration.check(sheet),
            held=inspiration.held_after(sheet, (spent,)),
            gm_cheating=False,
        )
        return AdjudicationPassResult(
            proposals=(spent, award),
            writer_views=(
                D20RulesSystemAdapter().to_writer_view(spent),
                inspiration.writer_view(award, beside_hidden=True),
            ),
            heroic_inspiration_award=award,
        )


def _falling(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    current: int,
    adjudication: fallen._Prepares | None = None,
    held: bool = False,
) -> Any:
    hero = rage_state._with_state(
        fallen._raging(11, current=current), heroic_inspiration=held
    )
    return fallen._turned(
        session_factory,
        monkeypatch,
        adjudication or _AwardsBesideTheFall(),
        barbarian=hero,
    )


def _fall_awards(rig: Any) -> list[tuple[str, dict[str, Any]]]:
    return [
        (r.check_label, json.loads(r.modifiers_json))
        for r in fallen.spatial._audit_rows(rig)  # noqa: SLF001
    ]


def test_beside_a_fall_it_lands_after_the_fall(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """The move's fall joins the Turn after adjudication; the award moves
    after it, settled on the holding the fall leaves, in the same Turn."""
    for rig, _sequences in _falling(session_factory, monkeypatch, current=80):
        _delivered(rig.turn("I walk over to the mill door."))
        audited = _fall_awards(rig)
        assert [label for label, _ in audited] == ["Falling 10 ft", inspiration.LABEL]
        assert audited[-1][1]["outcome"] == "gained"
        assert fallen._stored(rig).stored.state.heroic_inspiration is True
        assert MARKER not in json.dumps(rig.seen.writer)


def test_a_fall_that_asks_the_sojourner_gives_it_on_its_resume(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """A fall that asks Relentless Rage's question is its own sequence: the
    announce Turn gives nothing, the resume gives it after the fall, once."""
    for rig, sequences in _falling(session_factory, monkeypatch, current=fallen.AT):
        ready = fallen._answered(rig, sequences, "relentless_rage")
        assert _fall_awards(rig) == []
        assert fallen._stored(rig).stored.state.heroic_inspiration is False
        delivered = fallen._resumed(rig, ready.sequence_id)
        audited = _fall_awards(rig)
        assert [label for label, _ in audited][-1] == inspiration.LABEL
        assert [label for label, _ in audited].count(inspiration.LABEL) == 1
        assert audited[-1][1]["outcome"] == "gained"
        assert {r.turn_id for r in fallen.spatial._audit_rows(rig)} == {  # noqa: SLF001
            str(delivered.turn_id)
        }
        assert fallen._stored(rig).stored.state.heroic_inspiration is True
        assert MARKER not in json.dumps(rig.seen.writer)
        again = rig.orch.orchestrate_rpg_resume(
            rig.story_id,
            rig.node_id,
            ready.sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=fallen.spatial.SOJOURNER,
        )
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert [label for label, _ in _fall_awards(rig)].count(inspiration.LABEL) == 1


def test_a_fall_sequence_after_a_hidden_spend_tells_the_award_neutrally(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> None:
    """The announce Turn's hidden save spent the held one; its fall asks
    Relentless Rage. The resume gives the award (gained, on the holding the
    spend left) without telling gained from lost: "gained" would reveal the
    hidden spend, which the fall's own sequence does not hold."""
    for rig, sequences in _falling(
        session_factory,
        monkeypatch,
        current=fallen.AT,
        adjudication=_SpendsHiddenThenAwards(),
        held=True,
    ):
        ready = fallen._answered(rig, sequences, "relentless_rage")
        assert fallen._stored(rig).stored.state.heroic_inspiration is False
        assert inspiration.LABEL not in [label for label, _ in _fall_awards(rig)]
        fallen._resumed(rig, ready.sequence_id)
        audited = _fall_awards(rig)
        assert [label for label, _ in audited].count(inspiration.LABEL) == 1
        assert audited[-1][1]["outcome"] == "gained"
        assert fallen._stored(rig).stored.state.heroic_inspiration is True
        told = json.dumps(rig.seen.writer)
        assert "holds at most one" in told
        assert GIVEN not in told and "this one is lost" not in told
        assert MARKER not in told


@pytest.mark.parametrize(
    "extra",
    [
        {"heroic_inspiration_award": {"reason": MARKER, "recipient": "creature"}},
        {"heroic_inspiration_award": {"reason": ""}},
        {"heroic_inspiration_award": {"reason": MARKER * 40}},
        {"heroic_inspiration_award": {MARKER: True}},
    ],
    ids=["a_recipient", "no_reason", "too_long", "extra_field"],
)
def test_a_malformed_award_fails_closed_and_shows_nothing(
    opened: Any,
    faces: list[int],
    gm: type[_Awarding],
    extra: dict[str, Any],
    c25_selected: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    world = opened(index=typed_index(c25_selected), species="human")
    gm.extra = extra
    world.adjudication.rolls = []
    with caplog.at_level(logging.DEBUG):
        result = world.rig.turn("I hold the bridge.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert result.pipeline_error_summary == (
        "adjudication pass failed: Adjudication tool input failed schema validation"
    )
    assert MARKER not in result.model_dump_json()
    assert MARKER not in caplog.text
    assert world.state().heroic_inspiration is False and _audit(world) == []
    _stored_nowhere(world, MARKER)
