"""Apply code-derived sheet effects to typed character or creature state —
CRD Issues 2b and 15c.

Pure: returns the new state, writes nothing. The caller commits it by
compare-and-swap against the revision and binding the turn read.

* ``current_hp`` ``delta``/``set``: no floor (ADR-0003 Decision 2); only the
  retained D&D 5e rule ``current <= maximum`` caps it.
* ``spell_slot.<level>`` ``delta``/``set``: adjusts *expended* slots in the one
  pool that has that level; a level held by several pools (Pact Magic beside
  Spellcasting) is ambiguous and refused rather than guessed.
  ``0 <= expended <= total`` is structural.
* ``apply_condition``: a typed :class:`ConditionInstance` (``condition``,
  ``visibility``, optional ``level``, ``source``, ``instance_id``).
* ``clear_condition``: by ``instance_id``, or every instance of ``condition``.
* ``heroic_inspiration`` ``set``: a character's whether it has Heroic
  Inspiration (CRD Issue 15d), a boolean.
* ``hit_point_dice``, ``hit_point_maximum_reduction``, ``ability_adjustments``
  ``set`` (CRD Issue 15d M2, D4 recovery): a character's pools with only
  ``expended`` changed; the maximum's reduction; the adjustments with only
  reductions removed. Each set whole, so a replay is a no-op.
* ``creature_species`` ``set``: a creature's whole
  :class:`CreatureSpeciesSelection` (CRD Issue 15c, bounded species input);
  only on a creature that records none under the same binding. Eligibility is the state
  validation's, rechecked when the turn commits.

Anything else, or a family the state does not record, raises ``ValueError``.
"""

from __future__ import annotations

import json
from typing import cast
from uuid import uuid4

from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ActiveEffect,
    ChoiceRecord,
    ConditionInstance,
    CreatureSpeciesSelection,
    CreatureState,
    DeathState,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    ItemGrantRecord,
    PurchaseRecord,
    RestAnchors,
    TurnSlashing,
    UsageCounter,
)
from afterworlds.models.rpg import SheetEffect

__all__ = ["apply_effects"]

#: A subject's typed state: a character's or a continuing creature's.
_State = Dnd5eCharacterState | CreatureState


