"""Uncanny Metabolism — CRD Issue 15d (#231 M2), recovery lane.

``classes.md``:5097: *"When you roll Initiative, you can regain all expended
Focus Points. When you do so, roll your Martial Arts die, and regain a
number of Hit Points equal to your Monk level plus the number rolled. Once
you use this feature, you can't use it again until you finish a Long Rest."*

Read from the holder's binding: the C27 ``feature_use_restoration`` (Focus,
on rolling Initiative, not again until the typed rest) beside the C28
(schema 40) :class:`HealingFact` with ``die_from`` and ``plus_class_level``.
On a binding that types the healing not (C27, or the fact removed) nothing
is offered and nothing changes, as before.

**Who chooses.** Offered only where it gains something (Focus expended or
Hit Points below the effective maximum) and its use is unspent. A shown roll
asks the character's decider: the Sojourner for the hero, the GameMaster for
a classed companion (:class:`.steps.SequenceDice` routes it). A hidden roll
never asks the Sojourner (Persistent Rage's approach, Owner decision of 12
December 2026): the standing preference set at gain
(``uncanny_metabolism_hidden_initiative``) uses it, and absent (every
earlier sheet) saves it for later. A companion's is the GameMaster's, hidden
or not; no preference is set on a companion.

**A running rest.** Rolling Initiative stops it, and what that interruption
earns (a Short Rest regains all Focus) is settled after the roll. As
Persistent Rage's regain, the use then waits on that settlement
(``RestEpisode.metabolism_waits``, :func:`waits`) and is offered there only
if a benefit remains once the earned credit is applied (:func:`settlement`):
never spent on Focus the rest gives back, never regained twice. Until then
the character's own later actions wait too (``adapter._settle_first``).

**What a use spends.** Its own counter (``COUNTER``, maximum 1), reset by
the typed rest (:func:`rest_reset`); written absolute with the Focus counter
at 0 and the Hit Points, so a replay changes nothing.
"""

from __future__ import annotations

from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    FeatureUseRestorationFact,
    FeatureUsesFact,
    HealingFact,
    RestKind,
    UseRestorationEvent,
)
from afterworlds.models.dnd5e_state import GrantSource, UsageCounter
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = [
    "COUNTER",
    "KEEP",
    "TAKE",
    "UNCANNY_METABOLISM",
    "USE",
    "on_initiative",
    "preflight",
    "rest_reset",
    "settlement",
    "typed",
    "waits",
]

UNCANNY_METABOLISM = "classes.monk.uncanny_metabolism"
_COMPONENT = "uncanny_metabolism"
COUNTER = f"{UNCANNY_METABOLISM}/{_COMPONENT}"
TAKE, KEEP = "uncanny_metabolism", "keep_uncanny_metabolism"
#: ``Dnd5eCharacterState.uncanny_metabolism_hidden_initiative``: use it.
USE: Literal["use"] = "use"
_MONK = "classes.monk"


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _terms(index: AuthorityIndex) -> tuple[Any, Any, dict[str, str]] | None:
    """The typed restoration and healing, or ``None`` where the binding
    types them not together (C27: nothing offered)."""
    from afterworlds.pipeline.rpg.defense import facts_of

    restoration = [
        f
        for f in facts_of(index, UNCANNY_METABOLISM, _COMPONENT)
        if isinstance(f, FeatureUseRestorationFact)
    ]
    healing = [
        h
        for h in facts_of(index, UNCANNY_METABOLISM, _COMPONENT)
        if isinstance(h, HealingFact) and h.die_from is not None
    ]
    if not restoration or not healing:
        return None
    rule, heal = restoration[0], healing[0]
    if (
        len(restoration) != 1
        or len(healing) != 1
        or rule.on is not UseRestorationEvent.ROLLING_INITIATIVE
        or getattr(heal, "plus_class_level", None) != _MONK
        or heal.dice is not None
        or heal.flat_amount
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{UNCANNY_METABOLISM}'s typed regain and healing are not the ones "
            "this runtime executes",
        )
    return (
        rule,
        heal,
        {f"feature:{UNCANNY_METABOLISM}": certify_template(index, UNCANNY_METABOLISM)},
    )


