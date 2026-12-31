"""Starting, ending and leaving a tracked encounter — issue #211 M2,
ADR-015b 15b-48.

``start_encounter`` is a GameMaster operation that names every combatant,
those surprised, and a tie order; code does the rest on the dice rails:

* **Each combatant's Initiative** is the typed Initiative roll
  (``play.combat`` › ``initiative_roll``, a Dexterity check). A character's
  is the unchanged 15c Initiative procedure (:func:`.checks.initiative_check`).
  A creature's is that roll with the Initiative modifier its stat block
  prints (``monsters.parts_of_a_stat_block`` › ``initiative``: "Use the
  modifier when you roll"; C11's ``CreatureInitiativeFact``), as printed and
  never rebuilt from Dexterity. The printed score is the source's alternative
  to rolling and is not used. Anything typed that could change the roll (a
  trait affecting its checks, an active effect, a magic item, a condition)
  still refuses or applies as before. A condition a trait gives the creature
  standing (the Invisible Stalker's Invisible) counts as one it has, for this
  roll only (:func:`_with_standing`). A stat block that prints no Initiative
  entry (the four a spell creates) is never rolled in: its creating effect
  places its turn (:mod:`.created_turns`).
* **Surprise** (``glossary.surprise`` › ``surprised``): a combatant the
  GameMaster names surprised has Disadvantage on its roll.
* **Identical creatures** (one template, both surprised or neither) share one
  roll: "For a group of identical creatures, the GM makes a single roll".
* **Ties** (``play.combat`` › ``ties``, GameMaster latitude): "the GM
  decides the order among tied monsters, and the players decide the order
  among tied characters. The GM decides the order if the tie is between a
  monster and a player character." The GameMaster's ``tie_order`` names every
  combatant, so every tie involving a creature is settled before any die and
  recorded with the order. An encounter's characters are the acting
  character and open classed companions (#231 M2), NPCs the GameMaster runs,
  so no tie among them is the players'.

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
  (``CreatedCreatureTurnFact``, :mod:`.created_turns`). "Rolls its own
  Initiative" is a roll. A spell's own creature whose creator is recorded
  takes its creator's count, with no die, immediately after the creator's
  turn (*Find Steed*'s only while its creator is Incapacitated: whether its
  creator rides it is not recorded). Its creator enters with it or is
  already in the order. A later join keeps each creature already placed
  so directly behind its creator: an arrival tied with the creator goes
  after them. Any other placement refuses rather than roll a turn the
  source does not give it.

A narrative mention needs none of this: only a combatant is checked.

**Sunlight** (Owner ruling of 2026-12-06). Some stat blocks give their
creature Disadvantage on its own rolls "while in sunlight", and Initiative is
such a roll. Whether a combatant is in sunlight is the GameMaster's to
determine, for its actual position and time, from the conditions already
established (``encounter.sunlight``, a :class:`SunlightCall` per shared
position). Code applies the consequence the stat block types, by the ordinary
Advantage/Disadvantage rules (it does not stack with surprise). When the
conditions leave it entirely open the call says ``ambiguous`` and code flips
one fair coin for it, a hidden die drawn before any Initiative die, so play
continues without asking the Sojourner. A call the proposal leaves out is
obtained by the adjudication pass before the entry is checked: the GameMaster
is asked once more (:func:`undetermined`, :func:`determined`); only its own
``ambiguous`` gets that coin, and an answer that is unusable is the pass's
failure, never a coin. The finding (its basis, and whether
the coin decided it) is logged with the start or join event and kept on the
encounter; a later arrival in the same circumstances names it
(``established``) and it is reused, coin included, and a fresh call is a
reassessment. A creature's later saving throw or contest check never reads
that finding unasked: its operation carries its own call for where and when
the roll is made (:func:`check_roll`, :func:`settle_roll`, :func:`lit`),
which in a tracked fight replaces the finding. A Turn resumed after the
Sojourner's own die replays the
accepted coin, and a delivered finding is rebuilt from the event log; a Turn
that never delivered wrote nothing, its coin included, like its other dice.
Generic light is not sunlight: nothing here reads a torch or a lit area.

**An unseen combatant.** Whether the party has seen a combatant is the
map's to say (its token's ``hidden`` flag), never the proposal's
``visibility``. :func:`mint` records each such combatant on the selection
(``unseen``); its Initiative die is rolled hidden and never shared with a
seen creature, and an operation in which nobody is seen is hidden whole. A
start or join that also brings someone the party sees stays public.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel
from sqlalchemy.orm import Session

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    CreatureConditionGrantFact,
    CreatureDefenseFact,
    CreatureInitiativeFact,
    CreatureRollModifierFact,
    EntrySection,
    EntrySubject,
    RecordKind,
    RollActor,
    RollContext,
)
from afterworlds.mapper import store as map_store
from afterworlds.mapper.models import RebindToken
from afterworlds.mapper.updates import UpdateRefused
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    CreatureState,
    DeathState,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    SunlightFinding,
    TurnCoordination,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import ConditionVisibility, RollPurpose, RollVisibility
from afterworlds.models.rpg import (
    ConditionSourceSight,
    DiceResult,
    EncounterEvent,
    EncounterSelection,
    InitiativePlace,
    NewCombatant,
    ResolvedAdjudicationRecord,
    RollProposal,
    SheetEffect,
    SubjectRef,
    SunlightCall,
    SunlightFound,
    TokenBinding,
)
from afterworlds.persistence.orm.spatial import SpatialMapORM
from afterworlds.pipeline.rpg import alert, checks, conditions, created_turns, rage
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import facts_of, sunlight_disadvantage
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
    "MapTokens",
    "PreparedStart",
    "RolledStart",
    "admit",
    "apply",
    "bind",
    "leave_event",
    "mint",
    "newcomer",
    "prepare_start",
    "provisional",
    "roll_start",
    "sunlight_bearing",
    "undetermined",
    "determined",
    "recorded_before",
    "check_roll",
    "settle_roll",
    "lit",
    "findings",
]

_JOIN = Operation.JOIN_ENCOUNTER.value
#: The ref of a token the story placed on the map, with no instance behind it
#: (issue #211 M3): ``story:`` and the token's own id on that map.
_STORY = "story:"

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
    #: The map hides this roller from the party: its die is rolled hidden.
    hidden: bool = False
    #: The typed Disadvantage its stat block gives this roll in sunlight.
    in_sunlight: tuple[str, ...] = ()
    #: The selection's sunlight call that still settles this roll (a coin,
    #: or a recorded finding), by index; none once the exposure is fixed.
    pending: int | None = None

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"


@dataclass(frozen=True)
class Placed:
    """A created creature entering on its creator's count, with no die."""

    member: SubjectRef
    creator: UUID
    source: str
    turn: str
    #: It takes its turn immediately after its creator's; otherwise it is
    #: tied with its creator and ordered by the tie order.
    after: bool
    hidden: bool
    templates: dict[str, str]
    #: The creating component it was placed by, with its content identity.
    authority: dict[str, str]
    #: For a steed: the GameMaster's fact whether anyone rides it (``None``
    #: when not stated, as while its creator is Incapacitated).
    ridden: bool | None = None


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
    #: Each combatant whose roll turns on sunlight, with the index of the
    #: selection's sunlight call that covers it.
    sunlight: tuple[tuple[SubjectRef, int], ...] = ()
    #: Each created creature its creating effect places: never in a group.
    placed: tuple[Placed, ...] = ()
    #: For a join, each creature already in the fight whose recorded creation
    #: places it on its creator's count, with its creator's id: kept behind
    #: that creator when the order shows it there.
    standing: tuple[tuple[SubjectRef, UUID], ...] = ()
    #: Each Alert holder rolling in this start, read before any die (#231 M2).
    swaps: tuple[alert.Holder, ...] = ()
    #: Each companion character in it, with its public name, so the Writer's
    #: Initiative line names it and tells only the hero as "you" (#231 M2).
    companions: tuple[dict[str, object], ...] = ()

    @property
    def joining(self) -> bool:
        return self.certificate.operation is Operation.JOIN_ENCOUNTER


