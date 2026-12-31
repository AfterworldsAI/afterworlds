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
    ActionEconomyFact,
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
from afterworlds.models.rpg import RollProposal, SheetEffect
from afterworlds.pipeline.rpg import martial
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
#: #231 M2: Step of the Wind taken for a Focus Point this turn (Disengage and
#: Dash as one Bonus Action; jump distance doubled for the turn).
STEPPED = f"{martial.MONKS_FOCUS}/step_of_the_wind"
#: #231 M2 P1-06: Action Surge taken this turn (its once-per-turn election,
#: :func:`.martial.surge`), and the one additional action it gives.
SURGE = f"{martial.ACTION_SURGE}/action_surge"
SURGED_ACTION = f"{ACTION}#action_surge"
#: Sneak Attack's once-per-turn use (#231 M2 P1-02), taken after the hit it
#: applies to, on any creature's turn (:data:`.coordination.ANY_TURN_USES`).
SNEAK_ATTACK_USE = f"{martial.SNEAK_ATTACK}/sneak_attack"
#: Martial Arts' Bonus Unarmed Strike (#231 M2 P1-03), beside the Bonus Action.
MARTIAL_ARTS_STRIKE = f"{martial.MARTIAL_ARTS}/bonus_unarmed_strike"
#: Flurry of Blows' strikes (``#1``, ``#2``): the first takes the Bonus Action.
FLURRY = f"{martial.MONKS_FOCUS}/flurry_of_blows"
#: Stunning Strike's once-per-turn use, on any creature's turn.
STUNNING_STRIKE_USE = f"{martial.STUNNING_STRIKE}/stunning_strike"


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


def _action(by: SubjectReference, used: list[str]) -> Use:
    """The action an action-costing operation takes: the turn's one, or once
    it is spent and Action Surge was taken this turn, the surged one (never
    Magic, which no operation here is). Else the turn's one again, which the
    coordination refuses as used."""
    if ACTION in used and SURGE in used and SURGED_ACTION not in used:
        return Use(by, SURGED_ACTION)
    return Use(by, ACTION)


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


def _horde_ledger(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    """#231 M2: a Hunter holding Horde Breaker records each attack it makes
    on its own turn: its creature, once (``riders.horde_attacked``), and the
    attack itself in order (``riders.horde_attack``). An Unarmed Strike's
    Damage, Grapple or Shove is "a melee attack" (rules-glossary.md:1493), so
    its creature counts as attacked; only an attack with a weapon is one a
    Horde Breaker attack may follow (classes.md:6748). Horde Breaker's own
    attack follows the latest one, with the same weapon, against a creature
    not attacked this turn. No one else's uses change."""
    from afterworlds.pipeline.rpg import riders

    sel = proposal.weapon_attack
    assert sel is not None
    horde = sel.extra == "horde_breaker"
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        if horde:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker is used once on each of the Ranger's own turns",
            )
        return []
    if riders.prey_option(actor.stored.state) != "horde_breaker":
        return []
    used = _used(document, me)
    key = riders.horde_attacked(sel.target)
    if horde:
        trigger = riders.horde_trigger(used)
        target = f"{sel.target.kind}:{sel.target.subject_id}"
        if trigger is None or trigger[0] != str(sel.weapon_item_id):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's attack follows the Ranger's latest attack this "
                "turn, made with the same weapon",
            )
        if trigger[1] == target or key in used:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Horde Breaker's creature is one the Ranger hasn't attacked this turn",
            )
    weapon = (
        riders.UNARMED if sel.unarmed_strike is not None else str(sel.weapon_item_id)
    )
    attack = Use(me, riders.horde_attack(used, weapon, sel.target))
    return [Use(me, key), attack] if key not in used else [attack]


