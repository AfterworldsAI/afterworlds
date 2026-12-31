"""Hazards spread on the ground -- #231 M2 gear (``hazard``).

The binding's typed gear (schema 40, recorded in C28):

* ``area_hazard`` (Caltrops, Ball Bearings): taking the typed action (the
  Utilize action) the user spreads the item over an area within the typed
  distance (on level ground, where typed). A creature that enters the area
  for the first time on a turn makes the typed save against the typed DC;
  on a failure it has the typed condition (Prone), or takes the typed
  damage and its Speed is 0 until the typed turn edge (the start of its
  next turn). Recovering the item takes the typed minutes.
* ``burning_area`` (Oil, *Dousing a Space*): the typed action pours a flask
  on level ground within the typed distance. If lit, it burns until the end
  of the turn the typed rounds after it was lit, and deals the typed damage
  to a creature entering it or ending its turn there, once per turn.

**Geometry is the mapper's** (Owner decision B, 30 Dec; handoff
``review-15d-m2/flight/hazard-interface.md``). This side never stores,
takes or invents a square. On a map scene every hazard operation refuses
before any spend (:func:`refuse_on_map`) until the mapper binds hazard
areas. Off the map, as everywhere off the map, the GameMaster states the
fiction: the area's distance from the placer, level ground, that the Oil
is lit (what lit it is theirs to judge), and that a creature entered the
area or ended its turn in it.

RPG state: the placed instance is an ``ActiveEffect`` (``hazard:``) on the
placer's sheet, with the item and the placer; lit Oil carries its turn
edge and the rounds left. "First time on a turn" and "once per turn" are
the coordination's once-per-turn use ``hazard:<instance>`` of the entering
creature, on any creature's turn (:data:`.coordination.ANY_TURN_PREFIXES`).
Caltrops' Speed 0 is a ``hazard_speed:`` effect ending at the typed edge
(:func:`speed_zero`, read by the movers and Dodge).

shortcut: placed Caltrops and Ball Bearings stay on the sheet's holdings,
marked placed (they can't be spread twice); move them to the scene when
the mapper holds placed objects.
shortcut: lit Oil's rounds are counted on the turns of whoever's turn it
was lit on; if that creature leaves the order it never burns out.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    AreaHazardFact,
    BurningAreaFact,
    ConditionKind,
    DamageType,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    EffectEnd,
    GrantSource,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.services.dnd5e_state.turn import (
    ITEM_QUANTITY,
    TurnCharacter,
    TurnSubject,
)

__all__ = [
    "PreparedHazard",
    "burn_on",
    "cost",
    "prepare",
    "refuse_on_map",
    "resolve",
    "shown",
    "speed_zero",
    "use_key",
]

AREA = "area_hazard"
FIRE_AREA = "burning_area"
PREFIX = "hazard:"
SPEED = "hazard_speed:"
_UTILIZE = "glossary.utilize"
_ROUNDS = "rounds:"
ON_MAP = (
    "hazards on the map wait for the mapper to hold their areas; spread them "
    "in a scene without a map"
)


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _value(x: Any) -> Any:
    return getattr(x, "value", x)


def _typed(index: Any, where: tuple[str, str]) -> tuple[str, Any]:
    found = index.component(*where) if index is not None else None
    facts = [
        (AREA if isinstance(ef.fact, AreaHazardFact) else FIRE_AREA, ef.fact)
        for ef in (found.facts if found else ())
        if isinstance(ef.fact, AreaHazardFact | BurningAreaFact)
    ]
    if len(facts) != 1:
        raise _refuse(
            f"{where[0]}/{where[1]} types no single hazard under this binding",
            RefusalKind.MISSING_AUTHORITY,
        )
    return facts[0]


def speed_zero(subject: TurnSubject) -> bool:
    """Whether a hazard left *subject*'s Speed 0 (Caltrops), until its edge."""
    return any(
        e.instance_id.startswith(SPEED)
        for e in subject.stored.state.active_effects or ()
    )


