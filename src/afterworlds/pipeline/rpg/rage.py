"""Rage and Primal Knowledge in an ordinary turn — CRD Issue 15d (#231).

``classes.md``:234-256 (Rage) and :280-284 (Primal Knowledge). What runs here:

* entering Rage (``rage`` with ``enter``): the character's own Bonus Action
  on its own turn, the typed uses spent from its Rages counter, and a
  standing :class:`~afterworlds.models.dnd5e_state.ActiveEffect` lasting
  until the end of its next turn (a turn-bounded end, which the turn edges
  already expire: :func:`~.mastery.expiring`), with no game time elapsed;
* extending it with a Bonus Action (``extend``) on that next turn, on the
  player's explicit direction only: it then lasts until the end of the
  following turn. The attack and forced-save means are not executed;
* the GameMaster's attestation (``elapsed``) of the total game time since
  this Rage was entered (Owner ruling A of #231, on the OD-15c-2 pattern):
  persisted on the instance, never moving back, a repeat adding nothing; at
  the typed longest duration code ends the Rage;
* while it stands, the character's Strength checks have its typed Advantage,
  and with Primal Knowledge a check using one of the option's skills may be
  made as a Strength check: the player chooses (:mod:`.checks`).

Two clocks, neither derived from the other. Turns (contract G1): outside
initiative the GameMaster begins and ends the character's turns, so a Rage
lapses unless the player directs an extension; a chat Turn is never a game
turn. Elapsed time: only the GameMaster's attestation counts toward the cap;
no round or turn is converted to seconds (``known_unknowns.md``, a round has
no length this layer may read).

Authority comes through one seam, :func:`terms`, reading the effective view's
typed facts: C17's entry cost and uses, duration, early end, extension,
longest duration and Strength Advantage, and C18's entry restriction
(:class:`EffectEntryRestrictionFact`, schema 30). A binding without C17's
facts refuses, so Rage is never entered on prose. The restriction is read as
typed, never from prose: entry in armor of its category is refused before
any use is spent. A source record without it predates C18, and entry there is
refused on certification; an override cannot reach this reader, since
:func:`.capability.certify_template` refuses a Rage record any override
touched. An equipped item whose armor category the binding does not type (a
prose-bound magic armor) refuses entry and the early-end read alike, never
passing as unarmored. Rage's effect on Concentration is not executed, so a
character its own state records as concentrating is refused entry and
extension. Rest recovery is typed but has no rest operation to execute it.

Everything else Rage changes is refused before any mutation by the readers
that already refuse an unexecuted active effect (:func:`.mastery.other_effects`):
attacks by or against the character (Rage Damage, Damage Resistance), damage
it takes, and spells. So the attack and saving-throw extension means are
unreachable, and enemy determination does not arise yet. The character's own
saving throws are executed (:mod:`.saves`): Strength saves have the typed
Advantage, as Strength checks do; one whose failure imposes a condition
still refuses.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    _CALENDAR_SECONDS,
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    ArmorCategory,
    ArmorClassFormulaFact,
    CheckAbilityOptionFact,
    ComponentReference,
    EarlyEnd,
    EffectEndsEarlyFact,
    EffectEntryRestrictionFact,
    EffectExtensionFact,
    EffectExtensionMeans,
    EffectLastsFact,
    EffectMaximumDurationFact,
    FeatureUsesFact,
    RecordKind,
    RecurrenceBoundary,
    RollActor,
    RollContext,
    ShieldBonusFact,
    Skill,
    TurnBoundary,
    TurnOwner,
    TurnWhich,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    Dnd5eCharacterState,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnSubject

__all__ = [
    "PRIMAL_KNOWLEDGE",
    "RAGE",
    "CheckRage",
    "PreparedRage",
    "Terms",
    "active",
    "for_check",
    "prepare",
    "resolve",
    "strength_option",
    "terms",
]

RAGE = "classes.barbarian.rage"
PRIMAL_KNOWLEDGE = "classes.barbarian.primal_knowledge"
_ENTRY = (RAGE, "rage")
_ADVANTAGE = (RAGE, "strength_advantage")
_DURATION = (RAGE, "duration")
_OPTION = (PRIMAL_KNOWLEDGE, "primal_knowledge")
#: The selections a ``rage`` names besides its mode: none, but for
#: ``elapsed`` its ``attestation``.
_OTHER_SELECTIONS = (
    "check_identity",
    "ability",
    "skill",
    "difficulty",
    "tool_activity",
    "tool_variant",
    "weapon_attack",
    "subject",
    "creature_attack",
    "creature_save_effect",
    "species",
    "contest",
    "encounter",
    "reaction_to",
    "creature_move",
    "ready",
    "rest",
    "hit_point_dice",
)

#: The turn edge Rage's duration and each extension last to.
_NEXT_TURN_END = TurnBoundary(
    until=RecurrenceBoundary.END_OF_TURN, turn=TurnWhich.NEXT, turn_of=TurnOwner.SUBJECT
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class Terms:
    """What Rage is under one binding: its typed C17 facts, with the digest
    of the feature record they rest on."""

    entry_cost: ActionCost
    advantage: tuple[AdvantageFact, ...]
    uses: FeatureUsesFact
    ends_early: tuple[EarlyEnd, ...]
    extension: EffectExtensionFact
    #: The longest duration, in seconds of attested game time.
    cap_seconds: int
    authorities: dict[str, str] = field(default_factory=dict)
    #: The armor category entry is refused in (C18), or ``None`` when the
    #: binding types no entry restriction.
    entry_refused_in: ArmorCategory | None = None


def _facts(index: AuthorityIndex, record: str, component: str) -> list[object]:
    found = index.component(record, component)
    if found is None:
        return []
    if found.applies_when is not None or any(
        f.qualifier is not None for f in found.facts
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} states a condition this runtime does not read",
        )
    return [f.fact for f in found.facts]


def _one[F](facts: list[object], family: type[F]) -> F | None:
    found = [f for f in facts if isinstance(f, family)]
    return found[0] if len(found) == 1 else None


def terms(index: AuthorityIndex) -> Terms:
    """Rage's terms under *index* (C17 revision 2), or a typed refusal: C16
    types none of them, and revision 1 not its uses, early end, extension or
    longest duration."""
    entry, duration = _facts(index, *_ENTRY), _facts(index, *_DURATION)
    cost = _one(entry, ActionEconomyFact)
    uses = _one(entry, FeatureUsesFact)
    lasts = _one(duration, EffectLastsFact)
    early = _one(duration, EffectEndsEarlyFact)
    extension = _one(duration, EffectExtensionFact)
    cap = _one(duration, EffectMaximumDurationFact)
    advantage = tuple(
        f for f in _facts(index, *_ADVANTAGE) if isinstance(f, AdvantageFact)
    )
    if (
        cost is None
        or uses is None
        or lasts is None
        or early is None
        or extension is None
        or cap is None
        or not advantage
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s entry cost, uses, duration, early end, extension, "
            "longest duration and Strength Advantage are not all typed under "
            "this binding",
        )
    if (
        lasts.duration != _NEXT_TURN_END
        or (extension.on_turn, extension.turn_of, extension.lasts)
        != (TurnWhich.NEXT, TurnOwner.SUBJECT, _NEXT_TURN_END)
        or EffectExtensionMeans.BONUS_ACTION not in extension.by_one_of
        or uses.expended_per_use < 1
        or cap.span.or_until is not None
        or any(
            f.state is not AdvantageState.ADVANTAGE
            or f.roll.actor is not RollActor.SUBJECT
            or f.roll.ability is not AbilityScore.STRENGTH
            or f.use_limit is not None
            for f in advantage
        )
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE}'s typed duration, extension, uses, cap or Advantage is not "
            "the one this runtime executes",
        )
    seconds = _CALENDAR_SECONDS.get(cap.span.unit)
    if seconds is None:
        # A round or turn has no length this layer may read.
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s longest duration is stated in {cap.span.unit.value}s, "
            "which have no stated length",
        )
    restrictions = [f for f in entry if isinstance(f, EffectEntryRestrictionFact)]
    if len(restrictions) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE} states two entry restrictions",
        )
    return Terms(
        entry_cost=cost.cost,
        advantage=advantage,
        uses=uses,
        ends_early=early.when,
        extension=extension,
        cap_seconds=cap.span.amount * seconds,
        authorities={f"feature:{RAGE}": certify_template(index, RAGE)},
        entry_refused_in=(
            restrictions[0].refused_while_wearing if restrictions else None
        ),
    )


def _holds(index: AuthorityIndex, state: Dnd5eCharacterState, feature: str) -> bool:
    """Whether a class level of *state* has gained *feature*."""
    return any(
        e.entitlement_key == feature and e.level <= cl.level
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
    )


def active(subject: TurnSubject) -> ActiveEffect | None:
    """*subject*'s standing Rage, if any. A stored Rage not of the shape
    :func:`resolve` records (the subject's own, ending at the end of its own
    turn, nothing else set) is refused: read as standing, it would grant its
    benefits without the turn edge that lapses it."""
    found = [
        e
        for e in subject.stored.state.active_effects or ()
        if (e.source.record_key, e.source.component_key) == _ENTRY
    ]
    if len(found) > 1:
        raise _refuse(RefusalKind.MISSING_STATE, "the subject records two Rages")
    if not found:
        return None
    standing = found[0]
    me = SubjectReference(kind="character", subject_id=subject.subject_id)
    turn = standing.ends.turn if standing.ends is not None else None
    # Kept as stored: created_in_turn is None in the preflight's preview, and
    # elapsed_seconds None reads as 0 attested; either still lapses at the edge.
    expected = ActiveEffect(
        instance_id=standing.instance_id,
        source=GrantSource(record_key=RAGE, component_key="rage"),
        concentration=False,
        caster=me,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(
                boundary="end",
                of=me,
                created_in_turn=None if turn is None else turn.created_in_turn,
            ),
        ),
        elapsed_seconds=standing.elapsed_seconds,
    )
    if standing != expected:
        wrong = [
            name
            for name in ActiveEffect.model_fields
            if getattr(standing, name) != getattr(expected, name)
        ]
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored Rage {standing.instance_id!r} is not one this runtime "
            f"records ({', '.join(wrong)}: it must be the character's own, "
            "ending at the end of its own turn); it is not read as standing. "
            "Correct or remove it in the saved character state",
        )
    return standing


def _ref(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _armor(
    character: TurnCharacter, index: AuthorityIndex, category: str
) -> str | None:
    """The worn armor of *category*, if any. A Shield and equipment outside
    the armor table are not armor; any other equipped item whose category
    the binding does not type (a prose-bound magic armor, an armor record
    without its formula, a record it lacks) refuses, unless armor of
    *category* is proved worn."""
    unproved = None
    for item in character.items:
        key = item.record_key
        if not item.equipped:
            continue
        record = index.record(key)
        facts = [f.fact for c in record.components for f in c.facts] if record else []
        formulas = [f for f in facts if isinstance(f, ArmorClassFormulaFact)]
        if len(formulas) == 1:
            if formulas[0].category.value == category:
                return key
            continue
        if not formulas and (
            any(isinstance(f, ShieldBonusFact) for f in facts)
            or (
                index.kind(key) is RecordKind.EQUIPMENT
                and not index.is_member("equipment.armor", key)
            )
        ):
            continue
        unproved = unproved or key
    if unproved is not None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the character has {unproved} equipped, and whether it is "
            f"{category} armor is not typed under this binding",
        )
    return None


def _concentrating(character: TurnCharacter) -> None:
    """Refuse while the character's own state records it concentrating:
    Rage's effect on Concentration is not executed. Another caster's
    concentration effect on it, or a spell it merely receives, is not its
    own; one recording no caster is not proved another's."""
    me = _ref(character)
    for e in character.stored.state.active_effects or ():
        if e.concentration and e.caster in (me, None):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the character's state records Concentration on "
                f"{e.source.record_key}, and Rage's effect on Concentration "
                "is not executed",
            )


