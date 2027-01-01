"""Source-fixed-DC ability checks — the CRD Issue 15c executable check path.

:func:`prepare` validates a proposal completely and derives every number from
exact typed authority and recorded state, before any die is rolled; it raises
:class:`~afterworlds.pipeline.rpg.capability.AdjudicationRefusal` otherwise.
:func:`roll` then rolls the prepared check. Nothing here writes state.

Numbers and their sources:

* the DC, ability and skill: the admitted check identity's typed
  ``ability_check`` fact (``dc_kind`` fixed);
* the ability modifier: the base score plus the recorded adjustments, each
  validated against its source's typed increase (pattern, abilities, cap) by
  :mod:`.grants`, then ``(score - 10) // 2`` (``play.six_abilities``);
* the Proficiency Bonus: the typed ``proficiency_bonus_band`` for the
  character's total level, added under the typed skill
  ``proficiency_application`` when a validated grant gives the skill, and
  multiplied by the typed Expertise rule for a validated Expertise grant;
* Advantage/Disadvantage: typed ``advantage`` facts on the subject's recorded
  conditions; both present cancel (``play.d20_tests``).

Natural 1 and 20 have no special effect on an ability check. Anything that
could contribute to the roll but is not executed here — an active effect, a
contributing class feature, species trait or feat, an equipped or attuned
magic item, a magical contagion, or a condition fact whose applicability
needs judgement — refuses the check rather than being ignored. Worn armor
is executed from its typed row and training (:func:`_armor`). Exhaustion's
typed D20 Test reduction is added to the total (:func:`.conditions.d20_reduction`).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from uuid import UUID

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    SKILL_ABILITY,
    AbilityCheckFact,
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    AutomaticOutcomeFact,
    ConditionKind,
    DcKind,
    Difficulty,
    DifficultyBandFact,
    InitiativeRollFact,
    ProficiencyApplicationFact,
    ProficiencyBonusBandFact,
    ProficiencyKind,
    RecordKind,
    RollActor,
    RollContext,
    Skill,
    SpellDescriptorFact,
    ToolActivity,
    ToolActivityFact,
    ToolEntryFact,
    ToolVariant,
    ToolVariantsFact,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import RollPurpose, RollVisibility
from afterworlds.models.rpg import ConditionSourceSight, RollProposal
from afterworlds.pipeline.rpg import (
    condition_qualifiers,
    rage,
    rerolls,
    species_traits,
    tactical,
)
from afterworlds.pipeline.rpg.capability import (
    FIXED_DC_CHECKS,
    TOOL_COMPONENTS,
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import d20_reduction, effective
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    DiceService,
    RollRequest,
    decide,
    request,
)
from afterworlds.pipeline.rpg.grants import (
    chosen_option,
    gained_by,
    refuse_unchosen_subclass,
)
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.pipeline.rpg.proficiency_legality import (
    EXPERTISE,
    open_choices,
    skill_proficiency,
    tool_proficiency,
    where,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter

__all__ = [
    "CHECK_OPERATIONS",
    "PreparedCheck",
    "RolledCheck",
    "contest_check",
    "initiative_check",
    "initiative_contexts",
    "prepare",
    "roll",
]


_PB_COMPONENT = ("play.proficiency.proficiency_bonus", "proficiency_bonus_bands")
_SKILL_PROFICIENCY = ("play.proficiency.skill_proficiencies", "skill_proficiency")
_TOOL_PROFICIENCY = ("play.proficiency", "tool_proficiency")

#: Class features, species traits and feats that can change the owner's own
#: ability check. Compiled from the pinned source: a phrase scan of
#: ``classes.md`` "Level N" features, species traits and ``feats.md`` for
#: ability-check, saving-throw, D20 Test, Initiative and reroll language gave a
#: superset (recorded in the 15c review notes); this is its ability-check
#: subset, read entry by entry. Contributors to saves, Initiative or other
#: creatures' rolls are compiled with the operations that roll them. A
#: character holding one of these has its checks refused until the contributor
#: is executable.
CHECK_CONTRIBUTING_FEATURES: frozenset[str] = frozenset(
    {
        "classes.barbarian.rage",
        "classes.barbarian.primal_knowledge",
        "classes.barbarian.indomitable_might",
        "classes.bard.jack_of_all_trades",
        "classes.bard.college_of_lore.peerless_skill",
        "classes.druid.wild_shape",
        "classes.fighter.tactical_mind",
        "classes.fighter.champion.remarkable_athlete",
        "classes.rogue.reliable_talent",
        "classes.rogue.stroke_of_luck",
        "classes.warlock.fiend_patron.dark_ones_own_luck",
    }
)
CHECK_CONTRIBUTING_TRAITS: frozenset[tuple[str, str]] = frozenset(
    {
        ("character_origins.goliath", "large_form"),
        ("character_origins.goliath", "powerful_build"),
        ("character_origins.halfling", "luck"),
    }
)


#: Features and feats that change the owner's Initiative roll beyond what an
#: ability-check contributor does (``classes.md`` Feral Instinct, Remarkable
#: Athlete; ``feats.md`` Alert's Initiative Proficiency). Triggered side
#: effects of rolling Initiative (Rage, Bardic Inspiration, Focus or Wild Shape
#: regains) change no number of the roll and are not executed here.
INITIATIVE_CONTRIBUTORS: frozenset[str] = frozenset(
    {
        "classes.barbarian.feral_instinct",
        "classes.fighter.champion.remarkable_athlete",
        "feats.alert",
        # Two turns in the first round, the second at Initiative minus 10
        # (classes.md:7094): the encounter order (CRD Issue 15d, #231 M1).
        "classes.rogue.thief.thiefs_reflexes",
    }
)
RELIABLE_TALENT = "classes.rogue.reliable_talent"
_LARGE_FORM = "character_origins.goliath/large_form"
#: Feral Instinct (``classes.md``:300): Advantage on Initiative, executed
#: where its C20 fact is typed (:func:`_feral_instinct`).
FERAL_INSTINCT = "classes.barbarian.feral_instinct"


def _feral_instinct(
    state: Dnd5eCharacterState, index: AuthorityIndex
) -> tuple[str, dict[str, str]] | None:
    """Feral Instinct's typed Advantage on its holder's Initiative, with its
    authority (an override on the record refuses), or ``None`` when it is not
    held or not typed (then it stays a refused contributor)."""
    if FERAL_INSTINCT not in _features(state, index, frozenset({FERAL_INSTINCT})):
        return None
    component = index.component(FERAL_INSTINCT, "feral_instinct")
    typed = [
        ef
        for ef in (component.facts if component else ())
        if isinstance(ef.fact, AdvantageFact)
    ]
    if not typed:
        return None
    fact = typed[0].fact
    assert isinstance(fact, AdvantageFact)
    roll = fact.roll
    if (
        len(typed) != 1
        or typed[0].qualifier is not None
        or (component is not None and component.applies_when is not None)
        or roll.context is not RollContext.INITIATIVE
        or roll.actor is not RollActor.SUBJECT
        or roll.ability is not None
        or roll.skill is not None
        or fact.state is not AdvantageState.ADVANTAGE
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{FERAL_INSTINCT}/feral_instinct is typed in a shape this check "
            "does not execute",
        )
    authority = {f"feature:{FERAL_INSTINCT}": certify_template(index, FERAL_INSTINCT)}
    return f"{FERAL_INSTINCT}/feral_instinct", authority


#: Remarkable Athlete (``classes.md``:4797, Champion 3): Advantage on
#: Initiative rolls and Strength (Athletics) checks, executed where its C24
#: facts are typed (:func:`_remarkable_athlete`). Its Critical Hit move is
#: the attack's (#231 M2 AC3, :mod:`.athlete`): typed since C28, offered on
#: a Critical Hit; untyped, every Champion 3+ attack refuses before any die.
REMARKABLE_ATHLETE = "classes.fighter.champion.remarkable_athlete"
#: The two rolls its typed Advantage must name, exactly.
_ATHLETE_ROLLS = frozenset(
    {
        (RollContext.INITIATIVE, None, None),
        (RollContext.ABILITY_CHECK, AbilityScore.STRENGTH, Skill.ATHLETICS),
    }
)


def _remarkable_athlete(
    state: Dnd5eCharacterState,
    index: AuthorityIndex,
    initiative: bool,
    ability: AbilityScore,
    skill: Skill | None,
) -> tuple[str, dict[str, str]] | None:
    """Remarkable Athlete's typed Advantage when it applies to this roll, with
    its authority; ``None`` when not held, untyped (then it stays a refused
    contributor) or not applicable. Typed in any other shape, it refuses. On
    a roll it applies to, a recorded subclass over it that is not its class's
    under the effective authority (a legacy sheet) refuses until repaired."""
    athletics = ability is AbilityScore.STRENGTH and skill is Skill.ATHLETICS
    for cl in state.classes or () if initiative or athletics else ():
        sub = cl.subclass_record_key
        if (
            sub
            and REMARKABLE_ATHLETE.startswith(sub + ".")
            and not index.is_member(cl.class_record_key, sub)
        ):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{sub} is not a subclass of {cl.class_record_key} under this "
                "Rules Package; repair the sheet before using its features",
            )
    if REMARKABLE_ATHLETE not in _features(
        state, index, frozenset({REMARKABLE_ATHLETE})
    ):
        return None
    component = index.component(REMARKABLE_ATHLETE, "remarkable_athlete")
    typed = [
        ef
        for ef in (component.facts if component else ())
        if isinstance(ef.fact, AdvantageFact)
    ]
    if not typed:
        return None
    rolls = {
        (ef.fact.roll.context, ef.fact.roll.ability, ef.fact.roll.skill)
        for ef in typed
        if isinstance(ef.fact, AdvantageFact)
    }
    if (
        len(typed) != len(_ATHLETE_ROLLS)
        or rolls != _ATHLETE_ROLLS
        or (component is not None and component.applies_when is not None)
        or any(
            ef.qualifier is not None
            or not isinstance(ef.fact, AdvantageFact)
            or ef.fact.roll.actor is not RollActor.SUBJECT
            or ef.fact.state is not AdvantageState.ADVANTAGE
            for ef in typed
        )
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{REMARKABLE_ATHLETE}/remarkable_athlete is typed in a shape this "
            "check does not execute",
        )
    if not (initiative or athletics):
        return None
    authority = {
        f"feature:{REMARKABLE_ATHLETE}": certify_template(index, REMARKABLE_ATHLETE)
    }
    return f"{REMARKABLE_ATHLETE}/remarkable_athlete", authority


#: Level 1 roles whose bonus to some Intelligence checks is prose-bound in
#: recorded C23 (``classes.md`` Divine Order's Thaumaturge, Primal Order's
#: Magician: + Wisdom modifier, minimum +1). Each entry: the feature, the role
#: granting the bonus, the alternative role that excludes it, and the skills
#: it applies to. Untyped, a check it can apply to is refused (CRD Issue 15d
#: priority finding), not rolled without it; typed (C24), it is added when
#: the character's record proves the role (:func:`_order_bonus`).
ORDER_CHECK_BONUSES: tuple[tuple[str, str, str, frozenset[Skill]], ...] = (
    (
        "classes.cleric.divine_order",
        "thaumaturge",
        "protector",
        frozenset({Skill.ARCANA, Skill.RELIGION}),
    ),
    (
        "classes.druid.primal_order",
        "magician",
        "warden",
        frozenset({Skill.ARCANA, Skill.NATURE}),
    ),
)


@dataclass(frozen=True)
class PreparedCheck:
    """A fully validated check: every input fixed, no die rolled yet.

    ``dc`` is ``None`` only for Initiative, whose admitted outcome is
    ``undetermined`` (#191 AC5).
    """

    operation: Operation
    identity: str
    ability: AbilityScore
    skill: Skill | None
    dc: int | None
    dc_source: str | None
    ability_modifier: int
    proficiency: int
    advantage_sources: tuple[str, ...]
    disadvantage_sources: tuple[str, ...]
    certificate: Certificate
    breakdown: dict[str, int] = field(default_factory=dict)
    #: Digests of subject-specific records the result rests on, beyond the
    #: operation's fingerprint (see ``_order_bonus``; ``source:`` keys
    #: are the sources of the proficiency grants the check uses).
    authorities: dict[str, str] = field(default_factory=dict)
    #: The same check made with the other ability a feature lets the player
    #: choose (Primal Knowledge's Strength while raging, CRD Issue 15d).
    option: PreparedCheck | None = None
    #: A hidden check offering the option: the ability the player's standing
    #: preference gave it (``Dnd5eCharacterState.primal_strength_skills``),
    #: the only one prepared (no ``option``).
    preferred: AbilityScore | None = None
    #: Typed flat bonuses beyond ability and proficiency (Thaumaturge,
    #: Magician), each also in ``breakdown``.
    bonus: int = 0
    #: #231 M2: the Help (ability-check option) this check uses, spent with it
    #: (:func:`.everyday.spend_check_help`).
    help_used: str | None = None

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"

    @property
    def modifier(self) -> int:
        return self.ability_modifier + self.proficiency + self.bonus


@dataclass(frozen=True)
class RolledCheck:
    prepared: PreparedCheck
    raw_rolls: tuple[int, ...]
    chosen: int
    #: When the check offered an ability choice: the abilities offered, and
    #: who chose (the player, or the GameMaster's selection standing for
    #: them where no decision could be asked).
    ability_options: tuple[AbilityScore, ...] = ()
    ability_chosen_by: str | None = None
    #: Added by a post-roll Reaction (#231 M1, :mod:`.reaction_choices`).
    reaction_bonus: int = 0
    #: Tactical Mind's die and its record (#231 M2, :mod:`.tactical`).
    tactical_bonus: int = 0
    tactical: dict[str, object] | None = None

    @property
    def total(self) -> int:
        return (
            self.chosen
            + self.prepared.modifier
            + self.reaction_bonus
            + self.tactical_bonus
        )

    @property
    def outcome(self) -> str:
        if self.prepared.dc is None:
            return "undetermined"
        return "success" if self.total >= self.prepared.dc else "failure"

    def provenance_json(self) -> str:
        p = self.prepared
        # Only checks that rest on such records carry the key.
        authorities = {"authorities": p.authorities} if p.authorities else {}
        options = (
            {
                "ability_options": [a.value for a in self.ability_options],
                "ability_chosen_by": self.ability_chosen_by,
            }
            if self.ability_options
            else {}
        )
        tactical = {"tactical_mind": self.tactical} if self.tactical else {}
        return json.dumps(
            {
                **authorities,
                **options,
                **tactical,
                "visible_total": p.modifier,
                "breakdown": p.breakdown,
                "operation": p.operation.value,
                "check_identity": p.identity,
                "ability": p.ability.value,
                "skill": p.skill.value if p.skill else None,
                "dc_source": p.dc_source,
                "advantage_sources": list(p.advantage_sources),
                "disadvantage_sources": list(p.disadvantage_sources),
                "certificate": p.certificate.as_json(),
            },
            sort_keys=True,
        )


@dataclass(frozen=True)
class _Spec:
    """What the selected source fixes, before character inputs."""

    identity: str
    ability: AbilityScore
    skill: Skill | None
    dc: int | None
    dc_source: str | None
    #: The proficiency that applies, with its typed application component.
    proficiency: str  # "skill" | "tool" | "none"
    contexts: frozenset[RollContext]
    tool: tuple[str, str] | None = None
    #: The kind of a Gaming Set or Musical Instrument used.
    tool_variant: ToolVariant | None = None
    #: The other ability the player may choose for it (Primal Knowledge).
    alternative: AbilityScore | None = None
    #: #231 M2 everyday: Disadvantage from what a Perception check looks at
    #: (:func:`.vision.perception_sources`).
    unseen: tuple[str, ...] = ()


_CHECK_CONTEXTS = frozenset({RollContext.ABILITY_CHECK, RollContext.D20_TEST})


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _operation(proposal: RollProposal) -> Operation:
    if proposal.operation is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{proposal.check_label!r} names no roster operation; labels and "
            "tags are never mechanical authority",
        )
    try:
        return Operation(proposal.operation)
    except ValueError:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.operation!r} is not a roster operation",
        ) from None


def _member[E: StrEnum](vocabulary: type[E], value: str | None, what: str) -> E:
    try:
        return vocabulary(value or "")
    except ValueError:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{value!r} is not a {what}"
        ) from None


def _fixed_check(fact: object, where: str) -> AbilityCheckFact:
    if (
        not isinstance(fact, AbilityCheckFact)
        or fact.dc_kind is not DcKind.FIXED
        or fact.dc_value is None
        or fact.ability is None
        or fact.context is not RollContext.ABILITY_CHECK
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{where} states no single source-fixed ability check under this "
            "binding",
        )
    return fact


def _fixed_dc_spec(proposal: RollProposal, index: AuthorityIndex) -> _Spec:
    record, _, component = (proposal.check_identity or "").partition("/")
    if (record, component) not in FIXED_DC_CHECKS:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_identity!r} is not an admitted source-fixed check "
            f"identity ({', '.join('/'.join(i) for i in FIXED_DC_CHECKS)})",
        )
    where = f"{record}/{component}"
    found = index.component(record, component)
    facts = [] if found is None else [f.fact for f in found.facts]
    if len(facts) != 1:
        _fixed_check(None, where)
    fact = _fixed_check(facts[0], where)
    assert fact.ability is not None
    return _Spec(
        identity=where,
        ability=AbilityScore(fact.ability),
        skill=Skill(fact.skill) if fact.skill is not None else None,
        dc=fact.dc_value,
        dc_source=where,
        proficiency="skill",
        contexts=_CHECK_CONTEXTS,
    )


def _difficulty_spec(
    proposal: RollProposal, index: AuthorityIndex, character: TurnCharacter
) -> _Spec:
    ability = _member(AbilityScore, proposal.ability, "ability")
    skill = (
        _member(Skill, proposal.skill, "skill") if proposal.skill is not None else None
    )
    option = rage.strength_option(character, skill)
    if skill is not None and ability not in (SKILL_ABILITY[skill], option):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{skill.value} is governed by {SKILL_ABILITY[skill].value}, not "
            f"{ability.value}",
        )
    alternative = None
    if skill is not None and option is not None:
        alternative = (
            option if ability is SKILL_ABILITY[skill] else SKILL_ABILITY[skill]
        )
    difficulty = _member(Difficulty, proposal.difficulty, "difficulty identity")
    table = index.component("play.d20_tests", "typical_dcs")
    bands = [
        f.fact
        for f in (table.facts if table else ())
        if isinstance(f.fact, DifficultyBandFact)
        and f.fact.difficulty is difficulty
        and f.fact.applies_to is RollContext.ABILITY_CHECK
    ]
    if len(bands) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"the Typical DCs state no {difficulty.value} band for ability checks",
        )
    source = f"play.d20_tests/typical_dcs#{difficulty.value}"
    return _Spec(
        identity=source,
        ability=ability,
        skill=skill,
        dc=bands[0].dc,
        dc_source=source,
        proficiency="skill",
        contexts=_CHECK_CONTEXTS,
        alternative=alternative,
    )


def _tool_spec(
    proposal: RollProposal, index: AuthorityIndex, character: TurnCharacter
) -> _Spec:
    record, _, component = (proposal.check_identity or "").partition("/")
    if (record, component) not in TOOL_COMPONENTS:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_identity!r} is not a tool of the Tools catalogue",
        )
    activity = _member(ToolActivity, proposal.tool_activity, "tool activity")
    found = index.component(record, component)
    if found is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"{record}/{component} is absent")
    groups = [("", [f.fact for f in found.facts])] + [
        (o.semantic_key, [f.fact for f in o.facts]) for o in found.options
    ]
    chosen = [
        (key, facts)
        for key, facts in groups
        if any(
            isinstance(f, ToolActivityFact) and f.activity is activity for f in facts
        )
    ]
    if len(chosen) != 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{activity.value} is not an activity of {record}/{component}",
        )
    key, facts = chosen[0]
    kinds = {v for f in facts if isinstance(f, ToolVariantsFact) for v in f.variants}
    variant = None
    if kinds:
        variant = _member(ToolVariant, proposal.tool_variant, "tool kind")
        if variant not in kinds:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{variant.value} is not a kind of {record}/{component}",
            )
    elif proposal.tool_variant is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, f"{record}/{component} has no kinds"
        )
    checks = [f for f in facts if isinstance(f, AbilityCheckFact)]
    where = f"{record}/{component}" + (f"#{key}" if key else "")
    if len(checks) != 1 or not any(isinstance(f, ToolEntryFact) for f in facts):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{where} states no single tool check"
        )
    fact = _fixed_check(checks[0], where)
    assert fact.ability is not None
    if not any(
        (i.record_key, i.component_key) == (record, component)
        and (variant is None or i.tool_variant == variant)
        for i in character.items
    ):
        kind = f" ({variant.value})" if variant else ""
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character holds no {record}/{component}{kind} to use",
        )
    return _Spec(
        identity=f"{where}:{activity.value}" + (f":{variant.value}" if variant else ""),
        ability=AbilityScore(fact.ability),
        skill=None,
        dc=fact.dc_value,
        dc_source=where,
        proficiency="tool",
        contexts=_CHECK_CONTEXTS,
        tool=(record, component),
        tool_variant=variant,
    )


def _initiative_spec(index: AuthorityIndex) -> _Spec:
    found = index.component("play.combat", "initiative_roll")
    rolls = [
        f.fact
        for f in (found.facts if found else ())
        if isinstance(f.fact, InitiativeRollFact)
    ]
    if len(rolls) != 1 or rolls[0].context is not RollContext.ABILITY_CHECK:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "play.combat/initiative_roll states no typed Initiative roll",
        )
    return _Spec(
        identity="play.combat/initiative_roll",
        ability=AbilityScore(rolls[0].ability),
        skill=None,
        dc=None,
        dc_source=None,
        proficiency="none",
        contexts=_CHECK_CONTEXTS | {RollContext.INITIATIVE},
    )


#: The components whose typed check is first aid: stabilizing a dying
#: creature, and ending a knockout early. The executor in
#: :mod:`.lifecycle` selects the one the target's state calls for.
FIRST_AID: tuple[tuple[str, str], ...] = (
    ("play.damage_and_healing", "stabilizing"),
    ("play.damage_and_healing", "knocking_out"),
)


def _first_aid_spec(proposal: RollProposal, index: AuthorityIndex) -> _Spec:
    record, _, component = (proposal.check_identity or "").partition("/")
    if (record, component) not in FIRST_AID:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{proposal.check_identity!r} is not a first-aid check",
        )
    where = f"{record}/{component}"
    found = index.component(record, component)
    checks = [
        f.fact
        for f in (found.facts if found else ())
        if isinstance(f.fact, AbilityCheckFact)
    ]
    if len(checks) != 1:
        _fixed_check(None, where)
    fact = _fixed_check(checks[0], where)
    assert fact.ability is not None
    return _Spec(
        identity=where,
        ability=AbilityScore(fact.ability),
        skill=Skill(fact.skill) if fact.skill is not None else None,
        dc=fact.dc_value,
        dc_source=where,
        proficiency="skill",
        contexts=_CHECK_CONTEXTS,
    )


def _state(character: TurnCharacter) -> Dnd5eCharacterState:
    state = character.stored.state
    missing = [
        name
        for name, value in (
            ("ability_scores", state.ability_scores),
            ("ability_adjustments", state.ability_adjustments),
            ("classes", state.classes),
            ("skill_proficiencies", state.skill_proficiencies),
            ("conditions", state.conditions),
            ("active_effects", state.active_effects),
            ("feats", state.feats),
            ("species", state.species),
        )
        if value is None
    ]
    if missing:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character records no {', '.join(missing)}",
        )
    return state


def proficiency_bonus(index: AuthorityIndex, level: int) -> int:
    component = index.component(*_PB_COMPONENT)
    bands = [
        f.fact
        for f in (component.facts if component else ())
        if isinstance(f.fact, ProficiencyBonusBandFact)
    ]
    for band in bands:
        if (band.minimum is None or band.minimum <= level) and level <= band.maximum:
            return band.bonus
    raise _refuse(
        RefusalKind.MISSING_AUTHORITY,
        f"no proficiency-bonus band covers level {level} under this binding",
    )


def _skill_applies(index: AuthorityIndex) -> bool:
    component = index.component(*_SKILL_PROFICIENCY)
    return any(
        isinstance(f.fact, ProficiencyApplicationFact)
        and f.fact.proficiency is ProficiencyKind.SKILL
        and f.fact.roll.context is RollContext.ABILITY_CHECK
        for f in (component.facts if component else ())
    )


def _features(
    state: Dnd5eCharacterState, index: AuthorityIndex, contributors: frozenset[str]
) -> set[str]:
    """Class features the character has gained, by typed progression level;
    a subclass feature from the level its own record types (``gained_by``).
    """
    held: set[str] = set()
    for cl in state.classes or ():
        for entry in index.progression(cl.class_record_key):
            if entry.level <= cl.level:
                held.add(entry.entitlement_key)
        if cl.subclass_record_key:
            prefix = cl.subclass_record_key + "."
            held |= {
                k
                for k in contributors
                if k.startswith(prefix) and gained_by(index, k, cl.level)
            }
    return held


def _refuse_contributors(
    character: TurnCharacter,
    state: Dnd5eCharacterState,
    index: AuthorityIndex,
    ability: AbilityScore,
    extra: frozenset[str] = frozenset(),
    executed: rage.CheckRage | None = None,
    inapplicable: frozenset[str] = frozenset(),
) -> None:
    def unsupported(what: str) -> AdjudicationRefusal:
        return _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{what} can contribute to this check and is not executable here",
        )

    # Rage and Primal Knowledge, when their facts are typed, are executed by
    # this check (CRD Issue 15d), so they are no longer held.
    done = executed or rage.CheckRage()
    from afterworlds.pipeline.rpg import dodge

    dodging = dodge.ids(character)  # #231 M2: Dodge changes no check
    unexecuted = [
        e
        for e in other_effects(character)
        if e.instance_id not in done.effects and e.instance_id not in dodging
    ]
    if unexecuted:
        raise unsupported(f"active effect {unexecuted[0].source.record_key}")
    contributors = (CHECK_CONTRIBUTING_FEATURES | extra) - done.features - inapplicable
    # A subclass the sheet leaves unchosen could hold one (#231 AC2).
    refuse_unchosen_subclass(index, state, contributors.__contains__)
    found = sorted(_features(state, index, contributors) & contributors)
    found += sorted(
        f.feat_record_key
        for f in state.feats or ()
        if f.feat_record_key in contributors
    )
    if found:
        raise unsupported(f"feature or feat {found[0]}")
    assert state.species is not None
    level = sum(c.level for c in state.classes or ())
    # Luck, once typed, is the dice path's own post-roll reroll (CRD Issue
    # 15d, #231 M1): it no longer refuses the check.
    luck = rerolls.luck_executable(state.species.record_key, index)
    for record, trait in sorted(CHECK_CONTRIBUTING_TRAITS):
        if f"{record}/{trait}" in inapplicable:
            continue
        if luck and f"{record}/{trait}" == rerolls.LUCK_REF:
            continue
        if f"{record}/{trait}" == _LARGE_FORM and (
            level < 5 or species_traits.activation(index, species_traits.LARGE_FORM)
        ):
            # "Starting at character level 5" (character-origins.md:275); typed
            # (#231 M2), a standing Large Form's Advantage is this check's own.
            continue
        if record == state.species.record_key:
            raise unsupported(f"species trait {record}/{trait}")
    if any(h.kind == "contagion" for h in state.hazards or ()):
        raise unsupported("a magical contagion")
    for item in character.items:
        kind = index.kind(item.record_key)
        if kind is RecordKind.MAGIC_ITEM and (item.equipped or item.attuned_subject_id):
            raise unsupported(f"magic item {item.record_key}")
    # Worn mundane armor is executed by :func:`_armor` (typed since C5-C).


_PENALTY = ("equipment.armor", "light_medium_or_heavy_armor")


def _armor(
    character: TurnCharacter,
    index: AuthorityIndex,
    ability: AbilityScore,
    skill: Skill | None,
) -> tuple[tuple[str, ...], dict[str, str]]:
    """Worn armor's Disadvantage on this check, with the records it rests on.

    * untrained: the typed ``armor_training_penalty`` on its abilities (SRD:
      Disadvantage on D20 Tests involving Strength or Dexterity);
    * a row typed ``stealth_disadvantage``: Disadvantage on Dexterity
      (Stealth) checks only, trained or not;
    * a Shield changes no check (untrained, it loses only its AC benefit);
      unworn armor changes nothing. Other sources cancel as usual.
    An equipped armor record with no typed formula refuses by name."""
    from afterworlds.ingestion.mechanical.representation import (
        ArmorTrainingPenaltyFact,
    )
    from afterworlds.pipeline.rpg.defense import (
        _worn_armor,
        facts_of,
        untrained_armor,
        worn_training,
    )

    equipped = sorted(
        i.record_key
        for i in character.items
        if i.equipped
        and i.record_key.startswith("equipment.armor.")
        and i.record_key != "equipment.armor.shield"
    )
    # Both armor rules reach only Strength and Dexterity (Stealth) checks: no
    # other check reads armor authority, so nothing there can refuse it.
    if not equipped or ability not in (AbilityScore.STRENGTH, AbilityScore.DEXTERITY):
        return (), {}
    worn = _worn_armor(character, index)
    untyped = sorted(set(equipped) - {r for r, _ in worn})
    if untyped:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"worn armor {untyped[0]} has no typed armor formula; its effect on "
            "this check is unknown",
        )
    relied = {f"source:{r}": certify_template(index, r) for r, _ in worn}
    disadvantage: list[str] = []
    if untrained_armor(character, index):
        penalty = [
            f
            for f in facts_of(index, *_PENALTY)
            if isinstance(f, ArmorTrainingPenaltyFact)
        ]
        if len(penalty) != 1 or penalty[0].d20_tests is not AdvantageState.DISADVANTAGE:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                "the armor training penalty is not typed as one Disadvantage",
            )
        # Certified per read: the checks' fingerprints do not govern it.
        relied[f"source:{_PENALTY[0]}"] = certify_template(index, _PENALTY[0])
        if ability in penalty[0].abilities:
            disadvantage.append("/".join(_PENALTY))
    else:
        # The worn armor's training is what spares this check the penalty.
        relied |= worn_training(character, index)
    if skill is Skill.STEALTH and ability is AbilityScore.DEXTERITY:
        disadvantage += [
            f"{r}/{r.rsplit('.', 1)[1]}" for r, f in worn if f.stealth_disadvantage
        ]
    return tuple(disadvantage), relied


def _value(v: object) -> object:
    return getattr(v, "value", v)


def _order_fact(index: AuthorityIndex, feature: str, role: str) -> object:
    """The role's one typed ``ability_check_bonus`` (schema 36, read by family
    value, as :mod:`.rerolls` reads C23's), or ``None`` when untyped."""
    component = index.component(feature, role)
    found = [
        ef
        for ef in (component.facts if component else ())
        if _value(getattr(ef.fact, "FAMILY", None)) == "ability_check_bonus"
    ]
    if not found:
        return None
    if (
        len(found) != 1
        or found[0].qualifier is not None
        or (component is not None and component.applies_when is not None)
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{feature}/{role} is typed in a shape this check does not execute",
        )
    return found[0].fact


def _role_recorded(
    state: Dnd5eCharacterState,
    index: AuthorityIndex,
    feature: str,
    role: str,
    relied: dict[str, str],
) -> bool:
    """Whether the record proves the bonus role: the extra cantrip it grants
    (*"You know one extra cantrip"*), recorded as known from that role.

    Every entry citing the role is validated, as :func:`.grants.chosen_option`
    validates the alternative's grants: it must be known as a cantrip, name a
    spell whose typed descriptor is level 0, and that spell must be on the
    feature's class's spell list (the bound ``SPELL_LIST_MEMBER`` edges). One
    that fails refuses, even beside a valid one, so no unproven entry decides
    the role; so does a second citing entry (*"one extra cantrip"*). A binding
    with no list for the class refuses as missing authority. Each spell, and
    the class whose list it is on, is certified (an override of it refuses).
    """
    # The class whose typed progression grants the feature to this character.
    owners = {
        cl.class_record_key
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
        if e.entitlement_key == feature and e.level <= cl.level
    }
    owner = next(iter(owners)) if len(owners) == 1 else None
    spell_list = index.spell_lists.get(owner) if owner is not None else None
    cited: list[str] = []
    for a in state.spell_access or ():
        if (a.source.record_key, a.source.component_key) != (feature, role):
            continue
        spell = a.spell_record_key
        if a.mode != "cantrip_known":
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{spell} cites {feature}/{role} as {a.mode}; the role grants "
                "a cantrip known",
            )
        record = index.record(spell)
        levels = {
            f.fact.level
            for c in (record.components if record is not None else ())
            for f in c.facts
            if isinstance(f.fact, SpellDescriptorFact)
        }
        if len(levels) != 1:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{spell} states no single typed spell level; it cannot prove "
                f"{feature}/{role}'s cantrip",
            )
        if levels != {0}:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{spell} is not a cantrip; {feature}/{role} grants a cantrip",
            )
        if (
            owner is None
            or spell_list is None
            or index.kind(owner) is not RecordKind.CLASS
        ):
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"this binding states no spell list for {feature}/{role}'s class; "
                f"it cannot prove {spell} is on it",
            )
        if spell not in spell_list:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{spell} is not on the {owner} spell list; {feature}/{role} grants "
                "a cantrip from that list",
            )
        relied[f"spell:{spell}"] = certify_template(index, spell)
        relied[f"spell_list:{owner}"] = certify_template(index, owner)
        cited.append(spell)
    if len(cited) > 1:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{len(cited)} cantrips cite {feature}/{role} ({', '.join(cited)}); the "
            "role grants one extra cantrip",
        )
    return bool(cited)


