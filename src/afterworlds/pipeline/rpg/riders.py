"""Attack riders — CRD Issue 15d (#231) M2: Reckless Attack, Berserker
Frenzy, Steady Aim, Cunning Strike and Hunter's Prey.

Readers of each feature's typed rule (schema 40 / C28, read by landed class
through :func:`.martial.typed_facts`, as :mod:`.martial` reads its own). On a
binding that types none (C27) each reader returns ``None`` and its caller
refuses before any die. A value comes only from a
typed fact of the actor's own binding; gain follows the sheet
(:func:`.martial.class_level`).

* Reckless Attack is the attacker's choice on its first attack roll of its
  own turn (``reckless_attack``). It is an active effect on the Barbarian
  until the start of its next turn: its attack rolls using Strength have
  Advantage, and attack rolls against it have Advantage (read by
  :mod:`.attacks` and :mod:`.creature_attacks`).
* Frenzy is automatic: while raging, after attacking recklessly this turn,
  the first target hit with a Strength attack takes Rage Damage's count of
  extra dice, once per turn.
* Steady Aim (``steady_aim``) is a Bonus Action stated with the attack it
  aims: unmoved this turn, Advantage on that attack, Speed 0 to the end of
  the turn (an active effect; the hero's movement holds on it).
* Cunning Strike (``cunning_strike``) forgoes Sneak Attack dice before
  rolling for an effect after the damage. Trip is executed; Poison (its
  repeated save) and Withdraw (its movement) are refused by name.
* Hunter's Prey reads the sheet's recorded option: Colossus Slayer's extra
  die is automatic, once per turn on any turn; Horde Breaker's further
  attack is refused by name. The option is swapped on a rest
  (:func:`prey_options`, read by :mod:`.rest`).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionEconomyFact,
    AdvantageFact,
    BonusDiceDamageFact,
    DieCostFact,
    DieCostRuleFact,
    EffectDurationFact,
    EffectLastsFact,
    EffectOptionChoiceFact,
    FeatRuleFact,
    FeatureOptionSelectionFact,
    FeatureSaveDcFact,
    FeatureTriggerFact,
    FollowUpAttackFact,
    HalfSpeedUnprovokedMoveFact,
    ItemPossessionRequirementFact,
    SaveRiderFact,
    SpeedModificationFact,
    UnmovedThisTurnRequirementFact,
    WeaponHitExtraDamageFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ChoiceRecord,
    Dnd5eCharacterState,
    OptionChoice,
)
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import martial
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex

__all__ = [
    "COLOSSUS_USE",
    "CUNNING_STRIKE",
    "FRENZY",
    "FRENZY_USE",
    "HUNTERS_PREY",
    "RECKLESS",
    "SAVAGE_ATTACKER",
    "SAVAGE_USE",
    "savage_attacker",
    "savage_typed",
    "STEADY_AIM",
    "STEADY_AIM_USE",
    "Cunning",
    "Dice",
    "colossus_slayer",
    "cunning_strike",
    "frenzy",
    "holds",
    "prey_option",
    "prey_options",
    "HORDE_ATTACK",
    "HORDE_ATTACKED",
    "HORDE_USE",
    "PREY_COMPONENT",
    "UNARMED",
    "check_horde_map",
    "attested",
    "GRAPPLER",
    "GRAPPLER_ADVANTAGE",
    "PUNCH_AND_GRAB",
    "grappler",
    "grappler_typed",
    "holds_grappler",
    "check_repeat_saves",
    "expiring",
    "poison_then_edge",
    "horde_attack",
    "horde_attacked",
    "horde_breaker",
    "horde_follows",
    "horde_trigger",
    "reckless",
    "refuse_aim_after_move",
    "repeat_saves",
    "steady_aim",
]

RECKLESS = "classes.barbarian.reckless_attack"
FRENZY = "classes.barbarian.path_of_the_berserker.frenzy"
STEADY_AIM = "classes.rogue.steady_aim"
CUNNING_STRIKE = "classes.rogue.cunning_strike"
HUNTERS_PREY = "classes.ranger.hunter.hunters_prey"
PREY_COMPONENT = "hunters_prey"
_RAGE = "classes.barbarian.rage"
#: Once-per-turn uses: Frenzy's (its own turn only, after Reckless Attack),
#: Steady Aim's (beside the Bonus Action), Colossus Slayer's (any turn).
FRENZY_USE = f"{FRENZY}/frenzy"
STEADY_AIM_USE = f"{STEADY_AIM}/steady_aim"
COLOSSUS_USE = f"{HUNTERS_PREY}/colossus_slayer"
#: Horde Breaker's once-on-each-turn use, and (for a Hunter holding it) each
#: creature it attacked on its turn: ``<HORDE_ATTACKED><kind>:<id>``, logged
#: and replayed like any use, so a later delivery of the turn reads it.
HORDE_USE = f"{HUNTERS_PREY}/horde_breaker"
HORDE_ATTACKED = f"{HUNTERS_PREY}/attacked:"
#: Each attack such a Hunter makes on its turn, in order:
#: ``<HORDE_ATTACK><n>:<weapon item id | unarmed>><kind>:<id>``. The latest is
#: what a Horde Breaker attack follows, in this delivery or a later one.
HORDE_ATTACK = f"{HUNTERS_PREY}/attack#"
UNARMED = "unarmed"


def horde_attacked(target: Any) -> str:
    """The turn-use key that *target* (a subject reference) was attacked."""
    return f"{HORDE_ATTACKED}{target.kind}:{target.subject_id}"


def horde_attack(used: Sequence[str], weapon: str, target: Any) -> str:
    """The next attack-order key after *used* (the Hunter's turn uses)."""
    n = sum(k.startswith(HORDE_ATTACK) for k in used)
    return f"{HORDE_ATTACK}{n}:{weapon}>{target.kind}:{target.subject_id}"


def horde_trigger(used: Sequence[str]) -> tuple[str, str] | None:
    """The Hunter's latest attack this turn, from its turn uses: ``(weapon
    item id or UNARMED, "<kind>:<id>" of its target)``; ``None``: none."""
    found = [k[len(HORDE_ATTACK) :] for k in used if k.startswith(HORDE_ATTACK)]
    if not found:
        return None
    latest = max(found, key=lambda k: int(k.split(":", 1)[0]))
    weapon, target = latest.split(":", 1)[1].split(">", 1)
    return weapon, target


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _s(value: Any) -> str | None:
    """A typed enum's or a stand-in's value, as text."""
    return None if value is None else str(getattr(value, "value", value))


def _at(fact: Any, *path: str) -> str | None:
    for name in path:
        fact = getattr(fact, name, None)
    return _s(fact)


def _ref(value: Any) -> tuple[str, str] | None:
    if value is None:
        return None
    return (str(value.record_key), str(value.component_key))


def _cert(index: AuthorityIndex, record: str) -> dict[str, str]:
    return {f"feature:{record}": certify_template(index, record)}


def _rows[F](
    index: AuthorityIndex, record: str, component: str, kind: type[F]
) -> list[F]:
    return martial.typed_facts(index, record, component, kind)


#: Savage Attacker (Origin feat, feats.md:49): once per turn on a weapon hit,
#: the weapon's damage dice rolled twice and either roll used (#231 M2).
SAVAGE_ATTACKER = "feats.savage_attacker"
SAVAGE_USE = f"{SAVAGE_ATTACKER}/savage_attacker"
_SAVAGE_RULE = "weapon_damage_dice_twice_once_per_turn"


def savage_typed(index: AuthorityIndex) -> bool:
    """Whether Savage Attacker's one ``feat_rule`` is typed in the shape the
    weapon attack executes; otherwise the contributor hold stays."""
    rows = _rows(index, SAVAGE_ATTACKER, "savage_attacker", FeatRuleFact)
    return len(rows) == 1 and _at(rows[0], "rule") == _SAVAGE_RULE


def savage_attacker(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, str] | None:
    """Savage Attacker's authority when the sheet holds the feat and it is
    typed; ``None`` otherwise."""
    if not any(f.feat_record_key == SAVAGE_ATTACKER for f in state.feats or ()):
        return None
    return _cert(index, SAVAGE_ATTACKER) if savage_typed(index) else None


#: Grappler (General feat, feats.md:69, Level 4+): Punch and Grab (:77),
#: Attack Advantage (:79) and Fast Wrestler (:81), each one ``feat_rule``.
GRAPPLER = "feats.grappler"
PUNCH_AND_GRAB = f"{GRAPPLER}/punch_and_grab"
GRAPPLER_ADVANTAGE = f"{GRAPPLER}/attack_advantage"
_GRAPPLER_RULES = {
    "punch_and_grab": "unarmed_strike_damage_and_grapple_once_per_turn",
    "attack_advantage": "advantage_against_creature_grappled_by_you",
    "fast_wrestler": "no_extra_movement_moving_grappled_size_or_smaller",
}


def grappler_typed(index: AuthorityIndex | None) -> bool:
    """Whether all three Grappler benefits are typed in the shape play
    executes; otherwise a holder's attack and drag stay refused."""
    if index is None:
        return False
    for component, rule in _GRAPPLER_RULES.items():
        rows = _rows(index, GRAPPLER, component, FeatRuleFact)
        if len(rows) != 1 or _at(rows[0], "rule") != rule:
            return False
    return True


def holds_grappler(subject: Any) -> bool:
    """Whether *subject*'s sheet holds the Grappler feat (a creature: never)."""
    return any(
        f.feat_record_key == GRAPPLER
        for f in getattr(subject.stored.state, "feats", None) or ()
    )


def grappler(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, str] | None:
    """Grappler's authority when the sheet holds the feat and it is typed;
    ``None`` otherwise."""
    if not any(f.feat_record_key == GRAPPLER for f in state.feats or ()):
        return None
    return _cert(index, GRAPPLER) if grappler_typed(index) else None


def refuse_aim_after_move(proposals: Sequence[RollProposal], moved: Any) -> None:
    """Refuse before any die the hero's Steady Aim in a Turn whose own move
    (*moved*, a ``MoveOutcome``) spent movement: it resolved first and
    commits after adjudication, so the turn's document does not hold it."""
    if moved is None or not getattr(moved, "movement_spent_ft", 0):
        return
    for proposal in proposals:
        sel = proposal.weapon_attack
        if sel is not None and sel.steady_aim and proposal.actor is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Steady Aim is used only if the Rogue hasn't moved this turn",
            )


