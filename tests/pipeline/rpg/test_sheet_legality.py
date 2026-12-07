"""CRD Issue 15d, AC2 -- the Hit Point maximum's legality check.

Run on the selected binding (``real_index``, the recorded C13 successor),
whose own facts the check reads: ``c13`` is that reader's answer, checked
against the raw candidate. The first tests run on the superseded C12, loaded
natively: it states no Hit Point rule, so nothing is validated or changed
under it. No inventory row closes here.
"""

# ruff: noqa: F811 - the c13 fixture is imported, then requested by name
from __future__ import annotations

import dataclasses

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointGain,
    HitPoints,
    OriginSelection,
)
from afterworlds.pipeline.rpg import sheet_legality
from afterworlds.pipeline.rpg.sheet_legality import (
    HitPointRules,
    hit_point_failures,
    hit_point_rules,
    revision_failures,
)
from afterworlds.services.dnd5e_state.errors import FailureCode
from tests.pipeline.rpg.c13_rules import c12_index, c13  # noqa: F401 - fixture
from tests.pipeline.rpg.test_bounded_checks import _asi_state
from tests.services.dnd5e_state.builders import CLASSES, complete_character, real_index

FIGHTER = "classes.fighter"
WIZARD = "classes.wizard"
MAXIMUM = "hit_points.maximum"
GAINS = "hit_point_gains"
LEVEL_1 = HitPointGain(method="level_1")
FIXED = HitPointGain(method="fixed")


def rolled(roll: int) -> HitPointGain:
    return HitPointGain(method="rolled", roll=roll)


def sheet(
    class_key: str,
    die: DieSize,
    gains: tuple[HitPointGain, ...] | None,
    maximum: int,
    *,
    level: int | None = None,
    **update: object,
) -> Dnd5eCharacterState:
    """A complete character (Constitution 13, so +1) with this evidence."""
    base = complete_character(
        real_index(), class_key, level or len(gains or ()), hit_die=die
    )
    return base.model_copy(
        update={
            GAINS: gains,
            "hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0),
            **update,
        }
    )


def fighter(maximum: int = 26, **update: object) -> Dnd5eCharacterState:
    """Level 3: 10 + 1, a rolled 7 + 1, the fixed 6 + 1."""
    return sheet(FIGHTER, DieSize.D10, (LEVEL_1, rolled(7), FIXED), maximum, **update)


def codes(state: Dnd5eCharacterState) -> list[tuple[FailureCode, str]]:
    return [(f.code, f.path) for f in hit_point_failures(real_index(), state)]


# ---------------------------------------------------------------------------
# The superseded C12: nothing is stated, so nothing is validated or changed
# ---------------------------------------------------------------------------


def test_the_superseded_c12_states_no_hit_point_rule() -> None:
    assert hit_point_rules(c12_index()) is None
    (failure,) = hit_point_failures(c12_index(), fighter())
    assert (failure.code, failure.path) == (FailureCode.MISSING_AUTHORITY, MAXIMUM)


def test_on_the_superseded_c12_a_level_or_maximum_change_is_refused() -> None:
    index = c12_index()
    stored = sheet(FIGHTER, DieSize.D10, (LEVEL_1,), 11)
    advanced = sheet(FIGHTER, DieSize.D10, (LEVEL_1, FIXED), 18)
    invented = stored.model_copy(
        update={"hit_points": HitPoints(current=11, maximum=99, temporary=0)}
    )
    for proposed in (advanced, invented):
        (failure,) = revision_failures(index, stored, proposed)
        assert failure.code is FailureCode.MISSING_AUTHORITY
    # A revision that touches nothing the maximum is decided from goes on.
    unrelated = stored.model_copy(update={"heroic_inspiration": True})
    assert revision_failures(index, stored, unrelated) == ()


# ---------------------------------------------------------------------------
# Creation: a legal build, an invented maximum, an omitted grant
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("class_key", "die"), [(c[0], c[2]) for c in CLASSES], ids=[c[0] for c in CLASSES]
)
def test_every_class_level_1_maximum_is_its_stated_amount(
    c13: HitPointRules, class_key: str, die: DieSize
) -> None:
    legal = c13.level_1[class_key] + 1
    assert codes(sheet(class_key, die, (LEVEL_1,), legal)) == []
    (failure,) = hit_point_failures(
        real_index(), sheet(class_key, die, (LEVEL_1,), legal + 1)
    )
    assert failure.code is FailureCode.INCONSISTENT
    assert failure.detail.endswith(f"record {legal}")