def shown(subject: TurnSubject) -> list[dict[str, object]]:
    """The hazards *subject* placed, for the GameMaster's scene block: the
    instance id to name, the item, and whether and how long Oil burns."""
    return [
        {
            "hazard": e.instance_id,
            "item": f"{e.source.record_key}/{e.source.component_key}",
            **({"lit_rounds_left": r} if (r := _rounds(e)) is not None else {}),
        }
        for e in _hazards(subject)
    ]


def refuse_on_map(proposals: Iterable[RollProposal], map_scene: bool) -> None:
    """Before any die or spend: a map scene's areas are the mapper's, which
    holds none yet, so no hazard operation runs there."""
    if map_scene and any(p.operation == Operation.HAZARD.value for p in proposals):
        raise _refuse(ON_MAP, RefusalKind.UNSUPPORTED_CAPABILITY)


def use_key(proposal: RollProposal) -> str | None:
    """The entering creature's once-per-turn use, for an entry or a turn's
    end in the area (one key: "only once per turn", "first time on a turn")."""
    sel = proposal.hazard
    if sel is None or sel.mode not in ("enter", "end_turn") or sel.hazard is None:
        return None
    return f"{PREFIX}{sel.hazard.removeprefix(PREFIX)}"


def cost(proposal: RollProposal) -> ActionCost | None:
    """Placing spends the typed action (checked in :func:`prepare`)."""
    sel = proposal.hazard
    return ActionCost.ACTION if sel is not None and sel.mode == "place" else None


def _subject_effect(subject: TurnSubject, **kw: Any) -> SheetEffect:
    from afterworlds.pipeline.rpg.attacks import subject_key

    return SheetEffect(
        subject_kind=subject_key(subject)[0],  # type: ignore[arg-type]
        subject_id=subject.subject_id,
        **kw,
    )


def _apply(subject: TurnSubject, effect: ActiveEffect, name: str) -> SheetEffect:
    return _subject_effect(
        subject,
        target=name,
        operation="apply_effect",
        value_json=effect.model_dump_json(),
    )


def _end(subject: TurnSubject, effect: ActiveEffect, name: str) -> SheetEffect:
    return _subject_effect(
        subject,
        target=name,
        operation="end_effect",
        value_json=json.dumps({"instance_id": effect.instance_id}),
    )


def _hazards(subject: TurnSubject) -> list[ActiveEffect]:
    return [
        e
        for e in subject.stored.state.active_effects or ()
        if e.instance_id.startswith(PREFIX)
    ]


def _rounds(effect: ActiveEffect) -> int | None:
    marker = effect.started_marker or ""
    return int(marker[len(_ROUNDS) :]) if marker.startswith(_ROUNDS) else None


@dataclass(frozen=True)
class PreparedHazard:
    mode: str
    certificate: Certificate
    holder: TurnSubject
    where: tuple[str, str]
    family: str
    fact: Any
    authorities: dict[str, object]
    effect: ActiveEffect | None = None  # the placed instance (not ``place``)
    item: Any = None  # ``place``: the held item
    subject: TurnSubject | None = None  # ``enter``/``end_turn``: who
    save: Any = None  # PreparedSave, an area_hazard entry
    coordination: TurnCoordination | None = None
    distance_ft: int | None = None


def _who(ref: Any, character: TurnCharacter, subjects: Any) -> TurnSubject | None:
    if ref is None:
        return character
    if ref.kind == "character" and ref.subject_id == character.subject_id:
        return character
    found: TurnSubject | None = subjects.get((ref.kind, str(ref.subject_id)))
    return found