def _still_standing(
    character: TurnCharacter,
    index: AuthorityIndex,
    found: Terms,
    standing: ActiveEffect,
) -> None:
    """Refuse when the standing Rage has ended by its typed early end or
    longest duration but no operation recorded that end: nothing may read it
    as active."""
    held = {c.condition for c in effective(character, index)}
    ended = None
    for event in found.ends_early:
        armor = (
            None
            if event.dons_armor is None
            else _armor(character, index, event.dons_armor.value)
        )
        if armor is not None:
            ended = f"{armor} is worn"
        elif event.has_condition is not None and event.has_condition in held:
            ended = f"the character has the {event.has_condition.value} condition"
        if ended is not None:
            break
    if ended is None and (standing.elapsed_seconds or 0) >= found.cap_seconds:
        ended = f"{standing.elapsed_seconds} seconds attested"
    if ended is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character's Rage ended ({ended}), and its end is not recorded",
        )


def _option_fact(index: AuthorityIndex) -> CheckAbilityOptionFact:
    found = [
        f for f in _facts(index, *_OPTION) if isinstance(f, CheckAbilityOptionFact)
    ]
    if len(found) != 1 or found[0].while_active != ComponentReference(
        record_key=RAGE, component_key="rage"
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{PRIMAL_KNOWLEDGE}'s check option while Rage is active is not typed "
            "under this binding",
        )
    return found[0]


