"""CRD Issue 15d (#231): Rage and a Primal Knowledge check on a delivered Turn.

The orchestrator runs the real adjudication pass (provider stubbed) for a
Barbarian 3 whose turn the GameMaster began outside initiative. The Turn
enters Rage and makes an Intimidation check as a Strength check; it is
delivered, and the persisted sheet and coordination show the Rage, the spent
use and the Bonus Action. Then one Rage instance spans exploration, combat
and exploration again under the GameMaster's elapsed-time attestations
(Owner ruling A), each Turn reloading the sheet from the store.

Every Turn reads the recorded, selected release (``test_rage.selected_index``,
``real_index``, the certified projection). Characters bound to the
superseded C18, C17 (which predates C18) and C16, each loaded from its pinned
committed file, are refused entry: the controls.

In the first spanning test encounter start and end are seeded coordination
events; in the second they are the GameMaster's own
``start_encounter`` (Initiative on the rig's seeded dice service) and
``end_encounter`` proposals on delivered Turns. This rig wires no
action-resolution sequence,
so the GameMaster's proposed ability stands; the player's choice through a
sequence is proved in that module. The rest tests wire one (``_sequenced``)
once the Human holds Heroic Inspiration, whose reroll only a sequence asks.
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
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination, validation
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
    selected_index,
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

    def is_adjudicable(self, sheet: Any) -> bool:
        """As production's pass: the adapter reads the sheet's readiness."""
        return D20RulesSystemAdapter().is_adjudicable(sheet)

    def _coordination(self, story_id: Any) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def _service(self, sheet: Any) -> RpgAdjudicationPassService:
        return RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=lambda _story, ref: self.creatures.get(
                str(ref.subject_id), sheet
            ),
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.dice = self.script or MagicMock(wraps=dice)
        kw["provider"] = _FakeProvider(self.rolls)
        return self._service(sheet).adjudicate(ctx, state, sheet, self.dice, **kw)

    # The action-resolution sequence's own calls (``_sequenced``).
    def prepare_turn(self, story_id: Any, sheet: Any, *args: Any, **kw: Any) -> Any:
        return self._service(sheet).prepare_turn(story_id, sheet, *args, **kw)

    def resolve_turn(self, prepared: Any, *args: Any, **kw: Any) -> Any:
        return self._service(prepared.sheet).resolve_turn(prepared, *args, **kw)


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
    barbarian = srd_character(state, index=selected_index())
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
        index = index or selected_index()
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
            # Readiness as ``load_turn_character`` computes it, so the
            # orchestrator's readiness gate sees what production sees.
            ready = validation.validate_character(
                index, stored.state
            ) + validation.character_readiness(index, stored.state)
            return session_state, TurnCharacter(stored, ready, (), index)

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
    """On the selected release, the GameMaster's own ``start_encounter``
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
        pytest.param(
            c18_index, "begin_turn is certified for release", id="superseded-c18"
        ),
    ],
)
def test_a_story_on_a_superseded_release_cannot_enter_rage(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, index: Any, detail: str
) -> None:
    """Negative controls: the same delivered path with the character bound to
    C16 (which types none of Rage), to the superseded C17 (which types no
    entry restriction) or to the superseded C18 (which types no Rage
    benefit) fails the whole Turn on certification; no Rage, use, Bonus
    Action or turn edge is applied."""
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


def _rest(
    step: str, instance: str | None = None, seconds: int | None = None, **kw: Any
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest_step": step,
        **kw,
    }
    if instance is not None:
        out["attestation"] = {"instance_id": instance}
        if seconds is not None:
            out["attestation"]["elapsed_seconds"] = seconds
    return out


HOUR = 3600
_SLEPT = {"sleep_seconds": 6 * HOUR, "light_activity_seconds": 2 * HOUR}