def _attack_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    sel = proposal.weapon_attack
    assert sel is not None and actor.index is not None
    me = _ref(actor)
    used = _used(document, me)
    from afterworlds.pipeline.rpg import grapple, grapple_ops

    if grapple_ops.live(proposal, actor.index) or sel.unarmed_strike is not None:
        # #231 M2: an Unarmed Strike (a Grapple, a Shove or its Damage)
        # replaces one of the Attack action's attacks (rules-glossary.md:1493);
        # it holds no weapon. Whether its option executes is the attack's.
        record, props = grapple.UNARMED_STRIKE, set[WeaponProperty]()
    else:
        record, props = _weapon(actor, sel.weapon_item_id)
    if sel.cleave:
        return [Use(me, CLEAVE)]
    if sel.extra == "horde_breaker":
        # #231 M2: once on each of the Hunter's turns, beside the attack it
        # follows (the service checks which); no action of its own.
        from afterworlds.pipeline.rpg.riders import HORDE_USE

        return [Use(me, HORDE_USE)]
    if sel.extra == "martial_arts":
        # Martial Arts' Bonus Unarmed Strike (classes.md:5064): the Bonus
        # Action, no Attack action first, never one of its attack rolls. The
        # attack checks the gate; the Bonus Action must be typed here.
        bonus = _one(actor, "play.actions", ActionAllowanceFact)
        if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
            raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
        return [Use(me, MARTIAL_ARTS_STRIKE), Use(me, BONUS_ACTION)]
    if sel.extra == "flurry_of_blows":
        # Flurry of Blows (classes.md, Monk's Focus): its strikes are one Bonus
        # Action; the first takes it (and the Focus, the attack's), the rest
        # follow it, up to the typed count.
        rule = martial.flurry(actor.index, actor.stored.state)
        if rule is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{FLURRY} is not gained or not typed under this rules release",
            )
        made = sum(k.startswith(f"{FLURRY}#") for k in used)
        if made >= rule.times:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"Flurry of Blows makes {rule.times} Unarmed Strikes this turn",
            )
        strike = Use(me, f"{FLURRY}#{made + 1}")
        return [strike, Use(me, BONUS_ACTION)] if not made else [strike]
    rolls = [k for k in used if k.startswith(f"{ATTACK_ROLL}#")]
    if sel.extra is None:
        uses = attack_action_roll(actor, used, record, str(sel.weapon_item_id))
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


def attack_action_roll(
    actor: TurnCharacter, used: list[str], record: str, item: str
) -> list[Use]:
    """One attack of the Attack action, by *record* (its *item*): a further
    one of the Attack action taken, or the action it opens. A Breath Weapon
    (#231 M2) replaces one such attack and is counted the same way."""
    assert actor.index is not None
    me = _ref(actor)
    rolls = [k for k in used if k.startswith(f"{ATTACK_ROLL}#")]
    allowance = _one(actor, "glossary.attack", ActionAllowanceFact)
    if allowance.activity is not GrantedActivity.ATTACK_ROLL:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "the Attack action is untyped")
    # #231 M2 P1-01: a typed Extra Attack's count stands instead of the
    # Attack action's one. Rolls are counted per Attack action taken, so
    # a second (Action Surge's) opens a fresh count.
    extra = martial.attack_allowance(actor.index, actor.stored.state)
    count = extra.count if extra.feature is not None else allowance.count
    # The weapon record and the individual item: Light needs a different
    # weapon, not a different kind (two Daggers are two weapons). The
    # first roll keeps key ``#1``.
    roll = Use(me, f"{ATTACK_ROLL}#{len(rolls) + 1}:{record}:{item}")
    if rolls and len(rolls) % count:
        return [roll]  # a further attack of the Attack action taken
    opened = _action(me, used)
    if rolls and opened.key == ACTION:
        if count == 1:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"the Attack action allows {count} attack roll; a further "
                "one needs Extra Attack, which "
                + (
                    f"{extra.untyped} gained here states only in prose"
                    if extra.untyped
                    else "the accepted authority states only in prose"
                ),
            )
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the Attack action allows {count} attack rolls ({extra.feature}); "
            "a further one needs another action this turn",
        )
    return [opened, roll]