def _int(value: object, target: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{target}: value must be an integer, got {value!r}")
    return value


def _hp(state: _State, effect: SheetEffect, value: object) -> _State:
    hp = state.hit_points
    if hp is None:
        raise ValueError("current_hp: the subject records no hit points")
    amount = _int(value, effect.target)
    current = hp.current + amount if effect.operation == "delta" else amount
    current = min(hp.maximum, current)
    # Only ``current`` changes; every other recorded field is kept.
    return state.model_copy(
        update={"hit_points": hp.model_copy(update={"current": current})}
    )


def _temporary_hp(state: _State, effect: SheetEffect, value: object) -> _State:
    """Temporary hit points: ``set`` only (damage absorbs them; code derives
    the remaining amount). A bare integer keeps the recorded source; a gain
    is ``{"amount", "source"}`` and records what granted them (CRD Issue 15d,
    Dark One's Blessing): they replace any held, never stack."""
    hp = state.hit_points
    if hp is None or effect.operation != "set":
        raise ValueError("temporary_hp: needs recorded hit points and a set")
    source = hp.temporary_source
    if isinstance(value, dict):
        if set(value) != {"amount", "source"}:
            raise ValueError("temporary_hp: a gain is exactly an amount and a source")
        source = GrantSource.model_validate(value["source"])
        value = value["amount"]
    amount = _int(value, effect.target)
    if amount < 0:
        raise ValueError("temporary_hp cannot be negative")
    source = source if amount else None
    return state.model_copy(
        update={
            "hit_points": hp.model_copy(
                update={"temporary": amount, "temporary_source": source}
            )
        }
    )


def _death_state(state: _State, effect: SheetEffect, value: object) -> _State:
    """Death-save counters, Stable and dead: ``set`` to a whole typed value."""
    if effect.operation != "set" or not isinstance(value, dict):
        raise ValueError("death_state: set a JSON object")
    return state.model_copy(update={"death_state": DeathState.model_validate(value)})


def _slot(
    state: Dnd5eCharacterState, effect: SheetEffect, value: object
) -> Dnd5eCharacterState:
    level_str = effect.target.removeprefix("spell_slot.")
    if not level_str.isdigit():
        raise ValueError(f"Unknown sheet-effect target: {effect.target!r}")
    level = int(level_str)
    pools = state.spell_slot_pools
    if pools is None:
        raise ValueError(f"{effect.target}: the character records no spell slots")
    holding = [p for p in pools if any(s.level == level for s in p.levels)]
    if len(holding) != 1:
        raise ValueError(
            f"{effect.target}: {len(holding)} pools hold level {level}; the "
            "effect must name exactly one"
        )
    (pool,) = holding
    amount = _int(value, effect.target)
    levels = []
    for s in pool.levels:
        if s.level == level:
            expended = s.expended + amount if effect.operation == "delta" else amount
            s = s.model_copy(update={"expended": max(0, min(s.total, expended))})
        levels.append(s)
    new_pool = pool.model_copy(update={"levels": tuple(levels)})
    return state.model_copy(
        update={"spell_slot_pools": tuple(new_pool if p is pool else p for p in pools)}
    )


def _usage_counter(state: _State, effect: SheetEffect, value: object) -> _State:
    """``set`` one usage counter, by ``counter_id``: replaced, or added."""
    if effect.operation != "set" or not isinstance(value, dict):
        raise ValueError("usage_counter: set a JSON object")
    if state.usage_counters is None:
        raise ValueError("usage_counter: the subject records no usage counters")
    counter = UsageCounter.model_validate(value)
    kept = tuple(c for c in state.usage_counters if c.counter_id != counter.counter_id)
    return state.model_copy(update={"usage_counters": (*kept, counter)})


def _usage_counters(state: _State, effect: SheetEffect, value: object) -> _State:
    """Record a creature's unrecorded usage counters as none spent, once a
    rest gave back every use it counts (CRD Issue 15d, #231). Recorded
    counters are never replaced whole, so a replay of a recorded set is a
    no-op and nothing already spent is erased."""
    if not isinstance(state, CreatureState):
        raise ValueError("usage_counters: only a creature's are recorded whole")
    if effect.operation != "set" or value != []:
        raise ValueError("usage_counters: set an empty JSON array")
    if state.usage_counters:
        raise ValueError("usage_counters: the creature already records spent uses")
    return state.model_copy(update={"usage_counters": ()})


def _creature_species(state: _State, effect: SheetEffect, value: object) -> _State:
    if not isinstance(state, CreatureState):
        raise ValueError("creature_species: only a creature records one")
    if effect.operation != "set" or not isinstance(value, dict):
        raise ValueError("creature_species: set a JSON object")
    selection = CreatureSpeciesSelection.model_validate(value)
    held = state.species
    if held is not None and (
        held.template_record_key,
        held.mechanical_projection_uuid,
        held.override_set_uuid,
    ) == (
        selection.template_record_key,
        selection.mechanical_projection_uuid,
        selection.override_set_uuid,
    ):
        # One under another template or binding is invalidated; it may be
        # recorded again. One still current is never overwritten.
        raise ValueError("creature_species: the creature already records a species")
    return state.model_copy(update={"species": selection})


def _hit_point_dice(state: Dnd5eCharacterState, value: object) -> Dnd5eCharacterState:
    """The pools set whole (CRD Issue 15d M2, D4): only ``expended`` may
    change, so a spend or a Long Rest's regain never invents a die."""
    if not isinstance(value, list):
        raise ValueError("hit_point_dice: set a JSON array")
    pools = tuple(HitPointDicePool.model_validate(p) for p in value)
    if [(p.die, p.total) for p in pools] != [
        (p.die, p.total) for p in state.hit_point_dice or ()
    ]:
        raise ValueError("hit_point_dice: only the dice expended may change")
    return state.model_copy(update={"hit_point_dice": pools})


def _maximum_reduction(
    state: Dnd5eCharacterState, value: object
) -> Dnd5eCharacterState:
    """The Hit Point maximum's recorded reduction, set (``null`` ends it)."""
    hp = state.hit_points
    if hp is None or not (value is None or (type(value) is int and value >= 0)):
        raise ValueError("hit_point_maximum_reduction: null or a whole number")
    hp = hp.model_copy(update={"maximum_reduction": value})
    return state.model_copy(update={"hit_points": hp})


def _ability_adjustments(
    state: Dnd5eCharacterState, value: object
) -> Dnd5eCharacterState:
    """The adjustments kept: only reductions (negative amounts) may go."""
    if not isinstance(value, list):
        raise ValueError("ability_adjustments: set a JSON array")
    kept = tuple(AbilityAdjustment.model_validate(a) for a in value)
    before = list(state.ability_adjustments or ())
    for a in kept:
        if a not in before:
            raise ValueError("ability_adjustments: an adjustment may only be removed")
        before.remove(a)
    if any(a.amount >= 0 for a in before):
        raise ValueError("ability_adjustments: only a reduction may be removed")
    return state.model_copy(update={"ability_adjustments": kept})


def _choice_record(state: Dnd5eCharacterState, value: object) -> Dnd5eCharacterState:
    """One recorded choice replaced by its ``choice_id``, its source and
    schema kept: a rest's typed swap (a Weapon Mastery kind) changes only
    what is selected. Its legality is the sheet validation's at commit."""
    if not isinstance(value, dict):
        raise ValueError("choice_record: set a JSON object")
    new = ChoiceRecord.model_validate(value)
    old = [c for c in state.choices or () if c.choice_id == new.choice_id]
    if len(old) != 1 or (old[0].source, old[0].schema_id) != (
        new.source,
        new.schema_id,
    ):
        raise ValueError("choice_record: only a recorded choice's selection changes")
    return state.model_copy(
        update={
            "choices": tuple(
                new if c.choice_id == new.choice_id else c for c in state.choices or ()
            )
        }
    )


_RECOVERY = {
    "choice_record": _choice_record,
    "hit_point_dice": _hit_point_dice,
    "hit_point_maximum_reduction": _maximum_reduction,
    "ability_adjustments": _ability_adjustments,
}


def apply_effects[S: _State](state: S, effects: tuple[SheetEffect, ...]) -> S:
    """*state* after *effects*, re-validated as its own document type."""
    return cast(S, _apply(state, effects))


def _apply(state: _State, effects: tuple[SheetEffect, ...]) -> _State:
    for effect in effects:
        value = json.loads(effect.value_json)
        if effect.operation in ("delta", "set"):
            if effect.target == "current_hp":
                state = _hp(state, effect, value)
            elif effect.target == "temporary_hp":
                state = _temporary_hp(state, effect, value)
            elif effect.target == "death_state":
                state = _death_state(state, effect, value)
            elif effect.target == "usage_counter":
                state = _usage_counter(state, effect, value)
            elif effect.target == "usage_counters":
                state = _usage_counters(state, effect, value)
            elif effect.target == "creature_species":
                state = _creature_species(state, effect, value)
            elif effect.target == "rest_anchors":
                if effect.operation != "set" or not isinstance(value, dict):
                    raise ValueError("rest_anchors: set a JSON object")
                state = state.model_copy(
                    update={"rest_anchors": RestAnchors.model_validate(value)}
                )
            elif effect.target == "regeneration_suppressed":
                # Set whole, so a replay is a no-op.
                if not isinstance(state, CreatureState):
                    raise ValueError("regeneration_suppressed: only a creature's")
                if effect.operation != "set" or type(value) is not bool:
                    raise ValueError("regeneration_suppressed: set true or false")
                state = state.model_copy(update={"regeneration_suppressed": value})
            elif effect.target == "turn_slashing":
                # Set whole and stamped with its turn (troll_limbs.stamp), so
                # a replay is a no-op and an unstamped tally never lands.
                if not isinstance(state, CreatureState):
                    raise ValueError("turn_slashing: only a creature's")
                if effect.operation != "set" or not isinstance(value, dict):
                    raise ValueError("turn_slashing: set a JSON object")
                state = state.model_copy(
                    update={"turn_slashing": TurnSlashing.model_validate(value)}
                )
            elif effect.target in _RECOVERY:
                if (
                    not isinstance(state, Dnd5eCharacterState)
                    or effect.operation != "set"
                ):
                    raise ValueError(f"{effect.target}: set on a character only")
                state = _RECOVERY[effect.target](state, value)
            elif effect.target == "heroic_inspiration":
                # A character holds at most one; set whole, so a replay is a no-op.
                if not isinstance(state, Dnd5eCharacterState):
                    raise ValueError("heroic_inspiration: only a character holds it")
                if effect.operation != "set" or type(value) is not bool:
                    raise ValueError("heroic_inspiration: set true or false")
                state = state.model_copy(update={"heroic_inspiration": value})
            elif effect.target == "item_grants":
                # #231 M2 gear: one GameMaster grant in play, appended once.
                if not isinstance(state, Dnd5eCharacterState):
                    raise ValueError("item_grants: only a character receives one")
                if effect.operation != "delta" or not isinstance(value, dict):
                    raise ValueError("item_grants: add one grant as a JSON object")
                added_grant = ItemGrantRecord.model_validate(value)
                held = state.item_grants or ()
                if any(g.grant_key == added_grant.grant_key for g in held):
                    raise ValueError(
                        f"item_grants: {added_grant.grant_key!r} was already granted"
                    )
                update: dict[str, object] = {"item_grants": (*held, added_grant)}
                if added_grant.coins:
                    # The coins ride on the once-only record, so they too land once.
                    purse = dict(state.currency or {})
                    for coin, amount in added_grant.coins.items():
                        purse[coin] = purse.get(coin, 0) + amount
                    update["currency"] = purse
                state = state.model_copy(update=update)
            elif effect.target == "purchases":
                # #231 M2 gear: one purchase, its coins moved in the same write.
                if not isinstance(state, Dnd5eCharacterState):
                    raise ValueError("purchases: only a character buys here")
                if effect.operation != "delta" or not isinstance(value, dict):
                    raise ValueError("purchases: add one purchase as a JSON object")
                bought = PurchaseRecord.model_validate(value)
                done = state.purchases or ()
                if any(p.purchase_key == bought.purchase_key for p in done):
                    raise ValueError(
                        f"purchases: {bought.purchase_key!r} was already made"
                    )
                purse = dict(state.currency or {})
                for coin, amount in bought.paid.items():
                    purse[coin] = purse.get(coin, 0) - amount
                for coin, amount in bought.change.items():
                    purse[coin] = purse.get(coin, 0) + amount
                if any(v < 0 for v in purse.values()):
                    raise ValueError("purchases: the purse cannot pay that")
                state = state.model_copy(
                    update={"purchases": (*done, bought), "currency": purse}
                )
            elif effect.target.startswith("spell_slot."):
                if not isinstance(state, Dnd5eCharacterState):
                    raise ValueError(f"{effect.target}: a creature records no slots")
                state = _slot(state, effect, value)
            else:
                raise ValueError(f"Unknown sheet-effect target: {effect.target!r}")
        elif effect.operation == "apply_condition":
            if not isinstance(value, dict):
                raise ValueError("apply_condition value_json must be a JSON object")
            if state.conditions is None:
                raise ValueError("apply_condition: the subject records no conditions")
            instance = ConditionInstance.model_validate(
                {"instance_id": str(uuid4()), **value}
            )
            state = state.model_copy(
                update={"conditions": (*state.conditions, instance)}
            )
        elif effect.operation == "clear_condition":
            if not isinstance(value, dict) or not (
                value.get("instance_id") or value.get("condition")
            ):
                raise ValueError(
                    "clear_condition value_json must name an instance_id or a condition"
                )
            if state.conditions is None:
                raise ValueError("clear_condition: the subject records no conditions")
            kept = tuple(
                c
                for c in state.conditions
                if c.instance_id != value.get("instance_id")
                and c.condition.value != value.get("condition")
            )
            # A condition lasting while a removed instance ends with it.
            ids = {c.instance_id for c in kept}
            kept = tuple(
                c
                for c in kept
                if c.lasts_while_instance is None or c.lasts_while_instance in ids
            )
            state = state.model_copy(update={"conditions": kept})
        elif effect.operation == "apply_effect":
            if state.active_effects is None:
                raise ValueError("apply_effect: the subject records no active effects")
            added = ActiveEffect.model_validate(value)
            state = state.model_copy(
                update={"active_effects": (*state.active_effects, added)}
            )
        elif effect.operation == "end_effect":
            if not isinstance(value, dict) or not value.get("instance_id"):
                raise ValueError("end_effect value_json must name an instance_id")
            if state.active_effects is None:
                raise ValueError("end_effect: the subject records no active effects")
            state = state.model_copy(
                update={
                    "active_effects": tuple(
                        e
                        for e in state.active_effects
                        if e.instance_id != value["instance_id"]
                    )
                }
            )
        else:
            raise ValueError(f"Unknown sheet-effect operation: {effect.operation!r}")
    # Re-validate the whole document: model_copy does not run validators.
    return type(state).model_validate(state.model_dump(mode="python"))
