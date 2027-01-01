"""The Dodge action — #231 M2 everyday (``glossary.dodge``,
``rules-glossary.md``:754; ``.claude-pr/m2-everyday/progress.md``).

Until the start of the dodger's next turn, an attack roll against it has
Disadvantage if it can see the attacker, and its Dexterity saving throws have
Advantage. It loses these benefits if it has the Incapacitated condition or
its Speed is 0. Executable only where the binding types both the loss (C28
``effect_ends_on``) and the sight qualifier on the Disadvantage (C28
``fact_qualifiers``); C27 types neither and refuses it by name.

* **Taken** with the action on the dodger's own turn, or as a Monk's Patient
  Defense for Focus (Disengage and Dodge as one Bonus Action,
  :func:`.martial.focus_package`/:func:`.martial.spend_focus`). Recorded on
  the dodger as an active effect ending at the start of its next turn
  (:func:`.mastery.expiring`).
* **Read** by a creature's attack roll against it (:func:`against`: the
  GameMaster states ``hit_defense.sees_attacker``) and by its own saving
  throws (:func:`on_save`). Every other site that refuses unexecuted effects
  passes it by id (:func:`ids`): it changes nothing else.
* **Lost**: no benefit is read while it is Incapacitated or its Speed is 0
  (:func:`lost`); a drop to 0 Hit Points ends it in the damage's own record
  (:func:`ended_by`).
  shortcut: a loss that comes and goes between two reads (Grappled, then
  escaped) is not recorded as an end; record it where conditions are
  applied when such a path is needed.
"""

from __future__ import annotations

import json
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    ConditionKind,
    EffectDurationFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    EffectEnd,
    GrantSource,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.rpg import HitDefense, RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnSubject,
    with_effects,
)

__all__ = [
    "DODGE",
    "SOURCE",
    "against",
    "ended_by",
    "ids",
    "lost",
    "on_save",
    "standing",
    "take",
    "typed",
]

DODGE = "glossary.dodge"
_BENEFITS = "dodge_benefits"
_LOST = "benefits_lost"
SOURCE = f"{DODGE}/{_BENEFITS}"
_SEES = "subject_sees_counterpart"
_ENDS_ON = frozenset({"has_incapacitated_condition", "speed_is_zero"})
_PATIENT_DEFENSE = "patient_defense"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _v(x: object) -> str:
    return str(getattr(x, "value", x))


def typed(index: AuthorityIndex) -> bool:
    """Whether *index* types Dodge's benefits, their sight qualifier and
    their loss, exactly as the source states them."""
    from afterworlds.ingestion.mechanical.representation import EffectEndsOnFact
    from afterworlds.pipeline.rpg.recovery import typed_facts

    component = index.component(DODGE, _BENEFITS)
    if component is None or component.applies_when is not None:
        return False
    facts = list(component.facts)
    adv = [ef for ef in facts if isinstance(ef.fact, AdvantageFact)]
    dur = [ef.fact for ef in facts if isinstance(ef.fact, EffectDurationFact)]
    if len(facts) != 3 or len(adv) != 2 or len(dur) != 1:
        return False
    shapes = set()
    for ef in adv:
        f = ef.fact
        assert isinstance(f, AdvantageFact)
        q = ef.qualifier.applies_when if ef.qualifier is not None else None
        shape = (_v(f.state), _v(f.roll.actor), _v(f.roll.context), _v(f.roll.ability))
        if shape == ("advantage", "subject", "saving_throw", "dexterity"):
            ok = q is None
        elif shape == ("disadvantage", "against_subject", "attack_roll", "None"):
            ok = (
                q is not None
                and _v(q.kind) == "perception"
                and _v(getattr(q, "perception", None)) == _SEES
                and not q.negated
            )
        else:
            ok = False
        if not ok or getattr(f, "use_limit", None) is not None:
            return False
        shapes.add(shape[0])
    d = dur[0]
    ends = typed_facts(index, DODGE, _LOST, EffectEndsOnFact)
    return (
        shapes == {"advantage", "disadvantage"}
        and _v(d.until) == "start_of_turn"
        and _v(d.whose) == "subject"
        and len(ends) == 1
        and frozenset(_v(t) for t in getattr(ends[0], "on", ())) == _ENDS_ON
    )


