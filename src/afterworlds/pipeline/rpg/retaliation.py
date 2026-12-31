"""Berserker Retaliation (``classes.md``:365) — CRD Issue 15d, #231.

*"When you take damage from a creature that is within 5 feet of you, you can
take a Reaction to make one melee attack against that creature, using a weapon
or an Unarmed Strike."* Owner choice A (14 December 2026): the Sojourner is
offered the Reaction after qualifying damage, and Sojourn never takes it for
them. Read from the binding's typed facts (:func:`rule`, C23's
``damage_triggered_attack`` beside ``action_economy`` and
``action_allowance``); on a binding that does not type them every damage it
could answer stays held before any die (:func:`damage.preflight`).

Qualifying damage is a creature's ``creature_attack`` on the Sojourner's
character, or its ``creature_save_effect`` that has their character among its
targets: damage the creature causes. It counts what the character took after
its responses; temporary Hit Points absorbing it still count. No sight is
required.

The GameMaster offers it right after that operation (after an attack's
follow-up), as consecutive ``weapon_attack`` proposals by the character
against that creature, each with ``reaction_to`` ``retaliation:`` and the
creature's subject id: one per melee weapon in their hands (or, holding
none, one Unarmed Strike). The engine adds each Unarmed Strike way the
group leaves out (:func:`expand`, #231 M2): its typed Damage option and,
where the binding types them, Shove's push and prone and Grapple with a
free hand, so every way to strike back is the player's to choose, never
narrowed, and no derived way counts toward the per-Turn proposal bound. The
creature's own save against a Shove or Grapple is the judgment's
``target_save``. The GameMaster may still state every way. The offers of one
trigger are one choice: they carry one
:class:`~afterworlds.models.rpg.RetaliationJudgment`, one visibility and one
scene, and leave optional mastery to the player. Code checks the offer before
any die (:func:`check_turn`) and, as the Turn resolves, asks the player or
lets the offer pass unasked:

* Not triggered (no question, nothing spent, a hidden record): no damage
  reached the character; it is dead, at 0 Hit Points or can't take Reactions;
  its Reaction is already spent; or the creature is dead. Survival comes
  first: Relentless Rage is decided inside the damaging operation, so a
  successful save leaves the character standing and able to answer.
* Otherwise the player chooses (:func:`request`): strike back with one of the
  offered weapons, spending the Reaction, or let it go, spending nothing.

Four distinct things, kept apart:

* *A hidden roll* is privacy, not a finding about what the character
  perceives. It never rules the offer in or out. The question names no
  creature, entry, damage or number; an untriggered offer's record is hidden,
  so a hidden miss leaves no trace. The character's own attack is theirs to
  see (a hidden melee attack can't offer its knockout decision, so the
  service refuses one); its public label names the weapon, never the target.
* *Hiding* (the Hide action) ends when the hider attacks; an attack normally
  gives away its location.
* *Unseen*: the GameMaster's judgment that the source exceptionally remains
  hidden from the character as it strikes back (``source_remains_hidden``)
  gives the attack the typed Disadvantage of ``play.combat/unseen_target``;
  that the source can't see the character (``unseen_by_source``), the typed
  Advantage of ``play.combat/unseen_attacker``; both cancel. A Blinded
  character takes Blinded's typed Disadvantage. None denies it. The attack is
  against the creature itself, so the general rule's wrong-location miss
  never arises here.
* *Identity*: the question never names the source, and every record this
  module writes carries the code label :data:`LABEL`.

Where the binding leaves an Unarmed Strike's Grapple and Shove options prose
(C23-C27), offering either refuses, held, before any die, and none is added;
Rage Damage, conditions and the knockout choice apply to its Damage option
as to a weapon's attack.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from uuid import UUID

from afterworlds.ingestion.mechanical.representation import (
    ActionAllowanceFact,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    AllowanceScope,
    AttackMadeWith,
    ConditionKind,
    DamageTriggeredAttackFact,
    GrantedActivity,
    RangeClass,
    RollActor,
    RollContext,
)
from afterworlds.models.dnd5e_state import SubjectReference, TurnCoordination
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    ReactionRef,
    ResolvedAdjudicationRecord,
    RollProposal,
    SubjectRef,
    WeaponAttackSelection,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import cannot_act
from afterworlds.pipeline.rpg.defense import _held_features, facts_of
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest
from afterworlds.pipeline.rpg.grants import (
    refuse_unchosen_subclass,
    unchosen_subclass_features,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import reaction_spent
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "LABEL",
    "LET_GO",
    "NO_REACTION",
    "PREFIX",
    "RETALIATION",
    "TAKE",
    "Trigger",
    "check_turn",
    "chosen",
    "declined",
    "expand",
    "group",
    "holds",
    "is_offer",
    "lapse",
    "not_chosen",
    "not_triggered",
    "offer_for",
    "reproduces",
    "request",
    "rule",
    "taken",
    "trigger",
    "typed",
    "unseen_target",
    "weapons",
]

RETALIATION = "classes.barbarian.path_of_the_berserker.retaliation"
SOURCE = f"{RETALIATION}/retaliation"
UNARMED_STRIKE = "glossary.unarmed_strike"
#: ``reaction_to`` of an offered Retaliation: this, then the creature's id.
PREFIX = "retaliation:"
#: An option to strike back is this, ``:`` and the offer's place in its group.
TAKE = "take_retaliation"
LET_GO = "let_it_go"
#: The code label on every record this module writes (never the source's name).
LABEL = "Retaliation"
#: Conditions that are, or include, Incapacitated (no Reaction): possible after
#: the creature's operation, each leaves the offer untriggered, never refused.
NO_REACTION = frozenset(
    {
        ConditionKind.INCAPACITATED,
        ConditionKind.PARALYZED,
        ConditionKind.PETRIFIED,
        ConditionKind.STUNNED,
        ConditionKind.UNCONSCIOUS,
    }
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def offer_for(creature_id: UUID | str) -> str:
    """The ``reaction_to`` of a Retaliation against creature *creature_id*."""
    return f"{PREFIX}{creature_id}"


def is_offer(proposal: RollProposal) -> bool:
    """Whether *proposal* is an offered Retaliation."""
    return (
        proposal.operation == Operation.WEAPON_ATTACK.value
        and proposal.weapon_attack is not None
        and proposal.reaction_to is not None
        and proposal.reaction_to.startswith(PREFIX)
    )


def _source(proposal: RollProposal) -> UUID:
    assert proposal.reaction_to is not None  # noqa: S101 — is_offer
    try:
        return UUID(proposal.reaction_to[len(PREFIX) :])
    except ValueError:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_label!r}: reaction_to names Retaliation and no "
            "creature id",
        ) from None


def holds(actor: TurnCharacter) -> bool:
    """Whether *actor* has gained Retaliation (its progression entry)."""
    index = actor.index
    return index is not None and RETALIATION in _held_features(actor, index)


def _may_hold(actor: TurnCharacter) -> bool:
    """Whether *actor*'s sheet leaves unchosen a subclass that would have
    gained Retaliation by now (#231 AC2)."""
    index = actor.index
    return index is not None and RETALIATION in unchosen_subclass_features(
        index, actor.stored.state
    )


# ---------------------------------------------------------------------------
# The typed rule
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    """Retaliation as typed: the distance it turns on, and its record."""

    within_ft: int
    authorities: dict[str, str]


def rule(index: AuthorityIndex) -> Rule:
    """Retaliation's typed trigger, cost and attack, or a refusal: a binding
    typing only its progression entry (C22) refuses, so the damage it could
    answer stays held before any die."""
    component = index.component(RETALIATION, "retaliation")
    facts = [] if component is None else [f.fact for f in component.facts]
    found = [f for f in facts if isinstance(f, DamageTriggeredAttackFact)]
    if component is None or not found:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RETALIATION} can answer this damage with a Reaction, and its "
            "trigger and attack are not typed under this binding",
        )
    fact = found[0]
    costs = [f.cost for f in facts if isinstance(f, ActionEconomyFact)]
    allowed = [
        (f.activity, f.count, f.per, f.cost)
        for f in facts
        if isinstance(f, ActionAllowanceFact)
    ]
    one_attack = (GrantedActivity.ATTACK_ROLL, 1, AllowanceScope.OWNING_EFFECT, None)
    # The selections state distance only as "within 5 feet" (OD-15c-1).
    if (
        len(found) != 1
        or component.applies_when is not None
        or any(f.qualifier is not None for f in component.facts)
        or fact.from_creature_within_ft != 5
        or fact.range_class is not RangeClass.MELEE
        or set(fact.made_with) != {AttackMadeWith.WEAPON, AttackMadeWith.UNARMED_STRIKE}
        or costs != [ActionCost.REACTION]
        or allowed != [one_attack]
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RETALIATION}'s typed reaction is not the one this runtime executes",
        )
    return Rule(
        within_ft=fact.from_creature_within_ft,
        authorities={f"feature:{RETALIATION}": certify_template(index, RETALIATION)},
    )


