"""Gaining a level -- CRD Issue 15d, acceptance criterion 2 (advancement).

The source's rule (``character-creation.md`` "Level Advancement"): when a
character's Experience Point total equals or exceeds a number in the
Character Advancement table, they reach that level. The table is read from
the bound Rules Package (the C14 rows, :class:`CharacterAdvancementRowFact`);
no threshold is written here.

"Gaining a Level" has five steps. This module computes what steps 1, 2 and 4
write for a level whose step 3 records nothing on the sheet but a usage
counter: the class level and ``level_history``, the Hit Point gain and its
evidence, one more Hit Point Die, and the usage counters the class's
progression states at the new level. The maximum is
:func:`sheet_legality.stated_maximum`'s, so the gain's minimum and the
Constitution modifier are applied there and nowhere else. The Proficiency
Bonus is derived from the level wherever it is read.

**Which levels.** A gained level's features can need a choice (a subclass,
an Ability Score Improvement or feat, Fighting Style, expertise, more
cantrips or prepared spells) or change a recorded field (Speed, spell slots,
spell access). The typed facts do not say which: Fighting Style and Metamagic
are prose, exactly like Danger Sense. So admission fails closed: a class
level is gained here only when it is in :data:`REVIEWED_LEVELS`, reviewed
against the source text, *and* the bound package states exactly the reviewed
entitlements at that level with no known-count increase. Everything else is
refused with the entitlements that need what this path cannot record. A
first level in a new class (multiclassing) is refused: its prerequisite and
the proficiencies it grants are not typed. A level is also refused when the
character level it reaches brings a species grant the sheet cannot record
(:data:`SPECIES_LEVEL_GRANTS`). Both tables were reviewed against the source
records, so a level is refused when an applied override touched the class,
a reviewed feature record of that level, or the character's species.
"""

from __future__ import annotations

from collections.abc import Mapping

from afterworlds.ingestion.mechanical.representation import (
    CharacterAdvancementRowFact,
)
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    HitPointGain,
    UsageCounter,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.validation import KNOWN_COUNT_ENTITLEMENTS

__all__ = [
    "LEVEL_ADVANCEMENT",
    "REVIEWED_LEVELS",
    "SPECIES_LEVEL_GRANTS",
    "gain_refusal",
    "gained_state",
    "reached_level",
    "thresholds",
]

LEVEL_ADVANCEMENT = ("character_creation.level_advancement", "character_advancement")

#: Class levels whose gain this path can record, each with the entitlements
#: the bound package must state at that level, reviewed against
#: ``docs/sources/community/dnd-5e-srd-markdown/classes.md`` (December 2026).
#: None needs a choice when gained or changes a recorded field; Action Surge
#: is a usage counter the progression states. Danger Sense and Reckless
#: Attack (Barbarian 2), Tactical Mind (Fighter 2), Extra Attack and Tactical
#: Shift (Fighter 5), Cunning Action (Rogue 2), Cunning Strike (its choice is
#: made per use) and Uncanny Dodge (Rogue 5) are applied in play, if at all,
#: from the class level. Not admitted, with the reason: every level 3
#: (subclass), 4 (Ability Score Improvement); Barbarian 5 and Monk 2 (Speed);
#: casters (cantrips, prepared spells, slots); Paladin and Ranger 2 (Fighting
#: Style, Deft Explorer); every level above 5 (not reviewed).
REVIEWED_LEVELS: Mapping[tuple[str, int], frozenset[str]] = {
    ("classes.barbarian", 2): frozenset(
        {
            "classes.barbarian.danger_sense",
            "classes.barbarian.reckless_attack",
            "rages",
            "weapon_mastery",
        }
    ),
    ("classes.fighter", 2): frozenset(
        {
            "classes.fighter.action_surge",
            "classes.fighter.tactical_mind",
            "second_wind",
            "weapon_mastery",
        }
    ),
    ("classes.fighter", 5): frozenset(
        {
            "classes.fighter.extra_attack",
            "classes.fighter.tactical_shift",
            "second_wind",
            "weapon_mastery",
        }
    ),
    ("classes.rogue", 2): frozenset({"classes.rogue.cunning_action"}),
    ("classes.rogue", 5): frozenset(
        {"classes.rogue.cunning_strike", "classes.rogue.uncanny_dodge"}
    ),
}

#: What each species grants when the *character* level (every class
#: together) reaches a level, reviewed against
#: ``docs/sources/community/dnd-5e-srd-markdown/character-origins.md``
#: (December 2026). The bound package states these traits only in prose.
#: Elven Lineage and Fiendish Legacy teach a spell at 3 and 5, always
#: prepared and castable once per Long Rest without a slot; Draconic Flight
#: and Large Form are once-per-Long-Rest uses from 5. The sheet records no
#: species spell or species use, so reaching one of these levels is refused
#: whichever class takes it. Dwarven Toughness is applied per level by
#: ``sheet_legality.stated_maximum``; Breath Weapon's damage (5, 11, 17) and
#: Proficiency Bonus uses change no recorded field and are applied in play,
#: if at all, from the level. A species not listed is refused at every level.
SPECIES_LEVEL_GRANTS: Mapping[str, Mapping[int, str]] = {
    "character_origins.dragonborn": {5: "Draconic Flight"},
    "character_origins.dwarf": {},
    "character_origins.elf": {3: "an Elven Lineage spell", 5: "an Elven Lineage spell"},
    "character_origins.gnome": {},
    "character_origins.goliath": {5: "Large Form"},
    "character_origins.halfling": {},
    "character_origins.human": {},
    "character_origins.orc": {},
    "character_origins.tiefling": {
        3: "a Fiendish Legacy spell",
        5: "a Fiendish Legacy spell",
    },
}


