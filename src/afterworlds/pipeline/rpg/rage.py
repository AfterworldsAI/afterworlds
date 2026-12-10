"""Rage and Primal Knowledge in an ordinary turn — CRD Issue 15d (#231).

``classes.md``:234-256 (Rage) and :280-284 (Primal Knowledge). What runs here:

* entering Rage (``rage`` with ``enter``): the character's own Bonus Action
  on its own turn, one use of its Rages counter spent, and a standing
  :class:`~afterworlds.models.dnd5e_state.ActiveEffect` lasting until the end
  of its next turn (a turn-bounded end, which the turn edges already expire:
  :func:`~.mastery.expiring`);
* extending it with a Bonus Action (``extend``) on that next turn, on the
  player's explicit direction only: it then lasts until the end of the
  following turn, up to the longest duration;
* while it stands, the character's Strength checks have its typed Advantage,
  and with Primal Knowledge a check using one of the option's skills may be
  made as a Strength check: the player chooses (:mod:`.checks`).

Time is the turn structure (contract G1). Outside initiative the GameMaster
establishes fictional time by beginning and ending the character's turns,
as for every turn-bounded effect; a chat Turn is never a game turn.

Authority comes through one seam, :func:`terms`. The typed C17 facts are read
from the binding (entry cost, duration, Strength Advantage, the check option);
the clauses C17 leaves as governing prose come from :func:`pending_terms`,
which refuses under every binding so far (:data:`PENDING_CLAUSES`), so Rage is
never entered on prose. A Rages column is a maximum, not authority to spend.

Everything else Rage changes is refused before any mutation by the readers
that already refuse an unexecuted active effect (:func:`.mastery.other_effects`):
attacks by or against the character (Rage Damage, Damage Resistance), its
saving throws and spells. So the attack and saving-throw extension means are
unreachable, and enemy determination does not arise yet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    ArmorCategory,
    ArmorClassFormulaFact,
    CheckAbilityOptionFact,
    ComponentReference,
    ConditionKind,
    EffectLastsFact,
    RecurrenceBoundary,
    RollActor,
    RollContext,
    Skill,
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
    "PENDING_CLAUSES",
    "PRIMAL_KNOWLEDGE",
    "RAGE",
    "CheckRage",
    "Pending",
    "PreparedRage",
    "Terms",
    "active",
    "for_check",
    "pending_terms",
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
#: The selections a ``rage`` names besides its mode: none.
_OTHER_SELECTIONS = (
    "check_identity",
    "ability",
    "skill",
    "difficulty",
    "tool_activity",
    "tool_variant",
    "weapon_attack",
    "subject",
    "attestation",
    "creature_attack",
    "creature_save_effect",
    "species",
    "contest",
    "encounter",
    "reaction_to",
    "creature_move",
    "ready",
)

#: The Rage clauses this runtime needs typed that C17 keeps as governing
#: prose (``review-15d-m1/candidate-c17/README.md``), each the exact input
#: requested of the C17 revision.
PENDING_CLAUSES: tuple[str, ...] = (
    "classes.barbarian.rage/rage: entering spends one use of the 'rages' "
    "progression entitlement (classes.md:238)",
    "classes.barbarian.rage/rage: no entry while wearing Heavy armor "
    "(classes.md:236)",
    "classes.barbarian.rage/duration: ends early on donning Heavy armor or "
    "having the Incapacitated condition (classes.md:250)",
    "classes.barbarian.rage/duration: on the subject's next turn, a Bonus "
    "Action extends it to the end of the subject's next turn (classes.md:250, "
    ":254-256)",
    "classes.barbarian.rage/duration: maintained for up to 10 minutes "
    "(classes.md:256)",
    "play.combat/rounds_and_turns: a round is about 6 seconds "
    "(playing-the-game.md:875), to count that cap in the subject's turns",
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class Pending:
    """The values of :data:`PENDING_CLAUSES`, once typed."""

    #: The progression entitlement whose use one entry spends.
    spends: str
    #: Worn, it bars entry; donned, it ends the Rage.
    barring_armor: ArmorCategory
    #: Having it ends the Rage.
    ends_on: ConditionKind
    #: The extension means this runtime executes.
    extension_cost: ActionCost
    cap_seconds: int
    round_seconds: int

    @property
    def cap_turns(self) -> int:
        """The subject's turns the longest duration covers."""
        return self.cap_seconds // self.round_seconds


