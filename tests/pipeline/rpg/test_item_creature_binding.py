"""#231 M1 (CRD Issue 15d): the Giant Fly's turn is bound to its figurine.

The Figurine of Wondrous Power's creature "takes its turn immediately after
you on your Initiative count" (``magic-items.md``:2094). The figurine record
is in no governing set, so the stat block's dependency on it is pinned
(``capability.ITEM_CREATURES``) and checked against the certified release
here. A fly recorded as the figurine's creation never rolls its printed +1:
the figurine disabled (the record, its placing component or the placing fact,
by the production override path) is refused before any die at start, join
and its turn start (AC5). Negative controls: the same binding starts a fight
without the fly, and the spell creatures keep their governing-set binding.
"""

from __future__ import annotations

import dataclasses
from functools import cache
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.oracle import committed_inputs_for
from afterworlds.ingestion.mechanical.representation import (
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    RecordKind,
)
from afterworlds.models.enums import OverrideOperationEnum, OverrideOriginEnum
from afterworlds.pipeline.rpg import capability, created_turns
from afterworlds.pipeline.rpg.capability import ITEM_CREATURES, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.rules_authority.override_set import EffectiveOverrideEntry
from afterworlds.services.rules_authority.patches import (
    patch_from_payload,
    patch_payload,
)
from afterworlds.services.rules_authority.targets import (
    MechanicalTarget,
    MechanicalTargetKind,
)
from tests.pipeline.rpg.test_created_creature_turns import (
    _begin_refused,
    _join_refused,
    _placed,
    _ride,
    _summoned,
    _turn,
)
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _refused,
    _resolve,
    _start,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import (
    PACKAGE,
    RELEASE,
    index_for,
    real_index,
)

GOBLIN = "monsters.goblins.goblin_warrior"
FIGURINE = "magic_items.figurine_of_wondrous_power"
FLY = f"{FIGURINE}.giant_fly"
COMPONENT = "figurine_of_wondrous_power"
INSECT = "spells.giant_insect.giant_insect"


def test_the_versions_moved_with_the_item_creature() -> None:
    # -24/-32 then; -33 #231 AC2 play; -25/-34 the single #231 M2 bump on C29
    assert capability.MANIFEST_VERSION == "15b-manifest-25"
    assert capability.ADAPTER_VERSION == "15b-d20-34"


def test_the_figurine_is_certified_per_read_in_no_governing_set() -> None:
    """No fingerprint moved: the figurine governs no operation, so an
    override of it refuses only its own creature (the reader's pin)."""
    index = real_index()
    for operation in (
        capability.Operation.START_ENCOUNTER,
        capability.Operation.JOIN_ENCOUNTER,
        capability.Operation.BEGIN_TURN,
    ):
        assert FIGURINE not in {r for r, _ in capability._governing(index, operation)}
        assert capability.certify(operation, index).fingerprint == (
            capability.MANIFEST[operation].fingerprint
        )


def test_the_item_creature_pin_is_exactly_the_certified_releases() -> None:
    """Every stat block nested under a magic item whose own entry places its
    creature immediately after its creator, and nothing else."""
    index = real_index()
    carried = {}
    for key, record in index.records.items():
        if record.kind is not RecordKind.MAGIC_ITEM:
            continue
        placing = [
            c.semantic_key
            for c in record.components
            for f in c.facts
            if isinstance(f.fact, CreatedCreatureTurnFact)
            and f.fact.turn is CreatedCreatureTurn.AFTER_CREATOR
        ]
        for nested in index.records:
            if placing and nested.startswith(f"{key}."):
                carried[nested] = (key, *placing)
    assert carried == ITEM_CREATURES


def _placing_fact() -> str:
    component = real_index().component(FIGURINE, COMPONENT)
    assert component is not None
    [key] = [
        f.fact_key
        for f in component.facts
        if isinstance(f.fact, CreatedCreatureTurnFact)
    ]
    return key


def _entry(target: MechanicalTarget) -> EffectiveOverrideEntry:
    return EffectiveOverrideEntry(
        override_id="house-no-figurine",
        origin=OverrideOriginEnum.HOUSE_RULE,
        target=target,
        operation=OverrideOperationEnum.DISABLE,
        precedence=0,
        apply_order=0,
        is_enabled=True,
        payload=patch_payload(
            patch_from_payload(
                {"patch": "disable"},
                operation=OverrideOperationEnum.DISABLE,
                target=target,
            )
        ),
    )


