"""Seeing, from light, obscurement and senses — #231 M2 everyday
(``rules-glossary.md`` Bright Light, Dim Light, Darkness, Lightly/Heavily
Obscured, Darkvision, Blindsight, Truesight, Blinded, Invisible;
``.claude-pr/m2-everyday/progress.md``).

Executable only where the binding types the light levels' obscurement and the
senses' perception rules (C28 ``light_level`` and ``perception_rule``) and
Heavily Obscured's Blinded only for seeing *into* it (C28 qualifier
``trying_to_see_into_obscured_space``); C27 types none and refuses by name.

* **Judged on the seen space.** Obscurement is the target's light, never the
  observer's: an observer in Darkness sees a target in Bright Light.
* **Senses.** A character's recorded :class:`SenseGrant` ranges; a creature's
  printed grants where the release types its Senses line (C29, none printed:
  ordinary sight), else it refuses wherever a sense would decide (C27, C28:
  its sight is the GameMaster's statement there). Tremorsense locates, never
  sees.
* **Range** is the stated distance; with none, a sense's range refuses rather
  than defaulting to seen.
* **Gray.** Darkvision in Darkness sees as in Dim Light and discerns colors
  only as shades of gray (candidate ``darkvision_gray_gm_constraint``: a
  narration constraint, no roll change); :attr:`Seen.gray` carries it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from afterworlds.ingestion.mechanical.representation import (
    AdvantageState,
    ConditionEffectFact,
    ConditionKind,
)
from afterworlds.models.rpg import LightLevel, PerceptionSight, RollProposal
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "BLINDSIGHT",
    "BOON_OF_TRUESIGHT",
    "DARKVISION",
    "DEVILS_SIGHT",
    "FERAL_SENSES",
    "PROSE_SIGHTS",
    "TRUESIGHT",
    "WITCH_SIGHT",
    "AttackSight",
    "ProseSight",
    "Seen",
    "attack_sight",
    "check_map",
    "invisible",
    "judge",
    "prose_sight",
    "prose_sight_hold",
    "refuse_contradicted",
    "sees",
    "target_sees",
    "typed",
]

DARKVISION = "glossary.darkvision"
BLINDSIGHT = "glossary.blindsight"
TRUESIGHT = "glossary.truesight"

_LIGHTS = {
    ("glossary.bright_light", "bright_light"): ("bright_light", None),
    ("glossary.dim_light", "dim_light"): ("dim_light", "lightly_obscured"),
    ("glossary.darkness", "darkness"): ("darkness", "heavily_obscured"),
}
_RULES = {
    (DARKVISION, "darkvision"): {
        "sees_dim_light_as_bright_in_range",
        "sees_darkness_as_dim_in_range",
    },
    (BLINDSIGHT, "blindsight"): {
        "sees_in_range_unless_total_cover",
        "sees_invisible_in_range",
    },
    (TRUESIGHT, "truesight"): {
        "sees_in_normal_and_magical_darkness_in_range",
        "sees_invisible_in_range",
    },
}
_INTO = "trying_to_see_into_obscured_space"


def _v(x: object) -> str:
    return str(getattr(x, "value", x))


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def typed(index: AuthorityIndex) -> bool:
    """Whether *index* types light, obscurement and the three sight senses
    as the source states them."""
    from afterworlds.ingestion.mechanical.representation import (
        LightLevelFact,
        PerceptionRuleFact,
    )
    from afterworlds.pipeline.rpg.recovery import typed_facts

    for (record, component), (level, obscured) in _LIGHTS.items():
        found = typed_facts(index, record, component, LightLevelFact)
        if [(_v(f.level), f.obscurement and _v(f.obscurement)) for f in found] != [
            (level, obscured)
        ]:
            return False
    for (record, component), rules in _RULES.items():
        perceived = typed_facts(index, record, component, PerceptionRuleFact)
        if {_v(f.rule) for f in perceived} != rules:
            return False
    heavy = index.component("glossary.heavily_obscured", "heavily_obscured")
    blinds = [
        ef
        for ef in (heavy.facts if heavy else ())
        if isinstance(ef.fact, ConditionEffectFact)
        and ef.fact.condition is ConditionKind.BLINDED
    ]
    q = blinds[0].qualifier.applies_when if blinds and blinds[0].qualifier else None
    return (
        len(blinds) == 1
        and q is not None
        and _v(getattr(q, "perception", None)) == _INTO
        and not q.negated
    )


@dataclass(frozen=True)
class Seen:
    """Whether an observer sees a target, and how."""

    sees: bool
    #: ``sight``, or the sense record that sees (Darkvision, Blindsight,
    #: Truesight); ``None`` when unseen.
    by: str | None = None
    #: The target's space is Lightly Obscured to it (Disadvantage on a
    #: Wisdom (Perception) check that relies on sight); ``None`` where a
    #: creature's untyped Darkvision would decide it.
    lightly_obscured: bool | None = False
    #: Colors only as shades of gray (Darkvision in Darkness).
    gray: bool = False


TREMORSENSE = "glossary.tremorsense"


def _header(index: AuthorityIndex, record_key: str) -> list[Any] | None:
    """The facts of *record_key*'s stat-block header (the component its CR
    line's Experience Points are typed on, where C29 puts the Senses line's
    grants); ``None`` for no stat block."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureExperiencePointsFact,
    )

    record = index.record(record_key)
    for c in record.components if record else ():
        facts = [ef.fact for ef in c.facts]
        if any(isinstance(f, CreatureExperiencePointsFact) for f in facts):
            return facts
    return None


