"""Post-roll Reaction choices: take or decline, then resolve. CRD Issue 15d
(#231 M1; ADR-015b Group 3 post-roll amendment, 15b-35, 15b-39, 15b-44).

A creature's Reaction can answer a roll once it shows. The first entry is a
Sphinx of Wonder's Burst of Ingenuity (``monsters-A-Z.md``:15976): "The
sphinx or another creature within 30 feet makes an ability check or a saving
throw. *Response:* The sphinx adds 2 to the roll."

The choice sits in the shared dice path (:class:`.steps.SequenceDice`). It is
asked after the roller's own rerolls settle and before any caller uses the
die, so the controller decides on the die that stands. Nothing is spent
before the choice, and a decline spends nothing.

* **Who chooses** (:func:`controller`). A summoned creature's Reaction (a
  familiar's, Pact of the Chain's included) is its recorded controlling
  character's, asked of the Sojourner as an ordinary pending decision when
  that character is the one whose session this is; any other recorded
  controller refuses. An unsummoned creature's choice is the GameMaster's.
  It is asked in the same adjudication (15b-44) and never offered to the
  Sojourner.
* **What it does.** The amount reaches the roll's total through
  :attr:`.DiceResult.bonus`. The die, its faces and natural outcomes are
  unchanged.
* **What it spends.** Every take is on the record's ``reactions_taken``. In
  a tracked fight, a holder in the Initiative order has its Reaction
  committed with the Turn; otherwise no Reaction is tracked (15b-48), but a
  later roll of the same Turn still sees it spent. One printed daily use is
  also spent, as a ``usage_counter`` effect.

**Authority** (:func:`executable`). The response is read only from the
holder's own bound, certified template: a typed C27 fact of the asked kind
(``creature_roll_bonus_reaction`` for Burst, ``creature_hit_armor_class_reaction``
for Parry), checked field by field. No code table and no template key alone
executes anything. On a release without the family (recorded C26) there is no
response, so every roll a responder could answer keeps its precise refusal
(:mod:`.burst`, :mod:`.hit_reactions`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    CreatureEntryUsageFact,
    CreatureHitArmorClassReactionFact,
    CreatureRollBonusReactionFact,
    EntrySection,
    RangeClass,
    RecordKind,
    RollContext,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import SheetEffect
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind

if TYPE_CHECKING:
    from afterworlds.services.dnd5e_state.turn import TurnCreature

__all__ = [
    "DECLINE",
    "ROLL_PURPOSES",
    "Answering",
    "Kind",
    "Responder",
    "Response",
    "Taken",
    "controller",
    "executable",
    "gamemaster_prompt",
    "option_id",
    "player_prompt",
    "question",
    "responder",
]

#: The option that declines every responder of a question.
DECLINE = "decline"
#: Rolls whose totals read :attr:`.DiceResult.bonus` (``checks.RolledCheck``,
#: ``saves.RolledSave``, ``contests.roll``). A contest's check is
#: ``CONTESTED`` (an ability check, ``play.d20_tests/contest``); Initiative is
#: an ``ABILITY_CHECK``. Which operations may bind a responder at all is the
#: service's ``_ANSWERABLE``.
ROLL_PURPOSES = frozenset(
    {
        RollPurpose.ABILITY_CHECK,
        RollPurpose.SKILL_CHECK,
        RollPurpose.CONTESTED,
        RollPurpose.SAVING_THROW,
    }
)
#: ``roll_bonus``: added to a check or save once it shows (Burst);
#: ``ac_bonus``: added to AC against one attack that hit (Parry).
Kind = Literal["roll_bonus", "ac_bonus"]
#: The schema-39 (C27) fact each kind reads.
_FACT: dict[str, type[object]] = {
    "roll_bonus": CreatureRollBonusReactionFact,
    "ac_bonus": CreatureHitArmorClassReactionFact,
}
_KINDS: tuple[Kind, ...] = ("roll_bonus", "ac_bonus")
_CONTEXT_PURPOSES: dict[RollContext, frozenset[RollPurpose]] = {
    RollContext.ABILITY_CHECK: frozenset(
        {RollPurpose.ABILITY_CHECK, RollPurpose.SKILL_CHECK, RollPurpose.CONTESTED}
    ),
    RollContext.SAVING_THROW: frozenset({RollPurpose.SAVING_THROW}),
    RollContext.D20_TEST: ROLL_PURPOSES,
}


@dataclass(frozen=True)
class Response:
    """A Reaction's response, as the holder's bound typed fact states it."""

    template: str
    entry: str
    amount: int
    kind: Kind = "roll_bonus"
    #: ``roll_bonus``: the rolls it may answer (within :data:`ROLL_PURPOSES`).
    purposes: frozenset[RollPurpose] = ROLL_PURPOSES
    #: ``roll_bonus``: others' rolls within this many feet of the holder are
    #: answered too; ``None``: its own rolls only.
    within_ft: int | None = None
    #: ``ac_bonus``: the attack roll it answers, and whether the holder must
    #: hold a weapon (a GameMaster's stated fact, never inferred).
    range_class: RangeClass | None = None
    requires_holding_weapon: bool | None = None

    @property
    def source_ref(self) -> str:
        return f"{self.template}/{self.entry}"


def _bad(template: str, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(RefusalKind.MISSING_AUTHORITY, f"{template}: {detail}")


def _count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def executable(holder: TurnCreature, kind: Kind | None = None) -> Response | None:
    """*holder*'s response (of *kind*, or the one it states) from its own
    bound typed authority, or ``None`` where its release states none (the
    hold stands). A holder stating both kinds refuses unless *kind* is given.

    The template is certified under the holder's binding (an override that
    touched it refuses). The fact must be held directly on one component,
    from the source (spans, no override), in the ``reaction`` section, with
    every field well formed; a ``roll_bonus`` fact must sit beside its
    entry's usage. Anything else refuses: no partial reading executes."""
    if kind is not None:
        return _executable(holder, kind)
    found = [r for k in _KINDS if (r := _executable(holder, k)) is not None]
    if len(found) > 1:
        raise _bad(found[0].template, "two Reaction responses; name the kind")
    return found[0] if found else None


