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

**Combat entry** (CRD Issue 15d, Owner decisions of 2026-12-06). Every
combatant is checked when Initiative is established, and every arrival when
it joins a fight under way (``join_encounter``):

* an individual with a mechanical instance is reused as it is, wounds and
  conditions included;
* one the story or map knows and the engine does not (a ``newcomer``) names
  its stat block; code reads the block under the story's exact binding and
  the instance is created through the 2b state service **in the delivered
  Turn's transaction**, with the event that puts it in the order, so a
  refused, blocked or repeated Turn leaves neither an instance nor a place
  (:func:`newcomer`, :func:`admit`). Its Hit Points are the printed number
  (``monsters.parts_of_a_stat_block`` › ``hit_points``: "Either use the
  number ... or roll the die expression"; rolling them is not executed);
* an ordinary arrival joins at the start of a round, before anyone acts in
  it. It rolls Initiative, with Disadvantage when it is unaware of the fight
  (the typed surprise Disadvantage, extended to arrivals by the Owner's
  ruling), and acts on its count in that round. Combatants already in the
  order keep their totals and their places;
* a creature an effect created takes the turn placement that effect prints
  (``CreatedCreatureTurnFact``). Only "rolls its own Initiative" is executed
  here; any other placement refuses rather than roll a turn the source does
  not give it.

A narrative mention needs none of this: only a combatant is checked.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from uuid import UUID, uuid4, uuid5

from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    CreatureAbilityScoreFact,
    CreatureDefenseFact,
    CreatureRollModifierFact,
    RecordKind,
    RollActor,
    RollContext,
)
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import (
    EncounterEvent,
    EncounterSelection,
    InitiativePlace,
    NewCombatant,
    ResolvedAdjudicationRecord,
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
from afterworlds.services.dnd5e_state import service as state_service
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import (
    AppliedEdge,
    EdgeRefused,
    end_encounter,
    join,
    leave,
    start_encounter,
)
from afterworlds.services.dnd5e_state.errors import StaleRevisionError
from afterworlds.services.dnd5e_state.store import StoredCreature
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)
from afterworlds.services.dnd5e_state.validation import (
    creature_readiness,
    validate_creature,
)

__all__ = [
    "PreparedStart",
    "RolledStart",
    "admit",
    "apply",
    "leave_event",
    "mint",
    "newcomer",
    "prepare_start",
    "provisional",
    "roll_start",
]

