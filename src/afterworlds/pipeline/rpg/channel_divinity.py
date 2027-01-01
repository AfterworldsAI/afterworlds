"""Paladin Channel Divinity — CRD Issue 15d (#231) M2, Paladin lane.

Divine Sense (``classes.md``:5586-5601) and the Oath of Devotion's Sacred
Weapon (:5968-5974). Every rule is a landed schema 40 fact (C28, selected),
read by class; a binding missing one (C27, or the fact removed) refuses by
name before any die, and one typed twice or in another shape refuses too.
There is no product fallback.

* **Uses**: the ``feature_uses`` counter ``classes.paladin:channel_divinity``
  (created at Paladin level 3, :mod:`.advancement`); Divine Sense costs its
  ``option_use_cost``, Sacred Weapon its ``feature_use_cost``. A finished
  rest regains them as the counter's typed ``regain`` says (:mod:`.rest`).
* **Divine Sense** (``channel_divinity`` operation): the Bonus Action, one
  use, a standing effect for the typed minutes, ended early when the Paladin
  has the Incapacitated condition (:func:`ended_by`). The GameMaster names
  the creatures within the typed range; only those of the typed creature
  types are disclosed, with their type and nothing else (``detect`` re-reads
  while it stands, at no cost).
* **Sacred Weapon** (``weapon_attack.sacred_weapon``): on an attack of the
  Attack action with a held Melee weapon, one use imbues that weapon (an
  effect bound to its ``item_id``) for the typed minutes or until used again.
  Each attack roll with it adds the Charisma modifier (typed minimum), each
  hit deals its normal type or the typed alternative, the attacker's choice
  (the GameMaster's for a companion; a hidden roll asks nothing and keeps
  the normal type). It ends early at will (no action) or by elapsed time.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, replace
from typing import Any, Literal
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    ConditionKind,
    CreatureDetectionFact,
    DamageType,
    DurationKind,
    EffectEndsOnFact,
    FeatureTriggerFact,
    FeatureUseCostFact,
    FeatureUsesFact,
    ImbuedWeaponFact,
    LightEmissionFact,
    OptionUseCostFact,
    TimeUnit,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    EffectEnd,
    GrantSource,
    SubjectReference,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnSubject,
    with_effects,
)

__all__ = [
    "DIVINE_SENSE",
    "RECORDS",
    "SACRED_WEAPON",
    "Imbued",
    "choose_type",
    "ended_by",
    "for_attack",
    "kept_through",
    "label",
    "prepare",
    "preview_imbue",
    "take",
]

PALADIN = "classes.paladin"
DEVOTION = "classes.paladin.oath_of_devotion"
Feature = tuple[str, str]
CHANNEL: Feature = ("classes.paladin.channel_divinity", "channel_divinity")
DIVINE_SENSE: Feature = ("classes.paladin.channel_divinity", "divine_sense")
SACRED_WEAPON: Feature = (
    "classes.paladin.oath_of_devotion.sacred_weapon",
    "sacred_weapon",
)
NAMES = {DIVINE_SENSE: "Divine Sense", SACRED_WEAPON: "Sacred Weapon"}
_SELECTED = {"divine_sense": DIVINE_SENSE, "sacred_weapon": SACRED_WEAPON}
#: The records whose standing effects this module executes (:mod:`.mastery`).
RECORDS = frozenset({DIVINE_SENSE[0], SACRED_WEAPON[0]})
#: Sacred Weapon's typed endings this runtime executes.
_ENDS = frozenset({"feature_used_again", "subject_ends_it", "weapon_not_carried"})
_REVEALS = frozenset({"location", "creature_type"})
_SECONDS = {TimeUnit.MINUTE.value: 60, TimeUnit.HOUR.value: 3600}
NORMAL = "normal_type"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _value(v: object) -> str:
    return str(getattr(v, "value", v))


def _key(ref: object) -> Feature:
    return (
        str(getattr(ref, "record_key", "")),
        str(getattr(ref, "component_key", "")),
    )


def _shape(feature: Feature) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{feature[0]}/{feature[1]} is typed in a shape not executed here",
    )


def _untyped(feature: Feature) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{NAMES[feature]} ({feature[0]}/{feature[1]}) is not typed under this "
        "rules release; nothing was written",
    )


def _effect(
    subject: TurnSubject,
    operation: str,
    value: object,
    target: str = "channel_divinity",
) -> SheetEffect:
    return SheetEffect(
        target=target,
        operation=operation,  # type: ignore[arg-type]
        value_json=value if isinstance(value, str) else json.dumps(value),
        subject_kind="character",
        subject_id=subject.subject_id,
    )


def _typed[F](
    index: AuthorityIndex, record: str, component: str, kind: type[F]
) -> list[F]:
    return [f for f in facts_of(index, record, component) if isinstance(f, kind)]


def _one[F](index: AuthorityIndex, feature: Feature, kind: type[F]) -> F | None:
    found = _typed(index, *feature, kind)
    if len(found) > 1:
        raise _shape(feature)
    return found[0] if found else None


# ---------------------------------------------------------------------------
# Typed terms
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Terms:
    """A feature's typed terms: its use cost, span and the fact itself."""

    feature: Feature
    cost: int
    lasts_seconds: int
    fact: Any
    authorities: dict[str, str]