#: A recorded timed end's unit in seconds (as Channel Divinity's).
_UNIT_SECONDS = {"minute": 60, "hour": 3600}


def _repeating(subject: Any) -> list[Any]:
    return [
        c
        for c in subject.stored.state.conditions or ()
        if getattr(c, "repeat_save", None) is not None
    ]


def _longest(condition: Any) -> int | None:
    """The condition's recorded timed end in seconds, or ``None``."""
    ends = condition.ends
    if ends is None or _s(ends.kind) != "timed" or ends.amount is None:
        return None
    per = _UNIT_SECONDS.get(str(_s(ends.unit)))
    return None if per is None else ends.amount * per


def _where(c: Any) -> str:
    if c.source is not None:
        return f"{c.source.record_key}/{c.source.component_key}"
    return str(c.condition.value)


def _sheet_kind(subject: Any) -> str:
    from afterworlds.pipeline.rpg import mastery

    kind = mastery.reference(subject).kind
    if kind not in ("character", "creature"):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"a {kind}'s repeated save is not executed",
        )
    return str(kind)


def attested(proposal: Any) -> tuple[Any, ...]:
    """The proposal's elapsed-time attestations: ``attestation``, then each
    of ``attestations`` (an ``end_turn`` timing several instances)."""
    first = getattr(proposal, "attestation", None)
    return (*(() if first is None else (first,)), *(proposal.attestations or ()))