def test_a_rolled_and_a_fixed_level_are_both_legal(c13: HitPointRules) -> None:
    assert codes(fighter()) == []
    assert codes(fighter(27)) == [(FailureCode.INCONSISTENT, MAXIMUM)]
    assert codes(fighter(25)) == [(FailureCode.INCONSISTENT, MAXIMUM)]


def test_current_temporary_and_reduced_hit_points_are_not_the_maximum(
    c13: HitPointRules,
) -> None:
    wounded = fighter(
        hit_points=HitPoints(current=-4, maximum=26, temporary=9, maximum_reduction=5)
    )
    assert codes(wounded) == []


def test_an_omitted_grant_is_detected_as_well_as_an_invented_one(
    c13: HitPointRules,
) -> None:
    dwarf = {"species": OriginSelection(record_key="character_origins.dwarf")}
    # Dwarven Toughness: 1, and 1 again for each of the two levels gained.
    assert codes(fighter(29, **dwarf)) == []
    (omitted,) = hit_point_failures(real_index(), fighter(26, **dwarf))
    assert "dwarven_toughness +1" in omitted.detail
    assert "dwarven_toughness +2" in omitted.detail
    assert omitted.detail.endswith("record 29")
    assert codes(fighter(29)) == [(FailureCode.INCONSISTENT, MAXIMUM)]


def test_a_second_class_gains_later_level_hit_points(c13: HitPointRules) -> None:
    both = {
        "classes": (
            ClassLevel(class_record_key=FIGHTER, level=1, hit_die=DieSize.D10),
            ClassLevel(class_record_key=WIZARD, level=1, hit_die=DieSize.D6),
        ),
        "level_history": (FIGHTER, WIZARD),
    }
    # Fighter's level 1 amount, then the Wizard's fixed amount: 11 + 5.
    multiclass = sheet(FIGHTER, DieSize.D10, (LEVEL_1, FIXED), 16, level=1, **both)
    assert codes(multiclass) == []
    again = multiclass.model_copy(update={GAINS: (LEVEL_1, LEVEL_1)})
    assert codes(again) == [(FailureCode.INCONSISTENT, f"{GAINS}[1]")]


def test_the_constitution_modifier_counts_at_every_level(c13: HitPointRules) -> None:
    base = complete_character(real_index(), WIZARD, 2).ability_scores
    assert base is not None
    sturdy = {"ability_scores": base.model_copy(update={"constitution": 16})}
    assert codes(sheet(WIZARD, DieSize.D6, (LEVEL_1, FIXED), 16, **sturdy)) == []
    # A later level adds at least 1, rolled or fixed (Owner Decision
    # 2026-12-07): 6 - 4, then the fixed 4 - 4, or a rolled 1 - 4, raised to 1.
    frail = {"ability_scores": base.model_copy(update={"constitution": 3})}
    for gain in (FIXED, rolled(1)):
        assert codes(sheet(WIZARD, DieSize.D6, (LEVEL_1, gain), 3, **frail)) == []
        (unfloored,) = hit_point_failures(
            real_index(), sheet(WIZARD, DieSize.D6, (LEVEL_1, gain), 2, **frail)
        )
        assert unfloored.code is FailureCode.INCONSISTENT
        assert unfloored.detail.endswith("record 3")
    # The level 1 amount has no minimum: 6 - 5.
    frailest = {"ability_scores": base.model_copy(update={"constitution": 1})}
    assert codes(sheet(WIZARD, DieSize.D6, (LEVEL_1,), 1, **frailest)) == []
    # An Ability Score Improvement to 15 at level 4 counts for all four levels.
    improved = _asi_state(4, (AbilityScore.CONSTITUTION, 2)).model_copy(
        update={
            GAINS: (LEVEL_1, FIXED, FIXED, FIXED),
            "hit_points": HitPoints(current=26, maximum=26, temporary=0),
        }
    )
    assert codes(improved) == []
    # Raised to the minimum and since increased: what it added is unrecorded.
    clamped = improved.model_copy(
        update={"ability_scores": base.model_copy(update={"constitution": 1})}
    )
    assert codes(clamped)[0] == (FailureCode.MISSING_STATE, f"{GAINS}[1]")


