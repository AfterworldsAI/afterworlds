"""The Fiend Patron's Dark One's Blessing (CRD Issue 15d, #231 M1, candidate C24).

``classes.md``:9682 (Warlock 3, Fiend Patron): *"When you reduce an enemy to 0
Hit Points, you gain Temporary Hit Points equal to your Charisma modifier plus
your Warlock level (minimum of 1 Temporary Hit Point). You also gain this
benefit if someone else reduces an enemy within 10 feet of you to 0 Hit
Points."*

* Typed (C24) as ``kill_temporary_hit_points {modifier, plus_level, minimum,
  also_others_within_ft}``; read by family value, as :mod:`.orc` and
  :mod:`.champion` read schema 36. A bad shape or an override refuses.
* **Eligibility**: a character whose Warlock class records the Fiend Patron at
  or above the feature's typed gain level (multiclass: the Warlock level).
* **The holder's own reduction** (a weapon attack, its Graze, an Opportunity
  Attack, a Retaliation, Cleave or Light's extra attack: every route is the
  one ``weapon_attack``): judged on the damage's final outcome, after every
  survival effect (Undead Fortitude, Relentless Rage or Endurance, a
  knockout's 1 Hit Point): "instead" means it never reached 0. Damage taken
  already at 0 is no reduction. No distance applies. Who is an enemy is the
  GameMaster's (``target_is_enemy``); it is required before any die only when
  the hit could drop the target (:func:`refuse_before`), and a reduction
  without it fails closed (:func:`after_reduction`).
* **Temporary Hit Points** don't stack (``play.damage_and_healing/
  no_stacking_temporary``): the holder keeps the ones it has or takes the
  new ones. No choice is asked where none is real: none held, or held from
  this feature (the larger is kept). Held from another or an unrecorded
  source, the player decides on a shown operation; a hidden one never asks
  and keeps what is held (the standing preference an Owner change would add
  lands in :func:`_hidden_choice`). The gain records its source.
* **Someone else's reduction within 10 feet** (#231 M1): the GameMaster
  states, on the damaging operation, which characters each damaged creature
  is an enemy of and within 10 feet of (``enemies_within_10_feet``, pairs;
  :class:`~afterworlds.models.rpg.EnemyNear`). Unstated where another's
  damage could drop a creature near an eligible holder, the operation
  refuses before any die, naming neither holder nor creature
  (:func:`refuse_before`). A named holder gains as the reducer would, after
  the damage's final outcome (:func:`bystander_gains`). Its keep-or-take is
  asked only of the acting character's player; a non-acting holder already
  holding another source's Temporary Hit Points refuses before any die (no
  one can ask that player; no default is invented). An earlier operation of
  the Turn lowering the Hit Point reading is refused by the service
  (:func:`judged_on_hit_points`).
* Untyped (recorded C23): the holder's own attack that could drop its target
  refuses before any die; one that cannot rolls.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    DamageType,
)
from afterworlds.models.rpg import EnemyNear, RollProposal, SheetEffect, SubjectRef
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.defense import damage_responses
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.pipeline.rpg.grants import (
    gained_by,
    refuse_unchosen_subclass,
    unchosen_subclass_features,
)
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "DARK_ONES_BLESSING",
    "KEEP",
    "TAKE",
    "Terms",
    "after_reduction",
    "amount",
    "bystander_gains",
    "check_near",
    "holds",
    "judged_on_hit_points",
    "may_hold",
    "reduced",
    "refuse_before",
    "terms",
]

#: The feature, its component and the class whose level it adds.
DARK_ONES_BLESSING = "classes.warlock.fiend_patron.dark_ones_blessing"
_COMPONENT = "dark_ones_blessing"
_WHERE = f"{DARK_ONES_BLESSING}/{_COMPONENT}"
_FIEND = "classes.warlock.fiend_patron"
_FAMILY = "kill_temporary_hit_points"
#: The holder's answers when it already holds Temporary Hit Points, by the
#: general rule (prose-bound in C23, no structured use: its fixed part, keep
#: one or the other, never both, is executed here).
TAKE, KEEP = "dark_ones_blessing", "keep_temporary_hit_points"
_NO_STACKING = "play.damage_and_healing/no_stacking_temporary"
#: Final damage outcomes that left the subject at 0 Hit Points (``damage``):
#: dead, dying, or a Troll's deferred death. A knockout, Undead Fortitude and
#: Relentless Rage or Endurance leave it above 0 "instead".
_AT_ZERO = frozenset(
    {
        "died",
        "died_massive_damage",
        "died_by_attack",
        "unconscious_and_dying",
        "unconscious_regenerating",
    }
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _value(v: object) -> object:
    return getattr(v, "value", v)


def _key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def holds(subject: object) -> bool:
    """Whether *subject* is a character that has gained the feature: its
    Warlock records the Fiend Patron at the feature's typed gain level. A
    Fiend Patron recorded on a class it is not a subclass of under the
    effective authority (a legacy sheet) refuses until repaired."""
    if not isinstance(subject, TurnCharacter) or subject.index is None:
        return False
    for cl in subject.stored.state.classes or ():
        if cl.subclass_record_key != _FIEND:
            continue
        if not subject.index.is_member(cl.class_record_key, _FIEND):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{_FIEND} is not a subclass of {cl.class_record_key} under this "
                "Rules Package; repair the sheet before using its features",
            )
        if gained_by(subject.index, DARK_ONES_BLESSING, cl.level):
            return True
    return False


@dataclass(frozen=True)
class Terms:
    ability: AbilityScore
    class_record_key: str
    times: int
    minimum: int
    #: The bystander clause's distance; ``None``: the clause is not typed.
    within_ft: int | None
    authority: str


def terms(index: AuthorityIndex) -> Terms | None:
    """The feature's typed terms, or ``None`` when untyped. Any other shape
    refuses; so does an override of the feature."""
    component = index.component(DARK_ONES_BLESSING, _COMPONENT)
    found = [
        ef
        for ef in (component.facts if component is not None else ())
        if _value(getattr(ef.fact, "FAMILY", None)) == _FAMILY
    ]
    if not found:
        return None
    assert component is not None  # noqa: S101 - facts found on it
    fact = found[0].fact
    level = getattr(fact, "plus_level", None)
    within = getattr(fact, "also_others_within_ft", None)
    minimum = getattr(fact, "minimum", None)
    if (
        len(found) != 1
        or found[0].qualifier is not None
        or component.applies_when
        or level is None
        or getattr(level, "class_record_key", None) != "classes.warlock"
        or not isinstance(getattr(level, "times", None), int)
        or level.times < 1
        or not isinstance(minimum, int)
        or minimum < 0
        or not (within is None or (isinstance(within, int) and within > 0))
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{_WHERE} is typed in a shape not executed here",
        )
    try:
        ability = AbilityScore(str(_value(getattr(fact, "modifier", None))))
    except ValueError:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{_WHERE} is typed in a shape not executed here",
        ) from None
    return Terms(
        ability,
        level.class_record_key,
        level.times,
        minimum,
        within,
        certify_template(index, DARK_ONES_BLESSING),
    )


def amount(holder: TurnCharacter, found: Terms) -> int:
    """The Temporary Hit Points: the ability modifier plus the class level
    times ``times``, at least ``minimum``."""
    assert holder.index is not None  # noqa: S101 - holds() read it
    state = holder.stored.state
    score, _ = ability_score(holder.index, state, found.ability)
    level = sum(
        cl.level
        for cl in state.classes or ()
        if cl.class_record_key == found.class_record_key
    )
    return max(found.minimum, (score - 10) // 2 + found.times * level)


def reduced(before: TurnSubject, outcome: str) -> bool:
    """Whether damage whose final outcome is *outcome* reduced *before* (the
    subject as it stood before that damage) to 0 Hit Points."""
    hp = before.stored.state.hit_points
    return hp is not None and hp.current > 0 and outcome in _AT_ZERO


def _could_drop(
    victim: TurnSubject,
    most: int | None,
    types: Iterable[DamageType | None] = (),
    light: str | None = None,
) -> bool:
    """Whether damage of *types* totalling at most *most* (``None``:
    unbounded) could reduce *victim*, as read, to 0 Hit Points: the most it
    can take is the largest of *most* after each type's response (as
    ``damage.preflight`` bounds each type), doubled for a type chosen at use;
    Temporary Hit Points absorb first; damage already at 0 is no reduction."""
    # Lazy: damage reads this module's neighbours at import.
    from afterworlds.pipeline.rpg import damage

    hp = victim.stored.state.hit_points
    if hp is None or hp.current <= 0:
        return False
    if most is None:
        return True
    assert victim.index is not None  # noqa: S101 - a resolved subject
    # A coating of Oil adds its Fire on top of the hit's own whenever the hit
    # can deal Fire (typed, or a type chosen at use), after Fire's own typed
    # response (damage.oil_most: nothing on a Fire-immune target).
    types = tuple(types)
    oil = damage.oil_most(victim, light) if damage.fire_possible(types) else 0
    taken = [
        (
            most * 2
            if t is None
            else damage._modified(
                victim.index, most, damage_responses(victim, t, light)
            )
        )
        for t in types
    ]
    return max(taken, default=most) + oil >= hp.current + (hp.temporary or 0)


def _relevant(holder: TurnCharacter, own: bool) -> bool:
    """Whether a reduction could change *holder*: the holder's own (``own``),
    or someone else's where the typed feature keeps the bystander clause.
    Untyped, either clause is held."""
    assert holder.index is not None  # noqa: S101 - holds() read it
    found = terms(holder.index)
    return found is None or own or found.within_ft is not None


def _holders(
    actor: TurnCharacter, subjects: Mapping[tuple[str, str], TurnSubject]
) -> list[TurnCharacter]:
    """The eligible holders read for the Turn: the acting character and any
    other character the Turn reads (the service adds the story's)."""
    seen: dict[tuple[str, str], TurnCharacter] = {}
    for subject in (actor, *subjects.values()):
        if isinstance(subject, TurnCharacter) and holds(subject):
            seen.setdefault(_key(subject), subject)
    return list(seen.values())


def may_hold(subject: object) -> bool:
    """Whether *subject* is a character whose sheet leaves unsettled a
    subclass that could hold the feature (#231 AC2): :func:`refuse_before`
    refuses for it where a drop is possible."""
    return (
        isinstance(subject, TurnCharacter)
        and subject.index is not None
        and DARK_ONES_BLESSING
        in unchosen_subclass_features(subject.index, subject.stored.state)
    )


def refuse_before(
    victim: TurnSubject,
    most: int | None,
    reducer: TurnSubject,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
    *,
    operation: Operation,
    types: Iterable[DamageType | None],
    light: str | None = None,
    enemy: bool | None = None,
    near: tuple[EnemyNear, ...] | None = None,
) -> tuple[TurnCharacter, ...]:
    """Before any die of damage of *types* *reducer* deals *victim*
    (totalling at most *most* before the victim's responses): everything the
    feature's grant reads, and the refusals where it cannot be executed.
    *enemy*: the GameMaster's ``target_is_enemy``, for the reducer's own
    weapon attack; *near*: its ``enemies_within_10_feet``. Nothing is asked
    when the damage cannot drop *victim*. Returns the holders other than
    the reducer that *near* names for *victim*, which gain at its drop
    (:func:`bystander_gains`), whatever the Hit Points read; each is
    certified for *operation* under its own binding."""
    concerned = [
        h
        for h in _holders(actor, subjects)
        if _key(h) != _key(victim) and _relevant(h, _key(h) == _key(reducer))
    ]
    named = tuple(
        h
        for h in concerned
        if _key(h) != _key(reducer)
        and near is not None
        and _named(near, h, victim)
        and terms(h.index) is not None  # type: ignore[arg-type]
    )
    for h in named:
        # Its gain executes this operation's no-stacking rule under its own
        # binding, as the attacker's and target's are certified (AC5).
        certify(operation, h.index)  # type: ignore[arg-type]
    if _could_drop(victim, most, types, light):
        # A Warlock whose sheet leaves its subclass unchosen could hold the
        # feature (#231 AC2): the reducer, or one *near* does not rule out.
        for s in (actor, *subjects.values()):
            if not isinstance(s, TurnCharacter) or s.index is None:
                continue
            own = _key(s) == _key(reducer)
            if _key(s) == _key(victim) or (
                not own and near is not None and not _named(near, s, victim)
            ):
                continue
            if own or _relevant(s, own):
                refuse_unchosen_subclass(
                    s.index, s.stored.state, DARK_ONES_BLESSING.__eq__
                )
    if not concerned or not _could_drop(victim, most, types, light):
        return named
    for holder in concerned:
        own = _key(holder) == _key(reducer)
        if not own and near is not None and not _named(near, holder, victim):
            continue  # stated: not an enemy within 10 feet of the victim
        assert holder.index is not None  # noqa: S101 - holds() read it
        if terms(holder.index) is None:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{_WHERE} gives a character Temporary Hit Points when this "
                "damage can drop an enemy to 0 Hit Points and is not "
                "executable under this binding",
            )
        if not own:
            if near is None:
                # Names no character and no creature: the roster or the
                # damaged creature may be one the player has not met.
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"this damage can drop a creature to 0 Hit Points, which "
                    f"gives Temporary Hit Points ({_WHERE}) to a character it "
                    "is an enemy of within 10 feet: state enemies_within_10_feet "
                    "(an empty list if none)",
                )
            if _key(holder) in {_key(h) for h in named}:
                _bystander_ready(holder, actor)
            continue
        if enemy is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"this attack can drop its target to 0 Hit Points, which gives "
                f"the attacker Temporary Hit Points ({_WHERE}) if it is an enemy: "
                "name whether it is (target_is_enemy)",
            )
        if holder.stored.state.hit_points is None:
            raise _refuse(
                RefusalKind.MISSING_STATE, "the attacker records no hit points"
            )
        amount(holder, terms(holder.index))  # type: ignore[arg-type]
    return named