def _order_bonus(
    state: Dnd5eCharacterState,
    index: AuthorityIndex,
    ability: AbilityScore,
    skill: Skill | None,
) -> tuple[dict[str, int], dict[str, str]]:
    """The Thaumaturge or Magician bonus this check takes, by role, with the
    digests of the features it rests on; or a refusal.

    The role is one choice of two. Validated weapon and armor grants prove
    the alternative (no bonus); the bonus role's recorded extra cantrip
    proves it (the typed bonus applies). Untyped, a check the bonus can
    change refuses unless the alternative is proven; typed, a record proving
    neither or both refuses, and the role is asked for, not assumed. An
    override of the feature refuses.
    """
    held = _features(state, index, frozenset())
    relied: dict[str, str] = {}
    bonuses: dict[str, int] = {}
    for feature, role, alternative, skills in ORDER_CHECK_BONUSES:
        if skill not in skills or feature not in held:
            continue
        relied[f"feature:{feature}"] = certify_template(index, feature)
        excluded = chosen_option(index, state, feature, alternative)
        fact = _order_fact(index, feature, role)
        if fact is None:
            if excluded:
                continue
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{feature}/{role} can add the Wisdom modifier to this "
                f"{skill.value} check and is not executable here (the character "
                f"records no {alternative} choice that would exclude it)",
            )
        recorded = _role_recorded(state, index, feature, role, relied)
        if excluded and recorded:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character records both {feature}/{role} and "
                f"{feature}/{alternative}; the order is one role",
            )
        if excluded:
            continue
        if not recorded:
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"the character records neither {feature}/{role} (its extra "
                f"cantrip) nor {feature}/{alternative} (its training); record "
                f"the role, which decides this {skill.value} check's bonus",
            )
        minimum = getattr(fact, "minimum", None)
        named = {_value(s) for s in getattr(fact, "skills", ())}
        if named != {s.value for s in skills} or not isinstance(minimum, int):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"{feature}/{role} is typed in a shape this check does not execute",
            )
        if _value(getattr(fact, "ability", None)) != ability.value:
            continue  # "Intelligence (...) checks" only
        modifier = AbilityScore(str(_value(getattr(fact, "modifier", None))))
        score, _ = ability_score(index, state, modifier)
        bonuses[role] = max(minimum, (score - 10) // 2)
    return bonuses, relied


def _advantage(
    character: TurnCharacter,
    index: AuthorityIndex,
    ability: AbilityScore,
    skill: Skill | None,
    contexts: frozenset[RollContext] = _CHECK_CONTEXTS,
    source_sight: Sequence[ConditionSourceSight] = (),
) -> tuple[tuple[str, ...], tuple[str, ...], int]:
    """Advantage and Disadvantage sources from the conditions, and
    Exhaustion's reduction of the roll (:func:`.conditions.d20_reduction`).
    *source_sight*: the proposal's statements for a typed source-sight
    qualifier (Frightened in C28, :mod:`.condition_qualifiers`)."""
    advantage: list[str] = []
    disadvantage: list[str] = []
    # Recorded and implied conditions (Unconscious gives Incapacitated).
    found = effective(character, index)
    reduction = d20_reduction(found, index)
    for instance in found:
        if instance.condition is ConditionKind.EXHAUSTION:
            continue  # its only roll rule is the reduction above
        record = index.record(f"glossary.{instance.condition.value}")
        if record is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"condition {instance.condition.value} has no governing record",
            )
        for component in record.components:
            for ef in component.facts:
                fact = ef.fact
                if not isinstance(fact, (AdvantageFact, AutomaticOutcomeFact)):
                    continue
                roll = fact.roll
                if (
                    roll.actor is not RollActor.SUBJECT
                    or roll.context not in contexts
                    or roll.ability not in (None, ability)
                    or roll.skill not in (None, skill)
                ):
                    continue
                where = f"{record.semantic_key}/{component.semantic_key}"
                if (
                    component.applies_when is None
                    and isinstance(fact, AdvantageFact)
                    and condition_qualifiers.executable(ef)
                ):
                    if condition_qualifiers.holds(
                        ef, instance.instance, character, None, source_sight, where
                    ):
                        side = (
                            advantage
                            if fact.state is AdvantageState.ADVANTAGE
                            else disadvantage
                        )
                        if where not in side:
                            side.append(where)
                    continue
                contextual = (
                    component.handling is not ComponentHandling.STRUCTURED
                    or component.applies_when is not None
                    or ef.qualifier is not None
                )
                if contextual or isinstance(fact, AutomaticOutcomeFact):
                    raise _refuse(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{where} can affect this check under circumstances "
                        "that need judgement and is not executable here",
                    )
                if fact.state is AdvantageState.ADVANTAGE:
                    advantage.append(where)
                else:
                    disadvantage.append(where)
    return tuple(advantage), tuple(disadvantage), reduction


