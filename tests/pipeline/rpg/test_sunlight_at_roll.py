"""CRD Issue 15d, Owner ruling of 2026-12-06: a later roll that turns on
sunlight is determined for where and when it is made.

A Shadow's saving throws (its Sunlight Weakness is typed on D20 Tests) and a
sunlight-bearing creature's contest checks never read the finding of its
entry into the fight unasked. Each such operation carries the GameMaster's own
``sunlight`` call: a fresh determination when anything relevant changed (it
moved into shade), ``established`` when nothing did (the finding is reused,
coin included), ``ambiguous`` for one fair hidden coin. A save outside any
tracked fight is determined the same way. A call the proposal leaves out is
obtained by one clarification; a failed or malformed clarification fails the
pass and is never read as an ambiguous scene.

Driven through ``RpgAdjudicationPassService.adjudicate`` (the Topple save and
the contest) and, for a paused Turn, ``prepare_turn`` / ``resolve_turn`` on the
proposals and records the sequence stored.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.entitlement.enums import ModelTier, PipelinePassId
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    SunlightFinding,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline._refusal import ProviderRefusalError
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
    ProviderTextPart,
    ProviderToolCallPart,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_masteries import STAFF, _fighter
from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal

SHADOW = "monsters.shadow.shadow"
WEAKNESS = f"{SHADOW}/Sunlight Weakness"
NOON = "it stands in the open yard at noon"
SHADE = "it has slid under the gatehouse arch, out of the sun"


class _Gm:
    """The GameMaster: its proposals, then each clarification's answer (the
    tool parts, or an exception the provider raises)."""

    def __init__(self, proposals: list[RollProposal], *clarified: Any) -> None:
        self.rolls = [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        self.clarified = list(clarified)
        self.requests: list[ProviderCallRequest] = []

    def call(self, request: ProviderCallRequest) -> ProviderCallResult:
        self.requests.append(request)
        if request.forced_tool_name == "determine_sunlight":
            answer = self.clarified.pop(0)
            if isinstance(answer, Exception):
                raise answer
            parts = answer
        else:
            parts = [
                ProviderToolCallPart(
                    tool_name="produce_adjudication_proposals",
                    tool_input={"rolls": self.rolls, "reasoning_note": None},
                )
            ]
        return ProviderCallResult(
            pass_id=PipelinePassId.RPG_ADJUDICATION,
            provider_name="fake",
            model_identifier="fake-model",
            model_tier=ModelTier.HAIKU,
            content_parts=parts,
            input_token_count=100,
            output_token_count=50,
            cache_read_token_count=None,
            cache_creation_token_count=None,
            cache_warmed=False,
            latency_ms=10,
        )

    @property
    def asked(self) -> list[list[dict[str, Any]]]:
        """What each clarification asked about."""
        return [
            json.loads(r.rendered_blocks[-1].text.split("\n")[1])
            for r in self.requests
            if r.forced_tool_name == "determine_sunlight"
        ]


def _answer(*calls: dict[str, Any]) -> list[Any]:
    return [
        ProviderToolCallPart(
            tool_name="determine_sunlight", tool_input={"sunlight": list(calls)}
        )
    ]


class _Dice:
    """Backend dice: the coin shows *coin* (1 is sunlight), every d20 a 15
    (the attack hits), any other die a 3."""

    def __init__(self, coin: int = 1) -> None:
        self.coin, self.calls = coin, []  # type: ignore[var-annotated]

    def roll(self, expression: str) -> DiceResult:
        self.calls.append(expression)
        face = self.coin if expression == "1d2" else 15 if "d20" in expression else 3
        faces = (face,) * int(expression.partition("d")[0])
        return DiceResult(expression=expression, raw_rolls=faces, chosen=face)


def _ref(subject: Any) -> dict[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return {"kind": kind, "subject_id": str(subject.subject_id)}


def _reference(subject: Any) -> SubjectReference:
    return SubjectReference.model_validate(_ref(subject))


def _call(
    subject: Any, exposure: str, basis: str = NOON, **more: Any
) -> dict[str, Any]:
    return {"subjects": [_ref(subject)], "exposure": exposure, "basis": basis, **more}


def _topple(shadow: Any, *calls: dict[str, Any]) -> RollProposal:
    """The fighter's quarterstaff hit with Topple: the Shadow saves."""
    return _proposal(shadow, STAFF, mastery=True).model_copy(
        update={
            "sunlight": RollProposal.model_validate(
                {**_BARE, "sunlight": list(calls)}
            ).sunlight
        }
    )