def _counter_terms(index: AuthorityIndex) -> Any:
    uses = _one(index, CHANNEL, FeatureUsesFact)
    if uses is None:
        return None
    if _key(getattr(uses, "count_from", None))[0] != PALADIN or not getattr(
        uses, "entitlement_key", None
    ):
        raise _shape(CHANNEL)
    return uses


def _sense_terms(index: AuthorityIndex) -> Terms | None:
    detection = _one(index, DIVINE_SENSE, CreatureDetectionFact)
    costs = [
        f
        for f in _typed(index, *CHANNEL, OptionUseCostFact)
        if _key(getattr(f, "option", None)) == DIVINE_SENSE
    ]
    if detection is None or not costs or _counter_terms(index) is None:
        return None
    action = [
        f for f in facts_of(index, *DIVINE_SENSE) if isinstance(f, ActionEconomyFact)
    ]
    minutes = getattr(detection, "lasts_minutes", None)
    within = getattr(detection, "within_ft", None)
    uses = getattr(costs[0], "uses", None)
    if (
        len(costs) != 1
        or len(action) != 1
        or action[0].cost is not ActionCost.BONUS_ACTION
        or not isinstance(minutes, int)
        or minutes < 1
        or not isinstance(within, int)
        or not tuple(getattr(detection, "creature_types", ()))
        or not set(map(_value, getattr(detection, "reveals", ()))) <= _REVEALS
        or not isinstance(uses, int)
        or uses < 1
    ):
        raise _shape(DIVINE_SENSE)
    return Terms(
        DIVINE_SENSE,
        uses,
        minutes * 60,
        detection,
        {f"feature:{CHANNEL[0]}": certify_template(index, CHANNEL[0])},
    )


def _weapon_terms(index: AuthorityIndex) -> Terms | None:
    imbued = _one(index, SACRED_WEAPON, ImbuedWeaponFact)
    cost = _one(index, SACRED_WEAPON, FeatureUseCostFact)
    trigger = _one(index, SACRED_WEAPON, FeatureTriggerFact)
    ends = _one(index, SACRED_WEAPON, EffectEndsOnFact)
    light = _one(index, SACRED_WEAPON, LightEmissionFact)
    if None in (imbued, cost, trigger, ends) or _counter_terms(index) is None:
        return None
    lasts = getattr(imbued, "lasts", None)
    unit = _SECONDS.get(_value(getattr(lasts, "unit", None)))
    amount = getattr(lasts, "amount", None)
    uses = getattr(cost, "uses", None)
    if (
        unit is None
        or not isinstance(amount, int)
        or amount < 1
        or getattr(lasts, "or_until", None) is not None
        or _key(getattr(cost, "uses_of", None)) != CHANNEL
        or not isinstance(uses, int)
        or uses < 1
        or _value(getattr(trigger, "on", "")) != "attack_action_taken"
        or getattr(trigger, "once_per_turn", True) is not False
        or not set(map(_value, getattr(ends, "on", ()))) <= _ENDS
        or _value(getattr(imbued, "attack_bonus_ability", "")) != "charisma"
        or not isinstance(getattr(imbued, "minimum_bonus", None), int)
        or (
            light is not None
            and (
                getattr(light, "cone", False)
                or getattr(light, "fuel", None) is not None
                or getattr(light, "lasts", None) is not None
            )
        )
    ):
        raise _shape(SACRED_WEAPON)
    DamageType(_value(getattr(imbued, "alternative_damage_type", "")))
    return Terms(
        SACRED_WEAPON,
        uses,
        amount * unit,
        imbued,
        {
            f"feature:{CHANNEL[0]}": certify_template(index, CHANNEL[0]),
            f"feature:{SACRED_WEAPON[0]}": certify_template(index, SACRED_WEAPON[0]),
        },
    )