def _tool_applies(index: AuthorityIndex) -> bool:
    component = index.component(*_TOOL_PROFICIENCY)
    return any(
        isinstance(f.fact, ProficiencyApplicationFact)
        and f.fact.proficiency is ProficiencyKind.TOOL
        and f.fact.roll.context is RollContext.ABILITY_CHECK
        for f in (component.facts if component else ())
    )


def _spec(
    operation: Operation,
    proposal: RollProposal,
    index: AuthorityIndex,
    character: TurnCharacter,
) -> _Spec:
    if operation is Operation.FIXED_DC_CHECK:
        return _fixed_dc_spec(proposal, index)
    if operation is Operation.DIFFICULTY_CHECK:
        return _difficulty_spec(proposal, index, character)
    if operation is Operation.TOOL_CHECK:
        return _tool_spec(proposal, index, character)
    if operation is Operation.INITIATIVE:
        return _initiative_spec(index)
    if operation is Operation.STABILIZE:
        return _first_aid_spec(proposal, index)
    if operation is Operation.HIDE:
        return _hide_spec(index, character)
    if operation is Operation.SEARCH:
        return _search_spec(proposal, index, character)
    raise _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{operation.value} is not a check operation",
    )


#: The operations this module executes.
CHECK_OPERATIONS: frozenset[Operation] = frozenset(
    {
        Operation.FIXED_DC_CHECK,
        Operation.DIFFICULTY_CHECK,
        Operation.TOOL_CHECK,
        Operation.INITIATIVE,
        Operation.HIDE,
        Operation.SEARCH,
    }
)