@dataclass(frozen=True)
class RolledStart:
    prepared: PreparedStart
    encounter_id: UUID
    #: ``(group, raw_rolls, chosen, total)`` in group order. *total* includes
    #: a post-roll Reaction's bonus (:attr:`reactions`).
    rolls: tuple[tuple[InitiativeGroup, tuple[int, ...], int, int], ...]
    order: tuple[InitiativePlace, ...]
    #: Each sunlight finding this entry settled, and each coin it flipped.
    sunlight: tuple[SunlightFound, ...] = ()
    coins: tuple[dict[str, object], ...] = ()
    #: Each placed creature's key, with its creator's.
    creators: tuple[tuple[tuple[str, str], tuple[str, str]], ...] = ()
    #: The post-roll Reaction bonus each roll's total includes, in group
    #: order (#231 M1, Burst of Ingenuity; 0 where none was taken).
    reactions: tuple[int, ...] = ()
    #: Each Alert holder's Initiative Swap record (#231 M2): a swapped
    #: total in ``order`` differs from its roll's.
    swaps: tuple[dict[str, object], ...] = ()

    @property
    def raw_rolls(self) -> tuple[int, ...]:
        return tuple(r for _, raw, _, _ in self.rolls for r in raw)

    @property
    def expression(self) -> str:
        return "; ".join(group.expression for group, _, _, _ in self.rolls)

    @property
    def event(self) -> EncounterEvent:
        if self.prepared.joining:
            return EncounterEvent(kind="join", order=self.order, sunlight=self.sunlight)
        return EncounterEvent(
            kind="start",
            encounter_id=self.encounter_id,
            order=self.order,
            sunlight=self.sunlight,
        )

    def provenance_json(self) -> str:
        totals = {_key(p.subject): p.total for p in self.order}
        creators = dict(self.creators)
        # Each created creature its creating effect placed: its creator's
        # count, and no die. Absent when none was, so an entry without one
        # logs the payload it always did.
        placed = [
            {
                "member": p.member.model_dump(mode="json"),
                "creator": dict(
                    zip(("kind", "subject_id"), creators[_key(p.member)], strict=True)
                ),
                "source": p.source,
                "turn": p.turn,
                "immediately_after_creator": p.after,
                "unseen": p.hidden,
                **({} if p.ridden is None else {"ridden": p.ridden}),
                "total": totals[_key(p.member)],
                "templates": p.templates,
                "authority": p.authority,
            }
            for p in self.prepared.placed
        ]
        return json.dumps(
            {
                **({"placed": placed} if placed else {}),
                **({"alert_swaps": list(self.swaps)} if self.swaps else {}),
                # Absent without one, so a hero-only entry logs as before.
                **(
                    {"companions": list(self.prepared.companions)}
                    if self.prepared.companions
                    else {}
                ),
                "operation": self.prepared.certificate.operation.value,
                "encounter_id": str(self.encounter_id),
                "certificate": self.prepared.certificate.as_json(),
                # The instances this operation's delivery creates, so each
                # creation is reconstructable from the audit row.
                "admitted": list(self.prepared.admitted),
                # And the map tokens it binds to its combatants.
                "bound": [
                    b.model_dump(mode="json") for b in self.prepared.selection.tokens
                ],
                # Each sunlight finding with its basis, and each coin flipped
                # (1 is in sunlight), so the determination is reconstructable.
                "sunlight": [f.model_dump(mode="json") for f in self.sunlight],
                "coins": list(self.coins),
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
                        "unseen": group.hidden,
                        "total": total,
                        "templates": group.templates,
                        # A taken Reaction's bonus (total = chosen + modifier
                        # + reaction); absent when none, as logged before.
                        **({"reaction": bonus} if bonus else {}),
                    }
                    for (group, raw, chosen, total), bonus in zip(
                        self.rolls,
                        self.reactions or (0,) * len(self.rolls),
                        strict=True,
                    )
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
    source_sight: Sequence[ConditionSourceSight] = (),
) -> InitiativeGroup:
    check = checks.initiative_check(character, certificate, source_sight)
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
    source_sight: Sequence[ConditionSourceSight] = (),
) -> InitiativeGroup:
    """A creature's Initiative: the Initiative roll with the modifier its
    stat block prints, with nothing typed that could change it."""
    index = creature.index
    assert index is not None
    template = template_of(creature)
    # A creature its creating effect places never reaches here
    # (:func:`created_turns.placement`, read first).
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
    in_sunlight = _in_sunlight(index, template)
    for fact in facts:
        if (
            isinstance(fact, CreatureRollModifierFact)
            and _on_initiative(fact)
            and f"{template}/{fact.entry}" not in in_sunlight
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{template}/{fact.entry} can change its Initiative and is not "
                "executable here",
            )
    printed = [f for f in facts if isinstance(f, CreatureInitiativeFact)]
    if len(printed) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{template} states no single Initiative entry",
        )
    modifier = printed[0].modifier
    if modifier is None:
        # The source prints no entry for a creature a spell creates: that
        # spell says when it acts. No roll is invented for it.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{template} prints no Initiative entry: the effect that creates "
            "it places its turn, which is not executable here, and it does "
            "not roll Initiative as an ordinary combatant",
        )
    advantage, disadvantage, exhausted = checks._advantage(  # noqa: SLF001
        _with_standing(creature, index, template),  # type: ignore[arg-type]
        index,
        AbilityScore.DEXTERITY,
        None,
        contexts,
        source_sight,
    )
    if surprised:
        disadvantage = (*disadvantage, _surprise_source(index))
    # An exhausted creature's roll differs, so it never shares a group's.
    breakdown = {"initiative_modifier": modifier}
    if exhausted:
        breakdown["exhaustion"] = exhausted
    return InitiativeGroup(
        members=refs,
        roller=_key(refs[0]),
        label="Initiative",
        modifier=modifier + exhausted,
        breakdown=breakdown,
        advantage_sources=advantage,
        disadvantage_sources=disadvantage,
        surprised=surprised,
        templates={f"creature:{creature.subject_id}": digest},
        in_sunlight=in_sunlight,
    )


