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
level is also refused when the character level it reaches brings a species
grant the sheet cannot record (:data:`SPECIES_LEVEL_GRANTS`). Both tables
were reviewed against the source records, so a level is refused when an
applied override touched the class, a reviewed feature record of that level,
or the character's species.

**A first level in a new class** (``character-creation.md`` "Multiclassing")
is the same gain at class level 1, after three checks read from the bound
package: the C15 prerequisite (:class:`MulticlassPrerequisiteFact`: the
stated least score in each class's :class:`ClassPrimaryAbilityFact`, one of
an ``any_of`` row or all of an ``all_of`` row, for the new class and every
current one); what the class's ``as_a_multiclass_character`` record grants
(only some of its starting proficiencies, never the level 1 set; any grant
is refused, as the sheet cannot yet record one); and a second way to
calculate Armor Class (:data:`ALTERNATIVE_BASE_AC`), which is a choice. The
class level 1 roster must then be reviewed like any other. The Hit Points are
those for a level after 1 (:class:`MulticlassHitPointsFact`, applied by
``sheet_legality``). A further level in a class already held has no
prerequisite.
"""

from __future__ import annotations

from collections.abc import Mapping

from afterworlds.ingestion.mechanical.representation import (
    CharacterAdvancementRowFact,
    ClassPrimaryAbilityFact,
    HitPointDieFact,
    MulticlassPrerequisiteFact,
    MulticlassProficiencyGrantFact,
    MulticlassSkillProficiencyChoiceFact,
    RecordKind,
)
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    HitPointGain,
    UsageCounter,
)
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.validation import KNOWN_COUNT_ENTITLEMENTS

__all__ = [
    "ALTERNATIVE_BASE_AC",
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
#: from the class level. Monk 1, reachable only as a new class: Martial Arts
#: and Unarmored Defense, neither a choice nor a recorded field (both refused
#: in play by the attack and Armor Class guards). Not admitted, with the
#: reason: every other level 1 (Fighting Style, Weapon Mastery, Expertise,
#: Thieves' Cant, Divine or Primal Order, spells, Eldritch Invocations);
#: every level 3 (subclass), 4 (Ability Score Improvement); Barbarian 5 and
#: Monk 2 (Speed); casters (cantrips, prepared spells, slots); Paladin and
#: Ranger 2 (Fighting Style, Deft Explorer); every level above 5 (not
#: reviewed).
REVIEWED_LEVELS: Mapping[tuple[str, int], frozenset[str]] = {
    ("classes.monk", 1): frozenset(
        {"classes.monk.martial_arts", "classes.monk.unarmored_defense"}
    ),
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

MULTICLASSING = "character_creation.multiclassing"

#: Features that are another way to calculate Armor Class. With more than
#: one, the character benefits from only one at a time, which they choose
#: (``character-creation.md`` "Multiclassing" > "Armor Class"; the sheet's
#: ``base_armor_class``). Reviewed against ``classes.md`` (December 2026).
ALTERNATIVE_BASE_AC = frozenset(
    {
        "classes.barbarian.unarmored_defense",
        "classes.monk.unarmored_defense",
        "classes.sorcerer.draconic_sorcery.draconic_resilience",
    }
)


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
    as a player-facing sentence; ``None`` when it can. For a class not held
    this is a first level in it (multiclassing)."""
    held = {c.class_record_key: c for c in state.classes or ()}
    entry: str | None = None
    if class_key in held:
        level = held[class_key].level + 1
    else:
        level = 1
        early = _entry_refusal(index, state, class_key)
        if early is not None:
            return early
        entry = _entry_grants(index, class_key)
    entries = [e for e in index.progression(class_key) if e.level == level]
    stated = {e.entitlement_key for e in entries}
    reviewed = REVIEWED_LEVELS.get((class_key, level))
    if reviewed is None or stated != reviewed:
        unreviewed = sorted(stated - (reviewed or frozenset()))
        named = ", ".join(_name(k) for k in unreviewed) or "its features"
        return " ".join(
            r
            for r in (
                entry,
                f"Level {level} in this class brings {named}, which needs a "
                "choice or a sheet change this sheet cannot record yet.",
            )
            if r
        )
    if entry is not None:
        return entry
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
    rests_on = (class_key, *reviewed)
    if class_key not in held:
        rests_on += (f"{class_key}.as_a_multiclass_character",)
    touched = sorted(k for k in rests_on if k in index.overridden)
    if touched:
        return (
            f"Level {level} in this class rests on "
            f"{', '.join(_name(k) for k in touched)}, which an override in this "
            "Rules Package changed, so this sheet cannot record it yet."
        )
    if class_key not in held:
        other = _held_features(index, state) & ALTERNATIVE_BASE_AC
        if other and reviewed & ALTERNATIVE_BASE_AC:
            return (
                f"A first level in {_title(class_key)} brings another way to "
                f"calculate Armor Class beside {_name(min(other))}; only one "
                "applies at a time, a choice this sheet cannot record yet."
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


def _title(class_key: str) -> str:
    return _name(class_key).title()


def _facts[F](index: AuthorityIndex, record_key: str, kind: type[F]) -> list[F]:
    record = index.record(record_key)
    return [
        f.fact
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, kind)
    ]