def standing(subject: TurnSubject) -> tuple[ActiveEffect, ...]:
    """*subject*'s recorded Dodge effects."""
    return tuple(
        e
        for e in subject.stored.state.active_effects or ()
        if e.source.record_key == DODGE
    )


def ids(subject: TurnSubject) -> frozenset[str]:
    """The instances of *subject*'s Dodge, for a site it changes nothing at."""
    return frozenset(e.instance_id for e in standing(subject))


def lost(subject: TurnSubject) -> bool:
    """Whether *subject* is Incapacitated (recorded or implied) or its Speed
    is 0: a typed condition setting it to 0, Exhaustion reducing it to 0, or
    a standing Steady Aim. Refuses where its conditions can't be read."""
    from afterworlds.pipeline.rpg import riders
    from afterworlds.pipeline.rpg.conditions import effective
    from afterworlds.pipeline.rpg.movement import (
        MoverProfile,
        RulesChanged,
        under_conditions,
    )

    index = subject.index
    if index is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the dodger's binding is absent")
    found = effective(subject, index)
    if any(c.condition is ConditionKind.INCAPACITATED for c in found):
        return True
    if riders.holds(subject.stored.state, riders.STEADY_AIM) is not None:
        return True  # its Speed is 0 until the end of the turn
    from afterworlds.pipeline.rpg import hazards

    if hazards.speed_zero(subject):
        return True  # #231 M2 gear: Caltrops' Speed 0
    walks = [
        int(s.feet or 0)
        for s in getattr(subject.stored.state, "speeds", None) or ()
        if _v(getattr(s, "mode", "")) == "walk"
    ]
    if not walks:
        raise _refuse(RefusalKind.MISSING_STATE, "the dodger records no Speed")
    walk = max(walks)
    try:
        moved = under_conditions(
            MoverProfile(token_id="dodge", walk_ft=walk, strength=10), subject
        )
    except RulesChanged as exc:
        raise _refuse(RefusalKind.UNSUPPORTED_CAPABILITY, str(exc)) from exc
    if moved is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the dodger's conditions can't be read"
        )
    from afterworlds.pipeline.rpg import species_traits

    # #231 M2: Frost's Chills and Slow add up and can bring the Speed to 0.
    cut = species_traits.speed_cut_ft(subject)
    if cut is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a Speed reduction stands (Frost's Chill or Slow) that the release "
            "doesn't type",
        )
    return moved.walk_ft - cut <= 0


def _require_typed(subject: TurnSubject) -> None:
    if subject.index is None or not typed(subject.index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{SOURCE} can change this roll and is not typed under this binding",
        )


def against(
    target: TurnSubject,
    attacker: TurnSubject,
    stated: HitDefense | None,
    sees: bool | None = None,
) -> str | None:
    """The Disadvantage a Dodging *target* gives an attack roll against it:
    its source, when it stands, is not lost and the GameMaster states the
    target sees the attacker (``hit_defense.sees_attacker``); ``None`` else.
    Refuses an unstated sight, or one the record or the attack's own sight
    (*sees*, :func:`.vision.target_sees`) contradicts."""
    if not standing(target):
        return None
    _require_typed(target)
    if lost(target):
        return None
    if stated is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the target is Dodging: state hit_defense.sees_attacker, whether it "
            "can see the attacker",
        )
    from afterworlds.pipeline.rpg.hit_defense import _unseen

    contradicted = (
        _unseen(target, attacker, stated, {}, sees)
        if isinstance(target, TurnCharacter)
        else None
    )
    if contradicted:
        raise _refuse(RefusalKind.INVALID_SELECTION, contradicted)
    from afterworlds.pipeline.rpg import vision

    vision.refuse_contradicted(stated.sees_attacker, sees)
    return SOURCE if stated.sees_attacker else None


def on_save(
    subject: TurnSubject, ability: AbilityScore | None
) -> tuple[frozenset[str], list[str]]:
    """A Dodging *subject*'s save: (its Dodge instances, executed here; the
    Advantage a Dexterity save has while the benefits are not lost)."""
    mine = ids(subject)
    if not mine:
        return mine, []
    _require_typed(subject)
    if ability is not AbilityScore.DEXTERITY or lost(subject):
        return mine, []
    return mine, [SOURCE]


