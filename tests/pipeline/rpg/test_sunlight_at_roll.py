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
    gm = _Gm([_topple(shadow)], _answer(_call(shadow, "none", SHADE)))
    dice = _Dice()
    result = _turn(fighter, shadow, document, gm, dice)
    (record,) = result.proposals
    # Asked once, about the Shadow's roll; not the stale finding, and no coin.
    ((asked,),) = gm.asked
    assert asked["subject"] == _ref(shadow) and asked["operation"] == "weapon_attack"
    assert _save(record)["disadvantage_sources"] == [] and "1d2" not in dice.calls
    assert record.sunlight[0].basis == SHADE
    # Its usage is settled with the pass.
    assert result.input_token_count == 200


def test_a_valid_ambiguous_answer_is_one_hidden_coin() -> None:
    fighter, shadow = _pair()
    gm = _Gm([_topple(shadow)], _answer(_call(shadow, "ambiguous")))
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
