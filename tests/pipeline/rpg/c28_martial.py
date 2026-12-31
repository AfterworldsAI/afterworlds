"""C28 (schema 40) martial facts for tests only — CRD Issue 15d (#231) M2.

The selected release records these rows; the martial lane's suites run on
it directly (:func:`martial_index` fails rather than add a fact) and use
:func:`untyped` (an explicit mutation) for their negative cases. The frozen
stand-ins below carry the candidate's own payloads
(``review-15d-m2/native-c28/candidate/c28.json``) only for purpose-built
negatives (a duplicated or malformed fact). Never a product fallback.

The consumed rows are pinned by digest (:data:`CONSUMED_SHA256`), so a moved
candidate fails here first rather than silently changing what is tested.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from typing import Any, ClassVar

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.rpg.c28_pending import _entries, require_recorded


@dataclass(frozen=True)
class Ref:
    record_key: str
    component_key: str


@dataclass(frozen=True)
class LevelCount:
    level: int
    count: int


@dataclass(frozen=True)
class LevelDie:
    level: int
    die: str


@dataclass(frozen=True)
class Member:
    category: str
    range_class: str
    requires_property: str | None


@dataclass(frozen=True, kw_only=True)
class ActionAllowance:
    FAMILY: ClassVar[str] = "action_allowance"
    count: int
    per: str
    cost: str | None = None
    activity: str | None = None
    instead_of: Ref | None = None
    excluding: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class ExtraDamageDice:
    FAMILY: ClassVar[str] = "extra_damage_dice"
    die: str
    count_by_level: tuple[LevelCount, ...]
    once_per_turn: bool
    optional: bool
    weapon_properties: tuple[str, ...]
    weapon_range_classes: tuple[str, ...]
    with_advantage: bool
    ally_within_ft_of_target: int
    ally_not: str
    ally_arm_requires_no_disadvantage: bool
    damage_type_of_weapon: bool


@dataclass(frozen=True, kw_only=True)
class CriticalHitRule:
    FAMILY: ClassVar[str] = "critical_hit_rule"
    change: str
    threshold: int | None
    made_with: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class WeaponSetBenefitGate:
    FAMILY: ClassVar[str] = "weapon_set_benefit_gate"
    members: tuple[Member, ...]
    unarmed_or_only_set_weapons: bool
    no_armor: bool
    no_shield: bool


@dataclass(frozen=True, kw_only=True)
class BonusActionGrant:
    FAMILY: ClassVar[str] = "bonus_action_grant"
    grants: tuple[str, ...]
    while_gate: Ref | None


@dataclass(frozen=True, kw_only=True)
class DamageDieOption:
    FAMILY: ClassVar[str] = "damage_die_option"
    die_by_level: tuple[LevelDie, ...]
    made_with: tuple[str, ...]
    while_gate: Ref
    optional: bool


@dataclass(frozen=True, kw_only=True)
class AbilitySubstitution:
    FAMILY: ClassVar[str] = "ability_substitution"
    from_ability: str
    to_ability: str
    rolls: tuple[str, ...]
    optional: bool
    while_gate: Ref | None


def _ref(p: dict[str, Any] | None) -> Ref | None:
    return None if p is None else Ref(p["record_key"], p["component_key"])


def _fact(payload: dict[str, Any]) -> object:
    p = dict(payload)
    family = p.pop("family")
    if family == "action_allowance":
        return ActionAllowance(
            count=p["count"],
            per=p["per"],
            cost=p.get("cost"),
            activity=p.get("activity"),
            instead_of=_ref(p.get("instead_of")),
            excluding=tuple(p.get("excluding", ())),
        )
    if family == "feature_uses":
        return fact_from_payload(payload)  # a C27 family: the real class
    if family == "extra_damage_dice":
        return ExtraDamageDice(
            **{
                **p,
                "count_by_level": tuple(LevelCount(**r) for r in p["count_by_level"]),
                "weapon_properties": tuple(p["weapon_properties"]),
                "weapon_range_classes": tuple(p["weapon_range_classes"]),
            }
        )
    if family == "critical_hit_rule":
        return CriticalHitRule(
            change=p["change"],
            threshold=p.get("threshold"),
            made_with=tuple(p.get("made_with", ())),
        )
    if family == "weapon_set_benefit_gate":
        return WeaponSetBenefitGate(
            **{**p, "members": tuple(Member(**m) for m in p["members"])}
        )
    if family == "bonus_action_grant":
        return BonusActionGrant(
            grants=tuple(p["grants"]), while_gate=_ref(p.get("while_gate"))
        )
    if family == "damage_die_option":
        return DamageDieOption(
            die_by_level=tuple(LevelDie(**r) for r in p["die_by_level"]),
            made_with=tuple(p["made_with"]),
            while_gate=Ref(**p["while_gate"]),
            optional=p["optional"],
        )
    if family == "ability_substitution":
        return AbilitySubstitution(
            from_ability=p["from_ability"],
            to_ability=p["to_ability"],
            rolls=tuple(p["rolls"]),
            optional=p["optional"],
            while_gate=_ref(p.get("while_gate")),
        )
    if family in _GENERIC:
        return _generic(payload)
    if family in _RIDER_FAMILIES:
        # A family C27 already types parses as its real class (schema 40's
        # extra fields aside); a new one is a stand-in read by name.
        try:
            return fact_from_payload(payload)
        except Exception:  # noqa: BLE001 — schema 40 extends the C27 class
            return _generic(payload)
    raise AssertionError(f"not a martial-lane family: {family}")


#: The attack rider group's families (Reckless Attack, Frenzy, Steady Aim,
#: Cunning Strike, Hunter's Prey).
_RIDER_FAMILIES = frozenset(
    {
        "action_economy",
        "advantage",
        "unmoved_this_turn_requirement",
        "speed_modification",
        "effect_duration",
        "effect_lasts",
        "bonus_dice_damage",
        "die_cost",
        "die_cost_rule",
        "half_speed_unprovoked_move",
        "item_possession_requirement",
        "feature_option_selection",
        "weapon_hit_extra_damage",
        "follow_up_attack",
    }
)


#: Monk's Focus families (schema 40), read by attribute name only.
_GENERIC = frozenset(
    {
        "feature_save_dc",
        "feature_use_cost",
        "bonus_action_package",
        "turn_rider",
        "save_rider",
        "feature_trigger",
        "effect_option_choice",
    }
)


class _Node(tuple):  # type: ignore[type-arg]
    """A frozen, comparable attribute bag: the payload's fields by name."""

    def __new__(cls, fields: dict[str, Any]) -> _Node:
        node = super().__new__(cls, tuple(sorted(fields.items())))
        return node

    def __getattr__(self, name: str) -> Any:
        for key, value in self:
            if key == name:
                return value
        raise AttributeError(name)

    def __getattribute__(self, name: str) -> Any:
        # A payload field named like a tuple method (``count``) is the field.
        if name in ("count", "index"):
            for key, value in tuple.__iter__(self):
                if key == name:
                    return value
        return super().__getattribute__(name)


