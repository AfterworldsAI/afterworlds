"""CRD Issue 15d (#231): Rage and a Primal Knowledge check on a delivered Turn.

The orchestrator runs the real adjudication pass (provider stubbed) for a
Barbarian 3 whose turn the GameMaster began outside initiative. The Turn
enters Rage and makes an Intimidation check as a Strength check; it is
delivered, and the persisted sheet and coordination show the Rage, the spent
use and the Bonus Action. Then one Rage instance spans exploration, combat
and exploration again under the GameMaster's elapsed-time attestations
(Owner ruling A), each Turn reloading the sheet from the store.

Every Turn reads the recorded, selected C18 (``test_rage.c18_index``,
``real_index``, projection ``9fd11116-…``). Characters bound to the
superseded C17 (which predates C18) and C16 are refused entry: the controls.

In the first spanning test encounter start and end are seeded coordination
events; in the second they are the GameMaster's own
``start_encounter`` (Initiative on the rig's seeded dice service) and
``end_encounter`` proposals on delivered Turns. This rig wires no
action-resolution sequence,
so the GameMaster's proposed ability stands; the player's choice through a
sequence is proved in that module.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import (
    HitPoints,
    InitiativeEntry,
    SubjectReference,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import advancement, rage, sheet_legality
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_spatial_turn as spatial_rig
from tests.pipeline.orchestrator.test_spatial_turn import _make_rig
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_encounters import _dice
from tests.pipeline.rpg.test_rage import (
    RAGE,
    _check,
    _rage,
    c16_index,
    c17_index,
    c18_index,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index


class _Pass:
    """The real adjudication pass over the stored coordination."""

    def __init__(self, factory: Any, rolls: list[dict[str, Any]]) -> None:
        self._factory, self.rolls = factory, rolls
        self.dice: MagicMock | None = None
        #: Scripted dice for the next Turn, in place of the rig's.
        self.script: MagicMock | None = None
        #: Creatures by id, read as the service's subject reader would.
        self.creatures: dict[str, Any] = {}

    def is_adjudicable(self, sheet: object) -> bool:
        return True

    def _coordination(self, story_id: Any) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.dice = self.script or MagicMock(wraps=dice)
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, ref: self.creatures.get(
                str(ref.subject_id), sheet
            ),
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        return service.adjudicate(ctx, state, sheet, self.dice, **kw)


def _integrated() -> Any:
    """A Human Barbarian 2 gaining level 3 on the level-up path: Path of the
    Berserker, and Survival for Primal Knowledge's skill."""
    from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
        BARBARIAN,
        BERSERKER,
        PRIMAL,
        human_barbarian,
        key,
    )
    from tests.services.dnd5e_state.test_sheet_revision import FIXED

    index = real_index()
    second = human_barbarian(
        skilled=(Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT)
    )
    picks = advancement.LevelPicks(
        subclass=BERSERKER, primal_knowledge=key(Skill.SURVIVAL, PRIMAL)
    )
    assert advancement.gain_refusal(index, second, BARBARIAN) is None
    third = advancement.gained_state(index, second, BARBARIAN, FIXED, (), picks)
    maximum, _ = sheet_legality.stated_maximum(index, third)
    assert maximum is not None
    return third.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def test_rage_and_a_strength_option_check_on_a_delivered_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _integrated()
    assert state.classes is not None
    assert [(c.level, c.subclass_record_key) for c in state.classes] == [
        (3, "classes.barbarian.path_of_the_berserker")
    ]
    [before] = [c for c in state.usage_counters or () if c.entitlement_key == "rages"]
    barbarian = srd_character(state, index=c18_index())
    monkeypatch.setattr(spatial_rig, "srd_character", lambda: barbarian)
    adjudication = _Pass(
        session_factory,
        [
            p.model_dump(mode="json", exclude_none=True)
            for p in (_rage(), _check("survival", "strength"))
        ],
    )
    rig = _make_rig(session_factory, adjudication=adjudication)
    me = SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)
    # Outside initiative, the GameMaster began the character's turn.
    with session_factory() as s:
        read = coordination.read(s, rig.story_id)
        doc, begin = coordination.apply_edge(
            read.document, "begin", me, begun_this_turn=False
        )
        coordination.commit(s, read, doc, (begin,), turn_id=uuid4(), now="t")
        s.commit()
    try:
        result = rig.turn("I let the fury take me and glare the guard down.")
    finally:
        rig.orch.close()
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    adj = result.rpg_adjudication_result
    assert adj is not None
    entered, check = adj.proposals
    uses = json.loads(entered.modifiers_json)["uses"]
    assert (uses["expended_before"], uses["expended_after"]) == (
        before.expended,
        before.expended + 1,
    )
    provenance = json.loads(check.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["skill"] == "survival"
    # Survival's training is Primal Knowledge's own grant, at Barbarian 3.
    assert provenance["breakdown"]["proficiency_bonus"] == 2
    assert f"source:{rage.PRIMAL_KNOWLEDGE}" in provenance["authorities"]
    assert provenance["ability_chosen_by"] == "gamemaster"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert adjudication.dice is not None
    adjudication.dice.roll.assert_called_once_with("2d20kh1")
    with session_factory() as s:
        stored = state_store.get_character(s, rig.sheet.sheet_id)
        document = coordination.read(s, rig.story_id).document
    assert stored is not None
    [effect] = stored.state.active_effects or ()
    assert (effect.source.record_key, effect.source.component_key) == (RAGE, "rage")
    assert effect.ends is not None and effect.ends.turn is not None
    assert document.active is not None
    assert effect.ends.turn.created_in_turn == document.active.instance
    [counter] = [
        c for c in stored.state.usage_counters or () if c.entitlement_key == "rages"
    ]
    assert (counter.expended, counter.maximum) == (before.expended + 1, 3)
    assert [u.key for u in document.uses if u.subject == me] == [
        "play.actions/one_bonus_action"
    ]


# ---------------------------------------------------------------------------
# One Rage across exploration and combat, timed by the GameMaster
# ---------------------------------------------------------------------------

GOBLIN = SubjectReference(kind="creature", subject_id=uuid4())


def _edge(operation: str, who: SubjectReference) -> dict[str, Any]:
    return {
        "check_label": "Turn",
        "subsystem_tag": "turn",
        "visibility": "shown",
        "operation": operation,
        "subject": {"kind": who.kind, "subject_id": str(who.subject_id)},
    }


def _json(proposal: Any) -> dict[str, Any]:
    return dict(proposal.model_dump(mode="json", exclude_none=True))


class _Spanning:
    """A Barbarian 3's story whose every Turn reloads the sheet from the
    store, as production's resolver does."""

    def __init__(
        self,
        session_factory: Any,
        monkeypatch: pytest.MonkeyPatch,
        index: Any = None,
    ) -> None:
        index = index or c18_index()
        barbarian = srd_character(_integrated(), index=index)
        monkeypatch.setattr(spatial_rig, "srd_character", lambda: barbarian)
        self.factory = session_factory
        self.adjudication = _Pass(session_factory, [])
        self.rig = _make_rig(session_factory, adjudication=self.adjudication)
        self.me = SubjectReference(kind="character", subject_id=self.rig.sheet.sheet_id)
        session_state, _ = self.rig.orch._rpg_session_sheet_resolver(  # type: ignore[misc]
            self.rig.story_id
        )

        def reload(_story: Any) -> Any:
            with session_factory() as s:
                stored = state_store.get_character(s, self.rig.sheet.sheet_id)
            assert stored is not None
            return session_state, TurnCharacter(stored, (), (), index)

        self.rig.orch._rpg_session_sheet_resolver = reload

    def turn(self, *proposals: dict[str, Any]) -> Any:
        self.adjudication.rolls = list(proposals)
        result = self.rig.turn("The fury holds.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        return result.rpg_adjudication_result

    def refused(self, *proposals: dict[str, Any]) -> str:
        """A Turn whose proposal is refused: it fails closed, applying
        nothing. Its error summary."""
        self.adjudication.rolls = list(proposals)
        result = self.rig.turn("Again.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        return str(result.pipeline_error_summary)

    def stored(self) -> Any:
        with self.factory() as s:
            stored = state_store.get_character(s, self.rig.sheet.sheet_id)
        assert stored is not None
        return stored.state

    def rage(self) -> Any:
        found = [
            e for e in self.stored().active_effects or () if e.source.record_key == RAGE
        ]
        return found[0] if found else None

    def expended(self) -> int:
        [counter] = [
            c
            for c in self.stored().usage_counters or ()
            if c.entitlement_key == "rages"
        ]
        return int(counter.expended)

    def coordinate(self, *steps: tuple[str, SubjectReference | None]) -> None:
        """Seed encounter events and edges, as the encounter tests do."""
        with self.factory() as s:
            read = coordination.read(s, self.rig.story_id)
            doc, events = read.document, []
            for kind, who in steps:
                if kind == "start_encounter":
                    doc, event = coordination.start_encounter(
                        doc,
                        (
                            InitiativeEntry(subject=self.me, total=15),
                            InitiativeEntry(subject=GOBLIN, total=9),
                        ),
                        encounter_id=uuid4(),
                    )
                elif kind == "end_encounter":
                    doc, event = coordination.end_encounter(doc)
                else:
                    assert who is not None
                    doc, event = coordination.apply_edge(
                        doc, kind, who, begun_this_turn=False
                    )
                events.append(event)
            coordination.commit(s, read, doc, tuple(events), turn_id=uuid4(), now="t")
            s.commit()

    def encounter(self) -> Any:
        with self.factory() as s:
            return coordination.read(s, self.rig.story_id).document.encounter


def test_one_rage_spans_exploration_and_combat_and_ends_at_600_seconds(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _Spanning(session_factory, monkeypatch)
    me = story.me
    before = story.expended()
    try:
        # Exploration: the GameMaster begins the character's turn; it rages.
        story.turn(_edge("begin_turn", me), _json(_rage()))
        entered = story.rage()
        assert entered is not None and entered.elapsed_seconds == 0
        rage_id = entered.instance_id
        assert story.expended() == before + 1
        # Its turn ends with the Rage standing; then, with no turn active, two
        # minutes of searching pass.
        adj = story.turn(
            _edge("end_turn", me), _json(_rage(seconds=120, instance=rage_id))
        )
        assert adj.proposals[-1].turn_uses == ()
        assert (story.rage().instance_id, story.rage().elapsed_seconds) == (
            rage_id,
            120,
        )
        # The player says to keep raging on its next turn; more time passes.
        story.turn(
            _edge("begin_turn", me),
            _json(_rage("extend")),
            _json(_rage(seconds=200, instance=rage_id)),
            _edge("end_turn", me),
        )
        assert story.rage().elapsed_seconds == 200
        # Combat starts: the same Rage, its time and its spent use carried in.
        story.coordinate(("start_encounter", None))
        assert story.encounter() is not None
        assert story.rage().instance_id == rage_id
        adj = story.turn(
            _edge("begin_turn", me),
            _json(_rage("extend")),
            _json(_check("athletics", "strength")),
        )
        _, extended, check = adj.proposals
        assert [u.key for u in extended.turn_uses] == ["play.actions/one_bonus_action"]
        provenance = json.loads(check.modifiers_json)
        assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
        # The GameMaster attests the fight's time; no round is counted.
        story.turn(_json(_rage(seconds=260, instance=rage_id)), _edge("end_turn", me))
        # The goblin's turn, then combat ends: the Rage leaves with it.
        story.coordinate(("begin", GOBLIN), ("end", GOBLIN), ("end_encounter", None))
        assert story.encounter() is None
        assert (story.rage().instance_id, story.rage().elapsed_seconds) == (
            rage_id,
            260,
        )
        # Exploration again: kept going on the player's word.
        story.turn(
            _edge("begin_turn", me),
            _json(_rage("extend")),
            _json(_rage(seconds=599, instance=rage_id)),
            _edge("end_turn", me),
        )
        assert story.rage().elapsed_seconds == 599  # 599: still raging
        # Retries charge nothing twice. A second entry on a fresh turn, its
        # Bonus Action unspent, is refused by the standing Rage itself, and
        # the whole Turn (its begin too) applies nothing.
        assert "already active" in story.refused(
            _edge("begin_turn", me), _json(_rage())
        )
        with story.factory() as s:
            assert coordination.read(s, story.rig.story_id).document.active is None
        # The same total again, with no turn active, changes nothing.
        adj = story.turn(_json(_rage(seconds=599, instance=rage_id)))
        assert json.loads(adj.proposals[0].modifiers_json)["result"] == "unchanged"
        assert "only moves forward" in story.refused(
            _json(_rage(seconds=500, instance=rage_id))
        )
        assert story.rage().elapsed_seconds == 599
        assert story.expended() == before + 1
        # 600: code ends it.
        adj = story.turn(_json(_rage(seconds=600, instance=rage_id)))
        [ended] = adj.proposals
        assert json.loads(ended.modifiers_json)["result"] == "ended"
        assert story.rage() is None
        assert story.expended() == before + 1
        # An attestation for the ended instance is stale.
        assert "not the character's standing Rage" in story.refused(
            _json(_rage(seconds=700, instance=rage_id))
        )
        assert story.rage() is None
    finally:
        story.rig.orch.close()


def _start_encounter(*combatants: SubjectReference) -> dict[str, Any]:
    refs = [{"kind": c.kind, "subject_id": str(c.subject_id)} for c in combatants]
    return {
        "check_label": "Initiative",
        "subsystem_tag": "combat",
        "visibility": "shown",
        "operation": "start_encounter",
        "encounter": {
            "combatants": refs,
            "surprised": [],
            "tie_order": refs,
            "newcomers": [],
        },
    }


_END_ENCOUNTER = {
    "check_label": "Combat ends",
    "subsystem_tag": "combat",
    "visibility": "shown",
    "operation": "end_encounter",
}


def test_the_gamemasters_encounter_carries_one_rage_in_and_out(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On the recorded C18, the GameMaster's own ``start_encounter``
    (Initiative rolled through the pass on the rig's seeded dice service, for
    the raging character and an in-memory goblin) and ``end_encounter``
    proposals, on delivered Turns, cross one standing Rage: its instance,
    time and single spent use carry through, and a replayed start or end is
    refused without a die or a change."""
    story = _Spanning(session_factory, monkeypatch)
    me = story.me
    goblin = _creature("monsters.goblins.goblin_warrior")
    foe = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    story.adjudication.creatures[str(goblin.subject_id)] = goblin
    before = story.expended()
    try:
        story.turn(_edge("begin_turn", me), _json(_rage()))
        rage_id = story.rage().instance_id
        story.turn(_edge("end_turn", me), _json(_rage(seconds=30, instance=rage_id)))
        # The GameMaster starts combat: Initiative for both on the rig's own
        # dice, the character's Dexterity check unchanged by Rage (its
        # Advantage is on Strength).
        [started] = story.turn(_start_encounter(me, foe)).proposals
        assert story.adjudication.dice is not None
        assert [c.args[0] for c in story.adjudication.dice.roll.call_args_list] == [
            "1d20",
            "1d20",
        ]
        mine, theirs = json.loads(started.modifiers_json)["rolls"]
        assert [m["subject_id"] for m in mine["members"]] == [str(me.subject_id)]
        assert mine["advantage_sources"] == mine["disadvantage_sources"] == []
        for rolled in (mine, theirs):
            assert rolled["total"] == rolled["chosen"] + rolled["modifier"]
        encounter = story.encounter()
        assert encounter is not None
        # Highest first; a tie goes by the GameMaster's tie order (me first).
        first = foe if theirs["total"] > mine["total"] else me
        assert [e.subject for e in encounter.order] == (
            [me, foe] if first == me else [foe, me]
        )
        # A replayed start is refused before any die, changing nothing.
        story.adjudication.script = _dice()
        assert "already being tracked" in story.refused(_start_encounter(me, foe))
        assert story.adjudication.script.calls == []
        story.adjudication.script = None
        assert story.encounter() == encounter
        assert (story.rage().instance_id, story.rage().elapsed_seconds) == (
            rage_id,
            30,
        )
        goblins_turn = (_edge("begin_turn", foe), _edge("end_turn", foe))
        if first == foe:
            story.turn(*goblins_turn)
        # The character's combat turn keeps the Rage going.
        story.turn(
            _edge("begin_turn", me),
            _json(_rage("extend")),
            _json(_rage(seconds=36, instance=rage_id)),
            _edge("end_turn", me),
        )
        # The goblin's turn (if it went second), then the GameMaster ends
        # combat.
        story.turn(*(goblins_turn if first == me else ()), _END_ENCOUNTER)
        assert story.encounter() is None
        assert (story.rage().instance_id, story.rage().elapsed_seconds) == (
            rage_id,
            36,
        )
        # A replayed end is refused; the Rage and its time stand.
        assert "no encounter is being tracked" in story.refused(_END_ENCOUNTER)
        assert story.rage().elapsed_seconds == 36
        # Out of combat, the same instance reaches ten minutes and ends.
        adj = story.turn(_json(_rage(seconds=600, instance=rage_id)))
        assert json.loads(adj.proposals[0].modifiers_json)["result"] == "ended"
        assert story.rage() is None
        assert story.expended() == before + 1
    finally:
        story.rig.orch.close()


@pytest.mark.parametrize(
    ("index", "detail"),
    [
        # Each is refused on its superseded binding, at ``begin_turn`` itself.
        pytest.param(
            c16_index, "begin_turn is certified for release", id="superseded-c16"
        ),
        pytest.param(
            c17_index, "begin_turn is certified for release", id="superseded-c17"
        ),
    ],
)
def test_a_story_bound_before_c18_cannot_enter_rage(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, index: Any, detail: str
) -> None:
    """Negative controls: the same delivered path with the character bound to
    C16 (which types none of Rage) or to the superseded C17 (which types no
    entry restriction) fails the whole Turn on certification; no Rage, use,
    Bonus Action or turn edge is applied."""
    story = _Spanning(session_factory, monkeypatch, index=index())
    before = story.expended()
    try:
        summary = story.refused(_edge("begin_turn", story.me), _json(_rage()))
        assert "incompatible_certification" in summary
        assert detail in summary, summary
        assert story.rage() is None and story.expended() == before
        with story.factory() as s:
            document = coordination.read(s, story.rig.story_id).document
        assert document.active is None and document.uses == ()
    finally:
        story.rig.orch.close()


# ---------------------------------------------------------------------------
# Rests give Rage's uses back (CRD Issue 15d)
# ---------------------------------------------------------------------------


def _rest(kind: str, instance: str, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest": kind,
        "attestation": {"instance_id": instance, **kw},
    }
    if kind == "short":
        out["hit_point_dice"] = "decline"
    return out


def test_rests_end_a_standing_rage_and_give_its_uses_back(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Delivered Turns on the selected C18, the sheet reloaded each Turn: a
    Rage entered twice spends two uses; a Short Rest finished while the second
    stands ends it and gives one back; the same rest again fails closed; a
    Long Rest gives back the rest and every lost Hit Point; a second Long
    Rest is timed from the first's end."""
    story = _Spanning(session_factory, monkeypatch)
    me = story.me
    before = story.expended()
    try:
        story.turn(_edge("begin_turn", me), _json(_rage()))
        story.turn(_edge("end_turn", me))
        story.turn(_edge("begin_turn", me), _edge("end_turn", me))
        assert story.rage() is None  # lapsed, unextended
        story.turn(_edge("begin_turn", me), _json(_rage()))
        story.turn(_edge("end_turn", me))
        assert story.rage() is not None and story.expended() == before + 2
        # Combat or a turn in progress: no rest is finished.
        story.coordinate(("begin", me))
        assert "outside any turn" in story.refused(_rest("short", "nap-1"))
        story.coordinate(("end", me))

        adj = story.turn(_rest("short", "nap-1"))
        (record,) = adj.proposals
        provenance = json.loads(record.modifiers_json)
        assert provenance["operation"] == "rest" and "rage_ended" in provenance
        assert record.raw_rolls == ()
        assert story.rage() is None and story.expended() == before + 1
        assert story.stored().rest_anchors.last_short_rest_marker == "nap-1"
        assert "already finished" in story.refused(_rest("short", "nap-1"))
        assert story.expended() == before + 1

        hp = story.stored().hit_points
        with story.factory() as s:
            stored = state_store.get_character(s, story.rig.sheet.sheet_id)
            assert stored is not None
            hurt = stored.state.model_copy(
                update={"hit_points": hp.model_copy(update={"current": 3})}
            )
            state_store.save_state(
                s,
                "character",
                story.rig.sheet.sheet_id,
                hurt,
                expected_revision=stored.revision,
                expected_binding=stored.binding,
                now="t",
            )
            s.commit()
        story.turn(_rest("long", "night-1"))
        assert story.expended() == 0
        assert story.stored().hit_points.current == hp.maximum
        assert "attest the game time" in story.refused(_rest("long", "night-2"))
        story.refused(_rest("long", "night-2", elapsed_seconds=3600))
        story.turn(_rest("long", "night-2", elapsed_seconds=16 * 3600))
        assert story.stored().rest_anchors.last_long_rest_marker == "night-2"
    finally:
        story.rig.orch.close()
