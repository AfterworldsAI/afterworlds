"""Defensive Reactions to a hit — CRD Issue 15d (#231 M2).

* **Uncanny Dodge** (``classes.md``:7012): *"When an attacker that you can
  see hits you with an attack roll, you can take a Reaction to halve the
  attack's damage against you (round down)."*
* **Deflect Attacks** (``classes.md``:5103-5105): *"When an attack roll hits
  you and its damage includes Bludgeoning, Piercing, or Slashing damage, you
  can take a Reaction to reduce the attack's total damage against you. The
  reduction equals 1d10 plus your Dexterity modifier and Monk level. If you
  reduce the damage to 0, you can expend 1 Focus Point to redirect ..."*

Each is read from the holder's own binding: the C28 (schema 40)
``hit_damage_reduction_reaction`` beside an ``action_economy`` Reaction, by
landed class (:func:`.recovery.typed_facts`). On a binding that types neither (C27)
nothing here executes and :func:`.defense.armor_class` keeps refusing the
attack before any die, as before.

**Who chooses.** The defending character's: the Sojourner's for their hero,
the GameMaster's for a classed companion (OD-M2-1; the decider is the
companion, so :class:`.steps.SequenceDice` asks the GameMaster). Never taken
for them. The question follows the damage dice, so the amount is known; a
hidden attack's question names no number, as Relentless Rage's (#231 Owner
ruling A).

**What the GameMaster states** (``RollProposal.hit_defense``, before any die,
required where an eligible defender could answer): whether the defender can
see the attacker (Uncanny Dodge), and the creatures it can see within the
redirect's range (5 feet after a melee attack; 60 feet, not behind Total
Cover, after a ranged one). The scene's map (#211) refuses a contradicted
range. Each named creature's save and damage are checked before any die.

**Order of application** (``playing-the-game.md``:1189): the reduction is an
adjustment, applied before each part's Resistance or Vulnerability. A
reduction of the attack's total over parts of several types is spread over
the parts where it saves the defender most (Vulnerable first, Immune last);
the source names no split, and that one favours the defender.

**What a take spends.** The defender's Reaction (``reactions_taken``; in a
tracked fight it is committed with the Turn), and for a redirect one Focus
Point (an absolute counter write). A decline spends nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    ConditionKind,
    DamageDieOptionFact,
    DamageType,
    FeatureSaveDcFact,
    FeatureUsesFact,
    HitDamageReductionReactionFact,
)
from afterworlds.models.rpg import HitDefense, RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.store import StoredCreature
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "DEFLECT_ATTACKS",
    "FAMILY",
    "UNCANNY_DODGE",
    "Answered",
    "Plan",
    "answer",
    "check_map",
    "executable_features",
    "plan",
]

UNCANNY_DODGE = "classes.rogue.uncanny_dodge"
DEFLECT_ATTACKS = "classes.monk.deflect_attacks"
FEATURES = (UNCANNY_DODGE, DEFLECT_ATTACKS)
FAMILY = "hit_damage_reduction_reaction"
#: #231 M2: the Goliath's Stone's Endurance (Giant Ancestry), keyed by its
#: species record (:func:`.species_traits.stone_reduction`).
STONE = "character_origins.goliath"
_NAMES = {
    UNCANNY_DODGE: "Uncanny Dodge",
    DEFLECT_ATTACKS: "Deflect Attacks",
    STONE: "Stone's Endurance",
}
DECLINE, NO_REDIRECT = "decline", "no_redirect"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _component(feature: str) -> str:
    return feature.rsplit(".", 1)[-1]


def typed(index: Any, feature: str) -> Any | None:
    """*feature*'s one typed reduction beside its typed Reaction cost, or
    ``None`` where the binding types it not (the hold stands)."""
    from afterworlds.pipeline.rpg.defense import facts_of
    from afterworlds.pipeline.rpg.recovery import typed_facts

    component = _component(feature)
    found = typed_facts(index, feature, component, HitDamageReductionReactionFact)
    costs = [
        f
        for f in facts_of(index, feature, component)
        if isinstance(f, ActionEconomyFact)
    ]
    if len(found) != 1 or len(costs) != 1 or costs[0].cost is not ActionCost.REACTION:
        return None
    return found[0]


def _gained(character: TurnCharacter) -> list[tuple[str, int]]:
    from afterworlds.pipeline.rpg.martial import class_level

    index = character.index
    assert index is not None  # noqa: S101 - callers read the binding first
    found = []
    for feature in FEATURES:
        level = class_level(index, character.stored.state, feature)
        if level is not None:
            found.append((feature, level))
    return found


def executable_features(character: TurnCharacter) -> frozenset[str]:
    """The defensive Reactions *character* has gained that its binding types:
    executed here, so :func:`.defense.armor_class` no longer holds them."""
    index = character.index
    if index is None:
        return frozenset()
    return frozenset(f for f, _ in _gained(character) if typed(index, f) is not None)


@dataclass(frozen=True)
class Rule:
    feature: str
    fact: Any
    #: The level of the class that grants it (the Monk level, for Deflect).
    level: int


@dataclass(frozen=True)
class Plan:
    """What the preflight settled before any die: the defender, the
    Reactions it may answer this attack with, and the GameMaster's facts."""

    defender: tuple[str, str]
    rules: tuple[Rule, ...]
    melee: bool
    #: The Sojourner's own hero (asked of them), else the GameMaster.
    hero: bool
    hidden: bool
    redirect: tuple[TurnSubject, ...] = ()
    authorities: dict[str, str] = field(default_factory=dict)
    #: The Turn's own character: named as the redirect's target, its
    #: Relentless Rage is asked at a drop to 0 (as a creature's hit on it).
    actor: str | None = None