def _grant(fact: object) -> bool:
    from afterworlds.ingestion.mechanical.representation import (
        Sense,
        SensoryCapabilityFact,
    )

    return (
        isinstance(fact, SensoryCapabilityFact)
        and fact.can_perceive  # the printed senses a stat block grants
        and fact.sense
        in (Sense.DARKVISION, Sense.BLINDSIGHT, Sense.TRUESIGHT, Sense.TREMORSENSE)
        and fact.range_feet is not None
    )


_SENSES_TYPED: dict[int, tuple[AuthorityIndex, bool]] = {}


def senses_typed(index: AuthorityIndex) -> bool:
    """Whether *index* types the stat blocks' Senses lines (C29: every line's
    named senses, so a block granting none sees by ordinary sight alone),
    rather than binding them as prose (C27, C28). C29 lands all 309 grants as
    one delta, so a printed grant on any stat-block header marks the release.
    """
    cached = _SENSES_TYPED.get(id(index))
    if cached is not None and cached[0] is index:
        return cached[1]
    from afterworlds.ingestion.mechanical.representation import (
        CreatureExperiencePointsFact,
    )

    found = any(
        any(isinstance(ef.fact, CreatureExperiencePointsFact) for ef in c.facts)
        and any(_grant(ef.fact) for ef in c.facts)
        for r in index.records.values()
        for c in r.components
    )
    if len(_SENSES_TYPED) > 16:
        _SENSES_TYPED.clear()
    _SENSES_TYPED[id(index)] = (index, found)
    return found


def _creature_grants(creature: TurnSubject) -> list[Any] | None:
    from afterworlds.pipeline.rpg.defense import template

    if not isinstance(creature, TurnCreature) or creature.index is None:
        return None
    if not senses_typed(creature.index):
        return None
    facts = _header(creature.index, template(creature))
    return None if facts is None else [f for f in facts if _grant(f)]


def creature_senses(creature: TurnSubject) -> tuple[tuple[str, int], ...] | None:
    """*creature*'s printed senses as (sense record, range) where the release
    types its stat block's Senses line (C29), ``()`` for a block printing
    Passive Perception only (ordinary sight, no fake sense); ``None`` where
    the release binds the line as prose (C27, C28), so its sight stays the
    GameMaster's statement. Tremorsense is listed but is never sight."""
    grants = _creature_grants(creature)
    if grants is None:
        return None
    return tuple((f"glossary.{_v(f.sense)}", f.range_feet) for f in grants)


def _unimpeded(creature: TurnSubject) -> int | None:
    """The range of a printed Darkvision "(unimpeded by magical Darkness)"
    (C29's seven), or ``None``."""
    from afterworlds.ingestion.mechanical.representation import Sense

    ranges = [
        f.range_feet
        for f in _creature_grants(creature) or ()
        if f.sense is Sense.DARKVISION and f.unimpeded_by_magical_darkness
    ]
    return max(ranges) if ranges else None


_TREMOR_RULES = {
    "pinpoints_on_shared_surface_in_range",
    "cant_detect_in_air",
    "not_a_form_of_sight",
}


def tremor_typed(index: AuthorityIndex) -> bool:
    """Whether *index* types Tremorsense's perception rules (C28)."""
    from afterworlds.ingestion.mechanical.representation import PerceptionRuleFact
    from afterworlds.pipeline.rpg.recovery import typed_facts

    found = typed_facts(index, TREMORSENSE, "tremorsense", PerceptionRuleFact)
    return {_v(f.rule) for f in found} == _TREMOR_RULES


