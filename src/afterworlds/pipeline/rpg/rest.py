"""Finishing a Short or Long Rest — CRD Issue 15d (#231).

The GameMaster attests that the acting character finished a rest
(``rest``, with ``attestation``): the rest's own identity, consumed once
(:class:`~afterworlds.models.dnd5e_state.RestAnchors`), on the OD-15c-2
attestation pattern. Time and interruption are the GameMaster's, as for any
elapsed time; code holds the benefits. ``rules-glossary.md``:1027-1047 (Long
Rest) and :1277-1291 (Short Rest).

What a finished rest does here, in one mutation:

* a standing Rage ends first: a rest outlasts its longest duration, and a
  Long Rest's sleep is Unconscious (:mod:`.rage`);
* every expended feature use whose typed ``feature_uses`` regain names this
  rest is given back (Rage: one on a Short Rest, all on a Long Rest);
* a Long Rest restores all lost Hit Points (``glossary.long_rest/benefits``'
  typed ``healing``), once the typed 16 hours since the last one's end have
  passed by the GameMaster's attestation (``glossary.long_rest/frequency``).

Every other benefit is still prose under the bound release. Where it would
change this character it is refused by name before anything is written,
never skipped: spending Hit Point Dice on a Short Rest (the player's choice
is asked; declining is executed), a Long Rest's spent Hit Point Dice, a
reduced Hit Point maximum or ability score, Exhaustion, temporary Hit
Points, spell slots, a use whose recovery is not typed, and a rest at 0 Hit
Points (the 1-Hit-Point start is prose). A rest is not finished while an
encounter is tracked (:mod:`.economy`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    _CALENDAR_SECONDS,
    ConditionKind,
    FeatureUsesFact,
    HealingFact,
    RestKind,
    RetryRestrictionFact,
)
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    RestAnchors,
    UsageCounter,
)
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import rage
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = ["PreparedRest", "prepare", "resolve"]

_KINDS: dict[str, RestKind] = {
    "short": RestKind.SHORT_REST,
    "long": RestKind.LONG_REST,
}
#: The selections a ``rest`` never names (``hit_point_dice`` is checked by
#: rest kind).
_OTHER_SELECTIONS = (
    *(n for n in rage._OTHER_SELECTIONS if n not in ("rest", "hit_point_dice")),
    "rage",
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _untyped(detail: str) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{detail}, and that rest benefit is prose under this binding; nothing "
        "was written",
    )


@dataclass(frozen=True)
class PreparedRest:
    kind: RestKind
    character: TurnCharacter
    certificate: Certificate
    marker: str
    #: The counters given back, as they will be written.
    regained: tuple[tuple[UsageCounter, UsageCounter], ...]
    authorities: dict[str, str]
    #: ``long``: Hit Points before; ``None`` when none are restored.
    hit_points_before: int | None = None


def _uses_of(
    index: AuthorityIndex, counter: UsageCounter
) -> tuple[FeatureUsesFact, str] | None:
    """The typed ``feature_uses`` counting *counter*, with the feature record
    it is on: a feature its class grants, counted from that class's column of
    the counter's key."""
    owner = counter.source.record_key
    found = [
        (f, entry.entitlement_key)
        for entry in index.progression(owner)
        for f in facts_of(index, entry.entitlement_key)
        if isinstance(f, FeatureUsesFact)
        and f.count_from.record_key == owner
        and f.entitlement_key == counter.entitlement_key
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"two typed uses count {owner}'s {counter.entitlement_key!r}",
        )
    return found[0] if found else None