def _modifier(character: TurnCharacter, ability: AbilityScore) -> int:
    from afterworlds.pipeline.rpg.recovery import _modifier

    index = character.index
    assert index is not None  # noqa: S101
    return _modifier(index, character, ability)


def _focus(character: TurnCharacter, ref: Any) -> tuple[Any, Any]:
    """The Focus Point uses the redirect spends (typed ``feature_uses`` at
    *ref*) and the character's counter of them (``None``: not recorded)."""
    from afterworlds.pipeline.rpg.defense import facts_of
    from afterworlds.pipeline.rpg.recovery import _counter

    index = character.index
    assert index is not None  # noqa: S101
    uses = [
        f
        for f in facts_of(index, str(ref.record_key), str(ref.component_key))
        if isinstance(f, FeatureUsesFact)
    ]
    if len(uses) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{ref.record_key}/{ref.component_key} types no single Focus use",
        )
    counter = _counter(
        character, f"{uses[0].count_from.record_key}:{uses[0].entitlement_key}"
    )
    return uses[0], counter


def _save_dc(character: TurnCharacter, ref: Any) -> int:
    from afterworlds.pipeline.rpg.checks import proficiency_bonus
    from afterworlds.pipeline.rpg.recovery import typed_facts

    index = character.index
    assert index is not None  # noqa: S101
    found = typed_facts(
        index, str(ref.record_key), str(ref.component_key), FeatureSaveDcFact
    )
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{ref.record_key}/{ref.component_key} types no single save DC",
        )
    dc = found[0].dc
    level = sum(c.level for c in character.stored.state.classes or ())
    bonus = proficiency_bonus(index, level) if dc.plus_proficiency_bonus else 0
    return int(dc.base) + _modifier(character, AbilityScore(str(dc.ability))) + bonus


def _redirect_die(character: TurnCharacter, ref: Any, level: int) -> str:
    from afterworlds.pipeline.rpg.recovery import typed_facts

    index = character.index
    assert index is not None  # noqa: S101
    found = typed_facts(
        index, str(ref.record_key), str(ref.component_key), DamageDieOptionFact
    )
    dice = (
        [r.die for r in found[0].die_by_level if r.level == level]
        if len(found) == 1
        else []
    )
    if len(dice) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{ref.record_key}/{ref.component_key} types no die at level {level}",
        )
    return str(dice[0])


def _includes(rule: Rule, types: set[DamageType]) -> bool:
    wanted = {str(t) for t in getattr(rule.fact, "damage_includes_any_of", ())}
    return not wanted or bool(wanted & {t.value for t in types})


def _name(subject: TurnSubject) -> str:
    stored = subject.stored
    if isinstance(stored, StoredCreature):
        return stored.display_name
    return stored.character_name


