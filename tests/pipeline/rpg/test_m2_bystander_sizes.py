"""#231 M2 (ADR-015b 15b-56; Owner decision A of 1 January 2027: "Have the
GM privately establish and remember the bystander's size when needed"): a
turn ending in the space of a creature the Turn can't read, through the real
adjudication pass, the real ``end_turn`` edge and C31 on the mill yard.

* A story-placed token (``story:<token>``, no instance): its size is asked
  of the GameMaster once, privately, before any die, and the engine applies
  the rule. Nothing the party reads names the token, its size or the basis.
* A size the story's coordination remembers for that token on that map is
  reused, never asked again; one remembered for another map or ref is not.
* An instance standing on the map outside the fight's order is read (its
  own size and life), never asked about or guessed.
* A size the GameMaster volunteers in its proposal is discarded; an answer
  that is not exactly one listed size per listed token is the pass's typed
  failure, naming no token.
* A Paralyzed goblin, which can't move clear, ends its turn (no deadlock).
* A stat block printing several sizes is asked within them.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any
from uuid import UUID

import pytest

from afterworlds.entitlement.enums import ModelTier, PipelinePassId
from afterworlds.ingestion.mechanical.representation import ConditionKind, CreatureSize
from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import MapRecord, Revision, Token
from afterworlds.mapper.views import player_snapshot
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    SizeFinding,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import BystanderSize
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
    ProviderToolCallPart,
)
from afterworlds.pipeline.rpg import grapple, shared_space
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.caller import (
    DETERMINE_SIZES_TOOL_NAME,
    PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME,
)
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.rpg.spatial_turn import SceneTurn, SpatialTurnService
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_companion_moves import _combat, _Faces, _Yard
from tests.pipeline.rpg.test_m2_shared_space_turn import (
    _end,
    _prone_on,
    _shared,
    _yard,
)

MAP = UUID("5b1c0e35-34f1-4f7a-9a52-2d0c7f1b8e11")
TOKEN = "bystander"
BASIS = "the miller, described as a broad-shouldered man"


class _GM:
    """The GameMaster: its proposals, and its answer to a size question."""

    def __init__(self, rolls: list[dict[str, Any]], sizes: Any) -> None:
        self.rolls, self.sizes = rolls, sizes
        self.asked: list[str] = []

    def call(self, request: ProviderCallRequest) -> ProviderCallResult:
        if request.forced_tool_name == DETERMINE_SIZES_TOOL_NAME:
            self.asked.append(request.rendered_blocks[-1].text)
            name, data = DETERMINE_SIZES_TOOL_NAME, {"sizes": self.sizes}
        else:
            name = PRODUCE_ADJUDICATION_PROPOSALS_TOOL_NAME
            data = {"rolls": self.rolls, "reasoning_note": None}
        return ProviderCallResult(
            pass_id=PipelinePassId.RPG_ADJUDICATION,
            provider_name="fake",
            model_identifier="fake-model",
            model_tier=ModelTier.HAIKU,
            content_parts=[ProviderToolCallPart(tool_name=name, tool_input=data)],
            input_token_count=100,
            output_token_count=50,
            cache_read_token_count=None,
            cache_creation_token_count=None,
            cache_warmed=False,
            latency_ms=10,
        )

    @property
    def provider_name(self) -> str:
        return "fake"


def _answer(size: str = "medium", token: str = TOKEN) -> dict[str, str]:
    return {"token": token, "size": size, "basis": BASIS}


def _story(hidden: bool = False, square: str = "G8") -> Token:
    """A creature the narration placed (``mapper.narration``)."""
    return Token(
        token_id=TOKEN,
        glyph="b",
        ref=f"story:{TOKEN}",
        side="hostile" if hidden else "neutral",
        label="The miller",
        square=coords.parse(square),
        hidden=hidden,
    )


def _with(yard: _Yard, *tokens: Token) -> _Yard:
    snap = yard.snap.model_copy(update={"tokens": (*yard.snap.tokens, *tokens)})
    return dataclasses.replace(yard, snap=snap)


def _planner(yard: _Yard) -> Any:
    """The mill yard as the map the Turn read, on one map id (``MAP``)."""
    record = MapRecord(
        map_id=MAP,
        story_id=_STORY_ID,
        place_key="mill",
        label="the mill yard",
        seed=fixture.SEED,
        generator_version="test",
        revision=1,
    )
    revision = Revision(
        map_id=MAP,
        revision=1,
        parent_revision=0,
        turn_id=None,
        snapshot=yard.snap,
        content_hash="test",
    )
    base = SceneTurn(
        record=record,
        revision=revision,
        player=player_snapshot(yard.snap),
        scene_text="",
        mover=None,
        intent=None,
    )
    spatial = SpatialTurnService(
        None,  # type: ignore[arg-type]
        lambda *_: None,  # type: ignore[arg-type,return-value]
        subject_loader=yard.load,
    )
    return spatial.creature_planner(base)


def _adjudicate(yard: _Yard, document: TurnCoordination, gm: _GM, *faces: int) -> Any:
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=yard.load,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 2, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )
    return service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        yard.hero,
        _Faces(*faces),
        provider=gm,
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
        creature_moves=_planner(yard),
        gamemaster_map="[GameMaster map]",
    )


def _goblin_turn(yard: _Yard) -> TurnCoordination:
    """The goblin's turn; Ash is in no order (Wren and the hero are)."""
    return _combat(yard, yard.goblin, yard.hero, yard.wren)