def search_typed(index: AuthorityIndex) -> bool:
    """#231 M2 everyday: whether *index* types the Search action's Wisdom
    check with a GameMaster-set DC (C28 ``search_check``)."""
    found = index.component("glossary.search", "search_check")
    facts = [ef.fact for ef in (found.facts if found else ())]
    return (
        len(facts) == 1
        and isinstance(facts[0], AbilityCheckFact)
        and facts[0].ability is AbilityScore.WISDOM
        and facts[0].dc_kind is DcKind.GAMEMASTER_SET
    )


def _search_spec(
    proposal: RollProposal, index: AuthorityIndex, character: TurnCharacter
) -> _Spec:
    """The Search action's Wisdom check: the skill the GameMaster judges the
    thing to detect calls for (a Wisdom one, or none), its DC the Typical DCs
    band the GameMaster sets."""
    if not search_typed(index):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "glossary.search/search_check is not typed under this binding",
        )
    if proposal.ability != AbilityScore.WISDOM.value:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the Search action makes a Wisdom check"
        )
    spec = _difficulty_spec(proposal, index, character)
    if spec.skill is not None and SKILL_ABILITY[spec.skill] is not AbilityScore.WISDOM:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the Search action's skill is a Wisdom one",
        )
    # Primal Knowledge's Strength option for Perception or Survival stays.
    return spec


