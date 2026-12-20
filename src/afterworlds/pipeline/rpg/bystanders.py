"""Subjects that contribute to an operation without taking part in it — CRD
Issue 15c (codex-c7-boundary-classification, "Bystanders").

A rule that turns on another creature names that creature: the GameMaster
identifies it (its presence within the source's distance is an approved
spatial fact, OD-15c-1), and code reads it under its own binding, checks the
state the rule qualifies it by, and rechecks its revision at commit like any
other subject the turn read. An anonymous yes/no never stands in for it.

* **Close combat** (``play.combat/close_combat``): Disadvantage on a ranged
  attack when an enemy within 5 feet that can see the attacker and isn't
  Incapacitated is present. Each named enemy is checked: not Incapacitated;
  sight that depends on a sense (a Blinded enemy, an Invisible attacker) is
  not executable and refuses.
* **Pack Tactics** (a creature trait): an ally within 5 feet of the target
  that isn't Incapacitated.
* **Auras** that change another creature's saves (Aura of Protection and its
  kin, Boon of Fate's Improve Fate, Countercharm): code finds every holder in
  the story; the GameMaster states which cover a saver. A covering aura
  typed in its executed shape (:mod:`.auras`, #231 M1) applies to that one
  saver; any other refuses; a holder named out of range does not. A fall's
  save has no GameMaster answer: the map after the move decides
  (:func:`fall_auras`).

Who is an enemy or an ally is the GameMaster's identification; code does not
derive allegiance (no accepted state records it), and records the named
subjects in provenance.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg import familiars
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.grants import (
    refuse_unchosen_subclass,
    unchosen_subclass_features,
)
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

if TYPE_CHECKING:
    from afterworlds.mapper.models import Token

__all__ = [
    "AURAS",
    "IMMUNITY_AURAS",
    "OFF_WHILE_INCAPACITATED",
    "condition_targets",
    "conditioned",
    "settled_incapacitated",
    "working",
    "ZERO_HP_AURAS",
    "allies",
    "aura_holders",
    "check_auras",
    "enemies",
    "fall_auras",
    "zero_hp_savers",
]

#: Features by which one creature changes another's saving throws, read from
#: the save-contributor scan (``saves/save-contributor-scan.md``).
AURAS: frozenset[str] = frozenset(
    {
        "classes.paladin.aura_of_protection",
        "classes.paladin.aura_of_courage",
        "classes.paladin.oath_of_devotion.aura_of_devotion",
        "classes.bard.countercharm",
        "feats.boon_of_fate",
    }
)

#: The :data:`AURAS` that can change a zero-HP save (a death save, Relentless
#: Rage's, Undead Fortitude's): none is against Charmed or Frightened, the
#: only saves Aura of Courage, Aura of Devotion and Countercharm bear on.
ZERO_HP_AURAS: frozenset[str] = frozenset(
    {"classes.paladin.aura_of_protection", "feats.boon_of_fate"}
)


#: The :data:`AURAS` giving allies in them Immunity to a condition (#231 M1):
#: Aura of Devotion's Charmed (classes.md:5978), Aura of Courage's Frightened
#: (:5635). A hit applying it with no save changes no save, so these alone
#: are asked of its target (:func:`condition_targets`).
IMMUNITY_AURAS: dict[str, ConditionKind] = {
    "classes.paladin.oath_of_devotion.aura_of_devotion": ConditionKind.CHARMED,
    "classes.paladin.aura_of_courage": ConditionKind.FRIGHTENED,
}


#: Auras their holder's Incapacitated condition switches off: the Paladin's
#: ("inactive while you have the Incapacitated condition", classes.md:5623;
#: Courage and Devotion work only "in your Aura of Protection") and
#: Countercharm, taken as a Reaction (:876). Improve Fate states no action,
#: so it stays.
OFF_WHILE_INCAPACITATED: frozenset[str] = frozenset(
    {
        "classes.paladin.aura_of_protection",
        "classes.paladin.aura_of_courage",
        "classes.paladin.oath_of_devotion.aura_of_devotion",
        "classes.bard.countercharm",
    }
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


_INCAPACITATING = frozenset(
    {
        ConditionKind.INCAPACITATED,
        ConditionKind.PARALYZED,
        ConditionKind.PETRIFIED,
        ConditionKind.STUNNED,
        ConditionKind.UNCONSCIOUS,
    }
)


def settled_incapacitated(subject: TurnSubject) -> bool:
    """*subject* is Incapacitated by a condition no edge of this Turn can
    end: an untimed instance (a drop to 0's Unconscious). A timed one may
    lapse at an earlier edge, and unread conditions are no answer."""
    if subject.index is None:
        return False
    try:
        off = any(
            e.condition is ConditionKind.INCAPACITATED
            for e in effective(subject, subject.index)
        )
    except AdjudicationRefusal:
        return False
    return off and any(
        c.condition in _INCAPACITATING and c.ends is None
        for c in subject.stored.state.conditions or ()
    )


def working(
    holder: TurnSubject, held: set[str], unsettled: frozenset[str] = frozenset()
) -> set[str]:
    """The *held* auras working now: all of them unless the holder is
    settled Incapacitated (:func:`settled_incapacitated`) and the Turn
    cannot change its state (*unsettled*, subject ids); then none of
    :data:`OFF_WHILE_INCAPACITATED`."""
    if str(holder.subject_id) in unsettled or not settled_incapacitated(holder):
        return held
    return held - OFF_WHILE_INCAPACITATED


def _key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def _read(
    refs: tuple[SubjectRef, ...] | None,
    what: str,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    excluded: tuple[TurnSubject, ...],
) -> list[TurnSubject]:
    if refs is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"name the {what} (an empty list if there are none)",
        )
    out: list[TurnSubject] = []
    for ref in refs:
        key = (ref.kind, str(ref.subject_id))
        subject = actor if key == _key(actor) else subjects.get(key)
        if subject is None or subject.index is None:
            raise _refuse(RefusalKind.MISSING_STATE, f"{ref.kind} {ref.subject_id}")
        # A named physical bystander must be here: a familiar not recorded
        # present (dismissed, gone, unknown) is no ally or enemy within 5 feet.
        familiars.require_present(subject)
        if any(_key(subject) == _key(e) for e in excluded):
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"a {what} must be another creature"
            )
        out.append(subject)
    return out


def enemies(
    refs: tuple[SubjectRef, ...] | None,
    attacker: TurnSubject,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> list[str]:
    """The named enemies within 5 feet that qualify for close combat: each
    can act (isn't Incapacitated) and sees the attacker by ordinary sight."""
    qualifying = []
    for enemy in _read(refs, "enemies within 5 feet", actor, subjects, (attacker,)):
        assert enemy.index is not None
        if cannot_act(enemy):
            continue
        blinded = any(
            e.condition is ConditionKind.BLINDED for e in effective(enemy, enemy.index)
        )
        if blinded:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "whether a Blinded enemy sees the attacker depends on its senses, "
                "which is not executable here",
            )
        qualifying.append(f"{_key(enemy)[0]}:{enemy.subject_id}")
    return qualifying


def allies(
    refs: tuple[SubjectRef, ...] | None,
    attacker: TurnSubject,
    target: TurnSubject,
    actor: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> list[str]:
    """The named allies within 5 feet of the target that aren't
    Incapacitated."""
    found = _read(
        refs, "allies within 5 feet of the target", actor, subjects, (attacker, target)
    )
    return [f"{_key(a)[0]}:{a.subject_id}" for a in found if not cannot_act(a)]


def aura_holders(characters: list[TurnCharacter]) -> list[TurnCharacter]:
    """The story characters holding a feature in :data:`AURAS`."""
    from afterworlds.pipeline.rpg.saves import _held_keys

    out = []
    for character in characters:
        if character.index is None:
            continue
        if _held_keys(character, character.index, AURAS) & AURAS:
            out.append(character)
    return out


def zero_hp_savers(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> list[tuple[str, str]]:
    """The subjects *proposal* could make save outside the saves it forces
    (CRD Issue 15d, AC1): a dying ``begin_turn`` subject's death save, and a
    damage target that saves when dropped to 0 Hit Points (a raging Relentless
    Rage holder; a creature printing Undead Fortitude). An external aura could
    change each, so each is checked like a forced saver."""
    from afterworlds.pipeline.rpg import damage, lifecycle, rage

    def read(ref: SubjectRef) -> TurnSubject | None:
        key = (ref.kind, str(ref.subject_id))
        return character if key == _key(character) else subjects.get(key)

    if proposal.operation == "begin_turn" and proposal.subject is not None:
        subject = read(proposal.subject)
        try:
            dying = subject is not None and lifecycle.dying(subject)
        except AdjudicationRefusal:
            return []  # the edge's own preflight refuses it, in order
        # Regeneration that settles its 0 (a Troll) brings no death save.
        if subject is None or not dying or damage.settles_at_turn_start(subject):
            return []
        return [_key(subject)]
    sel = proposal.weapon_attack or proposal.creature_attack
    effect = proposal.creature_save_effect
    targets = (sel.target,) if sel is not None else effect.targets if effect else ()
    out = []
    for ref in targets:
        target = read(ref)
        if (isinstance(target, TurnCharacter) and rage.relentless_holder(target)) or (
            target is not None and damage.undead_fortitude(target) is not None
        ):
            out.append(_key(target))
    return out


def condition_targets(
    proposal: RollProposal, subjects: dict[tuple[str, str], TurnSubject]
) -> tuple[list[tuple[str, str]], frozenset[str]]:
    """The target of a creature's hit that applies a condition with no save
    (a Sprite's Enchanting Bow: Charmed, monsters-A-Z.md), and the
    :data:`IMMUNITY_AURAS` that would make it immune; nothing when no such
    aura bears on the conditions the hit can apply. A rider with a save is
    a forced save (:meth:`.adapter.D20RulesSystemAdapter.savers`)."""
    from afterworlds.pipeline.rpg import creature_attacks

    attack = proposal.creature_attack
    if attack is None:
        return [], frozenset()
    creature = subjects.get((attack.attacker.kind, str(attack.attacker.subject_id)))
    if not isinstance(creature, TurnCreature):
        return [], frozenset()
    try:
        rider = creature_attacks._attack_fact(creature, attack.entry).hit_effect
    except AdjudicationRefusal:
        return [], frozenset()  # the operation's own preflight refuses it
    applied = set()
    if rider is not None and rider.condition is not None:
        applied.add(rider.condition.condition)
        if rider.linked is not None:
            applied.add(rider.linked.condition.condition)
    relevant = frozenset(k for k, c in IMMUNITY_AURAS.items() if c in applied)
    if not relevant:
        return [], frozenset()
    return [(attack.target.kind, str(attack.target.subject_id))], relevant


def fall_auras(
    holders: list[TurnCharacter], mover: TurnCharacter, tokens: Iterable[Token]
) -> None:
    """Refuse, before Relentless Rage's question, a fall's save an aura could
    change (CRD Issue 15d). No GameMaster names who covers a fall, so the map
    as the move leaves it decides: a holder with no token on the mover's map
    is out of range; one placed only coarsely refuses (its place is unknown);
    one placed refuses, since no fact types the aura's reach."""
    from afterworlds.pipeline.rpg.saves import _held_keys

    placed = {t.ref: t for t in tokens}
    for holder in holders:
        index = holder.index
        if (
            holder.sheet_id == mover.sheet_id
            or index is None
            or not _held_keys(holder, index, AURAS) & ZERO_HP_AURAS
        ):
            continue
        token = placed.get(f"character:{holder.sheet_id}")
        if token is None:
            continue
        if token.square is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"aura holder {holder.sheet_id} is placed only coarsely, so whether "
                "its aura covers the fall's save is unknown",
            )
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"aura holder {holder.sheet_id} is on the mover's map and no fact types "
            "its aura's reach, so whether it changes the fall's save is unknown",
        )


def check_auras(
    holders: list[TurnCharacter],
    savers: list[tuple[str, str]],
    in_range: tuple[SubjectRef, ...] | None,
    relevant: frozenset[str] = AURAS,
    unsettled: frozenset[str] = frozenset(),
    also: frozenset[str] = frozenset(),
    what: str = "this save",
    among: list[tuple[str, str]] | None = None,
    per_target: dict[str, frozenset[tuple[str, str]]] | None = None,
) -> None:
    """Refuse a save an aura held by another creature could change: the
    GameMaster names which holders' auras cover the savers. A named holder's
    executed auras (:func:`.auras.executable`, applied by :func:`.auras.cover`)
    play when it can cover one saver; its unexecuted ones, or one list
    naming it for several savers, still refuse. *relevant*: the auras that
    can change these saves (a holder of only others is no question). A
    holder whose relevant auras are all switched off (:func:`working`;
    *unsettled*: subject ids the Turn could change) is no question either.
    *also*: other ids the same list may name (a combatant's held trait,
    :func:`.prose_holds.check_covering`). *per_target*: an area effect's
    ``aura_coverage`` (:func:`.auras.coverage`), each holder id with exactly
    the asked subjects its aura covers."""
    from afterworlds.pipeline.rpg.saves import _held_keys

    def unchosen(h: TurnCharacter) -> frozenset[str]:
        # Auras of a subclass the holder's sheet leaves unchosen (#231 AC2).
        assert h.index is not None  # noqa: S101 - callers checked
        return frozenset(unchosen_subclass_features(h.index, h.stored.state)) & AURAS

    # A holder that is itself a saver still covers the other savers; only
    # its own save is its own (#231 M1: a Paladin inside the area).
    others = [
        h for h in holders if any(s != ("character", str(h.subject_id)) for s in savers)
    ]
    changing = [
        h
        for h in others
        if h.index is not None
        and working(
            h, (_held_keys(h, h.index, AURAS) | unchosen(h)) & relevant, unsettled
        )
    ]
    if not savers or not changing:
        return
    from afterworlds.pipeline.rpg import auras

    per_target = per_target or {}
    if in_range is None and not per_target:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"name which of these aura holders cover {what}, in auras_in_range "
            "(an empty list if none): "
            + ", ".join(
                f"{h.subject_id} ({auras.reach(h)}-foot aura)" for h in changing
            ),
        )
    holders_here = {str(h.subject_id) for h in others}
    known = holders_here | also
    for ref in in_range or ():
        if str(ref.subject_id) not in known:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, f"{ref.subject_id} holds no such aura"
            )
    covering = {str(r.subject_id) for r in in_range or ()}
    asked = set(among or savers)
    for i, covers in per_target.items():
        if i not in holders_here:
            raise _refuse(RefusalKind.INVALID_SELECTION, f"{i} holds no such aura")
        if i in covering:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"aura holder {i} is named in both auras_in_range and aura_coverage",
            )
        if covers - asked:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"aura_coverage names subjects for aura holder {i} that this "
                "operation does not ask about: "
                + ", ".join(sorted(s for _, s in covers - asked)),
            )
    # A per-target holder bears only on the savers its entry names.
    named = [
        h
        for h in changing
        if str(h.subject_id) in covering
        or per_target.get(str(h.subject_id), frozenset()) & set(savers)
    ]
    if not named:
        return
    for h in named:
        assert h.index is not None  # noqa: S101 - changing holders have one
        live = working(h, set(unchosen(h) & relevant), unsettled)
        refuse_unchosen_subclass(h.index, h.stored.state, live.__contains__)
    unexecuted = sorted(
        k
        for h in named
        if h.index is not None
        for k in working(h, _held_keys(h, h.index, AURAS) & relevant, unsettled)
        - _executed(h, unsettled)
    )
    if unexecuted:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"an aura held by another creature can change {what} and is not "
            "executable here: " + ", ".join(unexecuted),
        )
    for h in named:
        if str(h.subject_id) in per_target:
            continue  # it covers exactly the subjects its entry names
        # Executed: the operation's one list covers every subject it was
        # asked about (*among*, every question of the operation; :func:`.auras.
        # cover`), so it must be asked about one other at most.
        targets = [
            s
            for s in dict.fromkeys(among or savers)
            if s != ("character", str(h.subject_id))
        ]
        if len(targets) > 1:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"auras_in_range names aura holder {h.subject_id} for an operation "
                f"with {len(targets)} other savers, and one list cannot say which "
                "of them its aura covers; for an area effect, name the targets "
                "it covers in aura_coverage instead",
            )