def _redirect_most(defender: TurnCharacter, rule: Rule) -> int:
    redirect = rule.fact.redirect
    die = _redirect_die(defender, redirect.damage_die_of, rule.level)
    dex = _modifier(defender, AbilityScore(str(redirect.damage_plus_ability)))
    return int(redirect.damage_die_rolls) * int(die[1:]) + dex


def plan(
    proposal: RollProposal,
    target: TurnSubject,
    subjects: dict[tuple[str, str], TurnSubject],
    *,
    melee: bool,
    reaction_spent: bool,
    damage_types: list[DamageType],
    attacker: TurnSubject | None = None,
    actor: TurnCharacter | None = None,
    sees: bool | None = None,
) -> Plan | None:
    """The defender's answerable Reactions to this attack, settled before any
    die, or ``None`` (nothing to ask). Refuses where it cannot be settled:
    no question can follow the die, or the GameMaster stated nothing.
    *actor*: the Turn's own character, which *subjects* does not hold; a
    redirect may name it. *sees*: the attack's own sight of the attacker
    (:func:`.vision.target_sees`), which a Reaction requiring it reads."""
    from afterworlds.pipeline.rpg import steps
    from afterworlds.pipeline.rpg.conditions import cannot_act

    stated = proposal.hit_defense
    if not isinstance(target, TurnCharacter) or target.index is None:
        if stated is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "hit_defense is stated only for a character target",
            )
        return None
    index = target.index
    rules = [
        Rule(f, fact, level)
        for f, level in _gained(target)
        if (fact := typed(index, f)) is not None
    ]
    # #231 M2: a Goliath's typed Stone's Endurance, with a Giant Ancestry use
    # left, on a creature attack's hit (:func:`.species_traits.hit_route`).
    from afterworlds.pipeline.rpg import species_traits

    stone = species_traits.benefit(target)
    if (
        stone is not None
        and species_traits.stone_answered(target)
        and species_traits.uses_left(target) > 0
    ):
        rules.append(Rule(STONE, species_traits.stone_reduction(stone), 0))
    if not rules:
        from afterworlds.pipeline.rpg import dodge

        # #231 M2 everyday: a Dodging target's sight is read by the Dodge;
        # one taken earlier this Turn reaches here through preview_effects.
        if stated is not None and not dodge.standing(target):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "hit_defense is stated only for a target holding a defensive "
                "Reaction this binding types",
            )
        return None
    rules = [r for r in rules if _includes(r, set(damage_types))]
    dead = target.stored.state.death_state
    if (
        not rules
        or reaction_spent
        or cannot_act(target, ActionCost.REACTION) is not None
        or (dead is not None and dead.dead)
    ):
        return None  # it cannot answer: nothing is asked or spent
    if not steps.can_decide():
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the target's {rules[0].feature} can change attacks against it and "
            "is not executable here",
        )
    if stated is None and any(r.feature != STONE for r in rules):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the target's {_NAMES[rules[0].feature]} can answer this attack: "
            "state hit_defense (sees_attacker; redirect_within)",
        )
    # Stone's Endurance alone reads no statement of sight or range.
    stated = stated or HitDefense(sees_attacker=False)
    unseen = _unseen(target, attacker, stated, subjects, sees)
    if unseen:
        raise _refuse(RefusalKind.INVALID_SELECTION, unseen)
    if any(getattr(r.fact, "requires_seeing_attacker", False) for r in rules):
        # Only a Reaction reading the sight is held to it (Deflect Attacks
        # and Stone's Endurance never are).
        from afterworlds.pipeline.rpg import vision

        vision.refuse_contradicted(stated.sees_attacker, sees)
    authorities = {
        f"feature:{r.feature}": certify_template(index, r.feature) for r in rules
    }
    if not stated.sees_attacker:
        rules = [
            r for r in rules if not getattr(r.fact, "requires_seeing_attacker", False)
        ]
    redirecting = [r for r in rules if getattr(r.fact, "redirect", None) is not None]
    if stated.redirect_within and not redirecting:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "redirect_within names creatures, but no Reaction of the target "
            "redirects this attack",
        )
    named: list[TurnSubject] = []
    mine = actor is not None and ("character", str(actor.subject_id))
    for ref in stated.redirect_within:
        ref_key = (ref.kind, str(ref.subject_id))
        found = actor if ref_key == mine else subjects.get(ref_key)
        if found is None or found.index is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "a redirect creature was not read for this turn",
            )
        named.append(found)
    if named:
        rule = redirecting[0]
        _redirect_check(target, rule, named, damage_types, actor)
        for ref in (rule.fact.redirect.damage_die_of, rule.fact.redirect.save_dc_of):
            key = str(ref.record_key)
            authorities[f"feature:{key}"] = certify_template(index, key)
    if not rules:
        return None
    return Plan(
        defender=("character", str(target.subject_id)),
        rules=tuple(rules),
        melee=melee,
        # An open companion carries its treatment; the hero none (the
        # sequence asks the GameMaster for the one, the Sojourner the other).
        hero=target.zero_hit_point_treatment is None,
        hidden=proposal.visibility.value == "hidden",
        redirect=tuple(named),
        authorities=authorities,
        actor=None if actor is None else str(actor.subject_id),
    )


