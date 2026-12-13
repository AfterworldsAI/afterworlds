"""CRD Issue 15c — certification scope (AC2): an operation's pinned shared
procedure covers only what it reads, and each creature an operation reads is
certified per subject against its own binding's template."""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
    oracle_identity,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    MANIFEST,
    AdjudicationRefusal,
    CapabilityStatus,
    Operation,
    RefusalKind,
    _governing,
    certify,
    certify_template,
    governing_fingerprint,
)
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.pipeline.rpg.c13_rules import c12_index, c12_inputs
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_creature_attacks import (
    _bite,
    _medium_wizard,
    _resolve,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    _dice,
    _proposal,
    _run,
)
from tests.services.dnd5e_state.builders import (
    CLASSES,
    committed_inputs_for,
    index_for,
    real_index,
    s1_entry,
    s1_index,
)

WOLF = "animals.wolf"
#: The approved CRD Issue 15d C21 successor's projection (recorded
#: 2026-12-13 UTC, schema 33), and the C20, C19, C18, C17, C16, C15, C14, C13,
#: C12, C11, C10, C9 and C8 successors superseded by digest before it.
C21_PROJECTION = "cb7617d4-474c-57bb-8582-445d6d544202"
#: The records whose components C21 typed its five facts on.
C21_RECORDS = (
    "classes.barbarian.danger_sense",
    "monsters.oni.oni",
    "monsters.shield_guardian.shield_guardian",
    "monsters.troll.troll",
    "monsters.troll.troll_limb",
)
C20_PROJECTION = "70905440-dfe9-593e-a927-e3cef67b3df0"
C20_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
C20_ORACLE_IDENTITY = "67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860"  # noqa: E501  # pragma: allowlist secret
#: The records whose components C20 typed its six facts on.
C20_RECORDS = (
    "classes.barbarian.feral_instinct",
    "classes.barbarian.persistent_rage",
    "classes.barbarian.relentless_rage",
    "play.damage_and_healing",
)
C19_PROJECTION = "4b8a3123-4f46-55f8-9692-fa6e31a940ae"
C19_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
C19_ORACLE_IDENTITY = "245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007"  # noqa: E501  # pragma: allowlist secret
#: The seven records whose components C19 typed its seventeen facts on.
C19_RECORDS = (
    "character_origins.elf",
    "character_origins.human",
    "classes.barbarian.rage",
    "classes.barbarian.unarmored_defense",
    "glossary.long_rest",
    "glossary.short_rest",
    "play.d20_tests",
)
C18_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"
C18_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
C18_ORACLE_IDENTITY = "f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6"  # noqa: E501  # pragma: allowlist secret
#: The one Barbarian record C18 typed Rage's Heavy armor entry restriction on.
C18_RECORDS = ("classes.barbarian.rage",)
C17_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
C17_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
C17_ORACLE_IDENTITY = "b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d"  # noqa: E501  # pragma: allowlist secret
#: The two Barbarian records C17 typed Rage and Primal Knowledge on.
C17_RECORDS = ("classes.barbarian.primal_knowledge", "classes.barbarian.rage")
C16_PROJECTION = "ef142713-f553-5673-8cc7-8317c0947081"
C16_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
C16_ORACLE_IDENTITY = "7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a"  # noqa: E501  # pragma: allowlist secret
C15_PROJECTION = "82d3eacc-a0b8-5110-98eb-d747789e942b"
C15_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
C15_ORACLE_IDENTITY = "817e97bfdb3fef1b5f75e162f5a45bb4a015f6235d16583cc5d225c1e45804d6"  # noqa: E501  # pragma: allowlist secret
C14_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
C14_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
C14_ORACLE_IDENTITY = "a05cedfb07604c3c728503ffa3dab04a7f555c3f50720e2e92602608df9a3210"  # noqa: E501  # pragma: allowlist secret
#: The 13 records C15 typed on: each class's ``core_traits`` (its Primary
#: Ability) and Multiclassing's ``prerequisites``.
C15_RECORDS = (
    "character_creation.multiclassing",
    *(f"classes.{name}" for name in sorted(c[0].split(".")[1] for c in CLASSES)),
)
C13_PROJECTION = "9b87c94e-e818-5e4f-9e2a-04f0271c427f"
C13_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
C13_ORACLE_IDENTITY = "f3bd8e5ac42bdc5682348cdbc92ac37ee2ffb9f824b674a349724c96e824776c"  # noqa: E501  # pragma: allowlist secret
#: The one record whose component C14 typed its Character Advancement rows on.
C14_RECORDS = ("character_creation.level_advancement",)
C12_PROJECTION = "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6"
#: The 17 records whose components C13 typed Hit Point maximum facts on.
C13_RECORDS = (
    "character_creation.create_your_character",
    "character_creation.level_advancement",
    "character_creation.multiclassing",
    "character_origins.dwarf",
    "classes.sorcerer.draconic_sorcery.draconic_resilience",
    *(f"classes.{name}" for name in sorted(c[0].split(".")[1] for c in CLASSES)),
)
C11_PROJECTION = "b6f63629-5934-50cb-b5fd-169681743dba"
C11_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"
C11_ORACLE_IDENTITY = "9aac2675ce4adbd20a80fdf67aa1aa0c1347a76be5168544ab99f7464d666740"  # noqa: E501  # pragma: allowlist secret
#: The three stat blocks whose ``traits`` C12 typed.
C12_TEMPLATES = (
    "monsters.shadow.shadow",
    "monsters.vampires.vampire_spawn",
    "monsters.vampires.vampire",
)
C10_PROJECTION = "7670c4b3-6ec0-51a7-b4c4-481858459af5"
C10_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
C10_ORACLE_IDENTITY = "ae38e83c8718ee88cd4c2644d1b00f7e9b723cfa84d8e32c04b35fac39b2c0f6"  # noqa: E501  # pragma: allowlist secret
C9_PROJECTION = "3703faf5-8b51-5c3f-b28c-b378b005f7bf"
C9_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"
C9_ORACLE_IDENTITY = "924321dff5ab1821de3a4cdf464e3db1aa28859238458ddd6a58663ddf15ab0c"  # noqa: E501  # pragma: allowlist secret
C8_PROJECTION = "e4f8f4fb-de6c-53c9-98f1-fa7a0159fe42"
C8_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-15c-c8.json"
C8_ORACLE_IDENTITY = "70646cd987dcf75adc7b57b6271e38c6ca8cc9b508584dac89c5acefafa3e8d9"  # noqa: E501  # pragma: allowlist secret