# ---------------------------------------------------------------------------
# Rejections and what is not established
# ---------------------------------------------------------------------------


def test_illegal_evidence_is_rejected(c13: HitPointRules) -> None:
    too_high = fighter(**{GAINS: (LEVEL_1, rolled(11), FIXED)})
    assert codes(too_high) == [(FailureCode.BOUND_EXCEEDED, f"{GAINS}[1]")]
    no_level_1 = fighter(**{GAINS: (rolled(7), rolled(7), FIXED)})
    assert codes(no_level_1) == [(FailureCode.INCONSISTENT, f"{GAINS}[0]")]
    d12 = (ClassLevel(class_record_key=FIGHTER, level=3, hit_die=DieSize.D12),)
    assert codes(fighter(classes=d12)) == [
        (FailureCode.INCONSISTENT, f"classes[{FIGHTER}]")
    ]


def test_missing_evidence_is_asked_for_not_guessed(c13: HitPointRules) -> None:
    (failure,) = hit_point_failures(real_index(), fighter(**{GAINS: None}))
    assert (failure.code, failure.path) == (FailureCode.MISSING_STATE, GAINS)
    assert f"level 1 {FIGHTER}: level_1" in failure.detail
    assert f"level 3 {FIGHTER}: the d10 result rolled, or fixed" in failure.detail


SORCERER = "classes.sorcerer"
DRACONIC = "classes.sorcerer.draconic_sorcery"
DICE = {FIGHTER: DieSize.D10, SORCERER: DieSize.D6, WIZARD: DieSize.D6}


def held(history: tuple[str, ...], species: str | None = None) -> int:
    """What the held increases add for a character who gained *history*'s
    levels at the fixed amounts (Constitution 13): the one maximum the real
    binding judges legal, less the levels' own amounts."""
    rules = hit_point_rules(real_index())
    assert rules is not None
    update: dict[str, object] = {
        "classes": tuple(
            ClassLevel(
                class_record_key=key,
                level=history.count(key),
                subclass_record_key=DRACONIC if key == SORCERER else None,
                hit_die=DICE[key],
            )
            for key in dict.fromkeys(history)
        ),
        "level_history": history,
    }
    if species is not None:
        update["species"] = OriginSelection(record_key=species)
    plain = rules.level_1[history[0]] + 1 + sum(rules.fixed[k] + 1 for k in history[1:])
    gains = (LEVEL_1, *(FIXED,) * (len(history) - 1))

    def at(maximum: int) -> Dnd5eCharacterState:
        return sheet(history[0], DICE[history[0]], gains, maximum, level=1, **update)

    (failure,) = hit_point_failures(real_index(), at(0))
    legal = int(failure.detail.rsplit(" ", 1)[1])
    assert codes(at(legal)) == []
    return legal - plain


def test_a_held_increase_counts_from_the_level_its_source_is_held(
    c13: HitPointRules,
) -> None:
    """Acquired-grant timing on the recorded binding, at the values the
    accepted packet states (``native-c13/README.md``)."""
    # Read from the feature's own accepted ``progression_entry``.
    assert {
        i.gained_at_class_level
        for i in c13.increases
        if i.record_key.startswith(DRACONIC)
    } == {3}
    F, W, S = FIGHTER, WIZARD, SORCERER
    dwarf = "character_origins.dwarf"
    # Dwarven Toughness, a species trait, is held from character level 1.
    assert [held((F, W, F, W, F)[:n], dwarf) for n in (1, 2, 5)] == [1, 2, 5]
    # Draconic Resilience: nothing before Sorcerer level 3, then 3 and 1 for
    # each Sorcerer level gained after it.
    assert [held((S,) * n) for n in range(1, 7)] == [0, 0, 3, 4, 5, 6]
    assert held((S, S, S, F, F, S)) == 4  # only Sorcerer levels count
    assert held((S, S, F, F, F)) == 0  # the feature is not yet gained


