"""Test builders for CRD Issue 2b state.

``real_index`` builds the exact effective authority of the committed accepted
successor offline (no database): the committed candidate with the empty
override set. Leaf order only orders governing prose, which validation does not
read, so a synthetic order is enough.

``complete_character`` builds a complete, valid character for any class and
level, deriving every structured requirement (usage counters, slot pools,
choice schemas) from the authority rather than restating it.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID

from afterworlds.ingestion.mechanical.oracle import (
    AcceptedInputs,
    candidate_from_accepted_inputs,
    committed_inputs_for,
)
from afterworlds.ingestion.mechanical.projection import identify_projection
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    CreatureSize,
    Currency,
    DieSize,
    MovementMode,
    Skill,
    WeaponCategory,
)
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    BaseArmorClass,
    ChoiceRecord,
    ClassLevel,
    ConditionInstance,
    CreatureState,
    DeathState,
    Dnd5eAbilityScores,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointDicePool,
    HitPoints,
    LanguageGrant,
    OptionChoice,
    OriginSelection,
    RecordChoice,
    RestAnchors,
    SavingThrowGrant,
    SenseGrant,
    SkillGrant,
    SlotLevel,
    SpeedGrant,
    SpellAccess,
    SpellSlotPool,
    ToolGrant,
    UsageCounter,
    VocabularyChoice,
    WeaponProficiencyGrant,
)
from afterworlds.models.dnd5e_vocabulary import Alignment, CreatureType, Language
from afterworlds.models.enums import (
    ConditionVisibility,
    OverrideOperationEnum,
    OverrideOriginEnum,
)
from afterworlds.models.rules_package import RulesPackageBinding
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.dnd5e_state.validation import KNOWN_COUNT_ENTITLEMENTS
from afterworlds.services.rules_authority.application import apply_override_set
from afterworlds.services.rules_authority.override_set import (
    EMPTY_OVERRIDE_SET_UUID,
    EffectiveOverrideEntry,
    EffectiveOverrideSet,
    override_set_identity,
)
from afterworlds.services.rules_authority.patches import (
    patch_from_payload,
    patch_payload,
)
from afterworlds.services.rules_authority.targets import (
    MechanicalTarget,
    MechanicalTargetKind,
)

PACKAGE = "1299484e-c72d-509b-bd8d-d0169ee1f8d2"
RELEASE = "5.2.1-corpus.8781d4e0-a3b"

#: (class record, a subclass catalogued under it, its Hit Die) for all twelve.
CLASSES: tuple[tuple[str, str, DieSize], ...] = (
    ("classes.barbarian", "classes.barbarian.path_of_the_berserker", DieSize.D12),
    ("classes.bard", "classes.bard.college_of_lore", DieSize.D8),
    ("classes.cleric", "classes.cleric.life_domain", DieSize.D8),
    ("classes.druid", "classes.druid.circle_of_the_land", DieSize.D8),
    ("classes.fighter", "classes.fighter.champion", DieSize.D10),
    ("classes.monk", "classes.monk.warrior_of_the_open_hand", DieSize.D8),
    ("classes.paladin", "classes.paladin.oath_of_devotion", DieSize.D10),
    ("classes.ranger", "classes.ranger.hunter", DieSize.D10),
    ("classes.rogue", "classes.rogue.thief", DieSize.D8),
    ("classes.sorcerer", "classes.sorcerer.draconic_sorcery", DieSize.D6),
    ("classes.warlock", "classes.warlock.fiend_patron", DieSize.D8),
    ("classes.wizard", "classes.wizard.evoker", DieSize.D6),
)

ELF = "character_origins.elf"
SAGE = "character_origins.sage"
#: The Sage's background increase ("Ability Scores: Constitution,
#: Intelligence, Wisdom"; +2/+1), recorded by every built character.
SAGE_INCREASE = tuple(
    AbilityAdjustment(
        ability=a,
        amount=n,
        source=GrantSource(record_key=SAGE, component_key="ability_scores"),
    )
    for a, n in ((AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
)


@lru_cache(maxsize=1)
def real_index() -> AuthorityIndex:
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    return index_for(inputs)


def index_for(
    inputs: AcceptedInputs, entries: tuple[EffectiveOverrideEntry, ...] = ()
) -> AuthorityIndex:
    """The effective index of *inputs* under its own derived projection and
    the override set of *entries* (empty by default)."""
    candidate = candidate_from_accepted_inputs(inputs)
    projection = identify_projection(candidate).projection_uuid
    binding = RulesPackageBinding(
        package_uuid=UUID(PACKAGE),
        release_version=RELEASE,
        mechanical_projection_uuid=UUID(projection),
        override_set_uuid=UUID(
            override_set_identity(entries) if entries else EMPTY_OVERRIDE_SET_UUID
        ),
    )
    leaves = {s.leaf_id: i for i, s in enumerate(candidate.classification.spans)}
    authority = apply_override_set(
        candidate,
        EffectiveOverrideSet(PACKAGE, RELEASE, entries),
        binding,
        leaf_order=leaves,
    )
    return AuthorityIndex.from_authority(authority)


#: The Owner-accepted S1 contest supplement (ADR-015b Group 17), at its
#: accepted digest. Read-only; applied only in memory, never to a store.
S1_PATH = (
    Path(__file__).parents[3]
    / ".claude/review-notes/issue-15b-contest-authority/supplement-s1/s1.json"
)
S1_SHA256 = "c232a7863d3a31144ebb7fcdd2f7af6591b68b4f3cb096bf65ad6e6d3372c64a"  # noqa: E501  # pragma: allowlist secret


def s1_entry(**payload_changes: object) -> EffectiveOverrideEntry:
    """S1's override entry exactly as accepted; *payload_changes* alter the
    authored component's text, to model a changed supplement."""
    data = S1_PATH.read_bytes()
    assert hashlib.sha256(data).hexdigest() == S1_SHA256, "S1 is not the accepted one"
    override = json.loads(data)["override"]
    if payload_changes:
        override = copy.deepcopy(override)
        override["payload"] = _changed(override["payload"], payload_changes)
    target = MechanicalTarget(
        kind=MechanicalTargetKind(override["target"]["kind"]),
        record_key=override["target"]["record_key"],
    )
    operation = OverrideOperationEnum(override["operation"])
    patch = patch_from_payload(override["payload"], operation=operation, target=target)
    return EffectiveOverrideEntry(
        override_id=str(override["override_id"]),
        origin=OverrideOriginEnum(override["origin"]),
        target=target,
        operation=operation,
        precedence=int(override["precedence"]),
        apply_order=0,
        is_enabled=bool(override["is_enabled"]),
        payload=patch_payload(patch),
    )