def typed(index: AuthorityIndex | None) -> bool:
    """Whether *index* types Retaliation as this runtime executes it: the
    damage routes then leave it to the offer instead of holding it."""
    if index is None:
        return False
    try:
        rule(index)
    except AdjudicationRefusal:
        return False
    return True


# ---------------------------------------------------------------------------
# What it answers
# ---------------------------------------------------------------------------


def _actor_ref(actor: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=actor.subject_id)


def _creature_of(proposal: RollProposal) -> SubjectRef | None:
    """The creature whose attack or effect *proposal* is."""
    if proposal.creature_attack is not None:
        return proposal.creature_attack.attacker
    if proposal.creature_save_effect is not None:
        return proposal.creature_save_effect.source
    return None


def _mine(ref: SubjectRef, actor: TurnCharacter) -> bool:
    return ref.kind == "character" and ref.subject_id == actor.subject_id


def _on_actor(proposal: RollProposal, actor: TurnCharacter) -> bool:
    """Whether *proposal* is a creature's attack on, or effect targeting,
    *actor*."""
    if proposal.creature_attack is not None:
        return _mine(proposal.creature_attack.target, actor)
    effect = proposal.creature_save_effect
    return effect is not None and any(_mine(t, actor) for t in effect.targets)


def _distance(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> bool | None:
    """Whether the creature in *proposal* is within 5 feet of *actor* as its
    damage lands: stated, or implied by a melee attack with a 5-foot reach.
    ``None``: not stated."""
    effect = proposal.creature_save_effect
    if effect is not None:
        if effect.follows_move:
            return True  # a committed move's effect: it entered their space
        within = effect.targets_within_5_feet
        return None if within is None else any(_mine(t, actor) for t in within)
    from afterworlds.pipeline.rpg.creature_attacks import _attack_fact

    sel = proposal.creature_attack
    assert sel is not None  # noqa: S101 — _on_actor
    if sel.target_within_5_feet is not None:
        return sel.target_within_5_feet
    attacker = subjects.get(("creature", str(sel.attacker.subject_id)))
    if not isinstance(attacker, TurnCreature) or sel.range != "within_reach":
        return None
    try:
        fact = _attack_fact(attacker, sel.entry)
    except AdjudicationRefusal:
        return None  # the attack's own check refuses it
    return True if fact.reach_ft == 5 else None


def _can_answer(actor: TurnCharacter, document: TurnCoordination | None) -> bool:
    """Whether *actor* could take a Reaction as the Turn read it."""
    if cannot_act(actor, ActionCost.REACTION) is not None:
        return False
    return document is None or not reaction_spent(document, _actor_ref(actor))


def _in_encounter(actor: TurnCharacter, document: TurnCoordination | None) -> bool:
    encounter = None if document is None else document.encounter
    return encounter is not None and _actor_ref(actor) in {
        e.subject for e in encounter.order
    }


def group(proposals: Sequence[RollProposal], index: int) -> tuple[int, int]:
    """The offers for one trigger that *index* is among: consecutive offers
    with the same ``reaction_to``, as ``(first, end)``."""
    wanted = proposals[index].reaction_to
    first = index
    while first > 0 and is_offer(proposals[first - 1]):
        if proposals[first - 1].reaction_to != wanted:
            break
        first -= 1
    end = index + 1
    while end < len(proposals) and is_offer(proposals[end]):
        if proposals[end].reaction_to != wanted:
            break
        end += 1
    return first, end


def _block_start(proposals: Sequence[RollProposal], first: int) -> int:
    """The operation the offers starting at *first* answer: the one just
    before them, or the attack a follow-up there follows."""
    at = first - 1
    while at > 0:
        sel = proposals[at].creature_attack
        if sel is None or not sel.follows_up:
            break
        at -= 1
    return at


def _after_block(proposals: Sequence[RollProposal], index: int) -> int:
    """The operation after *index*'s attack and its follow-ups."""
    sel = proposals[index].creature_attack
    after = index + 1
    while sel is not None and after < len(proposals):
        nxt = proposals[after].creature_attack
        if nxt is None or not nxt.follows_up or nxt.attacker != sel.attacker:
            break
        after += 1
    return after


# ---------------------------------------------------------------------------
# Before any die
# ---------------------------------------------------------------------------


def check_turn(
    proposals: Sequence[RollProposal],
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    documents: dict[int, TurnCoordination],
    delivered: int,
    sequences: bool,
) -> None:
    """Before any die: every creature operation Retaliation could answer is
    followed by its offer, and every offer answers one. *documents* holds the
    coordination each operation is checked on; *sequences*: a decision can be
    persisted to ask the player."""
    for index, proposal in enumerate(proposals):
        if index < delivered:
            continue
        if is_offer(proposal):
            _check_offer(proposals, index, actor, subjects, documents.get(index))
            continue
        held = holds(actor)
        if not _on_actor(proposal, actor) or not (held or _may_hold(actor)):
            continue
        creature = _creature_of(proposal)
        assert creature is not None  # noqa: S101 — _on_actor
        document = documents.get(index)
        within = _distance(proposal, actor, subjects)
        if within is False or not _can_answer(actor, document):
            continue
        assert actor.index is not None  # noqa: S101 — holds / _may_hold
        if not typed(actor.index):
            continue  # held by the damage route's own preflight, as before
        if not held:
            # Typed, the damage preflight leaves Retaliation to this check, so
            # an unchosen Berserker subclass refuses here (#231 AC2).
            refuse_unchosen_subclass(
                actor.index, actor.stored.state, RETALIATION.__eq__
            )
        where = (
            f"{proposal.check_label!r} can damage the Sojourner's character "
            "from within 5 feet, where their Retaliation can answer it"
        )
        effect = proposal.creature_save_effect
        if effect is not None and effect.follows_move:
            # shortcut: on the map the move goes on past them and its own
            # pause slot is the Opportunity Attack's; held until both are typed.
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{where}, and a committed move's own effect can't offer it yet",
            )
        if within is None:
            field = (
                "targets_within_5_feet"
                if proposal.creature_save_effect is not None
                else "target_within_5_feet"
            )
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"{where}: state {field}, which Retaliation turns on",
            )
        if proposal.reaction_to is not None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{where}, and a Turn a move interrupts can't offer it yet",
            )
        if not _in_encounter(actor, document):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{where}, and a Reaction is taken only in an encounter: start it",
            )
        if not sequences:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{where}; the Sojourner decides it, and no action-resolution "
                "sequence can be persisted here to ask",
            )
        after = _after_block(proposals, index)
        wanted = offer_for(creature.subject_id)
        if after >= len(proposals) or proposals[after].reaction_to != wanted:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{where}: offer it right after it (and any follow-up) as "
                "weapon_attack offers by their character against it, one per "
                "melee weapon in their hands (holding none, one Unarmed Strike "
                f"damage_option), each with reaction_to {wanted!r} and the "
                "same retaliation judgment and scene",
            )