def _rest_story(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> _Spanning:
    """A story on the selected release, whose rest rules it reads as recorded.
    The rig summarises after ten delivered Turns, so each story stays under
    that."""
    return _Spanning(session_factory, monkeypatch)


def _sequenced(story: _Spanning) -> None:
    """Wire the action-resolution sequence, as production always does: a
    Human with Heroic Inspiration may reroll a die, which only a sequence can
    ask (``rerolls.preflight``)."""
    story.rig.orch._rpg_sequence_service = ActionResolutionService(  # noqa: SLF001
        story.adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        story.factory,
        story.rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
    )


def _store(story: _Spanning, **update: Any) -> None:
    """Change the stored sheet directly, as a prior session left it."""
    with story.factory() as s:
        stored = state_store.get_character(s, story.rig.sheet.sheet_id)
        assert stored is not None
        state_store.save_state(
            s,
            "character",
            story.rig.sheet.sheet_id,
            stored.state.model_copy(update=update),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now="t",
        )
        s.commit()


def test_a_rest_episode_spans_delivered_turns_and_gives_rages_back(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Delivered Turns, the sheet reloaded each Turn, on the selected release
    with its recorded rest rules. A raging character with every
    Rage spent (as the store has it) starts a Long Rest outside any turn.
    The GameMaster's own ``start_encounter`` rolls Initiative, which code
    records as stopping it. On the character's first combat turn the
    GameMaster settles that interruption: 70 minutes rested confer a Short
    Rest's benefits there and then (the old Rage ends, one use back), and the
    character rages on that use in the same Turn. After combat the rest is
    resumed, and the new Rage is anchored to it. The Long Rest finishes only
    after 8 + 1 hours with the typed sleep and light activity: every use and
    Hit Point back, the new Rage ended by the rest's time, and the already
    inspired Human's new Heroic Inspiration lost unasked. Every replay fails
    closed."""
    story = _rest_story(session_factory, monkeypatch)
    me = story.me
    goblin = _creature("monsters.goblins.goblin_warrior")
    foe = SubjectReference(kind="creature", subject_id=goblin.subject_id)
    story.adjudication.creatures[str(goblin.subject_id)] = goblin

    def episode() -> Any:
        return story.stored().rest_anchors.episode

    try:
        story.turn(_edge("begin_turn", me), _json(_rage()), _edge("end_turn", me))
        old_rage = story.rage().instance_id
        [rages] = [
            c for c in story.stored().usage_counters if c.entitlement_key == "rages"
        ]
        hp = story.stored().hit_points
        _store(
            story,
            hit_points=hp.model_copy(update={"current": 3}),
            usage_counters=tuple(
                (
                    c.model_copy(update={"expended": rages.maximum})
                    if c.entitlement_key == "rages"
                    else c
                )
                for c in story.stored().usage_counters
            ),
        )
        # A turn in progress: no rest starts.
        story.coordinate(("begin", me))
        assert "outside any turn" in story.refused(_rest("start", rest="long"))
        story.coordinate(("end", me))
        story.turn(_rest("start", rest="long"))
        assert (episode().segment, episode().rage_instance) == ("rest-1.1", old_rage)

        # Combat: Initiative, rolled by the application, stops the rest.
        story.turn(_start_encounter(me, foe))
        assert episode().stopped_by == "rolling_initiative"
        order = [e.subject for e in story.encounter().order]
        settle = _rest("interrupt", "rest-1.1", 4200, hit_point_dice="decline")
        assert "as the application recorded it" in story.refused(
            _rest(
                "interrupt",
                "rest-1.1",
                4200,
                rest_interruption="casting_spell_other_than_cantrip",
                hit_point_dice="decline",
            )
        )
        # Nor can giving the rest up drop what it earned.
        assert "outside combat" in story.refused(_rest("abandon", "rest-1.1"))
        goblins_turn = (_edge("begin_turn", foe), _edge("end_turn", foe))
        # The character's first turn: settle, then rage on the use regained.
        adj = story.turn(
            *(goblins_turn if order[0] == foe else ()),
            _edge("begin_turn", me),
            settle,
            _json(_rage()),
            _edge("end_turn", me),
        )
        records = [
            json.loads(r.modifiers_json)
            for r in adj.proposals
            if json.loads(r.modifiers_json).get("operation") == "rest"
        ]
        [settled] = records
        assert (settled["event"], settled["recorded_by"], settled["credited"]) == (
            "rolling_initiative",
            "application",
            True,
        )
        assert settled["rage_ended"] == old_rage
        new_rage = story.rage().instance_id
        assert new_rage != old_rage and story.expended() == rages.maximum
        # Replayed in combat: nothing is pending to settle there any more.
        assert "outside combat" in story.refused(settle)
        story.turn(*(goblins_turn if order[0] == me else ()), _END_ENCOUNTER)

        story.turn(_rest("resume", "rest-1.1"))
        assert (episode().segment, episode().rage_instance) == ("rest-1.2", new_rage)
        assert "not the segment" in story.refused(settle)  # 4 -> 3, never -> 2
        assert "not the segment" in story.refused(_rest("resume", "rest-1.1"))
        assert story.expended() == rages.maximum
        last = 9 * HOUR - 4200
        assert "needs 32400 seconds rested" in story.refused(
            _rest(
                "finish",
                "rest-1.2",
                last - 1,
                rest_options="decline",
                rest_activity=_SLEPT,
            )
        )
        done = _rest(
            "finish", "rest-1.2", last, rest_options="decline", rest_activity=_SLEPT
        )
        # A Human already inspired: Resourceful's new Heroic Inspiration is a
        # duplicate, lost in the one-character group; nothing is asked.
        assert story.stored().species.record_key == "character_origins.human"
        _store(story, heroic_inspiration=True)
        _sequenced(story)  # its holder's Turns need one from here
        (record,) = story.turn(done).proposals
        provenance = json.loads(record.modifiers_json)
        assert provenance["rage_ended"] == new_rage
        assert provenance["heroic_inspiration"]["duplicate_lost"] is True
        assert not any("resourceful" in d for d in provenance["options_declined"])
        assert story.stored().heroic_inspiration is True
        assert story.rage() is None and story.expended() == 0
        assert story.stored().hit_points.current == hp.maximum
        anchors = story.stored().rest_anchors
        assert (anchors.episode, anchors.last_long_rest_marker) == (None, "rest-1")
        assert "no rest in progress" in story.refused(done)
    finally:
        story.rig.orch.close()


def test_a_long_rest_stopped_at_70_then_10_minutes_credits_once_and_inspires(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Owner's case on delivered Turns, the sheet reloaded each Turn, on
    the C19 candidate's rules: a Long Rest stopped after 70 minutes confers a
    Short Rest's benefits (one Rage back); resumed and stopped again after 10,
    the fresh segment confers nothing more. It then finishes only after
    8 + 2 hours rested, and the uninspired Human gains Heroic Inspiration in
    the finishing record."""
    story = _rest_story(session_factory, monkeypatch)
    _sequenced(story)
    spell = {"rest_interruption": "casting_spell_other_than_cantrip"}
    try:
        [rages] = [
            c for c in story.stored().usage_counters if c.entitlement_key == "rages"
        ]
        hp = story.stored().hit_points
        _store(
            story,
            heroic_inspiration=False,
            hit_points=hp.model_copy(update={"current": 3}),
            usage_counters=tuple(
                (
                    c.model_copy(update={"expended": rages.maximum})
                    if c.entitlement_key == "rages"
                    else c
                )
                for c in story.stored().usage_counters
            ),
        )
        assert story.stored().species.record_key == "character_origins.human"
        story.turn(_rest("start", rest="long"))
        story.turn(
            _rest("interrupt", "rest-1.1", 70 * 60, hit_point_dice="decline", **spell)
        )
        assert story.expended() == rages.maximum - 1
        story.turn(_rest("resume", "rest-1.1"))
        (late,) = story.turn(_rest("interrupt", "rest-1.2", 10 * 60, **spell)).proposals
        assert json.loads(late.modifiers_json)["credited"] is False
        assert story.expended() == rages.maximum - 1
        story.turn(_rest("resume", "rest-1.2"))
        last = 10 * HOUR - 80 * 60

        def finish(seconds: int) -> dict[str, Any]:
            return _rest(
                "finish",
                "rest-1.3",
                seconds,
                rest_options="decline",
                rest_activity=_SLEPT,
            )

        assert "needs 36000 seconds rested" in story.refused(finish(last - 1))
        assert story.stored().heroic_inspiration is False
        (record,) = story.turn(finish(last)).proposals
        provenance = json.loads(record.modifiers_json)
        assert provenance["heroic_inspiration"]["duplicate_lost"] is False
        stored = story.stored()
        assert stored.heroic_inspiration is True
        assert story.expended() == 0 and stored.hit_points.current == hp.maximum
        assert stored.rest_anchors.last_long_rest_marker == "rest-1"
        assert "no rest in progress" in story.refused(finish(last))
        assert story.stored() == stored
    finally:
        story.rig.orch.close()


def test_a_short_rest_on_delivered_turns_ends_a_rage_and_gives_its_use_back(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On the selected release: a Short Rest started and finished on delivered
    Turns, kept to light activity, ends the standing Rage and gives one use
    back; its replay fails closed."""
    story = _rest_story(session_factory, monkeypatch)
    me = story.me
    before = story.expended()
    try:
        story.turn(_edge("begin_turn", me), _json(_rage()), _edge("end_turn", me))
        assert story.rage() is not None and story.expended() == before + 1
        story.turn(_rest("start", rest="short"))
        short = _rest(
            "finish",
            "rest-1.1",
            HOUR,
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
        )
        story.turn(short)
        assert story.rage() is None and story.expended() == before
        assert story.stored().rest_anchors.last_short_rest_marker == "rest-1"
        assert "no rest in progress" in story.refused(short)
        assert story.expended() == before
        # One Turn may start a rest and finish it: each step reads the state
        # the one before it leaves, and its checks are the same.
        both = (
            _rest("start", rest="short"),
            _rest(
                "finish",
                "rest-2.1",
                HOUR,
                hit_point_dice="decline",
                rest_activity={"beyond_light_activity": False},
            ),
        )
        story.turn(*both)
        anchors = story.stored().rest_anchors
        assert (anchors.episode, anchors.last_short_rest_marker) == (None, "rest-2")
        # No finish follows Initiative in its own Turn (combat stands, or the
        # encounter's next event waits for a later Turn), so the interruption
        # it records is always settled later. A refused Turn applies nothing.
        goblin = _creature("monsters.goblins.goblin_warrior")
        foe = SubjectReference(kind="creature", subject_id=goblin.subject_id)
        story.adjudication.creatures[str(goblin.subject_id)] = goblin
        finish = {
            **both[1],
            "attestation": {"instance_id": "rest-3.1", "elapsed_seconds": HOUR},
        }
        for after, why in (
            ((_END_ENCOUNTER, finish), "comes in a later Turn"),
            ((finish,), "outside combat"),
        ):
            assert why in story.refused(
                _rest("start", rest="short"), _start_encounter(me, foe), *after
            )
        assert story.stored().rest_anchors.episode is None
        assert story.stored().rest_anchors.last_short_rest_marker == "rest-2"
    finally:
        story.rig.orch.close()


def test_a_sheet_recording_no_heroic_inspiration_is_not_ready_for_any_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2b F12 (missing differs from False) and its readiness gate; ADR-015c
    admits only a ready sheet to play. An in-play Human whose sheet records
    no ``heroic_inspiration`` (stored out of band: no supported path writes
    it) fails every Turn typed, naming it, before any proposal runs: a Long
    Rest's start, a Turn with no mechanics, and a finish mid-episode.
    Resourceful's convergence at a finish is no waiver: nothing is written
    and the standing episode is kept."""
    story = _rest_story(session_factory, monkeypatch)
    not_ready = "[missing_state] rpg character state is not ready"
    try:
        assert story.stored().species.record_key == "character_origins.human"
        _store(story, heroic_inspiration=None)
        before = story.stored()
        for proposals in ((_rest("start", rest="long"),), ()):
            summary = story.refused(*proposals)
            assert not_ready in summary and "heroic_inspiration" in summary
            assert story.stored() == before
        _store(story, heroic_inspiration=False)
        story.turn(_rest("start", rest="long"))
        _store(story, heroic_inspiration=None)
        resting = story.stored()
        assert resting.rest_anchors.episode is not None
        finish = _rest(
            "finish",
            "rest-1.1",
            8 * HOUR,
            rest_options="decline",
            rest_activity=_SLEPT,
        )
        summary = story.refused(finish)
        assert not_ready in summary and "heroic_inspiration" in summary
        assert story.stored() == resting
    finally:
        story.rig.orch.close()
