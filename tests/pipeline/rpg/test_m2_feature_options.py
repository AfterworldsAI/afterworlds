"""CRD Issue 15d (#231) M2: Hunter's Prey's standing option — its identity
under readiness (schema 40 ``feature_option_selection``), its record at gain
and by repair, and every way it fails closed.

On the selected release's recorded facts (the C28 candidate's, checked equal
by :mod:`tests.pipeline.rpg.c28_martial`); a binding that types no selection
(C27, in memory) admits nothing.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import ChoiceRecord, GrantSource, OptionChoice
from afterworlds.pipeline.rpg import advancement, feature_options, riders
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from afterworlds.services.dnd5e_state.validation import (
    feature_option_keys,
    validate_character,
)
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.c28_martial import _fact
from tests.pipeline.rpg.c28_pending import CANDIDATE, with_pending, without_families
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

HP, COMP = riders.HUNTERS_PREY, riders.PREY_COMPONENT


@pytest.fixture(scope="module")
def pending() -> Any:
    return c28_martial.martial_index(selected_index())


def _c27() -> Any:
    """A binding that types no feature option (as C27 did), in memory: the
    selected C28 records Hunter's Prey's selection itself."""
    return without_families(selected_index(), "feature_option_selection")


def _ranger(index: Any, subclass: str | None = "classes.ranger.hunter") -> Any:
    state = legal_character(
        index, "classes.ranger", 3, subclass=subclass, hit_die=DieSize.D10
    )
    return state.model_copy(
        update={
            "choices": tuple(
                c for c in state.choices or () if c.source.record_key != HP
            )
        }
    )


def _record(
    *options: str, component: str | None = COMP, schema: str = "x"
) -> ChoiceRecord:
    return ChoiceRecord(
        choice_id=f"{HP}:{component}",
        source=GrantSource(record_key=HP, component_key=component),
        schema_id=schema,
        selected=tuple(OptionChoice(option_key=o) for o in options),
    )


def _failures(index: Any, state: Any, *records: ChoiceRecord) -> list[str]:
    made = state.model_copy(update={"choices": (*(state.choices or ()), *records)})
    return [
        f"{f.code.value} {f.detail}"
        for f in validate_character(index, made)
        if f.path.startswith("choices")
    ]


def _chosen(index: Any, state: Any, option: str) -> Any:
    made, told = feature_options.chosen(
        index, state, (feature_options.key(HP, COMP, option),)
    )
    assert told == (f"Hunters Prey: {option.replace('_', ' ').title()} chosen",)
    return made


def test_the_typed_selection_names_its_sibling_options(pending: Any) -> None:
    assert feature_option_keys(pending, HP, COMP) == (
        "colossus_slayer",
        "horde_breaker",
    )
    assert riders.prey_options(pending) == (
        ("colossus_slayer", "horde_breaker"),
        ("short_rest", "long_rest"),
    )
    # C27 types none; a sibling component carries none of its own.
    assert feature_option_keys(_c27(), HP, COMP) == ()
    assert feature_option_keys(pending, HP, "colossus_slayer") == ()
    assert feature_option_keys(pending, HP, None) == ()


def test_a_gain_recorded_option_is_ready_and_read_by_play(pending: Any) -> None:
    state = _chosen(pending, _ranger(pending), "colossus_slayer")
    [record] = [c for c in state.choices if c.source.record_key == HP]
    assert (record.choice_id, record.source.component_key) == (f"{HP}:{COMP}", COMP)
    assert _failures(pending, state) == []
    assert riders.prey_option(state) == "colossus_slayer"


@pytest.mark.parametrize(
    ("records", "words"),
    [
        ((_record("giant_killer"),), "states no option 'giant_killer'"),
        ((_record("hunters_prey"),), "states no option 'hunters_prey'"),
        # Cross-component: a choice sourced at a sibling admits nothing.
        (
            (_record("horde_breaker", component="colossus_slayer"),),
            "states no option 'horde_breaker'",
        ),
        ((_record("colossus_slayer", component=None),), ""),
        # Ambiguous: two held, in one record or two.
        ((_record("colossus_slayer", "horde_breaker"),), "holds exactly one"),
        (
            (_record("colossus_slayer"), _record("horde_breaker")),
            "recorded more than once",
        ),
    ],
)
def test_readiness_admits_nothing_else(
    pending: Any, records: tuple[ChoiceRecord, ...], words: str
) -> None:
    from afterworlds.services.dnd5e_state.authority import component_schema_id

    schema = component_schema_id(pending.component(HP, COMP))
    fixed = tuple(
        (
            r.model_copy(update={"schema_id": schema})
            if r.source.component_key == COMP
            else r
        )
        for r in records
    )
    found = _failures(pending, _ranger(pending), *fixed)
    assert found and any(words in f for f in found), found


def _below(index: Any) -> Any:
    """A Hunter one level short of Hunter's Prey (gained at Ranger 3)."""
    state = _ranger(index)
    [cl] = state.classes
    return state.model_copy(update={"classes": (cl.model_copy(update={"level": 2}),)})