def _check_offer(
    proposals: Sequence[RollProposal],
    index: int,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination | None,
) -> None:
    offer = proposals[index]
    sel = offer.weapon_attack
    assert sel is not None  # noqa: S101 — is_offer
    source = _source(offer)
    first, end = group(proposals, index)
    start = _block_start(proposals, first)
    answered = proposals[start] if 0 <= start < first else None
    creature = None if answered is None else _creature_of(answered)
    weapons = [proposals[i].weapon_attack for i in range(first, end)]
    if holds(actor):
        assert actor.index is not None  # noqa: S101 — holds
        rule(actor.index)  # untyped (C22): refused by name before the rest
        from afterworlds.pipeline.rpg import grapple_ops
        from afterworlds.pipeline.rpg.attacks import _unarmed

        # Untyped, or a held Grapple or Shove, in any offer of the choice; a
        # typed one is the Unarmed Strike's too (classes.md:365, #231 M2).
        for each in proposals[first:end]:
            w = each.weapon_attack
            if (
                w is not None
                and w.unarmed_strike is not None
                and not grapple_ops.live(each, actor.index)
            ):
                _unarmed(each, actor.index)
    problem = None
    if (
        answered is None
        or creature is None
        or answered.reaction_to is not None
        or creature.subject_id != source
        or not _on_actor(answered, actor)
    ):
        problem = (
            "answers a creature's attack or effect on the Sojourner's character "
            "just before it (and its follow-up)"
        )
    elif not holds(actor):
        problem = "is made by a character who has Retaliation"
    elif sel.target.kind != "creature" or sel.target.subject_id != source:
        problem = "is made against the creature that dealt the damage"
    elif _distance(answered, actor, subjects) is not True:
        problem = "answers damage from a creature within 5 feet"
    elif sel.range != "within_reach" or sel.thrown:
        problem = "is one melee attack, within reach and not thrown"
    elif sel.target_within_5_feet is False:
        problem = "is made against a creature within 5 feet"
    elif sel.extra is not None or sel.cleave:
        problem = "is one attack, with no Light, Nick or Cleave extra attack"
    elif sel.mastery or (sel.push_ft is not None and sel.shove_outcome != "push"):
        # shortcut: using a weapon's optional mastery is the player's choice,
        # which the question can't offer yet; offered plain until it can.
        problem = "leaves mastery to the player, who can't be asked it here yet"
    elif offer.retaliation is None:
        problem = (
            "carries your judgment whether its source remains hidden from "
            "them and whether it can see them (retaliation)"
        )
    elif any(
        p.retaliation != offer.retaliation or p.visibility is not offer.visibility
        for p in proposals[first:end]
    ):
        problem = "carries the one judgment and visibility of its trigger"
    elif any(
        w is None or w.model_dump(include=_SCENE) != sel.model_dump(include=_SCENE)
        for w in weapons
    ):
        problem = "states the same scene (target, range, cover, light, hands) as each"
    elif (
        missing := _incomplete(actor, weapons, subjects.get(("creature", str(source))))
    ) is not None:
        problem = missing
    elif not _in_encounter(actor, document):
        problem = "is taken in an encounter, where Reactions are spent"
    elif document is not None and reaction_spent(document, _actor_ref(actor)):
        problem = "needs their Reaction, which is already spent"
    if problem is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{offer.check_label!r}: a Retaliation {problem}",
        )