_BARE = {"check_label": "x", "subsystem_tag": "x", "visibility": "shown"}


def _fight(fighter: Any, shadow: Any, *found: SunlightFinding) -> TurnCoordination:
    """A tracked fight on the fighter's turn, the Shadow's entry finding
    recorded (*found*)."""
    me, it = _reference(fighter), _reference(shadow)
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=me, total=15), InitiativeEntry(subject=it, total=9)),
        encounter_id=uuid4(),
        sunlight=found,
    )
    return coordination.apply_edge(document, "begin", me, begun_this_turn=False)[0]


def _no_fight(fighter: Any) -> TurnCoordination:
    from afterworlds.models.dnd5e_state import ActiveTurn

    return TurnCoordination(
        active=ActiveTurn(subject=_reference(fighter), instance=1), next_instance=2
    )


def _finding(shadow: Any, lit: bool, decided: str = "gamemaster") -> SunlightFinding:
    return SunlightFinding(
        subject=_reference(shadow), in_sunlight=lit, decided=decided, basis=NOON
    )


def _service(shadow: Any, document: TurnCoordination) -> RpgAdjudicationPassService:
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        aura_loader=lambda _story: [],
    )


def _turn(
    fighter: Any,
    shadow: Any,
    document: TurnCoordination,
    gm: _Gm,
    dice: _Dice,
    **more: Any,
) -> Any:
    return _service(shadow, document).adjudicate(
        _make_assembled(),
        _make_session(more.pop("handling", DiceHandling.AI_ROLLS)),
        fighter,
        dice,  # type: ignore[arg-type]
        provider=gm,  # type: ignore[arg-type]
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        **more,
    )


def _save(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)["mastery"]["save"]  # type: ignore[no-any-return]


def _pair() -> tuple[Any, Any]:
    return _fighter("quarterstaff", items=(STAFF,)), _creature(SHADOW, hp=40)


# ---------------------------------------------------------------------------
# The save is determined where and when it is made
# ---------------------------------------------------------------------------


def test_a_shadow_that_moved_into_shade_saves_without_the_stale_finding() -> None:
    """The reviewer's case: it entered the fight in sunlight (A1) and has
    since moved into shade (B1). Its save follows the GameMaster's call for
    where it stands now, and that call replaces the encounter's finding."""
    fighter, shadow = _pair()
    document = _fight(fighter, shadow, _finding(shadow, True))
    dice = _Dice()
    result = _turn(
        fighter,
        shadow,
        document,
        _Gm([_topple(shadow, _call(shadow, "none", SHADE))]),
        dice,
    )
    (record,) = result.proposals
    assert _save(record)["disadvantage_sources"] == []
    assert dice.calls.count("2d20kl1") == 0 and "1d2" not in dice.calls
    found = {
        "subject": _ref(shadow),
        "in_sunlight": False,
        "decided": "gamemaster",
        "basis": SHADE,
    }
    assert [f.model_dump(mode="json") for f in record.sunlight] == [found]
    assert json.loads(record.modifiers_json)["sunlight"] == [found]
    # The basis is backend only.
    assert SHADE not in "".join(v.model_dump_json() for v in result.writer_views)


def test_an_unchanged_exposure_reuses_the_finding_coin_included() -> None:
    fighter, shadow = _pair()
    document = _fight(fighter, shadow, _finding(shadow, True, "coin"))
    dice = _Dice(coin=2)  # a second coin would say shade
    result = _turn(
        fighter,
        shadow,
        document,
        _Gm(
            [
                _topple(
                    shadow,
                    _call(shadow, "established", "where it was", same_as=_ref(shadow)),
                )
            ]
        ),
        dice,
    )
    (record,) = result.proposals
    assert _save(record)["disadvantage_sources"] == [WEAKNESS]
    assert "1d2" not in dice.calls and "2d20kl1" in dice.calls
    (found,) = record.sunlight
    assert (found.in_sunlight, found.decided, found.basis) == (True, "coin", NOON)


