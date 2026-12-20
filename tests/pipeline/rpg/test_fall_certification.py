"""#231 M1 (CRD Issue 15d): a Sojourner's fall certifies the shared rules it
reads, though no manifest operation executes it (the move is the mapper's,
#211; ``capability.FALL_RULES``).

Each pinned set is certified where its branch first reads it, before the
fall's die and before any question: ``fall`` on every rolled fall,
``fall_damage`` where the fall deals damage (not under the Ring), and
``slow_fall_reaction`` where Slow Fall is judged in a tracked encounter. An
override of a governing component refuses; a removed one is missing
authority; a set the branch does not read is not certified, so its override
leaves that fall landing (the over-refusal controls). The fall's record
carries the certificate, and Slow Fall's provenance the Reaction rule.
Through the delivered Turn: ``tests/pipeline/orchestrator/
test_fall_certification_turn.py``.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.pipeline.rpg import falls
from afterworlds.pipeline.rpg.capability import (
    ADAPTER_VERSION,
    CERTIFIED_RELEASE,
    CONDITION_RECORDS,
    FALL_FINGERPRINTS,
    FALL_RULES,
    MANIFEST_VERSION,
    SAVE_PROCEDURE,
    AdjudicationRefusal,
    RefusalKind,
    certify_fall,
    fall_governing,
)
from afterworlds.pipeline.rpg.damage import DAMAGE_PROCEDURE
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_c23_certification import REROLL_RULES, _without
from tests.pipeline.rpg.test_falls_c24 import (
    Deciding,
    c24_index,
    fall,
    monk,
    wearing,
    wizard,
)

_DAMAGE = "play.damage_and_healing"
REACTION = ("glossary.reaction", "reaction")
#: One governing component per set (the fall's Prone, the massive-damage
#: death, a condition record, the Reaction), each changed by an override.
CHANGED = {
    "fall": ("glossary.falling", "prone_on_landing"),
    "fall_damage": (_DAMAGE, "massive_damage"),
    "condition": ("glossary.prone", None),
    "slow_fall_reaction": REACTION,
}


def _changed(part: tuple[str, str | None], **change: Any) -> AuthorityIndex:
    index = c24_index()
    record, component = part
    if component is None:  # the record's first component
        found = index.record(record)
        assert found is not None
        component = found.components[0].semantic_key
    return _with_component(
        index, record, component, **(change or {"supplied_by_override_id": "house"})
    )


def _on(hero: TurnCharacter, index: AuthorityIndex) -> TurnCharacter:
    return dataclasses.replace(hero, index=index)


def _refused(kind: RefusalKind, call: Any, *args: Any, **kw: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call(*args, **kw)
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def _encounter(hero: TurnCharacter, *, spent: bool = False) -> TurnCoordination:
    me = SubjectReference(kind="character", subject_id=hero.sheet_id)
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=me, total=9),),
        encounter_id=uuid4(),
    )
    return coordination.take_reaction(document, me)[0] if spent else document


def _facts(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)  # type: ignore[no-any-return]


# -- the pins -------------------------------------------------------------------


def test_every_fall_set_certifies_on_the_certified_release() -> None:
    index = c24_index()
    assert set(FALL_RULES) == set(FALL_FINGERPRINTS)
    for rules in FALL_RULES:
        certificate = certify_fall(index, rules)
        assert certificate == {
            "manifest_version": MANIFEST_VERSION,
            "adapter_version": ADAPTER_VERSION,
            "rules": rules,
            "package_uuid": str(CERTIFIED_RELEASE[0]),
            "release_version": CERTIFIED_RELEASE[1],
            "projection_uuid": str(CERTIFIED_RELEASE[2]),
            "override_set_uuid": str(index.binding.override_set_uuid),
            "fingerprint": FALL_FINGERPRINTS[rules],
        }


def test_the_sets_govern_what_the_fall_reads() -> None:
    """Recurrence protection: the damage procedure ``damage.py`` declares, the
    save procedure, every condition and every component of the fall's own
    record are governed; the Reaction only by Slow Fall's set."""
    index = c24_index()
    fall_set = set(fall_governing(index, "fall"))
    record = index.record("glossary.falling")
    assert record is not None
    assert fall_set == {
        ("glossary.falling", c.semantic_key) for c in record.components
    } | set(REROLL_RULES)
    damage = set(fall_governing(index, "fall_damage"))
    assert set(DAMAGE_PROCEDURE) <= damage and set(SAVE_PROCEDURE) <= damage
    assert {r for r, _ in damage} >= set(CONDITION_RECORDS)
    assert (_DAMAGE, "receiving_healing") in damage  # Relentless Rage's ceiling
    assert REACTION not in damage | fall_set
    assert set(fall_governing(index, "slow_fall_reaction")) == {REACTION}


