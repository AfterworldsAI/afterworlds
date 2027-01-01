"""CRD Issue 15d (#231 M1): the Sojourner's Retaliation answered by the
GameMaster's Parry, on ordinary delivered Turns.

A Knight (``monsters-A-Z.md``:10272 Greatsword, :10280 Parry +2) hits a
Berserker 10 at a legal maximum from within 5 feet on its turn. The announce
Turn rolls the Greatsword and pauses for the player's Retaliation choice.
Taken, the Club's d20 hits the Knight's AC exactly, so the advancement holds
the GameMaster's Parry question privately; the resume Turn asks it (forced
``decide_reaction``), applies the answer and narrates. Let go, nothing more
is drawn or asked.

Authority: the recorded, selected C27 release (Parry typed, ``_c27``) and
C23's Retaliation facts (``typed_index``). Only the provider and the dice are
scripted.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    HitPointGain,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
)
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.provider._models import ProviderToolCallPart
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.roll_evidence import (
    EvidenceBasis,
    RollEvidenceState,
    read_turn_roll_evidence,
)
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.services.dnd5e_state import coordination, holdings, validation
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, create_item
from tests.pipeline.orchestrator import test_retaliation_turn as rt
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_parry_turns import KNIGHT, _c27
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_retaliation import BERSERKER, typed_index
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Backend dice: every d20 15, every other die 3 (kept as their sum).
    Each expression drawn is recorded."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        count, _, rest = expression.partition("d")
        d20 = rest.startswith("20")
        raw = (15 if d20 else 3,) * int(count)
        return DiceResult(
            expression=expression, raw_rolls=raw, chosen=15 if d20 else sum(raw)
        )

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


TAKE, LET_GO = rt.TAKE, rt.LET_GO
KNIGHT_HP = 52
KNIGHT_AC = 18  # monsters-A-Z.md Knight; the Club's 15 + 3 meets it exactly
#: Greatsword 2d6 + 3 Slashing plus 1d8 Radiant, every die 3.
GREATSWORD = 3 + 3 + 3 + 3
#: Club 1d4 (3) + Strength modifier (-1).
CLUB = 3 - 1
SECRETS = ("knight", "greatsword", "parry", "radiant")


class _GameMaster:
    """The binding's provider: one scripted ``decide_reaction`` answer per
    question, attesting the Knight's Greatsword in hand; any other call
    fails."""

    def __init__(self) -> None:
        self.answers: list[str] = []
        self.asked: list[Any] = []

    def call(self, request: Any) -> Any:
        assert request.forced_tool_name == DECIDE_REACTION_TOOL_NAME
        self.asked.append(request)
        decision = {
            "question": 0,
            "decision": self.answers.pop(0),
            "weapon": "Greatsword",
            "basis": "the knight's greatsword is drawn",
        }
        part = ProviderToolCallPart(
            tool_name=DECIDE_REACTION_TOOL_NAME, tool_input={"decisions": [decision]}
        )
        result = _FakeProvider([]).call(request)
        return result.model_copy(update={"content_parts": [part]})


class _Pass(rt._Pass):  # noqa: SLF001
    def ask_reaction(self, *a: Any, **kw: Any) -> Any:
        return self.service.ask_reaction(*a, **kw)


@pytest.fixture()
def world(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> Iterator[tuple[rt._World, _GameMaster]]:  # noqa: SLF001
    index = typed_index()
    state = legal_character(
        index, "classes.barbarian", 10, subclass=BERSERKER, hit_die=DieSize.D12
    ).model_copy(
        update={
            "hit_point_gains": (HitPointGain(method="level_1"),)
            + (HitPointGain(method="fixed"),) * 9
        }
    )
    maximum, why = sheet_legality.stated_maximum(index, state)
    assert maximum is not None and maximum > GREATSWORD, why
    state = state.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )
    assert sheet_legality.hit_point_failures(index, state) == ()
    hero = srd_character(state, index=index)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    # As test_retaliation_turn: this store has no rules package, so the club's
    # admission reads the character's binding from the typed authority.
    monkeypatch.setattr(holdings, "require_current", lambda *_a, **_k: None)
    monkeypatch.setattr(holdings, "authority_index", lambda *_a, **_k: index)
    adjudication = _Pass(session_factory)
    rig = spatial._make_rig(session_factory, adjudication=adjudication)  # noqa: SLF001
    adjudication.sheet_id = rig.sheet.sheet_id
    knight_state = _creature(KNIGHT, hp=KNIGHT_HP).stored.state.model_copy(
        update={"hazards": ()}
    )
    assert validation.validate_creature(index, knight_state) == ()
    assert validation.creature_readiness(knight_state) == ()
    with session_factory() as s:
        knight = state_store.create_creature(
            s, rig.story_id, "Ser Hale", knight_state, index.binding, now="t"
        ).creature_id
        create_item(
            s,
            index,
            Holder(HolderKind.CHARACTER, rig.sheet.sheet_id),
            "equipment.weapons.club",
            equipped=True,
            now="t",
        )
        read = coordination.read(s, rig.story_id)
        order = (
            InitiativeEntry(
                subject=SubjectReference(kind="creature", subject_id=knight), total=20
            ),
            InitiativeEntry(
                subject=SubjectReference(
                    kind="character", subject_id=rig.sheet.sheet_id
                ),
                total=10,
            ),
        )
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        coordination.commit(s, read, doc, (start,), turn_id=uuid4(), now="t")
        s.commit()
    session_state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001

    def current(_story: UUID) -> tuple[Any, Any]:
        return session_state, adjudication.character()

    rig.orch._rpg_session_sheet_resolver = current  # noqa: SLF001
    gm = _GameMaster()
    provider = rig.orch._provider_resolver.resolve_for_turn(  # noqa: SLF001
        None, None
    ).adapter
    monkeypatch.setattr(type(provider), "call", lambda _self, r: gm.call(r))
    # The Knight in play, as the pass loads it, types Parry under C27.
    _c27(
        adjudication._subject(
            rig.story_id, SubjectReference(kind="creature", subject_id=knight)
        )
    )  # noqa: SLF001
    made = rt._World(rig, adjudication, knight)  # noqa: SLF001
    made.sequences = _sequences(made, current)
    try:
        yield made, gm
    finally:
        rig.orch.close()


def _sequences(
    world: rt._World, current: Any
) -> ActionResolutionService:  # noqa: SLF001
    """A fresh action-resolution service (a reload: it holds nothing but the
    store), wired as production's pipeline does."""
    made = ActionResolutionService(
        world.adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        world.rig.session_factory,
        current,
    )
    world.rig.orch._rpg_sequence_service = made  # noqa: SLF001
    return made