def _hide_spec(index: AuthorityIndex, character: TurnCharacter) -> _Spec:
    """#231 M2 everyday: Hide's DC 15 Dexterity (Stealth) check, typed with
    its line-of-sight qualifier (:func:`.hide.check_fact`); a raging
    Barbarian's Primal Knowledge may make it with Strength."""
    from afterworlds.pipeline.rpg import hide

    where = f"{hide.HIDE}/hide_check"
    fact = hide.check_fact(index)
    if fact is None or fact.dc_value is None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where} is not typed with its line-of-sight qualifier",
        )
    return _Spec(
        identity=where,
        ability=AbilityScore.DEXTERITY,
        skill=Skill.STEALTH,
        dc=fact.dc_value,
        dc_source=where,
        proficiency="skill",
        contexts=_CHECK_CONTEXTS,
        alternative=rage.strength_option(character, Skill.STEALTH),
    )


def prepare(proposal: RollProposal, character: TurnCharacter) -> PreparedCheck:
    """Validate *proposal* and derive every input, or refuse (typed)."""
    operation = _operation(proposal)
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(operation, index)
    spec = _spec(operation, proposal, index, character)
    if spec.skill is Skill.PERCEPTION:
        from afterworlds.pipeline.rpg import vision  # #231 M2 everyday

        spec = replace(
            spec,
            unseen=vision.perception_sources(character, proposal.perception_sight),
        )
    if operation is Operation.INITIATIVE:
        # Persistent Rage's regain is offered when the roll is made.
        rage.initiative_preflight(character)
        from afterworlds.pipeline.rpg import metabolism  # #231 M2

        metabolism.preflight(character)
    if spec.alternative is not None and proposal.visibility is RollVisibility.HIDDEN:
        # Hidden: the standing preference picks the ability first, and only
        # that check is prepared; the unchosen path is never validated.
        assert spec.skill is not None  # only a skill check offers the option
        usual = SKILL_ABILITY[spec.skill]
        strength = spec.alternative if spec.ability is usual else spec.ability
        opted = spec.skill in (_state(character).primal_strength_skills or ())
        chosen = replace(spec, ability=strength if opted else usual, alternative=None)
        prepared = _prepared(
            operation,
            chosen,
            character,
            index,
            certificate,
            proposal.source_sight,
            proposal.aid_item_id,
        )
        return replace(prepared, preferred=chosen.ability)
    prepared = _prepared(
        operation,
        spec,
        character,
        index,
        certificate,
        proposal.source_sight,
        proposal.aid_item_id,
    )
    if spec.alternative is None:
        return prepared
    other = replace(spec, ability=spec.alternative, alternative=None)
    # shortcut: the named item must type something for each offered ability,
    # else the whole check refuses; offer only the aided path when play needs it.
    return replace(
        prepared,
        option=_prepared(
            operation,
            other,
            character,
            index,
            certificate,
            proposal.source_sight,
            proposal.aid_item_id,
        ),
    )