@cache
def _disabled(what: str) -> AuthorityIndex:
    """The certified release under a real DISABLE of the figurine's record,
    placing component or placing fact, by the production override path."""
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    target = {
        "record": lambda: MechanicalTarget(
            kind=MechanicalTargetKind.RECORD, record_key=FIGURINE
        ),
        "component": lambda: MechanicalTarget(
            kind=MechanicalTargetKind.COMPONENT,
            record_key=FIGURINE,
            component_key=COMPONENT,
        ),
        "fact": lambda: MechanicalTarget(
            kind=MechanicalTargetKind.FACT,
            record_key=FIGURINE,
            component_key=COMPONENT,
            fact_key=_placing_fact(),
        ),
    }[what]()
    return index_for(inputs, (_entry(target),))


def _under(index: AuthorityIndex, *subjects: Any) -> list[Any]:
    return [dataclasses.replace(s, index=index) for s in subjects]


@pytest.mark.parametrize(
    ("what", "kind", "text"),
    [
        ("record", RefusalKind.MISSING_AUTHORITY, f"template {FIGURINE} is absent"),
        ("component", RefusalKind.INCOMPATIBLE_CERTIFICATION, "an override changed"),
        ("fact", RefusalKind.INCOMPATIBLE_CERTIFICATION, "an override changed"),
    ],
)
def test_a_disabled_figurine_refuses_its_fly_before_any_die(
    what: str, kind: RefusalKind, text: str
) -> None:
    """The defect: with the figurine record disabled the fly rolled its +1."""
    index = _disabled(what)
    assert (index.record(FIGURINE) is None) is (what == "record")
    if what == "fact":
        component = index.component(FIGURINE, COMPONENT)
        assert component is not None
        assert not any(
            isinstance(f.fact, CreatedCreatureTurnFact) for f in component.facts
        )
    assert index.record(FLY) is not None  # its stat block survives
    base = _attacker()
    wizard, goblin, fly = _under(
        index,
        base,
        _creature(GOBLIN),
        _summoned(FLY, FIGURINE, base.subject_id, COMPONENT),
    )
    # The marker is the pin's, so riding is still asked for.
    assert created_turns.ridable(fly)
    for calls in ((), ((fly, False),)):
        detail = _refused(
            kind, wizard, _ride(_start([wizard, goblin, fly]), *calls), goblin, fly
        )
        assert text in detail
    join = _ride(_join([fly], [wizard, fly, goblin]), (fly, False))
    refused = _join_refused(
        join, wizard, _fight((wizard, 20), (goblin, 10)), fly, goblin
    )
    assert (refused.kind, text in refused.detail) == (kind, True)
    refused = _begin_refused(wizard, _turn(fly, (fly, False)), fly)
    assert (refused.kind, text in refused.detail) == (kind, True)
    # Negative control: the same binding still starts a fight without it.
    dice = _dice(10, 10)
    _resolve(wizard, _start([wizard, goblin]), dice, goblin)
    assert dice.calls == ["1d20", "1d20"]


def test_the_spell_path_is_unaffected_and_still_governed() -> None:
    """A disabled figurine leaves a Giant Insect's placement alone; a
    disabled spell refuses every start through its governing set (the
    spells' binding, unchanged)."""
    base = _attacker()
    wizard, insect = _under(
        _disabled("record"),
        base,
        _summoned(INSECT, "spells.giant_insect", base.subject_id),
    )
    dice = _dice(10)
    record = _resolve(wizard, _start([wizard, insect]), dice, insect)
    assert dice.calls == ["1d20"]
    assert _placed(record)[0]["source"] == "spells.giant_insect"
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    spell = index_for(
        inputs,
        (
            _entry(
                MechanicalTarget(
                    kind=MechanicalTargetKind.RECORD, record_key="spells.giant_insect"
                )
            ),
        ),
    )
    wizard, insect = _under(spell, wizard, insect)
    detail = _refused(
        RefusalKind.MISSING_AUTHORITY, wizard, _start([wizard, insect]), insect
    )
    assert "spells.giant_insect/effect is absent" in detail