#: What a Retaliation's offers state about the scene, alike for every means.
_SCENE = {
    "target",
    "range",
    "cover",
    "attacker_light",
    "target_light",
    "distance_ft",  # #231 M2 everyday vision
    "hostiles_within_5_feet",
    "auras_in_range",
    "target_within_5_feet",
    "target_is_enemy",
    "enemies_within_10_feet",
    "hands",
}


def _incomplete(
    actor: TurnCharacter,
    offered: Sequence[WeaponAttackSelection | None],
    target: TurnSubject | None = None,
) -> str | None:
    """Why the offers don't name every way the character could strike back
    once: each melee weapon in their hands (the hand facts) and the Unarmed
    Strike's Damage option. The GameMaster never narrows the player's
    choice. ``None``: complete."""
    from afterworlds.pipeline.rpg.attacks import _weapon
    from afterworlds.pipeline.rpg.hands import check_weapon_grip

    first = offered[0]
    assert first is not None and actor.index is not None  # noqa: S101
    if first.hands is None:
        return "states the hands their character holds"
    eligible: dict[UUID, str] = {}
    for grip in first.hands.held:
        item = next((i for i in actor.items if i.item_id == grip.item_id), None)
        if item is None:
            continue
        try:
            weapon = _weapon(actor.index, item)
            if weapon.range_class is not RangeClass.MELEE:
                continue
            check_weapon_grip(
                actor, first.hands, item, set(weapon.properties), two_handed=False
            )
        except AdjudicationRefusal:
            continue  # not a melee weapon they could attack with as held
        eligible[item.item_id] = item.record_key
    ids = [w.weapon_item_id for w in offered if w is not None and w.weapon_item_id]
    unarmed = [
        (w.unarmed_strike, w.shove_outcome)
        for w in offered
        if w is not None and w.unarmed_strike is not None
    ]
    if len(set(ids)) != len(ids) or len(set(unarmed)) != len(unarmed):
        return "offers each way to strike back once"
    if any(i not in eligible for i in ids):
        return "is made with a melee weapon in their hands"
    missing = sorted(eligible[i] for i in eligible if i not in ids)
    ways = _ways(actor.index, first.hands.free_hands, _larger(actor, target))
    if any(u not in ways for u in unarmed):
        return "offers an Unarmed Strike option the binding types"
    missing += [
        f"{UNARMED_STRIKE} ({o}{f', {s}' if s else ''})"
        for o, s in ways
        if (o, s) not in unarmed
    ]
    if missing:
        return f"offers every way they could strike back, also {', '.join(missing)}"
    return None


