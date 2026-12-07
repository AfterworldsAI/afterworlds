"""CRD Issue 15d, Owner ruling of 2026-12-06: a later roll's sunlight
determination through the orchestrator, the action-resolution sequence and
the actor-turn event log.

A Shadow (Sunlight Weakness on D20 Tests) contests the player-rolled
character in a tracked fight whose entry finding says it stands in sunlight.
Contests run with the S1 supplement applied in memory only (``s1``).

* It has since moved into shade: its check follows the GameMaster's call for
  where it stands now, the call replaces the encounter's finding as a logged
  ``sunlight`` event, and the next Turn's ``established`` reuses that.
* An ``ambiguous`` call is one hidden coin, drawn before the Turn pauses for
  the Sojourner's die; the resume replays it and asks the GameMaster nothing.
* A call left out is asked for once; a malformed answer fails the Turn with
  nothing rolled or written, and is never settled by a coin.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    SunlightFinding,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.services.dnd5e_state import coordination
from tests.ingestion.mechanical.sequence_stack import (
    NOW,
    Stack,
    Story_,
    s1,
    scripted_dice,
    stack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    CLARIFIED,
    REQUESTS,
    g1_store,
    gm,
)
from tests.services.dnd5e_state.builders import complete_character

__all__ = ["g1_store", "gm", "stack"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
SHADOW = "monsters.shadow.shadow"
NOON = "it stands in the open yard at noon"
SHADE = "it has slid under the gatehouse arch, out of the sun"


def _dice(monkeypatch: pytest.MonkeyPatch, coin: int) -> list[str]:
    """Backend dice: the coin shows *coin* (1 is sunlight), every d20 a 10."""
    return scripted_dice(
        monkeypatch,
        lambda e: (coin,) if e == "1d2" else (10,) * int(e.partition("d")[0]),
    )


def _ref(subject: UUID, kind: str = "creature") -> dict[str, str]:
    return {"kind": kind, "subject_id": str(subject)}


def _fight(stack: Stack, monkeypatch: pytest.MonkeyPatch) -> tuple[Story_, UUID]:
    """A wizard and a Shadow, both bound to the S1-supplemented authority, in
    a tracked fight the Shadow entered in sunlight."""
    index = s1(monkeypatch)
    story = stack.story(
        DiceHandling.PLAYER_ROLLS,
        character=complete_character(index, "classes.wizard", 3),
        binding=index.binding,
    )
    shadow = stack.creature(story, SHADOW, hp=27, name="Shade", binding=index.binding)
    plain = stack.turn(story, "I look around.")
    assert plain.disposition is PipelineDisposition.DELIVERED and plain.turn_id
    me = SubjectReference(kind="character", subject_id=story.sheet_id)
    it = SubjectReference(kind="creature", subject_id=shadow)
    with stack.factory() as s:
        read = coordination.read(s, story.story_id)
        document, edge = coordination.start_encounter(
            read.document,
            (
                InitiativeEntry(subject=me, total=15),
                InitiativeEntry(subject=it, total=9),
            ),
            encounter_id=uuid4(),
            sunlight=(
                SunlightFinding(
                    subject=it, in_sunlight=True, decided="gamemaster", basis=NOON
                ),
            ),
        )
        coordination.commit(s, read, document, (edge,), turn_id=plain.turn_id, now=NOW)
        s.commit()
    return story, shadow


def _contest(story: Story_, shadow: UUID, *calls: dict[str, Any]) -> dict[str, Any]:
    proposal: dict[str, Any] = {
        "check_label": "Wrestling the shade",
        "subsystem_tag": "contest",
        "visibility": "shown",
        "operation": "contest",
        "contest": {
            "initiator": {
                "subject": _ref(story.sheet_id, "character"),
                "ability": "strength",
                "skill": "athletics",
            },
            "resister": {"subject": _ref(shadow), "ability": "strength"},
            "stakes": "who holds the doorway",
        },
    }
    if calls:
        proposal["sunlight"] = list(calls)
    return proposal


def _call(shadow: UUID, exposure: str, basis: str, **more: Any) -> dict[str, Any]:
    return {"subjects": [_ref(shadow)], "exposure": exposure, "basis": basis, **more}


def _play(stack: Stack, gm: GM, story: Story_, proposal: dict[str, Any]) -> None:
    """Announce *proposal*, roll the Sojourner's die and deliver the Turn."""
    gm.append([proposal])
    announce = stack.turn(story, "I shove the shade back from the doorway.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    stack.roll(view.pending_roll, 12)
    result = _resume(stack, story, view.sequence_id)
    assert result.disposition is PipelineDisposition.DELIVERED, result


def _resume(stack: Stack, story: Story_, sequence_id: UUID) -> Any:
    """Deliver the story's sequence *sequence_id* (a story here has several)."""
    return stack.orchestrator.orchestrate_rpg_resume(
        story.story_id,
        story.node_id,
        sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=stack.sojourner_id,
    )


def _findings(stack: Stack, story: Story_) -> list[tuple[bool, str, str]]:
    with stack.factory() as s:
        document = coordination.read(s, story.story_id).document
        events = coordination.logged(s, story.story_id)
    # The stored findings are exactly what the event log rebuilds.
    assert coordination.replay(events).encounter == document.encounter
    assert document.encounter is not None
    return [(f.in_sunlight, f.decided, f.basis) for f in document.encounter.sunlight]


def _logged(stack: Stack, story: Story_) -> list[dict[str, Any]]:
    with stack.factory() as s:
        return [
            e.payload or {}
            for _, e in coordination.logged(s, story.story_id)
            if e.kind == "sunlight"
        ]


def _gm_calls(since: int) -> list[str | None]:
    return [
        r.forced_tool_name
        for r in REQUESTS[since:]
        if r.pass_id.value == "rpg_adjudication"
    ]


def test_a_shadow_that_moved_into_shade_checks_without_its_entry_finding(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story, shadow = _fight(stack, monkeypatch)
    rolled = _dice(monkeypatch, coin=1)

    _play(stack, gm, story, _contest(story, shadow, _call(shadow, "none", SHADE)))
    # One plain die: not the Disadvantage of the finding it entered with.
    assert rolled == ["1d20"]
    assert _findings(stack, story) == [(False, "gamemaster", SHADE)]
    (event,) = _logged(stack, story)
    assert event["sunlight"][0]["basis"] == SHADE
    # The basis reaches the GameMaster's own pass only: no other pass (the
    # Writer's included) is sent it.
    assert not any(
        SHADE in block.text
        for request in REQUESTS
        if request.pass_id.value != "rpg_adjudication"
        for block in (*request.system_blocks, *request.rendered_blocks)
    )

    # Nothing has changed since: the next check names the finding, and it is
    # the reassessed one that is reused.
    del rolled[:]
    same = _call(shadow, "established", "still under the arch", same_as=_ref(shadow))
    _play(stack, gm, story, _contest(story, shadow, same))
    assert rolled == ["1d20"]
    assert _findings(stack, story) == [(False, "gamemaster", SHADE)]

    # It steps back out into the yard: reassessed again, with Disadvantage.
    del rolled[:]
    _play(stack, gm, story, _contest(story, shadow, _call(shadow, "sunlight", NOON)))
    assert rolled == ["2d20kl1"]
    assert _findings(stack, story) == [(True, "gamemaster", NOON)]
    assert len(_logged(stack, story)) == 3


def test_an_ambiguous_checks_coin_is_flipped_once_across_the_pause(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story, shadow = _fight(stack, monkeypatch)
    rolled = _dice(monkeypatch, coin=2)  # shade, against the entry finding
    # The proposal leaves the call out; asked once, the GameMaster says the
    # conditions leave it open.
    CLARIFIED.append(
        lambda _request: [_call(shadow, "ambiguous", "dusk") | {"request": 0}]
    )
    gm.append([_contest(story, shadow)])
    before = len(REQUESTS)
    announce = stack.turn(story, "I shove the shade back from the doorway.")
    assert announce.disposition is PipelineDisposition.DELIVERED, announce
    assert _gm_calls(before) == ["produce_adjudication_proposals", "determine_sunlight"]
    # The coin is settled before the Turn pauses for the Sojourner's die.
    assert rolled == ["1d2"]
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    stack.roll(view.pending_roll, 12)
    before = len(REQUESTS)
    result = stack.resume(story)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    # The resume asks the GameMaster nothing about sunlight and flips nothing.
    assert "determine_sunlight" not in _gm_calls(before)
    assert rolled == ["1d2", "1d20"]
    assert _findings(stack, story) == [(False, "coin", "dusk")]


@pytest.mark.parametrize(
    "answer",
    [None, "it is hard to say", [{"subjects": "everyone", "exposure": "bright"}], []],
    ids=["nothing", "prose", "ill-formed", "left-out"],
)
def test_a_failed_clarification_fails_the_turn_and_changes_nothing(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch, answer: Any
) -> None:
    story, shadow = _fight(stack, monkeypatch)
    rolled = _dice(monkeypatch, coin=1)
    CLARIFIED.append(answer)
    gm.append([_contest(story, shadow)])
    before = len(REQUESTS)
    result = stack.turn(story, "I shove the shade back from the doorway.")
    # The pass's ordinary failure handling: no delivery, no coin, no sequence.
    assert result.disposition is not PipelineDisposition.DELIVERED, result
    assert _gm_calls(before) == ["produce_adjudication_proposals", "determine_sunlight"]
    assert rolled == [] and stack.sequences.current(story.story_id) is None
    assert _findings(stack, story) == [(True, "gamemaster", NOON)]
    assert _logged(stack, story) == []


@pytest.mark.parametrize(
    ("answers", "dice", "findings"),
    [
        # Open at the first check and unchanged at the second: one coin
        # (shade, against the entry finding), reused.
        (
            [("ambiguous", "dusk", 0), ("established", "still there", 1)],
            ["1d2", "1d20", "1d20"],
            [(False, "coin", "dusk")],
        ),
        # In the sun for the first check, under the arch for the second,
        # answered in the other order.
        (
            [("none", SHADE, 1), ("sunlight", NOON, 0)],
            ["2d20kl1", "1d20"],
            [(False, "gamemaster", SHADE)],
        ),
    ],
    ids=["one-coin", "sun-then-shade"],
)
def test_two_checks_by_one_shadow_in_a_turn_are_each_answered_for_themselves(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    answers: list[tuple[str, str, int]],
    dice: list[str],
    findings: list[tuple[bool, str, str]],
) -> None:
    """PR #237 review: both contests leave the call out. The one
    clarification asks about each under its own request, and each answer
    settles the check it names, across both pauses for the Sojourner's die."""
    story, shadow = _fight(stack, monkeypatch)
    rolled = _dice(monkeypatch, coin=2)
    seen: list[Any] = []

    def answer(request: Any) -> list[dict[str, Any]]:
        seen.append(request.rendered_blocks[-1].text)
        return [
            _call(shadow, exposure, basis, request=at)
            | ({"same_as": _ref(shadow)} if exposure == "established" else {})
            for exposure, basis, at in answers
        ]

    CLARIFIED.append(answer)
    gm.append([_contest(story, shadow), _contest(story, shadow)])
    before = len(REQUESTS)
    result = stack.turn(story, "I shove the shade back, and again.")
    assert result.disposition is PipelineDisposition.DELIVERED, result
    # The Sojourner's die for each check, then the one narration.
    for _ in range(2):
        view = stack.sequences.current(story.story_id)
        assert view is not None and view.pending_roll is not None
        stack.roll(view.pending_roll, 12)
    result = _resume(stack, story, view.sequence_id)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert stack.sequences.current(story.story_id) is None
    # Asked once, each check under its own request; no resume asks again.
    assert _gm_calls(before).count("determine_sunlight") == 1
    (question,) = seen
    assert '"request": 0' in question and '"request": 1' in question
    assert rolled == dice
    assert _findings(stack, story) == findings
    # The bases stay with the GameMaster's own pass.
    assert not any(
        basis in block.text
        for request in REQUESTS[before:]
        if request.pass_id.value != "rpg_adjudication"
        for _, basis, _ in answers
        for block in (*request.system_blocks, *request.rendered_blocks)
    )
