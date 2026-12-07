"""CRD Issue 15d, Owner ruling of 2026-12-06: sunlight at combat entry.

Eight stat blocks give their creature Disadvantage on its own rolls "while in
sunlight", and the Initiative roll is one. At Initiative and at a round-start
join the GameMaster determines each such combatant's exposure for where and
when it enters (``encounter.sunlight``); code applies the typed consequence
by the ordinary Advantage/Disadvantage rules, flips one fair, hidden coin
when the determination is ``ambiguous``, and logs the finding so the same
circumstances are adjudicated the same way.

All eight carry the typed fact in the selected release: five since C11, and
the Shadow, Vampire Spawn and Vampire since the recorded C12 successor, which
these tests read (``real_index``). A call the proposal leaves out is covered
in ``test_sunlight_determination.py``.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import DiceResult, RollProposal, SunlightCall
from afterworlds.pipeline.rpg import encounters, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import RollRequest
from afterworlds.pipeline.rpg.service import load_adjudication_prompt
from afterworlds.services.dnd5e_state import coordination
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _ref,
    _refused,
    _resolve,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

KOBOLD = "monsters.kobold.kobold_warrior"
#: Typed since C11: Sunlight Sensitivity, Disadvantage on the creature's
#: ability checks and attack rolls.
SENSITIVE = {
    "monsters.drider.drider": "Sunlight Sensitivity",
    KOBOLD: "Sunlight Sensitivity",
    "monsters.specter.specter": "Sunlight Sensitivity",
    "monsters.wight.wight": "Sunlight Sensitivity",
    "monsters.wraith.wraith": "Sunlight Sensitivity",
}
#: Typed by the recorded C12: the Shadow on D20 Tests, the vampires on attack
#: rolls and ability checks.
UNTYPED = {
    "monsters.shadow.shadow": "Sunlight Weakness",
    "monsters.vampires.vampire_spawn": "Sunlight",
    "monsters.vampires.vampire": "Sunlight",
}
TYPED = EIGHT = {**SENSITIVE, **UNTYPED}
BASIS = "the ruined chapel's roof is gone and it is noon"


def _call(
    subjects: list[Any], exposure: str, basis: str = BASIS, same_as: Any = None
) -> dict[str, Any]:
    return {
        "subjects": [_ref(s) for s in subjects],
        "exposure": exposure,
        "basis": basis,
        "same_as": _ref(same_as) if same_as is not None else None,
    }


def _lit(proposal: RollProposal, *calls: dict[str, Any]) -> RollProposal:
    assert proposal.encounter is not None
    selection = proposal.encounter.model_dump(mode="json")
    return proposal.model_copy(
        update={
            "encounter": type(proposal.encounter).model_validate(
                {**selection, "sunlight": list(calls)}
            )
        }
    )


def _enter(
    operation: str, creature: Any, wizard: Any, *calls: dict[str, Any]
) -> tuple[RollProposal, TurnCoordination | None]:
    """A start with *creature* alone, or its join into the wizard's fight."""
    if operation == "start_encounter":
        return _lit(_start([creature]), *calls), None
    return _lit(_join([creature], [wizard, creature]), *calls), _fight((wizard, 30))


def _run(
    proposal: RollProposal,
    wizard: Any,
    dice: Any,
    document: TurnCoordination | None,
    *creatures: Any,
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal, wizard, None, dice, False, _subjects(*creatures), document
    )


def _provenance(record: Any) -> dict[str, Any]:
    return dict(json.loads(record.modifiers_json))