def _ways(
    index: AuthorityIndex, free_hands: int, larger: int | None = None
) -> list[tuple[str, str | None]]:
    """The Unarmed Strike's options (rules-glossary.md:1493), in order:
    Damage; once the binding types them, Shove's two outcomes and Grapple
    (with a free hand), each only against a target its typed size limit
    allows (*larger*: how many sizes larger the target is; ``None``: a size
    unknown, so its own preflight decides)."""
    from afterworlds.pipeline.rpg import grapple, grapple_ops

    def allowed(option: str) -> bool:
        if not grapple_ops._typed_option(index, option):  # noqa: SLF001
            return False
        limit = grapple.option_rule(index, option).target_max_sizes_larger
        return larger is None or larger <= limit

    ways: list[tuple[str, str | None]] = [("damage_option", None)]
    if allowed(grapple.SHOVE):
        ways += [(grapple.SHOVE, "push"), (grapple.SHOVE, "prone")]
    if free_hands and allowed(grapple.GRAPPLE):
        ways.append((grapple.GRAPPLE, None))
    return ways


def _larger(actor: TurnCharacter, target: TurnSubject | None) -> int | None:
    """How many sizes larger *target* is than *actor*, or ``None`` where
    either size is unknown."""
    from afterworlds.ingestion.mechanical.representation import CreatureSize
    from afterworlds.pipeline.rpg.attacks import _size

    mine = _size(actor)
    theirs = None if target is None else _size(target)
    if mine is None or theirs is None:
        return None
    sizes = list(CreatureSize)
    return sizes.index(theirs) - sizes.index(mine)