def _terms(index: AuthorityIndex, feature: Feature) -> Terms:
    found = _sense_terms(index) if feature == DIVINE_SENSE else _weapon_terms(index)
    if found is None:
        raise _untyped(feature)
    return found


# ---------------------------------------------------------------------------
# Uses
# ---------------------------------------------------------------------------


def _paladin(subject: TurnSubject) -> Any:
    return next(
        (
            c
            for c in getattr(subject.stored.state, "classes", None) or ()
            if c.class_record_key == PALADIN
        ),
        None,
    )


def spend(subject: TurnSubject, terms: Terms) -> tuple[SheetEffect, dict[str, object]]:
    """*terms*' cost expended from the Channel Divinity counter (an absolute
    write), or a refusal before any effect: none recorded, or none left."""
    index = subject.index
    assert index is not None  # noqa: S101 - _terms read it
    uses = _counter_terms(index)
    counter_id = f"{_key(uses.count_from)[0]}:{uses.entitlement_key}"
    held = next(
        (
            c
            for c in getattr(subject.stored.state, "usage_counters", None) or ()
            if c.counter_id == counter_id
        ),
        None,
    )
    if held is None or held.maximum is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no Channel Divinity uses"
        )
    if held.expended + terms.cost > held.maximum:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"no use of Channel Divinity is left ({held.expended} of "
            f"{held.maximum} expended)",
        )
    spent = held.model_copy(update={"expended": held.expended + terms.cost})
    return _effect(subject, "set", spent.model_dump(mode="json"), "usage_counter"), {
        "uses_before": held.maximum - held.expended,
        "uses_after": held.maximum - spent.expended,
    }


# ---------------------------------------------------------------------------
# Standing effects
# ---------------------------------------------------------------------------


def standing(subject: TurnSubject, feature: Feature) -> ActiveEffect | None:
    """*subject*'s standing *feature* effect, if any (two refuse)."""
    found = [
        e
        for e in getattr(subject.stored.state, "active_effects", None) or ()
        if (e.source.record_key, e.source.component_key) == feature
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"the subject records two {NAMES[feature]}s"
        )
    return found[0] if found else None


def _lasting(terms: Terms, effect: ActiveEffect) -> None:
    """A stored effect not of the shape this module records refuses."""
    ends = effect.ends
    if (
        ends is None
        or ends.kind is not DurationKind.TIMED
        or ends.unit is None
        or (ends.amount or 0) * _SECONDS.get(ends.unit.value, 0) != terms.lasts_seconds
        or effect.elapsed_seconds is None
        or effect.elapsed_seconds >= terms.lasts_seconds
        or ((terms.feature == SACRED_WEAPON) != (effect.item_id is not None))
    ):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored {NAMES[terms.feature]} is not one this runtime records",
        )


def _active(
    subject: TurnSubject, feature: Feature
) -> tuple[ActiveEffect, Terms] | None:
    effect = standing(subject, feature)
    if effect is None:
        return None
    index = subject.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the binding was not resolved")
    terms = _terms(index, feature)
    _lasting(terms, effect)
    return effect, terms


def _new(
    subject: TurnSubject, feature: Feature, terms: Terms, item: UUID | None
) -> ActiveEffect:
    assert terms.lasts_seconds % 60 == 0  # noqa: S101 - typed in minutes
    me = SubjectReference(kind="character", subject_id=subject.subject_id)
    return ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=feature[0], component_key=feature[1]),
        concentration=False,
        caster=me,
        targets=(me,),
        item_id=item,
        ends=EffectEnd(
            kind=DurationKind.TIMED,
            amount=terms.lasts_seconds // 60,
            unit=TimeUnit.MINUTE,
        ),
        elapsed_seconds=0,
    )