def initiative_check(
    character: TurnCharacter,
    certificate: Certificate,
    source_sight: Sequence[ConditionSourceSight] = (),
) -> PreparedCheck:
    """A character's Initiative roll when an encounter starts (issue #211
    M2): the unchanged Initiative procedure, certified under the encounter's
    *certificate*. *source_sight*: the start proposal's statements."""
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    return _prepared(
        Operation.INITIATIVE,
        _initiative_spec(index),
        character,
        index,
        certificate,
        source_sight,
    )


def initiative_contexts() -> frozenset[RollContext]:
    """The roll contexts a typed fact affecting Initiative names."""
    return _CHECK_CONTEXTS | {RollContext.INITIATIVE}


def contest_check(
    character: TurnCharacter,
    ability: AbilityScore,
    skill: Skill | None,
    certificate: Certificate,
    operation: Operation = Operation.CONTEST,
    source_sight: Sequence[ConditionSourceSight] = (),
) -> PreparedCheck:
    """A character's check in a generic contest (ADR-015b Group 17): the
    unchanged check procedure (ability modifier, skill proficiency and
    Expertise, the Proficiency Bonus band, Advantage/Disadvantage from
    recorded conditions, every contributor hold), with no target: the
    contest compares the totals. #231 M2: a grapple escape's check too
    (*operation*); *source_sight*: the proposal's statements."""
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    if rage.strength_option(character, skill) is not None:
        # shortcut: a contest's dice are drawn together, with no point to ask
        # the player's Primal Knowledge choice; offer it there when needed.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"a raging character's {skill} contest check offers a Primal "
            "Knowledge choice a contest cannot yet ask",
        )
    if skill is not None and SKILL_ABILITY[skill] is not ability:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{skill.value} is governed by {SKILL_ABILITY[skill].value}, not "
            f"{ability.value}",
        )
    spec = _Spec(
        identity=f"contest:{ability.value}" + (f"/{skill.value}" if skill else ""),
        ability=ability,
        skill=skill,
        dc=None,
        dc_source=None,
        proficiency="skill",
        contexts=_CHECK_CONTEXTS,
    )
    # #231 M2: a Help it uses is spent by the contest or escape that rolls it.
    return _prepared(operation, spec, character, index, certificate, source_sight)


