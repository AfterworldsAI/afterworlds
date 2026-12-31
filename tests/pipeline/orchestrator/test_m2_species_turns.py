"""#231 M2 (species lane, AC3): species traits on ordinary delivered Turns,
through the orchestrator, the real adjudication pass and the real
action-resolution sequence on the selected release (C29), every sheet and
creature read back from the store.

* A lion's Roar (``animals.lion``, Frightened on a failed Wisdom save) on the
  hero or a companion: a Gnome's Wisdom save has Gnomish Cunning's Advantage
  (``character-origins.md``:245), a Halfling's has Brave's (:287); an Elf's
  Fey Ancestry (:229, Charmed only) and a Human give none.
* A Grappled Goliath's escape check, the hero's (asked of the Sojourner) and a
  companion's (the GameMaster's): Powerful Build's Advantage (:277). A
  non-Goliath escapes on one die; untyped, the Goliath's escape is refused by
  name before any die.

Nothing is injected: each fact read is the selected release's own.
"""

# ruff: noqa: F811  (``opened``, ``faces`` and ``candidate`` are fixtures)
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AdvantageFact,
    MovementMode,
    SpeedGrantFact,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    GrantSource,
    OriginSelection,
    SpeedGrant,
    SubjectReference,
    VocabularyChoice,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.services.dnd5e_state.authority import component_schema_id
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (
    _Choices,
    _companion_turn,
)
from tests.pipeline.orchestrator.test_m2_grapple_turns import (
    _end,
    _held_by,
    _hold_hero,
)
from tests.pipeline.orchestrator.test_m2_martial_turns import _creature
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _records,
    candidate,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401
    _delivered,
    _edge,
    faces,
)
from tests.pipeline.rpg.c28_species import without_at
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

GNOME = "character_origins.gnome/gnomish_cunning"
BRAVE = "character_origins.halfling/brave"
BUILD = "character_origins.goliath/powerful_build"


def _respecies(index: Any, species: str, choose: tuple[str, str] | None = None) -> Any:
    """The builder's legal Wizard 3 (an Elf) as *species*: nothing the Elf
    granted kept, its walk Speed cited to *species* (the typed feet), the
    origin choice *choose* (vocabulary, value) recorded, Hit Points to spare."""
    elf, key = "character_origins.elf", f"character_origins.{species}"
    state = legal_character(index, "classes.wizard", 3)
    if key != elf:  # the builder's own Elf stands as it is
        state = _swapped(index, state, key, choose)
    points = state.hit_points
    assert points is not None
    points = points.model_copy(update={"current": 30, "maximum": 30})
    return state.model_copy(update={"hit_points": points})


def _swapped(index: Any, state: Any, key: str, choose: tuple[str, str] | None) -> Any:
    elf = "character_origins.elf"
    update: dict[str, Any] = {"species": OriginSelection(record_key=key)}
    for name in type(state).model_fields:
        held = getattr(state, name)
        if isinstance(held, tuple) and any(hasattr(g, "source") for g in held):
            update[name] = tuple(
                g
                for g in held
                if getattr(getattr(g, "source", None), "record_key", None) != elf
            )
    [walk] = [
        f.fact
        for c in index.record(key).components
        for f in c.facts
        if isinstance(f.fact, SpeedGrantFact) and f.fact.mode is MovementMode.WALK
    ]
    update["speeds"] = (
        *update.get("speeds", ()),
        SpeedGrant(
            mode=MovementMode.WALK,
            feet=walk.feet,
            source=GrantSource(record_key=key, component_key="speed"),
        ),
    )
    if choose is not None:  # under the component's own schema, as setup records it
        update["choices"] = (
            *update.get("choices", ()),
            ChoiceRecord(
                choice_id=f"species-{choose[0]}",
                source=GrantSource(record_key=key, component_key=choose[0]),
                schema_id=component_schema_id(index.component(key, choose[0])),
                selected=(VocabularyChoice(vocabulary=choose[0], value=choose[1]),),
            ),
        )
    return state.model_copy(update=update)


def _species(species: str) -> Any:
    return lambda index: _respecies(index or selected_index(), species)


def _goliath(index: Any) -> Any:
    """A Goliath, its Giant Ancestry chosen as a legal sheet records it."""
    return _respecies(
        index or selected_index(), "goliath", ("giant_ancestry", "hill_giant")
    )


def _roar(lion: UUID, target: dict[str, str]) -> dict[str, Any]:
    return {
        "check_label": "Roar",
        "subsystem_tag": "save",
        "visibility": "shown",
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": {"kind": "creature", "subject_id": str(lion)},
            "entry": "Roar",
            "targets": [target],
            "auras_in_range": [],
        },
    }


def _lion_roars(world: Any, target: dict[str, str]) -> dict[str, Any]:
    """The lion's turn: it Roars at *target*, who saves (a 20 and a 3)."""
    lion = _creature(world, "animals.lion", "Lion", hp=60)
    ref = SubjectReference(kind="creature", subject_id=lion)
    rolls = [_edge("begin_turn", ref), _roar(lion, target), _edge("end_turn", ref)]
    party._provide(world, _Choices(rolls))  # noqa: SLF001
    _delivered(world.rig.turn("The lion roars."))
    [roared] = _records(world, "creature_save_effect")
    return roared


