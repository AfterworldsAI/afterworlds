"""Martial features — CRD Issue 15d (#231) M2: P1-01 Extra Attack, P1-02
Sneak Attack, P1-03 Martial Arts, P1-06 Action Surge, and Improved Critical.

Readers of each feature's typed rule for the attack and economy paths. Every
rule here is a schema 40 (C28) fact, read by landed class
(:func:`.recovery.typed_facts`). On a binding that types none (C27) each
reader returns ``None``; its caller then keeps the refusal it had before any
die. There is no product fallback: a value comes only from a
typed fact of the actor's own binding.

Gain follows the sheet: a class feature by its class's progression entry, a
subclass feature by its record's own (:func:`.grants.gained_by`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilitySubstitutionFact,
    ActionAllowanceFact,
    BonusActionGrantFact,
    BonusActionPackageFact,
    CriticalHitRuleFact,
    DamageDieOptionFact,
    EffectOptionChoiceFact,
    ExtraDamageDiceFact,
    FeatureSaveDcFact,
    FeatureTriggerFact,
    FeatureUseCostFact,
    FeatureUsesFact,
    SaveRiderFact,
    TurnRiderFact,
    WeaponSetBenefitGateFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    Dnd5eCharacterState,
    OptionChoice,
    UsageCounter,
)
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.grants import gained_by
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter


def typed_facts[F](
    index: AuthorityIndex, record: str, component: str, kind: type[F]
) -> list[F]:
    """:func:`.recovery.typed_facts`, imported at call: economy imports this
    module, and recovery's own imports reach ``species_traits``, which imports
    ``recovery`` back, so a top-level import here is a cycle."""
    from afterworlds.pipeline.rpg import recovery

    return recovery.typed_facts(index, record, component, kind)


__all__ = [
    "ACTION_SURGE",
    "EXTRA_ATTACKS",
    "IMPROVED_CRITICAL",
    "MARTIAL_ARTS",
    "SNEAK_ATTACK",
    "Allowance",
    "MartialArts",
    "WeaponShape",
    "martial_arts",
    "martial_arts_typed",
    "MONKS_FOCUS",
    "OPEN_HAND",
    "STUNNING_STRIKE",
    "Flurry",
    "Focus",
    "FocusPackage",
    "OpenHand",
    "Stunning",
    "flurry",
    "focus",
    "focus_package",
    "open_hand",
    "spend_focus",
    "stunning_strike",
    "Surge",
    "SneakAttack",
    "attack_allowance",
    "class_level",
    "critical_threshold",
    "sneak_attack",
    "surge",
    "take_surge",
]

EXTRA_ATTACKS = tuple(
    f"classes.{c}.extra_attack"
    for c in ("barbarian", "fighter", "monk", "paladin", "ranger")
)
ACTION_SURGE = "classes.fighter.action_surge"
SNEAK_ATTACK = "classes.rogue.sneak_attack"
MARTIAL_ARTS = "classes.monk.martial_arts"
IMPROVED_CRITICAL = "classes.fighter.champion.improved_critical"
_ATTACK_ROLL = ("glossary.attack", "attack_roll")
_MAGIC = "glossary.magic"


def class_level(
    index: AuthorityIndex, state: Dnd5eCharacterState, feature: str
) -> int | None:
    """The level of the class through which *feature* is gained, or ``None``
    when the sheet has not gained it."""
    for cl in state.classes or ():
        if any(
            e.entitlement_key == feature and e.level <= cl.level
            for e in index.progression(cl.class_record_key)
        ):
            return cl.level
        sub = cl.subclass_record_key
        if (
            sub
            and feature.startswith(sub + ".")
            and gained_by(index, feature, cl.level)
        ):
            return cl.level
    return None


def _ref(value: Any) -> tuple[str, str] | None:
    if value is None:
        return None
    return (str(value.record_key), str(value.component_key))


def _one[F](index: AuthorityIndex, record: str, kind: type[F]) -> F | None:
    found = typed_facts(index, record, record.rsplit(".", 1)[-1], kind)
    return found[0] if len(found) == 1 else None


@dataclass(frozen=True)
class Allowance:
    """Attack rolls per Attack action on the holder's own turn."""

    count: int
    #: The Extra Attack feature that set it (``None``: the Attack action's 1).
    feature: str | None
    authorities: dict[str, str]
    #: A gained Extra Attack this binding does not type (it keeps the refusal).
    untyped: str | None = None