# ---------------------------------------------------------------------------
# The eight typed stat blocks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", sorted(TYPED))
@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
@pytest.mark.parametrize(
    ("exposure", "faces", "drawn", "lit", "decided"),
    [
        ("sunlight", (9,), ["2d20kl1"], True, "gamemaster"),
        ("none", (9,), ["1d20"], False, "gamemaster"),
        ("ambiguous", (1, 9), ["1d2", "2d20kl1"], True, "coin"),
        ("ambiguous", (2, 9), ["1d2", "1d20"], False, "coin"),
    ],
)
def test_a_typed_sensitivity_follows_the_determination_at_both_entry_points(
    template: str,
    operation: str,
    exposure: str,
    faces: tuple[int, ...],
    drawn: list[str],
    lit: bool,
    decided: str,
) -> None:
    wizard, creature = _attacker(), _creature(template)
    proposal, document = _enter(
        operation, creature, wizard, _call([creature], exposure)
    )
    dice = _dice(*faces)
    record = _run(proposal, wizard, dice, document, creature)

    # The coin, when there is one, is flipped before the Initiative die.
    assert dice.calls == drawn
    provenance = _provenance(record)
    (roll,) = provenance["rolls"]
    source = f"{template}/{TYPED[template]}"
    assert roll["disadvantage_sources"] == ([source] if lit else [])
    assert roll["expression"] == drawn[-1] == record.expression
    # The record's dice are the Initiative dice; the coin is provenance.
    assert len(record.raw_rolls) == (2 if lit else 1)
    finding = {
        "subject": _ref(creature),
        "in_sunlight": lit,
        "decided": decided,
        "basis": BASIS,
    }
    assert provenance["sunlight"] == [finding]
    assert provenance["coins"] == (
        [{"call": 0, "raw_rolls": [faces[0]], "in_sunlight": lit}]
        if decided == "coin"
        else []
    )
    event = record.encounter_event
    assert event is not None
    assert [f.model_dump(mode="json") for f in event.sunlight] == [finding]


@pytest.mark.parametrize("template", sorted(EIGHT))
@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_an_undetermined_exposure_refuses_before_any_die(
    template: str, operation: str
) -> None:
    """Unresolved exposure is never rolled past: the GameMaster is told the
    combatant needs a call."""
    wizard, creature = _attacker(), _creature(template)
    proposal = (
        _start([creature])
        if operation == "start_encounter"
        else _join([creature], [wizard, creature])
    )
    detail = _refused(RefusalKind.INVALID_SELECTION, wizard, proposal, creature)
    assert "encounter.sunlight states whether it is in sunlight" in detail


def test_a_creature_sunlight_does_not_bear_on_needs_no_call_and_gets_no_coin() -> None:
    wizard, wolf = _attacker(), _creature("animals.wolf")
    dice = _dice(9)
    record = _resolve(
        wizard, _lit(_start([wolf]), _call([wolf], "ambiguous")), dice, wolf
    )
    assert dice.calls == ["1d20"]
    assert _provenance(record)["sunlight"] == []
    assert record.encounter_event.sunlight == ()


@pytest.mark.parametrize(
    "calls",
    [
        "a bystander",
        "one combatant twice",
    ],
)
def test_an_ill_formed_sunlight_call_refuses(calls: str) -> None:
    wizard, kobold, other = _attacker(), _creature(KOBOLD), _creature(KOBOLD)
    made = (
        [_call([other], "none")]
        if calls == "a bystander"
        else [_call([kobold], "none"), _call([kobold], "sunlight")]
    )
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        wizard,
        _lit(_start([kobold]), *made),
        kobold,
        other,
    )
    assert "encounter.sunlight names a combatant, in one call" in detail


# ---------------------------------------------------------------------------
# Surprise, and identical creatures
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
@pytest.mark.parametrize("exposure", ["sunlight", "none"])
def test_sunlight_and_surprise_are_one_disadvantage(
    operation: str, exposure: str
) -> None:
    """Disadvantage from two sources is still two dice, lowest kept; both
    sources are recorded."""
    wizard, kobold = _attacker(), _creature(KOBOLD)
    if operation == "start_encounter":
        proposal, document = _start([kobold], surprised=[kobold]), None
    else:
        proposal = _join([kobold], [wizard, kobold], unaware=[kobold])
        document = _fight((wizard, 30))
    dice = _dice(9)
    record = _run(
        _lit(proposal, _call([kobold], exposure)), wizard, dice, document, kobold
    )
    assert dice.calls == ["2d20kl1"]
    (roll,) = _provenance(record)["rolls"]
    assert roll["surprised"] is True
    assert roll["disadvantage_sources"] == [
        "surprise/surprised",
        *([f"{KOBOLD}/Sunlight Sensitivity"] if exposure == "sunlight" else []),
    ]


