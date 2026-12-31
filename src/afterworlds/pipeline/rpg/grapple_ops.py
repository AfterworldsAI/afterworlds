"""CRD Issue 15d (#231) M2 P1-04: Grapple, Shove and ending a grapple as
live operations over the :mod:`.grapple` kernel.

* **Grapple and Shove** are an Unarmed Strike's options (rules-glossary.md
  :1493), so a ``weapon_attack`` naming ``grapple_option``/``shove_option``:
  one of the Attack action's attacks, or the one melee attack of an
  Opportunity Attack (:1121) or a Retaliation (classes.md:365), each "with a
  weapon or an Unarmed Strike". It runs here once the binding types the
  option (:func:`live`); otherwise it takes the attack path and keeps that
  path's refusal (C27). Its rules are certified as a pinned set
  (:func:`.capability.certify_grapple`) beside ``weapon_attack``'s own.
* **The save is the target's choice** (:1499, :1501 "it chooses which"): the
  Sojourner chooses for their hero, asked through the decision source before
  the die and resumed once; a stated choice for the hero is refused (no
  override). The GameMaster states it for a companion or a creature. A
  Shove's outcome is the attacker's choice.
* **The escape's check is the escapee's choice** (:842, "a Strength
  (Athletics) or Dexterity (Acrobatics) check"), on the same terms:
  ``escape_grapple``. The grappler's free release: ``release_grapple``.
* **Automatic end** (:842): :func:`ended` clears each grapple whose grappler
  an operation leaves Incapacitated, and a Shove that pushes its own
  grappled target out of the grappler's reach ends that grapple. A push that
  could carry a subject out of another grapple's range refuses before any
  die: that distance is not established.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ConditionKind,
    RollActor,
    RollContext,
    Skill,
)
from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import RollPurpose, RollVisibility
from afterworlds.models.rpg import (
    ContestParticipant,
    HandFacts,
    RollProposal,
    SheetEffect,
    SubjectRef,
)
from afterworlds.pipeline.rpg import attacks, contests, grapple, martial, tactical
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_grapple,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    DiceService,
    RollRequest,
    decide,
    request,
)
from afterworlds.pipeline.rpg.mastery import reference
from afterworlds.pipeline.rpg.spatial_turn import body_state
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnSubject,
    with_effects,
)

__all__ = [
    "check_hands",
    "ended",
    "escape_cost",
    "is_hero",
    "live",
    "possible_conditions",
    "prepare",
    "resolve",
]

ESCAPE = Operation.ESCAPE_GRAPPLE.value
RELEASE = Operation.RELEASE_GRAPPLE.value
OPERATIONS = (ESCAPE, RELEASE)
_OPTIONS = (grapple.GRAPPLE, grapple.SHOVE)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _key(ref: SubjectRef | SubjectReference) -> tuple[str, str]:
    return ref.kind, str(ref.subject_id)


def is_hero(subject: TurnSubject) -> bool:
    """The Sojourner's own character: a character no companion record binds
    (a sheet that is neither fails closed at the decision source)."""
    return (
        isinstance(subject, TurnCharacter) and subject.zero_hit_point_treatment is None
    )


def _typed_option(index: object, option: str) -> bool:
    # Matched by family value, as the kernel does (UnarmedStrikeOptionFact's).
    return index is not None and any(
        getattr(getattr(type(f), "FAMILY", None), "value", None)
        == "unarmed_strike_option"
        for f in facts_of(index, grapple.UNARMED_STRIKE, option)  # type: ignore[arg-type]
    )


def live(proposal: RollProposal, index: object) -> bool:
    """Whether *proposal* is an Unarmed Strike's Grapple or Shove this binding
    types (C28): routed here. Otherwise the attack path keeps its refusal."""
    sel = proposal.weapon_attack
    return (
        proposal.operation == Operation.WEAPON_ATTACK.value
        and sel is not None
        and sel.unarmed_strike in _OPTIONS
        and _typed_option(index, sel.unarmed_strike)
    )


def _subject(
    ref: SubjectRef,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> TurnSubject:
    return contests._subject(ref, actor, subjects)  # noqa: SLF001


def check_hands(
    actor: TurnSubject, hands: HandFacts | None, subjects: Iterable[TurnSubject]
) -> None:
    """A grapple holds one of its grappler's hands (:840, :1499): stated
    hand facts that leave no hand for each grapple it holds refuse."""
    if hands is None:
        return
    held = grapple.grapples_held(actor, subjects)
    used = sum(h.hands for h in hands.held) + hands.free_hands
    if held and used + held > 2:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the hand facts leave no hand for the {held} grapple(s) the "
            "character holds; a grappling hand is neither free nor holding",
        )


# ---------------------------------------------------------------------------
# Grapple and Shove (weapon_attack)
# ---------------------------------------------------------------------------

#: Weapon selections an Unarmed Strike's Grapple or Shove never makes.
_WEAPON_ONLY = (
    "two_handed",
    "thrown",
    "ammunition_item_id",
    "knock_out",
    "mastery",
    "cleave",
)


@dataclass(frozen=True)
class PreparedRoute:
    certificate: Certificate
    rules: dict[str, str]
    prepared: grapple.PreparedOption
    target: TurnSubject
    #: The save is the Sojourner's hero's, asked before the die.
    asks: bool
    #: The shover's own grapples on the target its push ends.
    pushed_out: tuple[SheetEffect, ...]


def _prepare_route(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    asked: AbilityScore | None = None,
) -> PreparedRoute:
    sel = proposal.weapon_attack
    assert sel is not None and sel.unarmed_strike is not None  # noqa: S101
    index = actor.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(Operation.WEAPON_ATTACK, index)
    rules = certify_grapple(index)
    target = subjects.get(_key(sel.target))
    if target is None or target.index is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the target is not in play")
    certify(Operation.WEAPON_ATTACK, target.index)
    certify_grapple(target.index)
    option = sel.unarmed_strike
    where = f"{grapple.UNARMED_STRIKE}/{option}"
    named = [f for f in _WEAPON_ONLY if getattr(sel, f) not in (None, False)]
    if proposal.grapple_end is not None:
        named.append("grapple_end")
    if sel.extra not in (None, "martial_arts"):
        named.append(f"{sel.extra} extra attack")
    if named:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{where} takes no {', '.join(named)}"
        )
    rule = grapple.option_rule(index, option)
    pushing = option == grapple.SHOVE and sel.shove_outcome == "push"
    if sel.push_ft != (rule.push_ft if pushing else None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"push_ft is {rule.push_ft} for a Shove's push and null otherwise",
        )
    if sel.ability not in (None, "strength", "dexterity"):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{where}'s DC uses Strength, or Dexterity by Dexterous Attacks",
        )
    dexterous = sel.ability == "dexterity"
    arts = None
    if dexterous or sel.extra == "martial_arts":
        arts = attacks.martial_arts_for(actor, sel.hands, None)
    if sel.extra == "martial_arts" and (arts is None or not arts.bonus_unarmed_strike):
        # Martial Arts' Bonus Unarmed Strike (classes.md:5064) is an Unarmed
        # Strike, so it may Grapple or Shove (rules-glossary.md:1493).
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "only a Monk whose Martial Arts applies makes an Unarmed Strike as a "
            "Bonus Action",
        )
    hero = is_hero(target)
    if hero and sel.save_ability is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{where}'s save is the Sojourner's own choice for their character "
            "(it chooses which): it is asked, never stated",
        )
    stated = None if sel.save_ability is None else AbilityScore(sel.save_ability)
    # Preflight checks the hero's case with the rule's first save; the
    # answer replaces it at resolution.
    ability = asked or stated or (rule.save_abilities[0] if hero else None)
    check_hands(actor, sel.hands, subjects.values())
    pushed_out: tuple[SheetEffect, ...] = ()
    if pushing:
        pushed_out = _pushed_out(actor, target, subjects, rule.push_ft or 0)
    prepared = grapple.prepare_option(
        actor,
        target,
        option,
        save_ability=ability,
        within_reach=sel.range == "within_reach",
        hands=sel.hands,
        subjects=subjects.values(),
        shove_outcome=sel.shove_outcome,
        dexterous=dexterous,
        martial_arts_gate=(
            None
            if not dexterous or not martial.martial_arts_typed(index)
            else arts is not None
        ),
    )
    return PreparedRoute(
        certificate, rules, prepared, target, hero and asked is None, pushed_out
    )


def _pushed_out(
    shover: TurnCharacter,
    target: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
    push_ft: int,
) -> tuple[SheetEffect, ...]:
    """The shover's own grapples on *target* its push ends: the target was
    within its reach, at least 5 feet off, and is pushed straight away, so
    past a reach of under 5 + *push_ft* feet. Any other grapple the push
    touches (another grappler's on the target, or one the target holds) is
    :mod:`.grapple_moves`' to judge: ended by the map's distance when the
    push is mapped, refused before any die when it is not."""
    del subjects  # the other links are grapple_moves.plan_pushes'
    me = reference(shover)
    assert shover.index is not None  # noqa: S101
    reach = grapple._reach_ft(shover.index)  # noqa: SLF001
    return tuple(
        grapple._clear(target, c)  # noqa: SLF001
        for c in target.stored.state.conditions or ()
        if c.condition is ConditionKind.GRAPPLED
        and c.referent == me
        and 5 + push_ft > reach
    )


def _ask(
    dice: object,
    who: TurnSubject,
    prompt: str,
    options: tuple[tuple[str, str], ...],
    source: str,
) -> str:
    """The Sojourner's own choice for their hero, through the decision
    source (a pause, resumed once); no source refuses: nothing is chosen
    for them."""
    chosen = decide(
        dice,
        DecisionRequest(
            decider=_key(reference(who)),
            prompt=prompt,
            options=tuple(DecisionOption(i, label, ()) for i, label in options),
            source_refs=(source,),
        ),
    )
    if chosen is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{source}: the Sojourner's choice for their character is asked "
            "through the turn; it was not asked here",
        )
    return chosen


@dataclass(frozen=True)
class Resolved:
    expression: str
    raw_rolls: tuple[int, ...]
    total: int
    dc: int | None
    #: The actor's: a Grapple/Shove ``success`` when the target failed its
    #: save, an escape's when it escaped; ``undetermined`` for a release.
    outcome: str
    effects: tuple[SheetEffect, ...]
    provenance: dict[str, object]

    @property
    def provenance_json(self) -> str:
        return json.dumps(self.provenance, sort_keys=True)


def _resolve_route(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    dice: DiceService,
) -> Resolved:
    route = _prepare_route(proposal, actor, subjects)
    choice = "gamemaster"
    if route.asks:
        rule = route.prepared.rule
        option = route.prepared.option
        picked = _ask(
            dice,
            route.target,
            f"{'Grapple' if option == grapple.GRAPPLE else 'Shove'}: which saving "
            "throw do you make against it?",
            tuple(
                (a.value, f"{a.value.title()} saving throw")
                for a in rule.save_abilities
            ),
            f"{grapple.UNARMED_STRIKE}/{option}",
        )
        route = _prepare_route(proposal, actor, subjects, AbilityScore(picked))
        choice = "sojourner"
    effects, out = grapple.resolve_option(route.prepared, actor, route.target, dice)
    if out["result"] == "pushed":
        effects = [*effects, *route.pushed_out]
    save = out["save"]
    assert isinstance(save, dict)  # noqa: S101
    option = "Grapple" if route.prepared.option == grapple.GRAPPLE else "Shove"
    return Resolved(
        expression=route.prepared.save.expression,
        raw_rolls=tuple(save["raw_rolls"]),
        total=save["total"] if save["total"] is not None else 0,
        dc=route.prepared.dc,
        outcome="failure" if out["result"] == "resisted" else "success",
        effects=tuple(effects),
        provenance={
            **out,
            "weapon": f"Unarmed Strike ({option})",
            "unarmed_strike": route.prepared.option,
            "save_chosen_by": choice,
            "ended_by_push": [json.loads(e.value_json) for e in route.pushed_out],
            "target": {
                "kind": _key(reference(route.target))[0],
                "subject_id": str(route.target.subject_id),
            },
            "certificate": route.certificate.as_json(),
            "grapple_rules": route.rules,
        },
    )


# ---------------------------------------------------------------------------
# escape_grapple, release_grapple
# ---------------------------------------------------------------------------


def _ending(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> tuple[TurnSubject, SubjectReference, Certificate]:
    sel = proposal.grapple_end
    if sel is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} names the grapple (grapple_end)",
        )
    if proposal.operation == RELEASE and sel.skill is not None:
        raise _refuse(RefusalKind.INVALID_SELECTION, "a release makes no check")
    from afterworlds.pipeline.rpg.rage import _OTHER_SELECTIONS

    foreign = [
        n
        for n in (*_OTHER_SELECTIONS, "rage", "help")
        if n != "grapple_end" and getattr(proposal, n, None) is not None
    ]
    if foreign:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} names its grapple only, not: {', '.join(foreign)}",
        )
    # Who ends it: the escapee escapes, the grappler releases. A character
    # does so in its own resolution (the hero's Turn, or its companion
    # Turn); a creature, as the GameMaster proposes it.
    ender = sel.grappler if proposal.operation == RELEASE else sel.grappled
    if ender.kind == "character" and ender.subject_id != actor.subject_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation} is the "
            f"{'grappler' if proposal.operation == RELEASE else 'escapee'}'s own: "
            "a character ends its grapple as the acting character",
        )
    grappled = _subject(sel.grappled, actor, subjects)
    assert grappled.index is not None  # noqa: S101 — _subject read it
    certificate = certify(Operation(proposal.operation or ""), grappled.index)
    grappler = SubjectReference(
        kind=sel.grappler.kind, subject_id=sel.grappler.subject_id
    )
    return grappled, grappler, certificate


@dataclass(frozen=True)
class PreparedEscape:
    grappled: TurnSubject
    check: grapple.EscapeCheck
    participant: contests.PreparedParticipant
    asks: bool
    choices: tuple[tuple[AbilityScore, Skill], ...]


def _prepare_escape(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    asked: Skill | None = None,
) -> PreparedEscape:
    grappled, grappler, _ = _ending(proposal, actor, subjects)
    sel = proposal.grapple_end
    assert sel is not None and grappled.index is not None  # noqa: S101
    rule = grapple.escape_rule(grappled.index)
    choices = tuple(
        (c.ability, c.skill)
        for c in rule.checks
        if c.actor is RollActor.SUBJECT
        and c.context is RollContext.ABILITY_CHECK
        and c.ability is not None
        and c.skill is not None
    )
    if not choices:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{grapple.GRAPPLING}/{grapple.ENDING_A_GRAPPLE} types no escape check",
        )
    hero = is_hero(grappled)
    if hero and sel.skill is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the escape's check is the Sojourner's own choice for their "
            "character: it is asked, never stated",
        )
    if not hero and sel.skill is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the escapee's check (Athletics or Acrobatics) is its own choice, "
            "stated by the GameMaster for a companion or a creature",
        )
    skill = asked or (Skill(sel.skill) if sel.skill else choices[0][1])
    ability = next((a for a, s in choices if s is skill), None)
    if ability is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{grapple.GRAPPLING}/{grapple.ENDING_A_GRAPPLE} admits no "
            f"{skill.value} check",
        )
    check = grapple.prepare_escape(grappled, grappler, ability, skill)
    participant = contests._participant(  # noqa: SLF001
        ContestParticipant(
            subject=sel.grappled, ability=ability.value, skill=skill.value
        ),
        actor,
        subjects,
        Operation.ESCAPE_GRAPPLE,
        proposal.source_sight,
    )
    return PreparedEscape(grappled, check, participant, hero and asked is None, choices)


def _resolve_escape(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    dice: DiceService,
) -> Resolved:
    escape = _prepare_escape(proposal, actor, subjects)
    source = f"{grapple.GRAPPLING}/{grapple.ENDING_A_GRAPPLE}"
    choice = "gamemaster"
    if escape.asks:
        picked = _ask(
            dice,
            escape.grappled,
            "Escape the grapple: which check do you make?",
            tuple(
                (s.value, f"{a.value.title()} ({s.value.title()})")
                for a, s in escape.choices
            ),
            source,
        )
        escape = _prepare_escape(proposal, actor, subjects, Skill(picked))
        choice = "sojourner"
    part, check = escape.participant, escape.check
    drawn = request(
        dice,
        part.expression,
        RollRequest(
            purpose=RollPurpose.SKILL_CHECK,
            roller=part.key,
            label=part.label("check"),
            modifiers=tuple((k, v, ESCAPE) for k, v in part.breakdown.items()),
            dc=check.dc,
            source_refs=(source,),
        ),
    )
    total = drawn.chosen + part.modifier
    # #231 M2 everyday: Tactical Mind on a failed escape (R-TM-1).
    pushed = (
        tactical.push(
            escape.grappled,
            dice,
            total=total,
            dc=check.dc,
            skill=True,
            hidden=proposal.visibility is RollVisibility.HIDDEN,
        )
        if isinstance(escape.grappled, TurnCharacter)
        else None
    )
    if pushed is not None:
        total += pushed.bonus
    effects, out = grapple.escape_outcome(escape.grappled, check, total)
    return Resolved(
        expression=part.expression,
        raw_rolls=tuple(drawn.raw_rolls),
        total=total,
        dc=check.dc,
        outcome="success" if out["result"] == "escaped" else "failure",
        effects=(
            *effects,
            *(pushed.effects if pushed is not None else ()),
            *contests.spend_help(part),
        ),
        provenance={
            **out,
            **({"tactical_mind": pushed.record} if pushed is not None else {}),
            "operation": ESCAPE,
            "instance_id": check.instance.instance_id,
            "ability": check.ability.value,
            "skill": check.skill.value,
            "skill_chosen_by": choice,
            "modifier": part.modifier,
            "breakdown": part.breakdown,
            "advantage_sources": list(part.advantage_sources),
            "disadvantage_sources": list(part.disadvantage_sources),
            "certificate": part.certificate.as_json(),
            "authorities": part.templates,
        },
    )


def _resolve_release(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> Resolved:
    grappled, grappler, certificate = _ending(proposal, actor, subjects)
    effects = grapple.release(grappled, grappler)
    return Resolved(
        expression="",
        raw_rolls=(),
        total=0,
        dc=None,
        outcome="undetermined",
        effects=tuple(effects),
        provenance={
            "operation": RELEASE,
            "result": "released",
            "instance_id": json.loads(effects[0].value_json)["instance_id"],
            # Every grapple it held on the creature (one per hand, :840).
            "instance_ids": [json.loads(e.value_json)["instance_id"] for e in effects],
            "certificate": certificate.as_json(),
        },
    )


def prepare(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> None:
    """Validate a routed Grapple/Shove, an escape or a release, or refuse
    before any die or effect."""
    if proposal.operation == ESCAPE:
        escape = _prepare_escape(proposal, actor, subjects)
        if escape.asks:
            # Every answer the Sojourner may give is checked before the pause.
            for _, skill in escape.choices:
                _prepare_escape(proposal, actor, subjects, skill)
    elif proposal.operation == RELEASE:
        grappled, grappler, _ = _ending(proposal, actor, subjects)
        grapple.release(grappled, grappler)
    else:
        route = _prepare_route(proposal, actor, subjects)
        if route.asks:
            for ability in route.prepared.rule.save_abilities:
                _prepare_route(proposal, actor, subjects, ability)


def check_asks(
    proposals: Iterable[RollProposal],
    hero: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    sequences: bool,
    resolver: Callable[
        [RollProposal, TurnCharacter, dict[tuple[str, str], TurnSubject]],
        tuple[TurnCharacter, dict[tuple[str, str], TurnSubject]],
    ],
) -> None:
    """Refuse, before any die, a Grapple, Shove or escape whose choice is the
    Sojourner's for their character where it can't be asked: no sequence to
    pause in, or a hidden roll (a hidden roll asks nothing, #231 Owner ruling
    of 12 Dec; whether a hidden one may ask is the Owner's, not decided here)."""
    for proposal in proposals:
        if proposal.operation not in (ESCAPE, Operation.WEAPON_ATTACK.value):
            continue
        actor, around = resolver(proposal, hero, subjects)
        if not asks_sojourner(proposal, actor, around):
            continue
        if not sequences:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r}: the Sojourner chooses for their "
                "character, and no action-resolution sequence can be persisted "
                "here to ask",
            )
        if proposal.visibility is RollVisibility.HIDDEN:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{proposal.check_label!r}: the Sojourner chooses for their "
                "character, which a hidden roll can't ask",
            )


