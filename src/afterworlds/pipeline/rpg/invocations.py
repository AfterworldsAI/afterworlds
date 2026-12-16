"""Eldritch Invocations a character holds by a validated recorded choice --
CRD Issue 15d AC2 (#231 M1).

An invocation's typed grants (C23: Gift of the Depths' Swim Speed) apply
only to a character whose sheet records choosing it, never to every Warlock.
The choice is validated on what the bound authority types:

* the character has Warlock levels that have gained Eldritch Invocations;
* the choice is made under the feature's own choice component, at that
  component's current schema;
* every selection is a distinct member of the invocation options catalogue;
* no more are chosen, across such choices, than the typed count at the
  Warlock level.

A choice that fails any of these holds nothing.

An invocation's own prerequisite is prose (C23). Where a reviewed one bears
on a grant (:data:`PREREQUISITES`), a narrow source-based refusal guard (AC1)
judges it: bound to the official component's exact prerequisite span, it
refuses a pick below the reviewed Warlock level, and refuses every pick when
that binding fails (an override touched the record, authored prose was
attached, or the span drifted). It never grants: a held invocation's grants
are its typed facts alone.
"""

from __future__ import annotations

from collections.abc import Iterator

from afterworlds.models.dnd5e_state import Dnd5eCharacterState, RecordChoice
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.errors import FailureCode, StateFailure
from afterworlds.services.rules_authority.application import SourceProse

__all__ = ["PREREQUISITES", "held_invocations", "prerequisite_failures"]

GIFT_OF_THE_DEPTHS = "classes.warlock.eldritch_invocation_options.gift_of_the_depths"
#: Reviewed source-qualified prerequisites (AC1 refusal guards): record ->
#: (official component, its prerequisite's governing span as chunk, span and
#: character range, the reviewed text, the reviewed minimum Warlock level).
#: The chunk id derives from the corpus package, itself from the source file's
#: hash, so any edit to the source changes it; a resolved ``text`` must match.
#: classes.md:9036-9040, "_Prerequisite: Level 5+ Warlock_".
PREREQUISITES: dict[str, tuple[str, tuple[str, str, int, int], str, int]] = {
    GIFT_OF_THE_DEPTHS: (
        "gift_of_the_depths",
        (
            "187eadaf-d42a-5c62-81a9-de22c8bfe3ef",
            "3a0c717d-bd82-53ad-b499-78afeb9e4c18",
            0,
            32,
        ),
        "_Prerequisite: Level 5+ Warlock_",
        5,
    ),
}

WARLOCK = "classes.warlock"
FEATURE = "classes.warlock.eldritch_invocations"
#: The component a pick is recorded under, and the per-level count's key.
COMPONENT = COUNT = "eldritch_invocations"
CATALOGUE = "classes.warlock.eldritch_invocation_options"


def _warlock_level(state: Dnd5eCharacterState) -> int:
    return sum(c.level for c in state.classes or () if c.class_record_key == WARLOCK)


def _recorded(state: Dnd5eCharacterState) -> Iterator[tuple[str, str]]:
    """(choice id, record) of each record picked under the feature."""
    for choice in state.choices or ():
        if (choice.source.record_key, choice.source.component_key) == (
            FEATURE,
            COMPONENT,
        ):
            for s in choice.selected:
                if isinstance(s, RecordChoice):
                    yield choice.choice_id, s.record_key


def _guard(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    record: str,
    path: str = "choices",
) -> StateFailure | None:
    """Why *record*'s reviewed prerequisite refuses it for *state*; ``None``
    when it is met or *record* has none reviewed."""
    if record not in PREREQUISITES:
        return None
    component, span, text, minimum = PREREQUISITES[record]
    found = index.component(record, component)
    bound = (
        found is not None
        and record not in index.overridden
        and found.supplied_by_override_id is None
        and all(isinstance(p, SourceProse) for p in found.governing_prose)
        and any(
            (p.chunk_id, p.span_id, p.char_start, p.char_end) == span
            and p.text in (None, text)
            for p in found.governing_prose
            if isinstance(p, SourceProse)
        )
    )
    if not bound:
        return StateFailure(
            FailureCode.MISSING_AUTHORITY,
            path,
            f"{record}'s prerequisite is not the reviewed source this guard is "
            "bound to (an override or a changed source), so the pick cannot be "
            "judged",
        )
    level = _warlock_level(state)
    if level < minimum:
        return StateFailure(
            FailureCode.INCONSISTENT,
            path,
            f"{record} has the prerequisite Warlock level {minimum}+ "
            f"(classes.md:9038); this character has Warlock level {level}",
        )
    return None


def prerequisite_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[tuple[str, StateFailure], ...]:
    """(identity, failure) for each recorded pick its reviewed prerequisite
    refuses: setup and revision refuse it before anything is stored."""
    out = []
    for choice_id, record in _recorded(state):
        failure = _guard(index, state, record, f"choices[{choice_id}]")
        if failure is not None:
            out.append((f"invocation:{choice_id}:{record}", failure))
    return tuple(out)


def held_invocations(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> frozenset[str]:
    """The invocation records *state* holds by a validated recorded choice
    whose reviewed prerequisite (if any) is met; empty when it records none or
    any recorded invocation choice fails."""
    level = _warlock_level(state)
    progression = index.progression(WARLOCK)
    allowed = max(
        (
            e.quantity or 0
            for e in progression
            if e.entitlement_key == COUNT and e.level <= level
        ),
        default=0,
    )
    gained = any(e.entitlement_key == FEATURE and e.level <= level for e in progression)
    component = index.component(FEATURE, COMPONENT)
    picks: list[str] = []
    for choice in state.choices or ():
        if (choice.source.record_key, choice.source.component_key) != (
            FEATURE,
            COMPONENT,
        ):
            continue
        if component is None or choice.schema_id != component_schema_id(component):
            return frozenset()
        for s in choice.selected:
            if not isinstance(s, RecordChoice) or not index.is_member(
                CATALOGUE, s.record_key
            ):
                return frozenset()
            picks.append(s.record_key)
    if not picks or not gained or len(set(picks)) != len(picks) or len(picks) > allowed:
        return frozenset()
    # The guard refuses before any grant: a refused pick is not held.
    return frozenset(p for p in picks if _guard(index, state, p) is None)