#: What an added Unarmed Strike way copies from the group's first offer:
#: the scene and the stated sight, never a means-specific selection.
_COPIED = _SCENE | {
    "target_sees_attacker",
    "attacker_sees_target",
    "target_at_aimed_location",
    "through_heavily_obscured",
    "target_on_shared_surface",
}


def expand(
    proposals: Sequence[RollProposal],
    actor: TurnCharacter,
    target_of: Callable[[SubjectRef], TurnSubject | None] = lambda _ref: None,
) -> list[RollProposal]:
    """#231 M2: the Unarmed Strike ways each offer group of *actor* (the
    Sojourner's hero) leaves out, added after its last offer from the typed
    binding, so the GameMaster states only its weapons (or one Unarmed
    Strike) and the per-Turn proposal bound counts no derived way. The added
    offers copy the first offer's scene, judgment and visibility; a Shove or
    Grapple uses the judgment's ``target_save``. Run once, as the proposals
    are read (a sequence stores the expanded list, so a resume never
    re-derives); a complete group is returned unchanged. A way the typed
    size limit forbids against the target (*target_of* reads it) is not
    added, as the group's check does not require it. Every group is then
    checked as before (:func:`check_turn`): the player chooses one way, and
    only that offer resolves."""
    index = actor.index
    if index is None or not typed(index) or not holds(actor):
        return list(proposals)
    out: list[RollProposal] = []
    at = 0
    while at < len(proposals):
        if not is_offer(proposals[at]) or proposals[at].actor is not None:
            out.append(proposals[at])
            at += 1
            continue
        # From here on only: an offer before it was already copied out.
        _, end = group(proposals, at)
        offers = proposals[at:end]
        out += [*offers, *_derived(offers, actor, target_of)]
        at = end
    return out


def _derived(
    offers: Sequence[RollProposal],
    actor: TurnCharacter,
    target_of: Callable[[SubjectRef], TurnSubject | None],
) -> list[RollProposal]:
    from afterworlds.pipeline.rpg import grapple

    index = actor.index
    assert index is not None  # noqa: S101 — expand
    seed = offers[0]
    sel = seed.weapon_attack
    if sel is None or sel.hands is None:
        return []  # the group's own check refuses it
    named = {
        (w.unarmed_strike, w.shove_outcome)
        for w in (o.weapon_attack for o in offers)
        if w is not None and w.unarmed_strike is not None
    }
    larger = _larger(actor, target_of(sel.target))
    ways = _ways(index, sel.hands.free_hands, larger)
    missing = [w for w in ways if w not in named]
    saving = [o for o, _ in missing if o != "damage_option"]
    save = None if seed.retaliation is None else seed.retaliation.target_save
    if saving and save is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{seed.check_label!r}: a Retaliation's judgment states target_save, "
            "the creature's own save if they Shove or Grapple it instead",
        )
    push = grapple.option_rule(index, grapple.SHOVE).push_ft if saving else None
    scene = sel.model_dump(include=_COPIED)
    return [
        seed.model_copy(
            update={
                "weapon_attack": WeaponAttackSelection.model_validate(
                    {
                        **scene,
                        "weapon_item_id": None,
                        "unarmed_strike": option,
                        "shove_outcome": outcome,
                        "push_ft": push if outcome == "push" else None,
                        "save_ability": None if option == "damage_option" else save,
                    }
                )
            }
        )
        for option, outcome in missing
    ]


def _unseen(index: AuthorityIndex, component: str, state: AdvantageState) -> str:
    """The typed rule *component* of ``play.combat``'s Unseen Attackers and
    Targets, giving the subject's attack roll *state*, or a refusal."""
    if not any(
        isinstance(f, AdvantageFact)
        and f.roll.actor is RollActor.SUBJECT
        and f.roll.context is RollContext.ATTACK_ROLL
        and f.state is state
        for f in facts_of(index, "play.combat", component)
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"play.combat/{component} is not typed"
        )
    return f"play.combat/{component}"


def unseen_target(proposal: RollProposal, index: AuthorityIndex) -> str | None:
    """The typed Disadvantage of attacking a target you can't see
    (``play.combat/unseen_target``), where the GameMaster judged that an
    offered Retaliation's source remains hidden; ``None`` otherwise. Never
    from the roll's visibility."""
    judged = proposal.retaliation
    if not is_offer(proposal) or judged is None or not judged.source_remains_hidden:
        return None
    return _unseen(index, "unseen_target", AdvantageState.DISADVANTAGE)