def test_one_call_is_one_coin_and_identical_creatures_still_share_a_roll() -> None:
    wizard, first, second = _attacker(), _creature(KOBOLD), _creature(KOBOLD)
    dice = _dice(1, 9)
    record = _resolve(
        wizard,
        _lit(_start([first, second]), _call([first, second], "ambiguous")),
        dice,
        first,
        second,
    )
    assert dice.calls == ["1d2", "2d20kl1"]
    provenance = _provenance(record)
    assert len(provenance["rolls"]) == 1 and len(provenance["coins"]) == 1
    assert [f["in_sunlight"] for f in provenance["sunlight"]] == [True, True]


def test_different_positions_are_separate_coins_and_separate_rolls() -> None:
    wizard, first, second = _attacker(), _creature(KOBOLD), _creature(KOBOLD)
    dice = _dice(1, 2, 9, 9)
    record = _resolve(
        wizard,
        _lit(
            _start([first, second]),
            _call([first], "ambiguous", "at the cave mouth at dusk"),
            _call([second], "ambiguous", "under the broken skylight"),
        ),
        dice,
        first,
        second,
    )
    # Both coins before either Initiative die.
    assert dice.calls == ["1d2", "1d2", "2d20kl1", "1d20"]
    assert [f["in_sunlight"] for f in _provenance(record)["sunlight"]] == [True, False]


def test_a_lit_and_a_sheltered_kobold_do_not_share_a_roll() -> None:
    wizard, first, second = _attacker(), _creature(KOBOLD), _creature(KOBOLD)
    dice = _dice(9, 9)
    _resolve(
        wizard,
        _lit(
            _start([first, second]),
            _call([first], "sunlight"),
            _call([second], "none", "inside the torchlit cellar"),
        ),
        dice,
        first,
        second,
    )
    assert dice.calls == ["2d20kl1", "1d20"]


# ---------------------------------------------------------------------------
# The finding is kept, reused for the same circumstances, and reassessed
# ---------------------------------------------------------------------------


def _fight_with_coin() -> tuple[Any, Any, TurnCoordination, list[Any]]:
    """A fight a Kobold started in ambiguous light, the coin saying sunlight:
    the wizard, the Kobold, the tracked document and its logged events."""
    wizard, kobold = _attacker(), _creature(KOBOLD)
    started = _resolve(
        wizard,
        _lit(_start([wizard, kobold]), _call([kobold], "ambiguous")),
        _dice(1, 9, 9),  # the coin first; a direct call rolls the wizard's die too
        kobold,
    )
    document, edge = encounters.apply(TurnCoordination(), started.encounter_event)
    return wizard, kobold, document, [("turn-1", edge)]


def _arrive(
    document: TurnCoordination, arriving: Any, *calls: dict[str, Any]
) -> RollProposal:
    """*arriving* joining *document*'s fight: the tie order keeps everyone
    standing in their Initiative order and puts the arrival last."""
    assert document.encounter is not None
    standing = [
        {"kind": e.subject.kind, "subject_id": str(e.subject.subject_id)}
        for e in document.encounter.order
    ]
    return RollProposal.model_validate(
        {
            "check_label": "Joins",
            "subsystem_tag": "encounter",
            "visibility": "shown",
            "operation": "join_encounter",
            "encounter": {
                "combatants": [_ref(arriving)],
                "tie_order": [*standing, _ref(arriving)],
                "sunlight": list(calls),
            },
        }
    )