def _changed(payload: object, changes: dict[str, object]) -> object:
    """*payload* with every string value under a key in *changes* replaced."""
    if isinstance(payload, dict):
        return {
            k: (
                changes[k]
                if k in changes and isinstance(v, str)
                else _changed(v, changes)
            )
            for k, v in payload.items()
        }
    if isinstance(payload, list):
        return [_changed(v, changes) for v in payload]
    return payload


@lru_cache(maxsize=1)
def s1_index() -> AuthorityIndex:
    """The certified release with the accepted S1 supplement applied, in
    memory (ADR-015b Group 17: S1 is never activated in a store here)."""
    inputs = committed_inputs_for(PACKAGE, RELEASE)
    assert inputs is not None
    return index_for(inputs, (s1_entry(),))


def choice(
    index: AuthorityIndex,
    choice_id: str,
    record: str,
    component: str,
    *selected: RecordChoice | OptionChoice | VocabularyChoice,
) -> ChoiceRecord:
    found = index.component(record, component)
    assert found is not None, (record, component)
    return ChoiceRecord(
        choice_id=choice_id,
        source=GrantSource(record_key=record, component_key=component),
        schema_id=component_schema_id(found),
        selected=selected,
    )


def counters_for(
    index: AuthorityIndex, class_key: str, level: int
) -> tuple[UsageCounter, ...]:
    best: dict[str, tuple[int, int]] = {}
    for e in index.progression(class_key):
        due = (
            e.quantity
            and e.level <= level
            and e.entitlement_key not in KNOWN_COUNT_ENTITLEMENTS
        )
        newer = e.entitlement_key not in best or e.level > best[e.entitlement_key][0]
        if due and newer:
            best[e.entitlement_key] = (e.level, e.quantity)
    return tuple(
        UsageCounter(
            counter_id=f"{class_key}:{key}",
            source=GrantSource(record_key=class_key),
            entitlement_key=key,
            maximum=quantity,
            expended=0,
        )
        for key, (_, quantity) in sorted(best.items())
    )