def _species_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    """#231 M2 (:mod:`.species_traits`): starting Draconic Flight or Large
    Form, or Adrenaline Rush, takes the character's one Bonus Action on its
    own turn (outside initiative, a turn the GameMaster began); Adrenaline
    Rush also takes the Dash action this turn, so a move's Dash after it
    costs nothing again. Ending one or attesting its time spends nothing."""
    if (proposal.species_trait_step or "start") != "start":
        return []
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a species trait is used with the character's own Bonus Action, on its "
            "turn",
        )
    bonus = _one(actor, "play.actions", ActionAllowanceFact)
    if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
    if proposal.species_trait != "adrenaline_rush":
        return [Use(me, BONUS_ACTION)]
    if DASHED in _used(document, me):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the character already took the Dash action this turn; a second Dash's "
            "movement is not executable here",
        )
    return [Use(me, BONUS_ACTION), Use(me, DASHED)]


def _breath_costs(actor: TurnCharacter, document: TurnCoordination) -> list[Use]:
    """#231 M2: a Breath Weapon replaces one attack of the Attack action the
    Dragonborn takes on its own turn (character-origins.md:152)."""
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a Breath Weapon replaces an attack of the Attack action, on the "
            "Dragonborn's own turn",
        )
    return attack_action_roll(
        actor, _used(document, me), "character_origins.dragonborn", "breath_weapon"
    )


