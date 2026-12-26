"""#231 M1 (CRD Issue 15d): prompt v52, the GameMaster's contract for Burst
of Ingenuity's range on operations with several rollers (a contest, an
encounter's start or join) and for several creatures answering one roll.

The prompt and tool text are pinned, and the engine is driven with the
shapes they describe: per-roller range in the roll's top-level
``reaction_coverage``, a single ``auras_in_range`` naming refused as
ambiguous, an unstated range asked, and the field refused where no
operation reads it.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.models.rpg import ReactionCoverage, RollProposal
from afterworlds.pipeline.rpg import burst, caller
from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import load_adjudication_prompt
from tests.pipeline.rpg.test_burst_of_ingenuity import CLIMB, _sphinx
from tests.pipeline.rpg.test_creature_attacks import _ref
from tests.pipeline.rpg.test_encounters import _start
from tests.pipeline.rpg.test_prose_holds import _mob, _stating
from tests.pipeline.rpg.test_shared_damage import _fighter


def _flat(text: str) -> str:
    return " ".join(text.split())


def _roll_properties() -> dict[str, Any]:
    schema = PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC["input_schema"]
    props: dict[str, Any] = schema["properties"]["rolls"]["items"]["properties"]
    return props


# ---------------------------------------------------------------------------
# The prompt and the tool
# ---------------------------------------------------------------------------


def test_prompt_v52_names_every_operation_with_several_rollers() -> None:
    prompt = _flat(load_adjudication_prompt())
    assert "*Version: v52 (CRD Issue 15d, #231 M1 Reaction resolution" in prompt
    for text in (
        "a `contest` (its two participants), and a `start_encounter` or"
        " `join_encounter` (each combatant rolling Initiative in it",
        "for the other three, the roll's top-level `reaction_coverage`",
        "on these operations it is never in `auras_in_range`, which you still" " give",
        "the engine applies an answer to the whole group's roll",
        "- `reaction_coverage` — for `contest`, `start_encounter` and"
        " `join_encounter` only",
    ):
        assert text in prompt, text
    # The save effect's field paragraph no longer sends a several-target
    # holder to auras_in_range (the v51 inconsistency).
    assert (
        "a `check_save_reaction` creature within 30 feet of any target, or a"
        " `damage_cover` creature covering one, goes in `auras_in_range`"
    ) not in prompt
    assert "in `reaction_coverage` (`{holder, rollers}`" in prompt


def test_prompt_v52_states_several_answers_on_one_roll() -> None:
    prompt = _flat(load_adjudication_prompt())
    for text in (
        "`auras_in_range` or `reaction_coverage`",
        "Several creatures can answer one roll",
        "Each is asked on its own, one question per ask",
        "each take adds its own amount (two Bursts add 4)",
        "The question's `total` already includes every Reaction taken on that"
        " roll before it",
        "Another controller's answer is never yours to give or to assume.",
        "Burst answers a contest participant's check and an Initiative roll",
    ):
        assert text in prompt, text


def test_the_tool_offers_a_top_level_reaction_coverage() -> None:
    props = _roll_properties()
    field = props["reaction_coverage"]
    assert field["oneOf"] == caller._REACTION_COVERAGE["oneOf"]  # noqa: SLF001
    flat = _flat(field["description"])
    for text in (
        "contest, start_encounter and join_encounter only",
        "its own roll is never listed",
        "never in auras_in_range, which is still given",
        "never uses or declines",
    ):
        assert text in flat, text
    aura = _flat(props["auras_in_range"]["description"])
    assert "goes in reaction_coverage instead" in aura, aura
    # Optional: historic proposals without it stay valid.
    assert "reaction_coverage" not in json.dumps(
        PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC["input_schema"]["properties"]["rolls"][
            "items"
        ].get("required", [])
    )


# ---------------------------------------------------------------------------
# The engine answers the shapes the contract describes
# ---------------------------------------------------------------------------


def _contest(fighter: Any, wolf: Any, **extra: Any) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": "Grapple contest",
            "subsystem_tag": "contest",
            "visibility": "shown",
            "operation": "contest",
            "contest": {
                "initiator": {
                    "subject": _ref(fighter).model_dump(mode="json"),
                    "ability": "strength",
                },
                "resister": {
                    "subject": _ref(wolf).model_dump(mode="json"),
                    "ability": "dexterity",
                },
                "stakes": "the wolf breaks free",
            },
            **extra,
        }
    )


def _cover(holder: Any, *rollers: Any) -> dict[str, Any]:
    return {
        "holder": _ref(holder).model_dump(mode="json"),
        "rollers": [_ref(r).model_dump(mode="json") for r in rollers],
    }


def _refused(call: Any, kind: RefusalKind) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    return caught.value


def test_a_contest_reads_per_roller_range_and_refuses_one_naming() -> None:
    """The contract's contest shapes: in ``reaction_coverage`` the sphinx's
    range is exactly the wolf; named in ``auras_in_range`` for two rollers
    it is refused before any die; unstated, its range is asked."""
    fighter, wolf, sphinx = _fighter(), _mob("animals.wolf", hp=40), _sphinx()
    holders = [str(sphinx.subject_id)]
    rolling = {
        ("character", str(fighter.subject_id)),
        ("creature", str(wolf.subject_id)),
    }
    stated = _contest(
        fighter, wolf, auras_in_range=[], reaction_coverage=[_cover(sphinx, wolf)]
    )
    covered = burst.coverage(stated, holders)
    assert covered == {str(sphinx.subject_id): frozenset({_key(wolf)})}
    _, bearing = burst.bearing_on([sphinx], rolling, (), covered)
    assert [rollers for _, rollers in bearing] == [frozenset({_key(wolf)})]

    named = _contest(fighter, wolf, auras_in_range=[_ref(sphinx).model_dump()])
    refusal = _refused(
        lambda: burst.bearing_on(
            [sphinx], rolling, named.auras_in_range, burst.coverage(named, holders)
        ),
        RefusalKind.INVALID_SELECTION,
    )
    assert "reaction_coverage" in refusal.detail
    unstated = _contest(fighter, wolf)
    _refused(
        lambda: burst.bearing_on(
            [sphinx], rolling, None, burst.coverage(unstated, holders)
        ),
        RefusalKind.MISSING_STATE,
    )
    # Its own roll needs no range; listing it is refused, as the prompt says.
    own = _contest(fighter, sphinx, reaction_coverage=[_cover(sphinx, sphinx)])
    _refused(lambda: burst.coverage(own, holders), RefusalKind.INVALID_SELECTION)


def _key(subject: Any) -> tuple[str, str]:
    return (_ref(subject).kind, str(subject.subject_id))


@pytest.mark.parametrize("kind", ["start", "join"])
def test_an_encounter_entry_reads_range_per_initiative_roller(kind: str) -> None:
    """The contract's entry shapes: the sphinx's range to the wolf's
    Initiative in the top-level field is exactly the wolf; one
    ``auras_in_range`` naming for the fighter's and the wolf's Initiative
    is refused before any die; a roller outside the entry is refused."""
    fighter, wolf, sphinx = _fighter(), _mob("animals.wolf", hp=40), _sphinx()
    holders = [str(sphinx.subject_id)]
    rolling = {_key(fighter), _key(wolf)}
    entry = _start([fighter, wolf])
    if kind == "join":
        entry = entry.model_copy(update={"operation": "join_encounter"})

    def stating(**update: Any) -> RollProposal:
        return entry.model_copy(update=update)

    cover = (ReactionCoverage.model_validate(_cover(sphinx, wolf)),)
    covered = burst.coverage(
        stating(auras_in_range=(), reaction_coverage=cover), holders, rolling
    )
    assert covered == {str(sphinx.subject_id): frozenset({_key(wolf)})}
    named = stating(auras_in_range=(_ref(sphinx),))
    refusal = _refused(
        lambda: burst.bearing_on(
            [sphinx],
            rolling,
            named.auras_in_range,
            burst.coverage(named, holders, rolling),
        ),
        RefusalKind.INVALID_SELECTION,
    )
    assert "reaction_coverage" in refusal.detail
    outsider = _mob("animals.wolf")
    stray = (ReactionCoverage.model_validate(_cover(sphinx, outsider)),)
    _refused(
        lambda: burst.coverage(stating(reaction_coverage=stray), holders, rolling),
        RefusalKind.INVALID_SELECTION,
    )


@pytest.mark.parametrize("stated", ["covered", "excluded", "unstated"])
def test_an_encounter_start_is_answered_as_the_contract_states(stated: str) -> None:
    """As production runs it (sequences on), a start beside two able
    sphinxes: one stated in range of the wolf's Initiative, the other in
    neither field. With ``auras_in_range: []`` that is an exclusion and only
    the first is asked, after the die; with the list left null the second's
    range is missing and asked before any die. With neither stated, both
    are excluded and nothing is asked."""
    from afterworlds.models.dnd5e_state import TurnCoordination
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _choosing

    fighter, wolf = _fighter(), _mob("animals.wolf", hp=40)
    near, far = _sphinx(spent=0), _sphinx(spent=0)
    cover = (ReactionCoverage.model_validate(_cover(near, wolf)),)
    update: dict[str, Any] = {
        "covered": {"auras_in_range": (), "reaction_coverage": cover},
        "excluded": {"auras_in_range": ()},
        "unstated": {"auras_in_range": None, "reaction_coverage": cover},
    }[stated]
    start = _start([fighter, wolf]).model_copy(update=update)

    def run() -> dict[str, Any]:
        return _choosing(
            fighter, [start], (wolf,), (near, far), TurnCoordination(), ["take"]
        )

    if stated == "unstated":
        _refused(run, RefusalKind.MISSING_STATE)
        return
    out = run()
    assert out["rolled"]
    if stated == "excluded":
        assert not out["asked"]
        return
    [question] = out["asked"]
    assert str(near.subject_id) in question and str(far.subject_id) not in question


def test_reaction_coverage_on_an_operation_that_does_not_read_it_is_refused() -> None:
    """The tool says null on every other operation: stated on a check, it
    is refused before any die, never silently dropped."""
    fighter, sphinx = _fighter(), _sphinx()
    climb = _stating(CLIMB).model_copy(
        update={
            "reaction_coverage": (
                ReactionCoverage.model_validate(_cover(sphinx, fighter)),
            )
        }
    )
    refusal = _refused(
        lambda: burst.coverage(climb, [str(sphinx.subject_id)]),
        RefusalKind.INVALID_SELECTION,
    )
    assert "does not read it" in refusal.detail