def _executable(holder: TurnCreature, kind: Kind) -> Response | None:
    from afterworlds.pipeline.rpg.defense import template as certified

    index = holder.index
    record = (
        None if index is None else index.record(holder.stored.state.template_record_key)
    )
    if record is None:
        return None
    cls = _FACT[kind]
    found = [
        (c, f) for c in record.components for f in c.facts if isinstance(f.fact, cls)
    ]
    if not found:
        return None
    template = certified(holder)  # the bound template, unoverridden
    assert index is not None  # noqa: S101 - record was read from it
    if index.kind(template) is not RecordKind.CREATURE:
        raise _bad(template, "a creature Reaction on a record that is no creature")
    if len(found) != 1:
        raise _bad(template, f"{len(found)} {cls.__name__} facts")
    [(component, held)] = found
    fact = held.fact
    assert isinstance(  # noqa: S101 - found by class
        fact, (CreatureRollBonusReactionFact, CreatureHitArmorClassReactionFact)
    )
    entry = fact.entry
    if (
        held.option_key is not None
        or not held.span_ids
        or held.supplied_by_override_id is not None
        or not entry
        or fact.section is not EntrySection.REACTION
    ):
        raise _bad(template, f"{cls.__name__} is not a sourced Reaction entry")
    # The release validated these; a reading that would execute wrongly on a
    # malformed fact still refuses here.
    if isinstance(fact, CreatureHitArmorClassReactionFact):
        if not (
            _count(fact.armor_class_bonus)
            and isinstance(fact.range_class, RangeClass)
            and isinstance(fact.requires_holding_weapon, bool)
        ):
            raise _bad(template, f"{entry}'s response is malformed")
        return Response(
            template,
            entry,
            fact.armor_class_bonus,
            kind=kind,
            purposes=frozenset(),
            range_class=fact.range_class,
            requires_holding_weapon=fact.requires_holding_weapon,
        )
    rolls, within = fact.rolls, fact.also_others_within_ft
    if not (
        _count(fact.bonus)
        and isinstance(rolls, tuple)
        and rolls
        and all(isinstance(r, RollContext) for r in rolls)
        and (within is None or _count(within))
    ):
        raise _bad(template, f"{entry}'s response is malformed")
    amount = fact.bonus
    if not any(
        isinstance(f.fact, CreatureEntryUsageFact)
        and f.fact.entry == entry
        and f.fact.section is EntrySection.REACTION
        for f in component.facts
    ):
        raise _bad(template, f"{entry}'s uses are not stated beside it")
    purposes = frozenset().union(
        *(_CONTEXT_PURPOSES.get(r, frozenset()) for r in rolls)
    )
    return Response(
        template,
        entry,
        amount,
        kind=kind,
        purposes=purposes & ROLL_PURPOSES,
        within_ft=within,
    )


