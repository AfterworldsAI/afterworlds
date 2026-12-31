"""The recovery lane — CRD Issue 15d (#231) M2, D4.

One healing primitive (:func:`heal`) that every way of regaining Hit Points
runs through: the regain ceiling is the *effective* maximum (the stored
maximum less a recorded reduction, ``rules-glossary.md`` "Hit Points"); a
dead subject regains none; regaining any at 0 resets the death-save
counters and ends the fall's Unconscious, the subject staying Prone (the
existing lifecycle procedure, :func:`.lifecycle._regain`). Its consumers here:

* :func:`hit_point_dice` — a Short Rest's Hit Point Dice, one die at a time,
  the next decided after each roll (decision protocol 15b-35, readiness
  R-HPD; no numeric parameter);
* :func:`second_wind` — "1d10 plus your Fighter level", one use expended;
* :func:`lay_on_hands` — the Owner's ruling of 27 December 2026 as written:
  "Use the existing choices in M2. Let the player select any legal amount,
  with a separate 5-point cost to cure Poisoned.";
* :func:`healing_item` — a Potion of Healing drunk or administered, the item
  expended in the same record (the holdings CAS: ``ITEM_QUANTITY``).

**C28 facts.** The rules these read are landed schema 40 classes, typed by
the selected C28 release and read by class (:func:`typed_facts`). A binding
missing one (C27, or the fact removed) refuses by name before any die (no
product fallback).

**Operations.** ``second_wind``, ``lay_on_hands`` and ``healing_item``
(:func:`prepare`, :func:`resolve`; dispatched by the adapter, the Bonus
Action spent by :mod:`.economy`). Each choice is a 15b-35 decision, replayed
or asked one at a time by the action-resolution sequence (resume and reload;
a classed companion's asked of the GameMaster, A-41). The Lay on Hands pool
is never assumed: recorded at the feature's gain (:func:`gained_pool`) or by
the Long Rest that replenishes it (:func:`unrecorded_pool`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    BonusActionGrantFact,
    FeatureUsesFact,
    HealingFact,
    HealingPoolFact,
    HitPointDiceSpendFact,
    ItemStabilizationFact,
    ItemUsesFact,
    RestKind,
)
from afterworlds.models.dnd5e_state import (
    GrantSource,
    HitPoints,
    UsageCounter,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import lifecycle
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import cannot_act
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    RollRequest,
    decide,
    request,
)
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnCreature,
    TurnSubject,
    with_effects,
)

__all__ = [
    "Healed",
    "effective_maximum",
    "gained_pool",
    "heal",
    "healing_item",
    "hit_point_dice",
    "lay_on_hands",
    "prepare",
    "resolve",
    "second_wind",
    "typed_facts",
    "unrecorded_pool",
    "used_component",
]

#: The schema 40 fact classes this lane reads (C28, selected).
HEALING, FEATURE_USES = HealingFact, FeatureUsesFact
HIT_POINT_DICE_SPEND, HEALING_POOL = HitPointDiceSpendFact, HealingPoolFact
SHORT_REST_BENEFITS = ("glossary.short_rest", "benefits")
SECOND_WIND = ("classes.fighter.second_wind", "second_wind")
LAY_ON_HANDS = ("classes.paladin.lay_on_hands", "lay_on_hands")
LAY_ON_HANDS_COUNTER = "classes.paladin.lay_on_hands"
STOP, CURE, NO_CURE = "stop", "cure_poisoned", "no_cure"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def typed_facts[F](
    index: AuthorityIndex, record: str, component: str, kind: type[F]
) -> list[F]:
    """The facts of the landed schema 40 class *kind* at *record*/*component*."""
    return [f for f in facts_of(index, record, component) if isinstance(f, kind)]


def _single[F](index: AuthorityIndex, record: str, component: str, kind: type[F]) -> F:
    found = typed_facts(index, record, component, kind)
    if len(found) != 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} types {'no' if not found else 'two'} "
            f"{getattr(kind, 'FAMILY', kind.__name__)} under this binding; "
            "nothing was written",
        )
    return found[0]


def _who(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def _effect(
    subject: TurnSubject, target: str, value: object, op: str = "set"
) -> SheetEffect:
    kind, sid = _who(subject)
    return SheetEffect(
        target=target,
        operation=op,  # type: ignore[arg-type]
        value_json=json.dumps(value),
        subject_kind=kind,  # type: ignore[arg-type]
        subject_id=subject.subject_id,
    )


def effective_maximum(hp: HitPoints) -> int:
    """The regain ceiling: the stored maximum less a recorded reduction."""
    return max(0, hp.maximum - (hp.maximum_reduction or 0))


@dataclass(frozen=True)
class Healed:
    effects: tuple[SheetEffect, ...]
    record: dict[str, object]


def heal(subject: TurnSubject, amount: int, *, by: str) -> Healed:
    """*subject* regaining *amount* Hit Points from *by*, or a refusal
    before anything is written."""
    state = subject.stored.state
    hp, death = state.hit_points, state.death_state
    if hp is None or death is None or state.conditions is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the subject records no hit points, death state or conditions",
        )
    if death.dead:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a dead creature can't regain Hit Points; nothing was written",
        )
    if amount < 0:
        raise ValueError("a regain is never negative")
    base, ceiling = max(hp.current, 0), effective_maximum(hp)
    after = max(base, min(ceiling, base + amount))
    record: dict[str, object] = {
        "by": by,
        "rolled_amount": amount,
        "before": hp.current,
        "after": after,
        "regained": after - base,
        "ceiling": ceiling,
    }
    if after == base and hp.current == base:
        return Healed((), record)
    if base == 0 and after > 0:
        # At 0: counters reset, the fall's Unconscious ends, Prone stays.
        effects = lifecycle._regain(subject, after - hp.current)
        record["woke"] = True
    else:
        effects = [_effect(subject, "current_hp", after)]
    return Healed(tuple(effects), record)


def _modifier(
    index: AuthorityIndex, character: TurnCharacter, ability: AbilityScore
) -> int:
    score, _ = ability_score(index, character.stored.state, ability)
    return (score - 10) // 2


def _ask(
    dice: object,
    decider: TurnSubject,
    prompt: str,
    options: tuple[tuple[str, str], ...],
    source: str,
) -> str | None:
    """One fixed-option decision (15b-35); ``None`` without a decision
    source (a direct adapter call), in which case nothing is chosen."""
    return decide(
        dice,
        DecisionRequest(
            decider=_who(decider),
            prompt=prompt,
            options=tuple(DecisionOption(i, label, ()) for i, label in options),
            source_refs=(source,),
        ),
    )


def _roll(
    dice: object, roller: TurnSubject, count: int, die: str, label: str, source: str
) -> tuple[int, ...]:
    drawn = request(
        dice,  # type: ignore[arg-type]
        f"{count}{die}",
        RollRequest(
            purpose=RollPurpose.HEALING,
            roller=_who(roller),
            label=label,
            source_refs=(source,),
        ),
    )
    return drawn.raw_rolls


# ---------------------------------------------------------------------------
# Hit Point Dice (a Short Rest's)
# ---------------------------------------------------------------------------


def hit_point_dice(
    index: AuthorityIndex, character: TurnCharacter, dice: object
) -> tuple[tuple[SheetEffect, ...], dict[str, object], dict[str, str]]:
    """A Short Rest's Hit Point Dice: while a die is unspent and the
    character is below its effective maximum, the player picks a die size
    to spend or stops; each spent die is rolled, the typed ability modifier
    added, at least the typed minimum regained. Absolute effects (current
    Hit Points, the pools, death state) so a replay changes nothing."""
    record, component = SHORT_REST_BENEFITS
    rule = _single(index, record, component, HIT_POINT_DICE_SPEND)
    if rule.on is not RestKind.SHORT_REST or not rule.decide_after_each_roll:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} is not a Short Rest's one-at-a-time spend "
            "under this binding",
        )
    authorities = {f"source:{record}": certify_template(index, record)}
    bonus = _modifier(index, character, rule.adds)
    current = character
    pools = list(character.stored.state.hit_point_dice or ())
    spent: list[dict[str, object]] = []
    effects: tuple[SheetEffect, ...] = ()
    while True:
        hp = current.stored.state.hit_points
        assert hp is not None  # noqa: S101 — rest.prepare checked
        left = [p for p in pools if p.expended < p.total]
        if not left:
            ended = "no_dice_left"
            break
        if max(hp.current, 0) >= effective_maximum(hp):
            ended = "at_maximum"  # a die would restore nothing
            break
        chosen = _ask(
            dice,
            character,
            f"Hit Points {hp.current}/{effective_maximum(hp)}. Spend a Hit Point "
            "Die (roll it, add your "
            f"{rule.adds.value.title()} modifier, {bonus:+d})?",
            (
                *((p.die.value, f"Spend a {p.die.value}") for p in left),
                (STOP, "Stop spending"),
            ),
            f"{record}/{component}",
        )
        if chosen is None or chosen == STOP:
            ended = "not_asked" if chosen is None else "stopped"
            break
        (pool,) = [p for p in left if p.die.value == chosen]
        (face,) = _roll(
            dice, character, 1, pool.die.value, "Hit Point Die", f"{record}/{component}"
        )
        healed = heal(
            current, max(rule.minimum_per_die, face + bonus), by=f"{record}/{component}"
        )
        pools = [
            p.model_copy(update={"expended": p.expended + 1}) if p is pool else p
            for p in pools
        ]
        spent.append({"die": pool.die.value, "face": face, **healed.record})
        effects = (*effects, *healed.effects)
        current = with_effects(current, list(healed.effects))
    if spent:
        effects = (
            *effects,
            _effect(
                character,
                "hit_point_dice",
                [p.model_dump(mode="json") for p in pools],
            ),
        )
    return effects, {"ended": ended, "modifier": bonus, "dice": spent}, authorities


# ---------------------------------------------------------------------------
# Second Wind
# ---------------------------------------------------------------------------


def _counter(character: TurnCharacter, counter_id: str) -> UsageCounter | None:
    return next(
        (
            c
            for c in character.stored.state.usage_counters or ()
            if c.counter_id == counter_id
        ),
        None,
    )


def second_wind(
    index: AuthorityIndex, character: TurnCharacter, dice: object
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """Second Wind: one typed use expended, 1d10 plus the Fighter level
    regained (C28 ``healing`` with ``plus_class_level``)."""
    record, component = SECOND_WIND
    uses = [
        f for f in facts_of(index, record, component) if isinstance(f, FeatureUsesFact)
    ]
    healing = _single(index, record, component, HEALING)
    plus = getattr(healing, "plus_class_level", None)
    if len(uses) != 1 or healing.dice is None or plus is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} types no use count and class-level healing "
            "under this binding; nothing was written",
        )
    counter = _counter(
        character, f"{uses[0].count_from.record_key}:{uses[0].entitlement_key}"
    )
    if counter is None or counter.maximum is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the character records no Second Wind uses",
        )
    if counter.expended + uses[0].expended_per_use > counter.maximum:
        raise _refuse(RefusalKind.INVALID_SELECTION, "no use of Second Wind is left")
    level = next(
        (
            c.level
            for c in character.stored.state.classes or ()
            if c.class_record_key == plus
        ),
        None,
    )
    if level is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the character has no {plus} level"
        )
    faces = _roll(
        dice,
        character,
        healing.dice.count,
        healing.dice.die.value,
        "Second Wind",
        f"{record}/{component}",
    )
    amount = sum(faces) + healing.dice.modifier + level
    healed = heal(character, amount, by=f"{record}/{component}")
    spent = counter.model_copy(
        update={"expended": counter.expended + uses[0].expended_per_use}
    )
    return (
        (
            *healed.effects,
            _effect(character, "usage_counter", spent.model_dump(mode="json")),
        ),
        {
            "feature": record,
            "faces": list(faces),
            "class_level": level,
            "uses_expended_before": counter.expended,
            "uses_expended_after": spent.expended,
            "authorities": {f"source:{record}": certify_template(index, record)},
            **healed.record,
        },
    )


# ---------------------------------------------------------------------------
# Lay on Hands (Owner ruling, 27 December 2026)
# ---------------------------------------------------------------------------


def lay_on_hands(
    index: AuthorityIndex,
    paladin: TurnCharacter,
    target: TurnSubject,
    dice: object,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """Draw on the pool (five times the Paladin level, refilled on a Long
    Rest): the player picks the cure of Poisoned for its separate cost (when
    the target is Poisoned and the pool holds it), then any legal amount
    from what remains, each a fixed option. Nothing is drawn or written
    without a choice. A pool the sheet does not record refuses (MISSING_STATE):
    it is recorded at the feature's gain (:func:`gained_pool`) or by a Long
    Rest (:func:`unrecorded_pool`), never assumed."""
    record, component = LAY_ON_HANDS
    pool = _single(index, record, component, HEALING_POOL)
    level = next(
        (
            c.level
            for c in paladin.stored.state.classes or ()
            if c.class_record_key == pool.pool.class_record_key
        ),
        None,
    )
    if level is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no Paladin level"
        )
    size = pool.pool.times * level
    counter = _counter(paladin, LAY_ON_HANDS_COUNTER)
    if counter is None:
        # Never a free pool: what was drawn before it was recorded is unknown.
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the sheet records no Lay on Hands pool, so what is left of it is "
            "unknown; it is recorded full when the Paladin gains the feature "
            "or finishes a Long Rest",
        )
    counter = counter.model_copy(update={"maximum": size})  # grows with the level
    remaining = size - counter.expended
    if remaining <= 0:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the Lay on Hands pool is empty")
    source = f"{record}/{component}"
    poisoned = [
        c
        for c in target.stored.state.conditions or ()
        if c.condition is pool.cure.condition
    ]
    cost = 0
    effects: list[SheetEffect] = []
    record_out: dict[str, object] = {
        "feature": record,
        "pool": size,
        "remaining_before": remaining,
        "authorities": {f"source:{record}": certify_template(index, record)},
    }
    if poisoned and remaining >= pool.cure.cost:
        chosen = _ask(
            dice,
            paladin,
            f"Lay on Hands ({remaining} points left): spend "
            f"{pool.cure.cost} to remove the Poisoned condition? Those points "
            "restore no Hit Points.",
            ((CURE, f"Cure Poisoned ({pool.cure.cost} points)"), (NO_CURE, "No cure")),
            source,
        )
        if chosen is None:
            raise _refuse(RefusalKind.MISSING_STATE, "ask the player about the cure")
        if chosen == CURE:
            cost = pool.cure.cost
            effects += [
                _effect(
                    target,
                    "conditions",
                    {"instance_id": c.instance_id},
                    "clear_condition",
                )
                for c in poisoned
            ]
            record_out["cured"] = pool.cure.condition.value
    left = remaining - cost
    amount = 0
    if left and (not cost or pool.cure_combines_with_amount):
        floor = 0 if cost else 1  # a use draws something
        chosen = _ask(
            dice,
            paladin,
            f"Lay on Hands: restore how many Hit Points ({left} points left)?",
            tuple((str(n), f"{n}") for n in range(floor, left + 1)),
            source,
        )
        if chosen is None:
            raise _refuse(RefusalKind.MISSING_STATE, "ask the player for the amount")
        amount = int(chosen)
    if not cost and not amount:
        raise _refuse(RefusalKind.INVALID_SELECTION, "Lay on Hands draws nothing")
    if amount:
        healed = heal(target, amount, by=source)
        effects += healed.effects
        record_out["healing"] = healed.record
    spent = counter.model_copy(update={"expended": counter.expended + cost + amount})
    effects.append(_effect(paladin, "usage_counter", spent.model_dump(mode="json")))
    record_out |= {"drawn": cost + amount, "remaining_after": size - spent.expended}
    return tuple(effects), record_out


# ---------------------------------------------------------------------------
# Healing items
# ---------------------------------------------------------------------------


def healing_item(
    index: AuthorityIndex,
    holder: TurnCharacter,
    item_id: object,
    target: TurnSubject,
    dice: object,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """A held healing item (a Potion of Healing) drunk by *holder* or
    administered to *target*: its typed healing rolled and regained, the
    item expended in the same record (``ITEM_QUANTITY``: the holdings CAS
    the Turn commits by), so a retry never spends it twice."""
    item = next((i for i in holder.items if str(i.item_id) == str(item_id)), None)
    if item is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character holds no such item")
    if item.quantity < 1:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"no {item.record_key} is left")
    # The item's own component (``…potion_of_healing/potion_of_healing``).
    component = item.record_key.rsplit(".", 1)[-1]
    typed = typed_facts(index, item.record_key, component, HEALING)
    if len(typed) != 1 or typed[0].dice is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{item.record_key} types no healing under this binding; nothing was "
            "written",
        )
    expr = typed[0].dice
    source = f"{item.record_key}/{component}"
    # The one who drinks or administers it rolls (in a player-rolled story the
    # hero's die is the Sojourner's; a companion's or creature's never is).
    faces = _roll(dice, holder, expr.count, expr.die.value, item.record_key, source)
    healed = heal(
        target, sum(faces) + expr.modifier + (typed[0].flat_amount or 0), by=source
    )
    spend = SheetEffect(
        target=ITEM_QUANTITY,
        operation="delta",
        value_json=json.dumps({"item_id": str(item.item_id), "spend": 1}),
        subject_kind="character",
        subject_id=holder.subject_id,
    )
    return (spend, *healed.effects), {
        "item_id": str(item.item_id),
        "record": item.record_key,
        "quantity_before": item.quantity,
        "faces": list(faces),
        "administered": _who(target) != _who(holder),
        "authorities": {
            f"source:{item.record_key}": certify_template(index, item.record_key)
        },
        **healed.record,
    }


ITEM_USES, ITEM_STABILIZATION = ItemUsesFact, ItemStabilizationFact


def stabilizes(index: AuthorityIndex, record: str, component: str) -> bool:
    """Whether *record*/*component* is a typed stabilizing item (a Healer's
    Kit: C28 ``item_stabilization`` with the Utilize action)."""
    found = typed_facts(index, record, component, ITEM_STABILIZATION)
    return len(found) == 1 and found[0].action == "glossary.utilize"


def _unconscious(subject: TurnSubject) -> bool:
    """Whether *subject* is Unconscious by its effective conditions (records
    and what they imply), never inferred from 0 Hit Points alone."""
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.pipeline.rpg.conditions import effective

    if subject.index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the target's binding was not read")
    return any(
        e.condition is ConditionKind.UNCONSCIOUS
        for e in effective(subject, subject.index)
    )


def healers_kit(
    index: AuthorityIndex,
    holder: TurnCharacter,
    item_id: object,
    target: TurnSubject,
    dice: object,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """A Healer's Kit (C28 ``item_uses`` 10, ``item_stabilization``): with
    the Utilize action, one use expended, a creature at 0 Hit Points becomes
    Stable, no check. The uses left are the item's recorded charges, never
    assumed (an unrecorded kit refuses); the spend is the holdings CAS."""
    item = next((i for i in holder.items if str(i.item_id) == str(item_id)), None)
    if item is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character holds no such item")
    component = item.record_key.rsplit(".", 1)[-1]
    rule = _single(index, item.record_key, component, ITEM_STABILIZATION)
    uses = _single(index, item.record_key, component, ITEM_USES)
    if item.quantity != 1:
        # shortcut: one charges count per holding; a stack of kits would share it.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a stack of Healer's Kits records one count of uses; each kit is "
            "used from a holding of its own",
        )
    if item.charges_remaining is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the kit records no uses left, so what is left of it is unknown; a "
            "new kit records its uses when it is created",
        )
    if not 0 <= item.charges_remaining <= uses.uses:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the kit records {item.charges_remaining} uses left, outside the "
            f"0 to {uses.uses} a Healer's Kit has",
        )
    if item.charges_remaining < rule.expends_uses:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the Healer's Kit has no uses left"
        )
    hp = target.stored.state.hit_points
    if (
        hp is None
        or hp.current != rule.target_at_hit_points
        or not lifecycle.dying(target)
        or rule.outcome != "stable"
        or not _unconscious(target)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a Healer's Kit stabilizes an Unconscious creature that has 0 Hit "
            "Points and is not already Stable",
        )
    after, interval = lifecycle._becomes_stable(target, dice)  # type: ignore[arg-type]  # noqa: SLF001
    left = item.charges_remaining - rule.expends_uses
    spend = SheetEffect(
        target=ITEM_QUANTITY,
        operation="set",
        value_json=json.dumps({"item_id": str(item.item_id), "charges": left}),
        subject_kind="character",
        subject_id=holder.subject_id,
    )
    return (
        spend,
        _effect(target, "death_state", after.model_dump(mode="json")),
    ), {
        "item_id": str(item.item_id),
        "record": item.record_key,
        "stabilized": True,
        "uses_before": item.charges_remaining,
        "uses_after": left,
        "recovery_rolls": list(interval),
        "authorities": {
            f"source:{item.record_key}": certify_template(index, item.record_key)
        },
    }


# ---------------------------------------------------------------------------
# The Lay on Hands pool's record: at the feature's gain, and on a Long Rest
# ---------------------------------------------------------------------------


def _pool_rule(index: AuthorityIndex) -> Any | None:
    found = typed_facts(index, *LAY_ON_HANDS, HEALING_POOL)
    return found[0] if len(found) == 1 else None


def _feature_level(index: AuthorityIndex, class_key: str) -> int | None:
    return next(
        (
            e.level
            for e in index.progression(class_key)
            if e.entitlement_key == LAY_ON_HANDS[0]
        ),
        None,
    )


def _full(rule: Any, level: int) -> UsageCounter:
    return UsageCounter(
        counter_id=LAY_ON_HANDS_COUNTER,
        source=GrantSource(record_key=LAY_ON_HANDS[0], component_key=LAY_ON_HANDS[1]),
        maximum=rule.pool.times * level,
        expended=0,
    )


def gained_pool(
    index: AuthorityIndex, counters: list[UsageCounter], class_key: str, level: int
) -> list[UsageCounter]:
    """*counters* after a gain of *class_key* *level*: the pool recorded full
    at the level that brings Lay on Hands; its maximum grown on a later gain,
    what was drawn kept. A pool unrecorded at a later gain stays unrecorded
    (what was drawn is unknown). Untyped: unchanged."""
    rule = _pool_rule(index)
    if rule is None or rule.pool.class_record_key != class_key:
        return counters
    held = [c for c in counters if c.counter_id == LAY_ON_HANDS_COUNTER]
    if held:
        grown = held[0].model_copy(update={"maximum": rule.pool.times * level})
        return [grown if c is held[0] else c for c in counters]
    if _feature_level(index, class_key) == level:
        return [*counters, _full(rule, level)]
    return counters


def unrecorded_pool(
    index: AuthorityIndex, state: Any, kind: RestKind
) -> UsageCounter | None:
    """The pool a finished rest records full when the sheet records none:
    the typed rest that replenishes it, a character holding the feature."""
    rule = _pool_rule(index)
    if rule is None or rule.replenished_on is not kind:
        return None
    return _unrecorded(index, state)


def created_pool(index: AuthorityIndex, state: Any) -> Any:
    """*state*, a character being created, with its pool recorded full: a
    new character has drawn on nothing (creation is its provenance)."""
    pool = _unrecorded(index, state)
    if pool is None:
        return state
    held = tuple(state.usage_counters or ())
    return state.model_copy(update={"usage_counters": (*held, pool)})


def _unrecorded(index: AuthorityIndex, state: Any) -> UsageCounter | None:
    if any(c.counter_id == LAY_ON_HANDS_COUNTER for c in state.usage_counters or ()):
        return None
    rule = _pool_rule(index)
    if rule is None:
        return None
    class_key = rule.pool.class_record_key
    level = next(
        (c.level for c in state.classes or () if c.class_record_key == class_key),
        None,
    )
    gained = _feature_level(index, class_key)
    if level is None or gained is None or level < gained:
        return None
    return _full(rule, level)


# ---------------------------------------------------------------------------
# The operations (second_wind, lay_on_hands, healing_item)
# ---------------------------------------------------------------------------


def _foreign() -> tuple[str, ...]:
    """What these operations never name: a ``rage``'s other selections less
    ``subject`` (the target) and ``healing_item_id``, and ``rage``."""
    from afterworlds.pipeline.rpg import rage

    keep = ("subject", "healing_item_id", "recipient_within", "utilize_as")
    return (*(n for n in rage._OTHER_SELECTIONS if n not in keep), "rage")


#: A Potion of Healing reaches "another creature within 5 feet of yourself"
#: (``equipment.md``:1596): a fixed 5 feet, not the user's reach. C28 types
#: no range for it. shortcut: source constant until a range fact lands.
POTION_FEET = 5
UNARMED_STRIKE = "glossary.unarmed_strike"
FAST_HANDS = ("classes.rogue.thief.fast_hands", "use_an_object")


def _touch_feet(index: AuthorityIndex) -> int:
    """A touch (Lay on Hands, ``classes.md``:5548): within the toucher's
    reach, its typed Unarmed Strike reach."""
    from afterworlds.ingestion.mechanical.representation import AttackReachFact

    reach = [
        f
        for f in facts_of(index, UNARMED_STRIKE, "definition")
        if isinstance(f, AttackReachFact)
    ]
    if len(reach) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{UNARMED_STRIKE}'s reach is not typed"
        )
    return int(reach[0].reach_feet)


def recipient_feet(proposal: RollProposal, user: TurnCharacter) -> int | None:
    """How near another recipient must be: a touch's reach, a potion's 5
    feet; ``None`` for a Healer's Kit (its text states no distance, so the
    GameMaster narrates who the user can reach) and Second Wind (itself)."""
    index = user.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the user's binding was not read")
    if proposal.operation == Operation.LAY_ON_HANDS.value:
        return _touch_feet(index)
    if proposal.operation == Operation.HEALING_ITEM.value:
        return (
            None
            if stabilizes(index, *used_component(proposal, user))
            else (POTION_FEET)
        )
    return None


def fast_hands(index: AuthorityIndex, user: TurnCharacter) -> bool:
    """Whether *user* may take the Utilize action as a Bonus Action: a gained
    Fast Hands (C28 ``bonus_action_grant`` of ``glossary.utilize``)."""
    from afterworlds.pipeline.rpg.martial import class_level

    if class_level(index, user.stored.state, FAST_HANDS[0]) is None:
        return False
    found = typed_facts(index, *FAST_HANDS, BonusActionGrantFact)
    return (
        len(found) == 1
        and found[0].while_gate is None
        and "glossary.utilize" in {str(g) for g in found[0].grants}
    )


def utilize_cost(proposal: RollProposal, user: TurnCharacter) -> ActionCost:
    """The slot a Healer's Kit's Utilize action takes: the action, or as the
    player says (``utilize_as``) a Bonus Action with Fast Hands."""
    if proposal.utilize_as != "bonus_action":
        return ActionCost.ACTION
    if user.index is None or not fast_hands(user.index, user):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "utilize_as bonus_action needs a feature that lets the user take the "
            "Utilize action as a Bonus Action (Fast Hands)",
        )
    return ActionCost.BONUS_ACTION


def check_map(
    proposal: RollProposal,
    hero: TurnSubject,
    subjects: Any,
    placement: Any,
) -> None:
    """Refuse, before any die, ``recipient_within`` the scene's map
    contradicts (#211: the map reports geometry, Sojourn decides): user and
    recipient both placed precisely, farther apart than the operation's
    distance. A coarse, stale or missing placement leaves the GameMaster's
    statement standing; a hidden token's refusal reveals nothing."""
    if placement is None or proposal.recipient_within is not True:
        return
    if proposal.subject is None:
        return
    from afterworlds.pipeline.rpg.aura_reach import token_ref

    by_ref = {token_ref(s): s for s in (hero, *subjects)}
    actor = proposal.actor
    user = by_ref.get(
        token_ref(hero) if actor is None else f"{actor.kind}:{actor.subject_id}"
    )
    target = by_ref.get(f"{proposal.subject.kind}:{proposal.subject.subject_id}")
    if not isinstance(user, TurnCharacter) or target is None:
        return
    limit = recipient_feet(proposal, user)
    feet = placement.feet(user, target)
    if limit is None or feet is None or feet <= limit:
        return
    precise = _refuse(
        RefusalKind.INVALID_SELECTION,
        f"recipient_within: the scene's map places the recipient {feet} feet "
        f"away; {proposal.operation} reaches {limit}",
    )
    if not placement.hidden([user, target]):
        raise precise
    raise _refuse(
        RefusalKind.INVALID_SELECTION, "this action can't be resolved here yet"
    ) from precise


class _Checked(Exception):
    """Raised at the first die or question of a preflight run: everything
    that could refuse before it has passed."""


class _Preflight:
    def roll(self, expression: str) -> object:
        raise _Checked

    def decide(self, described: DecisionRequest) -> str:
        raise _Checked


def used_component(proposal: RollProposal, user: TurnCharacter) -> tuple[str, str]:
    """The record and component whose typed cost *proposal* spends."""
    if proposal.operation == Operation.SECOND_WIND.value:
        return SECOND_WIND
    if proposal.operation == Operation.LAY_ON_HANDS.value:
        return LAY_ON_HANDS
    item = next((i for i in user.items if i.item_id == proposal.healing_item_id), None)
    if item is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "healing_item names an item the character holds (healing_item_id)",
        )
    return item.record_key, item.record_key.rsplit(".", 1)[-1]