def _with_standing(
    creature: TurnCreature, index: AuthorityIndex, template: str
) -> TurnCreature:
    """*creature* with each condition a trait of its stat block gives it
    standing (``CreatureConditionGrantFact``; in C26 only the Invisible
    Stalker's "has the Invisible condition", ``monsters-A-Z.md``:10103), for
    reading its Initiative roll by that condition's rules ("If you're
    Invisible when you roll Initiative, you have Advantage on the roll",
    ``rules-glossary.md``:992). A condition it already has is not added
    again. Nothing is stored: attacks, defenses and the sheet read recorded
    conditions only. A grant this code cannot place refuses."""
    record = index.record(template)
    if record is None or creature.stored.state.conditions is None:
        return creature  # the certification or the condition reader refuses
    grants: list[tuple[str, CreatureConditionGrantFact]] = []
    for component in record.components:
        for ef in component.facts:
            fact = ef.fact
            if not isinstance(fact, CreatureConditionGrantFact):
                continue
            if (
                fact.section is not EntrySection.TRAIT
                or fact.subject is not EntrySubject.SELF
                or component.applies_when is not None
                or ef.qualifier is not None
            ):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{template}/{fact.entry} gives a condition under "
                    "circumstances that are not executable here",
                )
            grants.append((component.semantic_key, fact))
    if not grants:
        return creature
    have = {e.condition for e in conditions.effective(creature, index)}
    added = []
    for component_key, fact in grants:
        for condition in fact.conditions:
            if condition in have:
                continue
            have.add(condition)
            added.append(
                ConditionInstance(
                    instance_id=f"standing:{template}/{component_key}:{condition.value}",
                    condition=condition,
                    visibility=ConditionVisibility.HIDDEN,
                    source=GrantSource(
                        record_key=template, component_key=component_key
                    ),
                )
            )
    if not added:
        return creature
    state = creature.stored.state
    standing = state.model_copy(
        update={"conditions": (*state.conditions, *added)}  # type: ignore[misc]
    )
    return replace(creature, stored=replace(creature.stored, state=standing))


def _on_initiative(fact: CreatureRollModifierFact) -> list[AdvantageFact]:
    """*fact*'s effects on its own creature's Initiative roll."""
    contexts = checks.initiative_contexts()
    return [
        e
        for e in fact.effects
        if e.roll.actor is RollActor.SUBJECT and e.roll.context in contexts
    ]


def _in_sunlight(index: AuthorityIndex, template: str) -> tuple[str, ...]:
    """The typed Disadvantage *template* gives its creature's Initiative
    roll while it is in sunlight, each by its entry: a trait whose only
    condition is the stated "while in sunlight" and whose effect on the roll
    is plain Disadvantage. Anything else that could change the roll is left
    to the guard."""
    contexts = checks.initiative_contexts()
    return tuple(
        f"{template}/{fact.entry}"  # type: ignore[attr-defined]
        for fact in facts_of(index, template)
        if sunlight_disadvantage(fact, contexts)
    )


def sunlight_bearing(index: AuthorityIndex, template: str) -> bool:
    """Whether a creature of *template* rolls Initiative differently in
    sunlight, so that entering a fight needs its exposure determined."""
    return bool(_in_sunlight(index, template))


def _exposed(
    group: InitiativeGroup,
    ref: SubjectRef,
    selection: EncounterSelection,
    calls: Mapping[tuple[str, str], int],
) -> tuple[InitiativeGroup, int | None]:
    """*group* under the GameMaster's sunlight call for *ref*, and that
    call's index; ``(group, None)`` for a roll sunlight does not bear on.
    Refuses (typed) a missing call."""
    if not group.in_sunlight:
        return group, None
    at = calls.get(_key(ref))
    if at is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"creature {ref.subject_id} rolls Initiative differently in sunlight: "
            "encounter.sunlight states whether it is in sunlight where and when "
            "it enters",
        )
    exposure = selection.sunlight[at].exposure
    if exposure == "sunlight":
        return (
            replace(
                group,
                disadvantage_sources=(*group.disadvantage_sources, *group.in_sunlight),
            ),
            at,
        )
    if exposure == "none":
        return group, at
    return replace(group, pending=at), at


