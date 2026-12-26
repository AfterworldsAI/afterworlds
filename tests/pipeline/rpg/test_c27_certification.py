"""CRD Issue 15d (#231) M1 Reaction choices and resolution: what an executed
creature Reaction rests on is certified, under manifest ``15b-manifest-23``
and adapter ``15b-d20-31`` (``review-15d-m1/m1-c27-cert/``,
``review-15d-m1/m1-reaction-resolution-cert/``,
``review-15d-m1/m1-reaction-coverage-cert/``).

A GameMaster-chosen Parry (``weapon_attack``, ``creature_attack``) and Burst
of Ingenuity (``fixed_dc_check``, ``difficulty_check``, ``tool_check``,
``creature_save_effect``; from ``-30`` also ``contest``, ``start_encounter``
and ``join_encounter``; from ``-31`` ``initiative``, ``stabilize``,
``begin_turn`` and the ``death_saving_throw`` it makes) are decided at the
general Reaction timing (``play.actions/reaction_timing``), and their take
spends the Reaction a Ready would use (``glossary.ready/readied_reaction``:
ended, or kept for a typed per-turn holder until the start of its next turn).
Those operations govern both; no other operation governs the timing rule,
and only the Ready routes govern the Ready's Reaction already (over-refusal
control). An override of either refuses exactly the operations that govern
it. Every operation the runtime lets a Reaction answer (``service._ANSWERABLE``, and
``service._ANSWERABLE_ONCE_CERTIFIED`` with every certificate it rests on)
is governed.
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import capability, service
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.services.dnd5e_state.builders import real_index, s1_index

TIMING = ("play.actions", "reaction_timing")
READIED = ("glossary.ready", "readied_reaction")
ANSWERING = {
    Operation.WEAPON_ATTACK,
    Operation.CREATURE_ATTACK,
    Operation.FIXED_DC_CHECK,
    Operation.DIFFICULTY_CHECK,
    Operation.TOOL_CHECK,
    Operation.CREATURE_SAVE_EFFECT,
    Operation.CONTEST,
    Operation.START_ENCOUNTER,
    Operation.JOIN_ENCOUNTER,
    Operation.INITIATIVE,
    Operation.STABILIZE,
    Operation.BEGIN_TURN,
    Operation.DEATH_SAVING_THROW,
}
#: The Ready routes, which governed the Ready's Reaction before C27.
READY_ROUTES = {Operation.READY, Operation.CLOSE_DOOR, Operation.CREATURE_MOVE}
EXECUTABLE = {
    op
    for op, c in capability.MANIFEST.items()
    if c.status is capability.CapabilityStatus.EXECUTABLE
}


def _index(operation: Operation) -> AuthorityIndex:
    # contest certifies only with the S1 supplement.
    return s1_index() if operation is Operation.CONTEST else real_index()


def _governs(operation: Operation, key: tuple[str, str]) -> bool:
    return key in set(capability._governing(_index(operation), operation))


def test_the_versions_moved_with_the_reaction_resolution() -> None:
    assert capability.MANIFEST_VERSION == "15b-manifest-23"
    assert capability.ADAPTER_VERSION == "15b-d20-31"


def test_every_answerable_operation_is_governed_by_the_reaction_answer() -> None:
    answerable = {Operation(op) for op in service._ANSWERABLE}
    once = service._ANSWERABLE_ONCE_CERTIFIED
    needs = set().union(*once.values())
    assert answerable | needs <= capability._ANSWERING_OPERATIONS
    # Each certificate-gated route now answers (-31): no hold stands on them.
    assert all(service._answerable(op) for op in once)
    # The attack routes answer through Parry, not ``_ANSWERABLE``; the death
    # save is made only by ``begin_turn``, whose record carries its
    # certificate, and is never answerable named alone.
    assert capability._ANSWERING_OPERATIONS - answerable - {
        Operation(op) for op in once
    } == {
        Operation.WEAPON_ATTACK,
        Operation.CREATURE_ATTACK,
        Operation.DEATH_SAVING_THROW,
    }
    assert not service._answerable(Operation.DEATH_SAVING_THROW.value)
    assert capability._ANSWERING_OPERATIONS == ANSWERING


@pytest.mark.parametrize(
    "operation", sorted(service._ANSWERABLE_ONCE_CERTIFIED), ids=str
)
def test_a_route_is_held_while_any_certificate_it_rests_on_is_ungoverned(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: drop one needed certificate and the hold returns."""
    for need in service._ANSWERABLE_ONCE_CERTIFIED[operation]:
        monkeypatch.setattr(
            capability, "_ANSWERING_OPERATIONS", ANSWERING - {need}, raising=True
        )
        assert not service._answerable(operation), need
    monkeypatch.setattr(capability, "_ANSWERING_OPERATIONS", frozenset(ANSWERING))
    assert service._answerable(operation)


@pytest.mark.parametrize("operation", sorted(EXECUTABLE), ids=lambda op: op.value)
def test_only_the_answering_operations_govern_the_reaction_timing(
    operation: Operation,
) -> None:
    assert ANSWERING <= EXECUTABLE
    assert _governs(operation, TIMING) is (operation in ANSWERING)


@pytest.mark.parametrize("operation", sorted(EXECUTABLE), ids=lambda op: op.value)
def test_the_answering_and_ready_operations_govern_the_readys_reaction(
    operation: Operation,
) -> None:
    assert _governs(operation, READIED) is (operation in ANSWERING | READY_ROUTES)


@pytest.mark.parametrize("key", [TIMING, READIED], ids=lambda k: k[1])
def test_an_override_refuses_exactly_the_operations_that_govern_it(
    key: tuple[str, str],
) -> None:
    governing = ANSWERING | (READY_ROUTES if key == READIED else set())
    for operation in EXECUTABLE:
        index = _index(operation)
        changed = _with_component(index, *key, supplied_by_override_id="house-rule")
        if operation in governing:
            assert capability.certify(operation, index).fingerprint == (
                capability.MANIFEST[operation].fingerprint
            )
            with pytest.raises(AdjudicationRefusal) as caught:
                capability.certify(operation, changed)
            assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
        else:
            capability.certify(operation, changed)  # the override lands unread


def test_the_exclusions_name_what_executes_and_what_stays_held() -> None:
    [line] = [e for e in capability.EXCLUSIONS if "creature Reactions" in e]
    for named in (
        "Parry chosen by the GameMaster against a melee attack roll that hits",
        "Burst of Ingenuity on a check (first aid's and the initiative "
        "operation's among them), a contest, an Initiative roll at a start or "
        "join, a turn start's death save or a creature's save effect, each "
        "holder in range asked in turn",
        "a Marilith's Reactive",
        "where the bound release types it",
        "Burst of Ingenuity on a fall's save",
        "Burst of Ingenuity chosen by the GameMaster in a Turn whose move "
        "triggers a Reaction",
    ):
        assert named in line, named
    # Lifted at -30: one holder only, Initiative and contests, a holder's
    # later own turn in the Turn, and Parry in a move's interrupted Turn;
    # at -31 the initiative operation, first aid and the death save.
    for lifted in (
        "only it can answer",
        "Burst of Ingenuity on Initiative, a contest",
        "own turn starts later",
        "a GameMaster creature's choice in a Turn",
        "a first-aid check, a death save",
    ):
        assert lifted not in line, lifted
