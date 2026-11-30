"""Starting, ending and leaving a tracked encounter — issue #211 M2,
ADR-015b 15b-48.

``start_encounter`` is a GameMaster operation that names every combatant,
those surprised, and a tie order; code does the rest on the dice rails:

* **Each combatant's Initiative** is the typed Initiative roll
  (``play.combat`` › ``initiative_roll``, a Dexterity check). A character's
  is the unchanged 15c Initiative procedure (:func:`.checks.initiative_check`).
  A creature's is a Dexterity check from its typed ability row, admitted only
  for templates whose printed Initiative is that modifier
  (:mod:`.initiative_roster`); anything typed that could change it (a trait
  affecting its checks, an active effect, a magic item, Exhaustion) refuses.
* **Surprise** (``glossary.surprise`` › ``surprised``): a combatant the
  GameMaster names surprised has Disadvantage on its roll.
* **Identical creatures** (one template, both surprised or neither) share one
  roll: "For a group of identical creatures, the GM makes a single roll".
* **Ties** (``play.combat`` › ``ties``, GameMaster latitude): "the GM
  decides the order among tied monsters, and the players decide the order
  among tied characters. The GM decides the order if the tie is between a
  monster and a player character." The GameMaster's ``tie_order`` names every
  combatant, so every tie involving a creature is settled before any die and
  recorded with the order. Ties among characters are the players' and are not
  executed: an encounter has at most one character.

Every check is made before any die. ``end_encounter`` and
``leave_encounter`` roll nothing; their legality against the tracked state is
the coordination's (:mod:`afterworlds.services.dnd5e_state.coordination`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    CreatureAbilityScoreFact,
    CreatureRollModifierFact,
    RecordKind,
    RollActor,
    RollContext,
)
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import (
    EncounterEvent,
    EncounterSelection,
    InitiativePlace,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import checks, initiative_roster
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import DiceService, RollRequest, request
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import (
    AppliedEdge,
    end_encounter,
    leave,
    start_encounter,
)
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "PreparedStart",
    "RolledStart",
    "apply",
    "leave_event",
    "prepare_start",
    "provisional",
    "roll_start",
]

_SURPRISE = ("glossary.surprise", "surprised")


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _key(ref: SubjectRef) -> tuple[str, str]:
    return ref.kind, str(ref.subject_id)


@dataclass(frozen=True)
class InitiativeGroup:
    """One Initiative roll: a character alone, or identical creatures that
    share it. Every input fixed, no die rolled."""

    members: tuple[SubjectRef, ...]
    roller: tuple[str, str]
    label: str
    modifier: int
    breakdown: dict[str, int]
    advantage_sources: tuple[str, ...]
    disadvantage_sources: tuple[str, ...]
    surprised: bool
    templates: dict[str, str] = field(default_factory=dict)

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"


@dataclass(frozen=True)
class PreparedStart:
    selection: EncounterSelection
    groups: tuple[InitiativeGroup, ...]
    #: Every combatant, in the GameMaster's tie order.
    precedence: tuple[SubjectRef, ...]
    certificate: Certificate


@dataclass(frozen=True)
class RolledStart:
    prepared: PreparedStart
    encounter_id: UUID
    #: ``(group, raw_rolls, chosen, total)`` in group order.
    rolls: tuple[tuple[InitiativeGroup, tuple[int, ...], int, int], ...]
    order: tuple[InitiativePlace, ...]

    @property
    def raw_rolls(self) -> tuple[int, ...]:
        return tuple(r for _, raw, _, _ in self.rolls for r in raw)

    @property
    def event(self) -> EncounterEvent:
        return EncounterEvent(
            kind="start",
            encounter_id=self.encounter_id,
            order=self.order,
        )

    def provenance_json(self) -> str:
        return json.dumps(
            {
                "operation": Operation.START_ENCOUNTER.value,
                "encounter_id": str(self.encounter_id),
                "certificate": self.prepared.certificate.as_json(),
                "rolls": [
                    {
                        "members": [m.model_dump(mode="json") for m in group.members],
                        "expression": group.expression,
                        "raw_rolls": list(raw),
                        "chosen": chosen,
                        "modifier": group.modifier,
                        "breakdown": group.breakdown,
                        "advantage_sources": list(group.advantage_sources),
                        "disadvantage_sources": list(group.disadvantage_sources),
                        "surprised": group.surprised,
                        "total": total,
                        "templates": group.templates,
                    }
                    for group, raw, chosen, total in self.rolls
                ],
                "tie_order": [
                    s.model_dump(mode="json") for s in self.prepared.precedence
                ],
                "order": [p.model_dump(mode="json") for p in self.order],
            },
            sort_keys=True,
        )


def _subject(
    ref: SubjectRef,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject:
    if ref.kind == "character" and ref.subject_id == actor.subject_id:
        return actor
    found = subjects.get(_key(ref))
    if found is None or found.index is None:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"{ref.kind} {ref.subject_id} was not read"
        )
    return found


def _surprise_source(index: AuthorityIndex) -> str:
    """The typed Disadvantage surprise gives on Initiative, or a refusal."""
    found = index.component(*_SURPRISE)
    facts = [
        f.fact
        for f in (found.facts if found else ())
        if isinstance(f.fact, AdvantageFact)
    ]
    if not (
        len(facts) == 1
        and facts[0].roll.context is RollContext.INITIATIVE
        and facts[0].roll.actor is RollActor.SUBJECT
        and facts[0].state is AdvantageState.DISADVANTAGE
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "glossary.surprise/surprised states no typed Disadvantage on " "Initiative",
        )
    return "surprise/surprised"


def _character(
    ref: SubjectRef,
    character: TurnCharacter,
    certificate: Certificate,
    surprised: bool,
) -> InitiativeGroup:
    check = checks.initiative_check(character, certificate)
    disadvantage = check.disadvantage_sources
    if surprised:
        assert character.index is not None
        disadvantage = (*disadvantage, _surprise_source(character.index))
    return InitiativeGroup(
        members=(ref,),
        roller=_key(ref),
        label="Initiative",
        modifier=check.modifier,
        breakdown=dict(check.breakdown),
        advantage_sources=check.advantage_sources,
        disadvantage_sources=disadvantage,
        surprised=surprised,
    )


def _creature(
    refs: tuple[SubjectRef, ...],
    creature: TurnCreature,
    surprised: bool,
) -> InitiativeGroup:
    """A creature's Initiative: a Dexterity check from its typed ability row,
    only for a template on the roster, with nothing typed that could change
    it."""
    index = creature.index
    assert index is not None
    template = template_of(creature)
    initiative_roster.require(template)
    digest = certify_template(index, template)
    unexecuted = other_effects(creature)
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {unexecuted[0].source.record_key} can change this "
            "Initiative and is not executable here",
        )
    for item in creature.items:
        if index.kind(item.record_key) is RecordKind.MAGIC_ITEM and (
            item.equipped or item.attuned_subject_id
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"magic item {item.record_key} is not executable here",
            )
    contexts = checks.initiative_contexts()
    facts = facts_of(index, template)
    for fact in facts:
        if isinstance(fact, CreatureRollModifierFact) and any(
            e.roll.actor is RollActor.SUBJECT and e.roll.context in contexts
            for e in fact.effects
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{template}/{fact.entry} can change its Initiative and is not "
                "executable here",
            )
    rows = [
        f
        for f in facts
        if isinstance(f, CreatureAbilityScoreFact)
        and f.ability is AbilityScore.DEXTERITY
    ]
    if len(rows) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{template} prints no single dexterity ability row",
        )
    row = rows[0]
    modifier = row.modifier if row.modifier is not None else (row.score - 10) // 2
    advantage, disadvantage = checks._advantage(  # noqa: SLF001
        creature,  # type: ignore[arg-type]
        index,
        AbilityScore.DEXTERITY,
        None,
        contexts,
    )
    if surprised:
        disadvantage = (*disadvantage, _surprise_source(index))
    return InitiativeGroup(
        members=refs,
        roller=_key(refs[0]),
        label="Initiative",
        modifier=modifier,
        breakdown={"dexterity_modifier": modifier},
        advantage_sources=advantage,
        disadvantage_sources=disadvantage,
        surprised=surprised,
        templates={f"creature:{creature.subject_id}": digest},
    )


def _identical(group: InitiativeGroup, other: InitiativeGroup) -> bool:
    return (
        set(group.templates.values()) == set(other.templates.values())
        and group.modifier == other.modifier
        and group.breakdown == other.breakdown
        and group.advantage_sources == other.advantage_sources
        and group.disadvantage_sources == other.disadvantage_sources
        and group.surprised == other.surprised
    )


def _distinct(refs: tuple[SubjectRef, ...], what: str) -> None:
    if len({_key(r) for r in refs}) != len(refs):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"a combatant is named twice in {what}"
        )


def prepare_start(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> PreparedStart:
    """Validate a ``start_encounter`` and fix every Initiative input, or
    refuse (typed). Pure: no die."""
    selection = proposal.encounter
    if selection is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "start_encounter names its combatants, surprise and tie order",
        )
    combatants = selection.combatants
    _distinct(combatants, "the combatants")
    _distinct(selection.surprised, "those surprised")
    _distinct(selection.tie_order, "the tie order")
    named = {_key(r) for r in combatants}
    if not {_key(r) for r in selection.surprised} <= named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "only a combatant can be surprised"
        )
    if len(combatants) > 1 and {_key(r) for r in selection.tie_order} != named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the tie order names every combatant, once",
        )
    characters = [r for r in combatants if r.kind == "character"]
    if len(characters) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Initiative ties among characters are the players' to settle, which "
            "is not executed yet: an encounter has at most one character",
        )
    if characters and characters[0].subject_id != actor.subject_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the character in an encounter is the acting character",
        )
    index = actor.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(Operation.START_ENCOUNTER, index)
    surprised = {_key(r) for r in selection.surprised}
    groups: list[InitiativeGroup] = []
    for ref in combatants:
        subject = _subject(ref, actor, subjects)
        assert subject.index is not None
        # Each combatant is certified under its own binding.
        certify(Operation.START_ENCOUNTER, subject.index)
        if isinstance(subject, TurnCharacter):
            groups.append(_character(ref, subject, certificate, _key(ref) in surprised))
            continue
        assert isinstance(subject, TurnCreature)
        alone = _creature((ref,), subject, _key(ref) in surprised)
        # Identical creatures share one roll: the same template under the same
        # release, surprised alike, with every input of the roll the same.
        same = next(
            (
                i
                for i, g in enumerate(groups)
                if g.members[0].kind == "creature" and _identical(g, alone)
            ),
            None,
        )
        if same is None:
            groups.append(alone)
        else:
            merged = groups[same]
            groups[same] = replace(
                merged,
                members=(*merged.members, ref),
                templates={**merged.templates, **alone.templates},
            )
    precedence = selection.tie_order if len(combatants) > 1 else combatants
    return PreparedStart(
        selection=selection,
        groups=tuple(groups),
        precedence=precedence,
        certificate=certificate,
    )


def _described(group: InitiativeGroup, certificate: Certificate) -> RollRequest:
    return RollRequest(
        purpose=RollPurpose.ABILITY_CHECK,
        roller=group.roller,
        label=group.label,
        modifiers=tuple(
            (key.replace("_", " ").capitalize(), value, certificate.operation.value)
            for key, value in group.breakdown.items()
        ),
        source_refs=("play.combat/initiative_roll",)
        + (("glossary.surprise/surprised",) if group.surprised else ()),
    )


def roll_start(prepared: PreparedStart, dice: DiceService) -> RolledStart:
    """Roll every group's Initiative and record the order: highest total
    first, ties in the GameMaster's tie order."""
    rolls: list[tuple[InitiativeGroup, tuple[int, ...], int, int]] = []
    totals: dict[tuple[str, str], int] = {}
    for group in prepared.groups:
        result = request(
            dice, group.expression, _described(group, prepared.certificate)
        )
        total = result.chosen + group.modifier
        rolls.append((group, result.raw_rolls, result.chosen, total))
        for member in group.members:
            totals[_key(member)] = total
    rank = {_key(r): i for i, r in enumerate(prepared.precedence)}
    ordered = sorted(
        prepared.precedence, key=lambda r: (-totals[_key(r)], rank[_key(r)])
    )
    order = tuple(InitiativePlace(subject=r, total=totals[_key(r)]) for r in ordered)
    return RolledStart(
        prepared=prepared, encounter_id=uuid4(), rolls=tuple(rolls), order=order
    )