def _blank() -> UsageCounter:
    return UsageCounter(
        counter_id=COUNTER,
        source=GrantSource(record_key=UNCANNY_METABOLISM, component_key=_COMPONENT),
        maximum=1,
        expended=0,
    )


def _limit(character: TurnCharacter) -> UsageCounter:
    """Its own counter, or a blank one before its first use. One stored in
    another shape refuses."""
    found = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.counter_id == COUNTER
    ]
    if not found:
        return _blank()
    if found[0].model_copy(update={"expended": 0}) != _blank():
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored counter {COUNTER!r} is not one this runtime records",
        )
    return found[0]


def _focus(character: TurnCharacter, rule: Any) -> UsageCounter:
    from afterworlds.pipeline.rpg.defense import facts_of
    from afterworlds.pipeline.rpg.recovery import _counter

    index = character.index
    assert index is not None  # noqa: S101
    ref = rule.uses_of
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
    if counter is None or counter.maximum is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records no Focus Points"
        )
    return counter


def _due(
    character: TurnCharacter,
) -> tuple[Any, Any, dict[str, str], int, UsageCounter, UsageCounter] | None:
    """What a use would act on now, or ``None``: not gained, not typed,
    spent since its rest, or nothing to gain."""
    from afterworlds.pipeline.rpg.martial import class_level
    from afterworlds.pipeline.rpg.recovery import effective_maximum

    index = character.index
    state = character.stored.state
    if index is None:
        return None
    level = class_level(index, state, UNCANNY_METABOLISM)
    if level is None:
        return None
    terms = _terms(index)
    if terms is None:
        return None
    rule, heal, authorities = terms
    limit, focus = _limit(character), _focus(character, rule)
    hp, death = state.hit_points, state.death_state
    if limit.expended >= 1 or hp is None or (death is not None and death.dead):
        return None
    if focus.expended == 0 and hp.current >= effective_maximum(hp):
        return None  # nothing to regain: not offered, not spent
    return rule, heal, authorities, level, limit, focus


def preflight(character: TurnCharacter) -> None:
    """Before the Initiative dice: its typed terms and counters, read where
    it could be offered (a refusal names what is missing)."""
    _due(character)


def typed(index: AuthorityIndex) -> bool:
    """Whether *index* types its regain and healing as this runtime executes
    them (a typed shape it does not execute refuses)."""
    return _terms(index) is not None


def _prefers(character: TurnCharacter) -> bool:
    """The hero's standing hidden-Initiative preference, set at gain;
    absent (every earlier sheet) saves it for later."""
    state = character.stored.state
    return getattr(state, "uncanny_metabolism_hidden_initiative", None) == USE


def waits(character: TurnCharacter, hidden: bool) -> Literal["ask", "use"] | None:
    """How a use due as *character* rolls Initiative waits on the running
    rest that roll stops, settled after what that interruption earns: ``ask``
    for a shown roll or a companion's (the GameMaster's), ``use`` for a
    hidden hero roll whose preference uses it. ``None``: nothing due, no
    running rest, or a hidden roll whose (absent) preference saves it."""
    if _due(character) is None:
        return None
    anchors = character.stored.state.rest_anchors
    episode = anchors.episode if anchors is not None else None
    if episode is None or episode.status != "running":
        return None
    if not hidden or character.zero_hit_point_treatment is not None:
        return "ask"
    return USE if _prefers(character) else None


def _set(character: TurnCharacter, counter: UsageCounter, expended: int) -> SheetEffect:
    from afterworlds.pipeline.rpg.recovery import _effect

    return _effect(
        character,
        "usage_counter",
        counter.model_copy(update={"expended": expended}).model_dump(mode="json"),
    )