def _end(subject: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return _effect(subject, "end_effect", {"instance_id": effect.instance_id})


def _apply(subject: TurnSubject, effect: ActiveEffect) -> SheetEffect:
    return _effect(subject, "apply_effect", effect.model_dump_json())


def ended_by(
    character: TurnCharacter, effects: tuple[SheetEffect, ...]
) -> tuple[SheetEffect, ...]:
    """Divine Sense's end when *effects* give its holder the Incapacitated
    condition (Unconscious brings it), in the same mutation."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = character.index
    found = None if index is None else _active(character, DIVINE_SENSE)
    if found is None or not getattr(found[1].fact, "ends_if_incapacitated", False):
        return ()
    after = with_effects(character, list(effects))
    assert index is not None  # noqa: S101 - _active read it
    if any(c.condition is ConditionKind.INCAPACITATED for c in effective(after, index)):
        return (_end(character, found[0]),)
    return ()


def kept_through(subject: TurnSubject, imposes: frozenset[ConditionKind]) -> bool:
    """Whether the conditions *imposes* leave a standing Divine Sense
    standing (an operation that applies them records no end, so it refuses)."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = subject.index
    if (
        not isinstance(subject, TurnCharacter)
        or index is None
        or not imposes
        or standing(subject, DIVINE_SENSE) is None
    ):
        return True
    found = _active(subject, DIVINE_SENSE)
    if found is None or not getattr(found[1].fact, "ends_if_incapacitated", False):
        return True
    probe = tuple(
        ConditionInstance(
            instance_id=f"probe-{kind.value}",
            condition=kind,
            visibility=ConditionVisibility.HIDDEN,
            level=1 if kind is ConditionKind.EXHAUSTION else None,
        )
        for kind in imposes
    )
    state = subject.stored.state.model_copy(update={"conditions": probe})
    probed = replace(subject, stored=replace(subject.stored, state=state))
    return all(
        c.condition is not ConditionKind.INCAPACITATED for c in effective(probed, index)
    )


def carried(subject: TurnSubject, effect: ActiveEffect) -> bool:
    """Whether *subject* still carries the weapon *effect* imbues (one
    dropped or given away leaves its holdings: Sacred Weapon has ended)."""
    items = getattr(subject, "items", None) or ()
    return any(i.item_id == effect.item_id for i in items)


def shown(subject: TurnSubject) -> list[dict[str, Any]]:
    """*subject*'s lit Sacred Weapon, for the GameMaster's scene light
    (:func:`.light.shown`'s row shape): its typed radii and time elapsed."""
    index = subject.index
    effect = (
        standing(subject, SACRED_WEAPON) if isinstance(subject, TurnCharacter) else None
    )
    if index is None or effect is None or not carried(subject, effect):
        return []
    light = _light(index)
    if light is None:
        return []
    return [
        {
            "item_id": str(effect.item_id),
            "item": f"{SACRED_WEAPON[0]}/{SACRED_WEAPON[1]}",
            **light,
            "elapsed_seconds": effect.elapsed_seconds,
        }
    ]


def check_light(subject: TurnSubject, stated: str, field: str) -> None:
    """Refuse a stated Dim Light or Darkness for *subject*'s own space while
    its Sacred Weapon sheds Bright Light there (magical darkness and heavy
    obscurement are the GameMaster's: the light does not pierce them)."""
    if stated in ("dim", "darkness") and any(
        (row.get("bright_radius_ft") or 0) > 0 for row in shown(subject)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{field} states {stated}, but its subject's Sacred Weapon sheds "
            "Bright Light on its space",
        )


def check_map(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: Any,
    placement: Any,
) -> None:
    """Refuse a Divine Sense ``within_range`` the scene's map contradicts: a
    named creature it measures beyond the typed range, or an unnamed one it
    measures within (generic where a token is hidden). Unmeasured: the
    GameMaster's statement stands."""
    chosen = proposal.channel_divinity
    index = character.index
    if placement is None or chosen is None or chosen.within_range is None or not index:
        return
    try:
        terms = _sense_terms(index)
    except AdjudicationRefusal:
        return  # prepare refuses the shape by name
    if terms is None:
        return
    others = {
        (
            "character" if isinstance(s, TurnCharacter) else "creature",
            str(s.subject_id),
        ): s
        for s in subjects
    }
    by = proposal.actor
    me = character
    if by is not None and (by.kind, str(by.subject_id)) in others:
        me = others.pop((by.kind, str(by.subject_id)))
    others.pop(("character", str(me.subject_id)), None)
    named = {(r.kind, str(r.subject_id)) for r in chosen.within_range}
    for key, other in others.items():
        feet = placement.feet(me, other)
        if feet is None or (key in named) == (feet <= terms.fact.within_ft):
            continue
        precise = _refuse(
            RefusalKind.INVALID_SELECTION,
            f"within_range does not match the scene's map ({feet} feet)",
        )
        if not placement.hidden([me, other]):
            raise precise
        from afterworlds.pipeline.rpg.aura_reach import _GENERIC

        raise _refuse(RefusalKind.INVALID_SELECTION, _GENERIC) from precise


# ---------------------------------------------------------------------------
# The channel_divinity operation
# ---------------------------------------------------------------------------

Step = Literal["start", "detect", "end", "elapsed"]


@dataclass(frozen=True)
class Prepared:
    feature: Feature
    step: Step
    subject: TurnCharacter
    certificate: Any
    terms: Terms
    current: ActiveEffect | None
    elapsed: int | None = None
    disclosed: tuple[tuple[TurnSubject, str], ...] = ()
    hallowed: tuple[tuple[str, str], ...] | None = None


def _selection(proposal: RollProposal) -> tuple[Feature, Step]:
    from afterworlds.pipeline.rpg.rage import _OTHER_SELECTIONS

    chosen = proposal.channel_divinity
    named = [
        n
        for n in (*_OTHER_SELECTIONS, "rage", "help")
        if n != "channel_divinity" and getattr(proposal, n, None) is not None
    ]
    if chosen is None or named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "channel_divinity names its effect and step, and nothing else"
            + (f" (not: {', '.join(named)})" if named else ""),
        )
    if (chosen.step == "elapsed") != (proposal.attestation is not None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "channel_divinity names an attestation for elapsed, and only then",
        )
    sensing = chosen.effect == "divine_sense" and chosen.step in ("start", "detect")
    if (chosen.within_range is not None) != sensing or (
        chosen.hallowed is not None and not sensing
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "within_range (and hallowed) is the GameMaster's statement of the "
            "creatures (and consecrated or desecrated places and objects) within "
            "Divine Sense's range (an empty list: none), for its start or detect "
            "only",
        )
    return _SELECTED[chosen.effect], chosen.step