def strength_option(
    character: TurnCharacter, skill: Skill | None
) -> AbilityScore | None:
    """The other ability Primal Knowledge lets the character use for a check
    with *skill*: only while its Rage stands, and only for the option's
    skills. ``None`` when it does not apply."""
    index = character.index
    if skill is None or index is None or active(character) is None:
        return None
    if not _holds(index, character.stored.state, PRIMAL_KNOWLEDGE):
        return None
    fact = _option_fact(index)
    return fact.ability if skill in fact.skills else None


@dataclass(frozen=True)
class CheckRage:
    """What Rage and Primal Knowledge do to one of the character's checks:
    the features and effect executed here (so no longer held), and Rage's
    Advantage on it."""

    features: frozenset[str] = frozenset()
    effects: frozenset[str] = frozenset()
    advantage: tuple[str, ...] = ()
    authorities: dict[str, str] = field(default_factory=dict)


def for_check(
    character: TurnCharacter,
    index: AuthorityIndex,
    ability: AbilityScore,
    contexts: frozenset[RollContext],
) -> CheckRage | None:
    """Rage's part in the character's check, or ``None`` while its facts are
    untyped (the check's contributor hold then refuses as before). Not
    raging, Rage and Primal Knowledge change nothing; raging, Strength
    checks have Rage's typed Advantage."""
    state = character.stored.state
    standing = active(character)
    held = {f for f in (RAGE, PRIMAL_KNOWLEDGE) if _holds(index, state, f)}
    if not held and standing is None:
        return CheckRage()
    try:
        found = terms(index)
    except AdjudicationRefusal:
        return None
    advantage = found.advantage
    if RAGE not in held:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records a Rage it never gained"
        )
    authorities = {f"feature:{f}": certify_template(index, f) for f in sorted(held)}
    if standing is None:
        return CheckRage(features=frozenset(held), authorities=authorities)
    _still_standing(character, index, found, standing)
    if PRIMAL_KNOWLEDGE in held:
        _option_fact(index)
    component = index.component(*_ADVANTAGE)
    if component is None or component.handling is ComponentHandling.PROSE_BOUND:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{RAGE}/strength_advantage is untyped"
        )
    applies = any(
        f.roll.context in contexts and f.roll.ability is ability for f in advantage
    )
    return CheckRage(
        features=frozenset(held),
        effects=frozenset({standing.instance_id}),
        advantage=(f"{RAGE}/strength_advantage",) if applies else (),
        authorities=authorities,
    )