def _identical(group: InitiativeGroup, other: InitiativeGroup) -> bool:
    return (
        set(group.templates.values()) == set(other.templates.values())
        and group.modifier == other.modifier
        and group.breakdown == other.breakdown
        and group.advantage_sources == other.advantage_sources
        and group.disadvantage_sources == other.disadvantage_sources
        and group.surprised == other.surprised
        # A shared roll would show the party a die for a creature it has not
        # seen, or hide one it is entitled to.
        and group.hidden == other.hidden
        # One coin, or one recorded finding, settles everyone its call names.
        and group.pending == other.pending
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
    # #231 M2 (A-11, A-12): the hero and the open classed companions the
    # GameMaster runs. A companion is an NPC, so every tie it is in is the
    # GameMaster's (``play.combat`` › ``ties``), settled by ``tie_order``;
    # with one Sojourner no tie is the players'.
    companions: list[dict[str, object]] = []
    for ref in characters:
        if ref.subject_id == actor.subject_id:
            continue
        found = subjects.get(_key(ref))
        if (
            not isinstance(found, TurnCharacter)
            or found.zero_hit_point_treatment is None
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a character in an encounter is the acting character or a "
                "companion in the party",
            )
        companions.append(
            {"subject_id": str(ref.subject_id), "name": found.stored.character_name}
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
    unseen = {_key(r) for r in selection.unseen}
    calls: dict[tuple[str, str], int] = {}
    for at, call in enumerate(selection.sunlight):
        for ref in call.subjects:
            if _key(ref) not in named or _key(ref) in calls:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    "encounter.sunlight names a combatant, in one call",
                )
            calls[_key(ref)] = at
    # #231 M1: each riding fact names an arriving steed its spell made, once.
    for steed in selection.riding:
        created_turns.riding(steed.steed, selection.riding)
        if _key(steed.steed) not in named or not created_turns.ridable(
            _subject(steed.steed, actor, subjects)
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"encounter.riding names {steed.steed.kind} "
                f"{steed.steed.subject_id}, which is no arriving steed a spell made",
            )
    exposures: list[tuple[SubjectRef, int]] = []
    groups: list[InitiativeGroup] = []
    placed: list[Placed] = []
    for ref in combatants:
        subject = _subject(ref, actor, subjects)
        assert subject.index is not None
        # Each combatant is certified under its own binding.
        certify(operation, subject.index)
        if isinstance(subject, TurnCharacter):
            groups.append(
                _character(
                    ref,
                    subject,
                    certificate,
                    _key(ref) in surprised,
                    proposal.source_sight,
                )
            )
            # Persistent Rage's regain is offered when each character rolls
            # (A-14, per roller): its typed terms are read now.
            rage.initiative_preflight(subject)
            from afterworlds.pipeline.rpg import metabolism  # #231 M2

            metabolism.preflight(subject)
            continue
        assert isinstance(subject, TurnCreature)
        # Specific beats general: its creating effect places its turn.
        placement = created_turns.placement(subject)
        if placement is not None:
            ridden = created_turns.riding(ref, selection.riding)
            placed.append(
                _on_count(
                    ref,
                    subject,
                    placement,
                    actor,
                    subjects,
                    _key(ref) in unseen,
                    ridden,
                )
            )
            continue
        alone, called = _exposed(
            replace(
                _creature(
                    (ref,), subject, _key(ref) in surprised, proposal.source_sight
                ),
                hidden=_key(ref) in unseen,
            ),
            ref,
            selection,
            calls,
        )
        if called is not None:
            exposures.append((ref, called))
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
    rolling = {_key(m) for g in groups for m in g.members}
    for entry in placed:
        creator = [r for r in combatants if r.subject_id == entry.creator]
        if creator and _key(creator[0]) not in rolling:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"creature {entry.member.subject_id} takes its creator's count, "
                f"and its creator {entry.creator} is itself placed by its "
                "creating effect in this entry",
            )
        if not creator and not joining:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {entry.member.subject_id} takes its turn on its "
                f"creator's count ({entry.source}): its creator {entry.creator} "
                "enters the fight with it",
            )
        # A join's tie order names everyone in the fight afterwards, those
        # standing included (checked against the order by provisional).
        if not creator and entry.creator not in {
            r.subject_id for r in selection.tie_order
        }:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {entry.member.subject_id} takes its turn on its "
                f"creator's count ({entry.source}), and its creator "
                f"{entry.creator} is not in the Initiative order",
            )
    single = len(combatants) == 1 and not joining
    precedence = combatants if single else selection.tie_order
    # #231 M2: Alert's Initiative Swap, among the party characters rolling
    # (none rolls at a join: a character joining is refused above).
    party = [
        (r, subject)
        for r in (() if joining else precedence)
        if r.kind == "character"
        and isinstance(subject := _subject(r, actor, subjects), TurnCharacter)
    ]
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
        precedence=precedence,
        certificate=certificate,
        admitted=tuple(admitted),
        sunlight=tuple(exposures),
        placed=tuple(placed),
        standing=_standing(selection, subjects, actor) if joining else (),
        swaps=alert.plan(party, actor),
        companions=tuple(companions),
    )


def _standing(
    selection: EncounterSelection,
    subjects: dict[tuple[str, str], TurnSubject],
    actor: TurnCharacter,
) -> tuple[tuple[SubjectRef, UUID], ...]:
    """Each creature of a join's tie order already in the fight (read with
    the Turn) whose recorded creation places it immediately after its
    creator's turn. A steed tied on its creator's count is the tie order's."""
    named = {_key(r) for r in selection.combatants}
    out = []
    for ref in selection.tie_order:
        creature = subjects.get(_key(ref))
        if _key(ref) in named or not isinstance(creature, TurnCreature):
            continue
        try:
            placement = created_turns.placement(creature)
            if placement is None:
                continue
            creator = next(
                (
                    s
                    for s in (actor, *subjects.values())
                    if s.subject_id == placement.creator
                ),
                None,
            )
            # Riding aside: only an Incapacitated creator puts its steed
            # immediately after it.
            if created_turns.follows(placement, creator, ridden=False):
                out.append((ref, placement.creator))
        except AdjudicationRefusal:
            # It entered otherwise (by a roll) or no longer qualifies: its
            # standing place is the order's.
            continue
    return tuple(out)


def _on_count(
    ref: SubjectRef,
    creature: TurnCreature,
    placement: created_turns.Placement,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    hidden: bool,
    ridden: bool | None,
) -> Placed:
    """*creature*'s entry on its creator's count: whether it follows the
    creator's turn, read now (the creator's conditions as the Turn reads
    them, and for a steed whether anyone rides it), and its stat block
    certified. No die."""
    index = creature.index
    assert index is not None
    creator: TurnSubject | None = next(
        (s for s in (actor, *subjects.values()) if s.subject_id == placement.creator),
        None,
    )
    created_turns.sustained(placement, creator)
    return Placed(
        member=ref,
        creator=placement.creator,
        source=placement.source,
        turn=placement.fact.turn.value,
        after=created_turns.follows(placement, creator, ridden),
        hidden=hidden,
        templates={
            f"creature:{creature.subject_id}": certify_template(
                index, template_of(creature)
            )
        },
        authority=placement.authority,
        ridden=ridden,
    )