def slots_for(
    index: AuthorityIndex, class_key: str, level: int
) -> tuple[SpellSlotPool, ...]:
    rows = [r for r in index.slot_progression(class_key) if r.character_level == level]
    if not rows:
        return ()
    pool_id = (
        "pact_magic" if class_key == "classes.warlock" else f"{class_key}:spellcasting"
    )
    return (
        SpellSlotPool(
            pool_id=pool_id,
            source=GrantSource(record_key=class_key),
            levels=tuple(
                SlotLevel(level=r.slot_level, total=r.slots, expended=0)
                for r in sorted(rows, key=lambda r: r.slot_level)
            ),
        ),
    )


def complete_character(
    index: AuthorityIndex,
    class_key: str = "classes.wizard",
    level: int = 1,
    *,
    subclass: str | None = None,
    hit_die: DieSize = DieSize.D6,
) -> Dnd5eCharacterState:
    """A complete, valid character of one class at *level*."""
    elf_source = GrantSource(record_key=ELF, component_key="darkvision")
    sage = GrantSource(record_key=SAGE, component_key="skill_proficiencies")
    pools = slots_for(index, class_key, level)
    return Dnd5eCharacterState(
        alignment=Alignment.NEUTRAL_GOOD,
        species=OriginSelection(record_key=ELF, choice_ids=("elf-lineage",)),
        background=OriginSelection(record_key=SAGE),
        classes=(
            ClassLevel(
                class_record_key=class_key,
                level=level,
                subclass_record_key=subclass,
                hit_die=hit_die,
            ),
        ),
        level_history=(class_key,) * level,
        experience_points=0,
        # Base scores before the Sage's increase (+2 Intelligence, +1 Wisdom,
        # ``SAGE_INCREASE``): totals stay 8/14/13/15/12/10.
        ability_scores=Dnd5eAbilityScores(
            strength=8,
            dexterity=14,
            constitution=13,
            intelligence=13,
            wisdom=11,
            charisma=10,
        ),
        ability_adjustments=SAGE_INCREASE,
        choices=(
            choice(
                index,
                "elf-lineage",
                ELF,
                "elven_lineage",
                VocabularyChoice(vocabulary="elven_lineage", value="high_elf"),
                VocabularyChoice(vocabulary="ability", value="intelligence"),
            ),
        ),
        skill_proficiencies=(
            SkillGrant(skill=Skill.ARCANA, expertise=False, source=sage),
            SkillGrant(skill=Skill.HISTORY, expertise=False, source=sage),
        ),
        saving_throw_proficiencies=(
            SavingThrowGrant(
                ability=AbilityScore.INTELLIGENCE,
                source=GrantSource(record_key=class_key, component_key="core_traits"),
            ),
        ),
        weapon_proficiencies=(
            WeaponProficiencyGrant(
                category=WeaponCategory.SIMPLE,
                source=GrantSource(record_key=class_key, component_key="core_traits"),
            ),
        ),
        armor_training=(),
        tool_proficiencies=(),
        languages=(
            LanguageGrant(
                language=Language.COMMON,
                source=GrantSource(record_key="character_creation.character_creation"),
            ),
            LanguageGrant(language=Language.ELVISH, source=GrantSource(record_key=ELF)),
        ),
        feats=(
            FeatSelection(
                feat_record_key="feats.magic_initiate",
                source=GrantSource(record_key=SAGE, component_key="feat"),
            ),
        ),
        size=CreatureSize.MEDIUM,
        creature_type=CreatureType.HUMANOID,
        speeds=(
            SpeedGrant(
                mode=MovementMode.WALK,
                feet=30,
                source=GrantSource(record_key=ELF, component_key="speed"),
            ),
        ),
        senses=(
            SenseGrant(
                sense_record_key="glossary.darkvision", range_feet=60, source=elf_source
            ),
        ),
        damage_responses=(),
        condition_immunities=(),
        hit_points=HitPoints(current=7, maximum=7, temporary=0),
        hit_point_dice=(HitPointDicePool(die=hit_die, total=level, expended=0),),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        heroic_inspiration=False,
        conditions=(),
        active_effects=(),
        usage_counters=counters_for(index, class_key, level),
        spell_slot_pools=pools or None,
        spell_access=(
            (
                SpellAccess(
                    pool_id=f"{class_key}:spells",
                    spell_record_key="spells.fire_bolt",
                    mode="cantrip_known",
                    source=GrantSource(record_key=class_key),
                ),
            )
            if pools or _casts(index, class_key, level)
            else None
        ),
        currency={Currency.GP: 15},
        rest_anchors=RestAnchors(),
        base_armor_class=BaseArmorClass(),  # recorded: the default calculation
        hazards=(),
    )