_JOIN = Operation.JOIN_ENCOUNTER.value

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
    """A checked ``start_encounter`` or ``join_encounter``."""

    selection: EncounterSelection
    groups: tuple[InitiativeGroup, ...]
    #: Every combatant, in the GameMaster's tie order.
    precedence: tuple[SubjectRef, ...]
    certificate: Certificate
    #: Each newcomer whose instance this operation's delivery creates.
    admitted: tuple[dict[str, object], ...] = ()

    @property
    def joining(self) -> bool:
        return self.certificate.operation is Operation.JOIN_ENCOUNTER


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
        if self.prepared.joining:
            return EncounterEvent(kind="join", order=self.order)
        return EncounterEvent(
            kind="start",
            encounter_id=self.encounter_id,
            order=self.order,
        )

    def provenance_json(self) -> str:
        return json.dumps(
            {
                "operation": self.prepared.certificate.operation.value,
                "encounter_id": str(self.encounter_id),
                "certificate": self.prepared.certificate.as_json(),
                # The instances this operation's delivery creates, so each
                # creation is reconstructable from the audit row.
                "admitted": list(self.prepared.admitted),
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
    summon = creature.stored.state.summon
    if summon is not None:
        # Specific beats general: the creating effect prints when its
        # creature acts, and only "rolls its own Initiative" is a roll.
        source = summon.source
        placed = [
            f.turn
            for f in facts_of(index, source.record_key, source.component_key)
            if isinstance(f, CreatedCreatureTurnFact)
            and f.turn is not CreatedCreatureTurn.OWN_ROLL
        ]
        if placed:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"creature {creature.subject_id} was created by "
                f"{source.record_key}, which places its turn "
                f"({placed[0].value}); that placement is not executable here, "
                "and it does not roll Initiative as an ordinary combatant",
            )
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
    """Validate a ``start_encounter`` or ``join_encounter`` and fix every
    Initiative input, or refuse (typed). Pure: no die. For a join the
    combatants are those joining, a surprised one is an arrival unaware of
    the fight, and the tie order (everyone in the fight afterwards) is
    checked against the tracked order by :func:`provisional`."""
    selection = proposal.encounter
    joining = proposal.operation == _JOIN
    if selection is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} names its combatants, surprise and tie order",
        )
    combatants = selection.combatants
    _distinct(combatants, "the combatants")
    _distinct(selection.surprised, "those surprised")
    _distinct(selection.tie_order, "the tie order")
    _distinct(tuple(n.subject for n in selection.newcomers), "the newcomers")
    named = {_key(r) for r in combatants}
    if not {_key(r) for r in selection.surprised} <= named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "only a combatant can be surprised"
        )
    if not {_key(n.subject) for n in selection.newcomers} <= named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a newcomer is one of the combatants: an individual who is not in "
            "the fight needs no mechanical instance",
        )
    if (
        not joining
        and len(combatants) > 1
        and {_key(r) for r in selection.tie_order} != named
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the tie order names every combatant, once",
        )
    characters = [r for r in combatants if r.kind == "character"]
    if joining and characters:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a character joining an encounter under way is not executed yet",
        )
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
    operation = Operation.JOIN_ENCOUNTER if joining else Operation.START_ENCOUNTER
    certificate = certify(operation, index)
    surprised = {_key(r) for r in selection.surprised}
    groups: list[InitiativeGroup] = []
    for ref in combatants:
        subject = _subject(ref, actor, subjects)
        assert subject.index is not None
        # Each combatant is certified under its own binding.
        certify(operation, subject.index)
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
    single = len(combatants) == 1 and not joining
    admitted = []
    for new in selection.newcomers:
        made = subjects.get(_key(new.subject))
        if not isinstance(made, TurnCreature) or made.stored.revision != 0:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"newcomer {new.subject.subject_id} was not prepared for entry",
            )
        hp = made.stored.state.hit_points
        assert hp is not None
        admitted.append(
            {
                "subject_id": str(made.subject_id),
                "name": made.stored.display_name,
                "template": new.template,
                "hit_points": hp.maximum,
                "treat_as_character": new.treat_as_character,
            }
        )
    return PreparedStart(
        selection=selection,
        groups=tuple(groups),
        precedence=combatants if single else selection.tie_order,
        certificate=certificate,
        admitted=tuple(admitted),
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


def roll_start(
    prepared: PreparedStart,
    dice: DiceService,
    document: TurnCoordination | None = None,
) -> RolledStart:
    """Roll every group's Initiative and record the order: highest total
    first, ties in the GameMaster's tie order. A join ranks its arrivals
    among the combatants of *document*'s encounter, whose totals stand."""
    rolls: list[tuple[InitiativeGroup, tuple[int, ...], int, int]] = []
    totals: dict[tuple[str, str], int] = {}
    encounter_id = uuid4()
    if prepared.joining:
        standing = document.encounter if document is not None else None
        if standing is None:
            raise _refuse(RefusalKind.MISSING_STATE, "no encounter is being tracked")
        encounter_id = standing.encounter_id
        totals = {
            (e.subject.kind, str(e.subject.subject_id)): e.total for e in standing.order
        }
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
        prepared=prepared, encounter_id=encounter_id, rolls=tuple(rolls), order=order
    )


# --- combat entry (CRD Issue 15d) ---------------------------------------------


def mint(
    proposals: list[RollProposal],
    turn_id: UUID,
    exists: Callable[[SubjectRef], bool],
) -> list[RollProposal]:
    """*proposals* with each newcomer's placeholder replaced, everywhere its
    operation names it, by the individual's permanent id. Code mints the id
    (from the Turn and the placeholder), so a model-chosen value never
    becomes an identity, and the same Turn always mints the same one.
    *exists* says whether a placeholder already names a subject of the
    story: such an individual has an instance and is reused, never made
    again."""
    out = []
    for proposal in proposals:
        selection = proposal.encounter
        if selection is None or not selection.newcomers:
            out.append(proposal)
            continue
        text = proposal.model_dump_json()
        for new in selection.newcomers:
            placeholder = new.subject
            if placeholder.kind != "creature":
                raise _refuse(RefusalKind.INVALID_SELECTION, "a newcomer is a creature")
            if exists(placeholder):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"creature {placeholder.subject_id} already has a mechanical "
                    "instance: name it as a combatant, not as a newcomer",
                )
            minted = uuid5(turn_id, str(placeholder.subject_id))
            text = text.replace(str(placeholder.subject_id), str(minted))
        out.append(RollProposal.model_validate_json(text))
    return out


def newcomers(proposals: Iterable[RollProposal]) -> dict[tuple[str, str], NewCombatant]:
    """Every newcomer the proposals' encounter operations name, by subject."""
    found: dict[tuple[str, str], NewCombatant] = {}
    for proposal in proposals:
        for new in proposal.encounter.newcomers if proposal.encounter else ():
            if _key(new.subject) in found:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"newcomer {new.subject.subject_id} enters combat twice",
                )
            found[_key(new.subject)] = new
    return found