def _pinned(
    order: Sequence[InitiativeEntry], standing: Sequence[tuple[SubjectRef, UUID]]
) -> list[tuple[SubjectRef, tuple[str, str]]]:
    """Each of *standing* the recorded *order* shows directly behind its
    creator (or behind that creator's others), on its count, with the
    creator's key: placed there by its creating effect, it stays there."""
    created = {_key(ref): (ref, by) for ref, by in standing}
    out: list[tuple[SubjectRef, tuple[str, str]]] = []
    for at, entry in enumerate(order):
        creator = entry.subject
        for later in order[at + 1 :]:
            found = created.get((later.subject.kind, str(later.subject.subject_id)))
            if found is None or found[1] != creator.subject_id:
                break
            if later.total != entry.total:
                break
            out.append((found[0], (creator.kind, str(creator.subject_id))))
    return out


def _settle(
    prepared: PreparedStart, known: tuple[SunlightFinding, ...], dice: DiceService
) -> tuple[
    tuple[InitiativeGroup, ...],
    tuple[SunlightFound, ...],
    tuple[dict[str, object], ...],
]:
    """Every sunlight exposure of *prepared* settled: its groups with the
    Disadvantage that applies, each combatant's finding, and each coin
    flipped. A recorded finding (*known*: the encounter's) is reused as it
    stands, coin included; an ambiguous call gets one fair coin, hidden,
    1 for sunlight. Every refusal comes before the first coin."""
    calls = prepared.selection.sunlight
    recorded: dict[tuple[str, str], SunlightFinding] = {
        (f.subject.kind, str(f.subject.subject_id)): f for f in known
    }
    needed = sorted({at for _, at in prepared.sunlight})
    settled: dict[int, tuple[bool, str, str]] = {}
    for at in needed:
        call = calls[at]
        if call.exposure == "established":
            assert call.same_as is not None
            prior = recorded.get(_key(call.same_as))
            if prior is None:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"the encounter records no sunlight finding for "
                    f"{call.same_as.kind} {call.same_as.subject_id}: determine "
                    "the exposure from the conditions established",
                )
            settled[at] = (prior.in_sunlight, prior.decided, prior.basis)
        elif call.exposure != "ambiguous":
            settled[at] = (call.exposure == "sunlight", "gamemaster", call.basis)
    coins: list[dict[str, object]] = []
    for at in needed:
        if calls[at].exposure != "ambiguous":
            continue
        roller = next(ref for ref, called in prepared.sunlight if called == at)
        flipped = _coin(dice, roller)
        settled[at] = (flipped.chosen == 1, "coin", calls[at].basis)
        coins.append(
            {
                "call": at,
                "raw_rolls": list(flipped.raw_rolls),
                "in_sunlight": flipped.chosen == 1,
            }
        )
    groups = tuple(
        (
            group
            if group.pending is None
            else replace(
                group,
                pending=None,
                disadvantage_sources=(
                    *group.disadvantage_sources,
                    *(group.in_sunlight if settled[group.pending][0] else ()),
                ),
            )
        )
        for group in prepared.groups
    )
    found = tuple(
        SunlightFound.model_validate(
            {
                "subject": ref,
                "in_sunlight": settled[at][0],
                "decided": settled[at][1],
                "basis": settled[at][2],
            }
        )
        for ref, at in prepared.sunlight
    )
    return groups, found, tuple(coins)


def _coin(dice: DiceService, roller: SubjectRef) -> DiceResult:
    """The one fair coin of an ``ambiguous`` call (1 is in sunlight): hidden,
    *roller*'s and never the Sojourner's."""
    return request(
        dice,
        "1d2",
        RollRequest(
            purpose=RollPurpose.DETERMINATION,
            roller=_key(roller),
            label="Sunlight",
            hidden=True,
        ),
    )


def undetermined(
    calls: tuple[SunlightCall, ...],
    needing: Iterable[SubjectRef],
    recorded: Collection[tuple[str, str]] = (),
) -> tuple[tuple[SunlightCall, ...], tuple[SubjectRef, ...]]:
    """*calls* less each ``established`` one that names no finding among
    *recorded*, and those of *needing* (the creatures whose roll turns on
    sunlight) then left without a call, in order. Pure: the caller obtains
    their determination (:func:`determined`)."""
    kept = tuple(
        call for call in calls if call.same_as is None or _key(call.same_as) in recorded
    )
    called = {_key(ref) for call in kept for ref in call.subjects}
    missing = tuple(ref for ref in needing if _key(ref) not in called)
    if not missing:
        # Nothing to recover: an unusable call on a creature sunlight does
        # not bear on is left for the ordinary checks.
        return calls, ()
    return kept, missing


def determined(
    calls: tuple[SunlightCall, ...],
    missing: tuple[SubjectRef, ...],
    answered: Iterable[SunlightCall],
    recorded: Collection[tuple[str, str]] = (),
) -> tuple[tuple[SunlightCall, ...], tuple[SubjectRef, ...]]:
    """*calls* with each of *answered*, the GameMaster's clarification, that
    covers creatures still *missing*, and whoever it leaves without a call
    (Owner ruling of 2026-12-06: an omitted determination is obtained, never
    left to stop play). An answer is taken when it names only creatures still
    missing, each once, and, if ``established``, a finding among *recorded*.
    Only the GameMaster's own ``ambiguous`` is settled by the coin: a
    creature still left is a failed clarification, the caller's to fail, and
    never an ambiguity inferred from a bad answer. Pure: no die here, so a
    persisted sequence carries the calls and a resumed Turn asks and flips
    nothing."""
    left = {_key(ref): ref for ref in missing}
    out = list(calls)
    for call in answered:
        keys = [_key(ref) for ref in call.subjects]
        if len(set(keys)) != len(keys) or not set(keys) <= left.keys():
            continue
        if call.same_as is not None and _key(call.same_as) not in recorded:
            continue
        out.append(call)
        for key in keys:
            del left[key]
    return tuple(out), tuple(left.values())


def _may_lapse(proposal: RollProposal) -> bool:
    """Whether *proposal* may resolve without rolling (a trigger not reached,
    a Cleave or follow-up not triggered), settling nothing."""
    return (
        proposal.reaction_to is not None
        or (proposal.weapon_attack is not None and proposal.weapon_attack.cleave)
        or (
            proposal.creature_attack is not None and proposal.creature_attack.follows_up
        )
    )