def _unseen(
    defender: TurnCharacter,
    attacker: TurnSubject | None,
    stated: HitDefense,
    subjects: dict[tuple[str, str], TurnSubject],
    sees: bool | None = None,
) -> str | None:
    """What the record says the GameMaster's statement of sight cannot be:
    a Blinded defender sees no one, an Invisible creature is not seen
    (``rules-glossary.md`` Blinded, Invisible). ``None`` when nothing
    recorded contradicts it. With the attack's own sight (*sees*) the
    attacker's is that one's (a Blindsight or Truesight sees through
    both), checked by :func:`.vision.refuse_contradicted`."""

    def has(subject: Any, kind: ConditionKind) -> bool:
        conditions = getattr(subject.stored.state, "conditions", None) or ()
        return any(c.condition is kind for c in conditions)

    blind = has(defender, ConditionKind.BLINDED)
    if (
        stated.sees_attacker
        and sees is None
        and attacker is not None
        and (blind or has(attacker, ConditionKind.INVISIBLE))
    ):
        return (
            "sees_attacker: the defender is recorded Blinded or the attacker "
            "Invisible, so it does not see the attacker"
        )
    for ref in stated.redirect_within:
        found = subjects.get((ref.kind, str(ref.subject_id)))
        if found is not None and (blind or has(found, ConditionKind.INVISIBLE)):
            return (
                "a redirect creature must be seen: the defender is recorded "
                "Blinded or that creature Invisible"
            )
    return None


def _redirect_check(
    defender: TurnCharacter,
    rule: Rule,
    named: list[TurnSubject],
    damage_types: list[DamageType],
    actor: TurnCharacter | None = None,
) -> None:
    """Before any die: each named creature's save and the damage it could
    take of each of the attack's types, as the redirect would deal them. A
    character (the hero or a companion) is one too (``rules-glossary.md``
    Creature); the Turn's own character keeps its Relentless Rage, as on a
    creature's hit."""
    from afterworlds.pipeline.rpg import reaction_choices, saves
    from afterworlds.pipeline.rpg.damage import preflight

    redirect = rule.fact.redirect
    dc = _save_dc(defender, redirect.save_dc_of)
    most = _redirect_most(defender, rule)
    source = f"{rule.feature}/{_component(rule.feature)}"
    for creature in named:
        if creature.subject_id == defender.subject_id:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "a redirect names another creature"
            )
        death = creature.stored.state.death_state
        if death is not None and death.dead:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "a redirect names a dead creature"
            )
        if (
            isinstance(creature, TurnCreature)
            and reaction_choices.executable(creature, "roll_bonus") is not None
        ):
            # Its own roll Reaction would answer a save no operation binds (a
            # bystander's is the service's Burst hold: the adapter's savers).
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "a redirect creature's Reaction can change its save and is not "
                "executable here",
            )
        saves.prepare(creature, AbilityScore(str(redirect.save_ability)), dc, source)
        from afterworlds.pipeline.rpg import orc

        relentless = creature is actor
        kinds = tuple(dict.fromkeys(damage_types))
        for damage_type in kinds:
            preflight(
                creature,
                damage_type,
                most=most,
                relentless=relentless,
                hit_types=kinds,
                # A classed companion's is the GameMaster's (K-06).
                endurance=relentless or orc.gm_asks(creature),
            )