def newcomer(story_id: UUID, new: NewCombatant, actor: TurnCharacter) -> TurnCreature:
    """The instance *new* will be, read from its stat block under the story's
    exact binding and not stored yet (revision 0): its template's printed
    Hit Points, unharmed, with nothing else recorded. Refuses (typed) a stat
    block the binding does not hold or one that states no Hit Points."""
    index = actor.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    if index.kind(new.template) is not RecordKind.CREATURE:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{new.template!r} is no stat block of this story's Rules Package; "
            "name one the scene lists under stat_blocks",
        )
    certify_template(index, new.template)
    printed = [
        f for f in facts_of(index, new.template) if isinstance(f, CreatureDefenseFact)
    ]
    if len(printed) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{new.template} prints no single Armor Class and Hit Points line",
        )
    hit_points = printed[0].hit_points
    state = CreatureState(
        template_record_key=new.template,
        hit_points=HitPoints(current=hit_points, maximum=hit_points, temporary=0),
        conditions=(),
        active_effects=(),
        hazards=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(
            subject="monster",
            gamemaster_exception=(
                "treat_as_character" if new.treat_as_character else None
            ),
        ),
    )
    failures = validate_creature(index, state) + creature_readiness(state)
    if failures:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{new.template} gives no usable instance: {failures[0].detail}",
        )
    stored = StoredCreature(
        creature_id=new.subject.subject_id,
        story_id=story_id,
        display_name=new.name,
        revision=0,
        binding=index.binding,
        state=state,
    )
    return TurnCreature(stored, (), (), index)


def admit(
    session: Session,
    story_id: UUID,
    records: Iterable[ResolvedAdjudicationRecord],
    subjects: Iterable[object],
    *,
    now: str,
) -> None:
    """Create, in the delivered Turn's transaction, the instance of every
    newcomer that the delivered *records* put in the Initiative order,
    through the 2b state service under the id the Turn named. A newcomer
    whose operation is not delivered yet (a paused Turn) is left unmade.
    Raises when the instance exists or the story's binding moved since the
    stat block was read, so the whole Turn rolls back."""
    entering = {
        place.subject.subject_id
        for record in records
        if record.encounter_event is not None
        for place in record.encounter_event.order
    }
    for subject in subjects:
        if not isinstance(subject, TurnCreature) or subject.stored.revision != 0:
            continue
        if subject.subject_id not in entering:
            continue
        stored = subject.stored
        created = state_service.create_creature(
            session,
            story_id,
            stored.display_name,
            stored.binding.package_uuid,
            stored.state,
            now=now,
            creature_id=stored.creature_id,
        )
        if created.binding != stored.binding:
            raise StaleRevisionError(
                f"the story's Rules Package binding moved after creature "
                f"{stored.creature_id}'s stat block was read; its entry cannot "
                "commit"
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
    if event.kind == "join":
        return join(
            document,
            tuple(
                InitiativeEntry(subject=_reference(p.subject), total=p.total)
                for p in event.order
            ),
        )
    assert event.subject is not None
    return leave(document, _reference(event.subject))


def _reference(ref: SubjectRef) -> SubjectReference:
    return SubjectReference(kind=ref.kind, subject_id=ref.subject_id)


def provisional(
    document: TurnCoordination, selection: EncounterSelection, *, joining: bool = False
) -> TurnCoordination:
    """*document* with a start checked before any die: no encounter tracked
    and no turn active. The order is the dice's, so it is unknown here.

    With *joining*, a join checked the same way (:class:`EdgeRefused`
    otherwise): a round is starting, nobody joining is in the order, and the
    tie order names everyone in the fight afterwards once, those already in
    it in their Initiative order, so whatever the dice give keeps them in
    place."""
    if joining:
        encounter = document.encounter
        if encounter is None:
            raise EdgeRefused("no encounter is being tracked")
        standing = [e.subject for e in encounter.order]
        arriving = [_reference(r) for r in selection.combatants]
        already = [r for r in arriving if r in standing]
        if already:
            raise EdgeRefused(
                f"{already[0].kind} {already[0].subject_id} is already in the "
                "Initiative order"
            )
        ranked = [_reference(r) for r in selection.tie_order]
        if (
            len(ranked) != len(standing) + len(arriving)
            or set(ranked) != {*standing, *arriving}
            or [r for r in ranked if r in standing] != standing
        ):
            raise EdgeRefused(
                "a join's tie order names everyone in the fight afterwards, "
                "once, with those already in it in their Initiative order"
            )
        floor = encounter.order[-1].total
        return join(
            document,
            (
                *encounter.order,
                *(InitiativeEntry(subject=r, total=floor) for r in arriving),
            ),
        )[0]
    document, _ = start_encounter(
        document,
        tuple(
            InitiativeEntry(subject=_reference(r), total=0)
            for r in selection.combatants
        ),
        encounter_id=UUID(int=0),
    )
    return document