@pytest.mark.parametrize("rules", sorted(FALL_RULES))
def test_an_override_of_a_governing_component_refuses_its_set(rules: str) -> None:
    changed = _changed(CHANGED[rules])
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_fall, changed, rules)
    for other in set(FALL_RULES) - {rules}:  # the other pins stand
        assert certify_fall(changed, other)["fingerprint"] == FALL_FINGERPRINTS[other]


def test_a_removed_governing_component_is_missing_authority() -> None:
    removed = _without(c24_index(), *CHANGED["fall_damage"])
    _refused(RefusalKind.MISSING_AUTHORITY, certify_fall, removed, "fall_damage")


def test_another_release_refuses_every_set() -> None:
    index = c24_index()
    stale = dataclasses.replace(
        index,
        binding=index.binding.model_copy(
            update={"mechanical_projection_uuid": uuid4()}
        ),
    )
    for rules in FALL_RULES:
        _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_fall, stale, rules)


# -- before the die: the guard, and the record's backstop -----------------------


@pytest.mark.parametrize("changed", ["fall", "fall_damage", "condition"])
def test_a_changed_damaging_fall_refuses_before_its_die_and_any_question(
    changed: str,
) -> None:
    hero = _on(monk(4), _changed(CHANGED[changed]))
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        falls.fall_preflight,
        hero,
        60,
        "6d6",
        prone=True,
    )
    dice = Deciding(falls.USE_SLOW_FALL)
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        falls.fall_record,
        fall(encounter=False),
        hero,
        gm_cheating=False,
        dice=dice,
    )
    assert dice.asked == []  # Slow Fall was never asked


@pytest.mark.parametrize("guarded", [True, False], ids=["guarded", "bypassed"])
def test_bypassing_the_fall_certification_lets_a_changed_rule_through(
    guarded: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The controlled negative (AC1): with :func:`certify_fall` bypassed, the
    changed massive-damage rule is no longer refused before the die."""
    if not guarded:
        monkeypatch.setattr(
            falls, "certify_fall", lambda _i, r: {"rules": r, "fingerprint": ""}
        )
    hero = _on(monk(3), _changed(CHANGED["fall_damage"]))
    if guarded:
        _refused(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            falls.fall_preflight,
            hero,
            30,
            "3d6",
            prone=True,
        )
    else:
        falls.fall_preflight(hero, 30, "3d6", prone=True)


def test_the_ring_reads_no_damage_rule_so_its_override_lands() -> None:
    """Over-refusal control: under the Ring nothing is taken, so a changed
    damage rule is not read; the fall's own rule still is."""
    for part in (CHANGED["fall_damage"], CHANGED["condition"]):
        hero = wearing(wizard(_changed(part)))
        falls.fall_preflight(hero, 30, "3d6", prone=True)
        record, _ = falls.fall_record(fall(30, 9), hero, gm_cheating=False)
        certificate = _facts(record)["certificate"]
        assert list(certificate["fingerprints"]) == ["fall"]
    # The fall's own rule and the reroll rules its die can take still are.
    for part in (CHANGED["fall"], REROLL_RULES[0]):
        hero = wearing(wizard(_changed(part)))
        _refused(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            falls.fall_preflight,
            hero,
            30,
            "3d6",
            prone=True,
        )
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        falls.fall_record,
        fall(30, 9),
        hero,
        gm_cheating=False,
    )


def test_an_unrelated_override_leaves_the_fall_landing() -> None:
    hero = _on(monk(3), _changed(("glossary.climbing", "difficult_climb")))
    falls.fall_preflight(hero, 30, "3d6", prone=True)
    record, _ = falls.fall_record(fall(30, 9, encounter=False), hero, gm_cheating=False)
    assert _facts(record)["damage"]["taken"] == 9


# -- Slow Fall's Reaction --------------------------------------------------------


def test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die() -> None:
    hero = _on(monk(4), _changed(REACTION))
    document = _encounter(hero)
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        falls.slow_fall_ready,
        hero,
        "6d6",
        True,
        lambda: (document, ()),
    )
    dice = Deciding(falls.USE_SLOW_FALL)
    _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        falls.fall_record,
        fall(encounter=True),
        hero,
        gm_cheating=False,
        dice=dice,
        coordination=document,
    )
    assert dice.asked == []