def check_map(proposal: RollProposal, subjects: Any, placement: Any) -> None:
    """Refuse, before any die, a ``redirect_within`` the scene's map
    contradicts (#211: the map reports geometry, Sojourn decides): defender
    and creature both placed precisely, farther apart than the redirect's
    range, or (after a ranged attack) no line within it clear of Total
    Cover. A hidden token's refusal reveals nothing; an unplaced one leaves
    the GameMaster's statement standing."""
    stated = proposal.hit_defense
    if placement is None or stated is None or not stated.redirect_within:
        return
    selection = proposal.creature_attack or proposal.weapon_attack
    if selection is None:
        return
    by_ref = {
        (
            ("creature" if isinstance(s, TurnCreature) else "character"),
            str(s.subject_id),
        ): s
        for s in subjects
    }
    defender = by_ref.get((selection.target.kind, str(selection.target.subject_id)))
    if defender is None:
        return
    melee = selection.range == "within_reach" and not getattr(
        selection, "thrown", False
    )
    limit = 5 if melee else 60
    for ref in stated.redirect_within:
        creature = by_ref.get((ref.kind, str(ref.subject_id)))
        if creature is None:
            continue
        feet = placement.feet(defender, creature)
        if feet is None:
            continue
        if feet <= limit and (
            melee or placement.open_within(defender, creature, limit)
        ):
            continue
        precise = _refuse(
            RefusalKind.INVALID_SELECTION,
            f"redirect_within: the scene's map places a named creature {feet} feet "
            f"from the defender{'' if feet > limit else ' behind Total Cover'}; "
            f"the redirect reaches {limit}",
        )
        if not placement.hidden([defender, creature]):
            raise precise
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "this action can't be resolved here yet"
        ) from precise


# ---------------------------------------------------------------------------
# After the damage dice
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Answered:
    """The hit's damage parts after the defender's answer, what the answer
    wrote, and whose Reaction it took."""

    parts: tuple[tuple[int, DamageType], ...]
    effects: tuple[SheetEffect, ...] = ()
    record: dict[str, object] | None = None
    reacted: tuple[str, str] | None = None
    #: The roll faces the answer drew (reduction, save, redirect damage).
    rolls: tuple[int, ...] = ()


def _spread(
    defender: TurnCharacter,
    parts: list[tuple[int, DamageType]],
    reduction: int,
    light: str | None,
) -> tuple[tuple[int, DamageType], ...]:
    """*parts* less *reduction* of their total, taken where a point saves
    the defender most (Vulnerable before ordinary before Resistant)."""
    from afterworlds.pipeline.rpg.damage import _modified
    from afterworlds.pipeline.rpg.defense import damage_responses

    index = defender.index
    assert index is not None  # noqa: S101
    weight = {
        t: _modified(index, 1000, damage_responses(defender, t, light))
        for _, t in parts
    }
    left = list(parts)
    for i in sorted(range(len(left)), key=lambda i: -weight[left[i][1]]):
        if reduction <= 0:
            break
        amount, kind = left[i]
        cut = min(amount, reduction)
        left[i] = (amount - cut, kind)
        reduction -= cut
    return tuple(left)


def _taken_in_run(
    dice: object, defender: tuple[str, str]
) -> set[tuple[str, str]] | None:
    """The run's own record of Reactions taken (the sequence dice's), which
    keeps one take per run where no fight tracks it (15b-48)."""
    from afterworlds.pipeline.rpg.rerolls import _source_of

    reacted = getattr(_source_of(dice), "_reacted", None)
    return reacted if isinstance(reacted, set) else None


