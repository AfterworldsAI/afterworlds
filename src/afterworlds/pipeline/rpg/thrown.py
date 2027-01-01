"""Thrown flasks and Nets in play -- #231 M2 gear (``thrown_item``).

The binding's typed gear (C28 candidate, read by family name):

* ``thrown_item_save`` (Acid, Holy Water): when the character takes the
  Attack action it can replace one attack with throwing the flask at a
  creature it can see within the typed range (``equipment.md``:1496). The
  target makes the typed save against 8 + the thrower's typed ability
  modifier + Proficiency Bonus, taking the typed damage on a failure
  (nothing on a success: no half is typed). Holy Water harms only its typed
  creature types: the save is still rolled, and the record never states the
  target's type (a failed save that harms nothing is all it shows).
* ``thrown_restraint`` (Net): the same throw; on a failure the target has
  the typed condition (Restrained), the instance's ``source`` naming the
  Net. A creature of the typed size or larger succeeds automatically. The
  Restrained creature, or a helper within the typed distance, takes the
  typed action for the typed check against the typed escape DC; a success
  frees it (``net_escape``).

The flask or Net leaves the thrower's hands: one of the held stack is spent.
Whether the target is seen and the distances are the GameMaster's
statements; code refuses what they put out of the typed reach.

Alchemist's Fire also starts the target Burning (``starts_burning``:
:mod:`.burning`) on a failed save. Oil (``coating``) covers the target in
oil: until it dries (the GameMaster's attested time, :mod:`.gear_use`),
any Fire damage it takes adds the typed extra Fire damage
(:func:`oiled`, read inside :func:`.damage.take_damage`). Reading: the
typed coating names no end but drying, so it is not used up by burning.

Refused by name (see the gear progress notes): destroying the Net (no
attack on an object is executed), throws at objects.

shortcut: distances are the GameMaster's statements, not checked against
the scene map; read the map's distance when a map scene throws.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ConditionKind,
    CreatureSize,
    DamageType,
    ThrownItemSaveFact,
    ThrownRestraintFact,
)
from afterworlds.models.enums import ConditionVisibility, RollPurpose
from afterworlds.models.rpg import (
    ContestParticipant,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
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
    "PreparedThrow",
    "coating",
    "escape",
    "oiled",
    "prepare",
    "prepare_escape",
    "throw",
]

SAVE = "thrown_item_save"
NET = "thrown_restraint"
#: A creature covered in Oil (one instance per creature).
OIL = "oil:"
_SIZES = tuple(CreatureSize)


def _refuse(detail: str, kind: RefusalKind = RefusalKind.INVALID_SELECTION) -> Any:
    return AdjudicationRefusal(kind, detail)


def _value(x: Any) -> Any:
    return getattr(x, "value", x)


def _typed(index: Any, where: tuple[str, str]) -> list[tuple[str, Any]]:
    found = index.component(*where)
    return [
        (SAVE if isinstance(ef.fact, ThrownItemSaveFact) else NET, ef.fact)
        for ef in (found.facts if found else ())
        if isinstance(ef.fact, ThrownItemSaveFact | ThrownRestraintFact)
    ]


def _subject_effect(subject: TurnSubject, **kw: Any) -> SheetEffect:
    from afterworlds.pipeline.rpg.attacks import subject_key

    return SheetEffect(
        subject_kind=subject_key(subject)[0],  # type: ignore[arg-type]
        subject_id=subject.subject_id,
        **kw,
    )


def _oils(subject: TurnSubject) -> list[Any]:
    return [
        e
        for e in subject.stored.state.active_effects or ()
        if e.instance_id.startswith(OIL)
    ]


def _oil(target: TurnSubject, where: tuple[str, str]) -> Any:
    from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource

    return ActiveEffect(
        instance_id=f"{OIL}{target.subject_id}",
        source=GrantSource(record_key=where[0], component_key=where[1]),
        concentration=False,
        elapsed_seconds=0,
    )


def _end_oil(subject: TurnSubject, effect: Any) -> SheetEffect:
    return _subject_effect(
        subject,
        target="oil",
        operation="end_effect",
        value_json=json.dumps({"instance_id": effect.instance_id}),
    )


def coating(subject: TurnSubject, effect: Any) -> Any:
    """The typed coating (``thrown_item_save.coating``) *effect* records."""
    where = (effect.source.record_key, effect.source.component_key or "")
    found = [
        f
        for fam, f in _typed(subject.index, where)
        if fam == SAVE and f.coating is not None
    ]
    if len(found) != 1:
        raise _refuse(
            f"{where[0]}/{where[1]} types no single coating under this binding",
            RefusalKind.MISSING_AUTHORITY,
        )
    return found[0].coating


def oiled(subject: TurnSubject) -> tuple[Any, int] | None:
    """*subject*'s standing oil and its typed extra Fire damage, or ``None``.
    Read by :func:`.damage.take_damage` whenever it takes Fire damage: every
    fire source alike (a weapon, a flask, Burning, a hazard)."""
    found = _oils(subject)
    if not found or subject.index is None:
        return None
    return found[0], int(coating(subject, found[0]).extra_fire_damage)


@dataclass(frozen=True)
class PreparedThrow:
    character: TurnCharacter
    certificate: Certificate
    item: Any
    where: tuple[str, str]
    family: str
    fact: Any
    target: TurnSubject
    dc: int
    save: Any  # PreparedSave; None for a Net's automatic success
    harms: bool  # the typed damage applies to this target
    authorities: dict[str, object]


def prepare(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> PreparedThrow:
    """Validate a throw before any die, or refuse (typed). The Attack
    action's attack it replaces is the economy's."""
    from afterworlds.pipeline.rpg import fiend, prose_holds
    from afterworlds.pipeline.rpg.attacks import _size
    from afterworlds.pipeline.rpg.conditions import cannot_act
    from afterworlds.pipeline.rpg.creature_types import target_type
    from afterworlds.pipeline.rpg.damage import preflight
    from afterworlds.pipeline.rpg.defense import condition_immune
    from afterworlds.pipeline.rpg.open_increases import ability_score
    from afterworlds.pipeline.rpg.saves import prepare as prepare_save
    from afterworlds.pipeline.rpg.species_traits import proficiency

    sel = proposal.thrown
    if sel is None:
        raise _refuse("a thrown_item names its selection")
    index = character.index
    if index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    certificate = certify(Operation.THROWN_ITEM, index)
    item = next((i for i in character.items if i.item_id == sel.item_id), None)
    if item is None or item.quantity < 1:
        raise _refuse("name a flask or Net the thrower holds")
    where = (item.record_key, item.component_key or item.record_key.rsplit(".", 1)[-1])
    typed = _typed(index, where)
    if len(typed) != 1:
        raise _refuse(
            f"{where[0]}/{where[1]} types no single throw under this binding",
            RefusalKind.MISSING_AUTHORITY,
        )
    family, fact = typed[0]
    lights = getattr(fact, "starts_burning", None)
    if lights is not None and (lights.record_key, lights.component_key) != (
        "glossary.burning",
        "burning_damage",
    ):
        raise _refuse(
            f"{where[1]} starts an effect this kernel does not read",
            RefusalKind.MISSING_AUTHORITY,
        )
    reach = getattr(fact, "range_ft", None)
    if not isinstance(reach, int) or sel.distance_ft > reach:
        raise _refuse(f"the throw reaches {reach} feet, not {sel.distance_ft}")
    if getattr(fact, "must_see_target", False) and not sel.target_seen:
        raise _refuse("the thrower must see the target")
    target = subjects.get((sel.target.kind, str(sel.target.subject_id)))
    if target is None or target.subject_id == character.subject_id:
        raise _refuse("the target is another creature read for this Turn")
    blocked = cannot_act(character, ActionCost.ACTION)
    if blocked:
        raise _refuse(f"the character cannot take the Attack action ({blocked})")
    dc_terms = fact.dc
    base = getattr(dc_terms, "base", None)
    if not isinstance(base, int) or not getattr(
        dc_terms, "plus_proficiency_bonus", False
    ):
        raise _refuse(f"{where[1]}'s DC is untyped", RefusalKind.MISSING_AUTHORITY)
    state = character.stored.state
    ability = AbilityScore(_value(dc_terms.ability))
    dc = base + (ability_score(index, state, ability)[0] - 10) // 2
    dc += proficiency(index, state)
    authorities: dict[str, object] = {"item": certify_template(index, where[0])}
    save_ability = AbilityScore(_value(fact.save_ability))
    source = f"{where[0]}/{where[1]}"
    prose_holds.refuse_authority(target)
    if family == NET:
        condition = ConditionKind(_value(fact.condition))
        size = _size(target)
        if size is None:
            raise _refuse("the target's size is not known", RefusalKind.MISSING_STATE)
        floor = CreatureSize(_value(fact.auto_success_min_size))
        save = (
            None
            if _SIZES.index(size) >= _SIZES.index(floor)
            or condition_immune(target, condition)
            else prepare_save(
                target, save_ability, dc, source, frozenset({condition}), magical=False
            )
        )
        return PreparedThrow(
            character,
            certificate,
            item,
            where,
            family,
            fact,
            target,
            dc,
            save,
            False,
            authorities,
        )
    only = {str(_value(t)) for t in getattr(fact, "only_creature_types", ()) or ()}
    # Oil types a coating and no damage (:func:`oiled`).
    harms = fact.damage is not None and (
        not only or str(_value(target_type(target).type)) in only
    )
    if harms:
        damage = DamageType(_value(fact.damage_type))
        most = fact.damage.count * int(str(_value(fact.damage.die))[1:])
        preflight(target, damage, relentless=True, most=most)
        fiend.refuse_before(
            target,
            most,
            character,
            character,
            subjects,
            operation=Operation.THROWN_ITEM,
            types=[damage],
        )
        prose_holds.check_shared_damage(target, [damage], subjects.values(), None)
    save = prepare_save(target, save_ability, dc, source, magical=False)
    return PreparedThrow(
        character,
        certificate,
        item,
        where,
        family,
        fact,
        target,
        dc,
        save,
        harms,
        authorities,
    )


def throw(prepared: PreparedThrow, dice: Any) -> tuple[tuple[SheetEffect, ...], str]:
    """Spend the item, roll the save, apply the typed failure."""
    from afterworlds.pipeline.rpg.damage import (
        take_damage,
        with_relentless_rage,
        with_undead_fortitude,
    )
    from afterworlds.pipeline.rpg.dice import RollRequest, request
    from afterworlds.pipeline.rpg.ids import new_id
    from afterworlds.pipeline.rpg.mastery import reference
    from afterworlds.pipeline.rpg.saves import roll as roll_save

    character, target, fact = prepared.character, prepared.target, prepared.fact
    source = f"{prepared.where[0]}/{prepared.where[1]}"
    effects: list[SheetEffect] = [
        SheetEffect(
            target=ITEM_QUANTITY,
            operation="delta",
            value_json=json.dumps({"item_id": str(prepared.item.item_id), "spend": 1}),
            subject_kind="character",
            subject_id=character.subject_id,
        )
    ]
    out: dict[str, object] = {
        "operation": Operation.THROWN_ITEM.value,
        "certificate": prepared.certificate.as_json(),
        "authorities": prepared.authorities,
        "item": source,
        "item_id": str(prepared.item.item_id),
        "spent": 1,
        "dc": prepared.dc,
        "subject": reference(target).model_dump(mode="json"),
    }
    if prepared.save is None:
        out["result"] = "unaffected"  # a Net: too large, or immune to it
        return tuple(effects), json.dumps(out, sort_keys=True)
    made = roll_save(prepared.save, dice)
    out["save"] = made.provenance()
    if made.succeeded:
        out["result"] = "resisted"
        return tuple(effects), json.dumps(out, sort_keys=True)
    if prepared.family == NET:
        condition = ConditionKind(_value(fact.condition))
        value = {
            "instance_id": new_id(),
            "condition": condition.value,
            "visibility": ConditionVisibility.VISIBLE.value,
            "source": {
                "record_key": prepared.where[0],
                "component_key": prepared.where[1],
            },
        }
        effects.append(
            _subject_effect(
                target,
                target=condition.value,
                operation="apply_condition",
                value_json=json.dumps(value),
            )
        )
        out |= {"result": condition.value, "instance_id": value["instance_id"]}
        return tuple(effects), json.dumps(out, sort_keys=True)
    if getattr(fact, "coating", None) is not None:
        # Covered in oil: re-dousing restarts its drying, never stacks.
        coat = _oil(target, prepared.where)
        effects += [_end_oil(target, e) for e in _oils(target)]
        effects.append(
            _subject_effect(
                target,
                target="oil",
                operation="apply_effect",
                value_json=coat.model_dump_json(),
            )
        )
        out |= {"result": "oiled", "instance_id": coat.instance_id}
        return tuple(effects), json.dumps(out, sort_keys=True)
    if not prepared.harms:
        out["result"] = "unharmed"  # the failure the throw shows; no type stated
        return tuple(effects), json.dumps(out, sort_keys=True)
    damage = DamageType(_value(fact.damage_type))
    terms = fact.damage
    drawn = request(
        dice,
        f"{terms.count}{_value(terms.die)}",
        RollRequest(
            purpose=RollPurpose.DAMAGE,
            roller=("character", str(character.subject_id)),
            label=f"{prepared.where[1].replace('_', ' ').title()} damage",
            modifiers=(),
            source_refs=(source,),
        ),
    )
    amount = max(0, drawn.chosen + (getattr(terms, "modifier", 0) or 0))
    hit = take_damage(target, amount, damage, critical=False, relentless=True)
    hit = with_relentless_rage(target, hit, dice)
    hit = with_undead_fortitude(
        target, hit, dice, critical=False, parts=((amount, damage),)
    )
    effects.extend(hit.effects)
    if getattr(fact, "starts_burning", None) is not None:
        from afterworlds.pipeline.rpg import burning

        lit = burning.start(target)
        effects.extend(lit)
        out["burning"] = "started" if lit else "already_burning"
    out |= {
        "result": "damaged",
        "damage_type": damage.value,
        "damage_rolled": amount,
        "raw_rolls": list(drawn.raw_rolls),
        "damage": hit.provenance(),
    }
    return tuple(effects), json.dumps(out, sort_keys=True)


@dataclass(frozen=True)
class PreparedEscape:
    restrained: TurnSubject
    instance: Any
    fact: Any
    participant: Any  # contests.PreparedParticipant
    certificate: Certificate


def _subject(
    ref: SubjectRef,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject | None:
    if ref.kind == "character" and ref.subject_id == character.subject_id:
        return character
    return subjects.get((ref.kind, str(ref.subject_id)))


def prepare_escape(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> PreparedEscape:
    """Validate freeing a creature from a Net before any die, or refuse."""
    from afterworlds.pipeline.rpg import contests
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.net_escape
    if sel is None:
        raise _refuse("a net_escape names the Restrained creature and who acts")
    if character.index is None:
        raise _refuse("the binding was not resolved", RefusalKind.MISSING_AUTHORITY)
    certificate = certify(Operation.THROWN_ITEM, character.index)
    restrained = _subject(sel.restrained, character, subjects)
    escaper = _subject(sel.escaper, character, subjects)
    if restrained is None or escaper is None:
        raise _refuse("the Restrained creature and who acts are read for this Turn")
    assert restrained.index is not None
    held = [
        (c, fam, fact)
        for c in restrained.stored.state.conditions or ()
        if c.source is not None and c.source.component_key is not None
        for fam, fact in _typed(
            restrained.index, (c.source.record_key, c.source.component_key)
        )
        if fam == NET and c.condition is ConditionKind(_value(fact.condition))
    ]
    if not held:
        raise _refuse("the creature is not held by a Net")
    instance, _, fact = held[0]
    if _value(fact.escape_cost) != ActionCost.ACTION.value:
        raise _refuse("the Net's escape cost is untyped", RefusalKind.MISSING_AUTHORITY)
    if escaper is not restrained and sel.distance_ft > fact.escape_helper_within_ft:
        raise _refuse(
            f"a helper frees the creature within {fact.escape_helper_within_ft} "
            f"feet, not {sel.distance_ft}"
        )
    blocked = cannot_act(escaper, ActionCost.ACTION)
    if blocked:
        raise _refuse(f"who acts cannot take an action ({blocked})")
    check = fact.escape_check
    participant = contests._participant(  # noqa: SLF001
        ContestParticipant(
            subject=sel.escaper,
            ability=str(_value(check.ability)),
            skill=str(_value(check.skill)),
        ),
        character,
        subjects,
        Operation.THROWN_ITEM,
        proposal.source_sight,
    )
    return PreparedEscape(restrained, instance, fact, participant, certificate)


def escape(
    prepared: PreparedEscape, dice: Any
) -> tuple[tuple[SheetEffect, ...], str, Any, int]:
    """Roll the check against the Net's typed escape DC; a success frees."""
    from afterworlds.pipeline.rpg import contests
    from afterworlds.pipeline.rpg.dice import RollRequest, request

    part, dc = prepared.participant, prepared.fact.escape_dc
    net = prepared.instance.source
    source = f"{net.record_key}/{net.component_key}"
    drawn = request(
        dice,
        part.expression,
        RollRequest(
            purpose=RollPurpose.SKILL_CHECK,
            roller=part.key,
            label=part.label("check"),
            modifiers=tuple((k, v, source) for k, v in part.breakdown.items()),
            dc=dc,
            source_refs=(source,),
        ),
    )
    total = drawn.chosen + part.modifier
    freed = total >= dc
    effects: list[SheetEffect] = list(contests.spend_help(part))
    if freed:
        effects.append(
            _subject_effect(
                prepared.restrained,
                target=prepared.instance.condition.value,
                operation="clear_condition",
                value_json=json.dumps({"instance_id": prepared.instance.instance_id}),
            )
        )
    out = {
        "operation": Operation.THROWN_ITEM.value,
        "certificate": prepared.certificate.as_json(),
        "net_escape": {
            "result": "freed" if freed else "held",
            "instance_id": prepared.instance.instance_id,
            "escaper": part.ref.model_dump(mode="json"),
            "total": total,
            "dc": dc,
            "modifier": part.modifier,
            "breakdown": part.breakdown,
            "advantage_sources": list(part.advantage_sources),
            "disadvantage_sources": list(part.disadvantage_sources),
            "authorities": part.templates,
        },
    }
    return tuple(effects), json.dumps(out, sort_keys=True), drawn, total