def check_repeat_saves(subject: Any, attestations: Sequence[Any], kind: str) -> None:
    """Refuse, before any die, what *subject*'s turn edge (*kind* ``begin``
    or ``end``) can't settle about its conditions whose save repeats at the
    end of its turns (Cunning Strike's Poison). The GameMaster attests the
    total game time since each was applied (*attestations*, on the
    ``end_turn`` edge, Owner ruling A): code ends it at its recorded timed
    end, then skips its save. Each timed instance keeps its own duration
    (two Poisons, from one Rogue or two, are two instances), so each is
    never saved for without its own attested time."""
    from afterworlds.pipeline.rpg.saves import prepare

    repeats = _repeating(subject)
    timed = [c for c in repeats if c.ends is not None and _s(c.ends.kind) == "timed"]
    ids = [a.instance_id for a in attestations]
    if len(set(ids)) != len(ids):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "each condition's elapsed time is attested once",
        )
    if len(attestations) > 1 and kind != "end":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "attestations times further conditions on an end_turn only",
        )
    for attestation in attestations:
        named = [c for c in repeats if c.instance_id == attestation.instance_id]
        if kind != "end" or not named:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{attestation.instance_id!r} is not a condition on this subject "
                "whose save repeats at the end of its turn: its elapsed time is "
                "attested on that subject's end_turn",
            )
        if attestation.elapsed_seconds is None or attestation.elapsed_hours is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a condition's elapsed time is attested in total seconds since it "
                "was applied",
            )
        (c,) = named
        if _longest(c) is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{c.instance_id!r} records no timed end this runtime counts",
            )
        recorded = c.elapsed_seconds or 0
        if attestation.elapsed_seconds < recorded:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{attestation.elapsed_seconds} seconds contradicts the {recorded} "
                f"already attested for {c.instance_id!r}: its time only moves forward",
            )
    if kind != "end" or not repeats:
        return
    _sheet_kind(subject)
    unattested = [c for c in timed if c.instance_id not in ids]
    if unattested:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the end of this subject's turn needs the GameMaster's attestation of "
            f"the total game time since {unattested[0].instance_id!r} was applied "
            "(attestation, or attestations for each further one, elapsed_seconds), "
            "before its save is repeated",
        )
    for c in repeats:
        assert c.repeat_save is not None  # noqa: S101 — _repeating
        prepare(
            subject,
            c.repeat_save.ability,
            c.repeat_save.dc,
            _where(c),
            frozenset({c.condition}),
            magical=False,
        )