def _asked(gm: _GM) -> list[dict[str, Any]]:
    [text] = gm.asked
    listed: list[dict[str, Any]] = json.loads(text.split("\n")[1])
    return listed


def _remembered(yard: _Yard, size: CreatureSize, **over: Any) -> TurnCoordination:
    found = SizeFinding.model_validate(
        {
            "map_id": MAP,
            "token": TOKEN,
            "ref": f"story:{TOKEN}",
            "size": size,
            "basis": BASIS,
            **over,
        }
    )
    return _goblin_turn(yard).model_copy(update={"sizes": (found,)})


def _private(result: Any, caplog: pytest.LogCaptureFixture) -> None:
    """What the party can read names neither the token nor the basis."""
    told = json.dumps([v.model_dump(mode="json") for v in result.writer_views])
    for secret in (TOKEN, "miller", BASIS):
        assert secret not in told
        assert secret not in caplog.text
        for record in result.proposals:
            assert secret not in json.dumps(_shared(record))


# -- a story-placed token ---------------------------------------------------------


@pytest.mark.parametrize("hidden", [False, True])
@pytest.mark.parametrize(("size", "status"), [("medium", "owed"), ("tiny", "exempt")])
def test_a_story_token_s_size_is_asked_once_and_the_engine_applies_it(
    hidden: bool, size: str, status: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The Small goblin ends in the miller's space: Medium leaves it Prone,
    Tiny doesn't. No instance, initiative place or binding comes of it."""
    caplog.set_level(logging.DEBUG)
    yard = _with(_yard(wren_at="H8"), _story(hidden))
    gm = _GM([_end(yard.goblin)], [_answer(size)])
    result = _adjudicate(yard, _goblin_turn(yard), gm)
    [listed] = _asked(gm)
    assert listed["token"] == TOKEN and listed["placed_by"] == "story"
    assert listed["sizes"] == [s.value for s in CreatureSize]
    [ended] = result.proposals
    assert _shared(ended)["status"] == status
    assert len(_prone_on(ended, yard.goblin)) == (1 if status == "owed" else 0)
    assert ended.bystander_sizes == (
        BystanderSize(
            token=TOKEN, size=size, basis=BASIS, map_id=MAP, ref=f"story:{TOKEN}"  # type: ignore[arg-type]
        ),
    )
    assert ended.created == () and ended.tokens_bound == ()
    assert ended.encounter_event is None
    _private(result, caplog)


def test_a_remembered_size_is_reused_and_never_asked_again() -> None:
    yard = _with(_yard(wren_at="H8"), _story())
    gm = _GM([_end(yard.goblin)], [])
    [ended] = _adjudicate(yard, _remembered(yard, CreatureSize.MEDIUM), gm).proposals
    assert gm.asked == []
    assert _shared(ended)["status"] == "owed"
    assert ended.bystander_sizes == ()  # nothing new to remember


@pytest.mark.parametrize(
    "over", [{"map_id": UUID(int=7)}, {"ref": "creature:" + str(UUID(int=8))}]
)
def test_a_size_remembered_on_another_map_or_ref_is_asked_again(
    over: dict[str, Any],
) -> None:
    yard = _with(_yard(wren_at="H8"), _story())
    gm = _GM([_end(yard.goblin)], [_answer("tiny")])
    document = _remembered(yard, CreatureSize.MEDIUM, **over)
    [ended] = _adjudicate(yard, document, gm).proposals
    assert len(gm.asked) == 1
    assert _shared(ended)["status"] == "exempt"


def test_a_size_volunteered_in_the_proposal_is_discarded() -> None:
    yard = _with(_yard(wren_at="H8"), _story())
    volunteered = {
        **_end(yard.goblin),
        "bystander_sizes": [_answer("tiny")],
        "bystanders": [],
    }
    gm = _GM([volunteered], [_answer("medium")])
    [ended] = _adjudicate(yard, _goblin_turn(yard), gm).proposals
    assert len(gm.asked) == 1
    assert _shared(ended)["status"] == "owed"


@pytest.mark.parametrize(
    "sizes",
    [
        [],  # left out
        [_answer(), _answer()],  # twice
        [_answer(), _answer(token="wren")],  # a token not asked about
        [_answer(size="enormous")],  # no size
        [{"token": TOKEN, "size": "medium"}],  # no basis
        "medium",  # not a list
    ],
)
def test_an_answer_that_is_not_one_listed_size_per_token_fails_the_pass(
    sizes: Any, caplog: pytest.LogCaptureFixture
) -> None:
    yard = _with(_yard(wren_at="H8"), _story(hidden=True))
    gm = _GM([_end(yard.goblin)], sizes)
    with pytest.raises(AdjudicationPassError) as failed:
        _adjudicate(yard, _goblin_turn(yard), gm)
    for secret in (TOKEN, BASIS, "miller"):
        assert secret not in str(failed.value)
        assert secret not in caplog.text


# -- an instance outside the fight's order ----------------------------------------


def test_an_instance_on_the_map_outside_the_order_is_read_not_asked() -> None:
    """Ash, a Medium companion in no initiative order, in the goblin's space:
    read as the Turn's subject (rechecked at commit), so the Small goblin is
    Prone; nothing is asked."""
    yard = _yard(wren_at="H8", ash_at="G8")
    gm = _GM([_end(yard.goblin)], [])
    result = _adjudicate(yard, _goblin_turn(yard), gm)
    assert gm.asked == []
    [ended] = result.proposals
    assert _shared(ended)["status"] == "owed"
    assert any(s.subject_id == yard.ash.subject_id for s in result.subjects)


def test_a_token_whose_ref_names_no_instance_still_refuses_unnamed() -> None:
    """The lurker's ref names no creature of the story: not read, never
    guessed, never asked about; the end refuses with the generic words."""
    from afterworlds.pipeline.rpg import spatial_turn
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    yard = _yard(wren_at="H8", lurker=True)
    gm = _GM([_end(yard.goblin)], [])
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, _goblin_turn(yard), gm)
    assert caught.value.detail == spatial_turn.MOVE_REFUSED
    assert gm.asked == []