def thresholds(index: AuthorityIndex) -> tuple[int, ...] | None:
    """The Experience Points that reach each level, ``result[n - 1]`` for
    level *n*, or ``None`` when *index* states no complete table: rows for
    levels 1 to N each stated once, totals rising. A partial table is not
    half-read."""
    component = index.component(*LEVEL_ADVANCEMENT)
    rows = sorted(
        (f.fact.level, f.fact.experience_points)
        for f in (component.facts if component is not None else ())
        if isinstance(f.fact, CharacterAdvancementRowFact)
    )
    if not rows or [level for level, _ in rows] != list(range(1, len(rows) + 1)):
        return None
    totals = tuple(xp for _, xp in rows)
    if any(b <= a for a, b in zip(totals, totals[1:], strict=False)):
        return None
    return totals


def reached_level(table: tuple[int, ...], experience_points: int) -> int:
    """The highest level whose total *experience_points* equals or exceeds."""
    return sum(1 for total in table if experience_points >= total)


def gain_refusal(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str
) -> str | None:
    """Why the next level in *class_key* cannot be gained through this path,
    as a player-facing sentence; ``None`` when it can."""
    held = {c.class_record_key: c for c in state.classes or ()}
    if class_key not in held:
        return (
            "A first level in a new class (multiclassing) needs that class's "
            "prerequisite and the proficiencies it grants, which this sheet "
            "cannot record yet."
        )
    level = held[class_key].level + 1
    entries = [e for e in index.progression(class_key) if e.level == level]
    stated = {e.entitlement_key for e in entries}
    reviewed = REVIEWED_LEVELS.get((class_key, level))
    if reviewed is None or stated != reviewed:
        unreviewed = sorted(stated - (reviewed or frozenset()))
        named = ", ".join(_name(k) for k in unreviewed) or "its features"
        return (
            f"Level {level} in this class brings {named}, which needs a choice "
            "or a sheet change this sheet cannot record yet."
        )
    before = {
        e.entitlement_key: e.quantity
        for e in index.progression(class_key)
        if e.level == level - 1
    }
    grown = sorted(
        e.entitlement_key
        for e in entries
        if e.entitlement_key in KNOWN_COUNT_ENTITLEMENTS
        and (e.quantity or 0) > (before.get(e.entitlement_key) or 0)
    )
    if grown:
        return (
            f"Level {level} in this class adds a choice of "
            f"{', '.join(_name(k) for k in grown)}, which this sheet cannot "
            "record yet."
        )
    # The rosters were reviewed against the source records; an override on a
    # record they rest on is not that authority (``AuthorityIndex.overridden``
    # is per record, so any part touched refuses). Other overrides do not.
    touched = sorted(k for k in (class_key, *reviewed) if k in index.overridden)
    if touched:
        return (
            f"Level {level} in this class rests on "
            f"{', '.join(_name(k) for k in touched)}, which an override in this "
            "Rules Package changed, so this sheet cannot record it yet."
        )
    character_level = sum(c.level for c in held.values()) + 1
    species = state.species.record_key if state.species is not None else None
    if species in index.overridden:
        return (
            f"What this character's species grants at character level "
            f"{character_level} was changed by an override in this Rules "
            "Package, so this sheet cannot record it yet."
        )
    granted = SPECIES_LEVEL_GRANTS.get(species or "")
    if granted is None:
        return (
            f"What this character's species grants at character level "
            f"{character_level} has not been reviewed, so this sheet cannot "
            "record it yet."
        )
    if character_level in granted:
        return (
            f"Character level {character_level} brings "
            f"{granted[character_level]} from this character's species, which "
            "this sheet cannot record yet."
        )
    return None


def _name(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ")


def gained_state(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    class_key: str,
    gain: HitPointGain,
) -> Dnd5eCharacterState:
    """*state* one level higher in *class_key* (held, admitted by
    :func:`gain_refusal`), with *gain* as that level's Hit Point evidence.
    The Hit Point maximum is left for the caller to take from
    ``sheet_legality.stated_maximum``; current Hit Points are not moved."""
    assert state.classes is not None and state.level_history is not None
    assert state.hit_point_gains is not None
    classes = tuple(
        (
            c.model_copy(update={"level": c.level + 1})
            if c.class_record_key == class_key
            else c
        )
        for c in state.classes
    )
    (gained,) = (c for c in classes if c.class_record_key == class_key)
    pools = list(state.hit_point_dice or ())
    for i, pool in enumerate(pools):
        if pool.die == gained.hit_die:
            pools[i] = pool.model_copy(update={"total": pool.total + 1})
            break
    else:
        pools.append(HitPointDicePool(die=gained.hit_die, total=1, expended=0))
    counters = list(state.usage_counters or ())
    for entry in index.progression(class_key):
        if (
            entry.level != gained.level
            or not entry.quantity
            or entry.entitlement_key in KNOWN_COUNT_ENTITLEMENTS
        ):
            continue
        for i, counter in enumerate(counters):
            if (counter.source.record_key, counter.entitlement_key) == (
                class_key,
                entry.entitlement_key,
            ):
                counters[i] = counter.model_copy(update={"maximum": entry.quantity})
                break
        else:
            counters.append(
                UsageCounter(
                    counter_id=f"{class_key}:{entry.entitlement_key}",
                    source=GrantSource(record_key=class_key),
                    entitlement_key=entry.entitlement_key,
                    maximum=entry.quantity,
                    expended=0,
                )
            )
    return state.model_copy(
        update={
            "classes": classes,
            "level_history": (*state.level_history, class_key),
            "hit_point_gains": (*state.hit_point_gains, gain),
            "hit_point_dice": tuple(pools),
            "usage_counters": (
                tuple(counters)
                if counters or state.usage_counters is not None
                else None
            ),
        }
    )
