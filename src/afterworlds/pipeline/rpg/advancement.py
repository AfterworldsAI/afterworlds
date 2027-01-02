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
spell access). The typed facts do not say which: Metamagic is prose, exactly
like Danger Sense, and Fighting Style is typed only from C26 (a level whose
style feature the binding does not type is refused,
:func:`.fighting_style.level_refusal`; one it types is offered with the gain
or left for the sheet). So admission fails closed: a class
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
(only some of its starting proficiencies, never the level 1 set: its fixed
grants are recorded with that record as their source, and one that needs a
choice is refused, as a gain takes no proficiency selection yet); and a second way to
calculate Armor Class (:data:`ALTERNATIVE_BASE_AC`), which is a choice. The
class level 1 roster must then be reviewed like any other. The Hit Points are
those for a level after 1 (:class:`MulticlassHitPointsFact`, applied by
``sheet_legality``). A further level in a class already held has no
prerequisite.

**A first Weapon Mastery** is the one known-count choice a gain takes
(:func:`mastery_choice`): at class level 1, when the bound rule's count
agrees with the progression's and every restriction it states is executed
(``grants.mastery_kind_refusal``), the player picks that many distinct kinds
from the admitted ones and the pick is recorded with the gain, under the
rule's component and schema, so play reads it as any other mastery choice.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace

from afterworlds.ingestion.mechanical.representation import (
    CharacterAdvancementRowFact,
    ClassPrimaryAbilityFact,
    HitPointDieFact,
    LanguageGrantFact,
    MulticlassPrerequisiteFact,
    ProgressionEntryFact,
    RecordKind,
    Skill,
    WeaponCategoryFact,
    WeaponMasteryChoiceFact,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    ClassLevel,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    HitPointGain,
    RecordChoice,
    SkillGrant,
    SkillSpecialization,
    SlotLevel,
    SpellSlotPool,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.pipeline.rpg import (
    feature_options,
    fighting_style,
    grants,
    mastery_legality,
    proficiency_legality,
)
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.rerolls import HIDDEN_NATURAL_1
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from afterworlds.services.dnd5e_state.validation import (
    KNOWN_COUNT_ENTITLEMENTS,
    heroic_inspiration_preference_offered,
    heroic_warrior_preference_offered,
    primal_strength_options,
    tactical_mind_preference_offered,
    uncanny_metabolism_preference_offered,
)

__all__ = [
    "ALTERNATIVE_BASE_AC",
    "LEVEL_ADVANCEMENT",
    "REVIEWED_LEVELS",
    "REVIEWED_SUBCLASSES",
    "SPECIES_LEVEL_GRANTS",
    "LINEAGE_SPELLS",
    "species_grants",
    "LevelChoices",
    "LevelPicks",
    "SUBCLASS_KEY",
    "SUBCLASS_PICK",
    "SUBCLASS_PREFERENCE",
    "SUBCLASS_PREFIXES",
    "UNRECORDED_ACQUISITIONS",
    "MasteryChoice",
    "SubclassChoice",
    "SubclassFinding",
    "SubclassOption",
    "eligibility_failures",
    "eligibility_revision_failures",
    "entry_failures",
    "gain_refusal",
    "gained",
    "gained_state",
    "level_choices",
    "mastery_choice",
    "mastery_refusal",
    "picks_refusal",
    "reached_level",
    "strength_refusal",
    "subclass_choices",
    "subclass_chosen",
    "subclass_failures",
    "subclass_findings",
    "subclass_removed",
    "subclasses",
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
#: in play by the attack and Armor Class guards). Barbarian 1, likewise only
#: as a new class: Rage (its uses a counter; activation is not executed),
#: Unarmored Defense (as Monk's) and Weapon Mastery, two Simple or Martial
#: Melee kinds chosen with the gain (:func:`mastery_choice`). Not admitted,
#: with the reason: every other level 1 (Fighter's as a new class is not
#: reviewed, though its Fighting Style is typed from C26; Rogue's Weapon
#: Mastery, whose proficiency restriction is not executed, Expertise,
#: Thieves' Cant, Divine or Primal Order, spells, Eldritch Invocations);
#: every level above 5 (not reviewed); full casters (cantrips, prepared
#: spells, slots).
#:
#: CRD Issue 15d M2 (P0-02, #231; OD-2 of 27 December 2026) admits the
#: other levels 2-5 of the six martial classes, each feature reviewed to
#: execute or refuse by name in play. The subclass is picked with the gain
#: (:data:`REVIEWED_SUBCLASSES`). A further Weapon Mastery kind and Deft
#: Explorer's Expertise, which the sheet's revision gate requires, are made
#: with the gain (the offer's ``gain_choices``, ``rpg_sheet._gain_choices``);
#: an Ability Score Improvement is asked on the sheet afterwards (an unmade
#: feat blocks the next level, ``rpg_sheet._blocking``). Fast and Unarmored
#: Movement are applied when the character moves
#: (``spatial_turn.granted_speeds``); Slow Fall by the fall; Extra Attack,
#: Deflect Attacks and Tactical Mind are guarded; Focus, Uncanny
#: Metabolism, Stunning Strike, Steady Aim, Channel Divinity and Second
#: Wind have no operation yet, so nothing spends their counters. Paladin
#: and Ranger casting is M3: prepared spells stay unchosen, Paladin's Smite,
#: Faithful Steed and Favored Enemy are spells whose casting refuses, and a
#: single-class slot table is recorded with the gain (:func:`gained`).
REVIEWED_LEVELS: Mapping[tuple[str, int], frozenset[str]] = {
    ("classes.monk", 1): frozenset(
        {"classes.monk.martial_arts", "classes.monk.unarmored_defense"}
    ),
    ("classes.barbarian", 1): frozenset(
        {
            "classes.barbarian.rage",
            "classes.barbarian.unarmored_defense",
            "classes.barbarian.weapon_mastery",
            "rages",
            "weapon_mastery",
        }
    ),
    ("classes.barbarian", 2): frozenset(
        {
            "classes.barbarian.danger_sense",
            "classes.barbarian.reckless_attack",
            "rages",
            "weapon_mastery",
        }
    ),
    # A third Rage (a counter), a subclass and Primal Knowledge's skill, both
    # chosen with the gain (:func:`level_choices`). Primal Knowledge's Rage
    # clause (Strength for some checks while raging) is read in play from the
    # class level; the check guard refuses it, as it refuses Rage.
    ("classes.barbarian", 3): frozenset(
        {
            "classes.barbarian.barbarian_subclass",
            "classes.barbarian.primal_knowledge",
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
    # CRD Issue 15d M2, P0-02 (see above).
    ("classes.barbarian", 4): frozenset(
        {"classes.barbarian.ability_score_improvement", "rages", "weapon_mastery"}
    ),
    ("classes.barbarian", 5): frozenset(
        {
            "classes.barbarian.extra_attack",
            "classes.barbarian.fast_movement",
            "rages",
            "weapon_mastery",
        }
    ),
    ("classes.fighter", 3): frozenset(
        {"classes.fighter.fighter_subclass", "second_wind", "weapon_mastery"}
    ),
    ("classes.fighter", 4): frozenset(
        {"classes.fighter.ability_score_improvement", "second_wind", "weapon_mastery"}
    ),
    ("classes.monk", 2): frozenset(
        {
            "classes.monk.monks_focus",
            "classes.monk.unarmored_movement",
            "classes.monk.uncanny_metabolism",
            "focus_points",
        }
    ),
    ("classes.monk", 3): frozenset(
        {"classes.monk.deflect_attacks", "classes.monk.monk_subclass", "focus_points"}
    ),
    ("classes.monk", 4): frozenset(
        {
            "classes.monk.ability_score_improvement",
            "classes.monk.slow_fall",
            "focus_points",
        }
    ),
    ("classes.monk", 5): frozenset(
        {"classes.monk.extra_attack", "classes.monk.stunning_strike", "focus_points"}
    ),
    ("classes.paladin", 2): frozenset(
        {
            "classes.paladin.fighting_style",
            "classes.paladin.paladins_smite",
            "prepared_spells",
        }
    ),
    ("classes.paladin", 3): frozenset(
        {
            "channel_divinity",
            "classes.paladin.channel_divinity",
            "classes.paladin.paladin_subclass",
            "prepared_spells",
        }
    ),
    ("classes.paladin", 4): frozenset(
        {
            "channel_divinity",
            "classes.paladin.ability_score_improvement",
            "prepared_spells",
        }
    ),
    ("classes.paladin", 5): frozenset(
        {
            "channel_divinity",
            "classes.paladin.extra_attack",
            "classes.paladin.faithful_steed",
            "prepared_spells",
        }
    ),
    ("classes.ranger", 2): frozenset(
        {
            "classes.ranger.deft_explorer",
            "classes.ranger.fighting_style",
            "favored_enemy",
            "prepared_spells",
        }
    ),
    ("classes.ranger", 3): frozenset(
        {"classes.ranger.ranger_subclass", "favored_enemy", "prepared_spells"}
    ),
    ("classes.ranger", 4): frozenset(
        {
            "classes.ranger.ability_score_improvement",
            "favored_enemy",
            "prepared_spells",
        }
    ),
    ("classes.ranger", 5): frozenset(
        {"classes.ranger.extra_attack", "favored_enemy", "prepared_spells"}
    ),
    ("classes.rogue", 3): frozenset(
        {"classes.rogue.rogue_subclass", "classes.rogue.steady_aim"}
    ),
    ("classes.rogue", 4): frozenset({"classes.rogue.ability_score_improvement"}),
}

#: Entitlements a gained level may grow that this path leaves unchosen: a
#: Paladin's or Ranger's prepared spells (casting is M3, OD-2; play refuses
#: what they could reach, as an unchosen subclass is held only where it
#: applies, ``checks.refuse_unchosen_subclass``).
DEFERRED_KNOWN_COUNTS = frozenset({"prepared_spells"})

#: The subclass entitlement each admitted level brings, with every subclass
#: the player may choose there and the subclass features it gives at that
#: class level, reviewed against ``classes.md`` (December 2026). The bound
#: package must state exactly those features (their typed gain levels) for a
#: subclass to be offered. Path of the Berserker's Frenzy adds damage only
#: when Reckless Attack is used while Rage is active; no operation activates
#: either, so it never applies yet.
REVIEWED_SUBCLASSES: Mapping[
    tuple[str, int], tuple[str, Mapping[str, frozenset[str]]]
] = {
    ("classes.barbarian", 3): (
        "classes.barbarian.barbarian_subclass",
        {
            "classes.barbarian.path_of_the_berserker": frozenset(
                {"classes.barbarian.path_of_the_berserker.frenzy"}
            )
        },
    ),
    # CRD Issue 15d M2, P0-02. Improved Critical and Hunter's Prey are guarded
    # on every attack; Remarkable Athlete executes; Open Hand Technique rides
    # Flurry of Blows and Sacred Weapon is a Channel Divinity, neither with an
    # operation; Oath of Devotion spells, Hunter's Lore and Hunter's Prey's
    # option are named unrecorded (:data:`UNRECORDED_ACQUISITIONS`).
    ("classes.fighter", 3): (
        "classes.fighter.fighter_subclass",
        {
            "classes.fighter.champion": frozenset(
                {
                    "classes.fighter.champion.improved_critical",
                    "classes.fighter.champion.remarkable_athlete",
                }
            )
        },
    ),
    ("classes.monk", 3): (
        "classes.monk.monk_subclass",
        {
            "classes.monk.warrior_of_the_open_hand": frozenset(
                {"classes.monk.warrior_of_the_open_hand.open_hand_technique"}
            )
        },
    ),
    ("classes.paladin", 3): (
        "classes.paladin.paladin_subclass",
        {
            "classes.paladin.oath_of_devotion": frozenset(
                {
                    "classes.paladin.oath_of_devotion.oath_of_devotion_spells",
                    "classes.paladin.oath_of_devotion.sacred_weapon",
                }
            )
        },
    ),
    ("classes.ranger", 3): (
        "classes.ranger.ranger_subclass",
        {
            "classes.ranger.hunter": frozenset(
                {
                    "classes.ranger.hunter.hunters_lore",
                    "classes.ranger.hunter.hunters_prey",
                }
            )
        },
    ),
    ("classes.rogue", 3): (
        "classes.rogue.rogue_subclass",
        {
            "classes.rogue.thief": frozenset(
                {
                    "classes.rogue.thief.fast_hands",
                    "classes.rogue.thief.second_story_work",
                }
            )
        },
    ),
}

#: Subclass features reviewed but not yet executed or guarded in play, so a
#: subclass bringing one is not offered (CRD Issue 15d M2): its gain would
#: give a silently wrong result. Second-Story Work's Jumper ("determine your
#: jump distance using your Dexterity") is prose in C27, and movement prices
#: every jump from Strength; it waits for a typed fact and its movement
#: consumer (C28).
HELD_SUBCLASS_FEATURES: Mapping[str, str] = {
    "classes.rogue.thief.second_story_work": (
        "Second-Story Work's Jumper (jump distance from Dexterity), which "
        "movement does not apply yet"
    ),
}


def _jumper_typed(index: AuthorityIndex) -> bool:
    from afterworlds.pipeline.rpg.spatial_turn import jumper_typed

    return jumper_typed(index)


#: A hold lifts only on a binding its consumer executes (#231 M2): the same
#: qualified gate play reads, so a gained feature is never priced silently.
HOLD_LIFTED_BY: Mapping[str, Callable[[AuthorityIndex], bool]] = {
    "classes.rogue.thief.second_story_work": _jumper_typed,
}

#: What each species grants when the *character* level (every class
#: together) reaches a level, reviewed against
#: ``docs/sources/community/dnd-5e-srd-markdown/character-origins.md``
#: (December 2026). The bound package states these traits only in prose.
#: Elven Lineage and Fiendish Legacy teach a spell at 3 and 5, always
#: prepared and castable once per Long Rest without a slot; Draconic Flight
#: and Large Form are once-per-Long-Rest uses from 5. Each is fixed by the
#: recorded species (and lineage or legacy choice) and the character level,
#: so the gain takes no choice: it is admitted and named in what the gain
#: records (:func:`gained`), and its use is refused by name until spellcasting
#: (M3) or its operation exists (CRD Issue 15d M2, P0-02; contract-notes
#: section 3). Dwarven Toughness is applied per level by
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
#: The exact spell each recorded lineage or legacy choice teaches at
#: character levels 3 and 5 (``character-origins.md``:208-225 Elven
#: Lineages, :353-370 Fiendish Legacies), reviewed December 2026. Prose in
#: the bound package, so code-owned; :func:`species_grants` reads it.
LINEAGE_SPELLS: Mapping[tuple[str, str], Mapping[str, Mapping[int, str]]] = {
    ("character_origins.elf", "elven_lineage"): {
        "drow": {3: "Faerie Fire", 5: "Darkness"},
        "high_elf": {3: "Detect Magic", 5: "Misty Step"},
        "wood_elf": {3: "Longstrider", 5: "Pass without Trace"},
    },
    ("character_origins.tiefling", "fiendish_legacy"): {
        "abyssal": {3: "Ray of Sickness", 5: "Hold Person"},
        "chthonic": {3: "False Life", 5: "Ray of Enfeeblement"},
        "infernal": {3: "Hellish Rebuke", 5: "Darkness"},
    },
}


def species_grants(
    state: Dnd5eCharacterState, index: AuthorityIndex | None = None
) -> tuple[tuple[int, str, str | None], ...]:
    """Every species grant the recorded species, its lineage or legacy
    choice and the character level have reached, as (character level, the
    grant, why using it is held, ``None`` when it is usable under *index*:
    :func:`.species_traits.held`), recovered from the stored sheet alone."""
    from afterworlds.pipeline.rpg import species_traits

    if state.species is None:
        return ()
    species = state.species.record_key
    picked = {
        s.vocabulary: s.value
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, VocabularyChoice)
    }
    out = []
    for level, grant in sorted(SPECIES_LEVEL_GRANTS.get(species, {}).items()):
        if level > len(state.level_history or ()):
            continue
        trait = (species, grant.lower().replace(" ", "_"))
        hold: str | None = (
            "the rules release is not read here"
            if index is None
            else species_traits.held(index, trait)
        )
        spell = None
        for (record, vocabulary), table in LINEAGE_SPELLS.items():
            if record == species:
                hold = "it is a spell, and spellcasting is not supported yet (M3)"
                spell = table.get(picked.get(vocabulary, ""), {}).get(level)
        out.append((level, f"{spell} ({grant})" if spell else grant, hold))
    return tuple(out)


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
    style = fighting_style.level_refusal(index, class_key, level)
    if style is not None:
        return style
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
    if grown == ["weapon_mastery"] and level == 1:
        # A first Weapon Mastery is chosen with the gain (``mastery_choice``).
        found = _mastery(index, class_key)
        if isinstance(found, str):
            return found
        grown = []
    # A further mastery kind of a class held is chosen on the sheet
    # afterwards (``mastery_legality.choices``: fewer is still to choose).
    grown = [
        k
        for k in grown
        if k not in DEFERRED_KNOWN_COUNTS
        and not (k == "weapon_mastery" and class_key in held)
    ]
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
    if index.slot_progression(class_key) and set(held) - {class_key}:
        # Only a single class's slots are its table's (``validation._slot_totals``).
        return (
            f"Level {level} in this class changes a multiclass character's spell "
            "slots, which this sheet cannot record yet."
        )
    chosen = _level_choices(index, state, class_key, level)
    return chosen if isinstance(chosen, str) else None


def _name(key: str) -> str:
    return key.rsplit(".", 1)[-1].replace("_", " ")


def _title(class_key: str) -> str:
    return _name(class_key).title()


def _printed(key: str) -> str:
    """``...path_of_the_berserker`` -> ``Path of the Berserker``."""
    return proficiency_legality._title(key.rsplit(".", 1)[-1])


def _facts[F](index: AuthorityIndex, record_key: str, kind: type[F]) -> list[F]:
    record = index.record(record_key)
    return [
        f.fact
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, kind)
    ]


def _entry_refusal(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    class_key: str,
    current: tuple[str, ...] | None = None,
) -> str | None:
    """Why *state* does not qualify for a first level in *class_key*: it is
    not a class of the bound package, or the bound Multiclassing
    prerequisite is unstated or unmet. *current* names the classes held at
    entry when they are not *state*'s (a stored sheet's earlier classes);
    scores are always read from the whole of *state*."""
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
        whose += (
            list(current)
            if current is not None
            else [c.class_record_key for c in state.classes or ()]
        )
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
            f"of each current class; this character {_FALLS_SHORT} "
            f"{', '.join(short)}."
        )
    return None


_FALLS_SHORT = "falls short for"


# Shared with play's subclass guard (:func:`.grants.unchosen_subclass_features`).
_gain_level = grants.gain_level
subclasses = grants.subclasses


def _subclass_level(index: AuthorityIndex, class_key: str) -> int | None:
    """The class level at which *class_key*'s progression gives its subclass
    (``<class>.<class>_subclass``, level 3 for all twelve SRD classes,
    ``classes.md`` "Level 3: ... Subclass"), or ``None`` when unstated."""
    entitlement = f"{class_key}.{class_key.rsplit('.', 1)[-1]}_subclass"
    levels = [
        e.level
        for e in index.progression(class_key)
        if e.entitlement_key == entitlement
    ]
    return levels[0] if len(levels) == 1 else None


#: The prefix of a subclass finding's key on the player's repair surface.
SUBCLASS_KEY = "subclass:"


@dataclass(frozen=True)
class SubclassFinding:
    """A recorded subclass the player may remove: premature (the class level
    has not reached it) or foreign (not a subclass of its class under this
    binding, as after an override removed or moved it)."""

    class_key: str
    subclass_key: str
    problem: str
    evidence: str

    @property
    def key(self) -> str:
        return f"{SUBCLASS_KEY}{self.class_key}"

    @property
    def label(self) -> str:
        return f"{_printed(self.subclass_key)} subclass of {_title(self.class_key)}"


def _subclass_faults(
    index: AuthorityIndex, state: Dnd5eCharacterState, missing: bool = False
) -> list[tuple[StateFailure, SubclassFinding | None]]:
    out: list[tuple[StateFailure, SubclassFinding | None]] = []
    for c in state.classes or ():
        key, sub = c.class_record_key, c.subclass_record_key
        path = f"classes[{key}].subclass_record_key"
        title = _title(key)
        at = _subclass_level(index, key)
        if sub is not None and sub not in subclasses(index, key):
            detail = f"{sub} is not a {title} subclass under this Rules Package"
            out.append(
                (
                    StateFailure(FailureCode.INCONSISTENT, path, detail),
                    SubclassFinding(
                        key,
                        sub,
                        detail,
                        f"a {title} subclass this Rules Package states",
                    ),
                )
            )
        elif at is None:
            if sub is not None:
                out.append(
                    (
                        StateFailure(
                            FailureCode.MISSING_AUTHORITY,
                            path,
                            f"this Rules Package states no level at which {title} "
                            "gains its subclass, so the recorded subclass cannot "
                            "be judged",
                        ),
                        None,
                    )
                )
        elif sub is not None and c.level < at:
            detail = (
                f"{title} gains its subclass at level {at}; this character is "
                f"{title} {c.level}"
            )
            out.append(
                (
                    StateFailure(FailureCode.INCONSISTENT, path, detail),
                    SubclassFinding(
                        key, sub, detail, f"{title} level {at}; choose it again then"
                    ),
                )
            )
        elif missing and sub is None and c.level >= at:
            stated = bool(subclasses(index, key))
            out.append(
                (
                    StateFailure(
                        (
                            FailureCode.MISSING_STATE
                            if stated
                            else FailureCode.MISSING_AUTHORITY
                        ),
                        path,
                        (
                            f"{title} {c.level} has gained its subclass (at level "
                            f"{at}); record the subclass chosen"
                            if stated
                            else f"{title} {c.level} has gained its subclass (at "
                            f"level {at}), and this Rules Package states no {title} "
                            "subclass to choose"
                        ),
                    ),
                    None,
                )
            )
    return out


def subclass_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState, *, missing: bool = False
) -> tuple[StateFailure, ...]:
    """CRD Issue 15d AC2: each recorded subclass is one of its class's and
    gained (the class level reaches the progression's subclass entry); with
    *missing*, also that a class past that level records one (setup, a
    revision, and an established sheet's review, which offers the pick:
    :func:`subclass_choices`). The effective entry decides; a binding that
    states none leaves a recorded subclass unjudgeable."""
    return tuple(f for f, _ in _subclass_faults(index, state, missing))