def _entry_refusal(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str
) -> str | None:
    """Why *state* does not qualify for a first level in *class_key*: it is
    not a class of the bound package, or the bound Multiclassing
    prerequisite is unstated or unmet."""
    if index.kind(class_key) is not RecordKind.CLASS:
        return "That is not a class in this story's Rules Package."
    title = _title(class_key)
    rules = _facts(index, MULTICLASSING, MulticlassPrerequisiteFact)
    if len(rules) != 1:
        return (
            f"A first level in {title} needs the Multiclassing prerequisite, "
            "which this story's Rules Package does not state."
        )
    rule = rules[0]
    whose = [class_key] if rule.of_new_class else []
    if rule.of_current_classes:
        whose += [c.class_record_key for c in state.classes or ()]
    short: list[str] = []
    for key in whose:
        primary = _facts(index, key, ClassPrimaryAbilityFact)
        if len(primary) != 1:
            return (
                f"A first level in {title} needs {_title(key)}'s primary "
                "ability, which this story's Rules Package does not state."
            )
        row = primary[0]
        if not (row.any_of or row.all_of):
            return (
                f"A first level in {title} needs {_title(key)}'s primary "
                "ability, which this story's Rules Package states empty."
            )
        try:
            scores = [
                grants.ability_score(index, state, a)[0] >= rule.minimum_score
                for a in (row.any_of or row.all_of)
            ]
        except AdjudicationRefusal:
            return (
                f"A first level in {title} needs this sheet's ability scores, "
                "which cannot be read."
            )
        if not (any(scores) if row.any_of else all(scores)):
            joined = " or " if row.any_of else " and "
            names = joined.join(a.value.title() for a in row.any_of or row.all_of)
            short.append(f"{_title(key)} ({names})")
    if short:
        return (
            f"A first level in {title} needs a score of at least "
            f"{rule.minimum_score} in the primary ability of the new class and "
            f"of each current class; this character falls short for "
            f"{', '.join(short)}."
        )
    return None


def _entry_grants(index: AuthorityIndex, class_key: str) -> str | None:
    """What a first level in *class_key* grants besides its Hit Point Die
    and level 1 features (``as_a_multiclass_character``), as a refusal:
    the sheet cannot record a grant made at a gain yet."""
    entry = f"{class_key}.as_a_multiclass_character"
    proficiencies = _facts(index, entry, MulticlassProficiencyGrantFact)
    skills = _facts(index, entry, MulticlassSkillProficiencyChoiceFact)
    title = _title(class_key)
    if len(proficiencies) != 1 or len(skills) != 1:
        return (
            f"What a first level in {title} grants a multiclass character is "
            "not stated in this story's Rules Package."
        )
    grant, skill = proficiencies[0], skills[0]
    needs = [
        what
        for what, present in (
            ("saving throw proficiencies", grant.saving_throws),
            ("weapon proficiencies", grant.weapons.categories),
            ("armor training", grant.armor_training.armor),
            ("Shield training", grant.armor_training.shields),
            ("a tool proficiency choice", grant.tool_choice),
            ("tool proficiencies", grant.tool_grant),
            ("a skill proficiency choice", skill.count),
        )
        if present
    ]
    if not needs:
        return None
    return (
        f"A first level in {title} grants a multiclass character "
        f"{', '.join(needs)}, which this sheet cannot record at a level gain "
        "yet."
    )


def _held_features(index: AuthorityIndex, state: Dnd5eCharacterState) -> set[str]:
    held: set[str] = set()
    for c in state.classes or ():
        held |= {
            e.entitlement_key
            for e in index.progression(c.class_record_key)
            if e.level <= c.level
        }
        if c.subclass_record_key:
            held |= {
                k for k in index.records if k.startswith(c.subclass_record_key + ".")
            }
    return held


def gained_state(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    class_key: str,
    gain: HitPointGain,
) -> Dnd5eCharacterState:
    """*state* one level higher in *class_key* (admitted by
    :func:`gain_refusal`; a class not held is entered at level 1 with its
    bound Hit Point Die), with *gain* as that level's Hit Point evidence.
    The Hit Point maximum is left for the caller to take from
    ``sheet_legality.stated_maximum``; current Hit Points are not moved."""
    assert state.classes is not None and state.level_history is not None
    assert state.hit_point_gains is not None
    if all(c.class_record_key != class_key for c in state.classes):
        (die,) = _facts(index, class_key, HitPointDieFact)
        classes = (
            *state.classes,
            ClassLevel(class_record_key=class_key, level=1, hit_die=die.die),
        )
    else:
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