def prepare(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    coordination: TurnCoordination | None,
) -> PreparedHazard:
    """Validate a hazard operation before any die or effect, or refuse."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.hazard
    if sel is None:
        raise _refuse("a hazard names what is done (place, light, enter, ...)")
    index = character.index
    if index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    certificate = certify(Operation.HAZARD, index)
    if sel.mode == "place":
        item = next((i for i in character.items if i.item_id == sel.item_id), None)
        if item is None or item.quantity < 1:
            raise _refuse("name the Caltrops, Ball Bearings or Oil the placer holds")
        where = (
            item.record_key,
            item.component_key or item.record_key.rsplit(".", 1)[-1],
        )
        family, fact = _typed(index, where)
        if fact.action != _UTILIZE:
            raise _refuse(
                f"{where[1]} is spread with an action this kernel does not read",
                RefusalKind.MISSING_AUTHORITY,
            )
        if sel.distance_ft is None or sel.distance_ft > fact.within_ft:
            raise _refuse(
                f"the area lies within {fact.within_ft} feet of the placer, as "
                f"the GameMaster states it (not {sel.distance_ft})"
            )
        if (family == FIRE_AREA or fact.level) and sel.level_ground is not True:
            raise _refuse(f"{where[1]} covers only level ground; state that it is")
        blocked = cannot_act(character, ActionCost.ACTION)
        if blocked:
            raise _refuse(f"the placer cannot take the Utilize action ({blocked})")
        if family == AREA and any(
            e.item_id == item.item_id for e in _hazards(character)
        ):
            raise _refuse("those are already spread; recover them first")
        return PreparedHazard(
            "place",
            certificate,
            character,
            where,
            family,
            fact,
            {"item": certify_template(index, where[0])},
            item=item,
            distance_ft=sel.distance_ft,
        )
    holder = _who(sel.placer, character, subjects)
    if holder is None:
        raise _refuse("the placer is read for this Turn")
    wanted = f"{PREFIX}{(sel.hazard or '').removeprefix(PREFIX)}"
    effect = next((e for e in _hazards(holder) if e.instance_id == wanted), None)
    if effect is None:
        raise _refuse("no hazard the placer spread has that instance")
    where = (effect.source.record_key, effect.source.component_key or "")
    family, fact = _typed(index, where)
    authorities: dict[str, object] = {"item": certify_template(index, where[0])}
    base = PreparedHazard(
        sel.mode, certificate, holder, where, family, fact, authorities, effect
    )
    if sel.mode == "light":
        if family != FIRE_AREA:
            raise _refuse("only poured Oil is lit")
        if _rounds(effect) is not None:
            raise _refuse("the Oil is already burning")
        if coordination is None or coordination.active is None:
            raise _refuse(
                "lit Oil burns for typed rounds, counted in turns: light it "
                "during a turn"
            )
        return replace(base, coordination=coordination)
    if sel.mode == "recover":
        if family != AREA:
            raise _refuse("poured Oil is not recovered")
        if coordination is not None and coordination.encounter is not None:
            raise _refuse(
                f"recovering takes {fact.recover_minutes} minutes, not in combat"
            )
        att = proposal.attestation
        need = fact.recover_minutes * 60
        if att is None or att.elapsed_seconds is None or att.elapsed_seconds < need:
            raise _refuse(
                f"recovering takes {fact.recover_minutes} minutes; attest the "
                "seconds spent recovering"
            )
        return base
    # An entry, or a turn's end in lit Oil.
    subject = _who(sel.subject, character, subjects)
    if sel.subject is None or subject is None:
        raise _refuse("name the creature, read for this Turn, in the area")
    active = coordination.active if coordination is not None else None
    if sel.mode == "end_turn":
        if family != FIRE_AREA:
            raise _refuse(f"{where[1]} harms only a creature entering it")
        if active is not None and (
            active.subject.kind,
            active.subject.subject_id,
        ) != (sel.subject.kind, sel.subject.subject_id):
            raise _refuse("a creature ends its turn in the area on its own turn")
    from afterworlds.pipeline.rpg import prose_holds

    prose_holds.refuse_authority(subject)
    if family == FIRE_AREA:
        if _rounds(effect) is None:
            raise _refuse("the Oil is not lit")
        kind = DamageType(_value(fact.damage_type))
        _damage_preflight(subject, kind, fact.damage, holder, character, subjects)
        return replace(base, subject=subject, coordination=coordination)
    from afterworlds.pipeline.rpg.saves import prepare as prepare_save

    until = fact.speed_zero_until
    if until is not None and (
        _value(getattr(until, "turn", None)),
        _value(getattr(until, "turn_of", None)),
        _value(getattr(until, "until", None)),
    ) != ("next", "target", "start_of_turn"):
        raise _refuse(
            f"{where[1]}'s Speed 0 ends at an edge this kernel does not read",
            RefusalKind.MISSING_AUTHORITY,
        )
    imposes = (
        frozenset({ConditionKind(_value(fact.on_failure_condition))})
        if fact.on_failure_condition is not None
        else frozenset()
    )
    if fact.on_failure_damage is not None:
        kind = DamageType(_value(fact.on_failure_damage_type))
        _damage_preflight(
            subject, kind, fact.on_failure_damage, holder, character, subjects
        )
    save = prepare_save(
        subject,
        AbilityScore(_value(fact.save_ability)),
        int(fact.save_dc),
        f"{where[0]}/{where[1]}",
        imposes,
        magical=False,
    )
    return replace(base, subject=subject, save=save, coordination=coordination)


def _damage_preflight(
    subject: TurnSubject,
    kind: DamageType,
    most: int,
    holder: TurnSubject,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> None:
    from afterworlds.pipeline.rpg import fiend, prose_holds
    from afterworlds.pipeline.rpg.damage import preflight

    preflight(subject, kind, relentless=True, most=most)
    fiend.refuse_before(
        subject,
        most,
        holder,
        character,
        subjects,
        operation=Operation.HAZARD,
        types=[kind],
    )
    prose_holds.check_shared_damage(subject, [kind], subjects.values(), None)


def _damage(
    subject: TurnSubject, amount: int, kind: DamageType, dice: Any
) -> tuple[list[SheetEffect], dict[str, object]]:
    from afterworlds.pipeline.rpg.damage import (
        take_damage,
        with_relentless_rage,
        with_undead_fortitude,
    )

    hit = take_damage(subject, amount, kind, critical=False, relentless=True)
    hit = with_relentless_rage(subject, hit, dice)
    hit = with_undead_fortitude(
        subject, hit, dice, critical=False, parts=((amount, kind),)
    )
    return list(hit.effects), {
        "damage_type": kind.value,
        "damage_rolled": amount,
        "damage": hit.provenance(),
    }


def resolve(prepared: PreparedHazard, dice: Any) -> tuple[tuple[SheetEffect, ...], str]:
    """Apply a prepared hazard operation (its save rolled where typed)."""
    from afterworlds.pipeline.rpg.ids import new_id
    from afterworlds.pipeline.rpg.mastery import reference

    p = prepared
    effects: list[SheetEffect] = []
    record: dict[str, object] = {"mode": p.mode, "item": f"{p.where[0]}/{p.where[1]}"}
    if p.mode == "place":
        placed = ActiveEffect(
            instance_id=f"{PREFIX}{new_id()}",
            source=GrantSource(record_key=p.where[0], component_key=p.where[1]),
            concentration=False,
            caster=reference(p.holder),
            # Caltrops and Ball Bearings stay the placer's, placed; Oil is spent.
            item_id=p.item.item_id if p.family == AREA else None,
        )
        effects.append(_apply(p.holder, placed, "hazard"))
        if p.family == FIRE_AREA:
            effects.append(
                _subject_effect(
                    p.holder,
                    target=ITEM_QUANTITY,
                    operation="delta",
                    value_json=json.dumps({"item_id": str(p.item.item_id), "spend": 1}),
                )
            )
        record |= {
            "result": "placed",
            "instance_id": placed.instance_id,
            "item_id": str(p.item.item_id),
            "distance_ft": p.distance_ft,
            "spent": 1 if p.family == FIRE_AREA else 0,
        }
    elif p.mode == "light":
        assert p.effect is not None and p.coordination is not None
        active = p.coordination.active
        assert active is not None
        lit = p.effect.model_copy(
            update={
                "started_marker": f"{_ROUNDS}{int(p.fact.burns_rounds)}",
                "ends": _turn_end(active.subject, active.instance),
            }
        )
        effects += [_end(p.holder, p.effect, "hazard"), _apply(p.holder, lit, "hazard")]
        record |= {
            "result": "lit",
            "instance_id": lit.instance_id,
            "rounds": int(p.fact.burns_rounds),
        }
    elif p.mode == "recover":
        assert p.effect is not None
        effects.append(_end(p.holder, p.effect, "hazard"))
        record |= {"result": "recovered", "instance_id": p.effect.instance_id}
    elif p.family == FIRE_AREA:
        assert p.subject is not None and p.effect is not None
        kind = DamageType(_value(p.fact.damage_type))
        burned, damage = _damage(p.subject, int(p.fact.damage), kind, dice)
        effects += burned
        record |= {
            "result": "burned",
            "instance_id": p.effect.instance_id,
            "subject": reference(p.subject).model_dump(mode="json"),
            **damage,
        }
    else:
        assert p.subject is not None and p.effect is not None
        from afterworlds.pipeline.rpg.saves import roll as roll_save

        made = roll_save(p.save, dice)
        record |= {
            "instance_id": p.effect.instance_id,
            "subject": reference(p.subject).model_dump(mode="json"),
            "dc": int(p.fact.save_dc),
            "save": made.provenance(),
        }
        if made.succeeded:
            record["result"] = "resisted"
        else:
            record["result"] = "failed"
            effects += _failure(p, record, dice)
    return tuple(effects), json.dumps(
        {
            "operation": Operation.HAZARD.value,
            "certificate": p.certificate.as_json(),
            "authorities": p.authorities,
            "hazard": record,
        },
        sort_keys=True,
    )


def _failure(
    p: PreparedHazard, record: dict[str, object], dice: Any
) -> list[SheetEffect]:
    from afterworlds.pipeline.rpg.defense import condition_immune
    from afterworlds.pipeline.rpg.ids import new_id
    from afterworlds.pipeline.rpg.mastery import reference

    subject, fact = p.subject, p.fact
    assert subject is not None
    out: list[SheetEffect] = []
    if fact.on_failure_condition is not None:
        condition = ConditionKind(_value(fact.on_failure_condition))
        held = any(
            c.condition is condition for c in subject.stored.state.conditions or ()
        )
        if held or condition_immune(subject, condition):
            record["condition"] = "already" if held else "immune"
        else:
            value = {
                "instance_id": new_id(),
                "condition": condition.value,
                "visibility": ConditionVisibility.VISIBLE.value,
                "source": {"record_key": p.where[0], "component_key": p.where[1]},
            }
            out.append(
                _subject_effect(
                    subject,
                    target=condition.value,
                    operation="apply_condition",
                    value_json=json.dumps(value),
                )
            )
            record["condition"] = condition.value
    if fact.on_failure_damage is not None:
        kind = DamageType(_value(fact.on_failure_damage_type))
        hurt, damage = _damage(subject, int(fact.on_failure_damage), kind, dice)
        out += hurt
        record |= damage
    if fact.speed_zero_until is not None:
        # Until the start of its next turn: the target's own next begin.
        stop = ActiveEffect(
            instance_id=f"{SPEED}{subject.subject_id}",
            source=GrantSource(record_key=p.where[0], component_key=p.where[1]),
            concentration=False,
            ends=EffectEnd(
                kind="special",  # type: ignore[arg-type]
                turn=TurnBoundEnd(boundary="start", of=reference(subject)),
            ),
        )
        # A second failure restarts it rather than stacking.
        out += [
            _end(subject, e, "hazard_speed")
            for e in subject.stored.state.active_effects or ()
            if e.instance_id == stop.instance_id
        ]
        out.append(_apply(subject, stop, "hazard_speed"))
        record["speed_zero"] = True
    return out


def _turn_end(of: Any, instance: int) -> EffectEnd:
    return EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(boundary="end", of=of, created_in_turn=instance),
    )


def burn_on(
    expired: Iterable[SheetEffect], holders: Iterable[TurnSubject], instance: int
) -> list[SheetEffect]:
    """At a turn's end edge: lit Oil whose edge just passed and has rounds
    left burns on to the end of the same creature's next turn (re-applied
    after its end in *expired*); on its last round it stays ended."""
    ending = {
        json.loads(e.value_json).get("instance_id")
        for e in expired
        if e.operation == "end_effect"
    }
    out: list[SheetEffect] = []
    for holder in holders:
        for effect in _hazards(holder):
            left = _rounds(effect)
            if effect.instance_id not in ending or left is None or left <= 1:
                continue
            turn = effect.ends.turn if effect.ends is not None else None
            assert turn is not None
            kept = effect.model_copy(
                update={
                    "started_marker": f"{_ROUNDS}{left - 1}",
                    "ends": _turn_end(turn.of, instance),
                }
            )
            out.append(_apply(holder, kept, "hazard"))
    return out
