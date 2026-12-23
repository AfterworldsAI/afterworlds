"""Divine/Primal Order roles and class cantrips -- CRD Issue 15d (#231) AC2.

A Cleric's Divine Order and a Druid's Primal Order are one choice of two
roles (``classes.md``:2176, :3450). The sheet records it only through what
the role grants, as play reads it (:func:`.checks._order_bonus`):

* the bonus role (Thaumaturge, Magician): its one extra cantrip known,
  cited to the role and on the class's bound spell list
  (:func:`.checks._role_recorded`);
* the other role (Protector, Warden): its weapon and armor training cited to
  the role (:func:`.grants.chosen_option`); all of it, since one cited
  grant chooses the role and an omitted one would silently go unread.

A cantrip cited to the class proves neither role, so none is inferred.
Judged only where the binding types the bonus (C24+); earlier bindings
refuse the affected checks in play instead.

Every other cantrip known is judged by its effective source (membership
only; how many a class knows is not judged here):

* cited to a class: the class is held, the citation is the class itself
  (no unrelated component), the spell's typed level is 0, and it is on the
  class's bound list (``AuthorityIndex.spell_lists``). A class whose list
  has no cantrips (Ranger, Paladin) grants none;
* cited to a class feature: Blessed Warrior (``classes.md``:5580) and
  Druidic Warrior (:6364) are judged by :mod:`.fighting_style` where the
  binding types the option (C26); any other, or those on a binding that does
  not, fails closed as missing authority and is kept, not repaired: it may be
  legitimate;
* cited to an Order role the character has not gained: invented, and
  removable (a gained role's entries are the play reader's, above);
* species, feat and other sources are not this module's.

An offer excludes a cantrip only when an entry no pick moves already knows
it (:func:`_fixed`); :func:`chosen` refuses a result knowing one twice.

Nothing is chosen for the player. Each fault is named (:func:`failures`).
The player picks a role (with its cantrip from the list), or for a class
cantrip a list cantrip in its place (the same one, re-cited to the class,
when only the citation was wrong), or its removal when the class has none to
offer (:func:`choices`, :func:`chosen`), previewed before confirmation. A
role pick replaces what the sheet recorded for either role of that
feature, listed in the preview, since the choice is one role.
:func:`revision_failures` refuses only faults a revision newly adds, so a
sheet is never refused for what it was, and a role newly gained by a level
is asked for afterwards rather than blocking the level.
"""

from __future__ import annotations

from dataclasses import dataclass

from afterworlds.ingestion.mechanical.representation import (
    RecordKind,
    SpellDescriptorFact,
    WeaponAndArmorGrantFact,
)
from afterworlds.models.dnd5e_state import (
    ArmorTrainingGrant,
    Dnd5eCharacterState,
    GrantSource,
    SpellAccess,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import ArmorCategory
from afterworlds.pipeline.rpg import checks, fighting_style
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.grants import chosen_option
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)

__all__ = [
    "PREFIXES",
    "Choice",
    "Option",
    "choices",
    "chosen",
    "failures",
    "revision_failures",
]

#: Repair ``choose`` keys this module owns.
ROLE_PREFIX = "order_role:"
CANTRIP_PREFIX = "class_cantrip:"
PREFIXES = (ROLE_PREFIX, CANTRIP_PREFIX)
_PATH = "spell_access"
#: How a refusal of the play reader reads as a sheet problem.
_CODES = {
    RefusalKind.INVALID_SELECTION: FailureCode.INCONSISTENT,
    RefusalKind.MISSING_STATE: FailureCode.MISSING_STATE,
}


@dataclass(frozen=True)
class Option:
    key: str
    label: str


@dataclass(frozen=True)
class Choice:
    """One pick to make: *source* is where the choice comes from."""

    source: str
    kind: str
    options: tuple[Option, ...]
    #: Picks the choice takes, each a different option: identical faulty
    #: entries are one choice, one pick per entry (a lone "Remove" takes all).
    remaining: int = 1


def _title(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ").title()


def _cantrip(index: AuthorityIndex, spell: str) -> bool:
    record = index.record(spell)
    levels = {
        f.fact.level
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, SpellDescriptorFact)
    }
    return levels == {0}


def _list_cantrips(index: AuthorityIndex, cls: str) -> tuple[str, ...]:
    return tuple(
        sorted(s for s in index.spell_lists.get(cls, ()) if _cantrip(index, s))
    )


def _owner(
    index: AuthorityIndex, state: Dnd5eCharacterState, feature: str
) -> str | None:
    """The one class whose progression grants *feature* to this character."""
    owners = {
        cl.class_record_key
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
        if e.entitlement_key == feature and e.level <= cl.level
    }
    return next(iter(owners)) if len(owners) == 1 else None