def _divine_sense_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    """#231 M2 Paladin: Divine Sense starts with the Paladin's Bonus Action on
    its own turn (classes.md:5601); detecting while it stands, ending Sacred
    Weapon (no action) or attesting time spends nothing."""
    chosen = proposal.channel_divinity
    if chosen is None or (chosen.effect, chosen.step) != ("divine_sense", "start"):
        return []
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Divine Sense is used with the Paladin's own Bonus Action, on its turn",
        )
    bonus = _one(actor, "play.actions", ActionAllowanceFact)
    if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
    return [Use(me, BONUS_ACTION)]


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
    return [_action(initiator, _used(document, initiator))]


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
            # or one of the Attack action's attacks. On a Hunter's own turn it
            # is still an attack Horde Breaker counts (else nothing).
            return _horde_ledger(proposal, actor, document)
        from afterworlds.pipeline.rpg import rage

        # Before any die, with the turn known: Rage's extension window.
        rage.require_enemy_fact(proposal, actor, document)
        aimed = proposal.weapon_attack
        if aimed is not None and aimed.steady_aim:
            # #231 M2: Steady Aim is the Rogue's Bonus Action, taken before
            # the attack it aims (whether it is typed is the attack's).
            from afterworlds.pipeline.rpg.riders import STEADY_AIM_USE

            me = _ref(actor)
            return [
                Use(me, STEADY_AIM_USE),
                Use(me, BONUS_ACTION),
                *_attack_costs(proposal, actor, document),
                *_horde_ledger(proposal, actor, document),
            ]
        return [
            *_attack_costs(proposal, actor, document),
            *_horde_ledger(proposal, actor, document),
        ]
    if operation == Operation.STABILIZE.value:
        me = _ref(actor)
        return [_action(me, _used(document, me))]  # the Help action's first aid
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
        # A companion moving is the resolver (#231 M2), not among *subjects*.
        return _move_costs(
            proposal,
            {**subjects, ("character", str(actor.subject_id)): actor},
            document,
        )
    if operation == Operation.READY.value:
        return _ready_costs(proposal, actor, subjects, document)
    if operation == Operation.RAGE.value:
        return _rage_costs(proposal, actor, document)
    if operation in _RECOVERY_OPERATIONS:
        return _recovery_costs(proposal, actor, document)
    if operation == Operation.ESCAPE_GRAPPLE.value:
        return _escape_costs(proposal, actor, subjects, document)
    if operation == Operation.RELEASE_GRAPPLE.value:
        return []  # the grappler "can release the target ... (no action required)"
    if operation == Operation.SPECIES_TRAIT.value:
        return _species_costs(proposal, actor, document)
    if operation == Operation.BREATH_WEAPON.value:
        return _breath_costs(actor, document)
    if operation == Operation.BURNING.value and proposal.burning is not None:
        # #231 M2 gear: putting out one's own Burning takes its typed action,
        # on its turn; the GameMaster's stated surroundings cost nothing.
        if proposal.burning.how != "self":
            return []
        ref = proposal.burning.subject
        by = SubjectReference(kind=ref.kind, subject_id=ref.subject_id)
        if document.active is None or document.active.subject != by:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "putting out one's own Burning takes its action, on its turn",
            )
        return [_action(by, _used(document, by))]
    if operation == Operation.THROWN_ITEM.value and proposal.net_escape is not None:
        # #231 M2 gear: freeing a creature from a Net takes the typed action
        # of whoever acts (the Restrained creature or a helper), on its turn.
        ref = proposal.net_escape.escaper
        by = SubjectReference(kind=ref.kind, subject_id=ref.subject_id)
        if document.active is None or document.active.subject != by:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "freeing a creature from a Net takes an action on the actor's turn",
            )
        return [_action(by, _used(document, by))]
    if operation == Operation.THROWN_ITEM.value and proposal.thrown is not None:
        # #231 M2 gear: a flask or Net replaces one attack of the Attack
        # action (equipment.md:1556), on the thrower's own turn.
        me = _ref(actor)
        if document.active is None or document.active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a thrown flask or Net replaces an attack of the Attack action, "
                "on the thrower's own turn",
            )
        return attack_action_roll(
            actor, _used(document, me), "thrown_item", str(proposal.thrown.item_id)
        )
    if operation == Operation.HAZARD.value and proposal.hazard is not None:
        # #231 M2 gear: spreading takes the typed Utilize action, on the
        # placer's own turn in a tracked encounter; an entry (or a turn's
        # end in lit Oil) is the entering creature's once-per-turn use of
        # that instance, on any turn (outside a turn, none is counted).
        from afterworlds.pipeline.rpg import hazards

        key = hazards.use_key(proposal)
        if key is not None:
            enterer = proposal.hazard.subject
            if document.active is None or enterer is None:
                return []
            by = SubjectReference(kind=enterer.kind, subject_id=enterer.subject_id)
            return [Use(by, key)]
        if hazards.cost(proposal) is None or document.encounter is None:
            return []
        me = _ref(actor)
        if document.active is None or document.active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "in combat a hazard is spread with the Utilize action, on the "
                "placer's own turn",
            )
        return [_action(me, _used(document, me))]
    if operation == Operation.CHANNEL_DIVINITY.value:
        return _divine_sense_costs(proposal, actor, document)
    if operation == Operation.ACTION_SURGE.value:
        # Elected on the character's own turn, once per turn (#231 M2 P1-06);
        # the coordination refuses another turn's or a second election.
        return [Use(_ref(actor), SURGE)]
    if operation == Operation.HELP.value:
        # #231 M2 everyday: the Help action, on the helper's own turn.
        me = _ref(actor)
        active = document.active
        if active is None or active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the Help action is taken with the helper's action, on its turn",
            )
        return [_action(me, _used(document, me))]
    if operation == Operation.DODGE.value:
        # #231 M2 everyday: the Dodge action, or Patient Defense's Bonus
        # Action taking Disengage and Dodge (its Focus is :mod:`.dodge`'s).
        me = _ref(actor)
        active = document.active
        if active is None or active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the Dodge action is taken on the dodger's own turn",
            )
        if proposal.dodge_by == "patient_defense":
            return [Use(me, BONUS_ACTION), Use(me, DISENGAGED)]
        return [_action(me, _used(document, me))]
    if operation == Operation.HIDE.value and proposal.stop_hiding is not None:
        return []  # #231 M2 everyday: an attested ending spends nothing
    if (
        operation == Operation.SEARCH.value
        and proposal.find is not None
        and (proposal.find.seeker.kind == "creature" or proposal.find.passive)
    ) or (operation == Operation.HIDE.value and proposal.hide and proposal.hide.hider):
        # shortcut: a creature's search or hide spends no tracked action
        # (creature turns track none here); price it with the creature economy.
        return []
    if operation in (Operation.HIDE.value, Operation.SEARCH.value):
        # #231 M2 everyday: outside an active turn no per-turn use (as a
        # contest); in one, the actor's own action, or for Hide a Bonus
        # Action a gained feature grants (Cunning Action).
        me = _ref(actor)
        active = document.active
        if active is None:
            return []
        if active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the {operation.title()} action is taken on the actor's own turn",
            )
        if proposal.hide is not None and proposal.hide.by == "bonus_action":
            from afterworlds.pipeline.rpg.everyday import bonus_action_grants

            assert actor.index is not None
            granted = bonus_action_grants(actor.index, actor.stored.state).values()
            if not any("glossary.hide" in g for g in granted):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    "no gained feature grants Hide as a Bonus Action",
                )
            return [Use(me, BONUS_ACTION)]
        return [_action(me, _used(document, me))]
    if operation in (Operation.ITEM_GRANT.value, Operation.PURCHASE.value):
        # #231 M2 gear: a grant, or a purchase (no source action cost).
        return []
    if operation in (Operation.LIGHT_SOURCE.value, Operation.GEAR_USE.value):
        # #231 M2 gear: a Tinderbox's or hood's Bonus Action, a Lamp's
        # Utilize action (:mod:`.light`); a vial's typed Bonus Action
        # (:mod:`.gear_use`): in a tracked encounter, on the own turn.
        from afterworlds.pipeline.rpg import gear_use, light

        spent = (
            light.cost(proposal)
            if operation == Operation.LIGHT_SOURCE.value
            else gear_use.cost(proposal)
        )
        if spent is None or document.encounter is None:
            return []
        me = _ref(actor)
        if document.active is None or document.active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "in combat this gear is handled on the character's own turn",
            )
        if spent == "bonus_action":
            return [Use(me, BONUS_ACTION)]
        return [_action(me, _used(document, me))]
    if operation == Operation.DON_DOFF.value:
        # #231 M2 gear: a Shield's Utilize action in a tracked encounter, on
        # the character's own turn; armor's minutes are the GameMaster's
        # attested time, outside encounters (:mod:`.don_doff`).
        from afterworlds.pipeline.rpg import don_doff

        if not don_doff.takes_action(proposal, actor, document):
            return []
        me = _ref(actor)
        active = document.active
        if active is None or active.subject != me:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "in combat a Shield is donned or doffed with the Utilize action, "
                "on the character's own turn",
            )
        return [_action(me, _used(document, me))]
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
    return [_action(by, _used(document, by))]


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