def _value(v: Any) -> Any:
    if isinstance(v, dict):
        return _Node({k: _value(x) for k, x in v.items()})
    if isinstance(v, list):
        return tuple(_value(x) for x in v)
    return v


def _generic(payload: dict[str, Any]) -> object:
    family = payload["family"]
    kind = type(f"C28_{family}", (_Node,), {"FAMILY": family})
    return kind({k: _value(v) for k, v in payload.items() if k != "family"})


#: The martial lane's consumed candidate rows: (record, component).
MARTIAL: tuple[tuple[str, str], ...] = (
    *(
        (f"classes.{c}.extra_attack", "extra_attack")
        for c in ("barbarian", "fighter", "monk", "paladin", "ranger")
    ),
    ("classes.fighter.action_surge", "action_surge"),
    ("classes.rogue.sneak_attack", "sneak_attack"),
    ("classes.fighter.champion.improved_critical", "improved_critical"),
    ("classes.monk.martial_arts", "martial_arts"),
    ("classes.monk.martial_arts", "bonus_unarmed_strike"),
    ("classes.monk.martial_arts", "martial_arts_die"),
    ("classes.monk.martial_arts", "dexterous_attacks"),
    ("classes.monk.monks_focus", "monks_focus"),
    ("classes.monk.monks_focus", "flurry_of_blows"),
    ("classes.monk.monks_focus", "patient_defense"),
    ("classes.monk.monks_focus", "step_of_the_wind"),
    ("classes.monk.stunning_strike", "stunning_strike"),
    *(
        ("classes.monk.warrior_of_the_open_hand.open_hand_technique", c)
        for c in ("open_hand_technique", "addle", "push", "topple")
    ),
)