def attack_allowance(index: AuthorityIndex, state: Dnd5eCharacterState) -> Allowance:
    """The most attack rolls one Attack action allows the holder: an Extra
    Attack's typed ``action_allowance`` (*"You can attack twice instead of
    once whenever you take the Attack action on your turn"*), counted
    *instead of* ``glossary.attack``'s one. Several do not add together:
    the largest stands."""
    best = Allowance(1, None, {})
    for feature in EXTRA_ATTACKS:
        if class_level(index, state, feature) is None:
            continue
        fact = _one(index, feature, ActionAllowanceFact)
        if (
            fact is None
            or str(getattr(fact, "per", "")) != "attack_action_on_own_turn"
            or str(getattr(fact, "activity", "")) != "attack_roll"
            or _ref(getattr(fact, "instead_of", None)) != _ATTACK_ROLL
        ):
            return Allowance(1, None, {}, untyped=feature)
        if fact.count > best.count:
            best = Allowance(
                fact.count,
                feature,
                {f"feature:{feature}": certify_template(index, feature)},
            )
    return best


@dataclass(frozen=True)
class Surge:
    """Action Surge's typed rule: one more action on the holder's turn, not
    the Magic action, from a limited use."""

    uses: Any
    excluding: tuple[str, ...]
    authorities: dict[str, str]


def surge(index: AuthorityIndex, state: Dnd5eCharacterState) -> Surge | None:
    """Action Surge, when gained and typed (``action_allowance`` cost action
    per turn, excluding Magic; ``feature_uses``); else ``None``."""
    if class_level(index, state, ACTION_SURGE) is None:
        return None
    allowance = _one(index, ACTION_SURGE, ActionAllowanceFact)
    uses = _one(index, ACTION_SURGE, FeatureUsesFact)
    if (
        allowance is None
        or uses is None
        or str(getattr(allowance, "cost", "")) != "action"
        or str(getattr(allowance, "per", "")) != "turn"
        or allowance.count != 1
        or _MAGIC not in tuple(getattr(allowance, "excluding", ()))
    ):
        return None
    return Surge(
        uses=uses,
        excluding=tuple(allowance.excluding),
        authorities={f"feature:{ACTION_SURGE}": certify_template(index, ACTION_SURGE)},
    )


def _surge_counter(character: TurnCharacter, rule: Surge) -> UsageCounter:
    from afterworlds.pipeline.rpg.recovery import _counter

    uses = rule.uses
    counter = _counter(
        character, f"{uses.count_from.record_key}:{uses.entitlement_key}"
    )
    if counter is None or counter.maximum is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the character records no Action Surge uses"
        )
    if counter.expended + uses.expended_per_use > counter.maximum:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "no use of Action Surge is left"
        )
    return counter