# ---------------------------------------------------------------------------
# The ``rage`` operation
# ---------------------------------------------------------------------------


Mode = Literal["enter", "extend", "elapsed"]


@dataclass(frozen=True)
class PreparedRage:
    mode: Mode
    character: TurnCharacter
    terms: Terms
    certificate: Certificate
    #: ``extend``, ``elapsed``: the Rage it extends or times.
    standing: ActiveEffect | None = None
    #: ``enter``: the Rages counter it spends from.
    counter: UsageCounter | None = None
    #: ``elapsed``: the attested total seconds since the Rage was entered.
    elapsed: int | None = None


def _counter(state: Dnd5eCharacterState, spends: str) -> UsageCounter:
    found = [
        c
        for c in state.usage_counters or ()
        if c.entitlement_key == spends and c.item_id is None
    ]
    if len(found) != 1 or found[0].maximum is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character records no single counter of its {spends!r} uses",
        )
    return found[0]


def prepare(proposal: RollProposal, character: TurnCharacter) -> PreparedRage:
    """Validate a ``rage`` before any effect, or refuse (typed). Whose turn
    it is and the Bonus Action it spends are the economy's
    (:mod:`.economy`)."""
    mode = proposal.rage
    if mode is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "rage names enter, extend or elapsed"
        )
    if (
        proposal.sunlight
        or any(getattr(proposal, name) is not None for name in _OTHER_SELECTIONS)
        or (mode == "elapsed") != (proposal.attestation is not None)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rage names only whether the acting character enters or extends "
            "it, or, for elapsed, the attestation of its time",
        )
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(Operation.RAGE, index)
    state = character.stored.state
    if not _holds(index, state, RAGE):
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character has no Rage")
    found = terms(index)
    if found.entry_cost is not ActionCost.BONUS_ACTION:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Rage's typed entry cost is not the Bonus Action this runtime spends",
        )
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
    standing = active(character)
    if mode == "elapsed":
        return _timed(proposal, character, found, certificate, standing)
    blocked = cannot_act(character, ActionCost.BONUS_ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take a Bonus Action ({blocked})",
        )
    if mode == "enter":
        if standing is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character's Rage is already active; it is extended on its "
                "next turn",
            )
        refused_in = found.entry_refused_in
        if refused_in is None:
            # A source record (overrides were refused in terms) that predates
            # C18: classes.md:236's armor clause is untyped, so no entry.
            raise _refuse(
                RefusalKind.INCOMPATIBLE_CERTIFICATION,
                f"{RAGE}/rage types no entry restriction under this binding "
                "(C18, schema 30): entry is not certified on it",
            )
        armor = _armor(character, index, refused_in.value)
        if armor is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character wears {armor}, and {RAGE}/rage is not entered "
                f"in {refused_in.value} armor",
            )
        _concentrating(character)
        counter = _counter(state, found.uses.entitlement_key)
        assert counter.maximum is not None  # noqa: S101 — _counter checked
        if counter.expended + found.uses.expended_per_use > counter.maximum:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character has no Rage left ({counter.expended} of "
                f"{counter.maximum} expended)",
            )
        return PreparedRage(mode, character, found, certificate, counter=counter)
    if standing is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no Rage to extend"
        )
    _still_standing(character, index, found, standing)
    _concentrating(character)
    return PreparedRage(mode, character, found, certificate, standing=standing)