def _saved(roared: dict[str, Any], subject: str) -> dict[str, Any]:
    found = [
        t["save"] for t in roared["targets"] if t["subject"]["subject_id"] == subject
    ]
    assert len(found) == 1, roared
    return found[0]


# -- a lion's Roar ----------------------------------------------------------


@pytest.mark.parametrize(
    ("species", "trait"),
    [("gnome", GNOME), ("halfling", BRAVE), ("elf", None), ("human", None)],
)
def test_the_heros_wisdom_save_against_a_roar(
    opened: Any, faces: list[int], species: str, trait: str | None
) -> None:
    world = opened(_species(species))
    faces[:] = [20, 3]
    roared = _lion_roars(
        world, {"kind": "character", "subject_id": str(world.rig.sheet.sheet_id)}
    )
    save = _saved(roared, str(world.rig.sheet.sheet_id))
    assert save["advantage_sources"] == ([trait] if trait else []), save
    assert world.drawn == ["2d20kh1" if trait else "1d20"]  # type: ignore[attr-defined]
    assert save["outcome"] == "success" and not world.state().conditions


@pytest.mark.parametrize(("species", "trait"), [("gnome", GNOME), ("human", None)])
def test_a_companions_wisdom_save_against_a_roar(
    opened: Any, faces: list[int], species: str, trait: str | None
) -> None:
    world = opened(_species("human"))
    sheet = party._companion(world, _species(species)(None))  # noqa: SLF001
    faces[:] = [20, 3]
    roared = _lion_roars(world, {"kind": "character", "subject_id": str(sheet)})
    save = _saved(roared, str(sheet))
    assert save["advantage_sources"] == ([trait] if trait else []), save
    assert world.drawn == ["2d20kh1" if trait else "1d20"]  # type: ignore[attr-defined]


# -- a Goliath's escape ---------------------------------------------------------


def _escaped(world: Any, sequence: UUID | None = None) -> dict[str, Any]:
    """The escape's record: the Turn's audit, or the resumed *sequence*'s."""
    if sequence is None:
        [escape] = _records(world, "escape_grapple")
        return escape
    [found] = [
        m
        for r in rr._records(world, sequence)  # noqa: SLF001
        if (m := json.loads(r["modifiers_json"])).get("operation") == "escape_grapple"
    ]
    return found


@pytest.mark.parametrize(("state_of", "trait"), [(_goliath, BUILD), (None, None)])
def test_the_heros_escape_has_powerful_builds_advantage(
    opened: Any, faces: list[int], state_of: Any, trait: str | None
) -> None:
    world = opened(state_of or _species("human"))
    sheet = party._companion(world)  # noqa: SLF001 - the grappler
    _hold_hero(world, sheet)
    hero = world.rig.sheet.sheet_id
    gm = _Choices(
        [_edge("begin_turn", world.me), _end("escape_grapple", hero, sheet, None)]
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("I break free."))
    assert world.drawn == []  # type: ignore[attr-defined] — asked before the die
    faces[:] = [3, 18]
    ready = world.answer("athletics")
    _delivered(world.resume(ready.sequence_id))
    escape = _escaped(world, ready.sequence_id)
    assert escape["advantage_sources"] == ([trait] if trait else []), escape
    assert world.drawn == ["2d20kh1" if trait else "1d20"]  # type: ignore[attr-defined]
    if trait:
        assert "species:character_origins.goliath" in escape["authorities"]
        assert escape["result"] == "escaped" and not world.state().conditions
    else:
        assert escape["result"] == "held" and world.state().conditions


def test_a_companion_goliaths_escape_has_its_advantage(
    opened: Any, faces: list[int]
) -> None:
    world = opened(_species("human"))
    hero = world.rig.sheet.sheet_id
    sheet = party._companion(  # noqa: SLF001
        world, _goliath(None), conditions=(_held_by(hero),)
    )
    faces[:] = [3, 18]
    done, gm = _companion_turn(
        world, sheet, _end("escape_grapple", sheet, hero, "athletics")
    )
    _delivered(done)
    assert gm.asked() == []  # the GameMaster's check, never the Sojourner's
    escape = _escaped(world)
    assert escape["advantage_sources"] == [BUILD], escape
    assert world.drawn == ["2d20kh1"]  # type: ignore[attr-defined]
    assert escape["result"] == "escaped"


def test_an_untyped_powerful_build_refuses_the_escape_before_any_die(
    opened: Any, faces: list[int], candidate: Any
) -> None:
    """Powerful Build's own fact removed (nothing else): held, named."""
    untyped = without_at(
        candidate,
        [("character_origins.goliath", "powerful_build")],
        lambda fact: isinstance(fact, AdvantageFact),
    )
    world = opened(_goliath, untyped)
    sheet = party._companion(world)  # noqa: SLF001
    _hold_hero(world, sheet)
    hero = world.rig.sheet.sheet_id
    gm = _Choices(
        [_edge("begin_turn", world.me), _end("escape_grapple", hero, sheet, None)]
    )
    party._provide(world, gm)  # noqa: SLF001
    refused = world.rig.turn("I break free.")
    # Held before the Sojourner is even asked which check: nothing drawn.
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.sequences.current(world.rig.story_id) is None
    assert world.drawn == []  # type: ignore[attr-defined]
    assert world.state().conditions  # still Grappled
    raised = " ".join(repr(e.__cause__ or e) for e in world.adjudication.raised)
    assert BUILD in raised, raised