def locates(observer: TurnSubject, distance_ft: int | None) -> bool:
    """Whether *observer*'s Tremorsense reaches *distance_ft*: it pinpoints
    a creature touching the same surface, never in the air, and is not sight
    (``glossary.tremorsense``); the shared surface is the GameMaster's."""
    if distance_ft is None:
        return False
    if isinstance(observer, TurnCharacter):
        ranges = [
            g.range_feet
            for g in observer.stored.state.senses or ()
            if g.sense_record_key == TREMORSENSE
        ]
    else:
        ranges = [r for s, r in creature_senses(observer) or () if s == TREMORSENSE]
    return any(r is not None and distance_ft <= r for r in ranges)


def _blinded(subject: TurnSubject) -> bool:
    from afterworlds.pipeline.rpg.conditions import effective

    assert subject.index is not None
    return any(
        e.condition is ConditionKind.BLINDED for e in effective(subject, subject.index)
    )


WITCH_SIGHT = "classes.warlock.eldritch_invocation_options.witch_sight"
WITCH_SIGHT_FT = 30
DEVILS_SIGHT = "classes.warlock.eldritch_invocation_options.devils_sight"
FERAL_SENSES = "classes.ranger.feral_senses"
BOON_OF_TRUESIGHT = "feats.boon_of_truesight"


@dataclass(frozen=True)
class ProseSight:
    """A character's sight source every binding leaves prose (its record
    types no grant): where it could change a computed sight it is held by
    name before any die rather than silently left out."""

    record: str
    printed: str
    owner: str
    range_ft: int
    #: The typed sense it grants (Blindsight, Truesight); ``None`` for
    #: Devil's Sight, which sees normally in Dim Light and Darkness.
    sense: str | None


#: Prerequisites and ranges as printed: Witch Sight ``classes.md``:9164-9168
#: (Level 15+ Warlock), Devil's Sight :8991-8995 (Level 2+ Warlock), Feral
#: Senses :6406-6408 (Ranger level 18), Boon of Truesight ``feats.md``:175-183
#: (Epic Boon, Level 19+).
PROSE_SIGHTS = (
    ProseSight(WITCH_SIGHT, "Witch Sight: Truesight 30 feet", "#231 M3", 30, TRUESIGHT),
    ProseSight(
        DEVILS_SIGHT,
        "Devil's Sight: sees normally in Dim Light and Darkness, magical or "
        "not, within 120 feet",
        "#231 M3",
        120,
        None,
    ),
    ProseSight(
        FERAL_SENSES,
        "Feral Senses: Blindsight 30 feet",
        "untyped grant",
        30,
        BLINDSIGHT,
    ),
    ProseSight(
        BOON_OF_TRUESIGHT,
        "Boon of Truesight: Truesight 60 feet",
        "untyped grant",
        60,
        TRUESIGHT,
    ),
)


def _holds(state: Any, source: ProseSight) -> bool:
    """Whether the sheet claims *source* (read as recorded, so an invalid
    sheet cannot fail it open), its grant not already recorded as a typed
    sense of at least its range (that sense is then computed instead)."""
    from afterworlds.pipeline.rpg.prose_holds import picked_invocations

    if source.record in (WITCH_SIGHT, DEVILS_SIGHT):
        claimed = source.record in picked_invocations(state)
    elif source.record == FERAL_SENSES:
        claimed = any(
            c.class_record_key == "classes.ranger" and c.level >= 18
            for c in state.classes or ()
        )
    else:
        claimed = any(f.feat_record_key == source.record for f in state.feats or ())
    return claimed and not any(
        g.sense_record_key == source.sense and g.range_feet >= source.range_ft
        for g in state.senses or ()
    )


def prose_sight(
    observer: TurnSubject, distance_ft: int | None, *, sees_invisible: bool = False
) -> tuple[ProseSight, ...]:
    """*observer*'s held prose sight sources whose range could reach
    *distance_ft* (unstated: it could); with *sees_invisible*, only those
    whose sense sees the Invisible."""
    if not isinstance(observer, TurnCharacter):
        return ()
    return tuple(
        s
        for s in PROSE_SIGHTS
        if (distance_ft is None or distance_ft <= s.range_ft)
        and not (sees_invisible and s.sense is None)
        and _holds(observer.stored.state, s)
    )


def prose_sight_hold(source: ProseSight) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{source.record} ({source.printed}) can decide what this character "
        f"sees here and is not executable here ({source.owner})",
    )


def _aspect(seen: Seen, perceiving: bool) -> tuple[bool, bool | None, bool]:
    # What a roll or narration turns on (the obscurement only a Perception
    # check reads); which sense sees is only the record.
    return seen.sees, perceiving and seen.lightly_obscured, seen.gray