def _owner(holder: TurnCreature) -> UUID | None | Literal[False]:
    """Who controls *holder*: ``False`` for no summon (the GameMaster's), else
    its recorded controller or, for a familiar only (Find Familiar; Pact of
    the Chain names the same record), unset, its summoner (``None``: none
    recorded). Another summon's control is never assumed from who summoned
    it."""
    from afterworlds.pipeline.rpg import familiars

    summon = holder.stored.state.summon
    if summon is None:
        return False
    if summon.controller_subject is not None or not familiars.is_familiar(holder):
        return summon.controller_subject
    return summon.summoner_subject


def controller(holder: TurnCreature, actor_id: UUID) -> tuple[str, str] | None:
    """Who chooses *holder*'s Reaction: ``("character", id)`` for a summoned
    creature (a familiar, Pact of the Chain's included) controlled by the
    acting character (the Sojourner's), ``None`` for an unsummoned creature
    (the GameMaster's). A summon controlled by anyone else, or by no one
    recorded, raises: whose choice it is cannot be told, so it is not
    guessed either way."""
    owner = _owner(holder)
    if owner is False:
        return None
    if owner is None or owner != actor_id:
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "a summoned creature's Reaction can change this roll, and only the "
            "acting Sojourner's own summon can be asked",
        )
    return ("character", str(actor_id))


@dataclass(frozen=True)
class Responder:
    """One holder able to answer this operation's rolls, bound before its
    dice: the rollers it may answer (its own rolls, or those the GameMaster
    placed in its range), its chooser, and what a take spends."""

    holder: tuple[str, str]
    name: str
    response: Response
    rollers: frozenset[tuple[str, str]]
    #: ``("character", id)`` (the Sojourner's), or ``None`` (the GameMaster).
    chooser: tuple[str, str] | None
    #: Daily uses left (``None``: not limited).
    left: int | None
    #: The ``usage_counter`` effect a take applies (empty: not limited).
    spend: tuple[SheetEffect, ...]

    def answers(self, purpose: RollPurpose, roller: tuple[str, str]) -> bool:
        r = self.response
        return (
            r.kind == "roll_bonus"
            and purpose in ROLL_PURPOSES & r.purposes
            and roller in self.rollers
            and (roller == self.holder or r.within_ft is not None)
        )


@dataclass(frozen=True)
class Answering:
    """What the preflight settled for one operation, before any die: this
    holder may answer these rollers' rolls, and who chooses."""

    holder: tuple[str, str]
    rollers: frozenset[tuple[str, str]]
    chooser: tuple[str, str] | None
    #: ``None``: the one kind the holder states.
    kind: Kind | None = None
    #: *rollers* are exactly those the GameMaster placed in its range per
    #: roller (a save effect's ``reaction_coverage``), its own roll beside.
    per_roller: bool = False