def _target(
    proposal: RollProposal,
    user: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject:
    if proposal.subject is None:
        return user
    return lifecycle._named(proposal, user, subjects)  # noqa: SLF001


def _run(
    proposal: RollProposal,
    user: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    dice: object,
) -> tuple[tuple[SheetEffect, ...], dict[str, object], TurnSubject]:
    named = [
        n for n in _foreign() if getattr(proposal, n, None) not in (None, (), False)
    ]
    if named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} names none of: {', '.join(named)}",
        )
    index = user.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the user's binding was not read")
    kit = proposal.operation == Operation.HEALING_ITEM.value and stabilizes(
        index, *used_component(proposal, user)
    )
    cost = utilize_cost(proposal, user) if kit else ActionCost.BONUS_ACTION
    if not kit and proposal.utilize_as is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "utilize_as is for a Healer's Kit's Utilize action only",
        )
    blocked = cannot_act(user, cost)
    if blocked:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"the user cannot act ({blocked})")
    _typed(proposal, user, index, kit)
    target = _target(proposal, user, subjects)
    limit = recipient_feet(proposal, user)
    if target is user or limit is None:
        if proposal.recipient_within is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"recipient_within is stated only for {proposal.operation} on "
                "another creature",
            )
    elif proposal.recipient_within is not True:
        # The source's distance, judged by the GameMaster (the map, where it
        # places both, checks the statement: :func:`check_map`).
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} reaches another creature within {limit} feet; "
            "state recipient_within: true only when it is",
        )
    death = target.stored.state.death_state
    if death is not None and death.dead:
        # Before any die: :func:`heal` would refuse only after the roll.
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "a dead creature can't regain Hit Points"
        )
    if proposal.operation == Operation.SECOND_WIND.value:
        if target is not user:
            raise _refuse(RefusalKind.INVALID_SELECTION, "Second Wind heals its user")
        from afterworlds.pipeline.rpg import athlete

        # #231 M2 AC3: Tactical Shift's move, read before the die, asked after.
        shift = athlete.prepare(proposal, user)
        effects, record = second_wind(index, user, dice)
        moved = athlete.outcome(shift, dice, user)
        if shift is not None and moved is not None:
            authorities = record["authorities"]
            assert isinstance(authorities, dict)  # noqa: S101 — second_wind's
            record |= {
                athlete.TACTICAL_SHIFT.key: moved,
                "authorities": {**authorities, **shift.authorities},
            }
    elif proposal.operation == Operation.LAY_ON_HANDS.value:
        effects, record = lay_on_hands(index, user, target, dice)
    else:
        if proposal.healing_item_id is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "healing_item names healing_item_id"
            )
        run = healers_kit if kit else healing_item
        effects, record = run(index, user, proposal.healing_item_id, target, dice)
    return effects, record, target


