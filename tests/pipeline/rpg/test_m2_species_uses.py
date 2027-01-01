"""#231 M2 (hero lane): the active species traits on C27 and on the C28
candidate (test-only facts, ``c28_species``).

The candidate now types each trait whole: uses (``uses_by_proficiency_bonus``
/ ``uses_until_rest``), Breath Weapon's area save, ``species_activation``
and ``action_economy`` (Draconic Flight, Large Form, Adrenaline Rush's
Temporary Hit Points), Giant Ancestry's ``trait_choice`` and six
``ancestry_benefit`` rows. They are executed by :mod:`.species_traits`
(``test_m2_species_active``); here:

* the level-5 gains are admitted; typed whole they are not held, and on C27
  they are held by name;
* Adrenaline Rush's Bonus Action Dash as a move is refused by name
  (``economy.movement_grants``, the movement lane's hold), never paid free;
  Cunning Action's unlimited grant stays.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import OriginSelection
from afterworlds.pipeline.rpg import advancement, economy, everyday
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from tests.pipeline.rpg.c28_pending import require_recorded
from tests.pipeline.rpg.c28_species import (
    ACTIVE,
    c27_species,
    facts,
    species_index,
)
from tests.services.dnd5e_state.builders import complete_character, real_index

ORC = "character_origins.orc"
CUNNING = ("classes.rogue.cunning_action", "cunning_action")


def _orc_rogue(index: object, level: int = 2) -> object:
    state = complete_character(index, "classes.rogue", level, hit_die=DieSize.D8)
    return state.model_copy(update={"species": OriginSelection(record_key=ORC)})


def test_the_candidate_types_each_traits_uses_and_loads_here() -> None:
    families = {w: sorted(str(type(f).FAMILY) for f in fs) for w, fs in facts().items()}
    assert families == {
        ACTIVE[0]: ["area_save_attack", "magical_effect", "uses_by_proficiency_bonus"],
        ACTIVE[1]: ["action_economy", "species_activation", "uses_until_rest"],
        ACTIVE[2]: [
            *["ancestry_benefit"] * 6,
            "trait_choice",
            "uses_by_proficiency_bonus",
        ],
        ACTIVE[3]: ["action_economy", "species_activation", "uses_until_rest"],
        ACTIVE[4]: [
            "bonus_action_grant",
            "species_activation",
            "uses_by_proficiency_bonus",
        ],
    }


def test_adrenaline_rush_dash_is_refused_by_name_while_cunning_action_pays() -> None:
    """Under C28 an Orc Rogue 2 holds two Bonus Action Dash grants. Cunning
    Action's is paid; Adrenaline Rush's (PB uses, Temporary Hit Points) is
    the movement lane's named hold (``economy.movement_grants``), never free."""
    index = require_recorded(real_index(), *ACTIVE, CUNNING)
    orc = _orc_rogue(index)
    assert everyday.bonus_action_grants(index, orc) == {  # type: ignore[arg-type]
        CUNNING[0]: frozenset({"glossary.dash", "glossary.disengage", "glossary.hide"}),
        ORC: frozenset({"glossary.dash"}),
    }
    actor = SimpleNamespace(index=index, stored=SimpleNamespace(state=orc))
    lawful, held = economy.movement_grants(actor)  # type: ignore[arg-type]
    assert "glossary.dash" in lawful and held == {}
    # A level-1 Orc Rogue has no Cunning Action: the Dash is held by name.
    orc1 = _orc_rogue(index, 1)
    lawful, held = economy.movement_grants(
        SimpleNamespace(index=index, stored=SimpleNamespace(state=orc1))  # type: ignore[arg-type]
    )
    assert lawful == frozenset() and held == {"glossary.dash": "Adrenaline Rush"}
    with pytest.raises(AdjudicationRefusal, match="Adrenaline Rush"):
        economy.movement_actions(
            None, [], True, False, bonus=True, grants=lawful, held=held  # type: ignore[arg-type]
        )


@pytest.mark.parametrize("typed", [False, True])
@pytest.mark.parametrize(
    ("species", "level", "named"),
    [
        ("character_origins.dragonborn", 5, "Draconic Flight"),
        ("character_origins.goliath", 5, "Large Form"),
    ],
)
def test_a_level_5_species_trait_is_gained_and_named_held(
    typed: bool, species: str, level: int, named: str
) -> None:
    index = species_index(real_index()) if typed else c27_species(real_index())
    before = complete_character(
        index, "classes.fighter", level - 1, hit_die=DieSize.D10
    ).model_copy(update={"species": OriginSelection(record_key=species)})
    assert advancement.gain_refusal(index, before, "classes.fighter") is None
    reached = before.model_copy(
        update={"level_history": (*(before.level_history or ()), "classes.fighter")}
    )
    # Typed whole (C28 candidate, its own cost rows) the gain is not held;
    # C27 types neither trait.
    why = None if typed else "it is not typed under this rules release"
    assert advancement.species_grants(reached, index) == ((level, named, why),)
    assert advancement.species_grants(reached)[0][2] == (
        "the rules release is not read here"
    )