def _ref_key(ref: SubjectRef) -> tuple[str, str]:
    return ref.kind, str(ref.subject_id)


def _named(near: Iterable[EnemyNear], holder: TurnSubject, victim: TurnSubject) -> bool:
    return any(
        _ref_key(p.character) == _key(holder) and _ref_key(p.enemy) == _key(victim)
        for p in near
    )


def check_near(
    near: tuple[EnemyNear, ...] | None, damaged: Iterable[SubjectRef]
) -> None:
    """Validate the GameMaster's ``enemies_within_10_feet``: each pair names
    a character and, as its enemy, a creature this operation damages, never
    the character itself, and no pair twice."""
    if near is None:
        return
    targets = {_ref_key(r) for r in damaged}
    seen: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    for pair in near:
        key = (_ref_key(pair.character), _ref_key(pair.enemy))
        if (
            pair.character.kind != "character"
            or key[1] not in targets
            or key[0] == key[1]
            or key in seen
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "enemies_within_10_feet pairs a character with a creature this "
                "operation damages, once each",
            )
        seen.add(key)


def _unaskable(holder: TurnCharacter, actor: TurnCharacter | None) -> bool:
    """Whether *holder*'s keep-or-take would need a player no one can ask:
    a holder other than the acting character, already holding Temporary Hit
    Points from another (or an unrecorded) source."""
    hp = holder.stored.state.hit_points
    mine = actor is not None and _key(holder) == _key(actor)
    if mine or hp is None or not hp.temporary:
        return False
    source = hp.temporary_source
    return source is None or source.record_key != DARK_ONES_BLESSING


