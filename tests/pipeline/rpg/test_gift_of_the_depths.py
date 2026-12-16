"""#231 M1 (CRD Issue 15d AC2): Gift of the Depths' Swim Speed (C23 §6,
``.claude-pr/c23-scratch/interface.md``) for a Warlock whose sheet validly
records choosing it -- never for every Warlock, and never below Warlock 5
(classes.md:9036-9040, "_Prerequisite: Level 5+ Warlock_"), judged by a
refusal guard bound to the official component's prerequisite span.

The recorded, selected release (C23) is checked to carry exactly that one
fact; pinned C22, which types none, is the historical control. A pick whose
prerequisite can't be judged (overridden, stripped or drifted) holds the move
before it is priced.
"""

from __future__ import annotations

import dataclasses
from functools import lru_cache

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (
    DieSize,
    MovementMode,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    RecordChoice,
    SpeedGrant,
)
from afterworlds.models.enums import OverrideOriginEnum
from afterworlds.pipeline.rpg import spatial_turn
from afterworlds.pipeline.rpg import trait_legality as tl
from afterworlds.pipeline.rpg.invocations import (
    CATALOGUE,
    PREREQUISITES,
    held_invocations,
)
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from afterworlds.services.rules_authority.application import (
    AuthoredProse,
    EffectiveComponent,
    SourceProse,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import choice, index_for, legal_character

GIFT = "classes.warlock.eldritch_invocation_options.gift_of_the_depths"
FEATURE = ("classes.warlock.eldritch_invocations", "eldritch_invocations")
#: C23 §6, as minted.
SWIM = {
    "family": "speed_grant",
    "mode": "swim",
    "feet": None,
    "equal_to_speed": True,
    "chosen": None,
}


@lru_cache(maxsize=1)
def c22() -> AuthorityIndex:
    return index_for(
        load_accepted_inputs(
            COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
        )
    )


@lru_cache(maxsize=1)
def c23() -> AuthorityIndex:
    """The recorded, selected release, its Gift component checked to carry
    exactly C23's one Swim fact."""
    index = selected_index()
    component = index.component(GIFT, "gift_of_the_depths")
    assert component is not None
    assert [f.fact for f in component.facts] == [fact_from_payload(SWIM)]
    return index


def _picked(
    state: Dnd5eCharacterState, *keys: str, at: tuple[str, str] = FEATURE
) -> Dnd5eCharacterState:
    picks = choice(
        c23(), "invocations", *at, *(RecordChoice(record_key=k) for k in keys)
    )
    return state.model_copy(update={"choices": (*(state.choices or ()), picks)})


def _warlock(level: int = 5, *keys: str) -> Dnd5eCharacterState:
    state = legal_character(c23(), "classes.warlock", level)
    return _picked(state, *keys) if keys else state


def _barbarian_warlock(warlock: int) -> Dnd5eCharacterState:
    """A Barbarian 5 (Fast Movement +10) with *warlock* Warlock levels and the
    Gift."""
    barbarian = legal_character(c23(), "classes.barbarian", 5)
    warlock_levels = ClassLevel(
        class_record_key="classes.warlock", level=warlock, hit_die=DieSize.D8
    )
    return _picked(
        barbarian.model_copy(
            update={"classes": (*(barbarian.classes or ()), warlock_levels)}
        ),
        GIFT,
    )


def _priced(
    state: Dnd5eCharacterState, index: AuthorityIndex | None = None
) -> spatial_turn.MoverProfile:
    priced = spatial_turn.price_character(srd_character(state, index=index or c23()))
    assert priced is not None
    return priced[0]


def _refused(state: Dnd5eCharacterState, index: AuthorityIndex) -> FailureCode:
    """The pick grants nothing and is the one failure named. Refused on the
    character's level, the move prices without Swim Speed; unjudgeable (an
    override or a changed source), the move is held before it is priced."""
    assert GIFT not in held_invocations(index, state)
    profile = _priced(state, index)
    (failure,) = tl.failures(index, state)
    assert failure.path == "choices[invocations]"
    held = (
        spatial_turn.SPEED_OVERRIDDEN
        if failure.code is FailureCode.MISSING_AUTHORITY
        else None
    )
    assert (profile.held, profile.swim_ft) == (held, 0)
    return failure.code


def test_the_chosen_gift_swims_at_the_characters_speed() -> None:
    state = _warlock(5, GIFT)
    assert held_invocations(c23(), state) == {GIFT}
    profile = _priced(state)
    assert profile.held is None
    assert profile.swim_ft == profile.walk_ft == 30
    # Nothing to record: a relational Speed is never an omission.
    assert tl.failures(c23(), state) == ()
    assert tl.repaired(c23(), state) == (state, ())


def test_the_swim_speed_follows_an_increase() -> None:
    profile = _priced(_barbarian_warlock(5))
    assert profile.held is None
    assert profile.swim_ft == profile.walk_ft == 40


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_below_warlock_5_the_gift_is_refused_and_grants_nothing(level: int) -> None:
    state = _warlock(level, GIFT)
    assert _refused(state, c23()) is FailureCode.INCONSISTENT
    (failure,) = tl.failures(c23(), state)
    assert "Warlock level 5+" in failure.detail
    assert failure.detail.endswith(f"Warlock level {level}")
    # The prerequisite is the source's, not C23's typed fact: refused on C22 too.
    assert tl.failures(c22(), state) == (failure,)


def test_a_multiclass_character_below_warlock_5_is_refused() -> None:
    """Character level 6, Warlock level 1: the Warlock level decides."""
    state = _barbarian_warlock(1)
    assert _refused(state, c23()) is FailureCode.INCONSISTENT
    (failure,) = tl.failures(c23(), state)
    assert failure.detail.endswith("Warlock level 1")


def _others(n: int) -> tuple[str, ...]:
    return tuple(sorted(c23().members[CATALOGUE] - {GIFT}))[:n]


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: _warlock(5), id="warlock-without-the-pick"),
        pytest.param(
            lambda: _picked(legal_character(c23(), "classes.fighter", 5), GIFT),
            id="not-a-warlock",
        ),
        pytest.param(
            lambda: _warlock(5, GIFT, *_others(5)),
            id="more-picks-than-the-level-allows",
        ),
        pytest.param(
            lambda: _warlock(5, GIFT, GIFT),
            id="the-same-pick-twice",
        ),
        pytest.param(
            lambda: _picked(_warlock(5), GIFT, "feats.alert"),
            id="a-pick-outside-the-catalogue",
        ),
        pytest.param(
            lambda: _picked(
                _warlock(5),
                GIFT,
                at=("classes.warlock.eldritch_invocations", "prerequisites"),
            ),
            id="recorded-under-another-component",
        ),
    ],
)
def test_no_validated_pick_no_swim_speed(build) -> None:  # type: ignore[no-untyped-def]
    state = build()
    assert GIFT not in held_invocations(c23(), state)
    assert _priced(state).swim_ft == 0