def _timed(
    proposal: RollProposal,
    character: TurnCharacter,
    found: Terms,
    certificate: Certificate,
    standing: ActiveEffect | None,
) -> PreparedRage:
    """Validate the GameMaster's attestation of a standing Rage's total
    elapsed time: its own instance, never less than what is recorded."""
    attestation = proposal.attestation
    assert attestation is not None  # noqa: S101 — prepare checked
    if attestation.elapsed_seconds is None or attestation.elapsed_hours is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a Rage's elapsed time is attested in total seconds since it was "
            "entered",
        )
    if standing is None or standing.instance_id != attestation.instance_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.instance_id!r} is not the character's standing Rage",
        )
    assert character.index is not None  # noqa: S101 — prepare checked
    _still_standing(character, character.index, found, standing)
    recorded = standing.elapsed_seconds or 0
    if attestation.elapsed_seconds < recorded:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.elapsed_seconds} seconds contradicts the {recorded} "
            "already attested for this Rage: its time only moves forward",
        )
    return PreparedRage(
        "elapsed",
        character,
        found,
        certificate,
        standing=standing,
        elapsed=attestation.elapsed_seconds,
    )


def _effect(
    holder: TurnCharacter,
    operation: Literal["apply_effect", "end_effect"],
    value_json: str,
) -> SheetEffect:
    return SheetEffect(
        target="rage",
        operation=operation,
        value_json=value_json,
        subject_kind="character",
        subject_id=holder.subject_id,
    )