def unseen_attacker(proposal: RollProposal, index: AuthorityIndex) -> str | None:
    """The typed Advantage of attacking a creature that can't see you
    (``play.combat/unseen_attacker``), where the GameMaster judged that an
    offered Retaliation's source can't see the character; ``None``
    otherwise. With :func:`unseen_target` too, the two cancel (the general
    rule), as the attack's expression does."""
    judged = proposal.retaliation
    if not is_offer(proposal) or judged is None or not judged.unseen_by_source:
        return None
    return _unseen(index, "unseen_attacker", AdvantageState.ADVANTAGE)


# ---------------------------------------------------------------------------
# As the Turn resolves
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Trigger:
    """The damage an offer answers, by the operation it starts at."""

    trigger_id: str


def _taken(record: ResolvedAdjudicationRecord, actor: TurnCharacter) -> int:
    """The damage a creature operation's record says *actor* took (after its
    responses; temporary Hit Points absorbing it still count)."""
    provenance = json.loads(record.modifiers_json)
    operation = provenance.get("operation")
    if operation == Operation.CREATURE_ATTACK.value:
        return sum(int(d.get("taken", 0)) for d in provenance.get("damage") or ())
    if operation == Operation.CREATURE_SAVE_EFFECT.value:
        return sum(
            int((t.get("damage") or {}).get("taken", 0))
            for t in provenance.get("targets") or ()
            if str((t.get("subject") or {}).get("subject_id")) == str(actor.subject_id)
        )
    return 0  # not triggered, or lapsed: nothing was dealt


def trigger(
    proposals: Sequence[RollProposal],
    records: Sequence[ResolvedAdjudicationRecord],
    index: int,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    document: TurnCoordination | None,
) -> Trigger | str:
    """The trigger of the offers starting at *index*, on the state the Turn's
    earlier operations left (*actor*, *subjects*, *document*), or why it was
    not triggered."""
    start = _block_start(proposals, index)
    source = _source(proposals[index])
    if sum(_taken(r, actor) for r in records[start:index]) <= 0:
        return "no_damage"
    state = actor.stored.state
    hp, death = state.hit_points, state.death_state
    if (death is not None and death.dead) or hp is None or hp.current <= 0:
        return "down"
    if cannot_act(actor, ActionCost.REACTION) is not None:
        return "cannot_react"
    if document is not None and reaction_spent(document, _actor_ref(actor)):
        return "reaction_spent"
    creature = subjects.get(("creature", str(source)))
    dead = creature is None or (
        creature.stored.state.death_state is not None
        and creature.stored.state.death_state.dead
    )
    if dead:
        return "source_dead"
    return Trigger(trigger_id=f"{PREFIX}{source}:{start}")


ASKED = (
    "You took damage from a creature within 5 feet of you. Use your "
    "Reaction to make one melee attack against it (Retaliation)?"
)
#: Said only where the binding leaves the Unarmed Strike's Grapple and Shove
#: untyped; a question stored with it on a typed binding still replays.
UNTYPED_WAYS = " An Unarmed Strike's Grapple and Shove can't be resolved here yet."


def reproduces(stored: str, built: str) -> bool:
    """Whether a stored Retaliation question's *stored* prompt is *built*,
    as asked now or as asked before the typed Grapple and Shove dropped
    :data:`UNTYPED_WAYS`."""
    return stored == built or (built == ASKED and stored == ASKED + UNTYPED_WAYS)


def request(actor: TurnCharacter, weapons: Sequence[str]) -> DecisionRequest:
    """The player's question: one option per offered means (their own
    weapon, or an Unarmed Strike), and letting it go. It never names the
    source or carries the GameMaster's judgment."""
    typed_ways = actor.index is not None and len(_ways(actor.index, 1)) > 1
    return DecisionRequest(
        decider=("character", str(actor.subject_id)),
        prompt=ASKED + ("" if typed_ways else UNTYPED_WAYS),
        options=(
            *(
                DecisionOption(f"{TAKE}:{k}", f"Strike back with {weapon}", ())
                for k, weapon in enumerate(weapons)
            ),
            DecisionOption(LET_GO, "Let it go", ()),
        ),
        source_refs=(SOURCE,),
    )


def weapons(actor: TurnCharacter, offers: Sequence[RollProposal]) -> list[str]:
    """Each offer's means, named from the character's own sheet."""
    held = {i.item_id: i.record_key for i in actor.items}
    names = []
    for offer in offers:
        sel = offer.weapon_attack
        if sel is not None and sel.unarmed_strike is not None:
            names.append(
                {
                    "grapple_option": "an Unarmed Strike (Grapple)",
                    "shove_option": f"an Unarmed Strike (Shove: {sel.shove_outcome})",
                }.get(sel.unarmed_strike, "an Unarmed Strike (damage)")
            )
            continue
        key = "weapon"
        if sel is not None and sel.weapon_item_id is not None:
            key = held.get(sel.weapon_item_id, "weapon")
        names.append("your " + key.rsplit(".", 1)[-1].replace("_", " "))
    return names