def asks_sojourner(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> bool:
    """Whether *proposal* (one this module runs) asks the Sojourner a choice
    for their character before its die: the hero's save against a Grapple or
    Shove, or the check of its escape. The service refuses one, before any
    die, where no sequence can ask it or its roll is hidden."""
    if proposal.operation == ESCAPE:
        sel = proposal.grapple_end
        if sel is None or sel.skill is not None:
            return False
        return is_hero(_subject(sel.grappled, actor, subjects))
    sel_attack = proposal.weapon_attack
    if not live(proposal, actor.index) or sel_attack is None:
        return False
    target = subjects.get(_key(sel_attack.target))
    return target is not None and is_hero(target) and sel_attack.save_ability is None


def resolve(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    dice: DiceService,
) -> Resolved:
    if proposal.operation == ESCAPE:
        return _resolve_escape(proposal, actor, subjects, dice)
    if proposal.operation == RELEASE:
        return _resolve_release(proposal, actor, subjects)
    return _resolve_route(proposal, actor, subjects, dice)


def possible_conditions(
    proposal: RollProposal,
) -> dict[tuple[str, str], frozenset[ConditionKind]]:
    """The condition a routed Grapple or Shove could give its target (an
    escape or release only ends one)."""
    sel = proposal.weapon_attack
    if sel is None:
        return {}
    key = _key(sel.target)
    if sel.unarmed_strike == grapple.GRAPPLE:
        return {key: frozenset({ConditionKind.GRAPPLED})}
    if sel.shove_outcome == "prone":
        return {key: frozenset({ConditionKind.PRONE})}
    return {}


def escape_cost(subject: TurnSubject) -> ActionCost:
    """The typed cost of an escape (``grapple_escape.cost``)."""
    assert subject.index is not None  # noqa: S101
    return grapple.escape_rule(subject.index).cost


# ---------------------------------------------------------------------------
# Automatic end
# ---------------------------------------------------------------------------


def ended(
    effects: tuple[SheetEffect, ...],
    actor: TurnSubject,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> tuple[SheetEffect, ...]:
    """*effects* and the clears of every grapple whose grappler they leave
    Incapacitated (or dead), on *subjects* as the operation read them, when
    the binding types that end (``grapple_escape``; untyped, unchanged).
    An effect naming no subject is the acting character's."""
    me = _key(reference(actor))
    if actor.index is None:
        return effects
    try:
        rule = grapple.escape_rule(actor.index)
    except AdjudicationRefusal:
        return effects  # untyped (C27): no automatic end is executed
    if not rule.ends_if_grappler_incapacitated:
        return effects

    def owner(e: SheetEffect) -> tuple[str, str]:
        return me if e.subject_id is None else (str(e.subject_kind), str(e.subject_id))

    out_of_it: set[SubjectReference] = set()
    for key in {owner(e) for e in effects}:
        subject = actor if key == me else subjects.get(key)
        if (
            subject is None
            or subject.index is None
            or subject.stored.state.conditions is None
        ):
            continue
        mine = [e for e in effects if owner(e) == key]
        # Dead, Incapacitated (recorded or implied) or at 0 Hit Points: the
        # same reading a move's space uses (spatial_turn.body_state).
        if body_state(with_effects(subject, mine)) is not None:
            out_of_it.add(reference(subject))
    if not out_of_it:
        return effects
    cleared = {
        json.loads(e.value_json).get("instance_id")
        for e in effects
        if e.operation == "clear_condition"
    }
    extra: list[SheetEffect] = []
    others = [s for k, s in subjects.items() if k != me]
    for subject in (actor, *others):
        for c in subject.stored.state.conditions or ():
            if (
                c.condition is ConditionKind.GRAPPLED
                and c.referent in out_of_it
                and c.instance_id not in cleared
            ):
                extra.append(grapple._clear(subject, c))  # noqa: SLF001
    return (*effects, *extra)