def sees(
    observer: TurnSubject,
    *,
    light: LightLevel,
    distance_ft: int | None,
    invisible: bool = False,
    total_cover: bool = False,
    perceiving: bool = False,
) -> Seen:
    """Whether *observer* sees a target in *light* at *distance_ft*, or a
    typed refusal where the binding, a sense or the distance is unknown.
    Where a held prose sight source (:data:`PROSE_SIGHTS`) could change the
    answer (*perceiving*: including the obscurement), it refuses by name
    (:func:`prose_sight_hold`) rather than answer without it."""
    seen = _sees(observer, light, distance_ft, invisible, total_cover)
    for source in prose_sight(observer, distance_ft):
        try:
            if source.sense is None:  # Devil's Sight: as in Bright Light
                normal = light in ("dim", "darkness", "magical_darkness")
                other = _sees(
                    observer,
                    "bright" if normal else light,
                    distance_ft,
                    invisible,
                    total_cover,
                )
            else:
                other = _sees(
                    observer,
                    light,
                    distance_ft,
                    invisible,
                    total_cover,
                    {source.sense: source.range_ft},
                )
            changed = _aspect(seen, perceiving) != _aspect(other, perceiving)
        except AdjudicationRefusal:
            changed = True  # its range needs the unstated distance
        if changed:
            raise prose_sight_hold(source)
    return seen


def _sees(
    observer: TurnSubject,
    light: LightLevel,
    distance_ft: int | None,
    invisible: bool,
    total_cover: bool,
    extra: dict[str, int] | None = None,
) -> Seen:
    """:func:`sees` from the recorded senses, plus *extra* sense ranges
    (what a held prose source would add)."""
    index = observer.index
    if index is None or not typed(index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "light, obscurement and senses are not typed under this binding",
        )
    if total_cover:
        # Nothing sees through Total Cover, Blindsight included.
        return Seen(False)

    printed = None if isinstance(observer, TurnCharacter) else creature_senses(observer)

    def within(sense: str) -> bool:
        if isinstance(observer, TurnCharacter):
            ranges = [
                g.range_feet
                for g in observer.stored.state.senses or ()
                if g.sense_record_key == sense
            ]
            if extra and sense in extra:
                ranges.append(extra[sense])
        elif printed is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "a creature's senses are not typed; state whether it sees",
            )
        else:
            ranges = [r for s, r in printed if s == sense]
        if not ranges:
            return False
        if distance_ft is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "the distance between them decides a sense's range; state it",
            )
        return distance_ft <= max(ranges)

    if _blinded(observer):
        return Seen(True, BLINDSIGHT) if within(BLINDSIGHT) else Seen(False)
    if invisible:
        # Only a sense that sees the Invisible does; Truesight pierces any
        # Darkness but not a non-light obscurement (fog).
        if within(BLINDSIGHT):
            return Seen(True, BLINDSIGHT)
        if light != "heavily_obscured" and within(TRUESIGHT):
            return Seen(True, TRUESIGHT)
        return Seen(False)
    if light == "bright":
        return Seen(True, "sight")
    if light == "dim":
        if printed is None and not isinstance(observer, TurnCharacter):
            # Seen either way; whether its Darkvision lifts the obscurement
            # is untyped for a creature.
            return Seen(True, "sight", lightly_obscured=None)
        if within(DARKVISION):
            return Seen(True, DARKVISION)
        # Blindsight sees in range without physical sight (rules-glossary
        # Blindsight), so no obscurement. Unstated distance: seen either way;
        # perception_sources asks for it where the Disadvantage turns on it.
        if distance_ft is not None and within(BLINDSIGHT):
            return Seen(True, BLINDSIGHT)
        return Seen(True, "sight", lightly_obscured=True)
    if light == "darkness":
        if within(TRUESIGHT):
            return Seen(True, TRUESIGHT)
        if within(DARKVISION):
            if within(BLINDSIGHT):
                # Unobscured by Blindsight; colors still only Darkvision's gray.
                return Seen(True, BLINDSIGHT, gray=True)
            return Seen(True, DARKVISION, lightly_obscured=True, gray=True)
    if light == "magical_darkness":
        if within(TRUESIGHT):
            return Seen(True, TRUESIGHT)
        reach = _unimpeded(observer)
        if reach is not None and not within(BLINDSIGHT):
            # Codex 23:15: within the printed grant's own range it sees as
            # Darkvision in Darkness (as Dim Light, gray); no general exception.
            if distance_ft is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "the distance between them decides a sense's range; state it",
                )
            if distance_ft <= reach:
                return Seen(True, DARKVISION, lightly_obscured=True, gray=True)
    # Heavily Obscured (Darkness unpierced, magical Darkness, fog): Blinded
    # for seeing into it — Blindsight alone perceives.
    return Seen(True, BLINDSIGHT) if within(BLINDSIGHT) else Seen(False)