def _with_index(creature: TurnCreature, index: Any) -> TurnCreature:
    return dataclasses.replace(creature, index=index)


def test_an_unrelated_fixed_dc_override_leaves_other_operations_certified() -> None:
    climb = _with_component(
        real_index(),
        "glossary.climbing",
        "difficult_climb",
        supplied_by_override_id="house-rule",
    )
    base = real_index()
    assert governing_fingerprint(climb, Operation.FIXED_DC_CHECK) != (
        governing_fingerprint(base, Operation.FIXED_DC_CHECK)
    )
    for operation in (Operation.WEAPON_ATTACK, Operation.CREATURE_ATTACK):
        assert governing_fingerprint(climb, operation) == governing_fingerprint(
            base, operation
        )


@pytest.mark.parametrize("how", ["supplied", "suppressed"])
def test_an_overridden_creature_template_is_not_certified(how: str) -> None:
    index = real_index()
    if how == "supplied":
        changed = _with_component(
            index, WOLF, "wolf", supplied_by_override_id="house-rule"
        )
    else:  # a suppression leaves no supplied_by marker on what remains
        changed = dataclasses.replace(index, overridden=frozenset({WOLF}))
    wolf = _with_index(_creature(hp=40), changed)
    wizard = _medium_wizard()
    for proposal, actor in (
        (_bite(wolf, wizard), wizard),  # the template's own attack
        (_proposal(wolf), _attacker(CLUB)),  # its AC and defenses as a target
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            D20RulesSystemAdapter().require_supported(proposal, actor, _subjects(wolf))
        assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@cache
def _superseded_c8_index() -> Any:
    """The superseded C8 successor, loaded from its committed file and bound
    under the projection it derives (not a hand-made identity)."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C8_FILE)
    assert oracle_identity(inputs.oracle) == C8_ORACLE_IDENTITY
    return index_for(inputs)


#: The 14 CRD Issue 15c operations, #211 M2's three encounter operations,
#: M2b's decline_reaction and creature_move, and M2c's ready and close_door,
#: certified on C12 itself. The CRD Issue 15b contest
#: is certified only with the S1 supplement (tested below).
EXECUTABLE = [
    op
    for op, cap in MANIFEST.items()
    if cap.status is CapabilityStatus.EXECUTABLE and op is not Operation.CONTEST
]


#: C11 typed Find Familiar's turn placement on ``spells.find_familiar/effect``,
#: which the creature attack reads for the familiar's creature type; it typed
#: no other governing component, so on every earlier successor only that one
#: fingerprint differs from the pin. C12 typed no governing component at all.
MOVED_BY_C11 = frozenset({Operation.CREATURE_ATTACK})
#: C19 typed the rest rules on ``glossary.long_rest``/``short_rest`` and
#: Trance, Resourceful and Only One at a Time, which the rest and both
#: recoveries read; on every earlier successor those three differ from the pin.
MOVED_BY_C19 = frozenset(
    {Operation.REST, Operation.KNOCKOUT_RECOVERY, Operation.STABLE_RECOVERY}
)
#: C20 typed facts only on per-subject Barbarian feature records and on
#: ``play.damage_and_healing/receiving_healing``, in no governing set: the
#: recertification (``review-15d-m1/recording-c20/recert/``) moved none.
MOVED_BY_C20: frozenset[Operation] = frozenset()
#: C21 typed Danger Sense and four creatures' Regeneration on per-subject
#: records, in no governing set: the recertification
#: (``review-15d-m1/recording-c21/recert/``) moved none. (The recovery sets
#: that gained ``glossary.unconscious/remains_prone`` moved with the code, on
#: every successor alike.)
MOVED_BY_C21: frozenset[Operation] = frozenset()


def _refused_as_superseded(
    index: Any,
    operation: Operation,
    moved_since: frozenset[Operation] = MOVED_BY_C11,
    *,
    before_c19: bool = True,
) -> None:
    """Only the certified release (and C11's one moved fingerprint, on a
    successor before C11, C19's three, on any successor before C19, and
    C20's and C21's, on any successor before them) differs; the certificate
    is refused before any dice."""
    moved = governing_fingerprint(index, operation) != MANIFEST[operation].fingerprint
    before = MOVED_BY_C19 if before_c19 else frozenset()
    expected = moved_since | MOVED_BY_C20 | MOVED_BY_C21 | before
    assert moved is (operation in expected)
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(operation, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


@cache
def _superseded_c11_inputs() -> Any:
    """The superseded C11 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C11_FILE)
    assert oracle_identity(inputs.oracle) == C11_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c11_index() -> Any:
    """C11 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c11_inputs())


@cache
def _superseded_c10_inputs() -> Any:
    """The superseded C10 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C10_FILE)
    assert oracle_identity(inputs.oracle) == C10_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c10_index() -> Any:
    """C10 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c10_inputs())


@cache
def _superseded_c9_inputs() -> Any:
    """The superseded C9 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C9_FILE)
    assert oracle_identity(inputs.oracle) == C9_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c9_index() -> Any:
    """C9 bound under the projection it derives (not a hand-made identity)."""
    return index_for(_superseded_c9_inputs())