@pytest.mark.parametrize("spent", [False, True], ids=["unspent", "spent"])
def test_a_changed_reaction_is_not_read_outside_an_encounter_or_without_slow_fall(
    spent: bool,
) -> None:
    """Over-refusal controls: outside an encounter no Reaction is tracked, and
    a mover without Slow Fall reads none, in or out of one."""
    changed = _changed(REACTION)
    hero = _on(monk(4), changed)
    falls.slow_fall_ready(hero, "6d6", False)
    dice = Deciding(falls.USE_SLOW_FALL)
    record, _ = falls.fall_record(
        fall(encounter=False), hero, gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    assert len(dice.asked) == 1
    slow = _facts(record)["damage"]["slow_fall"]
    assert "rule:glossary.reaction" not in slow["authorities"]
    plain = _on(monk(3), changed)  # no Slow Fall below level 4
    document = _encounter(plain, spent=spent)
    falls.slow_fall_ready(plain, "6d6", True, lambda: (document, ()))
    falls.fall_record(
        fall(encounter=True), plain, gm_cheating=False, coordination=document
    )


# -- provenance and replay -------------------------------------------------------


def test_the_record_carries_the_certificate_of_every_set_it_read() -> None:
    hero = monk(4)
    document = _encounter(hero)
    record, _ = falls.fall_record(
        fall(encounter=True),
        hero,
        gm_cheating=False,
        dice=Deciding(falls.USE_SLOW_FALL),  # type: ignore[arg-type]
        coordination=document,
    )
    facts = _facts(record)
    index = c24_index()
    assert facts["certificate"] == {
        "manifest_version": MANIFEST_VERSION,
        "adapter_version": ADAPTER_VERSION,
        "package_uuid": str(CERTIFIED_RELEASE[0]),
        "release_version": CERTIFIED_RELEASE[1],
        "projection_uuid": str(CERTIFIED_RELEASE[2]),
        "override_set_uuid": str(index.binding.override_set_uuid),
        "fingerprints": {
            "fall": FALL_FINGERPRINTS["fall"],
            "fall_damage": FALL_FINGERPRINTS["fall_damage"],
        },
    }
    slow = facts["damage"]["slow_fall"]
    assert slow["result"] == "used" and slow["reaction"] == "spent"
    assert slow["authorities"]["rule:glossary.reaction"] == (
        FALL_FINGERPRINTS["slow_fall_reaction"]
    )
    # A spent Reaction offers nothing, and still records what it was judged on.
    spent, _ = falls.fall_record(
        fall(encounter=True),
        hero,
        gm_cheating=False,
        dice=Deciding(falls.USE_SLOW_FALL),  # type: ignore[arg-type]
        coordination=_encounter(hero, spent=True),
    )
    slow = _facts(spent)["damage"]["slow_fall"]
    assert slow["reason"] == "reaction_spent" and "rule:glossary.reaction" in (
        slow["authorities"]
    )


def test_a_replayed_fall_records_the_same_provenance() -> None:
    """The certificate is a function of the binding alone: resolving the same
    fall again (a sequence's resume, a retry) records it identically."""
    hero = monk(3)  # the same mover: a hit now names the character it hit
    first, _ = falls.fall_record(fall(encounter=False), hero, gm_cheating=False)
    again, _ = falls.fall_record(fall(encounter=False), hero, gm_cheating=False)
    assert first.modifiers_json == again.modifiers_json
    assert "certificate" in _facts(first)


def test_a_historical_fall_record_without_a_certificate_still_reads() -> None:
    """Records written before the pins carry no certificate; their Writer
    view and recognition read nothing of it."""
    hero = monk(3)
    record, view = falls.fall_record(fall(encounter=False), hero, gm_cheating=False)
    facts = _facts(record)
    del facts["certificate"]
    old = record.model_copy(update={"modifiers_json": json.dumps(facts)})
    assert falls.is_fall(old)
    assert falls.writer_view(old, hero.sheet_id) == view


def test_a_short_fall_rolls_nothing_and_certifies_nothing() -> None:
    hero = _on(monk(3), _changed(CHANGED["fall"]))
    short = dataclasses.replace(fall(5, 0), expression="", raw_rolls=())
    record, _ = falls.fall_record(short, hero, gm_cheating=False)
    assert "certificate" not in _facts(record)