def pending_terms(index: AuthorityIndex) -> Pending:
    """The seam for :data:`PENDING_CLAUSES`: governing prose under every
    binding accepted so far, so a reader refuses rather than decide them.
    Replaced by typed readers when the C17 revision types them."""
    raise _refuse(
        RefusalKind.MISSING_AUTHORITY,
        "Rage's use, armor, early-end, extension and longest-duration rules "
        "are governing prose under this binding, not typed: "
        + "; ".join(PENDING_CLAUSES),
    )


@dataclass(frozen=True)
class Terms:
    """What Rage is under one binding: the typed C17 facts and the pending
    clauses, with the digest of the feature record they rest on."""

    entry_cost: ActionCost
    advantage: tuple[AdvantageFact, ...]
    pending: Pending
    authorities: dict[str, str] = field(default_factory=dict)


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


def _typed(index: AuthorityIndex) -> tuple[ActionCost, tuple[AdvantageFact, ...]]:
    """C17's typed Rage facts, or a refusal (C16 types none of them)."""
    entry = [f for f in _facts(index, *_ENTRY) if isinstance(f, ActionEconomyFact)]
    lasts = [f for f in _facts(index, *_DURATION) if isinstance(f, EffectLastsFact)]
    advantage = tuple(
        f for f in _facts(index, *_ADVANTAGE) if isinstance(f, AdvantageFact)
    )
    if len(entry) != 1 or len(lasts) != 1 or not advantage:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s entry cost, duration and Strength Advantage are not typed "
            "under this binding",
        )
    duration = lasts[0].duration
    if (duration.until, duration.turn, duration.turn_of) != (
        RecurrenceBoundary.END_OF_TURN,
        TurnWhich.NEXT,
        TurnOwner.SUBJECT,
    ) or any(
        f.state is not AdvantageState.ADVANTAGE
        or f.roll.actor is not RollActor.SUBJECT
        or f.roll.ability is not AbilityScore.STRENGTH
        or f.use_limit is not None
        for f in advantage
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE}'s typed duration or Advantage is not the one this runtime "
            "executes",
        )
    return entry[0].cost, advantage


def terms(index: AuthorityIndex) -> Terms:
    """Rage's terms under *index*, or a typed refusal."""
    cost, advantage = _typed(index)
    return Terms(
        entry_cost=cost,
        advantage=advantage,
        pending=pending_terms(index),
        authorities={f"feature:{RAGE}": certify_template(index, RAGE)},
    )


def _holds(index: AuthorityIndex, state: Dnd5eCharacterState, feature: str) -> bool:
    """Whether a class level of *state* has gained *feature*."""
    return any(
        e.entitlement_key == feature and e.level <= cl.level
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
    )


def active(subject: TurnSubject) -> ActiveEffect | None:
    """*subject*'s standing Rage, if any."""
    found = [
        e
        for e in subject.stored.state.active_effects or ()
        if (e.source.record_key, e.source.component_key) == _ENTRY
    ]
    if len(found) > 1:
        raise _refuse(RefusalKind.MISSING_STATE, "the subject records two Rages")
    return found[0] if found else None


def _ref(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _armor(
    character: TurnCharacter, index: AuthorityIndex, category: str
) -> str | None:
    """The worn armor of *category*, if any (a Shield is not armor)."""
    for item in character.items:
        if not item.equipped or not item.record_key.startswith("equipment.armor."):
            continue
        record = index.record(item.record_key)
        for c in record.components if record is not None else ():
            for f in c.facts:
                fact = f.fact
                if (
                    isinstance(fact, ArmorClassFormulaFact)
                    and fact.category.value == category
                ):
                    return item.record_key
    return None


def _still_standing(
    character: TurnCharacter, index: AuthorityIndex, pending: Pending
) -> None:
    """Refuse when the standing Rage has ended early by its rules but no
    operation recorded that end: nothing may read it as active."""
    armor = _armor(character, index, pending.barring_armor.value)
    ended = (
        f"{armor} is worn"
        if armor is not None
        else (
            f"the character has the {pending.ends_on.value} condition"
            if any(c.condition is pending.ends_on for c in effective(character, index))
            else None
        )
    )
    if ended is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character's Rage ended early ({ended}), and its end is not "
            "recorded",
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
        _, advantage = _typed(index)
    except AdjudicationRefusal:
        return None
    if RAGE not in held:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records a Rage it never gained"
        )
    authorities = {f"feature:{f}": certify_template(index, f) for f in sorted(held)}
    if standing is None:
        return CheckRage(features=frozenset(held), authorities=authorities)
    pending = terms(index).pending
    _still_standing(character, index, pending)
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


