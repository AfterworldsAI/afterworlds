"""Base Armor Class legality -- CRD Issue 15d, acceptance criterion 2.

The sheet stores no Armor Class number: play computes it from the bound
authority and the sheet (``defense.armor_class``; ADR-0003 is not changed).
What the sheet stores is which base calculation the character uses
(``base_armor_class``; ``playing-the-game.md`` "Only One Base AC": the
player's choice). CRD Issue 2b checks only that a cited source exists; this
module judges that the recorded choice is one the character has:

* none recorded, or the ordinary base (``source`` ``None``): legal;
* a class feature the character has gained whose cited component types one
  ``UnarmoredArmorClassFact`` (Barbarian or Monk Unarmored Defense, Draconic
  Resilience under C22; any alternative a successor types): legal, whether
  or not armor or a Shield lets it apply on a given turn (play's);
* a class feature the character has gained whose base AC the binding does
  not type (Monk Unarmored Defense or Draconic Resilience under C21, or an
  override that removed a fact): cannot be judged, so refused by name, never
  taken as permission;
* anything else (a class level or subclass not held, a component of the
  feature other than the typed one, a feat, a spell, an item): invented.

The player owns the choice. At setup, where the offered calculations give
different results, the Sojourner makes it on Accept (:func:`setup_choices`).
Afterwards the sheet's base AC request takes it; where the recorded choice
fails, the ordinary base is offered as its repair (:func:`choices`).
"""

from __future__ import annotations

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    BaseArmorClassFact,
    RecordKind,
    UnarmoredArmorClassFact,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.grants import ability_score, gained_by
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, StateFailure

__all__ = ["choices", "failures", "gained", "revision_failures", "setup_choices"]

_PATH = "base_armor_class"


def gained(index: AuthorityIndex, state: Dnd5eCharacterState, feature: str) -> bool:
    """Whether a class level or subclass of *state* has gained *feature*,
    as play reads it (``defense._held_features``)."""
    for c in state.classes or ():
        if any(
            e.entitlement_key == feature and e.level <= c.level
            for e in index.progression(c.class_record_key)
        ):
            return True
        sub = c.subclass_record_key
        if sub and feature.startswith(sub + ".") and gained_by(index, feature, c.level):
            return True
    return False


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why *state*'s recorded base AC is not one it has; empty when it is."""
    recorded = state.base_armor_class
    if recorded is None or recorded.source is None:
        return ()
    choice = validation.base_armor_class_choice(state)
    if choice in validation.base_armor_class_options(index, state):
        return ()
    key, component = recorded.source.record_key, recorded.source.component_key
    record = index.record(key)
    typed = {
        c.semantic_key: sum(
            isinstance(f.fact, UnarmoredArmorClassFact) for f in c.facts
        )
        for c in (record.components if record is not None else ())
    }
    cited = sum(typed.values()) if component is None else typed.get(component, 0)
    # A component other than the one typing it names no base AC of this record.
    wrong_component = component is not None and not cited and any(typed.values())
    if (
        index.kind(key) is RecordKind.CLASS_FEATURE
        and gained(index, state, key)
        and not wrong_component
    ):
        if cited == 1:
            # A typed alternative the character has gained (C19's Barbarian
            # with a Shield-ending variant, or any C22 types): legal; whether
            # an attack executes it is play's.
            return ()
        changed = " (an applied override changed it)" if key in index.overridden else ""
        return (
            StateFailure(
                FailureCode.MISSING_AUTHORITY,
                _PATH,
                f"{key} is gained, but this binding types no base Armor Class "
                f"for it that play executes{changed}, so the recorded choice "
                "cannot be judged; choose the ordinary base Armor Class",
            ),
        )
    return (
        StateFailure(
            FailureCode.INCONSISTENT,
            _PATH,
            f"{key} is not a base Armor Class this character has: the base is "
            "the ordinary one or a class feature the character has gained",
        ),
    )


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* would newly make wrong, so a
    sheet stored before this check is never refused for what it was. A
    recorded choice that already failed and is unchanged adds nothing, even
    when a gained level changes why it fails."""
    before = failures(index, stored)
    if before and stored.base_armor_class == proposed.base_armor_class:
        return ()
    return tuple(f for f in failures(index, proposed) if f not in set(before))


def _bases_differ(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    offered: tuple[validation.BaseArmorClassChoice, ...],
) -> bool:
    """Whether, unarmored, the *offered* calculations give different Armor
    Classes (as an attack compares them). Anything the bound authority or the
    sheet cannot settle counts as differing: the player chooses rather than
    the game assuming them equal."""
    ordinary = index.component("play.d20_tests", "base_ac")
    base = [
        f.fact
        for f in (ordinary.facts if ordinary else ())
        if isinstance(f.fact, BaseArmorClassFact)
    ]
    if len(base) != 1:
        return True
    try:

        def modifier(ability: AbilityScore) -> int:
            return (ability_score(index, state, ability)[0] - 10) // 2

        values = {
            base[0].base
            + (
                modifier(AbilityScore.DEXTERITY)
                if base[0].adds_dexterity_modifier
                else 0
            )
        }
        for choice in offered:
            if choice == "default":
                continue
            fact = validation.typed_base(index, *validation.ALTERNATIVE_BASES[choice])
            if fact is None:
                return True
            values.add(fact.base + sum(modifier(m) for m in fact.adds_modifiers))
    except AdjudicationRefusal:
        return True
    return len(values) > 1


def setup_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[validation.BaseArmorClassChoice, ...]:
    """The base AC choices the Sojourner makes on Accept (Only One Base AC:
    the player's choice): every offered calculation, when they differ;
    empty when there is nothing to choose or the results are equal."""
    offered = validation.base_armor_class_options(index, state)
    return offered if offered and _bases_differ(index, state, offered) else ()


def choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[validation.BaseArmorClassChoice, ...]:
    """The base AC choices the player may record: the typed alternatives
    (:func:`validation.base_armor_class_options`), and the ordinary base
    whenever the recorded choice fails (its repair)."""
    offered = validation.base_armor_class_options(index, state)
    if failures(index, state) and "default" not in offered:
        return ("default", *offered)
    return offered