def _detected(
    proposal: RollProposal,
    subject: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    terms: Terms,
) -> tuple[tuple[TurnSubject, str], ...]:
    """The named creatures Divine Sense discloses: those of its typed types.
    The others are not recorded; a refusal names no creature or type."""
    from afterworlds.pipeline.rpg.creature_types import target_type

    chosen = proposal.channel_divinity
    assert chosen is not None and chosen.within_range is not None  # noqa: S101
    types = set(map(_value, terms.fact.creature_types))
    seen: set[tuple[str, str]] = set()
    found: list[tuple[TurnSubject, str]] = []
    for ref in chosen.within_range:
        key = (ref.kind, str(ref.subject_id))
        other = subjects.get(key)
        if other is None or key in seen or other.subject_id == subject.subject_id:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "each creature within Divine Sense's range is another subject read "
                "for this Turn, named once",
            )
        seen.add(key)
        kind = _value(target_type(other, "a creature within range").type)
        if kind in types:
            found.append((other, kind))
    if (chosen.hallowed is not None) != bool(
        getattr(terms.fact, "detects_consecrated_or_desecrated", False)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "hallowed states the consecrated or desecrated places and objects "
            "within Divine Sense's range (an empty list: none) where its typed "
            "detection reads them, and only then",
        )
    return tuple(found)