def responder(holder: TurnCreature, plan: Answering) -> Responder:
    """*plan*'s responder, from *holder* as the operation resolves against
    it: the response, its chooser, uses left and the counter a take sets are
    read now, so an earlier operation's spend counts and a plan gone stale
    (another holder, its response or controller changed) refuses."""
    from afterworlds.pipeline.rpg import creature_effects

    if plan.holder != ("creature", str(holder.subject_id)):
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION, "a Reaction was bound to another holder"
        )
    response = executable(holder, plan.kind)
    if response is None:
        raise AdjudicationRefusal(
            RefusalKind.MISSING_AUTHORITY,
            "the bound rules no longer state this Reaction's response",
        )
    others = plan.rollers - {plan.holder}
    if (
        response.kind == "roll_bonus"
        and not plan.per_roller
        and others
        and (len(others) > 1 or plan.holder in plan.rollers)
    ):
        # "another creature within 30 feet": ``auras_in_range`` names the
        # holder once per operation when it meets any test, its own roll
        # included (rpg_adjudication.md), so beside its own roll or with
        # several other rollers it does not say which other one is in range
        # (a save effect's ``reaction_coverage`` does: ``per_roller``).
        raise AdjudicationRefusal(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "which of this operation's rollers a Reaction is in range of is not "
            "stated per roller",
        )
    owner = _owner(holder)
    now = None if owner is False else ("character", str(owner))
    if owner is None or now != plan.chooser:
        raise AdjudicationRefusal(
            RefusalKind.INVALID_SELECTION,
            "whose choice this Reaction is changed since it was bound",
        )
    usage = creature_effects.usable(holder, response.entry)
    left = creature_effects.remaining(holder, response.entry)
    return Responder(
        holder=plan.holder,
        name=holder.stored.display_name,
        response=response,
        rollers=plan.rollers,
        chooser=plan.chooser,
        left=left,
        spend=creature_effects.spend(holder, response.entry, usage),
    )


@dataclass(frozen=True)
class Taken:
    """A take, carried by its operation's record."""

    responder: Responder
    die: int
    amount: int


def option_id(responder: Responder) -> str:
    return f"take:{responder.holder[1]}"


def _uses(responder: Responder) -> str:
    left = responder.left
    return "" if left is None else f" ({left} of its daily uses left)"


def player_prompt(responder: Responder, label: str, faces: tuple[int, ...]) -> str:
    """The Sojourner's question: the faces and the roll's own label only,
    never a target, a total or a hidden modifier."""
    shown = ", ".join(str(f) for f in faces)
    r = responder.response
    return (
        f"{label}: the d20 shows {shown}. {responder.name} can use its Reaction"
        f" ({r.entry}){_uses(responder)} to add {r.amount} to the roll."
    )


def question(
    responder: Responder,
    label: str,
    roller: tuple[str, str],
    faces: tuple[int, ...],
    total: int,
    dc: int | None,
) -> dict[str, object]:
    """The GameMaster's question as the engine's facts
    (``caller.ReactionQuestion`` less its number): a roll bonus, so no
    weapons are listed."""
    r = responder.response
    return {
        "holder": {"kind": responder.holder[0], "id": responder.holder[1]},
        "reaction": r.entry,
        "response": "roll_bonus",
        "amount": r.amount,
        "roll": {
            "label": label,
            "roller": {"kind": roller[0], "id": roller[1]},
            "d20": list(faces),
            "total": total,
            "dc": dc,
            "total_if_taken": total + r.amount,
            "uses_left": responder.left,
        },
        "weapons": None,
    }


def gamemaster_prompt(
    responder: Responder,
    label: str,
    roller: tuple[str, str],
    faces: tuple[int, ...],
    total: int,
    dc: int | None,
) -> str:
    """The GameMaster's question, with what decides it: the total and the
    DC, which never reach the Sojourner."""
    r = responder.response
    shown = ", ".join(str(f) for f in faces)
    after = total + r.amount
    if dc is None:
        verdict = "no DC is stated"
    else:
        now = "succeeds" if total >= dc else "fails"
        then = "succeeds" if after >= dc else "fails"
        verdict = f"against DC {dc} it {now} as rolled and {then} with the bonus"
    return (
        f"{label} by {roller[0]} {roller[1]}: d20 {shown}, total {total}; "
        f"{verdict}. {responder.name} ({responder.holder[0]} "
        f"{responder.holder[1]}) can take its Reaction, {r.entry}{_uses(responder)},"
        f" to add {r.amount} (total {after})."
    )