_RECOVERY_OPERATIONS = frozenset(
    o.value
    for o in (Operation.SECOND_WIND, Operation.LAY_ON_HANDS, Operation.HEALING_ITEM)
)


def _recovery_costs(
    proposal: RollProposal, actor: TurnCharacter, document: TurnCoordination
) -> list[Use]:
    """Second Wind, Lay on Hands and a healing item (#231 M2 D4): the typed
    cost of the feature's or item's component (C28 ``action_economy``, a
    Bonus Action for all three), on the user's own turn; outside initiative
    that turn is one the GameMaster began, as for Rage. An untyped cost
    refuses before any die."""
    from afterworlds.pipeline.rpg import recovery

    record, component = recovery.used_component(proposal, actor)
    if actor.index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the user's binding was not read")
    typed = [
        f
        for f in facts_of(actor.index, record, component)
        if isinstance(f, ActionEconomyFact)
    ]
    cost = typed[0].cost if len(typed) == 1 else None
    utilize = not typed and recovery.stabilizes(actor.index, record, component)
    if cost is not ActionCost.BONUS_ACTION and not utilize:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} types no Bonus Action cost under this binding",
        )
    me = _ref(actor)
    active = document.active
    if active is None or active.subject != me:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} takes the user's own "
            f"{'action' if utilize else 'Bonus Action'}, on its turn",
        )
    if utilize and recovery.utilize_cost(proposal, actor) is ActionCost.ACTION:
        # A Healer's Kit: the Utilize action its C28 fact names, the turn's
        # action (or Action Surge's); with Fast Hands, as the player says, the
        # Bonus Action below.
        return [_action(me, _used(document, me))]
    bonus = _one(actor, "play.actions", ActionAllowanceFact)
    if bonus.cost is not ActionCost.BONUS_ACTION or bonus.count != 1:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, "Bonus Action untyped")
    return [Use(me, BONUS_ACTION)]