def poison_then_edge(proposal: RollProposal, earlier: Sequence[RollProposal]) -> None:
    """Refuse, before any die, the poisoned creature's ``end_turn`` in the
    Turn whose Cunning Strike may poison it: the instance is new, so its time
    can't be attested here; that end comes in a later Turn."""
    ref = proposal.subject
    if proposal.operation != "end_turn" or ref is None:
        return
    for p in earlier:
        sel = p.weapon_attack
        if (
            sel is not None
            and sel.cunning_strike == "poison"
            and (sel.target.kind, str(sel.target.subject_id))
            == (ref.kind, str(ref.subject_id))
        ):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "Cunning Strike's Poison on this creature is resolved in this "
                "Turn, so the time since it was applied can't be attested at "
                "this end of its turn: end its turn in a later Turn",
            )


def expiring(subject: Any, attestations: Sequence[Any]) -> list[Any]:
    """The clears *attestations* make certain at *subject*'s turn end: each
    instance one names, once its attested time reaches its timed end."""
    by_id = {a.instance_id: a for a in attestations}
    return [
        e
        for c in _repeating(subject)
        if (a := by_id.get(c.instance_id)) is not None
        and a.elapsed_seconds is not None
        and (longest := _longest(c)) is not None
        and a.elapsed_seconds >= longest
        for e in (_clear(subject, c),)
    ]


def _clear(subject: Any, c: Any) -> Any:
    import json

    from afterworlds.models.rpg import SheetEffect

    # By instance only: another Poisoned instance is untouched.
    return SheetEffect(
        target=c.condition.value,
        operation="clear_condition",
        value_json=json.dumps({"instance_id": c.instance_id}),
        subject_kind=_sheet_kind(subject),  # type: ignore[arg-type]
        subject_id=subject.subject_id,
    )