@pytest.mark.parametrize(
    ("exposure", "coin", "lit"),
    [("sunlight", 2, True), ("none", 1, False), ("ambiguous", 1, True)],
)
def test_a_save_outside_any_tracked_fight_is_determined_for_itself(
    exposure: str, coin: int, lit: bool
) -> None:
    fighter, shadow = _pair()
    dice = _Dice(coin)
    gm = _Gm([_topple(shadow, _call(shadow, exposure))])
    result = _turn(fighter, shadow, _no_fight(fighter), gm, dice)
    (record,) = result.proposals
    assert _save(record)["disadvantage_sources"] == ([WEAKNESS] if lit else [])
    # One hidden coin for an ambiguous call, before the roll's own dice.
    assert dice.calls.count("1d2") == (exposure == "ambiguous")
    assert dice.calls[0] == ("1d2" if exposure == "ambiguous" else "1d20")
    (found,) = record.sunlight
    assert found.decided == ("coin" if exposure == "ambiguous" else "gamemaster")
    assert len(gm.requests) == 1  # nothing to clarify


def test_nothing_recorded_outside_a_fight_can_be_named_established() -> None:
    fighter, shadow = _pair()
    stale = _call(shadow, "established", same_as=_ref(shadow))
    service = _service(shadow, _no_fight(fighter))
    with pytest.raises(AdjudicationRefusal) as refused:
        service.prepare_turn(_STORY_ID, fighter, [_topple(shadow, stale)])
    assert refused.value.kind is RefusalKind.INVALID_SELECTION


def test_the_pure_layer_refuses_a_call_less_or_misdirected_roll_before_any_die() -> (
    None
):
    fighter, shadow = _pair()
    service = _service(shadow, _no_fight(fighter))
    for proposal in (
        _topple(shadow),  # the Shadow saves and no call says where it stands
        _topple(shadow, _call(shadow, "none"), _call(shadow, "sunlight")),  # twice
        _topple(shadow, _call(fighter, "none")),  # not a creature that rolls here
    ):
        with pytest.raises(AdjudicationRefusal) as refused:
            service.prepare_turn(_STORY_ID, fighter, [proposal])
        assert refused.value.kind is RefusalKind.INVALID_SELECTION


def test_a_creature_sunlight_does_not_bear_on_needs_no_call() -> None:
    fighter, wolf = _fighter("quarterstaff", items=(STAFF,)), _creature(hp=40)
    gm, dice = _Gm([_topple(wolf)]), _Dice()
    result = _turn(fighter, wolf, _no_fight(fighter), gm, dice)
    assert len(gm.requests) == 1 and "1d2" not in dice.calls
    assert result.proposals[0].sunlight == ()


# ---------------------------------------------------------------------------
# An omitted call is repaired once; a technical failure is not ambiguity
# ---------------------------------------------------------------------------


def test_an_omitted_call_is_obtained_by_one_clarification() -> None:
    fighter, shadow = _pair()
    document = _fight(fighter, shadow, _finding(shadow, True))
    gm = _Gm([_topple(shadow)], _answer(_call(shadow, "none", SHADE) | {"request": 0}))
    dice = _Dice()
    result = _turn(fighter, shadow, document, gm, dice)
    (record,) = result.proposals
    # Asked once, about the Shadow's roll; not the stale finding, and no coin.
    ((asked,),) = gm.asked
    assert asked["subject"] == _ref(shadow) and asked["operation"] == "weapon_attack"
    assert asked["request"] == 0
    assert _save(record)["disadvantage_sources"] == [] and "1d2" not in dice.calls
    assert record.sunlight[0].basis == SHADE
    # Its usage is settled with the pass.
    assert result.input_token_count == 200


def test_a_valid_ambiguous_answer_is_one_hidden_coin() -> None:
    fighter, shadow = _pair()
    gm = _Gm([_topple(shadow)], _answer(_call(shadow, "ambiguous") | {"request": 0}))
    dice = _Dice(coin=1)
    result = _turn(fighter, shadow, _no_fight(fighter), gm, dice)
    assert dice.calls.count("1d2") == 1 and len(gm.requests) == 2
    assert result.proposals[0].sunlight[0].decided == "coin"