def test_a_later_arrival_in_the_same_circumstances_reuses_the_coin() -> None:
    wizard, kobold, document, events = _fight_with_coin()
    assert document.encounter is not None
    (kept,) = document.encounter.sunlight
    assert (kept.in_sunlight, kept.decided, kept.basis) == (True, "coin", BASIS)

    second = _creature(KOBOLD)
    joining = _arrive(
        document,
        second,
        _call([second], "established", "beside the first kobold", same_as=kobold),
    )
    dice = _dice(9)
    record = _run(joining, wizard, dice, document, second)
    # No second coin: the recorded outcome and its basis stand.
    assert dice.calls == ["2d20kl1"]
    (found,) = record.encounter_event.sunlight
    assert (found.in_sunlight, found.decided, found.basis) == (True, "coin", BASIS)
    assert _provenance(record)["coins"] == []

    after, edge = encounters.apply(document, record.encounter_event)
    assert [f.subject.subject_id for f in after.encounter.sunlight] == [
        kobold.subject_id,
        second.subject_id,
    ]
    # The event log alone rebuilds both findings.
    assert coordination.replay([*events, ("turn-2", edge)]) == after
    # And the GameMaster is shown them.
    rendered = json.loads(
        scene.render(wizard, [kobold, second], after).split("\n", 1)[1]
    )
    assert rendered["encounter"]["sunlight"] == [
        f.model_dump(mode="json") for f in after.encounter.sunlight
    ]


def test_changed_conditions_are_reassessed_and_replace_the_finding() -> None:
    """The same Kobold returns after the sun has set: a fresh call, not the
    old coin. The encounter keeps the latest finding for it."""
    wizard, kobold, document, _ = _fight_with_coin()
    left, _ = encounters.apply(document, encounters.leave_event(_leave(kobold)))
    returning = _arrive(
        left, kobold, _call([kobold], "none", "the sun has set since it fled")
    )
    dice = _dice(9)
    record = _run(returning, wizard, dice, left, kobold)
    assert dice.calls == ["1d20"]
    after, _ = encounters.apply(left, record.encounter_event)
    (kept,) = after.encounter.sunlight
    assert (kept.in_sunlight, kept.decided) == (False, "gamemaster")
    assert kept.basis == "the sun has set since it fled"


def _leave(subject: Any) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": "Flees",
            "subsystem_tag": "encounter",
            "visibility": "shown",
            "operation": "leave_encounter",
            "subject": _ref(subject),
        }
    )


def test_the_same_combatant_returning_unchanged_keeps_its_own_coin() -> None:
    wizard, kobold, document, _ = _fight_with_coin()
    left, _ = encounters.apply(document, encounters.leave_event(_leave(kobold)))
    returning = _arrive(
        left,
        kobold,
        _call([kobold], "established", "back where it stood", same_as=kobold),
    )
    dice = _dice(9)
    _run(returning, wizard, dice, left, kobold)
    assert dice.calls == ["2d20kl1"]


@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_an_established_exposure_needs_a_recorded_finding(operation: str) -> None:
    wizard, kobold, stranger = _attacker(), _creature(KOBOLD), _creature(KOBOLD)
    proposal, document = _enter(
        operation,
        kobold,
        wizard,
        _call([kobold], "established", "as before", same_as=stranger),
    )
    dice = _dice()
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(proposal, wizard, dice, document, kobold)
    assert dice.calls == []
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "records no sunlight finding" in caught.value.detail


def test_the_turns_preflight_refuses_an_unrecorded_finding_before_any_die() -> None:
    """The service checks an encounter operation against the tracked state
    before the Turn's first die (``provisional``): an ``established`` call
    with nothing recorded to reuse stops there."""
    wizard, kobold, document, _ = _fight_with_coin()
    second, stranger = _creature(KOBOLD), _creature(KOBOLD)
    known = _arrive(document, second, _call([second], "established", same_as=kobold))
    assert known.encounter is not None
    encounters.provisional(document, known.encounter, joining=True)

    unknown = _arrive(
        document, second, _call([second], "established", same_as=stranger)
    )
    assert unknown.encounter is not None
    with pytest.raises(coordination.EdgeRefused, match="records no sunlight finding"):
        encounters.provisional(document, unknown.encounter, joining=True)
    fresh = _lit(_start([kobold]), _call([kobold], "established", same_as=kobold))
    assert fresh.encounter is not None
    with pytest.raises(coordination.EdgeRefused, match="records no sunlight finding"):
        encounters.provisional(TurnCoordination(), fresh.encounter)