def _executed(holder: TurnCharacter, unsettled: frozenset[str]) -> frozenset[str]:
    """The holder's auras executed for another's roll now (C25 as proposed,
    :func:`.auras.executable`): none while this Turn could change its state
    (*unsettled*) or while it is Incapacitated by a condition an earlier edge
    could end, since whether its aura works at the roll is then unknown."""
    from afterworlds.pipeline.rpg import auras

    if str(holder.subject_id) in unsettled or (
        not auras.active(holder) and not settled_incapacitated(holder)
    ):
        return frozenset()
    return auras.executable(holder)


def conditioned(
    proposal: RollProposal,
    sheet: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
    savers: list[tuple[str, str]],
) -> tuple[list[tuple[str, str]], frozenset[str]]:
    """The subjects that may roll in *proposal* while already Charmed or
    Frightened, and the :data:`IMMUNITY_AURAS` that would leave that
    condition with no effect (#231 M1: *"If a Charmed ally enters the aura,
    that condition has no effect on that ally while there"*): another
    holder's is asked like a save (:func:`check_auras`); the roller's own,
    untyped, refuses (typed, :func:`.conditions.effective` executes it)."""
    from afterworlds.pipeline.rpg import auras

    rollers = list(savers)
    if proposal.creature_attack is not None:
        a = proposal.creature_attack.attacker
        rollers.append((a.kind, str(a.subject_id)))
    elif proposal.creature_save_effect is None:
        rollers.append(("character", str(sheet.subject_id)))
    out: list[tuple[str, str]] = []
    relevant: set[str] = set()
    for key in dict.fromkeys(rollers):
        subject = sheet if key == _key(sheet) else subjects.get(key)
        if subject is None or subject.index is None:
            continue
        try:
            has = {e.condition for e in effective(subject, subject.index, raw=True)}
        except AdjudicationRefusal:
            continue  # the operation's own preflight refuses it
        mine = {k for k, c in IMMUNITY_AURAS.items() if c in has}
        if isinstance(subject, TurnCharacter):
            # Its own feature of a subclass its sheet leaves unchosen (#231
            # AC2) could leave the condition with no effect: an aura, or a
            # Rage's Mindless Rage (whose Immunity :func:`.auras.immune` reads).
            from afterworlds.pipeline.rpg import rage

            bearing = set(mine)
            if has & {ConditionKind.CHARMED, ConditionKind.FRIGHTENED} and (
                rage.active(subject) is not None
            ):
                bearing.add(auras.MINDLESS_RAGE)
            refuse_unchosen_subclass(
                subject.index, subject.stored.state, bearing.__contains__
            )
        if not mine:
            continue
        if isinstance(subject, TurnCharacter):
            own = working(subject, _held_aura_keys(subject) & mine)
            untyped = own - auras.executable(subject)
            if untyped:
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"the roller's {', '.join(sorted(untyped))} leaves its "
                    "condition with no effect and is not executable here",
                )
        out.append(key)
        relevant |= mine
    return out, frozenset(relevant)


def _held_aura_keys(character: TurnCharacter) -> set[str]:
    from afterworlds.pipeline.rpg.saves import _held_keys

    assert character.index is not None  # noqa: S101 - callers checked
    return _held_keys(character, character.index, AURAS)