def check_own_light(
    carrier: TurnSubject,
    stated: LightLevel,
    field: str,
    distance_ft: int | None = 0,
) -> None:
    """Refuse a stated light at a space *distance_ft* from *carrier* (0: its
    own) that a light source it has burning contradicts (:func:`.light.
    shown`: Bright within its radius, Dim for the radius beyond or a lowered
    hood's). A Cone (facing unknown) and an unknown distance are not read;
    magical Darkness and fog are no light level a source lifts."""
    if (
        not isinstance(carrier, TurnCharacter)
        or stated not in ("dim", "darkness")
        or distance_ft is None
    ):
        return
    from afterworlds.pipeline.rpg import channel_divinity, light

    # Gear's sources and a lit Sacred Weapon (#231 M2 Paladin), by radius.
    rows = [
        r
        for r in (*light.shown(carrier), *channel_divinity.shown(carrier))
        if not r.get("cone")
    ]
    bright = [b for r in rows if (b := r.get("bright_radius_ft") or 0) > 0]
    dim = [
        *(
            (r.get("bright_radius_ft") or 0) + (r.get("dim_beyond_ft") or 0)
            for r in rows
            if (r.get("bright_radius_ft") or 0) > 0
        ),
        *(r.get("dim_radius_ft") or 0 for r in rows),
    ]
    if any(distance_ft <= b for b in bright):
        carried = "bright"
    elif any(distance_ft <= d for d in dim if d > 0):
        carried = "dim"
    else:
        return
    if carried == "bright" or stated == "darkness":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{field} {stated} contradicts the {carried} light a burning source "
            f"sheds there ({distance_ft} feet from it)",
        )


LIGHTLY_OBSCURED = "glossary.lightly_obscured/lightly_obscured"


def _lightly_typed(index: AuthorityIndex) -> bool:
    """Whether the binding types Lightly Obscured's Disadvantage on Wisdom
    (Perception) checks qualified to a check that requires sight (C28)."""
    from afterworlds.ingestion.mechanical.representation import AdvantageFact, Skill

    component = index.component(*LIGHTLY_OBSCURED.split("/"))
    for ef in component.facts if component else ():
        q = ef.qualifier.applies_when if ef.qualifier else None
        if (
            isinstance(ef.fact, AdvantageFact)
            and ef.fact.state is AdvantageState.DISADVANTAGE
            and ef.fact.roll.skill is Skill.PERCEPTION
            and q is not None
            and not q.negated
            and _v(getattr(q, "perception", None)) == "check_requires_sight"
        ):
            return True
    return False


def _has_sense(observer: TurnSubject, sense: str) -> bool:
    if isinstance(observer, TurnCharacter):
        recorded = observer.stored.state.senses or ()
        return any(g.sense_record_key == sense for g in recorded) or any(
            s.sense == sense for s in prose_sight(observer, None)  # held, if stated
        )
    return any(s == sense for s, _ in creature_senses(observer) or ())


def perception_sources(
    seeker: TurnSubject, sight: PerceptionSight | None
) -> tuple[str, ...]:
    """The Disadvantage a Wisdom (Perception) check by *seeker* (a character,
    or a creature seeking a hidden one) takes from what it looks at
    (*sight*): Lightly Obscured unless a sense lifts it. Nothing where vision
    is untyped (C27); a refusal where the sight is unstated, the space can't
    be seen at all (Blinded for seeing into it: a check requiring sight
    fails, which stays prose), or a creature's untyped senses would decide."""
    index = seeker.index
    if index is None or not typed(index):
        return ()
    if sight is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a Wisdom (Perception) check may rely on sight; state "
            "perception_sight (its light null where it doesn't)",
        )
    if sight.light is None:
        return ()
    if sight.through_heavily_obscured:
        blind = _computed(seeker, "heavily_obscured", sight.distance_ft, False)
        if blind is not None and blind.sees:
            return ()  # Blindsight reaches through it, unobscured
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "looking through a Heavily Obscured space is not typed (only "
            "seeing into it) and no Blindsight reaches; narrate it, or state "
            "a null light for a check that doesn't rely on sight",
        )
    untyped = _refuse(
        RefusalKind.MISSING_AUTHORITY,
        "the seeking creature's printed senses decide what it sees there and "
        "are not typed under this binding; a search by hearing or smell "
        "states perception_sight with a null light",
    )
    try:
        seen = sees(
            seeker, light=sight.light, distance_ft=sight.distance_ft, perceiving=True
        )
    except AdjudicationRefusal as refusal:
        if isinstance(seeker, TurnCharacter) or creature_senses(seeker) is not None:
            raise
        raise untyped from refusal
    if not seen.sees:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "the seeker can't see that space, so a check relying on sight "
            "fails automatically, which is not executable here; narrate it",
        )
    if seen.lightly_obscured is None:
        raise untyped
    if not seen.lightly_obscured:
        return ()
    if sight.distance_ft is None and _has_sense(seeker, BLINDSIGHT):
        # A Blindsight in range would lift the Disadvantage (sees() leaves
        # the unstated distance unasked, as seeing is decided either way).
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the distance between them decides a sense's range; state it",
        )
    if not _lightly_typed(index):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{LIGHTLY_OBSCURED}'s Perception Disadvantage is not typed",
        )
    return (LIGHTLY_OBSCURED,)