def _bystander_ready(holder: TurnCharacter, actor: TurnCharacter) -> None:
    """Everything a named holder's gain reads, before any die."""
    if holder.stored.state.hit_points is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a character this damage can give Temporary Hit Points records no "
            "hit points",
        )
    assert holder.index is not None  # noqa: S101 - holds() read it
    amount(holder, terms(holder.index))  # type: ignore[arg-type]
    if _unaskable(holder, actor):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{_WHERE}: a character other than the acting one could gain "
            "Temporary Hit Points while holding others, and which to keep is "
            "that character's player's choice, which this Turn cannot ask",
        )


def bystander_gains(
    holders: Iterable[TurnCharacter],
    before: TurnSubject,
    outcome: str,
    actor: TurnCharacter | None,
    dice: object,
    *,
    hidden: bool = False,
) -> tuple[tuple[SheetEffect, ...], tuple[dict[str, object], ...]]:
    """Each named *holders*' gain (:func:`refuse_before`) after another's
    damage to *before* (the creature as it stood) ended in *outcome*: none
    unless it reduced the creature to 0 Hit Points. Each record names the
    holder; it rides on the operation's own record and visibility."""
    if not reduced(before, outcome):
        return (), ()
    effects: list[SheetEffect] = []
    records: list[dict[str, object]] = []
    for holder in holders:
        assert holder.index is not None  # noqa: S101 - holds() read it
        found = terms(holder.index)
        if found is None or found.within_ft is None or _unaskable(holder, actor):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{_WHERE}: a drop the check before the dice did not settle",
            )
        gained, record = _grant(holder, found, dice, hidden=hidden)
        effects.extend(gained)
        records.append(
            {"holder": {"kind": "character", "subject_id": str(holder.subject_id)}}
            | record
            | {"clause": "within_10_feet"}
        )
    return tuple(effects), tuple(records)