def test_an_unestablished_contributor_refuses_and_does_not_reject(
    c13: HitPointRules, monkeypatch: pytest.MonkeyPatch
) -> None:
    draconic = ClassLevel(
        class_record_key=SORCERER,
        level=3,
        subclass_record_key=DRACONIC,
        hit_die=DieSize.D6,
    )
    gains = (LEVEL_1, FIXED, FIXED)
    sorcerer = sheet(SORCERER, DieSize.D6, gains, 20, classes=(draconic,))
    assert codes(sorcerer) == []
    # A binding that states the increase but not the level its source is
    # gained at: not established, never guessed.
    untimed = dataclasses.replace(
        c13,
        increases=tuple(
            dataclasses.replace(i, gained_at_class_level=None) for i in c13.increases
        ),
    )
    with monkeypatch.context() as patch:
        patch.setattr(sheet_legality, "hit_point_rules", lambda index: untimed)
        (failure,) = hit_point_failures(real_index(), sorcerer)
    assert failure.code is FailureCode.MISSING_AUTHORITY
    assert "draconic_resilience" in failure.detail
    # A Constitution increase no typed source grants: the modifier is unknown.
    untyped = AbilityAdjustment(
        ability=AbilityScore.CONSTITUTION,
        amount=2,
        source=GrantSource(
            record_key="feats.alert", component_key="initiative_proficiency"
        ),
    )
    assert codes(fighter(ability_adjustments=(untyped,))) == [
        (FailureCode.MISSING_AUTHORITY, "ability_adjustments")
    ]


# ---------------------------------------------------------------------------
# Advancement and repair
# ---------------------------------------------------------------------------


def test_a_level_gained_must_carry_its_own_legal_gain(c13: HitPointRules) -> None:
    index = real_index()
    stored = sheet(FIGHTER, DieSize.D10, (LEVEL_1, rolled(3)), 15)
    advanced = sheet(FIGHTER, DieSize.D10, (LEVEL_1, rolled(3), FIXED), 22)
    assert revision_failures(index, stored, advanced) == ()
    unraised = advanced.model_copy(
        update={"hit_points": HitPoints(current=15, maximum=15, temporary=0)}
    )
    (failure,) = revision_failures(index, stored, unraised)
    assert (failure.code, failure.path) == (FailureCode.INCONSISTENT, MAXIMUM)


def test_recorded_levels_and_evidence_are_never_rewritten(c13: HitPointRules) -> None:
    index = real_index()
    stored = sheet(FIGHTER, DieSize.D10, (LEVEL_1, rolled(3)), 15)
    rerolled = sheet(FIGHTER, DieSize.D10, (LEVEL_1, rolled(10)), 22)
    (failure,) = revision_failures(index, stored, rerolled)
    assert (failure.code, failure.path) == (FailureCode.INCONSISTENT, GAINS)
    dropped = sheet(FIGHTER, DieSize.D10, (LEVEL_1,), 11)
    paths = {f.path for f in revision_failures(index, stored, dropped)}
    assert paths == {"level_history", GAINS}


def test_a_sheet_without_evidence_is_repaired_by_supplying_it(
    c13: HitPointRules,
) -> None:
    index = real_index()
    stored = sheet(FIGHTER, DieSize.D10, None, 15, level=2)
    # Not an affected operation: nothing the maximum is decided from moves.
    unrelated = stored.model_copy(update={"heroic_inspiration": True})
    assert revision_failures(index, stored, unrelated) == ()
    advanced = sheet(FIGHTER, DieSize.D10, None, 22, level=3)
    (failure,) = revision_failures(index, stored, advanced)
    assert (failure.code, failure.path) == (FailureCode.MISSING_STATE, GAINS)
    supplied = stored.model_copy(update={GAINS: (LEVEL_1, rolled(3))})
    assert revision_failures(index, stored, supplied) == ()
    mismatched = stored.model_copy(update={GAINS: (LEVEL_1, rolled(9))})
    (failure,) = revision_failures(index, stored, mismatched)
    assert failure.detail.endswith("record 21")