@pytest.mark.parametrize(
    "answer",
    [
        [],  # no tool block
        [ProviderTextPart(text="it is hard to say")],
        [ProviderToolCallPart(tool_name="determine_sunlight", tool_input={})],
        [
            ProviderToolCallPart(
                tool_name="determine_sunlight", tool_input={"sunlight": "noon"}
            )
        ],
        _answer({"subjects": "everyone", "exposure": "bright"}),  # ill-formed
        _answer(),  # well-formed, and leaves the Shadow out
        RuntimeError("provider down"),
    ],
    ids=["nothing", "prose", "no-list", "not-a-list", "ill-formed", "left-out", "down"],
)
def test_a_failed_clarification_fails_the_pass_and_flips_no_coin(answer: Any) -> None:
    fighter, shadow = _pair()
    gm, dice = _Gm([_topple(shadow)], answer), _Dice()
    with pytest.raises(AdjudicationPassError):
        _turn(fighter, shadow, _no_fight(fighter), gm, dice)
    # Asked once, never a loop; no die of any kind was drawn.
    assert len(gm.requests) == 2 and dice.calls == []


def test_a_refused_clarification_is_the_provider_refusal() -> None:
    fighter, shadow = _pair()
    refusal = ProviderRefusalError.__new__(ProviderRefusalError)
    with pytest.raises(ProviderRefusalError):
        _turn(
            fighter,
            shadow,
            _no_fight(fighter),
            _Gm([_topple(shadow)], refusal),
            _Dice(),
        )


def _contests(
    document: TurnCoordination,
    *answers: dict[str, Any],
    calls: Any = ((), ()),
    standing: bool = True,
) -> tuple[_Gm, _Dice, Any]:
    """One Shadow contests the wizard twice in a Turn (each contest's own
    *calls*, none by default), and the clarification answers *answers*. A
    tracked fight records the Shadow's entry finding unless not *standing*."""
    from tests.pipeline.rpg import test_contests as tc

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    it = _ref(shadow)
    filled = [
        {**a, "subjects": [it], **({"same_as": it} if "same_as" in a else {})}
        for a in answers
    ]
    contest = tc._contest(wizard, shadow)  # noqa: SLF001
    proposals = [
        contest.model_copy(
            update={
                "sunlight": RollProposal.model_validate(
                    _BARE
                    | {
                        "sunlight": [
                            {
                                **c,
                                "subjects": [it],
                                **({"same_as": it} if "same_as" in c else {}),
                            }
                            for c in given
                        ]
                    }
                ).sunlight
            }
        )
        for given in calls
    ]
    if document.encounter is not None:
        document, _ = coordination.start_encounter(
            TurnCoordination(),
            (
                InitiativeEntry(subject=_reference(wizard), total=15),
                InitiativeEntry(subject=_reference(shadow), total=9),
            ),
            encounter_id=uuid4(),
            sunlight=(_finding(shadow, True),) if standing else (),
        )
    gm, dice = _Gm(proposals, _answer(*filled)), _Dice(coin=2)
    service = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
    )

    def run() -> Any:
        return service.adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            dice,  # type: ignore[arg-type]
            provider=gm,  # type: ignore[arg-type]
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
            sequences=True,
        )

    return gm, dice, run


def _said(request: int, exposure: str, basis: str = NOON) -> dict[str, Any]:
    """An answer for the Shadow's roll in operation *request*."""
    answer = {"request": request, "exposure": exposure, "basis": basis}
    return answer | ({"same_as": None} if exposure == "established" else {})


#: A tracked fight (``_contests`` enters the pair, the Shadow in sunlight).
_TRACKED = TurnCoordination.model_validate(
    {
        "encounter": coordination.start_encounter(
            TurnCoordination(),
            (
                InitiativeEntry(
                    subject=SubjectReference(kind="creature", subject_id=uuid4()),
                    total=1,
                ),
            ),
            encounter_id=uuid4(),
        )[0].encounter
    }
)