def _spent(world: rt._World, kind: str, subject: UUID) -> bool:  # noqa: SLF001
    with world.rig.session_factory() as s:
        document = coordination.read(s, world.rig.story_id).document
    ref = SubjectReference(kind=kind, subject_id=subject)  # type: ignore[arg-type]
    return coordination.reaction_spent(document, ref)


def _greatsword(world: rt._World, visibility: str) -> dict[str, Any]:  # noqa: SLF001
    swing = rt._bite(world, visibility)  # noqa: SLF001
    swing["check_label"] = "The knight swings"
    swing["creature_attack"]["entry"] = "Greatsword"
    return swing


def _resume(world: rt._World, sequence_id: UUID) -> Any:  # noqa: SLF001
    return world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )


@pytest.mark.parametrize(
    ("visibility", "answer", "parry"),
    [
        ("shown", TAKE, "take"),
        ("shown", TAKE, "decline"),
        ("hidden", TAKE, "take"),
        ("shown", LET_GO, None),
    ],
)
def test_retaliation_against_a_knight_is_answered_by_the_gamemasters_parry(
    world: tuple[rt._World, _GameMaster],  # noqa: SLF001
    rolled: list[str],
    visibility: str,
    answer: str,
    parry: str | None,
) -> None:
    me, gm = world
    knight = me.wolf
    before = me.hp()
    me.adjudication.rolls = [
        rt._edge("begin_turn", knight),  # noqa: SLF001
        _greatsword(me, visibility),
        *rt._offers(me),  # noqa: SLF001
        rt._edge("end_turn", knight),  # noqa: SLF001
    ]
    announce = me.rig.turn("I brace as the knight's greatsword falls.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    assert rolled == ["1d20", "2d6", "1d8"], rolled
    assert me.hp() == before and spatial._audit_rows(me.rig) == []  # noqa: SLF001

    # Reload: a fresh service reads the pause from the store alone.
    sequences = _sequences(me, me.rig.orch._rpg_session_sheet_resolver)  # noqa: SLF001
    view = sequences.current(me.rig.story_id)
    assert view is not None and view.pending_decision is not None
    decision = view.pending_decision
    # The club, then the Unarmed Strike ways the engine added.
    assert [o.option_id for o in decision.options] == rt._options()  # noqa: SLF001
    asked = decision.model_dump_json().lower()
    for secret in (*SECRETS, str(knight)):
        assert secret not in asked, secret

    gm.answers = [parry] if parry else []
    ready = sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=answer,
        )
    )
    # Deterministic: the GameMaster's question is held, never the player's.
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    assert ready.pending_decision is None and gm.asked == []
    assert rolled[3:] == (["1d20"] if parry else []), rolled

    # Reload again: the resume reads the GameMaster's held question from the
    # store alone.
    sequences = _sequences(me, me.rig.orch._rpg_session_sheet_resolver)  # noqa: SLF001
    resumed = _resume(me, ready.sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert sequences.current(me.rig.story_id) is None  # nothing left to answer
    hits = parry == "decline"
    assert rolled[3:] == (["1d20"] if parry else []) + (["1d4"] if hits else [])
    assert len(gm.asked) == (1 if parry else 0)
    if parry:
        question = json.loads(gm.asked[0].rendered_blocks[-1].text.split("\n")[1])[0]
        assert (question["reaction"], question["amount"]) == ("Parry", 2)
        assert question["holder"]["subject_id"] == str(knight)

    # Exact damage, each Reaction on its own holder, read from the store.
    assert me.hp() == before - GREATSWORD
    assert me.wolf_hp() == KNIGHT_HP - CLUB * hits
    assert _spent(me, "character", me.rig.sheet.sheet_id) is (answer == TAKE)
    assert _spent(me, "creature", knight) is (parry == "take")

    records = rt._records(me, ready.sequence_id)  # noqa: SLF001
    swing, club = records[1], records[2]
    assert swing["operation"] == "creature_attack" and swing["hit"] is True
    if parry:
        assert club["operation"] == "weapon_attack" and club["hit"] is hits
        assert [(d["decision"], d["chooser"]) for d in club["reaction_decisions"]] == [
            (parry, "gamemaster")
        ]
        # Backend audit: a take raises the AC the Club was judged against.
        [row] = [
            r
            for r in spatial._audit_rows(me.rig)  # noqa: SLF001
            if r.check_label.lower().startswith("club")
            and "damage" not in r.check_label.lower()
        ]
        assert json.loads(row.raw_rolls_json) == [15], row.check_label
        took = parry == "take"
        assert (int(row.dc), row.outcome) == (
            KNIGHT_AC + 2 * took,
            "failure" if took else "success",
        )
    else:
        assert club["operation"] == "decline_reaction"

    # Delivered once: a replayed resume asks and changes nothing.
    again = _resume(me, ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert len(gm.asked) == (1 if parry else 0)
    assert me.wolf_hp() == KNIGHT_HP - CLUB * hits

    # Nothing of the GameMaster's Parry, nor a hidden Greatsword, reaches the
    # player's surfaces.
    with me.rig.session_factory() as s:
        evidence = read_turn_roll_evidence(
            s, story_id=me.rig.story_id, turn_id=resumed.turn_id
        )
    told = json.dumps(
        [
            rt._views(resumed),  # noqa: SLF001
            resumed.delivered_output or "",
            [e.model_dump(mode="json") for e in evidence],
        ]
    ).lower()
    assert str(knight) not in told and "parry" not in told
    if parry:
        # The Club's own public roll: a parried attack is never published as a
        # hit or against the raised AC; a declined Parry is the hit as rolled.
        *_, proof = [e for e in evidence if e.basis is not EvidenceBasis.NO_TARGET]
        if parry == "take":
            assert proof.state is RollEvidenceState.INTENDED_HIDDEN, proof
            assert proof.facts is None or (
                proof.facts.dc != KNIGHT_AC + 2 and proof.facts.outcome != "success"
            ), proof
        else:
            assert proof.state is RollEvidenceState.PUBLIC, proof
            assert proof.facts is not None and proof.facts.outcome == "success"
    if visibility == "hidden":
        told += json.dumps(rt._views(announce)).lower()  # noqa: SLF001
        for secret in SECRETS:
            assert secret not in told, secret
