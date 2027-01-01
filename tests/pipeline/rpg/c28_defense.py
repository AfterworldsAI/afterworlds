"""Pending C28 (schema 40) defensive-Reaction facts for tests only — CRD
Issue 15d (#231) M2.

:mod:`afterworlds.pipeline.rpg.hit_defense` reads Uncanny Dodge's and Deflect
Attacks' ``hit_damage_reduction_reaction`` and Monk's Focus ``feature_save_dc``
by family name. These frozen stand-ins carry the candidate's own payloads
(``review-15d-m2/native-c28/candidate/c28.json``) into an in-memory index
(:func:`tests.pipeline.rpg.c28_pending.with_pending`); C27 families
(``action_economy``, ``feature_uses``) load as their real classes. Never a
product fallback: the selected release types none of the new families.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

from afterworlds.ingestion.mechanical.representation import (
    DiceExpression,
    DieSize,
    fact_from_payload,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.c28_pending import _entries, with_pending


@dataclass(frozen=True)
class Ref:
    record_key: str
    component_key: str


@dataclass(frozen=True, kw_only=True)
class Redirect:
    cost: int
    cost_uses_of: Ref
    damage_die_of: Ref
    damage_die_rolls: int
    damage_plus_ability: str
    damage_type_of_attack: bool
    melee_within_ft: int
    only_when_reduced_to_zero: bool
    ranged_target_not_behind_total_cover: bool
    ranged_within_ft: int
    save_ability: str
    save_dc_of: Ref
    target_must_be_seen: bool


@dataclass(frozen=True, kw_only=True)
class HitDamageReductionReaction:
    FAMILY: ClassVar[str] = "hit_damage_reduction_reaction"
    damage_includes_any_of: tuple[str, ...]
    halved_round_down: bool
    redirect: Redirect | None
    reduces_total_damage: bool
    reduction_dice: DiceExpression | None
    reduction_plus_ability: str | None
    reduction_plus_class_level: str | None
    requires_seeing_attacker: bool


@dataclass(frozen=True)
class SaveDc:
    ability: str
    base: int
    plus_proficiency_bonus: bool


@dataclass(frozen=True, kw_only=True)
class FeatureSaveDc:
    FAMILY: ClassVar[str] = "feature_save_dc"
    dc: SaveDc


@dataclass(frozen=True, kw_only=True)
class Healing:
    """C28 ``healing`` widened by ``die_from`` and ``plus_class_level``
    (Uncanny Metabolism); the C27 class carries neither."""

    FAMILY: ClassVar[str] = "healing"
    dice: DiceExpression | None
    die_from: Ref | None
    flat_amount: int | None
    plus_class_level: str | None
    restores_all_hit_points: bool


def _fact(payload: dict[str, Any]) -> object:
    p = dict(payload)
    family = p.pop("family")
    if family == "healing" and p.get("die_from") is not None:
        return Healing(**{**p, "die_from": Ref(**p["die_from"])})
    if family == "hit_damage_reduction_reaction":
        r, d = p["redirect"], p["reduction_dice"]
        return HitDamageReductionReaction(
            **{
                **p,
                "damage_includes_any_of": tuple(p["damage_includes_any_of"]),
                "reduction_dice": (
                    None
                    if d is None
                    else DiceExpression(
                        count=d["count"], die=DieSize(d["die"]), modifier=d["modifier"]
                    )
                ),
                "redirect": (
                    None
                    if r is None
                    else Redirect(
                        **{
                            **r,
                            **{
                                k: Ref(**r[k])
                                for k in ("cost_uses_of", "damage_die_of", "save_dc_of")
                            },
                        }
                    )
                ),
            }
        )
    if family == "feature_save_dc":
        return FeatureSaveDc(dc=SaveDc(**p["dc"]))
    return fact_from_payload(payload)  # a C27 family: the real class


UNCANNY_DODGE = ("classes.rogue.uncanny_dodge", "uncanny_dodge")
DEFLECT_ATTACKS = ("classes.monk.deflect_attacks", "deflect_attacks")
MONKS_FOCUS = ("classes.monk.monks_focus", "monks_focus")
MARTIAL_ARTS_DIE = ("classes.monk.martial_arts", "martial_arts_die")
UNCANNY_METABOLISM = ("classes.monk.uncanny_metabolism", "uncanny_metabolism")
DEFENSE = (UNCANNY_DODGE, DEFLECT_ATTACKS, MONKS_FOCUS, UNCANNY_METABOLISM)


def facts(*where: tuple[str, str]) -> dict[tuple[str, str], list[object]]:
    return {
        w: [
            _fact(e["fact"])
            for e in _entries()
            if (e["record_key"], e["component_key"]) == w
        ]
        for w in (where or DEFENSE)
    }


def defense_index(index: AuthorityIndex, *where: tuple[str, str]) -> AuthorityIndex:
    """*index* with the defensive Reactions' candidate facts (or only
    *where*'s), and the Martial Arts die the redirect reads."""
    return with_pending(
        with_pending(index, facts(*where)), c28_martial.facts(MARTIAL_ARTS_DIE)
    )