def take_surge(
    proposal: RollProposal, character: TurnCharacter
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``action_surge`` operation (#231 M2 P1-06): the player elects
    Action Surge on their own turn; one use is expended (an absolute counter
    write) and the economy then admits one additional action that turn
    (:data:`.economy.SURGED_ACTION`). No die. Its once-per-turn election and
    the turn are the economy's (:data:`.economy.SURGE`); refused by name
    before any effect while the binding types it not."""
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.rage import _OTHER_SELECTIONS
    from afterworlds.pipeline.rpg.recovery import _effect

    named = [n for n in (*_OTHER_SELECTIONS, "rage") if getattr(proposal, n, None)]
    if named:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"action_surge names none of: {', '.join(named)}",
        )
    index = character.index
    if index is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY, "the character's binding was not resolved"
        )
    certificate = certify(Operation.ACTION_SURGE, index)
    if class_level(index, character.stored.state, ACTION_SURGE) is None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "the character has no Action Surge"
        )
    rule = surge(index, character.stored.state)
    if rule is None:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{ACTION_SURGE}/action_surge types no additional action and uses "
            "under this binding; nothing was written",
        )
    blocked = cannot_act(character)
    if blocked:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, f"the character cannot act ({blocked})"
        )
    counter = _surge_counter(character, rule)
    spent = counter.model_copy(
        update={"expended": counter.expended + rule.uses.expended_per_use}
    )
    provenance = {
        "operation": Operation.ACTION_SURGE.value,
        "certificate": certificate.as_json(),
        "feature": ACTION_SURGE,
        "uses_before": (counter.maximum or 0) - counter.expended,
        "uses_after": (counter.maximum or 0) - spent.expended,
        "excluding": list(rule.excluding),
        "templates": rule.authorities,
    }
    return (
        (_effect(character, "usage_counter", spent.model_dump(mode="json")),),
        json.dumps(provenance, sort_keys=True),
    )


def critical_threshold(
    index: AuthorityIndex, state: Dnd5eCharacterState, made_with: str
) -> tuple[int, dict[str, str]] | None:
    """Improved Critical's lowered threshold for an attack made with
    *made_with* (``weapon`` or ``unarmed_strike``), when gained and typed;
    ``None`` when not gained. A gained but untyped feature also returns
    ``None``: the attack contributor list keeps refusing it."""
    if class_level(index, state, IMPROVED_CRITICAL) is None:
        return None
    fact = _one(index, IMPROVED_CRITICAL, CriticalHitRuleFact)
    if (
        fact is None
        or str(getattr(fact, "change", "")) != "threshold_lowered"
        or not isinstance(fact.threshold, int)
    ):
        return None
    if made_with not in {str(m) for m in getattr(fact, "made_with", ())}:
        return None
    authority = {
        f"feature:{IMPROVED_CRITICAL}": certify_template(index, IMPROVED_CRITICAL)
    }
    return fact.threshold, authority


def improved_critical_typed(index: AuthorityIndex) -> bool:
    fact = _one(index, IMPROVED_CRITICAL, CriticalHitRuleFact)
    return fact is not None and str(getattr(fact, "change", "")) == (
        "threshold_lowered"
    )


@dataclass(frozen=True)
class SneakAttack:
    """Sneak Attack's typed rule at the holder's Rogue level."""

    fact: Any
    count: int
    authorities: dict[str, str]


def sneak_attack(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> SneakAttack | None:
    """Sneak Attack, when gained and typed (``extra_damage_dice``) with a row
    for the Rogue level; else ``None`` (the caller keeps its refusal)."""
    level = class_level(index, state, SNEAK_ATTACK)
    if level is None:
        return None
    fact = _one(index, SNEAK_ATTACK, ExtraDamageDiceFact)
    if fact is None:
        return None
    rows = [r.count for r in getattr(fact, "count_by_level", ()) if r.level == level]
    if len(rows) != 1 or not str(getattr(fact, "die", "")).startswith("d"):
        return None
    return SneakAttack(
        fact=fact,
        count=rows[0],
        authorities={f"feature:{SNEAK_ATTACK}": certify_template(index, SNEAK_ATTACK)},
    )


#: A weapon as the Martial Arts gate reads it: (category, range class,
#: properties), each by value (``"simple"``, ``"melee"``, ``{"light"}``).
WeaponShape = tuple[str, str, frozenset[str]]


@dataclass(frozen=True)
class MartialArts:
    """Martial Arts at the holder's Monk level, its gate holding for this
    attack: the typed options it opens (each optional, the player's)."""

    #: The Martial Arts die for the Monk level (``damage_die_option``).
    die: str
    #: Dexterity may replace Strength (``ability_substitution``) for these.
    dexterous: frozenset[str]
    #: An Unarmed Strike as a Bonus Action (``bonus_action_grant``).
    bonus_unarmed_strike: bool
    authorities: dict[str, str]


def _member(fact: Any, shape: WeaponShape) -> bool:
    category, range_class, properties = shape
    return any(
        str(m.category) == category
        and str(m.range_class) == range_class
        and (m.requires_property is None or str(m.requires_property) in properties)
        for m in getattr(fact, "members", ())
    )


def martial_arts_typed(index: AuthorityIndex) -> bool:
    """Whether this binding types Martial Arts' gate and die."""
    return all(
        len(typed_facts(index, MARTIAL_ARTS, component, kind)) == 1
        for component, kind in (
            ("martial_arts", WeaponSetBenefitGateFact),
            ("martial_arts_die", DamageDieOptionFact),
        )
    )


def martial_arts(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    *,
    armored: bool,
    shielded: bool,
    attack_with: WeaponShape | None,
    wielded: tuple[WeaponShape, ...],
) -> MartialArts | None:
    """Martial Arts (#231 M2 P1-03) for an attack with *attack_with* (``None``:
    an Unarmed Strike), when gained and typed and its ``weapon_set_benefit_gate``
    holds: no armor, no Shield, and every wielded weapon a Monk weapon
    (a typed member). ``None`` otherwise; the caller keeps its own path. The
    caller builds each shape from the item's typed weapon record
    (:func:`.attacks._shape`)."""
    level = class_level(index, state, MARTIAL_ARTS)
    if level is None:
        return None
    gate = typed_facts(index, MARTIAL_ARTS, "martial_arts", WeaponSetBenefitGateFact)
    die = typed_facts(index, MARTIAL_ARTS, "martial_arts_die", DamageDieOptionFact)
    if len(gate) != 1 or len(die) != 1:
        return None
    rule = gate[0]
    if (rule.no_armor and armored) or (rule.no_shield and shielded):
        return None
    if not rule.unarmed_or_only_set_weapons:
        return None
    if any(
        not _member(rule, w)
        for w in (*wielded, *([attack_with] if attack_with else []))
    ):
        return None
    dice = [r.die for r in die[0].die_by_level if r.level == level]
    made_with = "weapon" if attack_with is not None else "unarmed_strike"
    if len(dice) != 1 or made_with not in {str(m) for m in die[0].made_with}:
        return None
    sub = typed_facts(index, MARTIAL_ARTS, "dexterous_attacks", AbilitySubstitutionFact)
    dexterous = (
        frozenset(str(r) for r in sub[0].rolls)
        if len(sub) == 1
        and (sub[0].from_ability, sub[0].to_ability) == ("strength", "dexterity")
        else frozenset()
    )
    grant = typed_facts(
        index, MARTIAL_ARTS, "bonus_unarmed_strike", BonusActionGrantFact
    )
    return MartialArts(
        die=dice[0],
        dexterous=dexterous,
        bonus_unarmed_strike=len(grant) == 1
        and "glossary.unarmed_strike" in grant[0].grants,
        authorities={f"feature:{MARTIAL_ARTS}": certify_template(index, MARTIAL_ARTS)},
    )


# ---------------------------------------------------------------------------
# Monk's Focus: Flurry of Blows, Stunning Strike, Open Hand Technique (#231 M2)
# ---------------------------------------------------------------------------

MONKS_FOCUS = "classes.monk.monks_focus"
STUNNING_STRIKE = "classes.monk.stunning_strike"
OPEN_HAND = "classes.monk.warrior_of_the_open_hand.open_hand_technique"
_FOCUS_REF = (MONKS_FOCUS, "monks_focus")


@dataclass(frozen=True)
class Focus:
    """The holder's Focus Points (``feature_uses``) and Focus save DC
    (``feature_save_dc``: 8 + Wisdom modifier + Proficiency Bonus)."""

    counter_id: str
    dc: int
    authorities: dict[str, str]


def focus(index: AuthorityIndex, state: Dnd5eCharacterState) -> Focus | None:
    """Monk's Focus when gained and typed; else ``None``."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg.checks import proficiency_bonus
    from afterworlds.pipeline.rpg.open_increases import ability_score

    if class_level(index, state, MONKS_FOCUS) is None:
        return None
    uses = typed_facts(index, MONKS_FOCUS, "monks_focus", FeatureUsesFact)
    dcs = typed_facts(index, MONKS_FOCUS, "monks_focus", FeatureSaveDcFact)
    if len(uses) != 1 or len(dcs) != 1:
        return None
    rule = dcs[0].dc
    if str(getattr(rule, "ability", "")) != "wisdom" or not isinstance(
        getattr(rule, "base", None), int
    ):
        return None
    score, _ = ability_score(index, state, AbilityScore.WISDOM)
    level = sum(c.level for c in state.classes or ())
    pb = proficiency_bonus(index, level) if rule.plus_proficiency_bonus else 0
    u = uses[0]
    return Focus(
        counter_id=f"{u.count_from.record_key}:{u.entitlement_key}",
        dc=rule.base + (score - 10) // 2 + pb,
        authorities={f"feature:{MONKS_FOCUS}": certify_template(index, MONKS_FOCUS)},
    )


def _focus_cost(index: AuthorityIndex, record: str, component: str) -> int | None:
    """A ``feature_use_cost`` in Focus Points at *record*/*component*."""
    found = typed_facts(index, record, component, FeatureUseCostFact)
    if len(found) != 1 or _ref(getattr(found[0], "uses_of", None)) != _FOCUS_REF:
        return None
    uses = found[0].uses
    return uses if isinstance(uses, int) and uses > 0 else None


@dataclass(frozen=True)
class Flurry:
    """Flurry of Blows: *times* Unarmed Strikes as one Bonus Action, for
    *cost* Focus Points."""

    times: int
    cost: int
    focus: Focus


def flurry(index: AuthorityIndex, state: Dnd5eCharacterState) -> Flurry | None:
    """Flurry of Blows when gained and typed (``bonus_action_package`` of
    Unarmed Strikes, its ``feature_use_cost``); else ``None``."""
    held = focus(index, state)
    if held is None:
        return None
    package = typed_facts(index, MONKS_FOCUS, "flurry_of_blows", BonusActionPackageFact)
    cost = _focus_cost(index, MONKS_FOCUS, "flurry_of_blows")
    if len(package) != 1 or cost is None:
        return None
    p = package[0]
    if tuple(p.takes) != ("glossary.unarmed_strike",) or not isinstance(p.times, int):
        return None
    return Flurry(times=p.times, cost=cost, focus=held)


@dataclass(frozen=True)
class FocusPackage:
    """Patient Defense or Step of the Wind for Focus: the actions *takes*,
    all as one Bonus Action, and whether a jump's distance doubles. For the
    movement and Dodge lanes (:func:`spend_focus` spends the cost)."""

    takes: tuple[str, ...]
    cost: int
    jump_distance_doubled: bool
    focus: Focus


def focus_package(
    index: AuthorityIndex, state: Dnd5eCharacterState, option: str
) -> FocusPackage | None:
    """*option* (``patient_defense``/``step_of_the_wind``) for Focus, when
    gained and typed; else ``None``. Its free half (one action as a Bonus
    Action) is a ``bonus_action_grant`` (:func:`.everyday.bonus_action_grants`)."""
    held = focus(index, state)
    if held is None:
        return None
    package = typed_facts(index, MONKS_FOCUS, option, BonusActionPackageFact)
    if len(package) != 1 or _ref(package[0].uses_of) != _FOCUS_REF:
        return None
    p = package[0]
    if p.times != 1 or not isinstance(p.uses, int):
        return None
    return FocusPackage(tuple(p.takes), p.uses, bool(p.jump_distance_doubled), held)


def unsettled_rest(character: TurnCharacter) -> str | None:
    """The rest instance whose recorded interruption is not yet settled, or
    ``None``. (#231 M2 recovery lane.)"""
    anchors = character.stored.state.rest_anchors
    episode = anchors.episode if anchors is not None else None
    if episode is None or episode.stopped_by is None:
        return None
    return episode.instance_id


def spend_focus(character: TurnCharacter, held: Focus, points: int) -> SheetEffect:
    """The absolute counter write spending *points* Focus Points, or refuse
    before any die when fewer are left, or while a rest's interruption is
    unsettled: what it earned (a Short Rest's Focus) and a waiting Uncanny
    Metabolism count the Points spent before it, never later ones (as Rage
    entry, :func:`.rage`)."""
    from afterworlds.pipeline.rpg.recovery import _counter, _effect

    unsettled = unsettled_rest(character)
    if unsettled is not None:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"rest {unsettled} has an unsettled interruption: settle it first "
            "(rest_step: interrupt), then spend Focus Points",
        )
    counter = _counter(character, held.counter_id)
    if counter is None or counter.maximum is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_STATE, "the character records no Focus Points"
        )
    if counter.expended + points > counter.maximum:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            f"{points} Focus Point{'s' if points > 1 else ''} needed, "
            f"{counter.maximum - counter.expended} left",
        )
    spent = counter.model_copy(update={"expended": counter.expended + points})
    return _effect(character, "usage_counter", spent.model_dump(mode="json"))


@dataclass(frozen=True)
class Stunning:
    """Stunning Strike: on a hit with a Monk weapon or an Unarmed Strike,
    once per turn, *cost* Focus Points for a Constitution save against the
    Focus DC. Failed: Stunned; succeeded: Speed halved and the next attack
    roll against it has Advantage. Either until the start of the Monk's
    next turn."""

    cost: int
    focus: Focus
    authorities: dict[str, str]


def stunning_strike(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Stunning | None:
    held = focus(index, state)
    if held is None or class_level(index, state, STUNNING_STRIKE) is None:
        return None
    cost = _focus_cost(index, STUNNING_STRIKE, "stunning_strike")
    rider = typed_facts(index, STUNNING_STRIKE, "stunning_strike", TurnRiderFact)
    trigger = typed_facts(index, STUNNING_STRIKE, "stunning_strike", FeatureTriggerFact)
    if cost is None or len(rider) != 1 or len(trigger) != 1:
        return None
    r, t = rider[0], trigger[0]
    until = r.until
    if (
        str(t.on) != "hit_with_monk_weapon_or_unarmed_strike"
        or not t.once_per_turn
        or str(r.save_ability) != "constitution"
        or _ref(r.dc_of) != _FOCUS_REF
        or str(r.on_failure_condition) != "stunned"
        or set(map(str, r.effects))
        != {"speed_halved", "next_attack_roll_against_has_advantage"}
        or (str(until.turn), str(until.turn_of), str(until.until))
        != ("next", "subject", "start_of_turn")
    ):
        return None
    return Stunning(
        cost=cost,
        focus=held,
        authorities={
            f"feature:{STUNNING_STRIKE}": certify_template(index, STUNNING_STRIKE)
        },
    )


#: A resisted Stunning Strike's two effects (its ``turn_rider`` names), each
#: its own active effect so the Advantage is spent by one attack roll while
#: the halved Speed lasts to the Monk's next turn start.
SPEED_HALVED = "speed_halved"
NEXT_ATTACK_ADVANTAGE = "next_attack_roll_against_has_advantage"


def stun_part(effect: ActiveEffect) -> str | None:
    """Which resisted-Stunning-Strike effect *effect* is, or ``None``."""
    if effect.source.record_key != STUNNING_STRIKE:
        return None
    for s in effect.selections or ():
        if isinstance(s, OptionChoice):
            return s.option_key
    return None


@dataclass(frozen=True)
class OpenHand:
    """Open Hand Technique on a Flurry of Blows hit: Addle, Push or Topple,
    each read from its typed rider."""

    options: frozenset[str]
    push_ft: int
    authorities: dict[str, str]


def open_hand(index: AuthorityIndex, state: Dnd5eCharacterState) -> OpenHand | None:
    """Open Hand Technique when gained and its trigger, choice and the three
    riders are typed as executed here; else ``None``."""
    if class_level(index, state, OPEN_HAND) is None:
        return None
    comp = "open_hand_technique"
    trigger = typed_facts(index, OPEN_HAND, comp, FeatureTriggerFact)
    choice = typed_facts(index, OPEN_HAND, comp, EffectOptionChoiceFact)
    addle = typed_facts(index, OPEN_HAND, "addle", TurnRiderFact)
    push = typed_facts(index, OPEN_HAND, "push", SaveRiderFact)
    topple = typed_facts(index, OPEN_HAND, "topple", SaveRiderFact)
    if any(len(f) != 1 for f in (trigger, choice, addle, push, topple)):
        return None
    a, p, t = addle[0], push[0], topple[0]
    if (
        str(trigger[0].on) != "flurry_of_blows_hit"
        or set(map(str, choice[0].options)) != {"addle", "push", "topple"}
        or set(map(str, a.effects)) != {"no_opportunity_attacks"}
        or (str(a.until.turn), str(a.until.turn_of), str(a.until.until))
        != ("next", "target", "start_of_turn")
        or (str(p.save_ability), _ref(p.dc_of)) != ("strength", _FOCUS_REF)
        or not isinstance(p.on_failure_push_ft, int)
        or p.target_max_size is not None  # no size limit is read here
        or (str(t.save_ability), _ref(t.dc_of), str(t.on_failure_condition))
        != ("dexterity", _FOCUS_REF, "prone")
    ):
        return None
    return OpenHand(
        options=frozenset({"addle", "push", "topple"}),
        push_ft=p.on_failure_push_ft,
        authorities={f"feature:{OPEN_HAND}": certify_template(index, OPEN_HAND)},
    )
