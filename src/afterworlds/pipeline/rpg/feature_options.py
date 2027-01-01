"""Standing feature options on the sheet -- CRD Issue 15d (#231) M2.

A feature whose component types one schema 40 ``feature_option_selection``
(Hunter's Prey, ``classes.md``:6744: *"You gain one of the following feature
options of your choice."*) is held with exactly one of its sibling-component
options, recorded as a ``ChoiceRecord`` sourced at that component with one
``OptionChoice`` (the identity :func:`.validation.feature_option_keys`
admits). The choice is made when the feature is gained: offered with the
subclass that brings it, and on the sheet afterwards (repair) while none is
recorded. Nothing is chosen for the player; an unmade choice is offered,
never a failure (until then neither option applies; play's Hunter's Prey
refuses by name). Replacing the option on a rest is :mod:`.rest`'s.
"""

from __future__ import annotations

from collections.abc import Iterator

from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    Dnd5eCharacterState,
    GrantSource,
    OptionChoice,
)
from afterworlds.pipeline.rpg import martial
from afterworlds.pipeline.rpg.mastery_legality import Choice, Option
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from afterworlds.services.dnd5e_state.validation import feature_option_keys

__all__ = ["PREFIX", "choices", "chosen", "key", "unrecorded"]

#: Repair ``choose`` keys: ``feature_option:<record>:<component>:<option>``.
PREFIX = "feature_option:"


def _title(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ").title()


def _features(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Iterator[tuple[str, str, tuple[str, ...]]]:
    """Each gained feature component typing a standing option selection."""
    seen: set[str] = set()
    for cl in state.classes or ():
        records = [e.entitlement_key for e in index.progression(cl.class_record_key)]
        if cl.subclass_record_key:
            records += list(index.members.get(cl.subclass_record_key, ()))
        for record in records:
            found = index.record(record)
            if record in seen or found is None:
                continue
            seen.add(record)
            for c in found.components:
                keys = feature_option_keys(index, record, c.semantic_key)
                if keys and martial.class_level(index, state, record) is not None:
                    yield record, c.semantic_key, keys


def _recorded(state: Dnd5eCharacterState, record: str, component: str) -> bool:
    return any(
        (c.source.record_key, c.source.component_key) == (record, component)
        for c in state.choices or ()
    )


def key(record: str, component: str, option: str) -> str:
    return f"{PREFIX}{record}:{component}:{option}"


def choices(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Choice, ...]:
    """The standing options each gained feature still has the player choose."""
    return tuple(
        Choice(
            source=_title(record),
            kind="feature option",
            remaining=1,
            options=tuple(Option(key(record, comp, o), _title(o)) for o in keys),
        )
        for record, comp, keys in _features(index, state)
        if not _recorded(state, record, comp)
    )


def unrecorded(index: AuthorityIndex, feature: str) -> bool:
    """Whether *feature* states a standing option the sheet cannot record
    under this binding (no typed selection): the gain names it unrecorded."""
    found = index.record(feature)
    return found is None or not any(
        feature_option_keys(index, feature, c.semantic_key) for c in found.components
    )


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "choices", detail),)
    )


def chosen(
    index: AuthorityIndex, state: Dnd5eCharacterState, keys: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with each picked option (keys of :func:`choices`) recorded,
    and what changed. A key not offered, or two for one feature, is refused
    and nothing is done."""
    if not keys:
        return state, ()
    offered = {o.key: o for c in choices(index, state) for o in c.options}
    if any(k not in offered for k in keys):
        raise _refuse("a feature option named is not one the sheet offers")
    picks = [k[len(PREFIX) :].split(":") for k in keys]
    if len({(r, c) for r, c, _ in picks}) != len(picks):
        raise _refuse("one option is chosen for each feature")
    told: list[str] = []
    added: list[ChoiceRecord] = []
    for record, comp, option in picks:
        component = index.component(record, comp)
        assert component is not None  # noqa: S101 — offered from it
        added.append(
            ChoiceRecord(
                choice_id=f"{record}:{comp}",
                source=GrantSource(record_key=record, component_key=comp),
                schema_id=component_schema_id(component),
                selected=(OptionChoice(option_key=option),),
            )
        )
        told.append(f"{_title(record)}: {_title(option)} chosen")
    update = {"choices": (*(state.choices or ()), *added)}
    return state.model_copy(update=update), tuple(told)