def _end(holder: TurnCharacter, standing: ActiveEffect) -> SheetEffect:
    return _effect(
        holder, "end_effect", json.dumps({"instance_id": standing.instance_id})
    )


def _elapsed(
    prepared: PreparedRage,
    standing: ActiveEffect,
    total: int,
    provenance: dict[str, object],
) -> tuple[tuple[SheetEffect, ...], str]:
    """The attested total recorded on the Rage, or its end at the longest
    duration. The same total again changes nothing."""
    character, cap = prepared.character, prepared.terms.cap_seconds
    recorded = standing.elapsed_seconds or 0
    effects: tuple[SheetEffect, ...] = ()
    if total >= cap:
        result = "ended"
        effects = (_end(character, standing),)
    elif total == recorded:
        result = "unchanged"
    else:
        result = "recorded"
        timed = standing.model_copy(update={"elapsed_seconds": total})
        effects = (
            _end(character, standing),
            _effect(character, "apply_effect", timed.model_dump_json()),
        )
    provenance |= {
        "effect": standing.instance_id,
        "elapsed_seconds_before": recorded,
        "elapsed_seconds": total,
        "longest_seconds": cap,
        "result": result,
    }
    return effects, json.dumps(provenance, sort_keys=True)


def resolve(
    prepared: PreparedRage,
    coordination: TurnCoordination | None,
    *,
    instance_id: str | None = None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The effects of a prepared ``rage`` and its provenance. Entered or
    extended, the Rage lasts until the end of the character's next turn after
    the active one, whose instance it records; only the preflight's view (an
    *instance_id* given) is computed without the turn. An elapsed-time
    attestation needs no turn."""
    character = prepared.character
    me = _ref(character)
    standing = prepared.standing
    provenance: dict[str, object] = {
        "operation": Operation.RAGE.value,
        "rage": prepared.mode,
        "certificate": prepared.certificate.as_json(),
        "authorities": prepared.terms.authorities,
    }
    if prepared.mode == "elapsed":
        assert standing is not None and prepared.elapsed is not None  # noqa: S101
        return _elapsed(prepared, standing, prepared.elapsed, provenance)
    turn = coordination.active if coordination is not None else None
    instance = turn.instance if turn is not None and turn.subject == me else None
    if instance is None and (coordination is not None or instance_id is None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Rage is entered or extended on the character's own turn",
        )
    ends = EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(boundary="end", of=me, created_in_turn=instance),
    )
    effect = (
        standing.model_copy(update={"ends": ends})
        if standing is not None
        else ActiveEffect(
            instance_id=instance_id if instance_id is not None else new_id(),
            source=GrantSource(record_key=RAGE, component_key="rage"),
            concentration=False,
            caster=me,
            ends=ends,
            elapsed_seconds=0,
        )
    )
    effects: list[SheetEffect] = []
    provenance |= {
        "effect": effect.instance_id,
        "lasts_until_end_of_turn_after": instance,
        "elapsed_seconds": effect.elapsed_seconds,
    }
    if standing is not None:
        effects.append(_end(character, standing))
    effects.append(_effect(character, "apply_effect", effect.model_dump_json()))
    counter = prepared.counter
    if counter is not None:
        spent = counter.model_copy(
            update={"expended": counter.expended + prepared.terms.uses.expended_per_use}
        )
        effects.append(
            SheetEffect(
                target="usage_counter",
                operation="set",
                value_json=spent.model_dump_json(),
                subject_kind="character",
                subject_id=character.subject_id,
            )
        )
        provenance["uses"] = {
            "counter": counter.counter_id,
            "expended_before": counter.expended,
            "expended_after": spent.expended,
            "maximum": counter.maximum,
        }
    return tuple(effects), json.dumps(provenance, sort_keys=True)