def with_totals(state: Dnd5eCharacterState, **totals: int) -> Dnd5eCharacterState:
    """*state* with each named ability's total (base plus its recorded
    increases, e.g. the Sage's) set to the given value by moving the base."""
    scores = state.ability_scores
    assert scores is not None
    raised = {
        name: total
        - sum(
            a.amount for a in state.ability_adjustments or () if a.ability.value == name
        )
        for name, total in totals.items()
    }
    return state.model_copy(update={"ability_scores": scores.model_copy(update=raised)})


def with_legal_grants(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Dnd5eCharacterState:
    """*state* with the proficiency and training cohort its sources state:
    grants its sources do not entitle dropped, missing fixed grants added,
    and each open choice filled with the first options (by value) that give
    the character something it does not have yet. Built from the bound
    facts, so it is checked independently by the SRD tables in
    ``tests/pipeline/rpg/test_proficiency_legality.py``."""
    from afterworlds.pipeline.rpg import grants
    from afterworlds.pipeline.rpg import proficiency_legality as pl
    from afterworlds.services.dnd5e_state.validation import tool_variants

    bad = {id(g) for g, _ in pl.report(index, state).invented if g is not None}
    state = state.model_copy(
        update={
            name: tuple(g for g in getattr(state, name) or () if id(g) not in bad)
            for name in pl.GRANT_FIELDS
        }
    )
    state, _ = pl.repaired(index, state)
    classes = grants._classes(state)
    have = {(g.skill, g.expertise) for g in state.skill_proficiencies or ()}
    added: list[pl.Grant] = []

    def made(field: str, source: GrantSource) -> int:
        return sum(
            1
            for g in getattr(state, field) or ()
            if not g.expertise
            and (g.source.record_key, g.source.component_key)
            == (source.record_key, source.component_key)
        )

    expertise: set[GrantSource] = set()
    for source, fact, times in pl._held_facts(index, state, classes):
        for (_, _, kind), count in pl._choices(source, fact, times):
            if kind == pl.EXPERTISE:
                # Made last (below): it rests on the proficiencies chosen here.
                expertise.add(source)
                continue
            if kind == pl.LANGUAGE:
                continue  # made last (below), from what the sheet offers
            # Only what is still open: choices already recorded stay.
            count -= made(
                "tool_proficiencies" if "tool" in kind else "skill_proficiencies",
                source,
            )
            if count <= 0:
                continue
            if "tool" in kind:
                selectors = getattr(fact, "options", None) or fact.tool_choice.options  # type: ignore[attr-defined]
                ref = next(s.tool_variants_of for s in selectors if s.tool_variants_of)
                variants = sorted(
                    tool_variants(index, ref.record_key, ref.component_key)
                )
                added += [
                    ToolGrant(
                        record_key=ref.record_key,
                        component_key=ref.component_key,
                        expertise=False,
                        source=source,
                        variant=v,
                    )
                    for v in variants[:count]
                ]
                continue
            options = grants._skill_options(
                index,
                fact.from_skills,  # type: ignore[attr-defined]
                fact.from_reference,  # type: ignore[attr-defined]
            )
            for skill in sorted(o for o in options if (o, False) not in have)[:count]:
                have.add((skill, False))
                added.append(SkillGrant(skill=skill, expertise=False, source=source))
    state = with_expertise(index, pl.with_grants(state, tuple(added)), expertise)
    return with_mastery(index, with_languages(index, state))


def with_languages(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Dnd5eCharacterState:
    """*state* with each open class language choice (Thieves' Cant, Deft
    Explorer) made with its first offered languages (by value), one choice at
    a time so two never take the same language."""
    from afterworlds.pipeline.rpg import proficiency_legality as pl

    for _ in range(8):  # one pass per language choice; bounded
        choice = next(
            (
                c
                for c in pl.open_choices(index, state)
                if c.kind == pl.LANGUAGE and c.options
            ),
            None,
        )
        if choice is None:
            return state
        picks = sorted(choice.options, key=lambda o: o.grant.language.value)  # type: ignore[union-attr]
        state = pl.with_grants(state, tuple(o.grant for o in picks[: choice.remaining]))
    return state


def with_mastery(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Dnd5eCharacterState:
    """*state* with each open Weapon Mastery choice made with its first
    offered kinds (by key), after the proficiencies it may rest on."""
    from afterworlds.pipeline.rpg import mastery_legality as ml

    picks = tuple(
        o.key
        for c in ml.choices(index, state)
        for o in sorted(c.options, key=lambda o: o.key)[: c.remaining]
    )
    return ml.edited(index, state, picks, ())[0]


def with_feat_picks(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> Dnd5eCharacterState:
    """*state* with each open feat choice (a class's Ability Score
    Improvement, Human Versatile) taken with its first offered feat (by key:
    Ability Score Improvement), through the sheet's pick path, then each
    open increase with its first legal option (by key) that leaves
    Constitution alone, so the builder's maximum stands. Opt-in, for setup
    tests: setup asks both before Accept (asi30)."""
    from afterworlds.pipeline.rpg import feat_legality as fl

    for _ in range(40):  # one feat or increase per pass; bounded
        choices = fl.choices(index, state)
        feat = next(
            (
                min(o.key for o in c.options)
                for c in choices
                if c.kind == "feat" and c.options
            ),
            None,
        )
        if feat is not None:
            state = fl.edited(index, state, (feat,), ())[0]
            continue
        trials = (
            fl.edited(index, state, (o.key,), ())[0]
            for c in [c for c in choices if c.kind != "feat"][:1]
            for o in sorted(c.options, key=lambda o: o.key)
            if "constitution" not in o.key
        )
        raised = next((t for t in trials if not fl.blocking(index, t)), None)
        if raised is None:
            return state
        state = raised
    return state


def with_expertise(
    index: AuthorityIndex,
    state: Dnd5eCharacterState,
    sources: set[GrantSource] | None = None,
) -> Dnd5eCharacterState:
    """*state* with each open Expertise choice (of *sources*, or every one)
    made with its first offered skills (by value), one choice at a time so
    two sources never take the same skill."""
    from afterworlds.pipeline.rpg import proficiency_legality as pl

    for _ in range(8):  # one pass per Expertise source; bounded
        choice = next(
            (
                c
                for c in pl.open_choices(index, state)
                if c.kind == pl.EXPERTISE
                and c.options
                and (sources is None or c.source in sources)
            ),
            None,
        )
        if choice is None:
            return state
        picks = sorted(choice.options, key=lambda o: o.grant.skill.value)  # type: ignore[union-attr]
        state = pl.with_grants(state, tuple(o.grant for o in picks[: choice.remaining]))
    return state


def legal_character(
    index: AuthorityIndex,
    class_key: str = "classes.wizard",
    level: int = 1,
    **kw: object,
) -> Dnd5eCharacterState:
    """:func:`complete_character` with its legal proficiency cohort."""
    return with_legal_grants(index, complete_character(index, class_key, level, **kw))  # type: ignore[arg-type]


def rebackgrounded(
    index: AuthorityIndex, state: Dnd5eCharacterState, background: str
) -> Dnd5eCharacterState:
    """*state* with *background* in place of its own, the old background's
    fixed feat replaced by the new one's (``FeatGrantFact``) and its increase
    by the new one's (+2 and +1 to the two listed abilities with the highest
    totals), base scores moved so every total stays the same."""
    from afterworlds.ingestion.mechanical.representation import (
        AbilityIncreaseChoiceFact,
        FeatGrantFact,
    )

    old = state.background.record_key if state.background is not None else None
    record = index.record(background)
    components = record.components if record is not None else ()
    granted = tuple(
        FeatSelection(
            feat_record_key=f.fact.feat,
            source=GrantSource(record_key=background, component_key=c.semantic_key),
        )
        for c in components
        for f in c.facts
        if isinstance(f.fact, FeatGrantFact)
    )
    adjustments = state.ability_adjustments or ()
    scores = state.ability_scores
    if scores is not None:
        totals = scores.model_dump()
        for a in adjustments:
            totals[a.ability.value] += a.amount
        increase: list[AbilityAdjustment] = []
        for c in components:
            for f in c.facts:
                if isinstance(f.fact, AbilityIncreaseChoiceFact):
                    ranked = sorted(f.fact.abilities, key=lambda a: -totals[a.value])
                    increase += [
                        AbilityAdjustment(
                            ability=a,
                            amount=n,
                            source=GrantSource(
                                record_key=background, component_key=c.semantic_key
                            ),
                        )
                        for a, n in zip(ranked, (2, 1), strict=False)
                    ]
        kept = tuple(a for a in adjustments if a.source.record_key != old)
        for a in (*kept, *increase):
            totals[a.ability.value] -= a.amount
        state = state.model_copy(
            update={
                "ability_scores": Dnd5eAbilityScores(**totals),
                "ability_adjustments": (*kept, *increase),
            }
        )
    return state.model_copy(
        update={
            "background": OriginSelection(record_key=background),
            "feats": (
                *(f for f in state.feats or () if f.source.record_key != old),
                *granted,
            ),
        }
    )


def other_choices(choices: Iterable[Any]) -> list[Any]:
    """A view's grant choices without the feat and ability score increase
    choices (``feat_legality``), e.g. a level 4 Ability Score Improvement
    the builders leave open; ``test_m1_feat_legality`` covers those."""
    return [
        c
        for c in choices
        if not any(o.key.startswith("feat_legality:") for o in c.options)
    ]


def _casts(index: AuthorityIndex, class_key: str, level: int) -> bool:
    return any(
        e.entitlement_key in {"cantrips", "prepared_spells"}
        and e.quantity
        and e.level <= level
        for e in index.progression(class_key)
    )


def cat(**updates: object) -> CreatureState:
    base = CreatureState(
        template_record_key="animals.cat",
        hit_points=HitPoints(current=2, maximum=2, temporary=0),
        conditions=(),
        active_effects=(),
        hazards=(),
    )
    return base.model_copy(update=updates)


def prone(instance_id: str = "c1") -> ConditionInstance:
    return ConditionInstance(
        instance_id=instance_id,
        condition=ConditionKind.PRONE,
        visibility=ConditionVisibility.VISIBLE,
    )