def recorded_before(
    proposals: Sequence[RollProposal],
    standing: Iterable[SubjectReference] | None,
    bearing: Callable[[SubjectRef], bool],
    pending: Mapping[int, Iterable[SubjectRef]] | None = None,
) -> list[frozenset[tuple[str, str]]]:
    """For each of a Turn's *proposals*, the creatures whose sunlight finding
    the tracked encounter is certain to record when that proposal resolves:
    what an ``established`` call there may name. *standing* are those it
    records as the Turn is read (``None``: no encounter is tracked). An
    entry adds its called combatants whose Initiative turns on sunlight
    (*bearing*), a later roll in a tracked fight those it calls; a start or
    an end drops what came before. *pending* are the creatures a proposal
    (by its place) still owes a call for and is being asked about: the Turn
    fails unless each is obtained, so they count as called there. Pure and
    dice-free."""
    known: set[tuple[str, str]] = {(r.kind, str(r.subject_id)) for r in standing or ()}
    tracked = standing is not None
    out: list[frozenset[tuple[str, str]]] = []
    for at, proposal in enumerate(proposals):
        out.append(frozenset(known))
        owed = {_key(ref) for ref in (pending or {}).get(at, ())}
        if proposal.operation == Operation.END_ENCOUNTER.value:
            known.clear()
            tracked = False
        elif proposal.encounter is not None:
            if proposal.operation != _JOIN:
                known.clear()
            tracked = True
            known |= {
                _key(ref)
                for call in proposal.encounter.sunlight
                for ref in call.subjects
                if bearing(ref)
            } | owed
        elif tracked and not _may_lapse(proposal):
            known |= owed | {
                _key(ref) for call in proposal.sunlight for ref in call.subjects
            }
    return out


def check_roll(
    calls: tuple[SunlightCall, ...],
    rollers: Collection[tuple[str, str]],
    needing: Iterable[SubjectRef],
    recorded: Collection[tuple[str, str]],
) -> None:
    """Check a later roll's own sunlight *calls* before any die, or refuse
    (typed): each names creatures that save or contest in the operation
    (*rollers*), each once; an ``established`` one names a finding among
    *recorded*; and every creature whose roll turns on sunlight (*needing*)
    has one."""
    called: set[tuple[str, str]] = set()
    for call in calls:
        for ref in call.subjects:
            if _key(ref) not in rollers or _key(ref) in called:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    "sunlight names a creature that makes a saving throw or a "
                    "contest check in this operation, in one call",
                )
            called.add(_key(ref))
        if call.same_as is not None and _key(call.same_as) not in recorded:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the encounter records no sunlight finding for "
                f"{call.same_as.kind} {call.same_as.subject_id}: determine the "
                "exposure from the conditions established",
            )
    for ref in needing:
        if _key(ref) not in called:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {ref.subject_id} makes this roll differently in "
                "sunlight: sunlight states whether it is in sunlight where and "
                "when it makes it",
            )


def settle_roll(
    calls: tuple[SunlightCall, ...],
    known: tuple[SunlightFinding, ...],
    dice: DiceService,
) -> tuple[SunlightFound, ...]:
    """A later roll's sunlight *calls* settled, a finding per creature named:
    the GameMaster's determination for where and when the roll is made; one
    fair hidden coin for each ``ambiguous`` call, drawn before the roll's
    own dice; the tracked encounter's finding (*known*) for an
    ``established`` one, coin included. Every refusal comes before the first
    coin."""
    recorded: dict[tuple[str, str], SunlightFinding] = {
        (f.subject.kind, str(f.subject.subject_id)): f for f in known
    }
    settled: list[tuple[bool, str, str] | None] = []
    for call in calls:
        if call.same_as is not None:
            prior = recorded.get(_key(call.same_as))
            if prior is None:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"the encounter records no sunlight finding for "
                    f"{call.same_as.kind} {call.same_as.subject_id}",
                )
            settled.append((prior.in_sunlight, prior.decided, prior.basis))
        elif call.exposure == "ambiguous":
            settled.append(None)
        else:
            settled.append((call.exposure == "sunlight", "gamemaster", call.basis))
    found: list[SunlightFound] = []
    for call, was in zip(calls, settled, strict=True):
        if was is None:
            was = (_coin(dice, call.subjects[0]).chosen == 1, "coin", call.basis)
        found += [
            SunlightFound.model_validate(
                {
                    "subject": ref,
                    "in_sunlight": was[0],
                    "decided": was[1],
                    "basis": was[2],
                }
            )
            for ref in call.subjects
        ]
    return tuple(found)


def lit(
    subjects: dict[tuple[str, str], TurnSubject],
    exposure: Mapping[tuple[str, str], bool],
) -> dict[tuple[str, str], TurnSubject]:
    """*subjects* with each creature of *exposure* under that determination
    (``TurnCreature.in_sunlight``), for the one operation it was made for."""
    if not exposure:
        return subjects
    out = dict(subjects)
    for key, value in exposure.items():
        creature = out.get(key)
        if isinstance(creature, TurnCreature):
            out[key] = replace(creature, in_sunlight=value)
    return out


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
        hidden=group.hidden,
    )