def check_map(
    proposal: object,
    character: TurnCharacter,
    subjects: Iterable[TurnSubject],
    placement: object,
) -> None:
    """Refuse an attack's stated ``distance_ft`` the scene's map measures
    otherwise (generic where a token is hidden). The map has no light or
    senses (``mapper/views.py``): it never supplies sight."""
    from afterworlds.models.rpg import RollProposal

    assert isinstance(proposal, RollProposal)
    weapon, creature = proposal.weapon_attack, proposal.creature_attack
    sel = weapon or creature
    if placement is None or sel is None or sel.distance_ft is None:
        return
    by_ref = {
        (
            "character" if isinstance(s, TurnCharacter) else "creature",
            str(s.subject_id),
        ): s
        for s in (character, *subjects)
    }
    by = creature.attacker if creature is not None else proposal.actor
    one = by_ref.get((by.kind, str(by.subject_id))) if by is not None else character
    other = by_ref.get((sel.target.kind, str(sel.target.subject_id)))
    if one is None or other is None:
        return
    measured = placement.feet(one, other)  # type: ignore[attr-defined]
    if measured is None or measured == sel.distance_ft:
        return
    precise = _refuse(
        RefusalKind.INVALID_SELECTION,
        f"distance_ft does not match the scene's map ({measured} feet)",
    )
    if not placement.hidden([one, other]):  # type: ignore[attr-defined]
        raise precise
    from afterworlds.pipeline.rpg.aura_reach import _GENERIC

    raise _refuse(RefusalKind.INVALID_SELECTION, _GENERIC) from precise


def with_map_distance(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: Iterable[TurnSubject],
    placement: object,
) -> RollProposal:
    """*proposal* with an unstated attack or Hide observer ``distance_ft``
    the scene's map measures filled in; unchanged off the map, where a token
    is unplaced, or where either is hidden (nothing hidden is used)."""
    from afterworlds.pipeline.rpg import hide

    if placement is None:
        return proposal
    by_ref = {
        (
            "character" if isinstance(s, TurnCharacter) else "creature",
            str(s.subject_id),
        ): s
        for s in (character, *subjects)
    }

    def feet(a: object, b: object) -> int | None:
        one = by_ref.get((a.kind, str(a.subject_id)))  # type: ignore[attr-defined]
        other = by_ref.get((b.kind, str(b.subject_id)))  # type: ignore[attr-defined]
        if one is None or other is None or placement.hidden([one, other]):  # type: ignore[attr-defined]
            return None
        return placement.feet(one, other)  # type: ignore[attr-defined,no-any-return]

    weapon, creature = proposal.weapon_attack, proposal.creature_attack
    if weapon is not None and weapon.distance_ft is None:
        by = proposal.actor or hide._ref(character)
        measured = feet(by, weapon.target)
        if measured is not None:
            weapon = weapon.model_copy(update={"distance_ft": measured})
            return proposal.model_copy(update={"weapon_attack": weapon})
    if creature is not None and creature.distance_ft is None:
        measured = feet(creature.attacker, creature.target)
        if measured is not None:
            creature = creature.model_copy(update={"distance_ft": measured})
            return proposal.model_copy(update={"creature_attack": creature})
    sel = proposal.hide
    if sel is not None and sel.observers:
        hider = hide._who(proposal, character)
        observers = tuple(
            (
                o.model_copy(update={"distance_ft": feet(hider, o.enemy)})
                if o.distance_ft is None
                else o
            )
            for o in sel.observers
        )
        if observers != sel.observers:
            return proposal.model_copy(
                update={"hide": sel.model_copy(update={"observers": observers})}
            )
    return proposal