def _orders(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> list[tuple[str, str, str]]:
    """Each gained Order whose bonus the binding types: (feature, role,
    alternative)."""
    held = checks._features(state, index, frozenset())
    return [
        (feature, role, alternative)
        for feature, role, alternative, _ in checks.ORDER_CHECK_BONUSES
        if feature in held and checks._order_fact(index, feature, role) is not None
    ]


def _role_failure(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    feature: str,
    role: str,
    alternative: str,
) -> StateFailure | None:
    try:
        excluded = chosen_option(index, state, feature, alternative)
        recorded = checks._role_recorded(state, index, feature, role, {})
    except AdjudicationRefusal as exc:
        return StateFailure(
            _CODES.get(exc.kind, FailureCode.MISSING_AUTHORITY), _PATH, exc.detail
        )
    if excluded and recorded:
        return StateFailure(
            FailureCode.INCONSISTENT,
            _PATH,
            f"the sheet records both {feature}/{role} and {feature}/{alternative}; "
            "the Sojourner chooses one role",
        )
    if not (excluded or recorded):
        return StateFailure(
            FailureCode.MISSING_STATE,
            _PATH,
            f"{feature} offers {role} or {alternative} and the sheet records "
            f"neither; record the Sojourner's choice: {role} as its one extra "
            f"cantrip known cited to {feature}/{role}, or {alternative} as its "
            f"training cited to {feature}/{alternative}. A cantrip cited to the "
            "class does not choose a role",
        )
    if excluded:
        training: list[WeaponProficiencyGrant | ArmorTrainingGrant] = [
            *(state.weapon_proficiencies or ()),
            *(state.armor_training or ()),
        ]
        held = {_grant_key(g) for g in training}
        missing = [
            _describe(g)
            for g in _alternative_grants(index, feature, alternative)
            if _grant_key(g) not in held
        ]
        if missing:
            return StateFailure(
                FailureCode.MISSING_STATE,
                _PATH,
                f"the sheet records {feature}/{alternative} without all its "
                f"training; record {', '.join(missing)} cited to "
                f"{feature}/{alternative}",
            )
    return None


def _grant_key(
    grant: WeaponProficiencyGrant | ArmorTrainingGrant,
) -> tuple[object, ...]:
    """What a training grant states and cites, apart from its choice_id."""
    stated = grant.model_dump(mode="json", exclude={"source"})
    return (
        type(grant),
        *sorted(stated.items()),
        grant.source.record_key,
        grant.source.component_key,
    )


def _levels(index: AuthorityIndex, spell: str) -> set[int]:
    record = index.record(spell)
    return {
        f.fact.level
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, SpellDescriptorFact)
    }


@dataclass(frozen=True)
class _Fault:
    """A cantrip known cited to a class, or to a class feature, that the
    binding does not prove. *repairable* is false for a feature's own grant:
    it may be legitimate, so it is kept as recorded and only named."""

    entry: SpellAccess
    failure: StateFailure
    repairable: bool


def _role_entry(entry: SpellAccess) -> bool:
    """Judged by the play reader (:func:`.checks._role_recorded`)."""
    return any(
        (entry.source.record_key, entry.source.component_key) == (f, r)
        for f, r, _, _ in checks.ORDER_CHECK_BONUSES
    )


def _class_fault(
    index: AuthorityIndex, state: Dnd5eCharacterState, entry: SpellAccess
) -> StateFailure | None:
    """Why a cantrip cited to a class is not that class's own; ``None`` when
    the binding proves it: the class is held, the citation is the class
    itself, the spell's typed level is 0, and it is on the class's bound
    list. Nothing is counted."""
    cls, component = entry.source.record_key, entry.source.component_key
    spell = entry.spell_record_key

    def fault(code: FailureCode, why: str) -> StateFailure:
        return StateFailure(
            code, _PATH, f"{spell} is recorded as a {cls} cantrip; {why}"
        )

    if cls not in {cl.class_record_key for cl in state.classes or ()}:
        return fault(FailureCode.INCONSISTENT, f"the character has no {cls} level")
    if component is not None:
        return fault(
            FailureCode.INCONSISTENT,
            f"it is cited to {cls}/{component}, which grants no cantrip; a class "
            "cantrip is cited to the class itself",
        )
    if not _list_cantrips(index, cls):
        return fault(
            FailureCode.INCONSISTENT,
            f"the {cls} spell list has no cantrips, so the class grants none",
        )
    levels = _levels(index, spell)
    if not levels:
        return fault(
            FailureCode.MISSING_AUTHORITY,
            "the binding types no spell level for it, so it is not proven a cantrip",
        )
    if levels != {0}:
        return fault(
            FailureCode.INCONSISTENT,
            f"it is a level {max(levels)} spell, not a cantrip",
        )
    if spell not in index.spell_lists.get(cls, frozenset()):
        return fault(
            FailureCode.INCONSISTENT,
            f"it is not on the {cls} spell list; replace it with one that is",
        )
    return None