def repeat_saves(
    subject: Any, dice: Any, attestations: Sequence[Any] = ()
) -> tuple[list[Any], list[dict[str, object]]]:
    """At the end of *subject*'s turn (checked by :func:`check_repeat_saves`),
    per instance, each on its own duration (``rules-glossary.md``:495, a
    condition doesn't stack with itself, so the creature is Poisoned once
    while any instance lasts; as ``spells.md``:254 reads it for one spell
    cast twice, the effect continues until the later duration ends): its
    attested time
    first (at its timed end it ends, and no save is rolled for it; else its
    total is recorded on it), then the save it repeats, each die code-owned:
    a success clears that instance only, a failure keeps it. The sheet
    effects and one record per instance."""
    from afterworlds.models.rpg import SheetEffect
    from afterworlds.pipeline.rpg.saves import prepare, roll

    by_id = {a.instance_id: a for a in attestations}
    effects: list[Any] = []
    records: list[dict[str, object]] = []
    for c in _repeating(subject):
        record: dict[str, object] = {
            "condition": c.condition.value,
            "instance_id": c.instance_id,
        }
        attestation = by_id.get(c.instance_id)
        if attestation is not None:
            total, before = attestation.elapsed_seconds, c.elapsed_seconds or 0
            longest = _longest(c)
            record |= {
                "elapsed_seconds_before": before,
                "elapsed_seconds": total,
                "longest_seconds": longest,
            }
            if longest is not None and total >= longest:
                effects.append(_clear(subject, c))
                records.append(record | {"result": "expired"})
                continue
            if total != before:
                timed = c.model_copy(update={"elapsed_seconds": total})
                effects += [
                    _clear(subject, c),
                    SheetEffect(
                        target=c.condition.value,
                        operation="apply_condition",
                        value_json=timed.model_dump_json(),
                        subject_kind=_sheet_kind(subject),  # type: ignore[arg-type]
                        subject_id=subject.subject_id,
                    ),
                ]
        saved = roll(
            prepare(
                subject,
                c.repeat_save.ability,
                c.repeat_save.dc,
                _where(c),
                frozenset({c.condition}),
                magical=False,
            ),
            dice,
        )
        records.append(
            record
            | {
                "save": saved.provenance(),
                "result": "ended" if saved.succeeded else "stays",
            }
        )
        if saved.succeeded:
            effects.append(_clear(subject, c))
    return effects, records


def horde_follows(proposals: Sequence[RollProposal], index: int) -> None:
    """Refuse before any die a Horde Breaker attack that does not directly
    follow an attack by the same attacker with the same weapon (hit or miss:
    "when you make an attack with a weapon", classes.md:6748) against another
    creature. First in its Turn, it follows the Hunter's latest attack of an
    earlier delivery: the turn's record decides (:func:`.economy.costs`)."""
    sel = proposals[index].weapon_attack
    if index == 0:
        return
    prior = proposals[index - 1]
    before = prior.weapon_attack
    if (
        sel is None
        or before is None
        or prior.actor != proposals[index].actor
        or before.extra == "horde_breaker"
        or before.unarmed_strike is not None
        or before.weapon_item_id != sel.weapon_item_id
        or before.target == sel.target
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Horde Breaker's attack directly follows an attack with the same "
            "weapon, against another creature",
        )


def check_horde_map(
    proposal: RollProposal, document: Any, subjects: Iterable[Any], placement: Any
) -> None:
    """Refuse, before any die, a Horde Breaker creature the scene's map
    places beyond 5 feet of the original target (the latest attack in the
    turn's record, *document*), as :func:`.attacks.check_sneak_map` does: a
    coarse or missing placement, or an original target not read this Turn,
    leaves the GameMaster's ``horde_breaker_within_5_feet`` standing."""
    sel = proposal.weapon_attack
    active = getattr(document, "active", None)
    if placement is None or sel is None or sel.extra != "horde_breaker":
        return
    if active is None:
        return
    from afterworlds.pipeline.rpg.aura_reach import token_ref

    used = [
        u.key
        for u in document.uses
        if u.subject == active.subject and u.instance == active.instance
    ]
    trigger = horde_trigger(used)
    by_ref = {token_ref(s): s for s in subjects}
    target = by_ref.get(f"{sel.target.kind}:{sel.target.subject_id}")
    original = by_ref.get(trigger[1]) if trigger is not None else None
    if target is None or original is None:
        return
    feet = placement.feet(original, target)
    if feet is None or feet <= 5:
        return
    precise = _refuse(
        RefusalKind.INVALID_SELECTION,
        f"Horde Breaker's creature is {feet} feet from the original target on "
        "the scene's map, not within 5 feet",
    )
    if not placement.hidden([original, target]):
        raise precise
    raise _refuse(
        RefusalKind.INVALID_SELECTION, "this action can't be resolved here yet"
    ) from precise


