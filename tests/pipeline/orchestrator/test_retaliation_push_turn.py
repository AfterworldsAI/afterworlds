"""#231 M2 (grapple lane): a Retaliation's Shove push on a mapped scene.

The Retaliation pauses the wolf's Turn for the Sojourner's choice. Its Shove
push way is judged as the Turn pauses and never blocks it; only a chosen push
that landed moves the wolf, planned again on delivery against the map's
current revision and staged once with that Turn. A push the map no longer
allows fails that delivery whole; a way that couldn't push as the Turn paused
is refused before its die, and the Sojourner chooses again.

Rig: ``test_retaliation_turn``'s wolf, club and Berserker on the mill yard;
the hero stands at B5, the wolf (when placed) at C5, so away is D5.
"""

# ruff: noqa: F811  (``world`` and ``rolled`` are that module's fixtures)
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.mapper import fixture, store
from afterworlds.mapper.fixture import FixtureRefs
from afterworlds.mapper.models import PlaceToken, RebindToken, Token
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import retaliation
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_retaliation_turn import (  # noqa: F401
    SECRETS,
    WAYS,
    _bite,
    _edge,
    _offers,
    _records,
    _World,
    rolled,
    world,
)

TAKE_PUSH = f"{retaliation.TAKE}:2"
TAKE_PRONE = f"{retaliation.TAKE}:3"
WOLF_AT, PUSHED_TO = (2, 4), (3, 4)


def _stage(world: _World, update: Any) -> None:
    with world.rig.session_factory() as s:
        scene = store.active_scene(s, world.rig.story_id)
        assert scene is not None
        head = scene[1].revision
        store.stage_revision(
            s,
            map_id=scene[0].map_id,
            updates=[update.model_copy(update={"base_revision": head})],
            base_revision=head,
            now=datetime.now(UTC),
        )
        s.commit()


def _place(world: _World, token_id: str, ref: str, square: tuple[int, int]) -> None:
    if world.rig.revisions()[-1].snapshot.token(fixture.HERO).ref != (
        mine := f"character:{world.rig.sheet.sheet_id}"
    ):
        # The hero's token stands for this world's character, as play binds it.
        _stage(
            world,
            RebindToken(
                base_revision=0,
                token_id=fixture.HERO,
                was=FixtureRefs().hero_ref,
                ref=mine,
            ),
        )
    _stage(
        world,
        PlaceToken(
            base_revision=0,
            token=Token(
                token_id=token_id,
                glyph="W",
                ref=ref,
                side="hostile",
                label=token_id,
                square=square,
            ),
        ),
    )


def _wolf_square(world: _World) -> Any:
    token = world.rig.revisions()[-1].snapshot.token("wolf")
    return None if token is None else token.square


def _low_saves(monkeypatch: pytest.MonkeyPatch, rolled: list[str]) -> None:
    """From here every d20 is 2: the wolf fails its Strength save."""

    def roll(self: object, expression: str) -> DiceResult:
        rolled.append(expression)
        count, _, rest = expression.partition("d")
        face = 2 if rest.startswith("20") else 3
        return DiceResult(
            expression=expression, raw_rolls=(face,) * int(count), chosen=face
        )

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)


def _announce(world: _World, visibility: str = "shown") -> Any:
    world.adjudication.rolls = [
        _edge("begin_turn", world.wolf),
        _bite(world, visibility),
        *_offers(world),
        _edge("end_turn", world.wolf),
    ]
    announce = world.rig.turn("I brace as the wolf lunges.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    assert world.sequences is not None
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    return view.pending_decision


def _answer(world: _World, decision: Any, option: str) -> Any:
    assert world.sequences is not None
    return world.sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=option,
        )
    )


def _resume(world: _World, sequence_id: Any) -> Any:
    return world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )


def test_a_chosen_push_moves_the_wolf_once_on_delivery(
    world: _World, rolled: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _place(world, "wolf", f"creature:{world.wolf}", WOLF_AT)
    decision = _announce(world)
    assert _wolf_square(world) == WOLF_AT  # nothing moved at the pause
    _low_saves(monkeypatch, rolled)
    ready = _answer(world, decision, TAKE_PUSH)
    before = len(world.rig.revisions())
    resumed = _resume(world, ready.sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert rolled[2:] == ["1d20"], rolled  # the wolf's save alone
    assert _wolf_square(world) == PUSHED_TO
    assert len(world.rig.revisions()) == before + 1  # staged once, with the Turn
    assert world.spent() is True
    ways = _records(world, ready.sequence_id)[2 : 2 + WAYS]
    assert ways[2]["result"] == "pushed"
    assert [w["retaliation"] for i, w in enumerate(ways) if i != 2] == [
        "not_chosen"
    ] * (WAYS - 1)
    heads = len(world.rig.revisions())
    again = _resume(world, ready.sequence_id)
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert len(world.rig.revisions()) == heads and _wolf_square(world) == PUSHED_TO


@pytest.mark.parametrize("option", [TAKE_PRONE, retaliation.LET_GO])
def test_another_way_moves_nothing(
    world: _World, rolled: list[str], monkeypatch: pytest.MonkeyPatch, option: str
) -> None:
    _place(world, "wolf", f"creature:{world.wolf}", WOLF_AT)
    decision = _announce(world)
    _low_saves(monkeypatch, rolled)
    resumed = _resume(world, _answer(world, decision, option).sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert _wolf_square(world) == WOLF_AT


def test_a_push_the_map_no_longer_allows_fails_the_delivery_whole(
    world: _World, rolled: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    _place(world, "wolf", f"creature:{world.wolf}", WOLF_AT)
    decision = _announce(world)
    _low_saves(monkeypatch, rolled)
    ready = _answer(world, decision, TAKE_PUSH)
    # While the Turn waited, something now stands where the wolf would go.
    _place(world, "crate", f"creature:{fixture.GOBLIN}-2", PUSHED_TO)
    hp, heads = world.wolf_hp(), len(world.rig.revisions())
    resumed = _resume(world, ready.sequence_id)
    assert resumed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "push" in str(resumed.pipeline_error_summary)
    assert _wolf_square(world) == WOLF_AT and len(world.rig.revisions()) == heads
    assert world.spent() is False and world.wolf_hp() == hp
    # The sequence stays ready, its die on the ledger: it is never re-rolled.
    assert world.sequences is not None
    assert world.sequences.current(world.rig.story_id) is not None


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_way_that_cannot_push_is_refused_before_its_die(
    world: _World, rolled: list[str], visibility: str
) -> None:
    """The wolf has no token on this map: its push can't be made, which
    neither blocks the Turn nor any other way; choosing it is refused with
    no die drawn, naming nothing hidden, and the Sojourner chooses again."""
    decision = _announce(world, visibility)
    drawn = len(rolled)
    with pytest.raises(ActionSequenceIntegrityError, match="can't push here now") as e:
        _answer(world, decision, TAKE_PUSH)
    told = str(e.value).lower()
    for secret in (*SECRETS, str(world.wolf)):
        assert secret not in told, secret
    assert len(rolled) == drawn
    resumed = _resume(world, _answer(world, decision, TAKE_PRONE).sequence_id)
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert world.spent() is True