def test_each_of_a_creatures_rolls_takes_the_answer_given_for_that_roll() -> None:
    """PR #237 review: one Shadow contests twice in a Turn with both calls
    left out. One clarification asks about each roll under its own request,
    and each answer settles the roll it names, whatever order they come in."""
    lit, shaded = _said(0, "sunlight"), _said(1, "none", SHADE)
    for answers in ((lit, shaded), (shaded, lit)):
        gm, dice, run = _contests(TurnCoordination(), *answers)
        result = run()
        # It stood in the sun for the first check and in shade for the second.
        assert dice.calls == ["1d20", "2d20kl1", "1d20", "1d20"]
        assert [r.sunlight[0].basis for r in result.proposals] == [NOON, SHADE]
        # One clarification: each roll asked under its own request.
        (asked,) = gm.asked
        assert [(a["request"], a["operation"]) for a in asked] == [
            (0, "contest"),
            (1, "contest"),
        ]
        assert len(gm.requests) == 2 and result.input_token_count == 200


def test_an_ambiguous_roll_then_an_established_one_share_a_single_coin() -> None:
    """In a tracked fight the second roll may name what the first settles:
    one hidden coin, reused, and not the finding of the Shadow's entry."""
    gm, dice, run = _contests(
        _TRACKED, _said(0, "ambiguous", "dusk"), _said(1, "established")
    )
    result = run()
    # The coin says shade (the entry finding said sunlight): no Disadvantage.
    assert dice.calls == ["1d2", "1d20", "1d20", "1d20", "1d20"]
    for record in result.proposals:
        (found,) = record.sunlight
        assert (found.in_sunlight, found.decided, found.basis) == (
            False,
            "coin",
            "dusk",
        )
    # The coin and the bases reach no Writer view.
    assert "dusk" not in "".join(v.model_dump_json() for v in result.writer_views)


def test_a_call_the_proposal_made_is_kept_and_only_the_other_roll_is_asked() -> None:
    gm, dice, run = _contests(
        TurnCoordination(),
        _said(1, "none", SHADE),
        calls=([{"exposure": "sunlight", "basis": NOON}], ()),
    )
    result = run()
    ((asked,),) = gm.asked
    assert asked["request"] == 1
    assert dice.calls == ["1d20", "2d20kl1", "1d20", "1d20"]
    assert [r.sunlight[0].basis for r in result.proposals] == [NOON, SHADE]


#: The second contest's own call: nothing changed since the first.
_SAME = {"exposure": "established", "basis": SHADE, "same_as": None}


def test_a_supplied_established_call_stands_on_what_the_asked_roll_settles() -> None:
    """A tracked fight that records nothing for the Shadow: its first contest
    left the call out, its second said ``established``. The first is certain
    to settle a finding, so only it is asked and the second reuses it."""
    gm, dice, run = _contests(
        _TRACKED, _said(0, "ambiguous", "dusk"), calls=((), [_SAME]), standing=False
    )
    result = run()
    ((asked,),) = gm.asked
    assert asked["request"] == 0 and len(gm.requests) == 2
    # One coin (shade), reused by the roll that named it.
    assert dice.calls == ["1d2", "1d20", "1d20", "1d20", "1d20"]
    for record in result.proposals:
        (found,) = record.sunlight
        assert (found.in_sunlight, found.decided, found.basis) == (
            False,
            "coin",
            "dusk",
        )


def test_a_reply_cannot_replace_a_supplied_established_call() -> None:
    gm, dice, run = _contests(
        _TRACKED,
        _said(0, "sunlight"),
        _said(1, "none", SHADE),
        calls=((), [_SAME]),
        standing=False,
    )
    with pytest.raises(AdjudicationPassError, match="request 1, which was not asked"):
        run()
    assert len(gm.requests) == 2 and dice.calls == []


def test_an_established_call_with_no_certain_finding_is_asked_with_the_rest() -> None:
    """Outside a tracked fight the first contest records nothing, so the
    second's ``established`` names nothing: one clarification asks both."""
    gm, dice, run = _contests(
        TurnCoordination(),
        _said(0, "sunlight"),
        _said(1, "none", SHADE),
        calls=((), [_SAME]),
    )
    result = run()
    (asked,) = gm.asked
    assert [a["request"] for a in asked] == [0, 1] and len(gm.requests) == 2
    assert dice.calls == ["1d20", "2d20kl1", "1d20", "1d20"]
    assert [r.sunlight[0].basis for r in result.proposals] == [NOON, SHADE]