def judged_on_hit_points(
    proposal: RollProposal,
    actor: TurnCharacter,
    subjects: Mapping[tuple[str, str], TurnSubject],
) -> set[tuple[str, str]]:
    """The victims of *proposal*'s damage whose feature question its
    preflight judged on the Turn's Hit Points: an eligible holder other than
    the victim could gain from their drop, and no stated fact settles it (the
    holder's own attack names ``target_is_enemy``; another's operation names
    ``enemies_within_10_feet``, unless the holder's keep-or-take could not
    be asked). An earlier operation of the Turn lowering that reading needs
    a later turn (the service)."""
    weapon, creature = proposal.weapon_attack, proposal.creature_attack
    effect = proposal.creature_save_effect
    if weapon is not None:
        reducer, refs = _key(actor), [weapon.target]
        near = weapon.enemies_within_10_feet
    elif creature is not None:
        reducer = (creature.attacker.kind, str(creature.attacker.subject_id))
        refs = [creature.target]
        near = creature.enemies_within_10_feet
    elif effect is not None:
        reducer = (effect.source.kind, str(effect.source.subject_id))
        refs = list(effect.targets)
        near = effect.enemies_within_10_feet
    else:
        return set()
    holders = _holders(actor, subjects)
    found: set[tuple[str, str]] = set()
    for ref in refs:
        key = (ref.kind, str(ref.subject_id))
        for holder in holders:
            own = _key(holder) == reducer
            if _key(holder) == key or not _relevant(holder, own):
                continue
            if own and weapon is not None and weapon.target_is_enemy is not None:
                continue
            if not own and near is not None:
                named = any(
                    _ref_key(p.character) == _key(holder) and _ref_key(p.enemy) == key
                    for p in near
                )
                settled = (
                    holder.index is not None
                    and terms(holder.index) is not None
                    and not _unaskable(holder, actor)
                )
                if not named or settled:
                    continue
            found.add(key)
        # An unsettled subclass refuses only where the read Hit Points allow a
        # drop (:func:`refuse_before`), unless *near* rules the character out.
        for s in (actor, *subjects.values()):
            if key in found or not may_hold(s) or _key(s) == key:
                continue
            own = _key(s) == reducer
            if own or (
                _relevant(s, own)  # type: ignore[arg-type]
                and (
                    near is None
                    or any(
                        _ref_key(p.character) == _key(s) and _ref_key(p.enemy) == key
                        for p in near
                    )
                )
            ):
                found.add(key)
    return found