def answer(
    plan: Plan | None,
    defender: TurnSubject,
    dice: Any,
    parts: list[tuple[int, DamageType]],
    *,
    label: str,
    light: str | None,
) -> Answered:
    """The defender's answer to a hit whose damage parts are rolled: asked
    (never assumed), then the reduction and any redirect. Unchanged parts
    when nothing can be asked."""
    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide

    unchanged = Answered(tuple(parts))
    if plan is None or not isinstance(defender, TurnCharacter):
        return unchanged
    run = _taken_in_run(dice, plan.defender)
    if run is not None and plan.defender in run:
        return unchanged  # an earlier operation of this run took it
    types = {t for a, t in parts if a > 0}
    total = sum(a for a, _ in parts)
    rules = [r for r in plan.rules if _includes(r, types)]
    if total <= 0 or not rules:
        return unchanged
    names = " or ".join(_NAMES[r.feature] for r in rules)
    if plan.hidden and plan.hero:
        prompt = f"An attack hits you. Use your Reaction ({names})?"
    else:
        dealt = ", ".join(f"{a} {t.value}" for a, t in parts)
        prompt = (
            f"{label} hits for {total} damage ({dealt}). Use the Reaction ({names})?"
        )
    chosen = decide(
        dice,
        DecisionRequest(
            decider=plan.defender,
            prompt=prompt,
            options=(
                *(
                    DecisionOption(
                        f"take:{r.feature}", f"Take it: {_NAMES[r.feature]}", ()
                    )
                    for r in rules
                ),
                DecisionOption(DECLINE, "Don't react", ()),
            ),
            source_refs=tuple(r.feature for r in rules),
        ),
    )
    record: dict[str, object] = {
        "features": [r.feature for r in rules],
        "chooser": "player" if plan.hero else "gamemaster",
        "decision": "decline" if chosen in (None, DECLINE) else chosen,
        "authorities": plan.authorities,
    }
    if chosen in (None, DECLINE):
        return Answered(tuple(parts), record=record)
    (rule,) = [r for r in rules if f"take:{r.feature}" == chosen]
    if run is not None:
        run.add(plan.defender)
    fact = rule.fact
    rolls: list[int] = []
    if fact.halved_round_down:
        reduction = total - total // 2
    else:
        reduction = _rolled_reduction(defender, rule, dice, rolls)
    reduction = min(total, reduction)
    reduced = _spread(defender, list(parts), reduction, light)
    record.update(
        {
            "feature": rule.feature,
            "before": total,
            "reduction": reduction,
            "after": total - reduction,
        }
    )
    effects: tuple[SheetEffect, ...] = ()
    if rule.feature == STONE:
        # One Giant Ancestry use (#231 M2), beside the Reaction.
        from afterworlds.pipeline.rpg import species_traits

        used, spent = species_traits.spend(defender, species_traits.GIANT_ANCESTRY)
        effects, record["giant_ancestry"] = (used,), spent
    if total - reduction <= 0 and getattr(fact, "redirect", None) is not None:
        effects, redirected = _redirect(
            plan, defender, rule, dice, sorted(types, key=str), rolls
        )
        record["redirect"] = redirected
    return Answered(reduced, effects, record, plan.defender, tuple(rolls))


def _rolled_reduction(
    defender: TurnCharacter, rule: Rule, dice: Any, rolls: list[int]
) -> int:
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    fact = rule.fact
    dice_fact = fact.reduction_dice
    drawn = request(
        dice,
        f"{dice_fact.count}{getattr(dice_fact.die, 'value', dice_fact.die)}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(defender.subject_id)),
            label=f"{_NAMES[rule.feature]} reduction",
            source_refs=(rule.feature,),
        ),
    )
    rolls.extend(drawn.raw_rolls)
    amount = drawn.chosen + int(dice_fact.modifier)
    if fact.reduction_plus_ability is not None:
        amount += _modifier(defender, AbilityScore(str(fact.reduction_plus_ability)))
    if fact.reduction_plus_class_level is not None:
        amount += rule.level
    return max(0, amount)