def subclass_findings(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[SubclassFinding, ...]:
    """The premature or foreign subclasses the player may remove. A missing
    one is a choice still to make (:func:`subclass_choices`), not offered
    here."""
    return tuple(f for _, f in _subclass_faults(index, state) if f is not None)


def subclass_removed(
    index: AuthorityIndex, state: Dnd5eCharacterState, remove: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* with the subclasses the player named (keys of
    :func:`subclass_findings`) cleared, and what changed. A Heroic Warrior
    preference the removal leaves unoffered is cleared with it, since the
    validator would refuse the write; one another source still offers
    (Resourceful's reroll) is kept. Every other choice and grant is kept as
    recorded (one a removed subclass alone gave is then named by its own
    review)."""
    from afterworlds.pipeline.rpg.champion import HEROIC_WARRIOR

    if not remove:
        return state, ()
    if len(set(remove)) != len(remove):
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT, "classes", "a subclass is named twice"
                ),
            )
        )
    offered = {f.key: f for f in subclass_findings(index, state)}
    unknown = [k for k in remove if k not in offered]
    if unknown:
        raise InvalidStateError(
            (
                StateFailure(
                    FailureCode.INCONSISTENT,
                    "classes",
                    "a subclass named for removal is not one the player may remove",
                ),
            )
        )
    named = {offered[k].class_key: offered[k] for k in remove}
    classes = tuple(
        (
            c.model_copy(update={"subclass_record_key": None})
            if c.class_record_key in named
            else c
        )
        for c in state.classes or ()
    )
    after = state.model_copy(update={"classes": classes})
    lines = [f"{f.label} removed: {f.problem}" for f in named.values()]
    if any(HEROIC_WARRIOR.startswith(f.subclass_key + ".") for f in named.values()):
        for field, still_offered, what in (
            (
                "heroic_warrior_hidden_turn",
                heroic_warrior_preference_offered,
                "Heroic Warrior's hidden-turn preference",
            ),
            (
                "heroic_inspiration_hidden_reroll",
                heroic_inspiration_preference_offered,
                "Heroic Inspiration's hidden-roll preference",
            ),
        ):
            if getattr(after, field) is not None and not still_offered(index, after):
                after = after.model_copy(update={field: None})
                lines.append(f"{what} cleared: it came with the removed subclass")
    return after, tuple(lines)


#: Repair ``choose`` keys for a subclass a class has gained but the sheet
#: does not record, and for a standing preference its features bring.
SUBCLASS_PICK = "subclass_pick:"
SUBCLASS_PREFERENCE = "subclass_preference:"
SUBCLASS_PREFIXES = (SUBCLASS_PICK, SUBCLASS_PREFERENCE)

#: What a subclass feature has the character choose or learn when gained
#: that a sheet does not record yet, reviewed against ``classes.md``
#: (December 2026). Picking the subclass records the subclass alone; each
#: of these is named in the preview, never recorded or executed. A feature
#: not listed is read in play from the class level and the subclass, or its
#: record is put right by the repair that follows the pick (Thief's Climb
#: Speed, Draconic Resilience's Hit Points). Choices typed as grants
#: (College of Lore's skills) are offered by the sheet afterwards.
UNRECORDED_ACQUISITIONS: Mapping[str, str] = {
    "classes.bard.college_of_lore.magical_discoveries": "two spells you learn",
    "classes.cleric.life_domain.life_domain_spells": "always-prepared spells",
    "classes.druid.circle_of_the_land.circle_of_the_land_spells": (
        "the spells of the land you choose at each Long Rest"
    ),
    "classes.fighter.champion.additional_fighting_style": (
        "a Fighting Style feat of your choice (asked for on the sheet "
        "afterwards where the Rules Package types it)"
    ),
    "classes.paladin.oath_of_devotion.oath_of_devotion_spells": (
        "always-prepared spells"
    ),
    "classes.ranger.hunter.hunters_prey": "a feature option of your choice",
    # A class feature, named with its gain (CRD Issue 15d M2) where its
    # languages are prose (C27); from C28 they are a ``LanguageGrantFact``,
    # chosen with the gain like any grant choice (:func:`_acquisitions`).
    "classes.ranger.deft_explorer": "two languages of your choice",
    "classes.sorcerer.draconic_sorcery.draconic_spells": "always-prepared spells",
    "classes.sorcerer.draconic_sorcery.elemental_affinity": (
        "a damage type of your choice and its Resistance"
    ),
    "classes.warlock.fiend_patron.fiend_spells": "always-prepared spells",
    "classes.wizard.evoker.evocation_savant": "spells added to your spellbook",
}


def _acquisitions(index: AuthorityIndex) -> dict[str, str]:
    """:data:`UNRECORDED_ACQUISITIONS` under *index*: less each feature whose
    languages the binding types (``LanguageGrantFact``), which the sheet
    records as a grant choice made with the gain."""

    def typed(feature: str) -> bool:
        record = index.record(feature)
        return any(
            isinstance(f.fact, LanguageGrantFact)
            for c in (record.components if record is not None else ())
            for f in c.facts
        )

    return {f: w for f, w in UNRECORDED_ACQUISITIONS.items() if not typed(f)}


#: Standing preferences a subclass feature is gained with (#231 Owner
#: guidance: set at acquisition): the field, its one value, whether *state*
#: offers it, and what setting it means.
_SUBCLASS_PREFERENCES = (
    (
        "heroic_warrior_hidden_turn",
        "decline",
        heroic_warrior_preference_offered,
        "Begin hidden turns without taking Heroic Warrior's Heroic Inspiration",
    ),
    (
        "heroic_inspiration_hidden_reroll",
        HIDDEN_NATURAL_1,
        heroic_inspiration_preference_offered,
        "Spend Heroic Inspiration to reroll a hidden D20 Test's natural 1",
    ),
)


def preference_label(field: str) -> str:
    """What setting a subclass preference means, for the player."""
    return next(said for f, _, _, said in _SUBCLASS_PREFERENCES if f == field)


@dataclass(frozen=True)
class SubclassOption:
    """One subclass the player may record for a class that has gained it:
    what its gained features leave unrecorded, and the standing preferences
    recording it newly offers."""

    class_key: str
    subclass_key: str
    unrecorded: tuple[str, ...]
    preferences: tuple[str, ...]
    #: Typed proficiency choices the subclass opens (College of Lore's
    #: skills), made with the pick by their grant keys: the revision gate
    #: refuses the pick without them.
    choices: tuple[proficiency_legality.OpenChoice, ...] = ()
    #: Standing feature options the subclass's gained features open (Hunter's
    #: Prey), chosen with the pick by ``feature_options`` key (#231 M2).
    feature_options: tuple[mastery_legality.Choice, ...] = ()

    @property
    def key(self) -> str:
        return f"{SUBCLASS_PICK}{self.class_key}:{self.subclass_key}"

    @property
    def label(self) -> str:
        return _printed(self.subclass_key)

    @property
    def class_label(self) -> str:
        return _title(self.class_key)

    def preference_key(self, field: str) -> str:
        return f"{SUBCLASS_PREFERENCE}{self.subclass_key}:{field}"


@dataclass(frozen=True)
class SubclassChoice:
    """A class past its subclass level recording none."""

    class_key: str
    options: tuple[SubclassOption, ...]

    @property
    def label(self) -> str:
        return _title(self.class_key)


def _with_subclass(
    state: Dnd5eCharacterState, class_key: str, subclass_key: str
) -> Dnd5eCharacterState:
    return state.model_copy(
        update={
            "classes": tuple(
                (
                    c.model_copy(update={"subclass_record_key": subclass_key})
                    if c.class_record_key == class_key
                    else c
                )
                for c in state.classes or ()
            )
        }
    )


def subclass_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[SubclassChoice, ...]:
    """The subclass each class past its subclass level and recording none
    may record: every subclass the binding states under the class
    (:func:`subclasses`). Nothing is chosen for the player."""
    out: list[SubclassChoice] = []
    opened: set[GrantSource] | None = None
    for c in state.classes or ():
        at = _subclass_level(index, c.class_record_key)
        if c.subclass_record_key is not None or at is None or c.level < at:
            continue
        if opened is None:
            opened = {o.source for o in proficiency_legality.open_choices(index, state)}
        options = []
        for sub in subclasses(index, c.class_record_key):
            picked = _with_subclass(state, c.class_record_key, sub)
            unrecorded = tuple(
                f"{_printed(feature)} ({_title(c.class_record_key)} {level}): "
                f"{what} is not recorded"
                for feature, what in _acquisitions(index).items()
                if feature in index.members.get(sub, ())
                and (level := _gain_level(index, feature)) is not None
                and level <= c.level
                and feature_options.unrecorded(index, feature)
            )
            preferences = tuple(
                field
                for field, _, offered, _ in _SUBCLASS_PREFERENCES
                if not offered(index, state) and offered(index, picked)
            )
            choices = tuple(
                o
                for o in proficiency_legality.open_choices(index, picked)
                if o.source not in opened
            )
            options.append(
                SubclassOption(
                    c.class_record_key,
                    sub,
                    unrecorded,
                    preferences,
                    choices,
                    feature_options.choices(index, picked),
                )
            )
        if options:
            out.append(SubclassChoice(c.class_record_key, tuple(options)))
    return tuple(out)


def _refused(detail: str) -> InvalidStateError:
    return InvalidStateError(
        (StateFailure(FailureCode.INCONSISTENT, "classes", detail),)
    )


def subclass_chosen(
    index: AuthorityIndex, state: Dnd5eCharacterState, keys: tuple[str, ...]
) -> tuple[Dnd5eCharacterState, tuple[str, ...], tuple[str, ...]]:
    """*state* with the player's subclass picks and the preferences offered
    with them (keys of :func:`subclass_choices`) recorded, what changed, and
    what the picked subclasses' features leave unrecorded. A key not offered,
    named twice, two subclasses for one class, or a preference without its
    subclass is refused and nothing is done. An unset preference keeps its
    default (Heroic Warrior's Heroic Inspiration taken; a natural 1 kept)."""
    if not keys:
        return state, (), ()
    if len(set(keys)) != len(keys):
        raise _refused("a subclass choice is named twice")
    options = {o.key: o for c in subclass_choices(index, state) for o in c.options}
    picks = [options.get(k) for k in keys if k.startswith(SUBCLASS_PICK)]
    if None in picks:
        raise _refused("a subclass named is not one the sheet offers")
    chosen = [o for o in picks if o is not None]
    if len({o.class_key for o in chosen}) != len(chosen):
        raise _refused("one subclass is chosen for each class")
    preferences = {
        o.preference_key(field): (o, field) for o in chosen for field in o.preferences
    }
    named = [k for k in keys if k.startswith(SUBCLASS_PREFERENCE)]
    if any(k not in preferences for k in named):
        raise _refused("a preference named is not one the subclass chosen offers")
    told: list[str] = []
    for o in chosen:
        state = _with_subclass(state, o.class_key, o.subclass_key)
        told.append(f"{_title(o.class_key)} subclass {o.label} chosen")
    meaning = {field: (value, said) for field, value, _, said in _SUBCLASS_PREFERENCES}
    for key in named:
        field = preferences[key][1]
        value, said = meaning[field]
        state = state.model_copy(update={field: value})
        told.append(said)
    return state, tuple(told), tuple(u for o in chosen for u in o.unrecorded)


def entry_failures(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    entered: frozenset[str] | None = None,
) -> tuple[StateFailure, ...]:
    """The Multiclassing prerequisite for each class entered after the first
    (``level_history`` order), as :func:`gain_refusal` judges an entry, or
    only those in *entered* (a revision's new classes). For new characters and
    new entries only: an established sheet's historical entry is never judged
    again on today's scores. A binding that types no prerequisite (before
    C15) is not judged."""
    out: list[StateFailure] = []
    if len(_facts(index, MULTICLASSING, MulticlassPrerequisiteFact)) != 1:
        return ()
    # Scores come from the whole sheet: an increase a later class gave is
    # validated against the classes that grant it.
    order = list(dict.fromkeys(state.level_history or ()))
    for n, key in enumerate(order[1:], start=1):
        if entered is not None and key not in entered:
            continue
        refusal = _entry_refusal(index, state, key, tuple(order[:n]))
        if refusal is not None:
            out.append(
                StateFailure(
                    # shortcut: the code is read from the refusal's wording;
                    # give _entry_refusal a typed outcome if its text changes.
                    (
                        FailureCode.INCONSISTENT
                        if _FALLS_SHORT in refusal
                        else FailureCode.MISSING_AUTHORITY
                    ),
                    f"classes[{key}]",
                    refusal,
                )
            )
    return tuple(out)


def eligibility_failures(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """A new character's subclass and class entries (setup). The GM
    proposes the whole sheet, subclass included, so a missing one is named."""
    return subclass_failures(index, state, missing=True) + entry_failures(index, state)


def eligibility_revision_failures(
    index: AuthorityIndex, stored: Dnd5eCharacterState, proposed: Dnd5eCharacterState
) -> tuple[StateFailure, ...]:
    """What replacing *stored* with *proposed* newly makes ineligible: a
    subclass fault at a path the stored sheet did not have (so a legal
    subclass is never dropped), and the prerequisite of a class *proposed*
    enters. A sheet stored before these checks is not refused for what it
    already was."""
    before = {f.path for f in subclass_failures(index, stored, missing=True)}
    held = {c.class_record_key for c in stored.classes or ()}
    entered = frozenset(
        c.class_record_key
        for c in proposed.classes or ()
        if c.class_record_key not in held
    )
    return tuple(
        f
        for f in subclass_failures(index, proposed, missing=True)
        if f.path not in before
    ) + (entry_failures(index, proposed, entered) if entered else ())


def _entry_grants(index: AuthorityIndex, class_key: str) -> str | None:
    """Why what a first level in *class_key* grants besides its Hit Point
    Die and level 1 features (``as_a_multiclass_character``) cannot be
    recorded here: it is unstated, or it includes a choice (a level gain
    takes no selection yet). Its fixed grants are recorded by
    :func:`gained_state`."""
    title = _title(class_key)
    stated = proficiency_legality.entry_grants(index, class_key)
    if stated is None:
        return (
            f"What a first level in {title} grants a multiclass character is "
            "not stated in this story's Rules Package."
        )
    _, choices = stated
    if not choices:
        return None
    return (
        f"A first level in {title} grants a multiclass character "
        f"{' and '.join(choices)}, which a level gain cannot take yet."
    )


@dataclass(frozen=True)
class MasteryChoice:
    """The Weapon Mastery kinds a first level in a class has the player
    choose, recorded under :attr:`source` with :attr:`schema_id`."""

    source: GrantSource
    schema_id: str
    count: int
    #: Every weapon kind (record key) the bound rule admits.
    kinds: tuple[str, ...]


def _mastery(index: AuthorityIndex, class_key: str) -> MasteryChoice | str | None:
    """The Weapon Mastery choice class level 1 of *class_key* takes, why it
    cannot be taken here, or ``None`` when that level takes none."""
    quantity = next(
        (
            e.quantity or 0
            for e in index.progression(class_key)
            if e.level == 1 and e.entitlement_key == "weapon_mastery"
        ),
        0,
    )
    if not quantity:
        return None
    title = _title(class_key)
    keys = {e.entitlement_key for e in index.progression(class_key) if e.level == 1}
    found = [
        (key, c, f.fact)
        for key in sorted(keys)
        for record in (index.record(key),)
        for c in (record.components if record is not None else ())
        for f in c.facts
        if isinstance(f.fact, WeaponMasteryChoiceFact)
    ]
    if len(found) != 1:
        return (
            f"{title}'s Weapon Mastery is not stated once in this story's Rules "
            "Package, so its choice cannot be offered."
        )
    key, component, rule = found[0]
    count = max(
        (c.count for c in rule.count_by_level if c.level <= 1),
        default=rule.kinds_of_weapons,
    )
    if count != quantity:
        return (
            f"{title}'s Weapon Mastery states {count} kinds of weapon where its "
            f"table states {quantity}, so its choice cannot be offered."
        )
    kinds = []
    for weapon, record in sorted(index.records.items()):
        if not any(
            isinstance(f.fact, WeaponCategoryFact)
            for c in record.components
            for f in c.facts
        ):
            continue
        refusal = grants.mastery_kind_refusal(index, rule, weapon)
        if refusal is None:
            kinds.append(weapon)
        elif refusal.kind is RefusalKind.MISSING_AUTHORITY:
            return (
                f"{title}'s Weapon Mastery limits its kinds of weapon in a way "
                f"this sheet cannot check yet ({refusal.detail})."
            )
    if len(kinds) < count:
        return (
            f"{title}'s Weapon Mastery admits fewer kinds of weapon than it "
            "grants in this story's Rules Package."
        )
    return MasteryChoice(
        source=GrantSource(record_key=key, component_key=component.semantic_key),
        schema_id=component_schema_id(component),
        count=count,
        kinds=tuple(kinds),
    )


def mastery_choice(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str
) -> MasteryChoice | None:
    """The Weapon Mastery choice the next level in *class_key* takes, when
    :func:`gain_refusal` admits that level; ``None`` when it takes none."""
    if any(c.class_record_key == class_key for c in state.classes or ()):
        return None  # only a first level is admitted with one
    if gain_refusal(index, state, class_key) is not None:
        return None
    found = _mastery(index, class_key)
    return found if isinstance(found, MasteryChoice) else None


def mastery_refusal(choice: MasteryChoice | None, picks: tuple[str, ...]) -> str | None:
    """Why *picks* is not a selection *choice* takes, as a player-facing
    sentence; ``None`` when it is (or when neither is given)."""
    if choice is None:
        return "This level takes no Weapon Mastery choice." if picks else None
    if len(picks) != choice.count or len(set(picks)) != len(picks):
        return f"Choose {choice.count} different kinds of weapon for Weapon Mastery."
    wrong = [_name(k) for k in picks if k not in choice.kinds]
    if wrong:
        return (
            f"Weapon Mastery here cannot take {', '.join(wrong)}: choose from the "
            "kinds of weapon offered."
        )
    return None


@dataclass(frozen=True)
class LevelChoices:
    """What the next level in a class has the player choose besides Weapon
    Mastery: a subclass, and Primal Knowledge's skill."""

    #: The subclasses offered (record keys); empty when the level brings none.
    subclasses: tuple[str, ...] = ()
    #: The level brings Primal Knowledge's skill.
    primal_knowledge: bool = False
    #: Its skills the character is not proficient in (Owner Decision B).
    primal_options: tuple[SkillGrant, ...] = ()
    #: With none, the earlier choices' picks that may move to it (Owner ruling).
    exchanges: tuple[proficiency_legality.Exchange, ...] = ()
    #: With neither, the narrower domains of proficient skills offered (Owner
    #: ruling C); forgoing the choice is offered beside them.
    specialize: tuple[SkillSpecialization, ...] = ()
    #: The skills whose hidden checks the player may set to Strength while
    #: raging (#231 Owner ruling on hidden checks); none chosen is the usual
    #: ability for each.
    strength_options: tuple[Skill, ...] = ()
    #: The level first gains a source of Heroic Inspiration with its standing
    #: hidden-roll preference (Heroic Warrior, #231); one already offered
    #: (Resourceful) keeps its recorded choice and is not asked again.
    heroic_preference: bool = False
    #: The level gains Heroic Warrior: its standing hidden-turn preference
    #: (#231 Owner guidance), asked of every gainer, Human or not.
    warrior_preference: bool = False
    #: The level gains Uncanny Metabolism (Monk 2): its standing
    #: hidden-Initiative preference (#231 M2, as Persistent Rage's).
    metabolism_preference: bool = False
    #: The level gains Tactical Mind (Fighter 2): its standing hidden
    #: failed-check preference (absent keeps Second Wind).
    tactical_preference: bool = False
    #: Fighting Style feats the level may take (optional: unmade, the sheet
    #: asks afterwards), and the feat a Fighter level would replace (``None``:
    #: a style the level newly brings).
    fighting_style: tuple[str, ...] = ()
    fighting_style_replacing: str | None = None

    @property
    def fallback(self) -> bool:
        """Primal Knowledge has no new skill and no exchange to give."""
        return self.primal_knowledge and not self.primal_options and not self.exchanges


@dataclass(frozen=True)
class LevelPicks:
    """The player's answer to :class:`LevelChoices`, by the keys offered
    (``proficiency_legality.grant_key`` for grants)."""

    subclass: str | None = None
    #: One of ``primal_options``.
    primal_knowledge: str | None = None
    #: An exchange: the earlier choice's pick moved to Primal Knowledge, each
    #: pick of ``chain`` moved into the choice the one before it leaves, and
    #: the new skill the last one's choice takes instead.
    relinquish: str | None = None
    replacement: str | None = None
    chain: tuple[str, ...] = ()
    #: The fallback (``LevelChoices.fallback``): one offered domain (its
    #: skill's value and its text), or ``forgo``.
    specialize: str | None = None
    domain: str | None = None
    forgo: bool = False
    #: The standing hidden-check preference: skills (values) of
    #: ``strength_options`` made with Strength; the rest keep their ability.
    primal_strength: tuple[str, ...] = ()
    #: With ``heroic_preference``: spend Heroic Inspiration on a hidden D20
    #: Test's natural 1 (``HIDDEN_NATURAL_1``); ``None`` saves it.
    heroic_inspiration_hidden_reroll: str | None = None
    #: With ``warrior_preference``: decline Heroic Warrior's Heroic
    #: Inspiration as a hidden turn begins (``"decline"``); ``None`` takes it.
    heroic_warrior_hidden_turn: str | None = None
    #: With ``metabolism_preference``: use Uncanny Metabolism on a hidden
    #: Initiative (``"use"``); ``None`` saves it for later.
    uncanny_metabolism_hidden_initiative: str | None = None
    #: With ``tactical_preference``: spend Second Wind on a hidden failed
    #: ability check (``"spend"``); ``None`` keeps it.
    tactical_mind_hidden_fail: str | None = None
    #: One of ``LevelChoices.fighting_style``, or ``None``.
    fighting_style: str | None = None

    def specialization(self) -> SkillSpecialization:
        """The fallback answer as recorded; raises pydantic's
        ``ValidationError`` for a skill or domain the record refuses."""
        return SkillSpecialization.model_validate(
            {
                "source": proficiency_legality.PRIMAL_KNOWLEDGE,
                "skill": None if self.forgo else self.specialize,
                "domain": None if self.forgo else self.domain,
            }
        )


def _raised(state: Dnd5eCharacterState, class_key: str) -> Dnd5eCharacterState:
    """*state* one level higher in *class_key*, for judging what that level's
    features take: nothing else is changed."""
    return state.model_copy(
        update={
            "classes": tuple(
                (
                    c.model_copy(update={"level": c.level + 1})
                    if c.class_record_key == class_key
                    else c
                )
                for c in state.classes or ()
            ),
            "level_history": (
                None
                if state.level_history is None
                else (*state.level_history, class_key)
            ),
        }
    )


def _level_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str, level: int
) -> LevelChoices | str | None:
    """The subclass and Primal Knowledge picks class level *level* of
    *class_key* takes, why it cannot be taken here, or ``None`` when it
    takes neither. Primal Knowledge offers the skills the character lacks
    (Decision B); with none, the Owner's exchange of an earlier choice's
    pick; with neither, an offered domain or forgoing the choice (ruling C),
    unless the sheet's evidence is incomplete
    (``proficiency_legality.unplaced_refusal``)."""
    stated = {
        e.entitlement_key for e in index.progression(class_key) if e.level == level
    }
    reviewed = REVIEWED_SUBCLASSES.get((class_key, level))
    takes_primal = proficiency_legality.PRIMAL_KNOWLEDGE.record_key in stated
    if not takes_primal and (reviewed is None or reviewed[0] not in stated):
        return None
    subclasses: list[str] = []
    holds: list[str] = []
    for key, features in sorted(reviewed[1].items()) if reviewed else ():
        if held := [
            HELD_SUBCLASS_FEATURES[f]
            for f in sorted(features)
            if f in HELD_SUBCLASS_FEATURES
            and not (f in HOLD_LIFTED_BY and HOLD_LIFTED_BY[f](index))
        ]:
            holds.append(f"{_printed(key)} brings {held[0]}")
            continue
        bound = {
            k
            for k, record in index.records.items()
            if k.startswith(f"{key}.")
            and any(
                isinstance(f.fact, ProgressionEntryFact) and f.fact.level <= level
                for c in record.components
                for f in c.facts
            )
        }
        touched = any(k in index.overridden for k in (key, *features))
        if index.is_member(class_key, key) and bound == features and not touched:
            subclasses.append(key)
    if reviewed is not None and not subclasses and holds:
        return (
            f"Level {level} in this class brings a subclass: "
            f"{'; '.join(holds)}, so this sheet cannot record it yet."
        )
    if reviewed is not None and not subclasses:
        return (
            f"Level {level} in this class brings a subclass, and this story's "
            "Rules Package states none this sheet can record yet."
        )
    if not takes_primal:
        return LevelChoices(subclasses=tuple(subclasses))
    primal = proficiency_legality.PRIMAL_KNOWLEDGE
    if any(g.source == primal for g in state.skill_proficiencies or ()) or any(
        s.source == primal for s in state.skill_specializations or ()
    ):
        return (
            "This sheet already records a choice for Primal Knowledge, which it "
            "has not gained yet; repair the sheet before gaining this level."
        )
    raised = _raised(state, class_key)
    choice = next(
        (
            c
            for c in proficiency_legality.open_choices(index, raised)
            if c.source == primal
        ),
        None,
    )
    if choice is None:
        return (
            "Primal Knowledge's skill cannot be judged under this story's Rules "
            "Package, so this sheet cannot record it yet."
        )
    options = tuple(o.grant for o in choice.options if isinstance(o.grant, SkillGrant))
    exchanges = () if options else proficiency_legality.primal_exchanges(index, raised)
    fallback: tuple[SkillSpecialization, ...] = ()
    if not options and not exchanges:
        # Missing evidence is not "no path": ruling C waits for it.
        unplaced = proficiency_legality.primal_unplaced(index, raised)
        if unplaced:
            return proficiency_legality.unplaced_refusal(unplaced)
        fallback = proficiency_legality.primal_fallback(index, raised)
    return LevelChoices(
        tuple(subclasses),
        True,
        options,
        exchanges,
        fallback,
        primal_strength_options(index, raised),
    )


def level_choices(
    index: AuthorityIndex, state: Dnd5eCharacterState, class_key: str
) -> LevelChoices | None:
    """The subclass and Primal Knowledge picks the next level in *class_key*
    takes, when :func:`gain_refusal` admits that level; ``None`` when it
    takes neither."""
    if gain_refusal(index, state, class_key) is not None:
        return None
    level = next(
        (c.level + 1 for c in state.classes or () if c.class_record_key == class_key),
        1,
    )
    found = _level_choices(index, state, class_key, level)
    if isinstance(found, str):
        return None
    raised = _raised(state, class_key)
    if not heroic_inspiration_preference_offered(
        index, state
    ) and heroic_inspiration_preference_offered(index, raised):
        found = replace(found or LevelChoices(), heroic_preference=True)
    if not heroic_warrior_preference_offered(
        index, state
    ) and heroic_warrior_preference_offered(index, raised):
        found = replace(found or LevelChoices(), warrior_preference=True)
    if not uncanny_metabolism_preference_offered(
        index, state
    ) and uncanny_metabolism_preference_offered(index, raised):
        found = replace(found or LevelChoices(), metabolism_preference=True)
    if not tactical_mind_preference_offered(
        index, state
    ) and tactical_mind_preference_offered(index, raised):
        found = replace(found or LevelChoices(), tactical_preference=True)
    style = fighting_style.level_offer(index, state, class_key, level)
    if style is not None and style.options:
        found = replace(
            found or LevelChoices(),
            fighting_style=style.options,
            fighting_style_replacing=style.replacing,
        )
    return found


def picks_refusal(found: LevelChoices | None, picks: LevelPicks) -> str | None:
    """Why *picks* is not what *found* takes, as a player-facing sentence;
    ``None`` when it is."""
    key = proficiency_legality.grant_key
    exchange = picks.relinquish is not None or picks.replacement is not None
    exchange = exchange or bool(picks.chain)
    skill_picks = (picks.primal_knowledge, exchange or None)
    fallback_picks = (picks.specialize, picks.domain, picks.forgo or None)
    if picks.fighting_style is not None and picks.fighting_style not in (
        found.fighting_style if found is not None else ()
    ):
        return "Choose one of the Fighting Style feats offered, or none."
    if found is None:
        if picks != LevelPicks():
            return "This level takes no subclass or Primal Knowledge choice."
        return None
    if refused := strength_refusal(found.strength_options, picks.primal_strength):
        return refused
    if picks.heroic_inspiration_hidden_reroll not in (
        None,
        *((HIDDEN_NATURAL_1,) if found.heroic_preference else ()),
    ):
        return (
            "This level offers no Heroic Inspiration hidden-roll preference to set."
            if not found.heroic_preference
            else "Heroic Inspiration's hidden-roll preference is to reroll a "
            "natural 1, or unset to save it."
        )
    if picks.heroic_warrior_hidden_turn not in (
        None,
        *(("decline",) if found.warrior_preference else ()),
    ):
        return (
            "This level offers no Heroic Warrior hidden-turn preference to set."
            if not found.warrior_preference
            else "Heroic Warrior's hidden-turn preference is to decline, or "
            "unset to gain Heroic Inspiration."
        )
    if picks.uncanny_metabolism_hidden_initiative not in (
        None,
        *(("use",) if found.metabolism_preference else ()),
    ):
        return (
            "This level offers no Uncanny Metabolism hidden-Initiative "
            "preference to set."
            if not found.metabolism_preference
            else "Uncanny Metabolism's hidden-Initiative preference is to use "
            "it, or unset to save it for later."
        )
    if picks.tactical_mind_hidden_fail not in (
        None,
        *(("spend",) if found.tactical_preference else ()),
    ):
        return (
            "This level offers no Tactical Mind hidden-check preference to set."
            if not found.tactical_preference
            else "Tactical Mind's hidden-check preference is to spend Second "
            "Wind on a failed check, or unset to keep it."
        )
    if found.subclasses and picks.subclass not in found.subclasses:
        named = ", ".join(_printed(k) for k in found.subclasses)
        return f"Choose this level's subclass: {named}."
    if not found.subclasses and picks.subclass is not None:
        return "This level takes no subclass choice."
    if not found.primal_knowledge:
        if skill_picks + fallback_picks != (None,) * 5:
            return "This level takes no Primal Knowledge choice."
        return None
    if found.fallback:
        return _fallback_refusal(found, picks, skill_picks)
    if fallback_picks != (None, None, None):
        return (
            "Primal Knowledge has a new skill to give, or an earlier choice's "
            "skill to move to it, so it takes no specialization and cannot be "
            "forgone."
        )
    if found.primal_options:
        if exchange:
            return (
                "Primal Knowledge offers a skill this character is not "
                "proficient in yet, so no earlier choice's skill moves to it."
            )
        if picks.primal_knowledge not in {key(g) for g in found.primal_options}:
            return "Choose one of the skills offered for Primal Knowledge."
        return None
    if picks.primal_knowledge is not None:
        return (
            "This character holds every skill Primal Knowledge offers: choose "
            "an earlier choice's skill to move to it, and a new skill for that "
            "choice."
        )
    return proficiency_legality.exchange_refusal(
        found.exchanges, picks.relinquish, picks.chain, picks.replacement
    )


def _fallback_refusal(
    found: LevelChoices, picks: LevelPicks, skill_picks: tuple[object, ...]
) -> str | None:
    """Owner ruling C: with no new skill and no exchange, the player accepts
    one of the narrower domains offered, or explicitly forgoes the choice;
    either completes the level. Nothing is chosen for the player."""
    if skill_picks != (None, None):
        return (
            "This character holds every skill Primal Knowledge offers and no "
            "earlier choice's skill can move to it: choose one of the narrower "
            "domains offered, or forgo the choice."
        )
    if picks.forgo:
        if picks.specialize is not None or picks.domain is not None:
            return "Either choose a domain for Primal Knowledge or forgo it, not both."
        return None
    if picks.specialize is None and picks.domain is None:
        return (
            "Primal Knowledge has no new skill to give: choose one of the "
            "narrower domains offered, or forgo the choice."
        )
    if (picks.specialize, picks.domain) not in {
        (s.skill.value if s.skill else None, s.domain) for s in found.specialize
    }:
        return "Choose one of the domains offered for Primal Knowledge."
    return None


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
    mastery: tuple[str, ...] = (),
    picks: LevelPicks = LevelPicks(),  # noqa: B008 -- frozen, never mutated
) -> Dnd5eCharacterState:
    """:func:`gained`'s state."""
    return gained(index, state, class_key, gain, mastery, picks)[0]


def gained(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    class_key: str,
    gain: HitPointGain,
    mastery: tuple[str, ...] = (),
    picks: LevelPicks = LevelPicks(),  # noqa: B008 -- frozen, never mutated
) -> tuple[Dnd5eCharacterState, tuple[str, ...]]:
    """*state* one level higher in *class_key* (admitted by
    :func:`gain_refusal`; a class not held is entered at level 1 with its
    bound Hit Point Die and the fixed grants of its multiclass traits,
    sourced to them), with *gain* as that level's Hit Point evidence,
    *mastery* the kinds chosen for its Weapon Mastery (admitted by
    :func:`mastery_refusal`) and *picks* its subclass and Primal Knowledge
    skill (admitted by :func:`picks_refusal`); and, in words, what those
    picks recorded. The Hit Point maximum is left for the caller to take from
    ``sheet_legality.stated_maximum``; current Hit Points are not moved."""
    assert state.classes is not None and state.level_history is not None
    assert state.hit_point_gains is not None
    choice = mastery_choice(index, state, class_key)
    assert mastery_refusal(choice, mastery) is None
    found = level_choices(index, state, class_key)
    assert picks_refusal(found, picks) is None
    choices = state.choices
    if choice is not None:
        choices = (
            *(state.choices or ()),
            ChoiceRecord(
                choice_id=f"{class_key}:weapon_mastery",
                source=choice.source,
                schema_id=choice.schema_id,
                selected=tuple(RecordChoice(record_key=k) for k in mastery),
            ),
        )
    entered: tuple[proficiency_legality.Grant, ...] = ()
    if all(c.class_record_key != class_key for c in state.classes):
        # Only the multiclass traits, never the level 1 set; their choices
        # were refused by ``gain_refusal``.
        stated = proficiency_legality.entry_grants(index, class_key)
        assert stated is not None and not stated[1]
        entered = stated[0]
        (die,) = _facts(index, class_key, HitPointDieFact)
        classes = (
            *state.classes,
            ClassLevel(class_record_key=class_key, level=1, hit_die=die.die),
        )
    else:
        chosen = (
            {} if picks.subclass is None else {"subclass_record_key": picks.subclass}
        )
        classes = tuple(
            (
                c.model_copy(update={**chosen, "level": c.level + 1})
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
    # #231 M2 D4: the Lay on Hands pool, recorded full when the feature is
    # gained and grown after (never assumed later, :mod:`.recovery`).
    from afterworlds.pipeline.rpg import recovery

    counters = recovery.gained_pool(index, counters, class_key, gained.level)
    # The class's slot table at the new level (single class: ``gain_refusal``
    # refuses a multiclass caster's); a spent slot stays spent.
    slots = {
        r.slot_level: r.slots
        for r in index.slot_progression(class_key)
        if r.character_level == gained.level
    }
    slot_pools = state.spell_slot_pools
    if slots and slot_pools is not None:
        slot_pools = tuple(
            _with_slots(p, slots) if p.source.record_key == class_key else p
            for p in slot_pools
        )
    gained_level = state.model_copy(
        update={
            "classes": classes,
            "level_history": (*state.level_history, class_key),
            "hit_point_gains": (*state.hit_point_gains, gain),
            "hit_point_dice": tuple(pools),
            "spell_slot_pools": slot_pools,
            "choices": choices,
            "usage_counters": (
                tuple(counters)
                if counters or state.usage_counters is not None
                else None
            ),
        }
    )
    result = proficiency_legality.with_grants(gained_level, entered)
    told: list[str] = []
    reached = len(state.level_history) + 1
    for level, grant, hold in species_grants(gained_level, index):
        if level == reached:
            told.append(
                f"Character level {reached} brings {grant} from this character's "
                + (f"species; using it is held: {hold}" if hold else "species")
            )
    if picks.subclass is not None:
        told.append(f"{_title(class_key)} subclass {_printed(picks.subclass)} chosen")
    # What the level's class and subclass features have the character choose
    # or learn that no field records yet: named, never recorded or executed.
    at_level = {
        e.entitlement_key
        for e in index.progression(class_key)
        if e.level == gained.level
    }
    sub = picks.subclass or gained.subclass_record_key
    for feature, what in _acquisitions(index).items():
        if feature in at_level or (
            sub is not None
            and feature.startswith(f"{sub}.")
            and _gain_level(index, feature) == gained.level
        ):
            told.append(
                f"{_printed(feature)} ({_title(class_key)} {gained.level}): "
                + (
                    f"{what} is not recorded"
                    if feature_options.unrecorded(index, feature)
                    # Typed: the sheet offers it next (``option_choices``).
                    else f"{what}, chosen on the sheet"
                )
            )
    if found is not None and picks.primal_knowledge is not None:
        (pick,) = (
            g
            for g in found.primal_options
            if proficiency_legality.grant_key(g) == picks.primal_knowledge
        )
        result = proficiency_legality.with_grants(result, (pick,))
        told.append(
            f"{proficiency_legality.describe(pick)} from "
            f"{proficiency_legality.where(pick.source)} chosen"
        )
    elif picks.relinquish is not None and picks.replacement is not None:
        result, moved = proficiency_legality.exchanged(
            index, result, picks.relinquish, picks.replacement, picks.chain
        )
        told += moved
    elif found is not None and found.fallback:
        result, made = proficiency_legality.specialized(
            index, result, picks.specialization()
        )
        told.append(made)
    if picks.primal_strength:
        assert found is not None
        strength = tuple(
            s for s in found.strength_options if s.value in picks.primal_strength
        )
        result = result.model_copy(update={"primal_strength_skills": strength})
        told.append(_strength_told(strength))
    if picks.heroic_inspiration_hidden_reroll is not None:
        result = result.model_copy(
            update={"heroic_inspiration_hidden_reroll": HIDDEN_NATURAL_1}
        )
        told.append(
            "Hidden D20 Tests rolling a natural 1 spend Heroic Inspiration to "
            "reroll (Heroic Warrior)"
        )
    if picks.heroic_warrior_hidden_turn is not None:
        result = result.model_copy(update={"heroic_warrior_hidden_turn": "decline"})
        told.append(
            "Hidden turns begin without taking Heroic Warrior's Heroic Inspiration"
        )
    if picks.uncanny_metabolism_hidden_initiative is not None:
        result = result.model_copy(
            update={"uncanny_metabolism_hidden_initiative": "use"}
        )
        told.append(
            "Hidden Initiative rolls use Uncanny Metabolism where it gains anything"
        )
    if picks.tactical_mind_hidden_fail is not None:
        result = result.model_copy(update={"tactical_mind_hidden_fail": "spend"})
        told.append("Hidden failed ability checks spend Second Wind on Tactical Mind")
    if picks.fighting_style is not None:
        result, style = fighting_style.level_gained(
            index, state, result, class_key, gained.level, picks.fighting_style
        )
        told.append(style)
    return result, tuple(told)


def _with_slots(pool: SpellSlotPool, slots: Mapping[int, int]) -> SpellSlotPool:
    """*pool* with the totals *slots* states per slot level; what was spent
    stays spent, up to the new total."""
    spent = {s.level: s.expended for s in pool.levels}
    return pool.model_copy(
        update={
            "levels": tuple(
                SlotLevel(level=n, total=total, expended=min(total, spent.get(n, 0)))
                for n, total in sorted(slots.items())
            )
        }
    )


def strength_refusal(options: tuple[Skill, ...], chosen: tuple[str, ...]) -> str | None:
    """Why *chosen* (skill values) is not a standing hidden-check preference
    Primal Knowledge's *options* admit; ``None`` when it is (none chosen
    always is)."""
    if not chosen:
        return None
    if not options:
        return "This character has no Primal Knowledge hidden-check preference to set."
    if len(set(chosen)) != len(chosen) or not set(chosen) <= {s.value for s in options}:
        named = ", ".join(s.value.title() for s in options)
        return f"Choose Strength for hidden checks only with {named}, each once."
    return None


def _strength_told(chosen: tuple[Skill, ...]) -> str:
    """The standing hidden-check preference, in the player's words."""
    named = ", ".join(s.value.title() for s in chosen)
    return f"Hidden checks while raging made with Strength (Primal Knowledge): {named}"