def holds(subject_state: Dnd5eCharacterState | Any, record: str) -> ActiveEffect | None:
    """*subject_state*'s active effect of *record*, if any."""
    for effect in getattr(subject_state, "active_effects", None) or ():
        if effect.source.record_key == record:
            return effect  # type: ignore[no-any-return]
    return None


def reckless(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, str] | None:
    """Reckless Attack's authorities when gained and typed as executed here:
    chosen on the first attack roll of the holder's turn, Advantage on its
    Strength attack rolls and on attack rolls against it, until the start of
    its next turn. Else ``None``."""
    if martial.class_level(index, state, RECKLESS) is None:
        return None
    trigger = _rows(index, RECKLESS, "reckless_attack", FeatureTriggerFact)
    advantage = _rows(index, RECKLESS, "reckless_attack", AdvantageFact)
    lasts = _rows(index, RECKLESS, "reckless_attack", EffectLastsFact)
    sides = sorted(
        (_at(a, "roll", "actor"), _s(getattr(a, "attack_ability", None)))
        for a in advantage
    )
    if not (
        len(trigger) == 1
        and _s(trigger[0].on) == "first_attack_roll_on_own_turn"
        and sides == [("against_subject", None), ("subject", "strength")]
        and all(_at(a, "roll", "context") == "attack_roll" for a in advantage)
        and len(lasts) == 1
        and _at(lasts[0], "duration", "until") == "start_of_turn"
        and _at(lasts[0], "duration", "turn") == "next"
        and _at(lasts[0], "duration", "turn_of") == "subject"
    ):
        return None
    return _cert(index, RECKLESS)


@dataclass(frozen=True)
class Dice:
    """Extra damage dice a rider adds to a hit (doubled on a Critical Hit)."""

    count: int
    die: int
    authorities: dict[str, str] = field(default_factory=dict)


def frenzy(
    index: AuthorityIndex, state: Dnd5eCharacterState, rage_bonus: int
) -> Dice | None:
    """Frenzy's dice for a raging Berserker's Rage Damage bonus, when gained
    and typed as executed here; else ``None``."""
    if martial.class_level(index, state, FRENZY) is None:
        return None
    found = _rows(index, FRENZY, "frenzy", BonusDiceDamageFact)
    if len(found) != 1:
        return None
    f = found[0]
    die = _s(f.die) or ""
    if not (
        _s(f.after_using) == RECKLESS
        and _s(f.attack_ability) == "strength"
        and _ref(f.count_of) == (_RAGE, "rage_damage")
        and _s(f.while_active) == _RAGE
        and f.first_target_hit_on_turn is True
        and f.damage_type_of_attack is True
        and die[:1] == "d"
        and die[1:].isdigit()
    ):
        return None
    return Dice(rage_bonus, int(die[1:]), _cert(index, FRENZY))


def steady_aim(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, str] | None:
    """Steady Aim's authorities when gained and typed as executed here: a
    Bonus Action, unmoved this turn, Advantage on the next attack roll, and
    Speed 0 until the end of the turn. Else ``None``."""
    if martial.class_level(index, state, STEADY_AIM) is None:
        return None

    def rows[F](kind: type[F]) -> list[F]:
        return _rows(index, STEADY_AIM, "steady_aim", kind)

    cost, advantage = rows(ActionEconomyFact), rows(AdvantageFact)
    unmoved, speed = rows(UnmovedThisTurnRequirementFact), rows(SpeedModificationFact)
    duration = rows(EffectDurationFact)
    if not (
        len(cost) == 1
        and _s(cost[0].cost) == "bonus_action"
        and len(advantage) == 1
        and _at(advantage[0], "roll", "actor") == "subject"
        and _at(advantage[0], "roll", "context") == "attack_roll"
        and _s(getattr(advantage[0], "use_limit", None)) == "next_qualifying_roll"
        and len(unmoved) == 1
        and unmoved[0].requires_not_moved is True
        and len(speed) == 1
        and _s(speed[0].change) == "set_to"
        and speed[0].feet == 0
        and len(duration) == 1
        and _s(duration[0].until) == "end_of_turn"
        and _s(duration[0].whose) == "subject"
    ):
        return None
    return _cert(index, STEADY_AIM)