def _cantrip_faults(index: AuthorityIndex, state: Dnd5eCharacterState) -> list[_Fault]:
    """Each cantrip known whose effective source is a class or a class
    feature, and which the binding does not prove. Order role entries are
    the play reader's (:func:`failures`); other sources (species, feats) are
    not this module's."""
    out: list[_Fault] = []
    gained = checks._features(state, index, frozenset())
    for entry in state.spell_access or ():
        if entry.mode != "cantrip_known":
            continue
        if _role_entry(entry):
            # A held role is the play reader's; one from an Order the
            # character never gained is invented, whatever it names.
            if entry.source.record_key not in gained:
                out.append(
                    _Fault(
                        entry,
                        StateFailure(
                            FailureCode.INCONSISTENT,
                            _PATH,
                            f"{entry.spell_record_key} is recorded as a cantrip "
                            f"from {entry.source.record_key}/"
                            f"{entry.source.component_key}, which the character "
                            "has not gained",
                        ),
                        True,
                    )
                )
            continue
        record = index.record(entry.source.record_key)
        kind = record.kind if record is not None else None
        if kind is RecordKind.CLASS:
            found = _class_fault(index, state, entry)
            if found is not None:
                out.append(_Fault(entry, found, True))
        elif kind is RecordKind.CLASS_FEATURE:
            if fighting_style.judges_cantrip(index, entry):
                continue  # a typed Fighting Style option's: judged there
            # No other fact family types a feature's cantrip grant than an
            # Order role's (Blessed Warrior and Druidic Warrior are prose
            # before C26): fail closed, keep the entry.
            where = f"{entry.source.record_key}/{entry.source.component_key}"
            out.append(
                _Fault(
                    entry,
                    StateFailure(
                        FailureCode.MISSING_AUTHORITY,
                        _PATH,
                        f"{entry.spell_record_key} is recorded as a cantrip from "
                        f"{where}, and the binding types no cantrip that feature "
                        "grants, so it cannot be proven; it is kept as recorded",
                    ),
                    False,
                )
            )
    return out


def failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """Why the recorded Order roles and class cantrips are not legal; empty
    when they are."""
    out = [
        f
        for feature, role, alternative in _orders(index, state)
        if (f := _role_failure(index, state, feature, role, alternative)) is not None
    ]
    out += [f.failure for f in _cantrip_faults(index, state)]
    return tuple(dict.fromkeys(out))


def revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* newly makes wrong. A role the
    revision newly gains (a first Cleric or Druid level) is not refused for
    being unrecorded: the level is gained, and the role asked for on the
    sheet (:func:`choices`)."""
    before = set(failures(index, stored))
    held = {f for f, _, _ in _orders(index, stored)}
    out = []
    for feature, role, alternative in _orders(index, proposed):
        found = _role_failure(index, proposed, feature, role, alternative)
        if found is None or found in before:
            continue
        unrecorded = (
            found.code is FailureCode.MISSING_STATE and "neither" in found.detail
        )
        if unrecorded and feature not in held:
            continue
        out.append(found)
    out += [
        f.failure for f in _cantrip_faults(index, proposed) if f.failure not in before
    ]
    return tuple(dict.fromkeys(out))


def _alternative_grants(
    index: AuthorityIndex, feature: str, alternative: str
) -> tuple[WeaponProficiencyGrant | ArmorTrainingGrant, ...]:
    """The other role's training, as its typed grant states it."""
    component = index.component(feature, alternative)
    facts = [
        ef.fact
        for ef in (component.facts if component is not None else ())
        if isinstance(ef.fact, WeaponAndArmorGrantFact)
        and ef.fact.chosen_option_of == feature
    ]
    if len(facts) != 1:
        return ()
    fact = facts[0]
    source = GrantSource(record_key=feature, component_key=alternative)
    armor = [ArmorCategory(a.value) for a in fact.armor_training.armor]
    if fact.armor_training.shields:
        armor.append(ArmorCategory.SHIELD)
    return (
        *(ArmorTrainingGrant(category=a, source=source) for a in armor),
        *(
            WeaponProficiencyGrant(category=c, source=source)
            for c in fact.weapons.categories
        ),
    )