def invisible(subject: TurnSubject) -> bool:
    """Whether *subject* has the Invisible condition (hiding's included: a
    hidden subject is Invisible), recorded or printed on its stat block."""
    from afterworlds.pipeline.rpg.conditions import effective

    index = subject.index
    assert index is not None
    if isinstance(subject, TurnCreature):
        from afterworlds.pipeline.rpg.defense import template
        from afterworlds.pipeline.rpg.encounters import _with_standing

        subject = _with_standing(subject, index, template(subject))
    return any(
        e.condition is ConditionKind.INVISIBLE for e in effective(subject, index)
    )


def _deafened(subject: TurnSubject) -> bool:
    from afterworlds.pipeline.rpg.conditions import effective

    assert subject.index is not None
    return any(
        e.condition is ConditionKind.DEAFENED for e in effective(subject, subject.index)
    )


def judge(
    observer: TurnSubject,
    *,
    light: LightLevel,
    distance_ft: int | None,
    seen_invisible: bool,
    stated: bool | None,
    field: str,
    through: bool = False,
) -> tuple[bool, Seen | None]:
    """Whether *observer* sees the other subject: computed wherever the
    light, senses and conditions decide it, else the GameMaster's *stated*
    answer named *field* (a creature's untyped senses, or a line *through*
    a Heavily Obscured space). A statement made before a same-Turn hide's
    die may be overtaken by it, so a computed answer wins rather than
    refusing after that die."""
    if through:
        # Heavily Obscured types Blinded only for seeing *into* its space: a
        # computed "unseen" stands; a computed "seen" holds through it only
        # by Blindsight, else it is the GameMaster's call.
        plain = _computed(observer, light, distance_ft, seen_invisible)
        if plain is not None and (not plain.sees or plain.by == BLINDSIGHT):
            return plain.sees, plain
        blind = _computed(observer, "heavily_obscured", distance_ft, seen_invisible)
        if blind is not None and blind.sees:
            return True, blind
        if stated is None:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "the line of sight crosses a Heavily Obscured space, which the "
                f"binding types only for seeing into it; state {field}",
            )
        return stated, None
    seen = _computed(observer, light, distance_ft, seen_invisible)
    if seen is not None:
        return seen.sees, seen
    if stated is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "a creature's senses decide whether it sees here and are not typed "
            f"under this binding; state {field}",
        )
    return stated, None


def stated_instead(observer: TurnSubject, refusal: Exception) -> bool:
    """Whether *refusal* from :func:`sees` leaves *observer*'s sight to the
    GameMaster's statement: a creature whose senses are prose (C27, C28). A
    typed creature's missing distance still refuses."""
    if not isinstance(refusal, AdjudicationRefusal) or isinstance(
        observer, TurnCharacter
    ):
        return False
    return (
        refusal.kind is RefusalKind.MISSING_STATE and creature_senses(observer) is None
    )


def _computed(
    observer: TurnSubject, light: str, distance_ft: int | None, invisible: bool
) -> Seen | None:
    """:func:`sees`, or ``None`` where :func:`stated_instead` hands it to
    the GameMaster."""
    try:
        return sees(
            observer,
            light=light,  # type: ignore[arg-type]
            distance_ft=distance_ft,
            invisible=invisible,
        )
    except AdjudicationRefusal as refusal:
        if stated_instead(observer, refusal):
            return None
        raise


@dataclass(frozen=True)
class AttackSight:
    """Both directions of sight for one attack roll, and their record."""

    attacker_sees: bool
    target_sees: bool
    advantage: tuple[str, ...]
    disadvantage: tuple[str, ...]
    record: dict[str, object]


def target_sees(
    sight: AttackSight | None, attacker: TurnSubject, target: TurnSubject
) -> bool | None:
    """The attack's one answer whether *target* sees *attacker* (computed, or
    the GameMaster's statement where the engine has none), for every reader
    of it: Dodge, a defensive Reaction, a creature's Reaction. ``None`` where
    vision is untyped, or where a condition only projected for the preflight
    (``speculative``) may change it: each reader keeps its own reading."""
    if sight is None or attacker.speculative or target.speculative:
        return None
    return sight.target_sees


def refuse_contradicted(stated: bool, sees: bool | None) -> None:
    """Refuse a ``hit_defense.sees_attacker`` the attack's own sight
    (:func:`target_sees`) contradicts. Which way is not named."""
    if sees is not None and stated != sees:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "hit_defense.sees_attacker contradicts this attack's sight of the "
            "attacker (computed from light, senses and conditions, or stated "
            "as target_sees_attacker); state it to match",
        )