def test_a_supplied_established_call_stands_on_the_entry_asked_about() -> None:
    """``start_encounter`` left the Shadow's call out; its contest in the
    same Turn said ``established``. Only the entry is asked."""
    from tests.pipeline.rpg import test_contests as tc
    from tests.pipeline.rpg.test_encounters import _start

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    it = _ref(shadow)
    contest = tc._contest(wizard, shadow).model_copy(  # noqa: SLF001
        update={
            "sunlight": RollProposal.model_validate(
                _BARE | {"sunlight": [_call(shadow, "established", SHADE, same_as=it)]}
            ).sunlight
        }
    )
    gm = _Gm(
        [_start([wizard, shadow]), contest],
        _answer(_call(shadow, "ambiguous", request=0)),
    )
    dice = _Dice(coin=1)
    result = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            _STORY_ID, 1, TurnCoordination()
        ),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        dice,  # type: ignore[arg-type]
        provider=gm,  # type: ignore[arg-type]
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    ((asked,),) = gm.asked
    assert (asked["request"], asked["operation"]) == (0, "start_encounter")
    assert len(gm.requests) == 2
    assert dice.calls == ["1d2", "1d20", "2d20kl1", "1d20", "2d20kl1"]
    (found,) = result.proposals[1].sunlight
    assert (found.in_sunlight, found.decided) == (True, "coin")


@pytest.mark.parametrize(
    "answers",
    [
        # Which creature, but not which of its rolls.
        ({"exposure": "sunlight", "basis": NOON}, _said(1, "none")),
        ({"request": True, "exposure": "sunlight", "basis": NOON}, _said(1, "none")),
        # A roll that was not asked about.
        (_said(0, "sunlight"), _said(1, "none"), _said(2, "none")),
        # Two answers for one roll: neither is chosen over the other.
        (_said(0, "sunlight"), _said(0, "none"), _said(1, "none")),
        # One answer does not settle both rolls.
        (_said(0, "sunlight"),),
        (_said(1, "sunlight"),),
        # Outside a tracked fight the first roll records nothing to name.
        (_said(0, "ambiguous"), _said(1, "established")),
    ],
    ids=[
        "no-request",
        "bool",
        "foreign",
        "twice",
        "second-left",
        "first-left",
        "stale",
    ],
)
def test_an_answer_that_does_not_match_its_request_fails_before_any_die(
    answers: tuple[dict[str, Any], ...],
) -> None:
    gm, dice, run = _contests(TurnCoordination(), *answers)
    with pytest.raises(AdjudicationPassError):
        run()
    assert len(gm.requests) == 2 and dice.calls == []


def test_an_entry_and_a_later_roll_left_out_are_asked_as_two_requests() -> None:
    """The sibling: ``start_encounter`` and the entrant's contest in one
    Turn, neither with a call. The entry's coin is the check's finding."""
    from tests.pipeline.rpg import test_contests as tc
    from tests.pipeline.rpg.test_encounters import _start

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    it = _ref(shadow)
    gm = _Gm(
        [_start([wizard, shadow]), tc._contest(wizard, shadow)],  # noqa: SLF001
        _answer(
            _call(shadow, "established", "as it entered", same_as=it, request=1),
            _call(shadow, "ambiguous", request=0),
        ),
    )
    dice = _Dice(coin=1)
    result = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            _STORY_ID, 1, TurnCoordination()
        ),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        dice,  # type: ignore[arg-type]
        provider=gm,  # type: ignore[arg-type]
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    (asked,) = gm.asked
    assert [(a["request"], a["operation"]) for a in asked] == [
        (0, "start_encounter"),
        (1, "contest"),
    ]
    assert dice.calls == ["1d2", "1d20", "2d20kl1", "1d20", "2d20kl1"]
    (found,) = result.proposals[1].sunlight
    assert (found.in_sunlight, found.decided) == (True, "coin")