def prepare(
    proposal: RollProposal,
    subject: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> Prepared:
    """Validate a ``channel_divinity`` before any effect, or refuse (typed).
    Whose turn it is and the Bonus Action are the economy's."""
    from afterworlds.pipeline.rpg.conditions import cannot_act

    feature, step = _selection(proposal)
    index = subject.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the binding was not resolved")
    certificate = certify(Operation.CHANNEL_DIVINITY, index)
    terms = _terms(index, feature)
    paladin = _paladin(subject)
    if paladin is None or (
        feature == SACRED_WEAPON and paladin.subclass_record_key != DEVOTION
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the character has no {NAMES[feature]}"
        )
    if subject.stored.state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
    current = standing(subject, feature)
    if current is not None:
        _lasting(terms, current)
    if step == "start" and feature == SACRED_WEAPON:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Sacred Weapon is used when the character takes the Attack action: "
            "weapon_attack with sacred_weapon",
        )
    if step == "end":
        if feature == DIVINE_SENSE:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Divine Sense is not ended at will; it lasts its typed span",
            )
        if current is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character has no standing {NAMES[feature]} to end",
            )
        return Prepared(feature, step, subject, certificate, terms, current)
    if step == "elapsed":
        return _timed(proposal, feature, subject, certificate, terms, current)
    if proposal.visibility is RollVisibility.HIDDEN:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[feature]} is the character's own visible choice; it is "
            "proposed shown",
        )
    if step == "detect":
        if current is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character has no standing Divine Sense",
            )
    else:
        if current is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "the character's Divine Sense stands"
            )
        blocked = cannot_act(subject, ActionCost.BONUS_ACTION)
        if blocked:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character cannot take a Bonus Action ({blocked})",
            )
        spend(subject, terms)  # refuses none recorded or none left
    disclosed = _detected(proposal, subject, subjects, terms)
    return Prepared(
        feature,
        step,
        subject,
        certificate,
        terms,
        current,
        disclosed=disclosed,
        hallowed=proposal.channel_divinity.hallowed,  # type: ignore[union-attr]
    )


def _timed(
    proposal: RollProposal,
    feature: Feature,
    subject: TurnCharacter,
    certificate: Any,
    terms: Terms,
    current: ActiveEffect | None,
) -> Prepared:
    attestation = proposal.attestation
    assert attestation is not None  # noqa: S101 - _selection checked
    if attestation.elapsed_seconds is None or attestation.elapsed_hours is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{NAMES[feature]}'s elapsed time is attested in total seconds",
        )
    if current is None or current.instance_id != attestation.instance_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.instance_id!r} is not the character's standing "
            f"{NAMES[feature]}",
        )
    recorded = current.elapsed_seconds or 0
    if attestation.elapsed_seconds < recorded:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.elapsed_seconds} seconds contradicts the {recorded} "
            f"already attested for this {NAMES[feature]}: its time only moves forward",
        )
    return Prepared(
        feature,
        "elapsed",
        subject,
        certificate,
        terms,
        current,
        attestation.elapsed_seconds,
    )


def take(prepared: Prepared) -> tuple[tuple[SheetEffect, ...], str]:
    """The effects of a prepared ``channel_divinity`` and its provenance."""
    from afterworlds.pipeline.rpg.mastery import reference

    subject, feature, terms = prepared.subject, prepared.feature, prepared.terms
    provenance: dict[str, object] = {
        "operation": Operation.CHANNEL_DIVINITY.value,
        "certificate": prepared.certificate.as_json(),
        "feature": f"{feature[0]}/{feature[1]}",
        "step": prepared.step,
        "authorities": terms.authorities,
    }
    current = prepared.current
    effects: tuple[SheetEffect, ...] = ()
    if prepared.step == "end":
        assert current is not None  # noqa: S101 - prepare checked
        provenance |= {
            "effect": current.instance_id,
            "result": "ended",
            # Dropped or given away (no play operation moves it): not carried.
            "reason": "not_carried" if not carried(subject, current) else "at_will",
        }
        return (_end(subject, current),), json.dumps(provenance, sort_keys=True)
    if prepared.step == "elapsed":
        assert current is not None and prepared.elapsed is not None  # noqa: S101
        total, recorded = prepared.elapsed, current.elapsed_seconds or 0
        if total >= terms.lasts_seconds:
            result, effects = "ended", (_end(subject, current),)
        elif total == recorded:
            result = "unchanged"
        else:
            result = "recorded"
            timed = current.model_copy(update={"elapsed_seconds": total})
            effects = (_end(subject, current), _apply(subject, timed))
        provenance |= {
            "effect": current.instance_id,
            "elapsed_seconds_before": recorded,
            "elapsed_seconds": total,
            "longest_seconds": terms.lasts_seconds,
            "result": result,
        }
        return effects, json.dumps(provenance, sort_keys=True)
    if prepared.step == "start":
        used, spent = spend(subject, terms)
        effect = _new(subject, feature, terms, None)
        effects = (used, _apply(subject, effect))
        provenance |= {**spent, "effect": effect.instance_id, "result": "started"}
    else:
        assert current is not None  # noqa: S101 - prepare checked
        provenance |= {"effect": current.instance_id, "result": "detected"}
    provenance |= {
        "within_ft": terms.fact.within_ft,
        # Location and creature type only: the GameMaster narrates where.
        "detected": [
            {
                "subject": reference(other).model_dump(mode="json"),
                "creature_type": kind,
            }
            for other, kind in prepared.disclosed
        ],
    }
    if prepared.hallowed is not None:
        # Presence only: the Writer is told no more (:func:`label`).
        provenance["hallowed"] = [{"kind": k, "what": w} for k, w in prepared.hallowed]
    return effects, json.dumps(provenance, sort_keys=True)