def on_initiative(
    character: TurnCharacter, dice: object, hidden: bool
) -> tuple[tuple[SheetEffect, ...], dict[str, object] | None]:
    """As *character* rolls Initiative: the effects and the record of
    Uncanny Metabolism, or ``((), None)`` where it is not offered at all.
    Over a running rest it waits on that rest's settlement
    (:func:`waits`, :func:`settlement`); a hidden hero roll never asks: the
    standing preference uses it, and absent saves it for later."""
    due = _due(character)
    if due is None:
        return (), None
    record = _record(due)
    if waits(character, hidden) is not None:
        record["result"] = "after_rest_settlement"
        return (), record
    if hidden and character.zero_hit_point_treatment is None:
        if _prefers(character):
            record["chosen_by"] = "standing_preference"
            return _use(character, due, dice, record)
        record |= {"result": "saved_for_later", "chosen_by": "standing_preference"}
        return (), record
    return _offer(
        character,
        due,
        dice,
        record,
        f"You roll Initiative with {due[5].expended} Focus Point(s) expended.",
    )


def settlement(
    character: TurnCharacter, dice: object, how: Literal["ask", "use"]
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """The use that waited on a rest's interruption, settled with it:
    *character* already holds what that interruption earned (its counters
    and Hit Points), so it is offered only if a benefit remains, and never
    regains what the rest gave back. *how* is as of the roll."""
    due = _due(character)
    if due is None:
        out: dict[str, object] = {
            "feature": UNCANNY_METABOLISM,
            "result": "nothing_to_regain",
        }
        if how == USE:
            out["chosen_by"] = "standing_preference"
        return (), out
    record = _record(due)
    if how == USE:
        record["chosen_by"] = "standing_preference"
        return _use(character, due, dice, record)
    return _offer(
        character,
        due,
        dice,
        record,
        "Your rest was interrupted when you rolled Initiative; after what it "
        f"earned, {due[5].expended} Focus Point(s) are still expended.",
    )


_Due = tuple[Any, Any, dict[str, str], int, UsageCounter, UsageCounter]


def _record(due: _Due) -> dict[str, object]:
    return {
        "feature": UNCANNY_METABOLISM,
        "focus_expended_before": due[5].expended,
        "authorities": due[2],
    }


def _offer(
    character: TurnCharacter,
    due: _Due,
    dice: object,
    record: dict[str, object],
    situation: str,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide

    rule = due[0]
    companion = character.zero_hit_point_treatment is not None
    rest = str(rule.not_again_until_finishing.value).replace("_", " ").title()
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(character.subject_id)),
            prompt=(
                f"{situation} Use Uncanny Metabolism: regain all of them and "
                "roll your Martial Arts die to regain Hit Points? You can't use "
                f"it again until you finish a {rest}."
            ),
            options=(
                DecisionOption(TAKE, "Use Uncanny Metabolism", ()),
                DecisionOption(KEEP, "Not now; keep it", ()),
            ),
            source_refs=(COUNTER,),
        ),
    )
    record["chooser"] = "gamemaster" if companion else "player"
    if chosen != TAKE:
        record["result"] = "not_asked" if chosen is None else "declined"
        return (), record
    return _use(character, due, dice, record)


def _use(
    character: TurnCharacter, due: _Due, dice: object, record: dict[str, object]
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    from afterworlds.pipeline.rpg.hit_defense import _redirect_die
    from afterworlds.pipeline.rpg.recovery import _roll, heal

    _, healing, _, level, limit, focus = due
    die = _redirect_die(character, healing.die_from, level)
    faces = _roll(dice, character, 1, die, "Uncanny Metabolism", COUNTER)
    healed = heal(character, sum(faces) + level, by=COUNTER)
    record |= {
        "result": "used",
        "die": die,
        "rolled": list(faces),
        "monk_level": level,
        "healing": healed.record,
        "focus_expended_after": 0,
    }
    return (_set(character, focus, 0), _set(character, limit, 1), *healed.effects), (
        record
    )


def rest_reset(
    index: AuthorityIndex, counter: UsageCounter, kind: RestKind
) -> tuple[UsageCounter | None, dict[str, str]] | None:
    """What finishing *kind* does to its counter: reset on the typed rest.
    ``None`` for any other counter; a refusal when the feature is untyped."""
    if counter.counter_id != COUNTER:
        return None
    terms = _terms(index)
    if terms is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the character has used {UNCANNY_METABOLISM}, which this binding "
            "does not type",
        )
    rule, _, authorities = terms
    resets = kind is rule.not_again_until_finishing
    return (counter.model_copy(update={"expended": 0}) if resets else None), authorities