@cache
def _superseded_c13_inputs() -> Any:
    """The superseded C13 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C13_FILE)
    assert oracle_identity(inputs.oracle) == C13_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c13_index() -> Any:
    """C13 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c13_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C13_PROJECTION)
    return index


@cache
def _superseded_c14_inputs() -> Any:
    """The superseded C14 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C14_FILE)
    assert oracle_identity(inputs.oracle) == C14_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c14_index() -> Any:
    """C14 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c14_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C14_PROJECTION)
    return index


@cache
def _superseded_c15_inputs() -> Any:
    """The superseded C15 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C15_FILE)
    assert oracle_identity(inputs.oracle) == C15_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c15_index() -> Any:
    """C15 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c15_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C15_PROJECTION)
    return index


@cache
def _superseded_c16_inputs() -> Any:
    """The superseded C16 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C16_FILE)
    assert oracle_identity(inputs.oracle) == C16_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c16_index() -> Any:
    """C16 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c16_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C16_PROJECTION)
    return index


@cache
def _superseded_c17_inputs() -> Any:
    """The superseded C17 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C17_FILE)
    assert oracle_identity(inputs.oracle) == C17_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c17_index() -> Any:
    """C17 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c17_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C17_PROJECTION)
    return index


@cache
def _superseded_c20_inputs() -> Any:
    """The superseded C20 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C20_FILE)
    assert oracle_identity(inputs.oracle) == C20_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c20_index() -> Any:
    """C20 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c20_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C20_PROJECTION)
    return index