def ended_by(
    character: TurnCharacter, effects: tuple[SheetEffect, ...]
) -> tuple[SheetEffect, ...]:
    """The end of *character*'s Dodge when *effects* leave it Incapacitated
    (a drop to 0 Hit Points: Unconscious), recorded in the same mutation."""
    from afterworlds.pipeline.rpg.conditions import effective

    mine = standing(character)
    if not mine or character.index is None:
        return ()
    after = with_effects(character, list(effects))
    if not any(
        c.condition is ConditionKind.INCAPACITATED
        for c in effective(after, character.index)
    ):
        return ()
    return tuple(_end(character, e.instance_id) for e in mine)


def _end(character: TurnCharacter, instance_id: str) -> SheetEffect:
    return SheetEffect(
        target="dodge",
        operation="end_effect",
        value_json=json.dumps({"instance_id": instance_id}),
        subject_kind="character",
        subject_id=character.subject_id,
    )


_OTHER_SELECTIONS = (
    "weapon_attack",
    "creature_attack",
    "creature_save_effect",
    "contest",
    "encounter",
    "creature_move",
    "ready",
    "subject",
    "rage",
    "rest_step",
    "healing_item_id",
    "recipient_within",
    "utilize_as",
    "hit_defense",
    "grapple_end",
    "help",
)


def take(
    proposal: RollProposal,
    character: TurnCharacter,
    coordination: TurnCoordination | None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The ``dodge`` operation. Pure: every refusal comes before any
    effect. Its action, or Patient Defense's Bonus Action and Disengage, are
    the economy's (:func:`.economy.costs`)."""
    from afterworlds.pipeline.rpg import martial
    from afterworlds.pipeline.rpg.conditions import cannot_act

    others = [n for n in _OTHER_SELECTIONS if getattr(proposal, n, None) is not None]
    if others or proposal.reaction_to is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"dodge names how it is taken only, not: "
            f"{', '.join(others) or 'reaction_to'}",
        )
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the character's binding was not resolved"
        )
    certificate = certify(Operation.DODGE, index)
    if not typed(index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{DODGE}: what ends its benefits (Incapacitated, Speed 0) and its "
            "'if you can see the attacker' are not typed under this binding; "
            "nothing was written",
        )
    blocked = cannot_act(character)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"the dodger cannot act ({blocked})"
        )
    if lost(character):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a creature whose Speed is 0 gains nothing from the Dodge action",
        )
    state = character.stored.state
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the dodger records no active effects")
    me = reference(character)
    effects: list[SheetEffect] = []
    provenance: dict[str, Any] = {
        "operation": Operation.DODGE.value,
        "certificate": certificate.as_json(),
        "by": proposal.dodge_by or "action",
    }
    if proposal.dodge_by == _PATIENT_DEFENSE:
        package = martial.focus_package(index, state, _PATIENT_DEFENSE)
        if package is None or DODGE not in package.takes:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "Patient Defense for Focus is not typed and gained under this "
                "binding; nothing was written",
            )
        effects.append(martial.spend_focus(character, package.focus, package.cost))
        provenance |= {"focus_spent": package.cost, "takes": list(package.takes)}
    # Taken again, the earlier Dodge is replaced, not stacked.
    effects += [_end(character, e.instance_id) for e in standing(character)]
    active = coordination.active if coordination is not None else None
    effect = ActiveEffect(
        instance_id=new_id(),
        source=GrantSource(record_key=DODGE, component_key=_BENEFITS),
        concentration=False,
        caster=me,
        targets=(me,),
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(
                boundary="start",
                of=me,
                created_in_turn=(
                    active.instance
                    if active is not None and active.subject == me
                    else None
                ),
            ),
        ),
    )
    effects.append(
        SheetEffect(
            target="dodge",
            operation="apply_effect",
            value_json=effect.model_dump_json(),
            subject_kind="character",
            subject_id=character.subject_id,
        )
    )
    provenance["instance_id"] = effect.instance_id
    return tuple(effects), json.dumps(provenance, sort_keys=True)