def _beyond(
    spec: _Spec, initiative: bool, character: TurnCharacter, escaping: bool = False
) -> frozenset[str]:
    """Held check contributors whose own source text cannot reach this check
    (CRD Issue 15d, #231 M1 over-refusals): refusing them blocked unrelated
    play, Initiative above all. *escaping*: the check is a grapple escape's."""
    out = set()
    if spec.skill is None and spec.tool is None:
        # "an ability check that uses one of your skill or tool proficiencies"
        out.add(RELIABLE_TALENT)  # classes.md:7020
    if spec.skill is None:
        # "a skill proficiency you lack" (classes.md:856)
        out.add("classes.bard.jack_of_all_trades")
    if spec.ability is not AbilityScore.STRENGTH:
        # "your total for a Strength check" (classes.md:339); Large Form's
        # "Advantage on Strength checks" (character-origins.md:275)
        out |= {"classes.barbarian.indomitable_might", _LARGE_FORM}
    # "an ability check you make to end the Grappled condition"
    # (character-origins.md:277): only the escape's check ends it (#231 M2).
    if not escaping:
        out.add("character_origins.goliath/powerful_build")
    if not initiative and spec.skill is not Skill.ATHLETICS:
        # "Initiative rolls and Strength (Athletics) checks" (classes.md:4797)
        out.add("classes.fighter.champion.remarkable_athlete")
    if initiative:
        # Each triggers on a failed check or D20 Test (classes.md:1710, 4741,
        # 7050); an Initiative roll has no DC and cannot fail.
        out |= {
            "classes.bard.college_of_lore.peerless_skill",
            "classes.fighter.tactical_mind",
            "classes.rogue.stroke_of_luck",
        }
    if not any(e.form_record_key for e in character.stored.state.active_effects or ()):
        # Wild Shape changes checks only in an assumed form (classes.md:3454),
        # recorded as an active effect, which refuses on its own.
        out.add("classes.druid.wild_shape")
    return frozenset(out)


def _refuse_unmade_expertise(
    index: AuthorityIndex, state: Dnd5eCharacterState, skill: Skill
) -> None:
    """Refuse a *skill* check an unmade Expertise choice could double (#231
    AC2: a stored sheet's missing choice is asked for before the operation)."""
    for choice in open_choices(index, state):
        if choice.kind == EXPERTISE and any(
            getattr(o.grant, "skill", None) is skill for o in choice.options
        ):
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"{skill.value} check: {where(choice.source)} offers "
                f"{choice.remaining} Expertise choice(s) the sheet has not made, "
                f"and {skill.value} is one of them; make the choice on the sheet "
                "first",
            )