@cache
def _superseded_c19_inputs() -> Any:
    """The superseded C19 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C19_FILE)
    assert oracle_identity(inputs.oracle) == C19_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c19_index() -> Any:
    """C19 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c19_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C19_PROJECTION)
    return index


@cache
def _superseded_c18_inputs() -> Any:
    """The superseded C18 successor, loaded from its committed file."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C18_FILE)
    assert oracle_identity(inputs.oracle) == C18_ORACLE_IDENTITY
    return inputs


@cache
def _superseded_c18_index() -> Any:
    """C18 bound under the projection it derives (not a hand-made identity)."""
    index = index_for(_superseded_c18_inputs())
    assert index.binding.mechanical_projection_uuid == UUID(C18_PROJECTION)
    return index


def test_every_executable_operation_certifies_on_the_selected_c21_successor() -> None:
    index = real_index()
    # CRD Issue 15d adds join_encounter, then rage, then rest
    assert len(EXECUTABLE) == 24
    assert (
        index.binding.package_uuid,
        index.binding.release_version,
        index.binding.mechanical_projection_uuid,
    ) == CERTIFIED_RELEASE
    assert CERTIFIED_RELEASE[2] == UUID(C21_PROJECTION)
    for operation in EXECUTABLE:
        certificate = certify(operation, index)
        assert certificate.projection_uuid == UUID(C21_PROJECTION)
        assert certificate.fingerprint == MANIFEST[operation].fingerprint


def test_begin_turn_certifies_what_regaining_at_0_reads() -> None:
    """A typed Regeneration's regain at 0 (``damage.regenerate``) reads the
    death-save counters' reset, the falling Unconscious it ends and Prone
    after Unconscious; ``begin_turn`` governs all three (Prone as a condition
    record, like every operation), ``end_turn`` only the condition."""
    regain = {
        ("play.damage_and_healing", "death_saving_throws"),
        ("play.damage_and_healing", "falling_unconscious"),
    }
    prone = ("glossary.unconscious", "remains_prone")
    index = real_index()
    assert regain | {prone} <= set(_governing(index, Operation.BEGIN_TURN))
    assert not regain & set(_governing(index, Operation.END_TURN))
    for operation in (
        Operation.END_TURN,
        Operation.DEATH_SAVING_THROW,
        Operation.STABILIZE,
        Operation.STABLE_RECOVERY,
        Operation.KNOCKOUT_RECOVERY,
    ):
        assert prone in set(_governing(index, operation))


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c20_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C20 is refused every operation before any die."""
    index = _superseded_c20_index()
    # Only C21's moved fingerprints differ.
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c20_successor_with_s1() -> None:
    index = index_for(_superseded_c20_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_five_c21_records_are_stale_from_c20() -> None:
    """C21 typed five facts on five components of five records: a subject
    certificate made on C20 for one of them is stale on C21, and every other
    record, the Barbarian, Dodge and every other creature template among
    them, keeps its digest."""
    new, old = real_index(), _superseded_c20_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C21_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c19_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C19 is refused every operation before any die."""
    index = _superseded_c19_index()
    # Only C20's and C21's moved fingerprints differ.
    _refused_as_superseded(index, operation, frozenset(), before_c19=False)


def test_the_contest_is_refused_on_the_superseded_c19_successor_with_s1() -> None:
    index = index_for(_superseded_c19_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_four_c20_records_are_stale_from_c19() -> None:
    """C20 typed six facts on four components of four records: a subject
    certificate made on C19 for one of them is stale on C20, and every other
    record, each creature template and the Rage and Barbarian records among
    them, keeps its digest (compared on the superseded C20; C21 is tested
    above)."""
    new, old = _superseded_c20_index(), _superseded_c19_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C20_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c18_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C18 is refused every operation before any die."""
    index = _superseded_c18_index()
    # Only C19's three moved fingerprints (and C20's) differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c18_successor_with_s1() -> None:
    index = index_for(_superseded_c18_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_seven_c19_records_are_stale_from_c18() -> None:
    """C19 typed seventeen facts on fourteen components of seven records: a
    subject certificate made on C18 for one of them is stale on C19, and
    every other record, each creature template among them, keeps its digest
    (compared on the superseded C19; C20 is tested above)."""
    new, old = _superseded_c19_index(), _superseded_c18_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C19_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c17_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C17 is refused every operation before any die."""
    index = _superseded_c17_index()
    # C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c17_successor_with_s1() -> None:
    index = index_for(_superseded_c17_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_rage_record_is_stale_from_c17() -> None:
    """C18 typed one fact, Rage's Heavy armor entry restriction, on one
    component of one Barbarian record: a subject certificate made on C17 for
    Rage is stale on C18, and every other record, Primal Knowledge and each
    creature template among them, keeps its digest (compared on the
    superseded C18; C19 moved Rage again, tested above)."""
    new, old = _superseded_c18_index(), _superseded_c17_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C18_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c16_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C16 is refused every operation before any die."""
    index = _superseded_c16_index()
    # C17 and C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c16_successor_with_s1() -> None:
    index = index_for(_superseded_c16_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_two_barbarian_records_are_stale_from_c16() -> None:
    """C17 typed Rage and Primal Knowledge on four components of two
    Barbarian records: a subject certificate made on C16 for one of them is
    stale on C17, and every other record, each creature template among them,
    keeps its digest (compared on the superseded C17; C18 moved Rage again,
    tested above)."""
    new, old = _superseded_c17_index(), _superseded_c16_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == list(C17_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c15_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C15 is refused every operation before any die."""
    index = _superseded_c15_index()
    # C16 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c15_successor_with_s1() -> None:
    index = index_for(_superseded_c15_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_336_creature_templates_are_stale_from_c15() -> None:
    """C16 typed one printed-XP fact on one component of each creature
    profile: a template certificate made on C15 for any creature is stale on
    C16, and every other record keeps its digest (compared on the superseded
    C16; C17 moved two Barbarian records, tested above)."""
    new, old = _superseded_c16_index(), _superseded_c15_index()
    assert new.records.keys() == old.records.keys()
    creatures = sorted(k for k, r in new.records.items() if r.kind.value == "creature")
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == creatures and len(creatures) == 336


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c14_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C14 is refused every operation before any die."""
    index = _superseded_c14_index()
    # C15 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c14_successor_with_s1() -> None:
    index = index_for(_superseded_c14_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_thirteen_c15_records_are_stale_from_c14() -> None:
    """C15 typed one fact on one component of each of 13 records: a subject
    certificate made on C14 for one of them is stale on C15, and every other
    record, each creature template among them, keeps its digest."""
    new, old = _superseded_c15_index(), _superseded_c14_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == sorted(C15_RECORDS) and len(moved) == 13


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c13_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C13 is refused every operation before any die."""
    index = _superseded_c13_index()
    # C14 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c13_successor_with_s1() -> None:
    index = index_for(_superseded_c13_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_one_c14_record_is_stale_from_c13() -> None:
    """C14 typed the Character Advancement rows on one component of one
    record: a subject certificate made on C13 for it is stale on C14, and
    every other record, each creature template among them, keeps its digest."""
    new, old = _superseded_c14_index(), _superseded_c13_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert moved == list(C14_RECORDS)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c12_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C12 is refused every operation before any die."""
    index = c12_index()
    assert index.binding.mechanical_projection_uuid == UUID(C12_PROJECTION)
    # C13 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c12_successor_with_s1() -> None:
    index = index_for(c12_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_seventeen_c13_records_are_stale_from_c12() -> None:
    """C13 typed Hit Point maximum facts on 18 components of 17 records: a
    subject certificate made on C12 for one of them is stale on C13, and
    every other record, each creature template among them, keeps its digest."""
    new, old = _superseded_c13_index(), c12_index()
    assert new.records.keys() == old.records.keys()
    moved = [
        k for k in new.records if certify_template(old, k) != certify_template(new, k)
    ]
    assert sorted(moved) == sorted(C13_RECORDS)
    assert not [k for k in moved if new.records[k].kind.value == "creature"]


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c8_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c8_index()
    assert index.binding.mechanical_projection_uuid == UUID(C8_PROJECTION)
    # C9 and C10 typed no governing component.
    _refused_as_superseded(index, operation)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c9_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c9_index()
    assert index.binding.mechanical_projection_uuid == UUID(C9_PROJECTION)
    # C10 typed no governing component.
    _refused_as_superseded(index, operation)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c11_successor_is_refused(operation: Operation) -> None:
    """A story still bound to C11 is refused every operation before any die:
    it is never adjudicated under later facts, nor rolled without them."""
    index = _superseded_c11_index()
    assert index.binding.mechanical_projection_uuid == UUID(C11_PROJECTION)
    # C12 to C18 typed no governing component; only C19's three differ.
    _refused_as_superseded(index, operation, frozenset())


def test_the_contest_is_refused_on_the_superseded_c11_successor_with_s1() -> None:
    index = index_for(_superseded_c11_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_only_the_three_c12_templates_are_stale_from_c11() -> None:
    """C12 typed the sunlight Disadvantage on three stat blocks' ``traits``:
    a template certificate made on C11 for one of them is stale on C15, and
    every other creature template keeps its digest (C13 to C15 moved none;
    C16 moved every creature's, tested above)."""
    new, old = _superseded_c15_index(), _superseded_c11_index()
    creatures = sorted(k for k, r in new.records.items() if r.kind.value == "creature")
    assert len(creatures) == 336
    moved = [
        k for k in creatures if certify_template(old, k) != certify_template(new, k)
    ]
    assert moved == sorted(C12_TEMPLATES)


@pytest.mark.parametrize("operation", EXECUTABLE, ids=lambda op: op.value)
def test_the_superseded_c10_successor_is_refused(operation: Operation) -> None:
    index = _superseded_c10_index()
    assert index.binding.mechanical_projection_uuid == UUID(C10_PROJECTION)
    _refused_as_superseded(index, operation)


def test_the_contest_is_refused_on_the_superseded_c10_successor_with_s1() -> None:
    """With the accepted S1 supplement applied, C10 has the contest's governing
    component at the pinned fingerprint and is still not the certified release."""
    index = index_for(_superseded_c10_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_contest_is_refused_on_the_superseded_c9_successor_with_s1() -> None:
    """With the accepted S1 supplement applied, C9 has the contest's governing
    component at the pinned fingerprint and is still not the certified release."""
    index = index_for(_superseded_c9_inputs(), (s1_entry(),))
    assert governing_fingerprint(index, Operation.CONTEST) == (
        MANIFEST[Operation.CONTEST].fingerprint
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, index)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_a_superseded_template_certificate_is_stale_on_the_selected_release() -> None:
    """A creature profile gained its Skills entry in C9, its Speeds in C10 and
    its Initiative entry in C11 and its printed XP in C16, so the template
    digest a C8, C9 or C10 certificate recorded differs; a record none touched
    keeps its digest."""
    new = real_index()
    untouched = "monsters.parts_of_a_stat_block"
    for old in (
        _superseded_c10_index(),
        _superseded_c9_index(),
        _superseded_c8_index(),
    ):
        assert certify_template(old, WOLF) != certify_template(new, WOLF)
        assert certify_template(old, untouched) == certify_template(new, untouched)


def test_an_unchanged_template_is_certified_across_bindings() -> None:
    # Another override set that touches nothing the attack reads.
    other = real_index().binding.model_copy(update={"override_set_uuid": uuid4()})
    wolf = _with_index(
        _creature(hp=40), dataclasses.replace(real_index(), binding=other)
    )
    wizard = _medium_wizard()
    record = _resolve(_bite(wolf, wizard), wizard, _subjects(wolf), _dice((18,), (3,)))
    templates = json.loads(record.modifiers_json)["templates"]
    assert list(templates) == [f"creature:{wolf.subject_id}"]
    # A weapon attack against it records the target's template too.
    record = _run(_attacker(CLUB), wolf, _proposal(wolf), _dice((15,), (3,)))
    assert json.loads(record.modifiers_json)["templates"]


# ---------------------------------------------------------------------------
# CRD Issue 15b: the contest operation and the S1 supplement (Group 17)
# ---------------------------------------------------------------------------

#: S1's accepted identities (``s1-on-c9.json`` and the accepted S1 report).
S1_OVERRIDE_SET = "ffcb9a48-901a-5fe7-9e80-9054b05a9097"
CONTEST_SCHEMA_ID_PREFIX = "802ea038"


def test_the_contest_certifies_only_with_the_s1_supplement() -> None:
    from afterworlds.services.dnd5e_state.authority import component_schema_id

    index = s1_index()
    assert str(index.binding.override_set_uuid) == S1_OVERRIDE_SET
    component = index.component("play.d20_tests", "contest")
    assert component is not None
    assert component_schema_id(component).startswith(CONTEST_SCHEMA_ID_PREFIX)
    certificate = certify(Operation.CONTEST, index)
    assert certificate.fingerprint == MANIFEST[Operation.CONTEST].fingerprint
    assert certificate.override_set_uuid == index.binding.override_set_uuid
    assert certificate.projection_uuid == UUID(C21_PROJECTION)
    # S1 changes no other operation's governing set.
    for operation in EXECUTABLE:
        assert certify(operation, index).fingerprint == MANIFEST[operation].fingerprint


def test_a_contest_without_the_supplement_is_missing_authority() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, real_index())
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_a_contest_under_a_changed_supplement_is_incompatible() -> None:
    inputs = committed_inputs_for(str(CERTIFIED_RELEASE[0]), CERTIFIED_RELEASE[1])
    assert inputs is not None
    changed = index_for(
        inputs, (s1_entry(authored_prose="A tie goes to the initiator."),)
    )
    assert changed.component("play.d20_tests", "contest") is not None
    with pytest.raises(AdjudicationRefusal) as caught:
        certify(Operation.CONTEST, changed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