def roll_start(
    prepared: PreparedStart,
    dice: DiceService,
    document: TurnCoordination | None = None,
    hidden: bool = False,
) -> RolledStart:
    """Roll every group's Initiative and record the order: highest total
    first, ties in the GameMaster's tie order. A join ranks its arrivals
    among the combatants of *document*'s encounter, whose totals stand.
    Alert's swaps follow the last die (*hidden*: the start is hidden, so
    the Sojourner is never asked)."""
    rolls: list[tuple[InitiativeGroup, tuple[int, ...], int, int]] = []
    totals: dict[tuple[str, str], int] = {}
    encounter_id = uuid4()
    known: tuple[SunlightFinding, ...] = ()
    if prepared.joining:
        standing = document.encounter if document is not None else None
        if standing is None:
            raise _refuse(RefusalKind.MISSING_STATE, "no encounter is being tracked")
        encounter_id = standing.encounter_id
        known = standing.sunlight
        totals = {
            (e.subject.kind, str(e.subject.subject_id)): e.total for e in standing.order
        }
    # Each placed creature's creator, found before any coin or die: one
    # rolling now, or already in the order.
    counted = {*totals, *(_key(m) for g in prepared.groups for m in g.members)}
    creators: dict[tuple[str, str], tuple[str, str]] = {}
    for entry in prepared.placed:
        creator = next((k for k in counted if k[1] == str(entry.creator)), None)
        if creator is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {entry.member.subject_id} takes its turn on its "
                f"creator's count ({entry.source}), and its creator "
                f"{entry.creator} is not in the Initiative order",
            )
        creators[_key(entry.member)] = creator
    groups, found, coins = _settle(prepared, known, dice)
    bonuses: list[int] = []
    for group in groups:
        result = request(
            dice, group.expression, _described(group, prepared.certificate)
        )
        # A post-roll Reaction (Burst of Ingenuity: "adds 2 to the roll") is
        # on the result; a shared roll's members keep one total (:891).
        total = result.chosen + group.modifier + result.bonus
        rolls.append((group, result.raw_rolls, result.chosen, total))
        bonuses.append(result.bonus)
        for member in group.members:
            totals[_key(member)] = total
    # Before a placed creature takes its creator's count: the swapped one.
    swaps = alert.swap(prepared.swaps, totals, dice, hidden)
    for created, by in creators.items():
        totals[created] = totals[by]
    rank = {_key(r): i for i, r in enumerate(prepared.precedence)}
    # A creature that takes its turn immediately after its creator's goes
    # there whatever the tie order; those of one creator in the tie order.
    pairs = [(p.member, creators[_key(p.member)]) for p in prepared.placed if p.after]
    if prepared.joining and document is not None and document.encounter is not None:
        pairs += _pinned(document.encounter.order, prepared.standing)
    following: dict[tuple[str, str], list[SubjectRef]] = {}
    for member, by in sorted(pairs, key=lambda p: rank[_key(p[0])]):
        following.setdefault(by, []).append(member)
    behind = {_key(r) for refs in following.values() for r in refs}
    ordered: list[SubjectRef] = []
    for ref in sorted(
        (r for r in prepared.precedence if _key(r) not in behind),
        key=lambda r: (-totals[_key(r)], rank[_key(r)]),
    ):
        ordered += [ref, *following.get(_key(ref), ())]
    order = tuple(InitiativePlace(subject=r, total=totals[_key(r)]) for r in ordered)
    return RolledStart(
        prepared=prepared,
        encounter_id=encounter_id,
        rolls=tuple(rolls),
        order=order,
        sunlight=found,
        coins=coins,
        creators=tuple(creators.items()),
        reactions=tuple(bonuses),
        swaps=tuple(swaps),
    )


# --- combat entry (CRD Issue 15d) ---------------------------------------------


@dataclass(frozen=True)
class MapTokens:
    """The tokens of the map the GameMaster was shown this Turn (the story's
    active scene, as it truly is): the map's id, each token's ref, and the
    tokens it hides from the party (``hidden``, and not one of the party)."""

    map_id: UUID
    refs: Mapping[str, str]
    hidden: frozenset[str] = frozenset()


def _renamed(value: object, ids: Mapping[UUID, UUID]) -> object:
    """*value* with every creature :class:`SubjectRef` in it that names a
    placeholder of *ids* naming the minted id instead. Typed: only subject
    references are read, so a label, an item id or a character that happens
    to carry the same UUID is left alone."""
    if isinstance(value, SubjectRef):
        minted = ids.get(value.subject_id) if value.kind == "creature" else None
        return (
            value if minted is None else SubjectRef(kind="creature", subject_id=minted)
        )
    if isinstance(value, tuple):
        items = tuple(_renamed(v, ids) for v in value)
        return (
            items
            if any(a is not b for a, b in zip(items, value, strict=True))
            else value
        )
    if isinstance(value, BaseModel):
        changed = {}
        for name in type(value).model_fields:
            old = getattr(value, name)
            new = _renamed(old, ids)
            if new is not old:
                changed[name] = new
        return value.model_copy(update=changed) if changed else value
    return value


def _placed(
    selection: EncounterSelection,
    tokens: MapTokens | None,
    exists: Callable[[SubjectRef], bool],
) -> EncounterSelection:
    """*selection* with each of its token bindings checked against the map
    the GameMaster was shown and tied to that map, or a typed refusal. A
    token is named by its id, never matched by its label: two goblins the
    story calls the same are two tokens."""
    if tokens is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "no map is read this Turn, so no combatant can be a token on it; "
            "leave encounter.tokens out",
        )
    bound = tuple(b.subject for b in selection.tokens)
    _distinct(bound, "encounter.tokens")
    if len({b.token for b in selection.tokens}) != len(bound):
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "a token is named twice in encounter.tokens"
        )
    combatants = {_key(r) for r in selection.combatants}
    entering = {_key(n.subject) for n in selection.newcomers}
    for binding in selection.tokens:
        subject, token = binding.subject, binding.token
        if subject.kind != "creature" or _key(subject) not in combatants:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"token {token} is bound to a creature among the combatants",
            )
        ref = tokens.refs.get(token)
        if ref is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"the map has no token {token}"
            )
        if ref != f"{_STORY}{token}":
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"token {token} already stands for {ref}: name that combatant "
                "and leave the token out of encounter.tokens",
            )
        if f"creature:{subject.subject_id}" in tokens.refs.values():
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {subject.subject_id} already has a token on this map",
            )
        if _key(subject) not in entering and not exists(subject):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"creature {subject.subject_id} is neither a newcomer nor a "
                "creature of this story",
            )
    return selection.model_copy(
        update={
            "tokens": tuple(
                b.model_copy(update={"map_id": tokens.map_id}) for b in selection.tokens
            )
        }
    )


def _unseen(
    selection: EncounterSelection, tokens: MapTokens | None
) -> tuple[SubjectRef, ...]:
    """The combatants the map hides from the party: each one bound this Turn
    to a hidden token, or already standing on one."""
    if tokens is None:
        return ()
    standing = {tokens.refs[t] for t in tokens.hidden}
    bound = {_key(b.subject) for b in selection.tokens if b.token in tokens.hidden}
    return tuple(
        r
        for r in selection.combatants
        if _key(r) in bound or f"{r.kind}:{r.subject_id}" in standing
    )