def _side(sees_: bool, seen: Seen | None, subject: TurnSubject) -> dict[str, object]:
    kind = "character" if isinstance(subject, TurnCharacter) else "creature"
    side: dict[str, object] = {
        "sees": sees_,
        "observer": {"kind": kind, "subject_id": str(subject.subject_id)},
        "by": seen.by if seen else "gamemaster",
    }
    if seen is not None and seen.gray:
        # Darkvision in Darkness: colors only as shades of gray (a narration
        # constraint, candidate darkvision_gray_gm_constraint).
        side["gray"] = True
    return side


def attack_sight(
    attacker: TurnSubject,
    target: TurnSubject,
    *,
    attacker_light: LightLevel,
    target_light: LightLevel,
    distance_ft: int | None,
    attacker_sees_target: bool | None,
    target_sees_attacker: bool | None,
    target_at_aimed_location: bool | None,
    through_heavily_obscured: bool | None = None,
    target_on_shared_surface: bool | None = None,
) -> AttackSight | None:
    """An attack roll's sight, both ways (``play.combat`` Unseen Attackers
    and Targets): each side's light is the seen subject's space. ``None``
    where the binding leaves vision untyped (the caller keeps refusing what
    needs a sense). An unseen target the attacker also can't locate by
    hearing (hidden, or the attacker Deafened) is attacked at an aimed
    location the GameMaster states; a wrong guess misses automatically,
    which the binding leaves prose, so it refuses (narrate the miss)."""
    index = attacker.index
    if index is None or not typed(index):
        return None
    from afterworlds.pipeline.rpg import channel_divinity, hide
    from afterworlds.pipeline.rpg.retaliation import _unseen

    # #231 M2 Paladin: a lit Sacred Weapon's Bright Light on its holder.
    channel_divinity.check_light(attacker, attacker_light, "attacker_light")
    channel_divinity.check_light(target, target_light, "target_light")
    # #231 M2 everyday: a burning Torch, Lamp or Lantern's (gear) likewise.
    check_own_light(attacker, attacker_light, "attacker_light")
    check_own_light(target, target_light, "target_light")
    # ...and on the other's space, where the distance is known.
    check_own_light(attacker, target_light, "target_light", distance_ft)
    check_own_light(target, attacker_light, "attacker_light", distance_ft)

    attacker_sees, a_seen = judge(
        attacker,
        light=target_light,
        distance_ft=distance_ft,
        seen_invisible=invisible(target),
        stated=attacker_sees_target,
        field="attacker_sees_target",
        through=bool(through_heavily_obscured),
    )
    target_sees, t_seen = judge(
        target,
        light=attacker_light,
        distance_ft=distance_ft,
        seen_invisible=invisible(attacker),
        stated=target_sees_attacker,
        field="target_sees_attacker",
        through=bool(through_heavily_obscured),
    )
    located = False
    if not attacker_sees:
        unheard = bool(hide.standing(target)) or _deafened(attacker)
        if (
            unheard
            and target_at_aimed_location is None
            and tremor_typed(index)
            and locates(attacker, distance_ft)
        ):
            # Tremorsense pinpoints, never sees: the unseen Disadvantage stays.
            if target_on_shared_surface is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    "the attacker's Tremorsense pinpoints a target touching the "
                    "same surface, never one in the air; state "
                    "target_on_shared_surface",
                )
            located = target_on_shared_surface
        if target_at_aimed_location is False:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "an attack aimed where the unseen target isn't misses "
                "automatically, which play.combat/unseen_target leaves untyped; "
                "narrate the miss (no roll)",
            )
        if target_at_aimed_location is None and unheard and not located:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                "the attacker can neither see nor hear where the target is; "
                "state target_at_aimed_location",
            )
    advantage = (
        ()
        if target_sees
        else (_unseen(index, "unseen_attacker", AdvantageState.ADVANTAGE),)
    )
    disadvantage = (
        ()
        if attacker_sees
        else (_unseen(index, "unseen_target", AdvantageState.DISADVANTAGE),)
    )
    record: dict[str, object] = {
        "attacker": _side(attacker_sees, a_seen, attacker),
        "target": _side(target_sees, t_seen, target),
    }
    if located:
        record["located_by"] = TREMORSENSE
    if through_heavily_obscured:
        record["through_heavily_obscured"] = True
    return AttackSight(attacker_sees, target_sees, advantage, disadvantage, record)