# -- the deadlock ----------------------------------------------------------------


def _paralyzed(yard: _Yard) -> _Yard:
    held = ConditionInstance(
        instance_id="p",
        condition=ConditionKind.PARALYZED,
        visibility="visible",  # type: ignore[arg-type]
    )
    state = yard.goblin.stored.state.model_copy(update={"conditions": (held,)})
    goblin = dataclasses.replace(
        yard.goblin, stored=dataclasses.replace(yard.goblin.stored, state=state)
    )
    return dataclasses.replace(yard, goblin=goblin)


def test_a_paralyzed_goblin_on_a_story_token_ends_its_turn() -> None:
    """It can't move clear: before the fix every end refused, so its end of
    turn never came. Now the miller's size is asked once and the end
    resolves, Prone applied."""
    yard = _paralyzed(_with(_yard(wren_at="H8"), _story()))
    gm = _GM([_end(yard.goblin)], [_answer("medium")])
    [ended] = _adjudicate(yard, _goblin_turn(yard), gm).proposals
    assert ended.turn_edge is not None and ended.turn_edge.kind == "end"
    assert len(_prone_on(ended, yard.goblin)) == 1


# -- a stat block printing several sizes (unit, :func:`to_determine`) -------------


def _scene(yard: _Yard, **known: CreatureSize) -> shared_space.Scene:
    return shared_space.Scene(yard.snap, {}, {}, {}, known)  # type: ignore[arg-type]