def chosen(record: ResolvedAdjudicationRecord) -> str | None:
    """The player's answer the first offer of a group recorded, or ``None``
    when it was not triggered (no question)."""
    provenance = json.loads(record.modifiers_json)
    found = provenance.get("retaliation")
    if isinstance(found, dict):
        return str(found["choice"])
    choice = provenance.get("choice")
    return None if choice is None else str(choice)


def _record(
    gm_cheating: bool,
    provenance: dict[str, object],
    visibility: RollVisibility,
    source: str,
    reaction: ReactionRef | None = None,
) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label=LABEL,
        visibility=visibility,
        expression="",
        raw_rolls=(),
        modifiers_json=json.dumps(provenance, sort_keys=True),
        total=0,
        outcome="undetermined",
        sheet_effects=(),
        source=source,  # type: ignore[arg-type]
        gm_cheating_at_roll=gm_cheating,
        reaction=reaction,
    )


def not_triggered(
    proposal: RollProposal, gm_cheating: bool, reason: str
) -> ResolvedAdjudicationRecord:
    """An offer whose trigger did not happen: no question, no die, nothing
    spent, and hidden, so it never tells the player a hidden attack missed."""
    return _record(
        gm_cheating,
        {
            "operation": proposal.operation,
            "reaction_to": proposal.reaction_to,
            "retaliation": "not_triggered",
            "reason": reason,
        },
        RollVisibility.HIDDEN,
        "hidden",
    )


def not_chosen(
    proposal: RollProposal, gm_cheating: bool, choice: str
) -> ResolvedAdjudicationRecord:
    """An offered weapon the player did not strike back with: nothing rolled
    or spent, hidden."""
    return _record(
        gm_cheating,
        {
            "operation": proposal.operation,
            "reaction_to": proposal.reaction_to,
            "retaliation": "not_chosen",
            "choice": choice,
        },
        RollVisibility.HIDDEN,
        "hidden",
    )


def _backend(
    proposal: RollProposal, found: Trigger, actor: TurnCharacter, choice: str
) -> dict[str, object]:
    """What the record keeps for audit, never for the player: the trigger, the
    answer, the typed authority and the GameMaster's judgment with its basis."""
    assert actor.index is not None  # noqa: S101 — checked before any die
    judged = proposal.retaliation
    return {
        "trigger_id": found.trigger_id,
        "choice": choice,
        "authorities": rule(actor.index).authorities,
        "judgment": None if judged is None else judged.model_dump(mode="json"),
    }


def declined(
    proposal: RollProposal,
    gm_cheating: bool,
    found: Trigger,
    actor: TurnCharacter,
) -> ResolvedAdjudicationRecord:
    """The player let it go: their Reaction stays unspent."""
    reactor = SubjectRef(kind="character", subject_id=actor.subject_id)
    return _record(
        gm_cheating,
        {
            "operation": Operation.DECLINE_REACTION.value,
            "reaction_to": found.trigger_id,
            "subject": reactor.model_dump(mode="json"),
            "retaliation": _backend(proposal, found, actor, LET_GO),
        },
        proposal.visibility,
        "player",
        ReactionRef(trigger_id=found.trigger_id, reactor=reactor, taken=False),
    )


def taken(
    proposal: RollProposal,
    record: ResolvedAdjudicationRecord,
    found: Trigger,
    actor: TurnCharacter,
    choice: str,
) -> ResolvedAdjudicationRecord:
    """The resolved attack's *record*, as the Reaction it spends."""
    provenance = json.loads(record.modifiers_json)
    provenance["retaliation"] = _backend(proposal, found, actor, choice)
    return record.model_copy(
        update={
            "check_label": LABEL,
            "modifiers_json": json.dumps(provenance, sort_keys=True),
            "reaction": ReactionRef(
                trigger_id=found.trigger_id,
                reactor=SubjectRef(kind="character", subject_id=actor.subject_id),
                taken=True,
            ),
        }
    )


def lapse(subject: TurnSubject | None) -> bool:
    """Whether a creature's later attack or effect in the Turn lapses: an
    earlier operation of the Turn left the creature dead or unable to act
    (a taken Retaliation). Its check before any die passed on the state the
    Turn read, so only an earlier operation can have done this."""
    if not isinstance(subject, TurnCreature):
        return False
    death = subject.stored.state.death_state
    return (death is not None and death.dead) or cannot_act(
        subject, ActionCost.ACTION
    ) is not None