def _typed(
    proposal: RollProposal, user: TurnCharacter, index: AuthorityIndex, kit: bool
) -> None:
    """The operation's own rule is typed, checked first so an untyped one is
    refused as untyped, not for a distance or target it never reaches."""
    if proposal.operation == Operation.LAY_ON_HANDS.value:
        _single(index, *LAY_ON_HANDS, HEALING_POOL)
    elif proposal.operation == Operation.HEALING_ITEM.value and not kit:
        record, component = used_component(proposal, user)
        if len(typed_facts(index, record, component, HEALING)) != 1:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{record} types no healing or stabilization under this binding; "
                "nothing was written",
            )


def _certified(proposal: RollProposal, user: TurnCharacter) -> Any:
    if user.index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the user's binding was not read")
    return certify(Operation(proposal.operation or ""), user.index)


def prepare(
    proposal: RollProposal,
    user: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    """Every refusal of *proposal* before its first die or question: the
    operation run to that point and stopped (nothing drawn or written)."""
    _certified(proposal, user)
    try:
        _run(proposal, user, subjects, _Preflight())
    except _Checked:
        return


def resolve(
    proposal: RollProposal,
    user: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    dice: object,
) -> tuple[tuple[SheetEffect, ...], str, tuple[int, ...]]:
    """The operation's effects, its provenance, and the faces it rolled."""
    certificate = _certified(proposal, user)
    effects, record, target = _run(proposal, user, subjects, dice)
    kind, sid = _who(target)
    provenance = {
        "operation": proposal.operation,
        "certificate": certificate.as_json(),
        "user": {"kind": "character", "subject_id": str(user.subject_id)},
        "target": {"kind": kind, "subject_id": sid},
        **record,
    }
    faces = record.get("faces")
    rolled = tuple(int(f) for f in faces) if isinstance(faces, list) else ()
    return effects, json.dumps(provenance, sort_keys=True), rolled
