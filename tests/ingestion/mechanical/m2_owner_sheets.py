"""CRD Issue 15d (#231) M2 Owner route: the party's level-1 sheets.

The route's cast (``review-15d-m2/preparation/turns/owner-route.md``): F
(``brakka``) a Human Criminal Fighter, the hero; R (``wren``) a Halfling
Criminal Rogue and B (``oska``) an Orc Soldier Barbarian, GameMaster
companions. Species, background, base scores, their method, the background's
increases and the Human's Versatile feat are read from the builds lane's
vectors (``review-15d-m2/preparation/builds/vectors.json``, read only).

Each is a complete sheet document that the product then judges: F through
GM-led setup's Accept, R and B through the GameMaster's ``companion_bind``
("validated exactly as setup validates the hero's"). Nothing here is accepted
on its own say: a sheet the product refuses stays refused, and the runner
reports the refusal by name.

The rest of the sheet (skill picks, Weapon Mastery kinds, holdings) is the
test builders' legal cohort (``legal_character``, ``with_legal_grants``), not
the vector's. The runner reads every number it checks back from the app. One
exception: class skill picks that repeat another source's skill take the
vector's picks instead (``_planned_class_skills``; today only B). The actual
level-1 skills are listed in ``review-15d-m2/m2-owner-play/README.md``.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DieSize,
    Skill,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eAbilityScores,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
)
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    rebackgrounded,
    with_legal_grants,
)
from tests.services.dnd5e_state.test_trait_legality import _as

ROOT = Path(__file__).resolve().parents[3]
VECTORS = ROOT / "review-15d-m2" / "preparation" / "builds" / "vectors.json"
#: Route id -> (cast, build id, the class's Hit Die).
CAST = {
    "F": ("brakka", "m2b.fighter.human_criminal", DieSize.D10),
    "R": ("wren", "m2b.rogue.halfling_criminal", DieSize.D8),
    "B": ("oska", "m2b.barbarian.orc_soldier", DieSize.D12),
}
LEVEL_1 = HitPointGain(method="level_1")


@lru_cache(maxsize=1)
def _vectors() -> dict[str, dict[str, Any]]:
    data = json.loads(VECTORS.read_text(encoding="utf-8"))
    return {v["id"]: v for v in data["vectors"]}


def vector(member: str) -> dict[str, Any]:
    """The builds lane's vector for route member *member* (F, R or B)."""
    return _vectors()[CAST[member][1]]


def level_1_maximum(member: str) -> int:
    """The vector's own level-1 maximum (its ``expect``), never computed here."""
    return int(vector(member)["levels"][0]["expect"]["hp_max"])


def sheet(member: str) -> Dnd5eCharacterState:
    """Route member *member*'s level-1 sheet (see the module docstring)."""
    _, _, die = CAST[member]
    v = vector(member)
    index = real_index()
    base = legal_character(index, v["class_key"], 1, hit_die=die)
    old = base.species.record_key if base.species is not None else None
    species = v["species"]["key"]
    moved = _as(base, species)
    moved = moved.model_copy(
        update={
            "senses": tuple(
                g for g in moved.senses or () if g.source.record_key != old
            ),
            "languages": tuple(
                g for g in moved.languages or () if g.source.record_key != old
            ),
        }
    )
    background = v["background"]["key"]
    moved = rebackgrounded(index, moved, background)
    increases = tuple(
        AbilityAdjustment(
            ability=AbilityScore(a),
            amount=n,
            source=GrantSource(record_key=background, component_key="ability_scores"),
        )
        for a, n in v["background"]["increases"].items()
    )
    feats = tuple(moved.feats or ())
    versatile = v["species"].get("versatile_feat")
    if versatile:
        feats += (
            FeatSelection(
                feat_record_key=versatile,
                source=GrantSource(record_key=species, component_key="versatile"),
            ),
        )
    moved = moved.model_copy(
        update={
            "feats": feats,
            "ability_scores": Dnd5eAbilityScores(**v["base_scores"]["scores"]),
            "ability_adjustments": (
                *(
                    a
                    for a in moved.ability_adjustments or ()
                    if a.source.record_key != background
                ),
                *increases,
            ),
            "ability_score_method": v["base_scores"]["method"],
            # Expertise is made again from the new cohort's proficiencies.
            "skill_proficiencies": tuple(
                g for g in moved.skill_proficiencies or () if not g.expertise
            ),
        }
    )
    moved = _planned_class_skills(with_legal_grants(index, moved), v)
    maximum = level_1_maximum(member)
    return moved.model_copy(
        update={
            "hit_point_gains": (LEVEL_1,),
            "hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0),
        }
    )


def _planned_class_skills(
    state: Dnd5eCharacterState, v: dict[str, Any]
) -> Dnd5eCharacterState:
    """The vector's class skill picks, where the cohort's class picks repeat a
    skill another source already gives. The SRD doesn't forbid it, but the
    repeat gains nothing (``playing-the-game.md``:474): the cohort gave B
    (Orc Soldier Barbarian) Athletics beside the Soldier's. The product still
    judges the picks (they must be on the class's list)."""
    skills = tuple(state.skill_proficiencies or ())
    mine = [g for g in skills if g.source.record_key == v["class_key"]]
    others = {g.skill for g in skills if g not in mine and not g.expertise}
    if not any(g.skill in others for g in mine):
        return state
    plan = v["skills"]["class"]
    picked = [
        g.model_copy(update={"skill": Skill(p)})
        for g, p in zip(mine, plan, strict=True)
    ]
    rest = tuple(g for g in skills if g not in mine)
    return state.model_copy(update={"skill_proficiencies": (*picked, *rest)})


def bind_picks(member: str) -> tuple[str, ...]:
    """The GameMaster's bind picks for companion *member* beyond its sheet:
    Only One Base AC, the GameMaster's at bind where the calculations differ
    (``companions.judge``), taken as the vector plans it (``base_ac``; B's
    Unarmored Defense, AC 13). None where the planned base is the ordinary
    one, which bind offers no choice for on an armored build (F, R)."""
    v = vector(member)
    base = v["base_ac"]
    if base == "default":
        return ()
    monk = "monk_" if v["class_key"] == "classes.monk" else ""
    return (f"base_armor_class:{monk}{base}",)


def dumped(state: Dnd5eCharacterState) -> dict[str, Any]:
    return state.model_dump(mode="json")