def _subjects(yard: _Yard) -> dict[tuple[str, str], Any]:
    return {
        ("creature", str(yard.goblin.subject_id)): yard.goblin,
        ("character", str(yard.wren.subject_id)): yard.wren,
    }


def _op(yard: _Yard) -> Any:
    from types import SimpleNamespace

    from afterworlds.models.rpg import SubjectRef

    ref = SubjectRef(kind="creature", subject_id=yard.goblin.subject_id)
    return SimpleNamespace(operation="end_turn", subject=ref)


def test_a_printed_choice_of_sizes_is_asked_within_those_sizes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The goblin's stat block read as "Medium or Small" (as the Assassin's
    prints), in the space of the miller, whose size (Small) is remembered:
    Small beside Small is Prone, Medium isn't, so the goblin's own size is
    asked, within the two printed; once known, nothing is. Beside Medium
    Wren either size is Prone, so nothing is asked."""
    printed = (CreatureSize.MEDIUM, CreatureSize.SMALL)
    real = grapple.sizes_of
    monkeypatch.setattr(
        grapple,
        "sizes_of",
        lambda s: printed if isinstance(s, TurnCreature) else real(s),
    )
    yard = _with(_yard(wren_at="H8"), _story())
    small = {TOKEN: CreatureSize.SMALL}
    asks = shared_space.to_determine(
        _scene(yard, **small), [_op(yard)], yard.hero, _subjects(yard)
    )
    goblin_ref = f"creature:{yard.goblin.subject_id}"
    assert asks == {0: {fixture.GOBLIN: (goblin_ref, printed)}}
    for size in printed:
        known = {**small, fixture.GOBLIN: size}
        assert (
            shared_space.to_determine(
                _scene(yard, **known), [_op(yard)], yard.hero, _subjects(yard)
            )
            == {}
        )
    # Through the pass: a size outside the printed two fails it, unnamed; a
    # printed one is carried and settles the end.
    gm = _GM([_end(yard.goblin)], [_answer("large", token=fixture.GOBLIN)])
    document = _remembered(yard, CreatureSize.SMALL)
    with pytest.raises(AdjudicationPassError) as failed:
        _adjudicate(yard, document, gm)
    assert fixture.GOBLIN not in str(failed.value)
    gm = _GM([_end(yard.goblin)], [_answer("medium", token=fixture.GOBLIN)])
    [ended] = _adjudicate(yard, document, gm).proposals
    [listed] = _asked(gm)
    assert listed["placed_by"] == "stat block instance"
    assert listed["sizes"] == ["medium", "small"]
    assert _shared(ended)["status"] == "exempt"
    [carried] = ended.bystander_sizes
    assert (carried.token, carried.ref, carried.size) == (
        fixture.GOBLIN,
        goblin_ref,
        "medium",
    )
    beside_wren = _yard()
    assert (
        shared_space.to_determine(
            _scene(beside_wren),
            [_op(beside_wren)],
            beside_wren.hero,
            _subjects(beside_wren),
        )
        == {}
    )


def test_several_moves_are_judged_on_each_course_they_can_take() -> None:
    """README limitation 5: a creature's move (op 0), a push (op 1) and a
    later push (op 2) planned on each branch of the first (``plan_pushes``:
    to E5 if the first landed, to D4 if it was resisted). The maps judged
    are every course they can take: the move landed or not, with the
    pushes landed or resisted in turn. Never the later push's landed-branch
    plan with the first resisted, or its resisted-branch plan with the first
    landed. The first map has everything landed, the last is the base."""
    from types import SimpleNamespace

    yard = _yard()
    base = yard.snap
    [a, b, c, *_] = base.tokens

    def put(on: Any, token: Any, square: str) -> Any:
        return on.model_copy(
            update={
                "tokens": tuple(
                    (
                        t.model_copy(update={"square": coords.parse(square)})
                        if t.token_id == token.token_id
                        else t
                    )
                    for t in on.tokens
                )
            }
        )

    def plan(on: Any, token: Any, square: str) -> Any:
        return SimpleNamespace(
            scene=SimpleNamespace(truth=on),
            after=SimpleNamespace(truth=put(on, token, square)),
            pause=None,
        )

    move = plan(base, c, "H2")
    first = plan(move.after.truth, b, "C3")
    scene = shared_space.Scene(
        base,
        {0: move},  # type: ignore[dict-item]
        {
            (1, ()): (first, ()),
            (2, (True,)): (plan(first.after.truth, a, "E5"), ()),
            (2, (False,)): (plan(move.after.truth, a, "D4"), ()),
        },  # type: ignore[dict-item]
        {},
    )
    maps = shared_space._landings(scene, 3)  # noqa: SLF001

    def at(truth: Any) -> tuple[str, str, str]:
        where = {t.token_id: coords.label(t.square) for t in truth.tokens}
        return where[a.token_id], where[b.token_id], where[c.token_id]

    a0, b0, c0 = at(base)
    assert at(maps[0]) == ("E5", "C3", "H2") and at(maps[-1]) == (a0, b0, c0)
    pushes = {(x, y) for x, y, _ in map(at, maps)}
    assert pushes == {("E5", "C3"), (a0, "C3"), ("D4", b0), (a0, b0)}
    assert ("E5", b0) not in pushes and ("D4", "C3") not in pushes  # impossible
    assert {z for _, _, z in map(at, maps)} == {"H2", c0}
    assert len(maps) == 4 * 2  # four courses of the pushes, the move or not


# -- the prompt and the tool --------------------------------------------------


def test_prompt_v60_and_the_tool_tell_the_gamemaster_how_to_answer() -> None:
    from afterworlds.pipeline.rpg.caller import DETERMINE_SIZES_TOOL_SPEC
    from afterworlds.pipeline.rpg.service import load_adjudication_prompt

    prompt = " ".join(load_adjudication_prompt().split())
    assert "; v60 (CRD Issue 15d, #231 M2, ADR-015b 15b-56" in prompt
    assert "; v59 (CRD Issue 15d, #231 M2 the GameMaster's role on C31" in prompt
    section = prompt[prompt.index("### When a creature's size is asked of you") :]
    section = section[: section.index("### When a Reaction waits on you")]
    for text in (
        "`[Size clarification]`",
        "`determine_sizes` tool alone",
        "Never propose a size yourself",
        "Do not ask the Sojourner",
        "A hidden creature stays hidden",
    ):
        assert text in section, text
    item = DETERMINE_SIZES_TOOL_SPEC["input_schema"]["properties"]["sizes"]["items"]
    assert item["required"] == ["token", "size", "basis"]
    assert item["properties"]["size"]["enum"] == [s.value for s in CreatureSize]
    assert item["additionalProperties"] is False


# -- a Turn that pauses before the end ------------------------------------------


def _hero_end(yard: _Yard) -> Any:
    from types import SimpleNamespace

    from afterworlds.models.rpg import SubjectRef

    ref = SubjectRef(kind="character", subject_id=yard.hero.subject_id)
    return SimpleNamespace(operation="end_turn", subject=ref)


def test_an_end_a_resume_resolves_is_asked_for_where_the_move_may_stop() -> None:
    """The hero's interrupted move may stop at E8, where the miller stands,
    and its end resolves on resume, which has no GameMaster pass: the size
    is asked before the pause, and with it the preflight lets the Turn
    pause; unknown, it refuses now rather than leave the resume stuck."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    yard = _with(_yard(wren_at="H8"), _story(square="E8"))
    ops, subjects = [_hero_end(yard)], _subjects(yard)
    stop = ((fixture.HERO, coords.parse("E8")),)
    assert shared_space.to_determine(_scene(yard), ops, yard.hero, subjects) == {}
    asks = shared_space.to_determine(
        _scene(yard), ops, yard.hero, subjects, pause_at=0, stops=stop
    )
    assert asks == {0: {TOKEN: (f"story:{TOKEN}", tuple(CreatureSize))}}
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.preflight(
            _scene(yard), ops, yard.hero, subjects, pause_at=0, stops=stop
        )
    assert caught.value.detail == shared_space.UNKNOWN
    for size in (CreatureSize.TINY, CreatureSize.MEDIUM):
        shared_space.preflight(
            _scene(yard, **{TOKEN: size}),
            ops,
            yard.hero,
            subjects,
            pause_at=0,
            stops=stop,
        )