@pytest.mark.parametrize(
    "build",
    [
        lambda i: _ranger(i, None),  # no subclass
        _below,
        lambda i: legal_character(i, "classes.fighter", 3, hit_die=DieSize.D10),
    ],
    ids=["ranger-no-subclass", "hunter-level-2", "fighter"],
)
def test_readiness_refuses_an_option_for_an_unearned_feature(
    pending: Any, build: Any
) -> None:
    from afterworlds.services.dnd5e_state.authority import component_schema_id

    record = _record("colossus_slayer").model_copy(
        update={"schema_id": component_schema_id(pending.component(HP, COMP))}
    )
    found = _failures(pending, build(pending), record)
    assert any(
        f.startswith("inconsistent") and f"the sheet has not gained {HP}" in f
        for f in found
    ), found
    # Gained, the same record is ready.
    assert _failures(pending, _ranger(pending), record) == []


def test_a_creature_holds_no_feature_option(pending: Any) -> None:
    from afterworlds.services.dnd5e_state.authority import component_schema_id
    from afterworlds.services.dnd5e_state.validation import _unearned_options

    record = _record("colossus_slayer").model_copy(
        update={"schema_id": component_schema_id(pending.component(HP, COMP))}
    )
    [failure] = _unearned_options(pending, (record,), None)
    assert failure.code is FailureCode.INCONSISTENT


def test_c27_admits_no_option_and_the_gain_names_it_unrecorded() -> None:
    c27 = _c27()
    found = _failures(c27, _ranger(c27), _record("colossus_slayer"))
    assert any("states no option 'colossus_slayer'" in f for f in found)
    assert feature_options.unrecorded(c27, HP)
    assert feature_options.choices(c27, _ranger(c27)) == ()


def test_a_duplicated_or_malformed_selection_admits_nothing(pending: Any) -> None:
    twice = with_pending(pending, c28_martial.facts((HP, COMP)))
    assert feature_option_keys(twice, HP, COMP) == ()
    assert feature_options.unrecorded(twice, HP)
    for options in (
        ["colossus_slayer", "giant_killer"],  # not a sibling
        ["colossus_slayer", "colossus_slayer"],  # repeated
        ["hunters_prey"],  # itself
        [],
    ):
        odd = with_pending(
            _c27(),
            {
                (HP, COMP): [
                    _fact(
                        {
                            "family": "feature_option_selection",
                            "options": options,
                            "replace_on_finishing": ["short_rest"],
                        }
                    )
                ]
            },
        )
        assert feature_option_keys(odd, HP, COMP) == (), options


def test_the_sheet_offers_the_option_until_one_is_chosen(pending: Any) -> None:
    state = _ranger(pending)
    [offered] = feature_options.choices(pending, state)
    assert [o.key for o in offered.options] == [
        feature_options.key(HP, COMP, "colossus_slayer"),
        feature_options.key(HP, COMP, "horde_breaker"),
    ]
    assert not feature_options.unrecorded(pending, HP)
    made = _chosen(pending, state, "horde_breaker")
    assert feature_options.choices(pending, made) == ()
    # Nothing more is offered, so a second pick is refused; so is an invented
    # key or two for one feature.
    for keys in (
        (feature_options.key(HP, COMP, "colossus_slayer"),),
        (feature_options.key(HP, COMP, "giant_killer"),),
    ):
        with pytest.raises(InvalidStateError):
            feature_options.chosen(pending, made, keys)
    with pytest.raises(InvalidStateError) as raised:
        feature_options.chosen(
            pending,
            state,
            (
                feature_options.key(HP, COMP, "colossus_slayer"),
                feature_options.key(HP, COMP, "horde_breaker"),
            ),
        )
    assert raised.value.failures[0].code is FailureCode.INCONSISTENT
    # Not gained (another subclass): not offered.
    assert feature_options.choices(pending, _ranger(pending, None)) == ()


def test_the_subclass_pick_offers_it_with_the_pick(pending: Any) -> None:
    state = _ranger(pending, None)
    [ranger] = advancement.subclass_choices(pending, state)
    [hunter] = [o for o in ranger.options if o.subclass_key == "classes.ranger.hunter"]
    [offered] = hunter.feature_options
    assert {o.key for o in offered.options} == {
        feature_options.key(HP, COMP, "colossus_slayer"),
        feature_options.key(HP, COMP, "horde_breaker"),
    }
    assert not any(
        "Hunters Prey" in u or "Hunter's Prey" in u for u in hunter.unrecorded
    )
    # Picked together: the subclass first, then its option.
    picked, _, _ = advancement.subclass_chosen(pending, state, (hunter.key,))
    made = _chosen(pending, picked, "colossus_slayer")
    assert _failures(pending, made) == []
    # C27: named unrecorded, nothing offered.
    c27 = _c27()
    [c27_ranger] = advancement.subclass_choices(c27, _ranger(c27, None))
    [c27_hunter] = [
        o for o in c27_ranger.options if o.subclass_key == "classes.ranger.hunter"
    ]
    assert c27_hunter.feature_options == ()
    assert any("a feature option of your choice" in u for u in c27_hunter.unrecorded)