def _hidden(dice: object) -> bool:
    """Whether the operation resolving on *dice* is hidden from the player
    (``SequenceDice.operation_hidden``); a direct call is shown."""
    return getattr(dice, "operation_hidden", False) is True


def _hidden_choice() -> str:
    """A hidden operation's answer when the holder already holds Temporary
    Hit Points from another source: keep them, as nothing may be asked. The
    single place an Owner standing preference would land."""
    return KEEP


def _gain_effect(holder: TurnCharacter, gained: int) -> SheetEffect:
    return SheetEffect(
        target="temporary_hp",
        operation="set",
        value_json=json.dumps(
            {
                "amount": gained,
                "source": {
                    "record_key": DARK_ONES_BLESSING,
                    "component_key": _COMPONENT,
                },
            }
        ),
        subject_kind="character",
        subject_id=holder.subject_id,
    )


def after_reduction(
    holder: TurnCharacter,
    before: TurnSubject,
    outcome: str,
    enemy: bool | None,
    dice: object,
    *,
    hidden: bool = False,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]] | None:
    """The holder's gain after its own damage to *before* (the target as it
    stood) ended in *outcome*: ``None`` when it does not hold the feature or
    the damage did not reduce the target to 0; otherwise the effects and the
    record. *enemy*: the GameMaster's ``target_is_enemy``. *hidden*: the
    operation is hidden (so is a hidden *dice* operation)."""
    if not holds(holder) or not reduced(before, outcome):
        return None
    assert holder.index is not None  # noqa: S101 - holds() read it
    found = terms(holder.index)
    if found is None or enemy is None:
        # The preflight judged the drop out on Hit Points the Turn lowered.
        raise _refuse(
            (
                RefusalKind.UNSUPPORTED_CAPABILITY
                if found is None
                else RefusalKind.MISSING_STATE
            ),
            f"{_WHERE}: this attack dropped its target to 0 Hit Points, which "
            "the check before its dice did not settle",
        )
    if not enemy:
        return (), {
            "feature": _WHERE,
            "authority": found.authority,
            "result": "not_an_enemy",
        }
    return _grant(holder, found, dice, hidden=hidden)