def label(provenance: dict[str, Any]) -> str:
    """The Writer's label: the feature and, for Divine Sense, the creature
    types sensed with their count, nothing else."""
    feature = str(provenance.get("feature", ""))
    if feature == f"{SACRED_WEAPON[0]}/{SACRED_WEAPON[1]}":
        return (
            "Sacred Weapon ends"
            if provenance.get("result") == "ended"
            else ("Sacred Weapon")
        )
    if provenance.get("result") == "ended":
        return "Divine Sense ends"
    detected = provenance.get("detected")
    if not isinstance(detected, list):
        return "Divine Sense"
    counts = Counter(str(d.get("creature_type", "")) for d in detected)
    sensed = [f"{n} {kind.capitalize()}" for kind, n in sorted(counts.items())]
    hallowed = provenance.get("hallowed")
    if isinstance(hallowed, list):
        sites = Counter(f"{h.get('kind')} {h.get('what')}" for h in hallowed)
        sensed += [f"{n} {site}" for site, n in sorted(sites.items())]
    return "Divine Sense: " + (", ".join(sensed) or "none sensed")


# ---------------------------------------------------------------------------
# Sacred Weapon on a weapon attack
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Imbued:
    """Sacred Weapon on this attack: its bonus, the alternative damage type,
    what it rests on, its writes, and its record (the hit's choice added)."""

    bonus: int
    alternative: DamageType
    authorities: dict[str, str]
    spent: tuple[SheetEffect, ...]
    record: dict[str, object]