def test_an_entry_sunlight_does_not_bear_on_logs_what_it_always_did() -> None:
    wizard, wolf = _attacker(), _creature("animals.wolf")
    record = _resolve(wizard, _start([wolf]), _dice(9), wolf)
    _, edge = encounters.apply(TurnCoordination(), record.encounter_event)
    assert edge.payload is not None and set(edge.payload) == {"encounter_id", "order"}


# ---------------------------------------------------------------------------
# The coin is a hidden backend die; the basis reaches no die
# ---------------------------------------------------------------------------


class _Described:
    """A dice source that records each described request, like a sequence."""

    def __init__(self, *faces: int) -> None:
        self.faces = list(faces)
        self.requests: list[tuple[str, RollRequest]] = []

    def roll(self, expression: str) -> DiceResult:  # pragma: no cover
        raise AssertionError("every die is described")

    def roll_described(self, expression: str, request: RollRequest) -> DiceResult:
        self.requests.append((expression, request))
        face = self.faces.pop(0)
        raw = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=face)


def test_the_coin_is_hidden_and_never_the_sojourners_and_the_basis_is_on_no_die() -> (
    None
):
    wizard, kobold = _attacker(), _creature(KOBOLD)
    dice = _Described(1, 9, 9)
    # The Kobold is in plain view, and listed before the character.
    _resolve(
        wizard,
        _lit(_start([kobold, wizard]), _call([kobold], "ambiguous")),
        dice,  # type: ignore[arg-type]
        kobold,
    )
    (coin, flipped), (expression, initiative), _ = dice.requests
    assert coin == "1d2"
    assert flipped.purpose is RollPurpose.DETERMINATION and flipped.hidden
    assert flipped.roller == ("creature", str(kobold.subject_id))
    assert flipped.modifiers == () and flipped.dc is None
    # The Initiative die is the ordinary shown one, with Disadvantage.
    assert expression == "2d20kl1" and not initiative.hidden
    assert initiative.source_refs == ("play.combat/initiative_roll",)
    for _, request in dice.requests:
        assert BASIS not in repr(request)


# ---------------------------------------------------------------------------
# What the GameMaster is shown
# ---------------------------------------------------------------------------


def _schema_of(node: Any, name: str) -> Any:
    """The schema of the first property called *name* anywhere in *node*."""
    if isinstance(node, dict):
        if name in node.get("properties", {}):
            return node["properties"][name]
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            found = _schema_of(child, name)
            if found is not None:
                return found
    return None


def test_the_prompt_and_the_tool_schema_carry_the_sunlight_call() -> None:
    """The GameMaster pass reads its contract from the prompt file at run
    time and its proposal shape from the tool schema: both state the call,
    and the schema accepts exactly what the model validates."""
    prompt = load_adjudication_prompt()
    assert "**Sunlight at combat entry.**" in prompt
    assert "is not sunlight" in prompt and "`sunlight_stat_blocks`" in prompt
    encounter = _schema_of(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC, "encounter")
    offered = encounter["oneOf"][0]["properties"]["sunlight"]
    item = offered["items"]
    assert set(item["properties"]) == set(SunlightCall.model_fields)
    assert item["properties"]["exposure"]["enum"] == [
        "sunlight",
        "none",
        "ambiguous",
        "established",
    ]
    assert item["properties"]["basis"]["maxLength"] == 400


def test_the_scene_lists_the_eight_stat_blocks_that_need_a_call() -> None:
    wizard = _attacker()
    rendered = json.loads(scene.render(wizard, [], None).split("\n", 1)[1])
    assert rendered["sunlight_stat_blocks"] == sorted(EIGHT)
    assert all(
        encounters.sunlight_bearing(wizard.index, key) == (key in EIGHT)
        for key in rendered["stat_blocks"]
    )
