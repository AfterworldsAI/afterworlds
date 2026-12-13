"""Action accounting for admitted operations — CRD Issue 15c.

Each operation names the action instance it uses: the turn's one action, its
one Bonus Action, an attack roll the Attack action allows, a Light extra
attack, a Loading weapon's one piece per activation, and once-per-turn
features (Cleave, Nick, Multiattack). :func:`costs` derives those uses from
typed source authority and the actor's current turn; the service consumes them
in order on the coordination document before any die, and records each as a
``use`` event in the delivered transaction (contract G1). Consumption lasts
until the subject's next explicit ``begin_turn`` edge.

Source authority, each typed: ``glossary.attack/attack_roll`` (the Attack
action allows one attack roll), ``play.actions/one_bonus_action``, Light's
``light_extra_attack``, Nick's ``mastery_effect`` (``attack_action`` cost,
once per turn) and Loading's ``ammunition_per_activation``. The turn's one
action (``glossary.action/action``) is a prose universal procedure certified
with the operation.

Not executable, each refused before any die: a further attack roll in one
Attack action (Extra Attack is prose-bound in the accepted authority:
``missing_authority``); reactions, whose triggers are not validated; and any
second use of a once-per-turn slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from afterworlds.ingestion.mechanical.representation import (
    ActionAllowanceFact,
    ActionCost,
    AmmunitionPerActivationFact,
    EntrySection,
    GrantedActivity,
    LightExtraAttackFact,
    MasteryCost,
    MasteryEffectFact,
    WeaponMastery,
    WeaponMasteryFact,
    WeaponProperty,
    WeaponPropertyFact,
)
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.grants import weapon_mastery
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "ACTION",
    "BONUS_ACTION",
    "DASHED",
    "DISENGAGED",
    "Use",
    "costs",
    "move_benefits",
]

ACTION = "glossary.action/action"
BONUS_ACTION = "play.actions/one_bonus_action"
ATTACK_ROLL = "glossary.attack/attack_roll"
LIGHT = "equipment.weapons.light/light"
NICK = "equipment.weapons.nick/nick"
LOADING = "equipment.weapons.loading/loading"
CLEAVE = "equipment.weapons.cleave/cleave"
#: A creature that took the Dash or Disengage action keeps its benefit for
#: the rest of its turn (``glossary.dash``: "for the current turn";
#: ``glossary.disengage``: "for the rest of the current turn"). Recorded as a
#: once-per-turn use beside the action it took, so a later leg of its
#: movement, in this Turn or a later one, walks with it (issue #211 M2b3c1).
DASHED = "glossary.dash/dash"
DISENGAGED = "glossary.disengage/disengage"


@dataclass(frozen=True)
class Use:
    """One use of an action instance or once-per-turn slot, by a subject."""

    by: SubjectReference
    key: str


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _ref(subject: TurnSubject) -> SubjectReference:
    kind: Literal["character", "creature"] = (
        "creature" if isinstance(subject, TurnCreature) else "character"
    )
    return SubjectReference(kind=kind, subject_id=subject.subject_id)


def _used(document: TurnCoordination, by: SubjectReference) -> list[str]:
    active = document.active
    if active is None:
        return []
    return [
        u.key
        for u in document.uses
        if u.subject == by and u.instance == active.instance
    ]


def _weapon(actor: TurnCharacter, item_id: object) -> tuple[str, set[WeaponProperty]]:
    assert actor.index is not None
    item = next((i for i in actor.items if i.item_id == item_id), None)
    if item is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the attacker holds no such weapon")
    props = {
        f.weapon_property
        for f in facts_of(actor.index, item.record_key)
        if isinstance(f, WeaponPropertyFact)
    }
    return item.record_key, props


def _one[T](actor: TurnCharacter, record: str, family: type[T]) -> T:
    assert actor.index is not None
    found = [f for f in facts_of(actor.index, record) if isinstance(f, family)]
    if len(found) != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{record} is not typed")
    return found[0]


def _attack_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    sel = proposal.weapon_attack
    assert sel is not None and actor.index is not None
    me = _ref(actor)
    used = _used(document, me)
    record, props = _weapon(actor, sel.weapon_item_id)
    if sel.cleave:
        return [Use(me, CLEAVE)]
    rolls = [k for k in used if k.startswith(f"{ATTACK_ROLL}#")]
    if sel.extra is None:
        allowance = _one(actor, "glossary.attack", ActionAllowanceFact)
        if allowance.activity is not GrantedActivity.ATTACK_ROLL:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "the Attack action is untyped")
        if len(rolls) >= allowance.count:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"the Attack action allows {allowance.count} attack roll; a further "
                "one needs Extra Attack, which the accepted authority states only in "
                "prose",
            )
        # The weapon record and the individual item: Light needs a different
        # weapon, not a different kind (two Daggers are two weapons).
        uses = [
            Use(me, ACTION),
            Use(me, f"{ATTACK_ROLL}#1:{record}:{sel.weapon_item_id}"),
        ]
        activation = ActionCost.ACTION
    else:
        light = _one(actor, "equipment.weapons.light", LightExtraAttackFact)
        first = [k.split(":")[1:] for k in rolls]  # [record, item id]
        if not first:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Light's extra attack follows an Attack action attack this turn",
            )
        first_props = {
            f.weapon_property
            for f in facts_of(actor.index, first[0][0])
            if isinstance(f, WeaponPropertyFact)
        }
        if (
            WeaponProperty.LIGHT not in first_props
            or WeaponProperty.LIGHT not in props
            or len(first[0]) != 2
            or first[0][1] == str(sel.weapon_item_id)
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Light's extra attack is made with a different Light weapon after "
                "an attack with a Light weapon",
            )
        uses = [Use(me, LIGHT)]
        if sel.extra == "light":
            if light.cost is not ActionCost.BONUS_ACTION:
                raise _refuse(RefusalKind.MISSING_AUTHORITY, "Light's cost is untyped")
            bonus = _one(actor, "play.actions", ActionAllowanceFact)
            if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
                raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
            uses.append(Use(me, BONUS_ACTION))
            activation = ActionCost.BONUS_ACTION
        else:  # Nick: part of the Attack action, once per turn
            printed = [
                f
                for f in facts_of(actor.index, record)
                if isinstance(f, WeaponMasteryFact)
            ]
            nick = _one(actor, "equipment.weapons.nick", MasteryEffectFact)
            if (
                len(printed) != 1
                or printed[0].mastery is not WeaponMastery.NICK
                or nick.cost is not MasteryCost.ATTACK_ACTION
                or not weapon_mastery(actor.index, actor.stored.state, record, None)
            ):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"the wielder can't use Nick with {record}",
                )
            uses.append(Use(me, NICK))
            activation = ActionCost.ACTION
    if WeaponProperty.LOADING in props:
        loading = _one(actor, "equipment.weapons.loading", AmmunitionPerActivationFact)
        if activation not in loading.per or loading.maximum != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "Loading is untyped")
        uses.append(Use(me, f"{LOADING}:{activation.value}:{record}"))
    return uses


def _section_costs(by: SubjectReference, section: EntrySection) -> list[Use]:
    if section is EntrySection.ACTION:
        return [Use(by, ACTION)]
    if section is EntrySection.BONUS_ACTION:
        return [Use(by, BONUS_ACTION)]
    raise _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"a {section.value} entry's trigger and timing are not executable here",
    )


def _contest_costs(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination,
) -> list[Use]:
    """A contest's action (ADR-015b Group 17, accepted Action cost): outside
    an active turn no per-turn use; in one, the initiator's one action when
    it is the active subject and can act, else a refusal (an off-turn effort
    would need a Reaction or a Readied action, neither executable). The
    resisting check costs nothing and spends no Reaction."""
    sel = proposal.contest
    assert sel is not None
    active = document.active
    if active is None:
        return []
    ref = sel.initiator.subject
    initiator = SubjectReference(kind=ref.kind, subject_id=ref.subject_id)
    if active.subject != initiator:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the contest's initiator is not the active turn's subject; an "
            "off-turn effort would need a Reaction or a Readied action, which "
            "are not executable",
        )
    subject = (
        actor
        if ref.kind == "character" and ref.subject_id == actor.subject_id
        else subjects.get((ref.kind, str(ref.subject_id)))
    )
    if subject is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the initiator was not read")
    from afterworlds.pipeline.rpg.conditions import cannot_act

    blocked = cannot_act(subject)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the initiator cannot take actions ({blocked})",
        )
    return [Use(initiator, ACTION)]


def costs(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination,
    *,
    in_multiattack: bool = False,
    opens_multiattack: str | None = None,
) -> list[Use]:
    """The uses *proposal* takes, in order, given the coordination so far."""
    operation = proposal.operation
    if operation == Operation.WEAPON_ATTACK.value:
        if proposal.reaction_to is not None:
            # The Sojourner's Opportunity Attack (issue #211 M2b3c2) spends
            # their Reaction, which the coordination records, not an action
            # or one of the Attack action's attacks.
            return []
        from afterworlds.pipeline.rpg import rage

        # Before any die, with the turn known: Rage's extension window.
        rage.require_enemy_fact(proposal, actor, document)
        return _attack_costs(proposal, actor, document)
    if operation == Operation.STABILIZE.value:
        return [Use(_ref(actor), ACTION)]  # the Help action's first aid
    if operation == Operation.CONTEST.value:
        return _contest_costs(proposal, actor, subjects, document)
    if operation == Operation.CREATURE_ATTACK.value:
        sel = proposal.creature_attack
        assert sel is not None
        by = SubjectReference(kind="creature", subject_id=sel.attacker.subject_id)
        if proposal.reaction_to is not None:
            # An Opportunity Attack spends the reactor's Reaction, which the
            # coordination records (issue #211 M2b), not an action.
            return []
        if sel.follows_up:
            # Part of the hit it follows (validated adjacent to it).
            return []
        if in_multiattack:
            if opens_multiattack is None:
                return []
            return [Use(by, ACTION), Use(by, opens_multiattack)]
        from afterworlds.pipeline.rpg.creature_attacks import _attack_fact

        attacker = subjects.get((sel.attacker.kind, str(sel.attacker.subject_id)))
        if not isinstance(attacker, TurnCreature):
            raise _refuse(RefusalKind.MISSING_STATE, "the attacker was not read")
        return _section_costs(by, _attack_fact(attacker, sel.entry).section)
    if operation == Operation.CREATURE_SAVE_EFFECT.value:
        area = proposal.creature_save_effect
        assert area is not None
        by = SubjectReference(kind="creature", subject_id=area.source.subject_id)
        from afterworlds.pipeline.rpg.creature_effects import _fact

        if area.follows_move:
            # Part of the committed move before it, which spent the entry's
            # action (issue #211 M2c3).
            return []
        source = subjects.get((area.source.kind, str(area.source.subject_id)))
        if not isinstance(source, TurnCreature):
            raise _refuse(RefusalKind.MISSING_STATE, "the source was not read")
        return _section_costs(by, _fact(source, area.entry).section)
    if operation == Operation.CREATURE_MOVE.value:
        return _move_costs(proposal, subjects, document)
    if operation == Operation.READY.value:
        return _ready_costs(proposal, actor, subjects, document)
    if operation == Operation.RAGE.value:
        return _rage_costs(proposal, actor, document)
    if operation == Operation.REST.value:
        # Rolling Initiative interrupts a rest (``glossary.short_rest``
        # /interruptions); one is not finished in combat or on a turn. An
        # interruption the application recorded is settled whenever: what it
        # earned is the character's from that moment, before its first turn.
        # The resting subject: the creature the GameMaster names, or the actor.
        named = proposal.subject
        resting = (
            subjects.get((named.kind, str(named.subject_id)))
            if named is not None
            else actor
        )
        anchors = resting.stored.state.rest_anchors if resting is not None else None
        episode = anchors.episode if anchors is not None else None
        settling = (
            proposal.rest_step == "interrupt"
            and episode is not None
            and episode.stopped_by is not None
        )
        if not settling and (
            document.encounter is not None or document.active is not None
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a rest is taken outside combat and outside any turn; only an "
                "interruption the application recorded is settled there",
            )
        return []
    # A readied door response spends the Reaction, which the coordination
    # records (issue #211 M2c), not an action.
    return []


def _ready_costs(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination,
) -> list[Use]:
    """Readying (issue #211 M2c, ``glossary.ready``): the holder's action,
    on its own active turn, when it can take actions. The holder is the
    creature the Ready names, or else the acting character."""
    holder = None if proposal.ready is None else proposal.ready.holder
    subject: TurnSubject | None = actor
    if holder is not None:
        subject = subjects.get((holder.kind, str(holder.subject_id)))
        if subject is None:
            raise _refuse(RefusalKind.MISSING_STATE, "the Ready's holder was not read")
    assert subject is not None  # noqa: S101 — the actor, or read above
    by = _ref(subject)
    noun = "character" if holder is None else "creature"
    active = document.active
    if active is None or active.subject != by:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a {noun} readies an action with its own action, on its turn",
        )
    from afterworlds.pipeline.rpg.conditions import cannot_act

    blocked = cannot_act(subject)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the {noun} cannot take actions ({blocked})",
        )
    return [Use(by, ACTION)]


def _rage_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    """Entering or extending Rage (CRD Issue 15d): the acting character's
    one Bonus Action, on its own turn. Outside initiative that turn is one
    the GameMaster began. An extension is taken on a turn after the one the
    Rage was entered or last extended in. Attesting its elapsed time spends
    nothing and needs no turn: game time passes outside turns too. Changing
    the standing extension election (``elect``) is the player's choice, not
    an action: it spends nothing, on any turn."""
    from afterworlds.pipeline.rpg import rage

    if proposal.rage in ("elapsed", "elect"):
        return []
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Rage is entered or extended with the character's own Bonus Action, "
            "on its turn",
        )
    bonus = _one(actor, "play.actions", ActionAllowanceFact)
    if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
    standing = rage.active(actor)
    turn = None if standing is None or standing.ends is None else standing.ends.turn
    if (
        proposal.rage == "extend"
        and turn is not None
        and (turn.created_in_turn is None or turn.created_in_turn >= active.instance)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the Rage was entered or extended this turn; it is extended on the "
            "character's next turn",
        )
    return [Use(me, BONUS_ACTION)]


def move_benefits(
    document: TurnCoordination, by: SubjectReference
) -> tuple[bool, bool]:
    """Whether *by* took the Dash, and the Disengage, action in its active
    turn: each lasts the rest of that turn, over every leg of its movement."""
    used = _used(document, by)
    return DASHED in used, DISENGAGED in used


def _move_costs(
    proposal: RollProposal,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination,
) -> list[Use]:
    """A creature's move (issue #211 M2b3c1): moving takes no action; Dash
    and Disengage are each an action (``glossary.dash``,
    ``glossary.disengage``), so both in one move take two and the second is
    refused. One already taken this turn costs nothing again: a later leg
    that names it only says it still applies (:func:`move_benefits`). A
    creature that can't take actions can't take either."""
    sel = proposal.creature_move
    assert sel is not None
    by = SubjectReference(kind="creature", subject_id=sel.mover.subject_id)
    if sel.entry is not None:
        # Committed movement (issue #211 M2c3) is its entry's: it takes that
        # entry's action (Trampling Charge: a Bonus Action), never Dash.
        from afterworlds.pipeline.rpg import committed
        from afterworlds.pipeline.rpg.creature_effects import _fact

        mover = subjects.get((sel.mover.kind, str(sel.mover.subject_id)))
        if not isinstance(mover, TurnCreature):
            raise _refuse(RefusalKind.MISSING_STATE, "the mover was not read")
        committed.terms(mover, sel.entry)
        return _section_costs(by, _fact(mover, sel.entry).section)
    used = _used(document, by)
    uses = [
        use
        for taken, marker in ((sel.dash, DASHED), (sel.disengage, DISENGAGED))
        if taken and marker not in used
        for use in (Use(by, ACTION), Use(by, marker))
    ]
    if not uses:
        return []
    creature = subjects.get((sel.mover.kind, str(sel.mover.subject_id)))
    if creature is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the mover was not read")
    from afterworlds.pipeline.rpg.conditions import cannot_act

    blocked = cannot_act(creature)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the creature cannot take the Dash or Disengage action ({blocked})",
        )
    return uses