def _redirect(
    plan: Plan,
    defender: TurnCharacter,
    rule: Rule,
    dice: Any,
    types: list[DamageType],
    rolls: list[int],
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """Deflect Attacks' redirect, offered once the damage is 0: one Focus
    Point, a creature the GameMaster named in range, its Dexterity save,
    two Martial Arts dice plus Dexterity of the attack's type on a failure."""
    from afterworlds.models.enums import RollPurpose
    from afterworlds.pipeline.rpg import saves
    from afterworlds.pipeline.rpg.damage import (
        take_damage,
        with_relentless_rage,
        with_undead_fortitude,
    )
    from afterworlds.pipeline.rpg.dice import (
        DecisionOption,
        DecisionRequest,
        RollRequest,
        decide,
        request,
    )
    from afterworlds.pipeline.rpg.recovery import _effect

    redirect = rule.fact.redirect
    uses, counter = _focus(defender, redirect.cost_uses_of)
    cost = int(redirect.cost) * int(uses.expended_per_use)
    left = (
        None
        if counter is None or counter.maximum is None
        else counter.maximum - counter.expended
    )
    if not plan.redirect or left is None or left < cost:
        return (), {"offered": False, "focus_left": left}
    from afterworlds.pipeline.rpg.martial import unsettled_rest

    if unsettled_rest(defender) is not None:
        # No Focus is spent before a stopped rest's interruption is settled
        # (what it earned, and a waiting Uncanny Metabolism, count it).
        return (), {"offered": False, "focus_left": left, "rest_unsettled": True}
    secret = plan.hidden and plan.hero
    # A hidden hit's question names no damage type (Owner ruling A), so the
    # player picks only the creature; the type is then the attack's type that
    # deals it the most (ties: first in order), as the reduction is spread
    # where it saves the defender most: the source names no choice, and that
    # one favours the redirecting Monk.
    pairs = [(c, t) for c in plan.redirect for t in (types[:1] if secret else types)]
    # Ids by position: no creature id or damage type in what the player sees.
    options = [
        DecisionOption(
            f"redirect:{i}",
            f"Redirect onto {_name(c)}"
            + (f" ({t.value})" if len(types) > 1 and not secret else ""),
            (),
        )
        for i, (c, t) in enumerate(pairs)
    ]
    prompt = (
        "Expend Focus to redirect the attack's force?"
        if secret
        else f"The damage is 0. Expend {cost} Focus Point ({left} left) to "
        "redirect the attack's force?"
    )
    chosen = decide(
        dice,
        DecisionRequest(
            decider=plan.defender,
            prompt=prompt,
            options=(*options, DecisionOption(NO_REDIRECT, "Don't redirect", ())),
            source_refs=(rule.feature,),
        ),
    )
    picked = {f"redirect:{i}": pair for i, pair in enumerate(pairs)}.get(str(chosen))
    if picked is None:
        return (), {"offered": True, "decision": "no_redirect", "focus_left": left}
    creature, damage_type = picked
    sid = str(creature.subject_id)
    spent = counter.model_copy(update={"expended": counter.expended + cost})
    effects: list[SheetEffect] = [
        _effect(defender, "usage_counter", spent.model_dump(mode="json"))
    ]
    source = f"{rule.feature}/{_component(rule.feature)}"
    save = saves.roll(
        saves.prepare(
            creature,
            AbilityScore(str(redirect.save_ability)),
            _save_dc(defender, redirect.save_dc_of),
            source,
        ),
        dice,
    )
    rolls.extend(save.raw_rolls)
    record: dict[str, object] = {
        "offered": True,
        "decision": "redirect",
        "creature": {
            "kind": "creature" if isinstance(creature, TurnCreature) else "character",
            "subject_id": sid,
        },
        "damage_type": damage_type.value,
        "focus_before": left,
        "focus_after": left - cost,
        "save": save.provenance(),
    }
    if save.succeeded:
        return tuple(effects), record
    die = _redirect_die(defender, redirect.damage_die_of, rule.level)
    drawn = request(
        dice,
        f"{int(redirect.damage_die_rolls)}{die}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=plan.defender,
            label=f"{_NAMES[rule.feature]} redirect damage",
            source_refs=(rule.feature,),
        ),
    )
    rolls.extend(drawn.raw_rolls)
    amount = max(
        0,
        drawn.chosen
        + _modifier(defender, AbilityScore(str(redirect.damage_plus_ability))),
    )
    # The Turn's own character, or a classed companion the preflight offered
    # Relentless Endurance to (its Rage's save stays held there, #231 M2).
    from afterworlds.pipeline.rpg import orc

    relentless = isinstance(creature, TurnCharacter) and (
        plan.actor == sid or orc.gm_asks(creature)
    )
    if secret and len(types) > 1:
        # Pure reads; each type was checked against this creature before any
        # die (:func:`_redirect_check`).
        damage_type = max(
            types,
            key=lambda t: take_damage(
                creature, amount, t, critical=False, relentless=relentless
            ).taken,
        )
        record["damage_type"] = damage_type.value
        record["damage_type_chosen_by"] = "most_damage"
    taken = take_damage(
        creature, amount, damage_type, critical=False, relentless=relentless
    )
    if relentless:
        taken = with_relentless_rage(creature, taken, dice)
    taken = with_undead_fortitude(
        creature, taken, dice, critical=False, parts=((amount, damage_type),)
    )
    effects.extend(taken.effects)
    record["damage"] = taken.provenance()
    return tuple(effects), record