def mint(
    proposals: list[RollProposal],
    turn_id: UUID,
    exists: Callable[[SubjectRef], bool],
    tokens: MapTokens | None = None,
) -> list[RollProposal]:
    """*proposals* with each newcomer's placeholder replaced, in every
    subject reference of the Turn that names it, by the individual's
    permanent id. Code mints the id (from the Turn and the placeholder), so
    a model-chosen value never becomes an identity, and the same Turn always
    mints the same one. *exists* says whether a reference already names a
    subject of the story: such an individual has an instance and is reused,
    never made again.

    Each combatant the selection says is a story-placed token (*tokens*: the
    map shown this Turn) is checked and tied to that map here too, so a
    persisted sequence prepares the same Turn again. So is who the map hides
    from the party: the selection's ``unseen`` is set from *tokens* alone,
    and an entry in which nobody is seen is made hidden whatever visibility
    was proposed."""
    ids: dict[UUID, UUID] = {}
    for proposal in proposals:
        for new in proposal.encounter.newcomers if proposal.encounter else ():
            placeholder = new.subject
            if placeholder.kind != "creature":
                raise _refuse(RefusalKind.INVALID_SELECTION, "a newcomer is a creature")
            if exists(placeholder):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"creature {placeholder.subject_id} already has a mechanical "
                    "instance: name it as a combatant, not as a newcomer",
                )
            ids[placeholder.subject_id] = uuid5(turn_id, str(placeholder.subject_id))
    out = []
    for proposal in proposals:
        renamed = _renamed(proposal, ids)
        assert isinstance(renamed, RollProposal)
        selection = renamed.encounter
        if selection is not None:
            if selection.tokens:
                selection = _placed(selection, tokens, exists)
            unseen = _unseen(selection, tokens)
            update: dict[str, object] = {
                "encounter": selection.model_copy(update={"unseen": unseen})
            }
            if len(unseen) == len(selection.combatants):
                update["visibility"] = RollVisibility.HIDDEN
            renamed = renamed.model_copy(update=update)
        out.append(renamed)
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
    Hit Points, unharmed, no limited use spent, with nothing else recorded.
    Refuses (typed) a stat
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
        # Recorded, none spent: a fresh stat block has every printed use (#231).
        usage_counters=(),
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


def entering(
    records: Iterable[ResolvedAdjudicationRecord], subjects: Iterable[object]
) -> dict[UUID, TurnCreature]:
    """Each newcomer (an unstored instance) that the delivered *records* put
    in the Initiative order, by id: :func:`admit` creates them."""
    placed = {
        place.subject.subject_id
        for record in records
        if record.encounter_event is not None
        for place in record.encounter_event.order
    }
    return {
        s.subject_id: s
        for s in subjects
        if isinstance(s, TurnCreature)
        and s.stored.revision == 0
        and s.subject_id in placed
    }


def admit(
    session: Session,
    story_id: UUID,
    records: Iterable[ResolvedAdjudicationRecord],
    subjects: Iterable[object],
    *,
    now: str,
    effects: Iterable[SheetEffect] = (),
) -> None:
    """Create, in the delivered Turn's transaction, the instance of every
    newcomer that the delivered *records* put in the Initiative order,
    through the 2b state service under the id the Turn named. A newcomer
    whose operation is not delivered yet (a paused Turn) is left unmade.
    *effects*: the Turn's effects; those addressed to a newcomer (#231 M1:
    a Reaction it took on its own entry spends a use) are applied to the
    state it is created with, since it has no stored row to update yet.
    Raises when the instance exists or the story's binding moved since the
    stat block was read, so the whole Turn rolls back."""
    from afterworlds.services.dnd5e_state.effects import apply_effects

    records = list(records)
    effects = tuple(effects)
    for subject in entering(records, subjects).values():
        stored = subject.stored
        own = tuple(
            e
            for e in effects
            if e.subject_kind == "creature" and e.subject_id == subject.subject_id
        )
        created = state_service.create_creature(
            session,
            story_id,
            stored.display_name,
            stored.binding.package_uuid,
            apply_effects(stored.state, own) if own else stored.state,
            now=now,
            creature_id=stored.creature_id,
        )
        if created.binding != stored.binding:
            raise StaleRevisionError(
                f"the story's Rules Package binding moved after creature "
                f"{stored.creature_id}'s stat block was read; its entry cannot "
                "commit"
            )


def bind(
    session: Session,
    story_id: UUID,
    records: Iterable[ResolvedAdjudicationRecord],
    *,
    now: datetime,
    turn_id: UUID,
    node_id: UUID | None = None,
) -> None:
    """Make, in the delivered Turn's transaction and after its own map
    updates, each story-placed token the delivered *records* bind stand for
    its combatant: the token's ref becomes the creature's, and its place,
    side and hidden flag stay as they are. A compare-and-swap on the map the
    binding was checked against: raises ``UpdateRefused`` when that map is
    not this story's, the token is gone or already stands for someone, or
    the creature already has a token there, so the whole Turn rolls back
    and the instance :func:`admit` created goes with it."""
    by_map: dict[UUID, list[TokenBinding]] = {}
    for record in records:
        for binding in record.tokens_bound:
            if binding.map_id is None:
                raise UpdateRefused(f"token {binding.token} was bound to no map")
            by_map.setdefault(binding.map_id, []).append(binding)
    for map_id, bindings in by_map.items():
        row = session.get(SpatialMapORM, str(map_id))
        if row is None or row.story_id != str(story_id):
            raise UpdateRefused(f"map {map_id} is not this story's")
        base = row.revision
        map_store.stage_revision(
            session,
            map_id=map_id,
            updates=[
                RebindToken(
                    base_revision=base,
                    token_id=b.token,
                    was=f"{_STORY}{b.token}",
                    ref=f"creature:{b.subject.subject_id}",
                )
                for b in bindings
            ],
            base_revision=base,
            now=now,
            turn_id=turn_id,
            node_id=node_id,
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
            sunlight=findings(event.sunlight),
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
            findings(event.sunlight),
        )
    assert event.subject is not None
    return leave(document, _reference(event.subject))


def findings(found: Iterable[SunlightFound]) -> tuple[SunlightFinding, ...]:
    """*found* as the coordination document records them."""
    return tuple(
        SunlightFinding(
            subject=_reference(f.subject),
            in_sunlight=f.in_sunlight,
            decided=f.decided,
            basis=f.basis,
        )
        for f in found
    )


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
    place.

    Either way an ``established`` sunlight call must name a combatant whose
    finding the tracked encounter records; a start has none to name."""
    recorded = {
        f.subject for f in (document.encounter.sunlight if document.encounter else ())
    }
    for call in selection.sunlight:
        if call.same_as is not None and _reference(call.same_as) not in recorded:
            raise EdgeRefused(
                f"the encounter records no sunlight finding for {call.same_as.kind} "
                f"{call.same_as.subject_id}: determine the exposure from the "
                "conditions established"
            )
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
