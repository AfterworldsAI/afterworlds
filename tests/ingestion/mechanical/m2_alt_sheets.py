"""CRD Issue 15d (#231) M2 alternate party route ("M2 Vale"): the level-1 sheets.

The complementary cast to ``m2_owner_sheets`` (Fighter, Rogue, Barbarian),
read from the builds lane's vectors (``review-15d-m2/preparation/builds/
vectors.json``, read only):

* M (``sorrel``), the hero: a Wood Elf Sage Monk;
* P (``tova``), a GameMaster companion: a Dwarf Acolyte Paladin;
* N (``kesh``), a GameMaster companion: a Dragonborn Soldier Ranger.

Each sheet is built the way ``m2_owner_sheets.sheet`` builds F, R and B:
species, background, base scores, the background's increases and the test
builders' legal cohort. It then gets three completions the product asks for
by name:

* **Origin choices** (Wood Elf lineage, Dragonborn ancestry). These are made
  here for a companion (the GameMaster's complete sheet). For the hero they
  are left open, so the Sojourner makes them through setup's ``origin-choice``.
* **Determined grants** the cohort omits, added by ``trait_legality.repaired``
  (the Dwarf's Poison resistance).
* **The builders' default Wizard cantrip** is dropped: neither class has one.

The product then judges each sheet: the hero at Accept, the companions at
``companion_bind``.
"""

from __future__ import annotations

from typing import Any

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.pipeline.rpg import trait_legality
from tests.ingestion.mechanical import m2_owner_sheets as owner
from tests.services.dnd5e_state.builders import real_index

#: Route id -> (cast, build id, the class's Hit Die).
CAST = {
    "M": ("sorrel", "m2b.monk.wood_elf_sage", DieSize.D8),
    "P": ("tova", "m2b.paladin.dwarf_acolyte", DieSize.D10),
    "N": ("kesh", "m2b.ranger.dragonborn_soldier", DieSize.D10),
}


def vector(member: str) -> dict[str, Any]:
    """The builds lane's vector for alternate member *member* (M, P or N)."""
    return owner._vectors()[CAST[member][1]]  # noqa: SLF001


def level_1_maximum(member: str) -> int:
    return int(vector(member)["levels"][0]["expect"]["hp_max"])


def equipment_options(member: str) -> dict[str, str]:
    """The vector's starting-equipment letters, by source record key."""
    v = vector(member)
    return {
        v["class_key"]: v.get("class_equipment", "A"),
        v["background"]["key"]: v["background"].get("equipment", "A"),
    }


def _owner_built(member: str) -> Dnd5eCharacterState:
    """``m2_owner_sheets.sheet``'s build for *member*'s vector. That module
    reads its own ``CAST``, so the entry is lent for the call and restored."""
    had = owner.CAST.get(member)
    owner.CAST[member] = CAST[member]
    try:
        return owner.sheet(member)
    finally:
        if had is None:
            del owner.CAST[member]
        else:
            owner.CAST[member] = had


def sheet(member: str, *, origin_choices: bool = True) -> Dnd5eCharacterState:
    """Alternate member *member*'s level-1 sheet (see the module docstring).
    *origin_choices* False leaves the vector's origin choices open, for the
    hero's own picks in setup."""
    state = _owner_built(member)
    index = real_index()
    if origin_choices:
        wanted = set(vector(member)["species"].get("choices", {}).values())
        keys = tuple(
            trait_legality.choice_key(c.vocabulary, value)
            for c in trait_legality.origin_choices(index, state)
            for value in c.values
            if value in wanted
        )
        if keys:
            state, _ = trait_legality.chosen(index, state, keys)
    state, _ = trait_legality.repaired(index, state)
    cls = vector(member)["class_key"]
    return state.model_copy(
        update={
            "spell_access": tuple(
                a for a in state.spell_access or () if a.source.record_key != cls
            )
        }
    )


def hero_sheet(member: str) -> Dnd5eCharacterState:
    """The hero's sheet as the Sojourner proposes it: origin choices open."""
    return sheet(member, origin_choices=False)