@pytest.mark.parametrize(
    ("answers", "dice", "passes"),
    [
        # One call for both: one position, one coin.
        ([((0, 1), "ambiguous")], ["1d2", "1d20", "2d20kl1"], True),
        # A call each: lit and shaded do not share a roll.
        ([((1,), "none"), ((0,), "sunlight")], ["1d20", "2d20kl1", "1d20"], True),
        # One of the two left out, or answered twice.
        ([((0,), "sunlight")], [], False),
        ([((0, 1), "sunlight"), ((1,), "none")], [], False),
    ],
    ids=["shared", "apart", "left-out", "twice"],
)
def test_two_creatures_of_one_operation_are_answered_under_its_request(
    answers: list[tuple[tuple[int, ...], str]], dice: list[str], passes: bool
) -> None:
    """The other sibling: two Shadows enter in one ``start_encounter``."""
    from tests.pipeline.rpg import test_contests as tc
    from tests.pipeline.rpg.test_encounters import _start

    wizard = tc._wizard()  # noqa: SLF001
    shadows = [tc._creature(SHADOW), tc._creature(SHADOW)]  # noqa: SLF001
    by_id = {str(c.subject_id): c for c in shadows}
    gm = _Gm(
        [_start([wizard, *shadows])],
        _answer(
            *(
                {
                    "request": 0,
                    "subjects": [_ref(shadows[i]) for i in who],
                    "exposure": exposure,
                    "basis": NOON,
                }
                for who, exposure in answers
            )
        ),
    )
    rolled = _Dice(coin=1)

    def run() -> Any:
        return RpgAdjudicationPassService(
            adapter=tc.D20RulesSystemAdapter(),
            subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
            coordination_loader=lambda _story: StoredCoordination(
                _STORY_ID, 1, TurnCoordination()
            ),
        ).adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            rolled,  # type: ignore[arg-type]
            provider=gm,  # type: ignore[arg-type]
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
            sequences=True,
        )

    if passes:
        run()
    else:
        with pytest.raises(AdjudicationPassError):
            run()
    assert rolled.calls == dice
    (asked,) = gm.asked
    assert [a["request"] for a in asked] == [0, 0]


@pytest.mark.parametrize(
    ("later", "dice"),
    [
        # Nothing changed since it entered: the entry's coin is reused.
        ("established", ["1d2", "1d20", "2d20kl1", "1d20", "2d20kl1"]),
        # It ducked into shade as the fight began: determined afresh.
        ("none", ["1d2", "1d20", "2d20kl1", "1d20", "1d20"]),
    ],
)
def test_a_roll_in_the_turn_its_creature_enters_the_fight(
    later: str, dice: list[str]
) -> None:
    """``start_encounter`` and the Shadow's contest in one Turn: the check
    carries its own call, which may name the finding the entry settles."""
    from tests.pipeline.rpg import test_contests as tc
    from tests.pipeline.rpg.test_encounters import _start

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    start = _start([wizard, shadow]).model_dump(mode="json", exclude_none=True)
    start["encounter"]["sunlight"] = [_call(shadow, "ambiguous")]
    call = _call(shadow, later, SHADE)
    if later == "established":
        call["same_as"] = _ref(shadow)
    contest = tc._contest(wizard, shadow).model_copy(  # noqa: SLF001
        update={
            "sunlight": RollProposal.model_validate(
                _BARE | {"sunlight": [call]}
            ).sunlight
        }
    )
    rolled = _Dice(coin=1)
    result = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            _STORY_ID, 1, TurnCoordination()
        ),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        rolled,  # type: ignore[arg-type]
        provider=_Gm([RollProposal.model_validate(start), contest]),  # type: ignore[arg-type]
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    assert rolled.calls == dice
    (found,) = result.proposals[1].sunlight
    assert (found.in_sunlight, found.decided) == (
        (True, "coin") if later == "established" else (False, "gamemaster")
    )


@pytest.mark.parametrize(
    ("exposure", "die"), [("sunlight", "2d20kl1"), ("none", "1d20")]
)
def test_a_save_effects_target_is_determined_for_that_save(
    exposure: str, die: str
) -> None:
    """The other save path (``creature_save_effect``): a dragon's breath on
    a Shadow, outside any tracked fight."""
    from tests.pipeline.rpg.test_creature_attacks import _medium_wizard
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    dragon, shadow, wizard = _wyrmling(), _creature(SHADOW, hp=40), _medium_wizard()
    breath = _breath(dragon, shadow).model_copy(
        update={
            "sunlight": RollProposal.model_validate(
                _BARE | {"sunlight": [_call(shadow, exposure)]}
            ).sunlight
        }
    )
    dice = _Dice()
    by_id = {str(c.subject_id): c for c in (dragon, shadow)}
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(dragon),
        aura_loader=lambda _story: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        dice,  # type: ignore[arg-type]
        provider=_Gm([breath]),  # type: ignore[arg-type]
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    assert [c for c in dice.calls if "d20" in c] == [die]