@dataclass(frozen=True)
class Cunning:
    """A Cunning Strike effect: the Sneak Attack dice it forgoes, and the
    save it forces (Trip's), with its DC."""

    option: str
    cost: int
    dc: int
    save: AbilityScore | None
    condition: str | None
    max_size: str | None
    authorities: dict[str, str]
    #: Poison's: the condition's stated duration (amount, unit), whether its
    #: save repeats at the end of each of the target's turns, and the item
    #: (record key) the Rogue must have on its person.
    lasts: tuple[int, str] | None = None
    repeat: bool = False
    requires_item: str | None = None


_CUNNING_OPTIONS = {"poison", "trip", "withdraw"}


def cunning_strike(
    index: AuthorityIndex, state: Dnd5eCharacterState, option: str
) -> Cunning | None:
    """Cunning Strike's *option* when gained and typed as executed here;
    else ``None``."""
    from afterworlds.pipeline.rpg.checks import proficiency_bonus
    from afterworlds.pipeline.rpg.open_increases import ability_score

    if option not in _CUNNING_OPTIONS:
        return None
    if martial.class_level(index, state, CUNNING_STRIKE) is None:
        return None
    component = f"{option}_cost_1d6"

    def rows[F](at: str, kind: type[F]) -> list[F]:
        return _rows(index, CUNNING_STRIKE, at, kind)

    dcs = rows("cunning_strike", FeatureSaveDcFact)
    trigger = rows("cunning_strike", FeatureTriggerFact)
    offered = rows("cunning_strike", EffectOptionChoiceFact)
    rule = rows("cunning_strike", DieCostRuleFact)
    cost = rows(component, DieCostFact)
    sneak = (martial.SNEAK_ATTACK, "sneak_attack")
    if not (
        len(dcs) == 1
        and _at(dcs[0], "dc", "ability") == "dexterity"
        and isinstance(getattr(dcs[0].dc, "base", None), int)
        and len(trigger) == 1
        and _s(trigger[0].on) == "sneak_attack_damage_dealt"
        and len(offered) == 1
        and component in {_s(o) for o in offered[0].options}
        and len(rule) == 1
        and rule[0].removed_before_rolling is True
        and rule[0].effect_after_damage_dealt is True
        and _ref(rule[0].forgone_from) == sneak
        and len(cost) == 1
        and isinstance(cost[0].dice, int)
        and cost[0].dice >= 1
        and _ref(cost[0].forgone_from) == sneak
    ):
        return None
    save = condition = max_size = None
    lasts: tuple[int, str] | None = None
    repeat = False
    if option != "withdraw":
        riders = rows(component, SaveRiderFact)
        ability = _s(riders[0].save_ability) if len(riders) == 1 else None
        if (
            ability is None
            or _ref(riders[0].dc_of) != (CUNNING_STRIKE, "cunning_strike")
            or getattr(riders[0], "on_failure_push_ft", None) is not None
        ):
            return None
        save = AbilityScore(ability)
        condition = _s(riders[0].on_failure_condition)
        max_size = _s(riders[0].target_max_size)
        repeat = getattr(riders[0], "repeat_save_at_end_of_target_turns", False) is True
        span = getattr(riders[0], "lasts", None)
        if span is not None:
            amount, unit = getattr(span, "amount", None), _at(span, "unit")
            if not isinstance(amount, int) or unit is None or span.or_until:
                return None
            lasts = (amount, unit)
    else:
        # #231 M2 party lane: the move is typed as made after the attack.
        moves = rows(component, HalfSpeedUnprovokedMoveFact)
        if len(moves) != 1 or _s(moves[0].after) != "cunning_strike_attack_made":
            return None
    needs = rows(component, ItemPossessionRequirementFact)
    if len(needs) > 1:
        return None
    requires_item = str(needs[0].item.record_key) if needs else None
    score, _ = ability_score(index, state, AbilityScore.DEXTERITY)
    level = sum(c.level for c in state.classes or ())
    pb = proficiency_bonus(index, level) if dcs[0].dc.plus_proficiency_bonus else 0
    return Cunning(
        option=option,
        cost=cost[0].dice,
        dc=dcs[0].dc.base + (score - 10) // 2 + pb,
        save=save,
        condition=condition,
        max_size=max_size,
        authorities=_cert(index, CUNNING_STRIKE),
        lasts=lasts,
        repeat=repeat,
        requires_item=requires_item,
    )