def _bonus(index: AuthorityIndex, subject: TurnCharacter, terms: Terms) -> int:
    from afterworlds.pipeline.rpg.open_increases import ability_score

    score, _ = ability_score(index, subject.stored.state, AbilityScore.CHARISMA)
    return max(int(terms.fact.minimum_bonus), (score - 10) // 2)


def _light(index: AuthorityIndex) -> dict[str, object] | None:
    light = _one(index, SACRED_WEAPON, LightEmissionFact)
    if light is None:
        return None
    return {
        "bright_radius_ft": getattr(light, "bright_radius_ft", None),
        "dim_beyond_ft": getattr(light, "dim_beyond_ft", None),
    }


def _start(
    subject: TurnSubject, terms: Terms, item: UUID, current: ActiveEffect | None
) -> tuple[tuple[SheetEffect, ...], ActiveEffect, dict[str, object]]:
    used, spent = spend(subject, terms)
    effect = _new(subject, SACRED_WEAPON, terms, item)
    ended = (_end(subject, current),) if current is not None else ()
    return (used, *ended, _apply(subject, effect)), effect, spent


def for_attack(
    subject: TurnCharacter,
    *,
    flag: bool,
    item: UUID | None,
    melee_weapon: bool,
    thrown: bool,
    attack_action: bool,
    hidden: bool,
) -> Imbued | None:
    """Sacred Weapon on a ``weapon_attack``, validated before any die: begun
    now (*flag*), or standing on this weapon. ``None`` otherwise (its effect
    stands on another weapon, or none does)."""
    index = subject.index
    if index is None:
        return None
    current = (
        _active(subject, SACRED_WEAPON) if standing(subject, SACRED_WEAPON) else None
    )
    if current is not None and not carried(subject, current[0]):
        # Dropped or given away: ended on every read. Its end is written by
        # the next start, a rest that outlasts it, or ``channel_divinity`` end.
        lost, current = current, None
    else:
        lost = None
    if flag:
        paladin = _paladin(subject)
        if paladin is None or paladin.subclass_record_key != DEVOTION:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "the character has no Sacred Weapon"
            )
        terms = _terms(index, SACRED_WEAPON)
        if not attack_action:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Sacred Weapon is used when the character takes the Attack action",
            )
        if item is None or not melee_weapon or thrown:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Sacred Weapon imbues a Melee weapon the character is holding",
            )
        if hidden:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Sacred Weapon is the character's own visible choice; it is "
                "proposed shown",
            )
        if subject.stored.state.active_effects is None:
            raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
        before = current or lost
        spent, effect, uses = _start(
            subject, terms, item, before[0] if before else None
        )
        record: dict[str, object] = {
            **uses,
            "result": "started",
            "effect": effect.instance_id,
            **({"ended": before[0].instance_id} if before else {}),
        }
    elif current is not None and item is not None and current[0].item_id == item:
        effect, terms = current
        # Thrown, the weapon is no longer carried: the effect ends.
        spent = (_end(subject, effect),) if thrown else ()
        record = {
            "result": "ended_not_carried" if thrown else "standing",
            "effect": effect.instance_id,
        }
    else:
        return None
    light = _light(index)
    return Imbued(
        bonus=_bonus(index, subject, terms),
        alternative=DamageType(_value(terms.fact.alternative_damage_type)),
        authorities=terms.authorities,
        spent=spent,
        record={**record, **({"light": light} if light else {})},
    )


def preview_imbue(
    proposal: RollProposal, subject: TurnCharacter
) -> tuple[SheetEffect, ...]:
    """A Sacred Weapon begun by this attack, certain whatever its dice, so a
    later attack this Turn with the same weapon reads it standing."""
    sel = proposal.weapon_attack
    index = subject.index
    if sel is None or not sel.sacred_weapon or sel.weapon_item_id is None or not index:
        return ()
    current = (
        _active(subject, SACRED_WEAPON) if standing(subject, SACRED_WEAPON) else None
    )
    terms = _terms(index, SACRED_WEAPON)
    return _start(subject, terms, sel.weapon_item_id, current[0] if current else None)[
        0
    ]


def choose_type(
    imbued: Imbued,
    normal: DamageType,
    hidden: bool,
    dice: object,
    roller: tuple[str, str],
) -> tuple[DamageType, Imbued]:
    """This hit's damage type: its normal type or the alternative, the
    attacker's choice (the GameMaster's for a companion, routed by the
    decision source). A hidden roll asks nothing after its dice, nor does a
    direct call without a decision source: the normal type stands."""
    if normal is imbued.alternative:
        return normal, replace(
            imbued, record={**imbued.record, "damage_type": normal.value}
        )
    chosen = (
        None
        if hidden
        else decide(
            dice,
            DecisionRequest(
                decider=roller,
                prompt=(
                    f"Sacred Weapon: this hit deals its normal {normal.value} damage "
                    f"or {imbued.alternative.value} damage. Which?"
                ),
                options=(
                    DecisionOption(NORMAL, f"{normal.value.capitalize()} damage", ()),
                    DecisionOption(
                        imbued.alternative.value,
                        f"{imbued.alternative.value.capitalize()} damage",
                        (),
                    ),
                ),
                source_refs=(f"{SACRED_WEAPON[0]}/{SACRED_WEAPON[1]}",),
            ),
        )
    )
    if chosen not in (None, NORMAL, imbued.alternative.value):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{chosen!r} is not a Sacred Weapon option"
        )
    kind = imbued.alternative if chosen == imbued.alternative.value else normal
    return kind, replace(
        imbued,
        record={
            **imbued.record,
            "damage_type": kind.value,
            "damage_type_choice": "asked" if chosen is not None else "not_asked",
        },
    )