def _escape_costs(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination,
) -> list[Use]:
    """Escaping a grapple (#231 M2 P1-04, rules-glossary.md:842): the
    escapee's typed cost (C28 ``grapple_escape.cost``, an action), on its own
    turn, when it can take actions."""
    from afterworlds.pipeline.rpg import grapple_ops
    from afterworlds.pipeline.rpg.conditions import cannot_act

    sel = proposal.grapple_end
    if sel is None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "the escape names its grapple")
    ref = sel.grappled
    escapee = (
        actor
        if ref.kind == "character" and ref.subject_id == actor.subject_id
        else subjects.get((ref.kind, str(ref.subject_id)))
    )
    if escapee is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the escapee was not read")
    if grapple_ops.escape_cost(escapee) is not ActionCost.ACTION:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the escape's typed cost is not an action under this binding",
        )
    by = _ref(escapee)
    active = document.active
    if active is None or active.subject != by:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "an escape takes the escapee's own action, on its turn",
        )
    blocked = cannot_act(escapee)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the escapee cannot take actions ({blocked})",
        )
    return [_action(by, _used(document, by))]


def move_benefits(
    document: TurnCoordination, by: SubjectReference
) -> tuple[bool, bool]:
    """Whether *by* took the Dash, and the Disengage, action in its active
    turn: each lasts the rest of that turn, over every leg of its movement."""
    used = _used(document, by)
    return DASHED in used, DISENGAGED in used


#: Bonus Action grants whose own cost the engine does not spend yet, by the
#: feature's name: Adrenaline Rush's uses (a number equal to the Proficiency
#: Bonus, regained on a Short or Long Rest) and its Temporary Hit Points. A
#: move through one is refused by name, never taken free (#231 M2-DSH-01).
_UNSPENT_GRANTS = {"character_origins.orc": "Adrenaline Rush"}


def movement_grants(
    actor: TurnCharacter,
) -> tuple[frozenset[str], dict[str, str]]:
    """``(lawful, held)``: the action records a feature *actor* holds lets it
    take as a Bonus Action at no cost of its own (Cunning Action), and those
    only an unspent-cost grant offers, each by that feature's name. Monk's
    Step of the Wind's free half (the Dash) is such a grant under C28; its
    paid option is :func:`step_for_focus`'s."""
    if actor.index is None:
        return frozenset(), {}
    from afterworlds.pipeline.rpg.everyday import bonus_action_grants

    lawful: set[str] = set()
    held: dict[str, str] = {}
    for feature, records in bonus_action_grants(
        actor.index, actor.stored.state
    ).items():
        if feature in _UNSPENT_GRANTS:
            held.update(dict.fromkeys(records, _UNSPENT_GRANTS[feature]))
        else:
            lawful |= records
    return frozenset(lawful), {r: n for r, n in held.items() if r not in lawful}


#: Step of the Wind's option record (``classes.monk.monks_focus``).
_STEP_OPTION = "step_of_the_wind"


def step_for_focus(actor: TurnCharacter) -> SheetEffect:
    """The Focus Point write of *actor*'s Step of the Wind for Focus (#231
    M2: C28 ``bonus_action_package`` taking Disengage and Dash for its
    ``uses``), or a refusal before anything moves when it isn't typed and
    gained or no point is left (:func:`.martial.spend_focus`)."""
    package = (
        None
        if actor.index is None
        else martial.focus_package(actor.index, actor.stored.state, _STEP_OPTION)
    )
    if package is None or set(package.takes) != {"glossary.dash", "glossary.disengage"}:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Step of the Wind for Focus is not typed and gained for this mover "
            "under this rules release; nothing moved",
        )
    if not package.jump_distance_doubled:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Step of the Wind for Focus no longer doubles the jump distance "
            "under this rules release; nothing moved",
        )
    return martial.spend_focus(actor, package.focus, package.cost)


