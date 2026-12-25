"""CRD Issue 15d (#231) M1 Reaction choices: what an executed creature
Reaction rests on is certified, under manifest ``15b-manifest-21`` and adapter
``15b-d20-29`` (``review-15d-m1/m1-c27-cert/``).

A GameMaster-chosen Parry (``weapon_attack``, ``creature_attack``) and Burst
of Ingenuity (``fixed_dc_check``, ``difficulty_check``, ``tool_check``,
``creature_save_effect``) are decided at the general Reaction timing
(``play.actions/reaction_timing``), and their take spends the Reaction a Ready
would use (``glossary.ready/readied_reaction``: ended, or kept for a typed
per-turn holder until the start of its next turn). Those six operations
govern both; no other operation governs the timing rule, and only the Ready
routes govern the Ready's Reaction already (over-refusal control). An override
of either refuses exactly the operations that govern it.

The release-specific checks (the C27 carriers, the eight stale templates, a
superseded C26 binding, overrides of a typed fact) wait for the recorded C27
(``review-15d-m1/m1-c27-cert/staged/``).
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import capability
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.services.dnd5e_state.builders import real_index

TIMING = ("play.actions", "reaction_timing")
READIED = ("glossary.ready", "readied_reaction")
ANSWERING = {
    Operation.WEAPON_ATTACK,
    Operation.CREATURE_ATTACK,
    Operation.FIXED_DC_CHECK,
    Operation.DIFFICULTY_CHECK,
    Operation.TOOL_CHECK,
    Operation.CREATURE_SAVE_EFFECT,
}
#: The Ready routes, which governed the Ready's Reaction before C27.
READY_ROUTES = {Operation.READY, Operation.CLOSE_DOOR, Operation.CREATURE_MOVE}
EXECUTABLE = {
    op
    for op, c in capability.MANIFEST.items()
    if c.status is capability.CapabilityStatus.EXECUTABLE
}


def _governs(operation: Operation, key: tuple[str, str]) -> bool:
    return key in set(capability._governing(real_index(), operation))


def test_the_versions_moved_with_the_reaction_choices() -> None:
    assert capability.MANIFEST_VERSION == "15b-manifest-21"
    assert capability.ADAPTER_VERSION == "15b-d20-29"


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
    index = real_index()
    changed = _with_component(index, *key, supplied_by_override_id="house-rule")
    governing = ANSWERING | (READY_ROUTES if key == READIED else set())
    # contest certifies only with the S1 supplement and governs neither.
    for operation in EXECUTABLE - {Operation.CONTEST}:
        if operation in governing:
            assert capability.certify(operation, index).fingerprint == (
                capability.MANIFEST[operation].fingerprint
            )
            with pytest.raises(AdjudicationRefusal) as caught:
                capability.certify(operation, changed)
            assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
        else:
            capability.certify(operation, changed)  # the override lands unread


def test_the_exclusions_name_what_stays_held() -> None:
    [line] = [e for e in capability.EXCLUSIONS if "creature Reactions" in e]
    for held in (
        "Parry chosen by the GameMaster against a melee attack roll that hits",
        "Burst of Ingenuity on Initiative, a contest or a fall's save",
        "a Marilith's Reactive",
        "where the bound release types it",
        "a Turn whose move triggers a Reaction",
    ):
        assert held in line, held