def _fixed(index: AuthorityIndex, state: Dnd5eCharacterState) -> set[str]:
    """Spells known from entries no offered pick moves: not a faulty role's
    (a role pick replaces both roles' entries) and not a repairable cantrip
    fault (its own pick replaces or removes it). A pick may name a spell
    only a movable entry holds; :func:`chosen` refuses a result that would
    know it twice."""
    movable = {id(f.entry) for f in _cantrip_faults(index, state) if f.repairable}
    roles = {
        (feature, name)
        for feature, role, alternative in _orders(index, state)
        if _role_failure(index, state, feature, role, alternative) is not None
        for name in (role, alternative)
    }
    return {
        a.spell_record_key
        for a in state.spell_access or ()
        if id(a) not in movable
        and (a.source.record_key, a.source.component_key) not in roles
    }


def choices(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[Choice, ...]:
    """The picks offered for each faulty Order role and faulty class or
    role cantrip: every role, the bonus role with each list cantrip the
    character does not know from an entry no pick moves (:func:`_fixed`)."""
    fixed = _fixed(index, state)
    out: list[Choice] = []
    for feature, role, alternative in _orders(index, state):
        if _role_failure(index, state, feature, role, alternative) is None:
            continue
        options: list[Option] = []
        if _alternative_grants(index, feature, alternative):
            options.append(
                Option(f"{ROLE_PREFIX}{feature}:{alternative}", _title(alternative))
            )
        owner = _owner(index, state, feature)
        for spell in _list_cantrips(index, owner) if owner is not None else ():
            if spell not in fixed:
                options.append(
                    Option(
                        f"{ROLE_PREFIX}{feature}:{role}:{spell}",
                        f"{_title(role)}, with the cantrip {_title(spell)}",
                    )
                )
        if options:
            out.append(Choice(feature, f"{_title(feature)} role", tuple(options)))
    held = {cl.class_record_key for cl in state.classes or ()}
    # Identical entries share their key (``class_cantrip:<cls>:<component>:
    # <old>:<new>``), so they are one choice taking one pick per entry.
    stems: dict[str, int] = {}
    for fault in _cantrip_faults(index, state):
        if fault.repairable:
            stems[_stem(fault.entry)] = stems.get(_stem(fault.entry), 0) + 1
    for stem, count in stems.items():
        cls, _, old, _ = stem.removeprefix(CANTRIP_PREFIX).split(":")
        options = [
            Option(
                stem + s,
                f"Keep {_title(s)}, cited to the class" if s == old else _title(s),
            )
            for s in (_list_cantrips(index, cls) if cls in held else ())
            if s not in fixed
        ]
        if not options:
            # Nothing lawful to put in its place: the player may remove it
            # (every identical entry, each as faulty as the other).
            options, count = [Option(stem, f"Remove {_title(old)}")], 1
        kind = f"cantrip in place of {_title(old)}"
        if stems[stem] > 1:
            kind = (
                f"cantrips in place of {_title(old)} (recorded {stems[stem]} times)"
                if count > 1
                else f"removal of {_title(old)} (recorded {stems[stem]} times)"
            )
        out.append(Choice(cls, kind, tuple(options), min(count, len(options))))
    return tuple(out)


def _stem(entry: SpellAccess) -> str:
    """A class cantrip fault's key, less the pick."""
    return (
        f"{CANTRIP_PREFIX}{entry.source.record_key}:"
        f"{entry.source.component_key or '-'}:{entry.spell_record_key}:"
    )


def _refuse(detail: str) -> InvalidStateError:
    return InvalidStateError((StateFailure(FailureCode.INCONSISTENT, _PATH, detail),))


def chosen(
    index: AuthorityIndex, state: Dnd5eCharacterState, keys: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the player's picks (keys of :func:`choices`, up to a
    choice's ``remaining``, each different) made, and what changed. A role
    pick removes what the sheet recorded for either role of that feature and
    records the one picked; a cantrip pick replaces one off-list entry (the
    next of identical ones). Anything not offered, a key twice, or more
    picks than a choice takes is refused and nothing is done."""
    if not keys:
        return state, ()
    offered = {o.key: c for c in choices(index, state) for o in c.options}
    made: dict[Choice, int] = {}
    for key in keys:
        if key not in offered:
            raise _refuse("a choice named is not one the sheet offers")
        made[offered[key]] = made.get(offered[key], 0) + 1
    if len(set(keys)) != len(keys) or any(n > c.remaining for c, n in made.items()):
        raise _refuse("one pick is made for each choice")
    # What the picks place (a kept one included). Offers exclude only what no
    # pick moves, so the result is checked below: each is known once.
    placed = {
        k.rsplit(":", 1)[-1]
        for k in keys
        if k.startswith(ROLE_PREFIX) and k.count(":") == 3
    } | {k.rsplit(":", 1)[-1] for k in keys if k.startswith(CANTRIP_PREFIX)}
    placed.discard("")  # a removal places nothing
    access = list(state.spell_access or ())
    weapons = list(state.weapon_proficiencies or ())
    armor = list(state.armor_training or ())
    changes: list[str] = []
    for key in keys:
        if key.startswith(CANTRIP_PREFIX):
            cls, part, old, new = key.removeprefix(CANTRIP_PREFIX).split(":")
            component = None if part == "-" else part
            at = next(
                i
                for i, a in enumerate(access)
                if a.spell_record_key == old
                and (a.source.record_key, a.source.component_key) == (cls, component)
                and a.mode == "cantrip_known"
            )
            where = cls if component is None else f"{cls}/{component}"
            if not new:
                # Offered only when nothing may replace it: every identical
                # entry goes (see :func:`choices`).
                gone = [
                    x
                    for x in access
                    if x.mode == "cantrip_known" and _stem(x) == _stem(access[at])
                ]
                access = [x for x in access if all(x is not g for g in gone)]
                changes += [f"{cls} cantrip {old} from {where} removed"] * len(gone)
                continue
            access[at] = access[at].model_copy(
                update={
                    "spell_record_key": new,
                    "source": GrantSource(record_key=cls),
                }
            )
            changes.append(
                f"{cls} cantrip {old} from {where} now cited to {cls}"
                if new == old
                else f"{cls} cantrip {old} from {where} replaced by {new}"
            )
            continue
        feature, pick, *spell = key.removeprefix(ROLE_PREFIX).split(":")
        roles = next(
            (r, a) for f, r, a, _ in checks.ORDER_CHECK_BONUSES if f == feature
        )
        cited = {(feature, name) for name in roles}

        def cites(
            e: SpellAccess | WeaponProficiencyGrant | ArmorTrainingGrant,
            cited: set[tuple[str, str]] = cited,
        ) -> bool:
            return (e.source.record_key, e.source.component_key) in cited

        changes += [
            f"{_describe(e)} from {e.source.record_key}/{e.source.component_key} "
            "removed: the choice replaces it"
            for e in _entries(access, weapons, armor)
            if cites(e)
        ]
        access = [e for e in access if not cites(e)]
        weapons = [e for e in weapons if not cites(e)]
        armor = [e for e in armor if not cites(e)]
        source = GrantSource(record_key=feature, component_key=pick)
        if spell:
            access.append(
                SpellAccess(
                    pool_id=f"{feature}/{pick}",
                    spell_record_key=spell[0],
                    mode="cantrip_known",
                    source=source,
                )
            )
            changes.append(f"{pick} chosen at {feature}, with the cantrip {spell[0]}")
        else:
            for grant in _alternative_grants(index, feature, pick):
                if isinstance(grant, ArmorTrainingGrant):
                    armor.append(grant)
                else:
                    weapons.append(grant)
            changes.append(f"{pick} chosen at {feature}, with its training")
    twice = sorted(
        s
        for s in placed
        if sum(a.spell_record_key == s and a.mode == "cantrip_known" for a in access)
        > 1
    )
    if twice:
        raise _refuse(
            f"{', '.join(twice)} would be known twice; a cantrip is known once: "
            "choose a different one, or also replace the other entry"
        )
    update = {
        name: tuple(new) if new or getattr(state, name) is not None else None
        for name, new in (
            ("spell_access", access),
            ("weapon_proficiencies", weapons),
            ("armor_training", armor),
        )
    }
    return state.model_copy(update=update), tuple(changes)


def _entries(
    access: list[SpellAccess],
    weapons: list[WeaponProficiencyGrant],
    armor: list[ArmorTrainingGrant],
) -> list[SpellAccess | WeaponProficiencyGrant | ArmorTrainingGrant]:
    return [*access, *weapons, *armor]


def _describe(entry: SpellAccess | WeaponProficiencyGrant | ArmorTrainingGrant) -> str:
    if isinstance(entry, SpellAccess):
        return f"the cantrip {entry.spell_record_key}"
    if isinstance(entry, ArmorTrainingGrant):
        return f"{entry.category.value} training"
    target = entry.category.value if entry.category else entry.weapon_record_key
    return f"{target} weapon proficiency"