def _grant(
    holder: TurnCharacter, found: Terms, dice: object, *, hidden: bool
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """*holder*'s gain from one qualifying drop: its effects and record.
    Its keep-or-take is asked of *holder*'s player (shown), or keeps what
    is held (hidden)."""
    record: dict[str, object] = {
        "feature": _WHERE,
        "authority": found.authority,
    }
    hp = holder.stored.state.hit_points
    if hp is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the attacker records no hit points")
    gained = amount(holder, found)
    held = hp.temporary or 0
    record |= {"amount": gained, "held_before": held}
    gain = _gain_effect(holder, gained)
    source = hp.temporary_source
    ours = source is not None and source.record_key == DARK_ONES_BLESSING
    if held == 0 or (ours and gained > held):
        return (gain,), {**record, "result": "gained", "held_after": gained}
    if ours:
        # Its own: fewer of the same kind is no real choice.
        return (), {**record, "result": "kept_larger", "held_after": held}
    if hidden or _hidden(dice):
        chosen: str | None = _hidden_choice()
        record["chosen_by"] = "hidden_default"
    else:
        chosen = decide(
            dice,
            DecisionRequest(
                decider=("character", str(holder.subject_id)),
                prompt=(
                    f"Dark One's Blessing gives you {gained} Temporary Hit Points. "
                    f"Temporary Hit Points don't stack: take them, or keep the "
                    f"{held} you have?"
                ),
                options=(
                    DecisionOption(
                        TAKE, f"Take {gained} Temporary Hit Points", (gain,)
                    ),
                    DecisionOption(KEEP, f"Keep your {held} Temporary Hit Points", ()),
                ),
                source_refs=(_WHERE, _NO_STACKING),
            ),
        )
    if chosen == TAKE:
        return (gain,), {**record, "result": "replaced", "held_after": gained}
    if chosen in (KEEP, None):
        result = "kept" if chosen == KEEP else "not_asked"
        return (), {**record, "result": result, "held_after": held}
    raise _refuse(
        RefusalKind.INVALID_SELECTION, f"{chosen!r} is not a Dark One's Blessing option"
    )
