"""CRD Issue 15d (#231 M1, C27): Initiative under Burst of Ingenuity on
delivered Turns (``monsters-A-Z.md``:15976; Initiative is a Dexterity check,
``playing-the-game.md``:891).

A GameMaster-run Sphinx of Wonder stored in the story enters a fight with the
Fighter, by ``start_encounter`` and by ``join_encounter`` at the start of a
round. Its own Initiative die is drawn once on backend dice (every d20 shows
15), the GameMaster is asked once after it in the same adjudication, and the
recorded order reads the answered total. From the store: the order, the use
spent, and the sphinx starting the fight with its Reaction spent until its
first turn. Nothing on the player's surfaces names the sphinx or its trait.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import damage
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_reaction_choice_turns as choices
from tests.pipeline.orchestrator.test_m1_contributor_turns import _read
from tests.pipeline.orchestrator.test_relentless_fall_turn import rolled  # noqa: F401

_D20 = 15  # every backend d20 (test_relentless_fall_turn._faces)
_DISCLOSING = ("sphinx", "burst", "ingenuity", "wonder", "quill")


def _ref(kind: str, subject_id: Any) -> dict[str, str]:
    return {"kind": kind, "subject_id": str(subject_id)}


def _entry(
    operation: str, combatants: list[dict[str, str]], tie_order: list[dict[str, str]]
) -> dict[str, Any]:
    return {
        "check_label": "Combat",
        "subsystem_tag": "encounter",
        "visibility": "shown",
        "operation": operation,
        "encounter": {"combatants": combatants, "tie_order": tie_order},
        # No other roller is within the sphinx's 30 feet; its own roll
        # needs no range.
        "auras_in_range": [],
    }


def _modifier(sphinx: Any) -> int:
    from afterworlds.ingestion.mechanical.representation import (
        CreatureInitiativeFact,
    )
    from afterworlds.pipeline.rpg.defense import facts_of

    [fact] = [
        f
        for f in facts_of(sphinx.index, sphinx.stored.state.template_record_key)
        if isinstance(f, CreatureInitiativeFact)
    ]
    assert fact.modifier is not None
    return int(fact.modifier)


def _order(session_factory: Any, rig: Any) -> list[tuple[str, int]]:
    document = _read(session_factory, rig.story_id).document
    assert document.encounter is not None
    return [(e.subject.kind, e.total) for e in document.encounter.order]


def _known_only(monkeypatch: pytest.MonkeyPatch, adjudication: Any) -> None:
    """The rig's subject reader, refusing a creature id the story does not
    hold (as production's does), so a placeholder reads as a newcomer."""
    real = adjudication._subject  # noqa: SLF001

    def subject(story: Any, ref: Any) -> Any:
        if ref.kind == "creature" and ref.subject_id != adjudication.goblin.subject_id:
            raise LookupError(ref.subject_id)
        return real(story, ref)

    monkeypatch.setattr(adjudication, "_subject", subject)


def _packageless(monkeypatch: pytest.MonkeyPatch, rig: Any, index: Any) -> None:
    """The 2b service's creation, less its package lookup: this rig stores no
    Rules Package ("absent: no package", as ``test_m1_gm_contract_turn``
    notes). The state is still validated against the bound index before the
    row is written under the story's binding."""
    from afterworlds.pipeline.rpg import encounters
    from afterworlds.services.dnd5e_state import service as state_service
    from afterworlds.services.dnd5e_state.validation import validate_creature

    def create(
        session: Any, story_id: Any, name: str, _pkg: Any, state: Any, **kw: Any
    ) -> Any:
        assert not validate_creature(index, state), validate_creature(index, state)
        return state_store.create_creature(
            session, story_id, name, state, rig.sheet.stored.binding, **kw
        )

    monkeypatch.setattr(encounters.state_service, "create_creature", create)
    assert encounters.state_service is state_service


def _undisclosed(result: Any, sphinx: Any) -> None:
    for text in (result.pipeline_error_summary or "", result.delivered_output or ""):
        lowered = text.lower()
        assert str(sphinx.subject_id) not in lowered
        for word in _DISCLOSING:
            assert word not in lowered, text


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_a_delivered_start_reads_the_gamemasters_burst_on_the_sphinxs_initiative(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
    answer: str,
    spent: int,
) -> None:
    rig, adjudication, sphinx, provider = choices._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer]
    )
    try:
        me = _ref("character", rig.sheet.sheet_id)
        it = _ref("creature", sphinx.subject_id)
        adjudication.rolls = [_entry("start_encounter", [me, it], [me, it])]
        delivered = rig.turn("A riddling sphinx blocks the road. We fight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert rolled == ["1d20", "1d20"]  # each die drawn once
        [asked] = provider.asked  # its own roll only: the Fighter's is out of range
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["roll"]["roller"]["subject_id"] == str(sphinx.subject_id)
        assert question["amount"] == 2 and question["roll"]["d20"] == [_D20]
        sphinx_total = _D20 + _modifier(sphinx) + 2 * spent
        totals = dict(_order(session_factory, rig))
        assert totals["creature"] == sphinx_total
        assert choices._expended(session_factory, sphinx) == spent  # noqa: SLF001
        document = _read(session_factory, rig.story_id).document
        # The take is applied after the start's event: it begins spent.
        assert damage.reaction_gone(document, sphinx) is bool(spent)
        _undisclosed(delivered, sphinx)
        # The audit row (one record, two dice) states the take on the
        # sphinx's die (index 1), agreeing with the stored order.
        [row] = choices._audits(session_factory, rig)  # noqa: SLF001
        stated = json.loads(row.modifiers_json)
        mine = next(r for r in stated["rolls"] if r["members"][0]["kind"] == "creature")
        assert (
            mine["total"]
            == sphinx_total
            == mine["chosen"] + mine["modifier"] + mine.get("reaction", 0)
        )
        assert [t["die"] for t in stated.get("reactions", [])] == [1] * spent
        # Roll evidence: an in-pass GameMaster answer stays unverified and
        # names neither the holder nor its trait (15b-52).
        for proof in choices._evidence(  # noqa: SLF001
            session_factory, rig, delivered.turn_id
        ):
            shown = proof.model_dump_json()
            assert str(sphinx.subject_id) not in shown
            assert "Burst" not in shown, shown
    finally:
        rig.orch.close()


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_a_newcomer_sphinx_takes_burst_on_its_own_entry_initiative(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
    answer: str,
    spent: int,
) -> None:
    """The ordinary way a sphinx enters: the GameMaster names its stat block
    (a newcomer). Its instance is created with the start, and a take's spent
    use is in the state it is created with (it has no row to update before),
    with its Reaction spent in the new fight. The story's other stored sphinx
    stands out of range (``auras_in_range: []``) and is never asked."""
    from afterworlds.pipeline.rpg import burst

    rig, adjudication, stored, provider = choices._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer]
    )
    _known_only(monkeypatch, adjudication)
    _packageless(monkeypatch, rig, stored.index)
    try:
        me = _ref("character", rig.sheet.sheet_id)
        new = _ref("creature", uuid4())  # a placeholder: code mints the id
        start = _entry("start_encounter", [me, new], [me, new])
        start["encounter"]["newcomers"] = [
            {"subject": new, "name": "Riddle", "template": burst.SPHINX_OF_WONDER}
        ]
        adjudication.rolls = [start]
        delivered = rig.turn("A second sphinx lands beside the first. We fight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert rolled == ["1d20", "1d20"] and len(provider.asked) == 1
        document = _read(session_factory, rig.story_id).document
        assert document.encounter is not None
        [entry] = [e for e in document.encounter.order if e.subject.kind == "creature"]
        assert entry.subject.subject_id != stored.subject_id
        with session_factory() as s:
            made = state_store.get_creature(s, entry.subject.subject_id)
        assert made is not None and made.display_name == "Riddle"
        expended = sum(
            c.expended
            for c in made.state.usage_counters or ()
            if c.counter_id.endswith(burst.ENTRY)
        )
        assert expended == spent
        assert choices._expended(session_factory, stored) == 0  # noqa: SLF001
        assert entry.total == _D20 + _modifier(stored) + 2 * spent
        taken = coordination.reaction_spent(
            document,
            SubjectReference(kind="creature", subject_id=entry.subject.subject_id),
        )
        assert taken is bool(spent)
        _undisclosed(delivered, stored)
    finally:
        rig.orch.close()


def test_without_the_fold_a_newcomers_take_fails_the_turn(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
) -> None:
    """Controlled negative: with no newcomer recognised, the take's spent use
    is written to a row that does not exist yet, and the whole Turn fails
    with nothing created (the defect the fold repairs)."""
    from afterworlds.pipeline.rpg import burst, encounters

    rig, adjudication, _, provider = choices._rig(  # noqa: SLF001
        session_factory, monkeypatch, ["take"]
    )
    _known_only(monkeypatch, adjudication)
    try:
        monkeypatch.setattr(encounters, "entering", lambda *_: {})
        me = _ref("character", rig.sheet.sheet_id)
        new = _ref("creature", uuid4())
        start = _entry("start_encounter", [me, new], [me, new])
        start["encounter"]["newcomers"] = [
            {"subject": new, "name": "Riddle", "template": burst.SPHINX_OF_WONDER}
        ]
        adjudication.rolls = [start]
        failed = rig.turn("A second sphinx lands beside the first. We fight.")
        assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(provider.asked) == 1  # failed at commit, after the ask
        # The defect itself: the spent use written to a row not made yet.
        assert "sheet effect application failed" in (
            failed.pipeline_error_summary or ""
        ), failed.pipeline_error_summary
        assert _read(session_factory, rig.story_id).document.encounter is None
    finally:
        rig.orch.close()


@pytest.mark.parametrize(("answer", "spent"), [("take", 1), ("decline", 0)])
def test_a_player_rolled_initiative_then_the_gamemasters_burst_is_delivered(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
    answer: str,
    spent: int,
) -> None:
    """Player-rolled dice: the start pauses for the Fighter's own Initiative
    die; reporting it is a deterministic advance that draws the sphinx's die
    and holds the GameMaster's question privately (no provider). The
    delivering Turn asks once, draws nothing more, and the order reads the
    answer. A replayed resume asks nothing and changes nothing."""
    from tests.pipeline.orchestrator import test_gamemaster_resume_turn as resume

    rig, adjudication, sphinx, sequences, gm = resume._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer]
    )
    try:
        me = _ref("character", rig.sheet.sheet_id)
        it = _ref("creature", sphinx.subject_id)
        adjudication.rolls = [_entry("start_encounter", [me, it], [me, it])]
        announced = rig.turn("A riddling sphinx blocks the road. We fight.")
        assert (
            announced.disposition is PipelineDisposition.DELIVERED
        ), announced.pipeline_error_summary
        assert rolled == []  # the Fighter's die is theirs
        ready = resume._report(sequences, rig, face=9)  # noqa: SLF001
        assert gm.asked == [] and rolled == ["1d20"]  # the sphinx's, once
        resumed = choices._resume(rig, ready)  # noqa: SLF001
        assert (
            resumed.disposition is PipelineDisposition.DELIVERED
        ), resumed.pipeline_error_summary
        [asked] = gm.asked
        question = json.loads(asked.rendered_blocks[-1].text.split("\n")[1])[0]
        assert question["roll"]["roller"]["subject_id"] == str(sphinx.subject_id)
        assert question["roll"]["d20"] == [_D20] and rolled == ["1d20"]
        totals = dict(_order(session_factory, rig))
        assert totals["creature"] == _D20 + _modifier(sphinx) + 2 * spent
        assert choices._expended(session_factory, sphinx) == spent  # noqa: SLF001
        _undisclosed(resumed, sphinx)
        # Ledger rows: each total is its face plus its own stated modifiers;
        # the take is the sphinx's row's alone.
        rows = {
            tuple(json.loads(r.raw_rolls_json)): r
            for r in choices._audits(session_factory, rig)  # noqa: SLF001
        }
        theirs, mine = rows[(9,)], rows[(_D20,)]
        choices._explained(theirs, 9)  # noqa: SLF001
        choices._explained(mine, _D20)  # noqa: SLF001
        assert choices._reaction_modifiers(theirs) == []  # noqa: SLF001
        assert choices._reaction_modifiers(mine) == [2] * spent  # noqa: SLF001
        assert mine.total == totals["creature"]
        again = choices._resume(rig, ready)  # noqa: SLF001
        assert again.disposition is PipelineDisposition.PIPELINE_ERROR
        assert len(gm.asked) == 1 and rolled == ["1d20"]
    finally:
        rig.orch.close()


