"""CRD Issue 15d (#231) M2: Grappled and Frightened through the real attack
and check paths, on C27's shape of the two components (:func:`_c27`).

C27 types each component's Disadvantage with no qualifier:

* Grappled, *"against any target other than the grappler"* (rules-glossary.md:830);
* Frightened, *"while the source of fear is within line of sight"* (:820).

It marks both components ``mixed`` / ``contextual_applicability``, so every
consumer refuses before any die. Each witness pairs that guarded refusal with
the result the same paths give once the component is promoted to
``structured`` without the qualifier. That promoted result is wrong where the
source exempts the roll, so C28 must type the qualifier rather than promote.
C28 did: :func:`test_c28_records_both_qualifiers` closes the witness.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AdvantageFact,
    AdvantageState,
    ConditionKind,
    RollActor,
    RollContext,
)
from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg import capability
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg import test_bounded_checks as checks_t
from tests.pipeline.rpg import test_creature_attacks as creature_t
from tests.pipeline.rpg import test_weapon_attacks as attacks_t
from tests.services.dnd5e_state.builders import real_index

GRAPPLED = ("glossary.grappled", "attacks_affected")
FRIGHTENED = ("glossary.frightened", "ability_checks_and_attacks_affected")


@lru_cache(maxsize=1)
def _c27() -> AuthorityIndex:
    """C27's shape of these two components: C28 records their qualifiers
    (oracles README), so the recorded release with only those stripped."""
    from tests.pipeline.rpg.test_grapple import untyped

    return untyped(GRAPPLED, FRIGHTENED, qualifiers_only=True)


def _ref(subject: Any) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=subject.subject_id)


def _cond(kind: ConditionKind, referent: SubjectReference, n: int = 0) -> Any:
    return ConditionInstance(
        instance_id=f"w-{kind.value}-{n}",
        condition=kind,
        visibility=ConditionVisibility.VISIBLE,
        referent=referent,
    )


@lru_cache(maxsize=1)
def _promoted() -> AuthorityIndex:
    """C27 with only the two components' handling set to ``structured``:
    the same facts and no qualifier (the counterfactual C28 must avoid)."""
    index = _c27()
    records = dict(index.records)
    for record_key, component in (GRAPPLED, FRIGHTENED):
        record = records[record_key]
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(c, handling=ComponentHandling.STRUCTURED)
                    if c.semantic_key == component
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def _on(character: TurnCharacter, index: AuthorityIndex) -> TurnCharacter:
    return dataclasses.replace(character, index=index)


@pytest.fixture
def recertified(monkeypatch: pytest.MonkeyPatch) -> None:
    """Certify the counterfactual as if the adapter had been recertified on
    it. Conditions are governing records, so the promotion changes the
    fingerprint (see the certification witness below)."""
    original = capability.governing_fingerprint
    monkeypatch.setattr(
        capability,
        "governing_fingerprint",
        lambda _index, operation: original(real_index(), operation),
    )


def test_promotion_alone_is_refused_as_an_uncertified_governing_change() -> None:
    wolf = attacks_t._creature(hp=40)
    attacker, proposal = _grappled_attack((wolf,), wolf, _promoted())
    attacks_t._refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, attacker, wolf, proposal)


# ---------------------------------------------------------------------------
# C27 diagnostic: the actual typed shape
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "contexts"),
    [
        (GRAPPLED, {RollContext.ATTACK_ROLL}),
        (FRIGHTENED, {RollContext.ABILITY_CHECK, RollContext.ATTACK_ROLL}),
    ],
)
def test_c27_types_the_disadvantage_without_its_qualifier_and_holds_it_mixed(
    key: tuple[str, str], contexts: set[RollContext]
) -> None:
    component = _c27().component(*key)
    assert component is not None
    assert component.handling is ComponentHandling.MIXED
    assert component.applies_when is None
    assert all(ef.qualifier is None for ef in component.facts)
    facts = [ef.fact for ef in component.facts]
    assert all(
        isinstance(f, AdvantageFact)
        and f.state is AdvantageState.DISADVANTAGE
        and f.roll.actor is RollActor.SUBJECT
        and f.roll.ability is None
        for f in facts
    )
    assert {f.roll.context for f in facts} == contexts  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Grappled: attack rolls (weapon attack path; creature attacks share it)
# ---------------------------------------------------------------------------


def _grappled_attack(
    grapplers: tuple[Any, ...], target: Any, index: AuthorityIndex | None = None
) -> Any:
    attacker = attacks_t._attacker(
        attacks_t.CLUB,
        conditions=tuple(
            _cond(ConditionKind.GRAPPLED, _ref(g), n) for n, g in enumerate(grapplers)
        ),
    )
    return _on(attacker, index or _c27()), attacks_t._proposal(target)


def _attack_refusal(attacker: Any, target: Any, proposal: Any) -> AdjudicationRefusal:
    refusal = attacks_t._refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, attacker, target, proposal
    )
    assert "/".join(GRAPPLED) in refusal.detail
    return refusal


def _disadvantage(attacker: Any, target: Any, proposal: Any) -> list[str]:
    dice = attacks_t._dice((15, 4), (3,))
    record = attacks_t._run(attacker, target, proposal, dice)
    assert dice.calls[0] == "2d20kl1"
    sources: list[str] = json.loads(record.modifiers_json)["disadvantage_sources"]
    return sources


@pytest.mark.usefixtures("recertified")
def test_grappled_attacking_its_grappler_refuses_where_promotion_is_wrong() -> None:
    grappler = attacks_t._creature(hp=40)
    attacker, proposal = _grappled_attack((grappler,), grappler)
    _attack_refusal(attacker, grappler, proposal)
    # Promoted, the grappler's own attack takes Disadvantage, which the source
    # exempts ("other than the grappler"): the wrong result.
    promoted, _ = _grappled_attack((grappler,), grappler, _promoted())
    assert _disadvantage(promoted, grappler, proposal) == ["/".join(GRAPPLED)]


@pytest.mark.usefixtures("recertified")
def test_grappled_attacking_another_refuses_where_promotion_is_right() -> None:
    grappler, other = attacks_t._creature(hp=40), attacks_t._creature(hp=40)
    attacker, proposal = _grappled_attack((grappler,), other)
    _attack_refusal(attacker, other, proposal)
    promoted, _ = _grappled_attack((grappler,), other, _promoted())
    assert _disadvantage(promoted, other, proposal) == ["/".join(GRAPPLED)]


@pytest.mark.usefixtures("recertified")
def test_two_grapplers_refuse_and_promotion_cannot_tell_them_apart() -> None:
    """One condition, two grapplers ("A condition doesn't stack with
    itself", rules-glossary.md:495): which grappler exempts the attack is a
    reading the source leaves open, so neither result is decided here."""
    first, second = attacks_t._creature(hp=40), attacks_t._creature(hp=40)
    for target in (first, second):
        attacker, proposal = _grappled_attack((first, second), target)
        _attack_refusal(attacker, target, proposal)
        promoted, _ = _grappled_attack((first, second), target, _promoted())
        # Each instance applies alike, whoever the target is.
        assert set(_disadvantage(promoted, target, proposal)) == {"/".join(GRAPPLED)}


@pytest.mark.usefixtures("recertified")
def test_grappled_leaves_ability_checks_alone_on_both() -> None:
    grappler = attacks_t._creature()
    for index in (_c27(), _promoted()):
        state = checks_t._state(
            conditions=(_cond(ConditionKind.GRAPPLED, _ref(grappler)),)
        )
        character = _on(checks_t.srd_character(state), index)
        record, dice = checks_t._resolve(character, 10)
        dice.roll.assert_called_once_with("1d20")
        assert record.total == 9


# ---------------------------------------------------------------------------
# Frightened: ability checks (and Initiative, which reads the same code) and
# attack rolls. No proposal states the source's line of sight, so the
# in-sight and out-of-sight cases reach the code identically.
# ---------------------------------------------------------------------------


def _frightened_check(index: AuthorityIndex) -> TurnCharacter:
    source = attacks_t._creature()
    state = checks_t._state(conditions=(_cond(ConditionKind.FRIGHTENED, _ref(source)),))
    return _on(checks_t.srd_character(state), index)


@pytest.mark.usefixtures("recertified")
def test_frightened_check_refuses_with_no_line_of_sight_input() -> None:
    """No input states whether the fear source is in sight, so a seen and an
    unseen source reach this code identically: one case covers both."""
    refusal = checks_t._refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _frightened_check(_c27())
    )
    assert "frightened/ability_checks_and_attacks_affected" in refusal.detail
    # Promoted, the check takes Disadvantage either way: right in sight,
    # wrong out of sight ("while the source of fear is within line of sight").
    record, dice = checks_t._resolve(_frightened_check(_promoted()), 18, 4)
    dice.roll.assert_called_once_with("2d20kl1")
    assert json.loads(record.modifiers_json)["disadvantage_sources"] == [
        "/".join(FRIGHTENED)
    ]


@pytest.mark.usefixtures("recertified")
@pytest.mark.parametrize("source_is_target", [True, False])
def test_frightened_attack_refuses_and_promotion_ignores_sight(
    source_is_target: bool,
) -> None:
    source, other = attacks_t._creature(hp=40), attacks_t._creature(hp=40)
    target = source if source_is_target else other

    def frightened(index: AuthorityIndex) -> Any:
        attacker = attacks_t._attacker(
            attacks_t.CLUB, conditions=(_cond(ConditionKind.FRIGHTENED, _ref(source)),)
        )
        return _on(attacker, index)

    proposal = attacks_t._proposal(target)
    refusal = attacks_t._refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, frightened(_c27()), target, proposal
    )
    assert "/".join(FRIGHTENED) in refusal.detail
    assert _disadvantage(frightened(_promoted()), target, proposal) == [
        "/".join(FRIGHTENED)
    ]


@pytest.mark.usefixtures("recertified")
@pytest.mark.parametrize("bites_its_grappler", [True, False])
def test_a_grappled_creature_attack_refuses_through_the_shared_path(
    bites_its_grappler: bool,
) -> None:
    """The creature attack path reads conditions through the same
    ``attacks._conditions``: a Grappled wolf's Bite refuses before any die,
    whether it bites its grappler or another."""
    grappler = creature_t._medium_wizard()
    other = creature_t._medium_wizard()
    held = SubjectReference(kind="character", subject_id=grappler.subject_id)
    wolf = attacks_t._creature(hp=40)
    state = wolf.stored.state.model_copy(
        update={"conditions": (_cond(ConditionKind.GRAPPLED, held),)}
    )
    wolf = dataclasses.replace(
        wolf, stored=dataclasses.replace(wolf.stored, state=state), index=_c27()
    )
    target = grappler if bites_its_grappler else other
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        creature_t._resolve(
            creature_t._bite(wolf, target), target, creature_t._subjects(wolf), dice
        )
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY, caught.value
    assert "/".join(GRAPPLED) in caught.value.detail


def test_poisoned_control_the_same_fact_shape_structured_applies() -> None:
    """Poisoned types the same two facts and is ``structured``: the gate that
    holds Frightened is its handling, not a missing fact."""
    component = real_index().component(
        "glossary.poisoned", "ability_checks_and_attacks_affected"
    )
    assert component is not None
    assert component.handling is ComponentHandling.STRUCTURED
    wolf = attacks_t._creature(hp=40)
    attacker = attacks_t._attacker(
        attacks_t.CLUB, conditions=(attacks_t._condition("poisoned"),)
    )
    assert _disadvantage(attacker, wolf, attacks_t._proposal(wolf)) == [
        "glossary.poisoned/ability_checks_and_attacks_affected"
    ]


def test_c28_records_both_qualifiers() -> None:
    """The witness's conclusion, recorded: each Disadvantage now carries its
    qualifier on the selected release."""
    for key in (GRAPPLED, FRIGHTENED):
        component = real_index().component(*key)
        assert component is not None
        assert component.facts and all(ef.qualifier for ef in component.facts)