def _prepared(
    operation: Operation,
    spec: _Spec,
    character: TurnCharacter,
    index: AuthorityIndex,
    certificate: Certificate,
    source_sight: Sequence[ConditionSourceSight] = (),
    aid: UUID | None = None,
) -> PreparedCheck:
    ability, skill = spec.ability, spec.skill
    state = _state(character)
    initiative = operation is Operation.INITIATIVE
    feral = _feral_instinct(state, index) if initiative else None
    extra = INITIATIVE_CONTRIBUTORS if initiative else frozenset()
    if feral is not None:
        extra -= {FERAL_INSTINCT}
    from afterworlds.pipeline.rpg import alert  # #231 M2

    alerted = alert.executed(state, index) if initiative else None
    if alerted is not None:
        extra -= {alert.ALERT}
    athlete = _remarkable_athlete(state, index, initiative, ability, skill)
    executed = frozenset({REMARKABLE_ATHLETE}) if athlete else frozenset()
    if tactical.executed(operation, character):
        executed |= {tactical.TACTICAL_MIND}
    raging = rage.for_check(character, index, ability, spec.contexts)
    escaping = operation is Operation.ESCAPE_GRAPPLE
    built: tuple[frozenset[str], tuple[str, ...], dict[str, str]] = (
        frozenset(),
        (),
        {},
    )
    if escaping:
        from afterworlds.pipeline.rpg import grapple  # it imports this module

        built = grapple.escape_advantage(character)  # #231 M2: Powerful Build
    _refuse_contributors(
        character,
        state,
        index,
        ability,
        extra,
        raging,
        _beyond(spec, initiative, character, escaping) | executed | built[0],
    )
    bonuses, authorities = _order_bonus(state, index, ability, skill)
    advantage, disadvantage, exhausted = _advantage(
        character, index, ability, skill, spec.contexts, source_sight
    )
    if exhausted:
        bonuses = {**bonuses, "exhaustion": exhausted}
    armored, armor_relied = _armor(character, index, ability, skill)
    authorities = {**authorities, **armor_relied}
    disadvantage = (*disadvantage, *armored, *spec.unseen)
    for typed in (feral, athlete):
        if typed is not None:
            # Surprise's Disadvantage, if any, cancels it as usual.
            advantage = (*advantage, typed[0])
            authorities = {**authorities, **typed[1]}
    if raging is not None:
        advantage = (*advantage, *raging.advantage)
        authorities = {**authorities, **raging.authorities}
    large = species_traits.check_advantage(character, ability.value)
    if large is not None:
        advantage = (*advantage, large[0])
        authorities = {**authorities, **large[1]}
    advantage = (*advantage, *built[1])
    authorities = {**authorities, **built[2]}
    from afterworlds.pipeline.rpg import everyday

    helped = everyday.check_help(character, skill, spec.tool)
    if helped is not None:
        advantage = (*advantage, helped[0])
    if aid is not None:
        from afterworlds.pipeline.rpg import gear_aid  # #231 M2 gear

        edge, gear_bonus, gear_authority = gear_aid.check_aid(
            character, aid, ability, skill
        )
        if edge is not None:
            advantage = (*advantage, edge)
        bonuses = {**bonuses, **gear_bonus}
        authorities = {**authorities, **gear_authority}

    score, _ = ability_score(index, state, ability)
    ability_modifier = (score - 10) // 2
    level = sum(c.level for c in state.classes or ())
    if level < 1:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no level")
    multiplier, expertise = 0, None
    if spec.proficiency == "skill" and skill is not None:
        multiplier, expertise = skill_proficiency(index, state, skill)
        if multiplier == 1:
            _refuse_unmade_expertise(index, state, skill)
        applies = _skill_applies(index)
    elif spec.proficiency == "tool" and spec.tool is not None:
        multiplier = int(
            tool_proficiency(index, state, *spec.tool, variant=spec.tool_variant)
        )
        applies = _tool_applies(index)
    proficiency = 0
    if multiplier:
        if not applies:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{spec.proficiency} proficiency's application to ability checks "
                "is absent",
            )
        proficiency = proficiency_bonus(index, level) * multiplier
        # The grants that give it rest on their sources' subject-specific
        # authority, outside the operation's fingerprint: certify each.
        if spec.proficiency == "skill":
            sources = [
                g.source for g in state.skill_proficiencies or () if g.skill is skill
            ]
        else:
            assert spec.tool is not None
            sources = [
                g.source
                for g in state.tool_proficiencies or ()
                if (g.record_key, g.component_key) == spec.tool
                and spec.tool_variant in (None, g.variant)
            ]
        authorities = {
            **authorities,
            **{
                f"source:{s.record_key}": certify_template(index, s.record_key)
                for s in sources
            },
        }
    if alerted is not None:
        # Alert's Initiative Proficiency (feats.md:27): "can add", and it only
        # helps, so it is always added.
        proficiency = proficiency_bonus(index, level)
        authorities = {**authorities, **alerted}
    breakdown = {f"{ability.value}_modifier": ability_modifier}
    if proficiency:
        key = "expertise" if expertise else "proficiency_bonus"
        breakdown[key] = proficiency
    breakdown |= bonuses
    return PreparedCheck(
        operation=operation,
        identity=spec.identity,
        ability=ability,
        skill=skill,
        dc=spec.dc,
        dc_source=spec.dc_source,
        ability_modifier=ability_modifier,
        proficiency=proficiency,
        advantage_sources=advantage,
        disadvantage_sources=disadvantage,
        certificate=certificate,
        breakdown=breakdown,
        authorities=authorities,
        bonus=sum(bonuses.values()),
        help_used=helped[1] if helped is not None else None,
    )


def describe(prepared: PreparedCheck, roller: tuple[str, str]) -> RollRequest:
    """The check as a described roll (CRD Issue 15b)."""
    skill = prepared.skill
    label = _title(prepared.ability.value) + (
        f" ({_title(skill.value)}) check" if skill else " check"
    )
    return RollRequest(
        purpose=RollPurpose.SKILL_CHECK if skill else RollPurpose.ABILITY_CHECK,
        roller=roller,
        label=label,
        modifiers=tuple(
            (_title(key), value, prepared.certificate.operation.value)
            for key, value in prepared.breakdown.items()
        ),
        dc=prepared.dc,
        source_refs=tuple(
            r for r in (prepared.identity, prepared.dc_source) if r is not None
        ),
    )


def _title(key: str) -> str:
    return key.replace("_", " ").capitalize()


def roll(
    prepared: PreparedCheck,
    dice: DiceService,
    roller: tuple[str, str],
    *,
    offer: bool = True,
) -> RolledCheck:
    """Roll *prepared*. With a Primal Knowledge alternative, the player
    first chooses the ability (when *offer*); without a decision source the
    GameMaster's proposed ability stands. A hidden check never asks: ``prepare``
    already applied the player's standing preference for the skill (#231
    Owner ruling on hidden checks), so nothing reveals the check."""
    options: tuple[AbilityScore, ...] = ()
    chosen_by = None
    alternative = prepared.option
    usual = SKILL_ABILITY[prepared.skill] if prepared.skill else prepared.ability
    if prepared.preferred is not None:
        # Hidden: prepared with the standing preference alone; never asked.
        options, chosen_by = (usual, AbilityScore.STRENGTH), "standing_preference"
        prepared = replace(prepared, preferred=None)
    elif alternative is not None:
        options = (usual, AbilityScore.STRENGTH)
        by_ability = {prepared.ability: prepared, alternative.ability: alternative}
        choice = (
            decide(
                dice,
                DecisionRequest(
                    decider=roller,
                    prompt=(
                        f"Your Rage is active: make this {_title(usual.value)} "
                        f"check with {_title(usual.value)} or with Strength "
                        "(Primal Knowledge)?"
                    ),
                    options=tuple(
                        DecisionOption(a.value, _title(a.value), ()) for a in options
                    ),
                    source_refs=(f"{rage.PRIMAL_KNOWLEDGE}/primal_knowledge",),
                ),
            )
            if offer
            else None
        )
        chosen_by = "gamemaster" if choice is None else "player"
        if choice is not None:
            prepared = by_ability[AbilityScore(choice)]
        prepared = replace(prepared, option=None)
    result = request(dice, prepared.expression, describe(prepared, roller))
    return RolledCheck(
        prepared,
        result.raw_rolls,
        result.chosen,
        ability_options=options,
        ability_chosen_by=chosen_by,
        reaction_bonus=result.bonus,
    )