def _regained(
    index: AuthorityIndex, state: Dnd5eCharacterState, kind: RestKind
) -> tuple[tuple[tuple[UsageCounter, UsageCounter], ...], dict[str, str]]:
    """Each expended counter as this rest leaves it, or a refusal naming the
    first whose recovery is not typed."""
    out = []
    authorities: dict[str, str] = {}
    for counter in state.usage_counters or ():
        if counter.expended == 0:
            continue
        found = None if counter.item_id is not None else _uses_of(index, counter)
        if found is None:
            raise _untyped(f"the character has expended uses of {counter.counter_id}")
        uses, feature = found
        regain = [r for r in uses.regain if r.on is kind]
        # The regain rests on the class (the count) and the feature (the fact).
        for record in (counter.source.record_key, feature):
            authorities[f"source:{record}"] = certify_template(index, record)
        if not regain:
            continue  # this rest gives none back (the source says when)
        back = counter.expended if regain[0].all_uses else regain[0].uses or 0
        after = counter.model_copy(update={"expended": max(0, counter.expended - back)})
        out.append((counter, after))
    return tuple(out), authorities


def _one[F](index: AuthorityIndex, record: str, component: str, family: type[F]) -> F:
    found = [f for f in facts_of(index, record, component) if isinstance(f, family)]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{record}/{component} types no single {family.__name__}",
        )
    return found[0]


def _long_rest_benefits(
    index: AuthorityIndex, state: Dnd5eCharacterState, since_last: int | None
) -> None:
    """Refuse a Long Rest whose untyped benefits would change this
    character, or that the typed 16 hours do not allow."""
    gap = _one(index, "glossary.long_rest", "frequency", RetryRestrictionFact)
    seconds = _CALENDAR_SECONDS.get(gap.unit)
    if seconds is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the Long Rest interval has no length"
        )
    anchors = state.rest_anchors
    if anchors is not None and anchors.last_long_rest_marker is not None:
        if since_last is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "attest the game time from the end of the character's last Long "
                f"Rest ({anchors.last_long_rest_marker}) to this one's start "
                "(attestation.elapsed_seconds)",
            )
        if since_last < gap.amount * seconds:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"a Long Rest starts at least {gap.amount} {gap.unit.value}s after "
                f"the last one ended; {since_last} seconds are attested",
            )
    elif since_last is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the character records no earlier Long Rest to time this one from",
        )
    hp = state.hit_points
    assert hp is not None  # noqa: S101 — prepare checked
    if hp.maximum_reduction:
        raise _untyped("the character's Hit Point maximum is reduced")
    if hp.temporary:
        raise _untyped("the character has temporary Hit Points")
    if any(p.expended for p in state.hit_point_dice or ()):
        raise _untyped("the character has spent Hit Point Dice")
    if any(a.amount < 0 for a in state.ability_adjustments or ()):
        raise _untyped("an ability score of the character is reduced")