def test_an_unstated_range_beside_another_roller_is_asked_and_writes_nothing(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
) -> None:
    rig, adjudication, sphinx, provider = choices._rig(  # noqa: SLF001
        session_factory, monkeypatch, []
    )
    try:
        me = _ref("character", rig.sheet.sheet_id)
        it = _ref("creature", sphinx.subject_id)
        start = _entry("start_encounter", [me, it], [me, it])
        del start["auras_in_range"]
        before = rig.revisions()
        adjudication.rolls = [start]
        refused = rig.turn("A riddling sphinx blocks the road. We fight.")
        assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
        assert rolled == [] and not provider.asked and rig.revisions() == before
        _undisclosed(refused, sphinx)
    finally:
        rig.orch.close()


@pytest.mark.parametrize(
    ("answer", "first"), [("take", "creature"), ("decline", "character")]
)
def test_a_sphinx_joining_at_a_rounds_start_is_ranked_on_its_answered_total(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811
    answer: str,
    first: str,
) -> None:
    """The Fighter's standing total is one above the sphinx's die as rolled:
    a take puts the arrival first, a decline second; the standing total is
    unchanged, and the arrival acts in this round."""
    rig, adjudication, sphinx, provider = choices._rig(  # noqa: SLF001
        session_factory, monkeypatch, [answer]
    )
    try:
        standing = _D20 + _modifier(sphinx) + 1
        hero = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
        with session_factory() as s:
            read = coordination.read(s, rig.story_id)
            document, start = coordination.start_encounter(
                read.document or TurnCoordination(),
                (InitiativeEntry(subject=hero, total=standing),),
                encounter_id=uuid4(),
            )
            coordination.commit(s, read, document, (start,), turn_id=uuid4(), now="t")
            s.commit()
        me = _ref("character", rig.sheet.sheet_id)
        it = _ref("creature", sphinx.subject_id)
        tie = [it, me] if first == "creature" else [me, it]
        adjudication.rolls = [_entry("join_encounter", [it], tie)]
        delivered = rig.turn("The sphinx swoops down to join the fight.")
        assert (
            delivered.disposition is PipelineDisposition.DELIVERED
        ), delivered.pipeline_error_summary
        assert rolled == ["1d20"] and len(provider.asked) == 1
        order = _order(session_factory, rig)
        assert [k for k, _ in order][0] == first
        assert dict(order)["character"] == standing
        took = answer == "take"
        assert dict(order)["creature"] == standing - 1 + 2 * took
        assert choices._expended(session_factory, sphinx) == int(took)  # noqa: SLF001
        _undisclosed(delivered, sphinx)
    finally:
        rig.orch.close()