def movement_actions(
    by: SubjectReference,
    used: list[str],
    dash: bool,
    disengage: bool,
    *,
    bonus: bool = False,
    grants: frozenset[str] = frozenset(),
    held: dict[str, str] | None = None,
    package: bool = False,
) -> list[Use]:
    """What a move's Dash and Disengage take (``glossary.dash``,
    ``glossary.disengage``; #231 M2-DSH-01): each the action (the surged
    one once Action Surge gave it, :func:`_action`), or with *bonus* the
    Bonus Action, which only a feature in *grants* (the action records it
    lets the mover take so) allows. One already taken this turn costs
    nothing again. A second payment the turn lacks is the coordination's
    refusal.

    *package* (#231 M2): Step of the Wind for a Focus Point, both as one
    Bonus Action, marked :data:`STEPPED` for the turn. The caller found it
    typed and gained (:func:`step_for_focus`) and spends the Focus Point."""
    if package:
        if not (bonus and dash and disengage):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Step of the Wind for Focus takes both the Disengage and Dash "
                "actions as one Bonus Action",
            )
        if STEPPED in used:
            return []  # a later leg of the same turn: already paid
        return [
            Use(by, BONUS_ACTION),
            *(Use(by, m) for m in (DASHED, DISENGAGED) if m not in used),
            Use(by, STEPPED),
        ]
    out: list[Use] = []
    for taken, marker, record in (
        (dash, DASHED, "glossary.dash"),
        (disengage, DISENGAGED, "glossary.disengage"),
    ):
        if not taken or marker in used:
            continue
        if bonus and record not in grants and record in (held or {}):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{(held or {})[record]} offers {record} as a Bonus Action with "
                "a limited use and Temporary Hit Points a move does not spend: "
                "take it first (species_trait adrenaline_rush), then move with "
                "the Dash it took",
            )
        if bonus and record not in grants:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"no feature this mover holds is typed under this rules release "
                f"as letting it take {record} as a Bonus Action",
            )
        pay = (
            Use(by, BONUS_ACTION)
            if bonus
            else _action(by, [*used, *(u.key for u in out)])
        )
        out += [pay, Use(by, marker)]
    return out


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
    # #231 M2 (K-08): a companion's move is its own (kind character).
    by = SubjectReference(kind=sel.mover.kind, subject_id=sel.mover.subject_id)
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
    creature = subjects.get((sel.mover.kind, str(sel.mover.subject_id)))
    grants: frozenset[str] = frozenset()
    held: dict[str, str] = {}
    if sel.bonus_action:
        # #231 M2 (M2-DSH-01): only a companion's typed grant pays with its
        # Bonus Action (C28 bonus_action_grant; none under C27).
        if not isinstance(creature, TurnCharacter) or creature.index is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "bonus_action pays a companion's Dash or Disengage through its "
                "own feature; a creature's Bonus Actions are its entries",
            )
        grants, held = movement_grants(creature)
    uses = movement_actions(
        by,
        used,
        sel.dash,
        sel.disengage,
        bonus=sel.bonus_action,
        grants=grants,
        held=held,
        package=sel.focus_step,
    )
    if not uses:
        return []
    if creature is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the mover was not read")
    if any(u.key == STEPPED for u in uses):
        # #231 M2 party lane: the GameMaster's paid Step for a companion Monk,
        # typed, gained and with a Point left as read (the record writes it).
        assert isinstance(creature, TurnCharacter)  # noqa: S101 — bonus_action
        step_for_focus(creature)
    from afterworlds.pipeline.rpg.conditions import cannot_act

    blocked = cannot_act(creature)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the creature cannot take the Dash or Disengage action ({blocked})",
        )
    return uses