def prepare(proposal: RollProposal, character: TurnCharacter) -> PreparedRest:
    """Validate a finished rest before any effect, or refuse (typed)."""
    if proposal.rest is None or proposal.attestation is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rest names short or long and the rest's attestation",
        )
    attestation = proposal.attestation
    kind = _KINDS[proposal.rest]
    if (
        proposal.sunlight
        or any(getattr(proposal, n) is not None for n in _OTHER_SELECTIONS)
        or attestation.elapsed_hours is not None
        or (kind is RestKind.SHORT_REST and attestation.elapsed_seconds is not None)
        or (kind is RestKind.LONG_REST and proposal.hit_point_dice is not None)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rest names only the rest, its attestation (with, for a Long Rest, "
            "the time since the last one ended) and, for a Short Rest, the "
            "player's Hit Point Dice decision",
        )
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(Operation.REST, index)
    state = character.stored.state
    hp, death = state.hit_points, state.death_state
    if hp is None or death is None or state.conditions is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the character records no hit points, death state or conditions",
        )
    if death.dead:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character is dead")
    if hp.current < 1:
        # ``glossary.*_rest/starting`` (at least 1 Hit Point) is prose on C18:
        # refused as untyped, not executed as a rule.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the character has 0 Hit Points, and whether a rest starts there is "
            "prose under this binding; nothing was written",
        )
    anchors = state.rest_anchors or RestAnchors()
    last = (
        anchors.last_short_rest_marker
        if kind is RestKind.SHORT_REST
        else anchors.last_long_rest_marker
    )
    if attestation.instance_id == last:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"rest {last!r} is already finished; a new rest names a new instance",
        )
    held = {c.condition for c in state.conditions}
    if ConditionKind.UNCONSCIOUS in held:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the character is Unconscious: its own recovery ends that first",
        )
    if kind is RestKind.LONG_REST and ConditionKind.EXHAUSTION in held:
        raise _untyped("the character has Exhaustion")
    standing = rage.active(character)
    others = [
        e for e in state.active_effects or () if standing is None or e != standing
    ]
    if others:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {others[0].source.record_key} is not executed across "
            "a rest",
        )
    if any(s.expended for p in state.spell_slot_pools or () for s in p.levels):
        raise _untyped("the character has expended spell slots")
    if kind is RestKind.SHORT_REST:
        if proposal.hit_point_dice is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "ask the player whether the character spends Hit Point Dice on "
                "this Short Rest (hit_point_dice: spend or decline)",
            )
        if proposal.hit_point_dice == "spend":
            raise _untyped("the player spends Hit Point Dice")
    hit_points_before = None
    if kind is RestKind.LONG_REST:
        _long_rest_benefits(index, state, attestation.elapsed_seconds)
        healing = _one(index, "glossary.long_rest", "benefits", HealingFact)
        if not healing.restores_all_hit_points:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                "the Long Rest's typed healing is not the full restoration",
            )
        hit_points_before = hp.current
    regained, authorities = _regained(index, state, kind)
    if standing is not None:
        authorities |= rage.terms(index).authorities
    return PreparedRest(
        kind,
        character,
        certificate,
        attestation.instance_id,
        regained,
        authorities,
        hit_points_before,
    )


def _effect(
    character: TurnCharacter,
    target: str,
    value_json: str,
    operation: Literal["set", "end_effect"] = "set",
) -> SheetEffect:
    return SheetEffect(
        target=target,
        operation=operation,
        value_json=value_json,
        subject_kind="character",
        subject_id=character.subject_id,
    )


def resolve(prepared: PreparedRest) -> tuple[tuple[SheetEffect, ...], str]:
    """The finished rest's effects, in order (the Rage's end before any use
    is given back), and its provenance."""
    character = prepared.character
    state = character.stored.state
    effects: list[SheetEffect] = []
    provenance: dict[str, object] = {
        "operation": Operation.REST.value,
        "rest": prepared.kind.value,
        "rest_instance": prepared.marker,
        "certificate": prepared.certificate.as_json(),
        "authorities": prepared.authorities,
    }
    standing = rage.active(character)
    if standing is not None:
        effects.append(
            _effect(
                character,
                "rage",
                json.dumps({"instance_id": standing.instance_id}),
                "end_effect",
            )
        )
        provenance["rage_ended"] = standing.instance_id
    for _, after in prepared.regained:
        effects.append(_effect(character, "usage_counter", after.model_dump_json()))
    provenance["uses"] = [
        {
            "counter": before.counter_id,
            "expended_before": before.expended,
            "expended_after": after.expended,
        }
        for before, after in prepared.regained
    ]
    if prepared.hit_points_before is not None:
        assert state.hit_points is not None  # noqa: S101 — prepare checked
        effects.append(
            _effect(character, "current_hp", json.dumps(state.hit_points.maximum))
        )
        provenance["hit_points"] = {
            "before": prepared.hit_points_before,
            "after": state.hit_points.maximum,
        }
    anchors = state.rest_anchors or RestAnchors()
    field = (
        "last_short_rest_marker"
        if prepared.kind is RestKind.SHORT_REST
        else "last_long_rest_marker"
    )
    effects.append(
        _effect(
            character,
            "rest_anchors",
            anchors.model_copy(update={field: prepared.marker}).model_dump_json(),
        )
    )
    return tuple(effects), json.dumps(provenance, sort_keys=True)