Mode = Literal["enter", "extend"]


@dataclass(frozen=True)
class PreparedRage:
    mode: Mode
    character: TurnCharacter
    terms: Terms
    certificate: Certificate
    #: ``extend``: the Rage it extends.
    standing: ActiveEffect | None = None
    #: ``enter``: the Rages counter it spends from.
    counter: UsageCounter | None = None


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
        raise _refuse(RefusalKind.INVALID_SELECTION, "rage names enter or extend")
    if proposal.sunlight or any(
        getattr(proposal, name) is not None for name in _OTHER_SELECTIONS
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rage names only whether the acting character enters or extends it",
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
    if found.entry_cost is not ActionCost.BONUS_ACTION or (
        found.pending.extension_cost is not ActionCost.BONUS_ACTION
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Rage's typed costs are not the Bonus Action this runtime spends",
        )
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
    blocked = cannot_act(character, ActionCost.BONUS_ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take a Bonus Action ({blocked})",
        )
    standing = active(character)
    if mode == "enter":
        if standing is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character's Rage is already active; it is extended on its "
                "next turn",
            )
        armor = _armor(character, index, found.pending.barring_armor.value)
        if armor is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character can't enter Rage while wearing {armor}",
            )
        counter = _counter(state, found.pending.spends)
        assert counter.maximum is not None  # noqa: S101 — _counter checked
        if counter.expended >= counter.maximum:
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
    _still_standing(character, index, found.pending)
    # Entered in one turn, it covers that turn and the next; each extension
    # one more turn. Turns are counted whole, so the cap is never passed.
    covered = (standing.extensions or 0) + 3
    if covered > found.pending.cap_turns:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the character's Rage has been maintained as long as it can be "
            f"({found.pending.cap_seconds // 60} minutes)",
        )
    return PreparedRage(mode, character, found, certificate, standing=standing)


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


def resolve(
    prepared: PreparedRage,
    coordination: TurnCoordination | None,
    *,
    instance_id: str | None = None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The effects of a prepared ``rage`` and its provenance. The Rage lasts
    until the end of the character's next turn after the active one, whose
    instance it records. Only the preflight's view (an *instance_id* given)
    is computed without the turn."""
    character = prepared.character
    me = _ref(character)
    turn = coordination.active if coordination is not None else None
    instance = turn.instance if turn is not None and turn.subject == me else None
    if instance is None and (coordination is not None or instance_id is None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Rage is entered or extended on the character's own turn",
        )
    standing = prepared.standing
    extensions = None if standing is None else (standing.extensions or 0) + 1
    effect = ActiveEffect(
        instance_id=(
            standing.instance_id
            if standing is not None
            else instance_id if instance_id is not None else new_id()
        ),
        source=GrantSource(record_key=RAGE, component_key="rage"),
        concentration=False,
        caster=me,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(boundary="end", of=me, created_in_turn=instance),
        ),
        extensions=extensions,
    )
    effects: list[SheetEffect] = []
    provenance: dict[str, object] = {
        "operation": Operation.RAGE.value,
        "rage": prepared.mode,
        "certificate": prepared.certificate.as_json(),
        "authorities": prepared.terms.authorities,
        "effect": effect.instance_id,
        "lasts_until_end_of_turn_after": instance,
    }
    if standing is not None:
        effects.append(
            _effect(
                character,
                "end_effect",
                json.dumps({"instance_id": standing.instance_id}),
            )
        )
        provenance["extensions"] = extensions
    effects.append(_effect(character, "apply_effect", effect.model_dump_json()))
    counter = prepared.counter
    if counter is not None:
        spent = counter.model_copy(update={"expended": counter.expended + 1})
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
