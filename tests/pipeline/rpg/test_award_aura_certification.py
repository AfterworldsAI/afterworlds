"""#231 M1 (CRD Issue 15d): certification of the GameMaster's Heroic
Inspiration award and the boundary of the Paladin aura and Mindless Rage
reads (``review-15d-m1/m1-c25-cert/``).

The award is a code-owned record under no manifest operation, so its two
shared rules are pinned and certified as a fall's are
(``capability.AWARD_RULES``, :func:`certify_award`): an override of either
refuses, a removed one is missing authority, another release refuses, and an
override of a rule it does not read leaves it certified. The pin is C25's,
which types the award (C24's untyped value is in ``m1-c25-cert/recert/``).

The aura and Mindless Rage features are per-subject class-feature records in
no shared governing set, so their admission is the shared subject rule,
:func:`certify_template`, per read (:func:`.auras.executable`), never a pin:
one not certified is not executed, and the holds that refuse an unexecuted
feature refuse it wherever it could change the outcome, before any die or
effect. The release is certified once, by the operation (``certify``; the
superseded C24 binding is refused in ``test_certification``), not again by
each reader. All on recorded C25 (``real_index()``).
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.pipeline.rpg import auras, inspiration, saves
from afterworlds.pipeline.rpg.capability import (
    ADAPTER_VERSION,
    AWARD_FINGERPRINT,
    AWARD_RULES,
    CERTIFIED_RELEASE,
    FALL_FINGERPRINTS,
    FALL_RULES,
    MANIFEST,
    MANIFEST_VERSION,
    AdjudicationRefusal,
    CapabilityStatus,
    RefusalKind,
    _governing,
    certify_award,
    certify_fall,
    fall_governing,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.test_bounded_checks import _with_component
from tests.pipeline.rpg.test_c23_certification import _without
from tests.services.dnd5e_state.builders import real_index


def _refused(kind: RefusalKind, call: Any, *args: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        call(*args)
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def _overridden(record: str, component: str) -> AuthorityIndex:
    return _with_component(
        real_index(), record, component, supplied_by_override_id="house-rule"
    )


# -- the award's pinned set ------------------------------------------------------


def test_the_award_set_certifies_on_the_certified_release() -> None:
    index = real_index()
    assert certify_award(index) == {
        "manifest_version": MANIFEST_VERSION,
        "adapter_version": ADAPTER_VERSION,
        "rules": "heroic_inspiration_award",
        "package_uuid": str(CERTIFIED_RELEASE[0]),
        "release_version": CERTIFIED_RELEASE[1],
        "projection_uuid": str(CERTIFIED_RELEASE[2]),
        "override_set_uuid": str(index.binding.override_set_uuid),
        "fingerprint": AWARD_FINGERPRINT,
    }


def test_the_award_set_governs_what_the_award_reads() -> None:
    """Recurrence protection: the pin is exactly the award reader's two
    components (the award and the limit of one)."""
    assert set(AWARD_RULES) == {inspiration._GAINING, inspiration._LIMIT}


@pytest.mark.parametrize("part", AWARD_RULES, ids=lambda p: p[1])
def test_an_override_of_an_award_rule_refuses_and_the_fall_pins_stand(
    part: tuple[str, str],
) -> None:
    changed = _overridden(*part)
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_award, changed)
    for rules in FALL_RULES:
        assert certify_fall(changed, rules)["fingerprint"] == FALL_FINGERPRINTS[rules]


@pytest.mark.parametrize("part", AWARD_RULES, ids=lambda p: p[1])
def test_a_removed_award_rule_is_missing_authority(part: tuple[str, str]) -> None:
    _refused(
        RefusalKind.MISSING_AUTHORITY, certify_award, _without(real_index(), *part)
    )


def test_another_release_refuses_the_award() -> None:
    index = real_index()
    stale = dataclasses.replace(
        index,
        binding=index.binding.model_copy(
            update={"mechanical_projection_uuid": uuid4()}
        ),
    )
    detail = _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_award, stale)
    assert "Heroic Inspiration award" in detail


def test_an_override_of_a_rule_the_award_does_not_read_leaves_it_certified() -> None:
    """Over-refusal control: the reroll the award later offers is every
    operation's rule, not the award's."""
    changed = _overridden("play.d20_tests", "heroic_inspiration")
    assert certify_award(changed)["fingerprint"] == AWARD_FINGERPRINT


def test_the_refactored_fall_certificate_keeps_its_message() -> None:
    """``certify_fall`` now shares the pinned-set helper; its refusal text is
    unchanged."""
    changed = _overridden("glossary.falling", "prone_on_landing")
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, certify_fall, changed, "fall"
    )
    assert detail.startswith("a fall's fall rules differ from the authority")


# -- the auras and Mindless Rage: per-subject admission, no pin -------------------


def test_no_shared_set_governs_an_aura_or_mindless_rage_record() -> None:
    """Recurrence protection: the features :mod:`.auras` executes are read per
    subject (``certify_template``), so no operation, fall or award set may
    govern them; a change of that boundary must re-pin deliberately."""
    index = real_index()
    shared: set[str] = {r for r, _ in AWARD_RULES}
    for operation, capability in MANIFEST.items():
        if capability.status is CapabilityStatus.EXECUTABLE:
            shared |= {r for r, _ in _governing(index, operation)}
    for rules in FALL_RULES:
        shared |= {r for r, _ in fall_governing(index, rules)}
    assert not shared & set(auras.SHAPES)


_PALADIN, _DEVOTION = "classes.paladin", "classes.paladin.oath_of_devotion"
_ALL_PALADIN = frozenset({auras.PROTECTION, auras.COURAGE, auras.DEVOTION})


def _paladin(level: int, index: AuthorityIndex | None = None, **kw: Any) -> Any:
    from tests.pipeline.rpg.test_auras import _pc

    return _pc(_PALADIN, level, _DEVOTION, index=index or real_index(), **kw)


def _berserker(index: AuthorityIndex | None = None, **kw: Any) -> Any:
    from tests.pipeline.rpg.test_auras import _berserker_6

    return _berserker_6(index or real_index(), **kw)


def _feature_overridden(feature: str) -> AuthorityIndex:
    """An override that keeps *feature*'s exact payload: only its provenance
    says it is not the certified authority."""
    return _overridden(feature, auras.SHAPES[feature][0])


def _wisdom(subject: Any, imposes: frozenset[Any] = frozenset()) -> Any:
    return saves.prepare(subject, AbilityScore.WISDOM, 15, "t", imposes)


def test_recorded_c25_is_the_certified_release_and_executes_every_feature() -> None:
    index = real_index()
    b = index.binding
    assert (
        b.package_uuid,
        b.release_version,
        b.mechanical_projection_uuid,
    ) == CERTIFIED_RELEASE
    assert auras.executable(_paladin(18, charisma=16)) == _ALL_PALADIN
    assert auras.executable(_berserker(raging=True)) == {auras.MINDLESS_RAGE}
    assert _wisdom(_paladin(18, charisma=16)).breakdown["aura_of_protection"] == 3


@pytest.mark.parametrize(
    ("feature", "left"),
    [
        (auras.PROTECTION, frozenset()),  # Courage and Devotion ride on it
        (auras.EXPANSION, frozenset()),  # its reach at 18 is unproven
        (auras.COURAGE, _ALL_PALADIN - {auras.COURAGE}),
        (auras.DEVOTION, _ALL_PALADIN - {auras.DEVOTION}),
    ],
    ids=lambda v: v.rsplit(".", 1)[-1] if isinstance(v, str) else None,
)
def test_an_overridden_aura_is_not_executed(feature: str, left: frozenset[str]) -> None:
    """The exact payload, but supplied by an override: not executed, and only
    what rides on it goes with it (Courage and Devotion are independent)."""
    assert auras.executable(_paladin(18, _feature_overridden(feature))) == left


def test_an_overridden_record_and_a_removed_component_are_not_executed() -> None:
    index = real_index()
    whole = dataclasses.replace(index, overridden=index.overridden | {auras.COURAGE})
    assert auras.executable(_paladin(18, whole)) == _ALL_PALADIN - {auras.COURAGE}
    removed = _without(index, auras.PROTECTION, auras.SHAPES[auras.PROTECTION][0])
    assert auras.executable(_paladin(18, removed)) == frozenset()


def test_an_override_that_reshapes_an_aura_is_not_executed_rather_than_named() -> None:
    """Malformed by an override: not this authority's shape to refuse, so it
    is dropped like any override (and the holds refuse it where relevant);
    malformed with no override still refuses by name (``test_auras``)."""
    from afterworlds.ingestion.mechanical.representation import (
        ProgressionEntryFact,
    )

    feature = auras.PROTECTION
    component = auras.SHAPES[feature][0]
    [comp] = [
        c
        for c in real_index().records[feature].components
        if c.semantic_key == component
    ]
    [dropped, *_] = [
        f for f in comp.facts if not isinstance(f.fact, ProgressionEntryFact)
    ]
    malformed = _with_component(
        real_index(),
        feature,
        component,
        facts=tuple(f for f in comp.facts if f is not dropped),
    )
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, auras.executable, _paladin(18, malformed)
    )
    reshaped = _with_component(
        malformed, feature, component, supplied_by_override_id="x"
    )
    assert auras.executable(_paladin(18, reshaped)) == frozenset()


def test_an_overridden_protection_refuses_the_save_before_any_die() -> None:
    """The holder's own save refuses. A covered ally's adds nothing: the
    service never covers it, since naming that holder refuses first
    (:func:`.bystanders.check_auras`, below)."""
    changed = _feature_overridden(auras.PROTECTION)
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _wisdom, _paladin(6, changed, charisma=16)
    )
    from tests.pipeline.rpg.test_auras import _pc

    wizard = _pc("classes.wizard", 3, index=real_index())
    holder = _paladin(6, changed, charisma=16)
    assert (
        "aura_of_protection"
        not in _wisdom(dataclasses.replace(wizard, aura_cover=(holder,))).breakdown
    )


@pytest.mark.parametrize(
    ("feature", "level", "condition"),
    [
        (auras.COURAGE, 10, "frightened"),
        (auras.DEVOTION, 7, "charmed"),
    ],
    ids=["courage", "devotion"],
)
def test_an_overridden_immunity_aura_refuses_its_no_save_condition(
    feature: str, level: int, condition: str
) -> None:
    """A non-damaging condition with no save: Immunity is neither granted
    nor ignored; the held feature refuses by name."""
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg.defense import condition_immune

    kind = ConditionKind(condition)
    assert condition_immune(_paladin(level), kind)
    overridden = _paladin(level, _feature_overridden(feature))
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, condition_immune, overridden, kind
    )
    assert feature.rsplit(".", 1)[-1] in detail


def test_an_overridden_courage_never_suppresses_an_allys_frightened() -> None:
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg.conditions import effective
    from tests.pipeline.rpg.test_auras import _pc

    index = real_index()
    scared = _pc(
        "classes.fighter", 3, index=index, conditions=(ConditionKind.FRIGHTENED,)
    )
    good = dataclasses.replace(scared, aura_cover=(_paladin(10),))
    assert effective(good, index) == ()
    bad = dataclasses.replace(
        scared, aura_cover=(_paladin(10, _feature_overridden(auras.COURAGE)),)
    )
    assert {e.condition for e in effective(bad, index)} == {ConditionKind.FRIGHTENED}


def test_a_named_holders_overridden_aura_refuses_the_ally_check() -> None:
    from afterworlds.pipeline.rpg import bystanders
    from tests.pipeline.rpg.test_auras import _key, _pc
    from tests.pipeline.rpg.test_creature_attacks import _ref

    wizard = _pc("classes.wizard", 3, index=real_index())
    good = _paladin(10)
    bystanders.check_auras([good], [_key(wizard)], (_ref(good),))
    for feature in (auras.PROTECTION, auras.COURAGE):
        bad = _paladin(10, _feature_overridden(feature))
        detail = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            bystanders.check_auras,
            [bad],
            [_key(wizard)],
            (_ref(bad),),
        )
        assert feature in detail


def test_an_overridden_mindless_rage_refuses_immunity_and_entry() -> None:
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg.defense import condition_immune

    changed = _feature_overridden(auras.MINDLESS_RAGE)
    assert condition_immune(_berserker(raging=True), ConditionKind.CHARMED)
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        condition_immune,
        _berserker(changed, raging=True),
        ConditionKind.CHARMED,
    )
    both = (ConditionKind.CHARMED, ConditionKind.FRIGHTENED)
    assert len(auras.mindless_entry(_berserker(raging=False, conditions=both))) == 2
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        auras.mindless_entry,
        _berserker(changed, raging=False, conditions=both),
    )
    assert "mindless_rage" in detail
    # Nothing recorded to end: nothing to refuse.
    assert auras.mindless_entry(_berserker(changed, raging=False)) == ()


def test_relentless_rages_save_takes_no_overridden_covering_aura() -> None:
    """Relentless Rage's save (the 0-Hit-Point dependency): a covering
    holder's uncertified Aura of Protection adds nothing (the service's
    named-holder check refuses it before the bite; the fall path refuses any
    placed holder by what it holds, ``bystanders.fall_auras``)."""
    from tests.pipeline.rpg.test_relentless_persistent_rage import (
        _Decider,
        _drop,
        _raging,
    )

    barbarian = _raging(11)
    good = _drop(
        dataclasses.replace(barbarian, aura_cover=(_paladin(6, charisma=16),)),
        _Decider("relentless_rage", 5),
    )
    assert "aura_of_protection" in json.dumps(good.relentless["save"])
    holder = _paladin(6, _feature_overridden(auras.PROTECTION), charisma=16)
    bad = _drop(
        dataclasses.replace(barbarian, aura_cover=(holder,)),
        _Decider("relentless_rage", 5),
    )
    assert "aura_of_protection" not in json.dumps(bad.relentless["save"])


# -- over-refusal controls ------------------------------------------------------


def test_an_unrelated_override_leaves_every_aura_executed() -> None:
    changed = _overridden("play.d20_tests", "heroic_inspiration")
    assert auras.executable(_paladin(18, changed)) == _ALL_PALADIN
    assert (
        _wisdom(_paladin(18, changed, charisma=16)).breakdown["aura_of_protection"] == 3
    )


def test_an_overridden_courage_leaves_a_save_it_cannot_change() -> None:
    """A Paladin 18's Wisdom save against nothing Courage touches keeps its
    Protection bonus; an overridden Expansion at 17 (not yet held) changes
    nothing."""
    courage = _paladin(18, _feature_overridden(auras.COURAGE), charisma=16)
    assert _wisdom(courage).breakdown["aura_of_protection"] == 3
    expansion = _paladin(17, _feature_overridden(auras.EXPANSION), charisma=16)
    assert auras.executable(expansion) == _ALL_PALADIN
    assert _wisdom(expansion).breakdown["aura_of_protection"] == 3