def test_a_resumed_end_judges_with_the_size_its_paused_turn_carried() -> None:
    """The orchestrator's resume (``_shared_ends``) reads the size from the
    sequence's persisted proposals: no second question, the same answer."""
    from types import SimpleNamespace
    from uuid import uuid4

    from afterworlds.models.rpg import RollProposal
    from afterworlds.pipeline.orchestrator.service import OrchestratorService
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
    from afterworlds.pipeline.rpg.models import AdjudicationPassResult
    from tests.pipeline.rpg.test_m2_shared_space_turn import _record

    yard = _with(_yard(wren_at="H8"), _story())
    stated = {**_answer("medium"), "map_id": str(MAP), "ref": f"story:{TOKEN}"}
    carried = RollProposal.model_validate(
        {**_end(yard.goblin), "bystander_sizes": [stated]}
    )
    scene = SimpleNamespace(truth=yard.snap, record=SimpleNamespace(map_id=MAP))
    orch = SimpleNamespace(
        _spatial=SimpleNamespace(prepare=lambda _story, _text: scene)
    )

    def resumed(proposals: list[Any]) -> Any:
        delivery = SimpleNamespace(
            delivered=0,
            prepared=SimpleNamespace(
                sheet=yard.hero,
                subjects=_subjects(yard),
                coordination=None,
                proposals=proposals,
            ),
        )
        return OrchestratorService._shared_ends(  # type: ignore[arg-type]  # noqa: SLF001
            orch,
            uuid4(),
            delivery,
            AdjudicationPassResult(proposals=(_record(yard.goblin),), writer_views=()),
            SimpleNamespace(legs=(), movement=None),  # type: ignore[arg-type]
            None,
            None,
            None,
        )

    [ended] = resumed([carried]).proposals
    assert _shared(ended)["status"] == "owed"
    assert len(_prone_on(ended, yard.goblin)) == 1
    # Without it, the resume could only refuse: what the announce Turn's
    # question and preflight prevent.
    with pytest.raises(AdjudicationRefusal) as caught:
        resumed([RollProposal.model_validate(_end(yard.goblin))])
    assert caught.value.detail == shared_space.UNKNOWN