def leave_event(proposal: RollProposal) -> EncounterEvent:
    """The ``leave_encounter`` event for the combatant *proposal* names."""
    if proposal.subject is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "leave_encounter names its combatant"
        )
    return EncounterEvent(kind="leave", subject=proposal.subject)


def apply(
    document: TurnCoordination, event: EncounterEvent
) -> tuple[TurnCoordination, AppliedEdge]:
    """*document* after a record's encounter *event*, and the event to log;
    :class:`EdgeRefused` when the tracked state does not allow it."""
    if event.kind == "start":
        assert event.encounter_id is not None
        return start_encounter(
            document,
            tuple(
                InitiativeEntry(subject=_reference(p.subject), total=p.total)
                for p in event.order
            ),
            encounter_id=event.encounter_id,
        )
    if event.kind == "end":
        return end_encounter(document)
    assert event.subject is not None
    return leave(document, _reference(event.subject))


def _reference(ref: SubjectRef) -> SubjectReference:
    return SubjectReference(kind=ref.kind, subject_id=ref.subject_id)


def provisional(
    document: TurnCoordination, selection: EncounterSelection
) -> TurnCoordination:
    """*document* with a start checked before any die: no encounter tracked
    and no turn active. The order is the dice's, so it is unknown here."""
    document, _ = start_encounter(
        document,
        tuple(
            InitiativeEntry(subject=_reference(r), total=0)
            for r in selection.combatants
        ),
        encounter_id=UUID(int=0),
    )
    return document