def prey_options(index: AuthorityIndex) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Hunter's Prey's typed options and the rests that may replace the
    choice (``()`` each when untyped)."""
    from afterworlds.services.dnd5e_state.validation import feature_option_keys

    options = feature_option_keys(index, HUNTERS_PREY, PREY_COMPONENT)
    if not options:
        return (), ()
    [found] = _rows(index, HUNTERS_PREY, PREY_COMPONENT, FeatureOptionSelectionFact)
    return options, tuple(str(_s(r)) for r in found.replace_on_finishing or ())


def prey_choice(state: Dnd5eCharacterState) -> ChoiceRecord | None:
    """The sheet's recorded Hunter's Prey choice (its own component), if one."""
    found = [
        c
        for c in state.choices or ()
        if (c.source.record_key, c.source.component_key)
        == (HUNTERS_PREY, PREY_COMPONENT)
    ]
    return found[0] if len(found) == 1 else None


def prey_option(state: Dnd5eCharacterState) -> str | None:
    """The recorded Hunter's Prey option key, if exactly one."""
    choice = prey_choice(state)
    picked = [
        s.option_key
        for s in (choice.selected if choice else ())
        if isinstance(s, OptionChoice)
    ]
    return picked[0] if len(picked) == 1 else None


def colossus_slayer(index: AuthorityIndex, state: Dnd5eCharacterState) -> Dice | None:
    """Colossus Slayer's die when gained, chosen and typed as executed here:
    a weapon hit on a creature missing any Hit Points, once per turn."""
    if martial.class_level(index, state, HUNTERS_PREY) is None:
        return None
    options, _ = prey_options(index)
    found = _rows(index, HUNTERS_PREY, "colossus_slayer", WeaponHitExtraDamageFact)
    if "colossus_slayer" not in options or len(found) != 1:
        return None
    f = found[0]
    dice = f.dice
    die = _s(getattr(dice, "die", None)) or ""
    if not (
        f.once_per_turn is True
        and f.target_missing_hit_points is True
        and getattr(dice, "modifier", 0) == 0
        and isinstance(getattr(dice, "count", None), int)
        and die[:1] == "d"
        and die[1:].isdigit()
    ):
        return None
    return Dice(dice.count, int(die[1:]), _cert(index, HUNTERS_PREY))


def horde_breaker(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> dict[str, str] | None:
    """Horde Breaker's authorities when gained, held and typed as executed
    here: once on each of the Hunter's turns, another attack with the same
    weapon against a creature within 5 feet of the original target, within
    the weapon's range, not attacked this turn. Any other stated value
    (a distance, a dropped condition) is not this executor: ``None``."""
    if martial.class_level(index, state, HUNTERS_PREY) is None:
        return None
    options, _ = prey_options(index)
    if "horde_breaker" not in options or prey_option(state) != "horde_breaker":
        return None
    found = _rows(index, HUNTERS_PREY, "horde_breaker", FollowUpAttackFact)
    if len(found) != 1:
        return None
    f = found[0]
    if not (
        f.within_ft_of_original_target == 5
        and f.once_on_each_own_turn is True
        and f.same_weapon is True
        and f.within_weapon_range is True
        and f.target_not_attacked_this_turn is True
    ):
        return None
    return _cert(index, HUNTERS_PREY)