def test_a_stale_schema_choice_holds_nothing() -> None:
    state = _warlock(5, GIFT)
    (picks,) = [c for c in state.choices or () if c.choice_id == "invocations"]
    stale = picks.model_copy(update={"schema_id": "stale"})
    state = state.model_copy(
        update={
            "choices": tuple(stale if c is picks else c for c in state.choices or ())
        }
    )
    assert held_invocations(c23(), state) == frozenset()


def test_recorded_c22_types_no_gift_swim_and_its_pick_holds_the_move() -> None:
    """The certified grant baseline expects C23's typed fact; C22 types none,
    so a chosen Gift fails closed rather than pricing without it."""
    state = _warlock(5, GIFT)
    profile = _priced(state, c22())
    assert (profile.held, profile.swim_ft) == (spatial_turn.SPEED_OVERRIDDEN, 0)
    assert tl.failures(c22(), state) == ()
    # Not chosen: C22 prices the move as before.
    assert _priced(_warlock(5), c22()).held is None


def _static(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    swim = SpeedGrant(
        mode=MovementMode.SWIM,
        feet=30,
        source=GrantSource(record_key=GIFT, component_key="gift_of_the_depths"),
    )
    return state.model_copy(update={"speeds": (*(state.speeds or ()), swim)})


def test_a_static_duplicate_is_named_for_removal_and_holds_the_move() -> None:
    state = _static(_warlock(5, GIFT))
    (finding,) = tl.findings(c23(), state)
    assert "equals the character's Speed" in finding.problem
    assert tl.repaired(c23(), state)[1] == ()  # nothing added back
    assert _priced(state).held == spatial_turn.SPEED_UNVALIDATED
    removed, _ = tl.edited(c23(), state, (tl.key(finding.grant),))
    assert tl.failures(c23(), removed) == ()


def test_a_swim_speed_citing_the_gift_without_the_pick_is_not_held() -> None:
    (detail,) = [f.detail for f in tl.failures(c23(), _static(_warlock(5)))]
    assert detail.endswith("which this character does not hold")


def test_an_override_of_the_gift_fails_the_guard_closed() -> None:
    ruled = dataclasses.replace(c23(), overridden=frozenset({GIFT}))
    assert _refused(_warlock(5, GIFT), ruled) is FailureCode.MISSING_AUTHORITY
    # Not chosen: the override is never read.
    assert _priced(_warlock(5), ruled).held is None
    assert tl.failures(ruled, _warlock(5)) == ()


_COMPONENT, _SPAN, _TEXT, _ = PREREQUISITES[GIFT]


def _with_text(text: str):  # type: ignore[no-untyped-def]
    """The prerequisite span resolved to *text*, ids unchanged."""
    return lambda c: _prose(
        c,
        lambda g: tuple(
            dataclasses.replace(p, text=text) if _is_span(p) else p for p in g
        ),
    )


def test_the_reviewed_text_resolved_on_the_span_keeps_the_guard_bound() -> None:
    assert held_invocations(_drifted(_with_text(_TEXT)), _warlock(5, GIFT)) == {GIFT}


def _drifted(change) -> AuthorityIndex:  # type: ignore[no-untyped-def]
    """C23 (the typed Swim fact still present) with the Gift's official
    component changed by *change*."""
    index = c23()
    records = dict(index.records)
    record = records[GIFT]
    records[GIFT] = dataclasses.replace(
        record,
        components=tuple(
            change(c) if c.semantic_key == _COMPONENT else c for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


def _prose(c: EffectiveComponent, edit) -> EffectiveComponent:  # type: ignore[no-untyped-def]
    return dataclasses.replace(c, governing_prose=edit(c.governing_prose))


def _is_span(p: object) -> bool:
    return isinstance(p, SourceProse) and (
        p.chunk_id,
        p.span_id,
        p.char_start,
        p.char_end,
    ) == tuple(_SPAN)


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(
            lambda c: _prose(c, lambda g: tuple(p for p in g if not _is_span(p))),
            id="prerequisite-span-gone",
        ),
        pytest.param(
            lambda c: _prose(
                c,
                lambda g: tuple(
                    (
                        dataclasses.replace(p, char_end=p.char_end + 1)
                        if _is_span(p)
                        else p
                    )
                    for p in g
                ),
            ),
            id="prerequisite-span-moved",
        ),
        pytest.param(
            _with_text("_Prerequisite: Level 9+ Warlock_"),
            id="same-ids-other-text",
        ),
        pytest.param(
            lambda c: _prose(
                c,
                lambda g: (
                    *g,
                    AuthoredProse(
                        text="_Prerequisite: Level 1+ Warlock_",
                        supplied_by_override_id="house",
                        supplied_by_origin=OverrideOriginEnum.HOUSE_RULE,
                    ),
                ),
            ),
            id="authored-prose-attached",
        ),
        pytest.param(
            lambda c: dataclasses.replace(c, supplied_by_override_id="house"),
            id="component-supplied-by-an-override",
        ),
    ],
)
def test_a_drifted_source_fails_the_guard_closed(change) -> None:  # type: ignore[no-untyped-def]
    """Independent of the typed grant: the fact stays, the pick is refused
    and its move held. Not chosen, the Gift is never read."""
    drifted = _drifted(change)
    assert drifted.component(GIFT, _COMPONENT) is not None
    assert _refused(_warlock(5, GIFT), drifted) is FailureCode.MISSING_AUTHORITY
    assert _priced(_warlock(5), drifted).held is None


def test_a_stripped_swim_fact_holds_a_chosen_gifts_move() -> None:
    """The selected release with the Gift's typed Swim fact removed (its
    prerequisite still bound): the pick is valid, but the move it changes is
    held rather than priced without it."""
    stripped = _drifted(lambda c: dataclasses.replace(c, facts=()))
    state = _warlock(5, GIFT)
    assert held_invocations(stripped, state) == {GIFT}
    profile = _priced(state, stripped)
    assert (profile.held, profile.swim_ft) == (spatial_turn.SPEED_OVERRIDDEN, 0)
    assert _priced(_warlock(5), stripped).held is None


def test_setup_and_revision_refuse_a_pick_below_warlock_5() -> None:
    stored = _warlock(4)
    proposed = _picked(stored, GIFT)
    # Setup judges tl.failures; a revision, rpg_sheet's judgment before writing.
    assert tl.failures(c23(), proposed)
    with pytest.raises(InvalidStateError) as refused:
        rpg_sheet._judge_revision(c23(), stored, proposed)
    assert [f.path for f in refused.value.failures] == ["choices[invocations]"]


def test_a_legal_pick_and_unrelated_revisions_are_not_refused() -> None:
    stored = _warlock(5)
    proposed = _picked(stored, GIFT)
    rpg_sheet._judge_revision(c23(), stored, proposed)
    rpg_sheet._judge_revision(
        c23(), proposed, proposed.model_copy(update={"heroic_inspiration": True})
    )


def test_a_stored_low_level_pick_is_never_newly_refused_and_level_5_holds_it() -> None:
    stored = _warlock(3, GIFT)
    unrelated = stored.model_copy(update={"heroic_inspiration": True})
    assert tl.revision_failures(c23(), stored, unrelated) == ()
    assert GIFT not in held_invocations(c23(), unrelated)
    leveled = stored.model_copy(
        update={
            "classes": (
                ClassLevel(
                    class_record_key="classes.warlock", level=5, hit_die=DieSize.D8
                ),
            )
        }
    )
    assert tl.failures(c23(), leveled) == ()
    assert held_invocations(c23(), leveled) == {GIFT}