#: SHA-256 of the consumed rows' facts, canonical JSON in :data:`MARTIAL` order.
CONSUMED_SHA256 = "f76a7b3cf0f922f9eeccfb057df2d0d37ddeaced82f63042e7f1078bfd93217a"  # pragma: allowlist secret  # noqa: E501

#: The attack rider group's consumed rows, pinned apart (:data:`RIDERS_SHA256`).
RIDERS: tuple[tuple[str, str], ...] = (
    ("classes.barbarian.reckless_attack", "reckless_attack"),
    ("classes.barbarian.path_of_the_berserker.frenzy", "frenzy"),
    ("classes.rogue.steady_aim", "steady_aim"),
    *(
        ("classes.rogue.cunning_strike", c)
        for c in (
            "cunning_strike",
            "poison_cost_1d6",
            "trip_cost_1d6",
            "withdraw_cost_1d6",
        )
    ),
    *(
        ("classes.ranger.hunter.hunters_prey", c)
        for c in ("hunters_prey", "colossus_slayer", "horde_breaker")
    ),
)
RIDERS_SHA256 = "6c0bc2b1c34f71ec77a4d76654eedf030b19d976ec0f3cd1d17ba665901ceb38"  # pragma: allowlist secret  # noqa: E501


def consumed(rows: tuple[tuple[str, str], ...] = MARTIAL) -> list[dict[str, Any]]:
    return [
        e["fact"]
        for where in rows
        for e in _entries()
        if (e["record_key"], e["component_key"]) == where
    ]


def consumed_digest(rows: tuple[tuple[str, str], ...] = MARTIAL) -> str:
    canonical = json.dumps(consumed(rows), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def facts(*where: tuple[str, str]) -> dict[tuple[str, str], list[object]]:
    """The candidate's facts at each of *where* (default: all of :data:`MARTIAL`)."""
    return {
        w: [
            _fact(e["fact"])
            for e in _entries()
            if (e["record_key"], e["component_key"]) == w
        ]
        for w in (where or (*MARTIAL, *RIDERS))
    }


def untyped(index: AuthorityIndex, *where: tuple[str, str]) -> AuthorityIndex:
    """Explicit mutation for negative cases: *index* (the selected release)
    with every fact at each of *where* removed. The components stay, typing
    nothing, so a reader's own untyped branch runs."""
    records = dict(index.records)
    for record_key, component in where:
        record = records[record_key]
        assert any(c.semantic_key == component and c.facts for c in record.components)
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                dataclasses.replace(c, facts=()) if c.semantic_key == component else c
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def martial_index(index: AuthorityIndex, *where: tuple[str, str]) -> AuthorityIndex:
    """*index* itself, which must record the martial lane's candidate facts
    (or only *where*'s) as its own grants; nothing is ever added."""
    return require_recorded(index, *(where or (*MARTIAL, *RIDERS)))
