"""Saving throws a subject makes against a typed DC — CRD Issue 15c.

A save is never an operation of its own: it is made against a DC that a
causing effect fixes (a mastery's typed DC, a creature save effect's printed
DC), and that operation certifies :data:`SAVE_PROCEDURE` with its own. Every
number is derived from the saver's own exact binding and state before any die
is rolled; anything that could change the save and is not executed refuses.

* a character: ability modifier from validated scores; the Proficiency Bonus
  when a validated grant gives the save (``play.proficiency/
  saving_throw_proficiency``); Disadvantage on Strength and Dexterity saves in
  armor it lacks training with (``equipment.armor``); while raging, Rage's
  typed Advantage on Strength saves (C17; untyped, a Rage refuses the save);
  Danger Sense's Advantage on Dexterity saves unless Incapacitated, once a
  binding types it (CRD Issue 15d; untyped, it refuses the save);
* a creature: its template's printed saving-throw column (the Mummy's Wisdom
  ``+3`` is not derivable from its score, so no other column substitutes);
* both: Advantage/Disadvantage and automatic failure from typed facts of the
  saver's recorded conditions (Paralyzed, Petrified, Stunned and Unconscious
  fail Strength and Dexterity saves; Restrained has Disadvantage on Dexterity
  saves).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AdvantageFact,
    AdvantageState,
    Applicability,
    ApplicabilityKind,
    ArmorTrainingPenaltyFact,
    AutomaticOutcome,
    AutomaticOutcomeFact,
    ConditionKind,
    ConditionSaveAdvantageFact,
    CreatureAbilityScoreFact,
    CreatureRollModifierFact,
    CreatureSaveOverrideFact,
    ProficiencyApplicationFact,
    ProficiencyKind,
    RecordKind,
    RollActor,
    RollContext,
    RollSpec,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.pipeline.rpg import prose_holds, rage, rerolls
from afterworlds.pipeline.rpg.capability import (
    SAVE_PROCEDURE,
    AdjudicationRefusal,
    RefusalKind,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import d20_reduction, effective
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import DiceService, RollRequest, request
from afterworlds.pipeline.rpg.grants import (
    gained_by,
    refuse_unchosen_subclass,
)
from afterworlds.pipeline.rpg.mastery import other_effects
from afterworlds.pipeline.rpg.open_increases import ability_score
from afterworlds.pipeline.rpg.proficiency_legality import save_proficiency
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)

__all__ = [
    "DANGER_SENSE",
    "SAVE_CONTRIBUTORS",
    "SAVE_CONTRIBUTING_TRAITS",
    "SAVE_PROCEDURE",
    "PreparedSave",
    "RolledSave",
    "condition_modifiers",
    "gained_by",
    "prepare",
    "refuse_contributors",
    "roll",
]


#: Class features and feats that change their holder's own saving throws or
#: their outcome, read entry by entry from a phrase scan of the pinned source
#: (``classes.md`` and ``feats.md``, "saving throw" and "D20 Test" language;
#: ``saves/save-contributor-scan.md`` in the 15c review notes). Reactive
#: choices after a failed save (Indomitable, Disciplined Survivor's reroll,
#: Dark One's Own Luck) belong to the saver and are refused, not skipped.
#:
#: Each is mapped to when it is relevant, as its entry states: the save's
#: abilities, or the conditions the causing effect imposes (Fey Ancestry is
#: *"saving throws you make to avoid or end the Charmed condition"*). ``None``
#: means any save. A contributor is refused only when relevant. Death-save and
#: zero-HP features (Survivor, Relentless Rage) are their own operations'.
_Relevance = tuple[frozenset[AbilityScore] | None, frozenset[ConditionKind] | None]
_ANY: _Relevance = (None, None)
_DEX: _Relevance = (frozenset({AbilityScore.DEXTERITY}), None)


def _avoiding(condition: ConditionKind) -> _Relevance:
    return (None, frozenset({condition}))


SAVE_CONTRIBUTORS: dict[str, _Relevance] = {
    "classes.barbarian.danger_sense": _DEX,
    "classes.fighter.indomitable": _ANY,
    "classes.monk.evasion": _DEX,
    "classes.monk.disciplined_survivor": _ANY,
    "classes.paladin.aura_of_protection": _ANY,
    "classes.paladin.aura_of_courage": _avoiding(ConditionKind.FRIGHTENED),
    "classes.paladin.oath_of_devotion.aura_of_devotion": _avoiding(
        ConditionKind.CHARMED
    ),
    "classes.paladin.oath_of_devotion.holy_nimbus": _ANY,
    "classes.rogue.evasion": _DEX,
    "classes.warlock.fiend_patron.dark_ones_own_luck": _ANY,
    "feats.boon_of_fate": _ANY,
    # CRD Issue 15d AC1 (#231 M1): a failed D20 Test may become a 20
    # (classes.md:7050); a Strength save's total may become the Strength score
    # (:339); Immunity to Charmed and Frightened while raging (:361).
    "classes.rogue.stroke_of_luck": _ANY,
    "classes.barbarian.indomitable_might": (frozenset({AbilityScore.STRENGTH}), None),
    "classes.barbarian.path_of_the_berserker.mindless_rage": (
        None,
        frozenset({ConditionKind.CHARMED, ConditionKind.FRIGHTENED}),
    ),
}
#: Contributors held only while their holder's Rage stands.
_WHILE_RAGING = frozenset({"classes.barbarian.path_of_the_berserker.mindless_rage"})
#: Contributors their own text switches off while the saver is Incapacitated
#: (#231 M1): the Paladin's auras ("inactive", classes.md:5623) and Evasion
#: (:5135, :7016). A dying saver is Unconscious, so Incapacitated.
_OFF_WHILE_INCAPACITATED = frozenset(
    {
        "classes.paladin.aura_of_protection",
        "classes.paladin.aura_of_courage",
        "classes.paladin.oath_of_devotion.aura_of_devotion",
        "classes.monk.evasion",
        "classes.rogue.evasion",
    }
)
SAVE_CONTRIBUTING_TRAITS: dict[tuple[str, str], _Relevance] = {
    ("character_origins.dwarf", "dwarven_resilience"): _avoiding(
        ConditionKind.POISONED
    ),
    ("character_origins.elf", "fey_ancestry"): _avoiding(ConditionKind.CHARMED),
    ("character_origins.gnome", "gnomish_cunning"): (
        frozenset(
            {AbilityScore.INTELLIGENCE, AbilityScore.WISDOM, AbilityScore.CHARISMA}
        ),
        None,
    ),
    ("character_origins.halfling", "brave"): _avoiding(ConditionKind.FRIGHTENED),
    ("character_origins.halfling", "luck"): _ANY,
}


DANGER_SENSE = "classes.barbarian.danger_sense"
_DANGER_SENSE_ADVANTAGE = AdvantageFact(
    state=AdvantageState.ADVANTAGE,
    roll=RollSpec(
        actor=RollActor.SUBJECT,
        context=RollContext.SAVING_THROW,
        ability=AbilityScore.DEXTERITY,
    ),
)
_UNLESS_INCAPACITATED = Applicability(
    kind=ApplicabilityKind.CONDITION_STATE,
    condition=ConditionKind.INCAPACITATED,
    negated=True,
)


def _danger_sense(
    character: TurnCharacter, index: AuthorityIndex, ability: AbilityScore
) -> tuple[tuple[str, ...], dict[str, str]] | None:
    """Danger Sense on this save of a holder (CRD Issue 15d): *"Advantage on
    Dexterity saving throws unless you have the Incapacitated condition"*.

    ``None`` when not held (by progression) or untyped: its contributor hold
    then refuses as before. Typed other than one unqualified Advantage on
    the holder's own Dexterity saves applying unless Incapacitated, it
    refuses. Otherwise the Advantage source (none while Incapacitated,
    recorded or implied) and the feature's certified digest, which refuses
    an override."""
    if ability is not AbilityScore.DEXTERITY or DANGER_SENSE not in _held_keys(
        character, index, frozenset()
    ):
        return None
    component = index.component(DANGER_SENSE, "danger_sense")
    if component is None or not component.facts:
        return None
    if component.applies_when != _UNLESS_INCAPACITATED or [
        (f.fact, f.qualifier) for f in component.facts
    ] != [(_DANGER_SENSE_ADVANTAGE, None)]:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{DANGER_SENSE}/danger_sense is typed in a shape this save does "
            "not execute",
        )
    authorities = {f"feature:{DANGER_SENSE}": certify_template(index, DANGER_SENSE)}
    if any(
        e.condition is ConditionKind.INCAPACITATED for e in effective(character, index)
    ):
        return (), authorities
    return (f"{DANGER_SENSE}/danger_sense",), authorities


def _condition_saves(
    character: TurnCharacter,
    index: AuthorityIndex,
    imposes: frozenset[ConditionKind],
    ability: AbilityScore | None = None,
) -> tuple[frozenset[tuple[str, str]], list[str], list[str], dict[str, str]]:
    """The C22 typed ``condition_save_advantage`` of *character*'s species
    traits on a save that avoids one of *imposes* (Dwarven Resilience:
    *"Advantage on saving throws you make to avoid or end the Poisoned
    condition"*, #231 M1): the traits executed, the Advantage and
    Disadvantage sources, and the certified digests of the traits this save
    rests on (each that applies, or whose contributor hold, for *ability*
    and *imposes*, its execution lifts). A plain save ``advantage`` fact of
    the holder's (Gnomish Cunning's Intelligence, Wisdom and Charisma saves,
    #231 M2) applies to its ability. A trait typed with a qualifier or
    condition, or a save Advantage of another shape, stays held (it refuses
    as before)."""
    species = character.stored.state.species
    record = index.record(species.record_key) if species is not None else None
    executed: set[tuple[str, str]] = set()
    advantage: list[str] = []
    disadvantage: list[str] = []
    for component in record.components if record is not None else ():
        typed = [
            ef
            for ef in component.facts
            if isinstance(ef.fact, ConditionSaveAdvantageFact)
        ]
        # #231 M2: a plain save Advantage (Gnomish Cunning, :245).
        saving = [
            ef
            for ef in component.facts
            if isinstance(ef.fact, AdvantageFact)
            and ef.fact.roll.context in _SAVE_CONTEXTS
        ]
        if not (typed or saving) or component.applies_when is not None:
            continue
        if any(ef.qualifier is not None for ef in typed + saving) or not all(
            _plain_save(ef.fact) for ef in saving
        ):
            continue
        assert species is not None
        executed.add((species.record_key, component.semantic_key))
        where = f"{species.record_key}/{component.semantic_key}"
        for ef in typed + saving:
            fact = ef.fact
            if isinstance(fact, ConditionSaveAdvantageFact):
                if fact.condition not in imposes:
                    continue
            else:
                assert isinstance(fact, AdvantageFact)
                if fact.roll.ability not in (None, ability):
                    continue
            if fact.state is AdvantageState.ADVANTAGE:
                advantage.append(where)
            else:
                disadvantage.append(where)
    applied = {w.split("/")[0] for w in advantage + disadvantage}
    rests_on = {
        k
        for k, trait in executed
        if k in applied
        or (
            (k, trait) in SAVE_CONTRIBUTING_TRAITS
            and _relevant(SAVE_CONTRIBUTING_TRAITS[(k, trait)], ability, imposes)
        )
    }
    authorities = {f"source:{k}": certify_template(index, k) for k in sorted(rests_on)}
    return frozenset(executed), advantage, disadvantage, authorities


def _plain_save(fact: object) -> bool:
    """The holder's own saving-throw Advantage or Disadvantage, unlimited and
    unconditioned: anything else on the trait keeps it held."""
    return (
        isinstance(fact, AdvantageFact)
        and fact.roll.actor is RollActor.SUBJECT
        and fact.roll.context is RollContext.SAVING_THROW
        and fact.roll.skill is None
        and fact.use_limit is None
        and not fact.requires_proficiencies
        and fact.attack_ability is None
        and fact.to_end_condition is None
    )


def _relevant(
    relevance: _Relevance,
    ability: AbilityScore | None,
    imposes: frozenset[ConditionKind],
) -> bool:
    abilities, conditions = relevance
    if abilities is not None and ability not in abilities:
        return False
    return conditions is None or bool(conditions & imposes)


_PB = ("play.proficiency.proficiency_bonus", "proficiency_bonus_bands")
_SAVE_CONTEXTS = (RollContext.SAVING_THROW, RollContext.D20_TEST)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class PreparedSave:
    """A fully derived save: every input fixed, no die rolled yet."""

    subject_kind: str
    subject_id: str
    ability: AbilityScore
    dc: int
    dc_source: str
    modifier: int
    advantage_sources: tuple[str, ...]
    disadvantage_sources: tuple[str, ...]
    #: Typed automatic failures; when present, no die is rolled.
    automatic_failure: tuple[str, ...]
    breakdown: dict[str, int] = field(default_factory=dict)
    #: Certified digests of the sources of the saving-throw proficiency and
    #: worn-armor training grants the save uses (subject-specific, outside
    #: any fingerprint).
    authorities: dict[str, str] = field(default_factory=dict)

    @property
    def expression(self) -> str:
        adv, dis = bool(self.advantage_sources), bool(self.disadvantage_sources)
        if adv and not dis:
            return "2d20kh1"
        if dis and not adv:
            return "2d20kl1"
        return "1d20"


@dataclass(frozen=True)
class RolledSave:
    prepared: PreparedSave
    raw_rolls: tuple[int, ...]
    chosen: int | None
    #: Added by a post-roll Reaction (#231 M1, :mod:`.reaction_choices`).
    reaction_bonus: int = 0

    @property
    def total(self) -> int | None:
        if self.chosen is None:
            return None
        return self.chosen + self.prepared.modifier + self.reaction_bonus

    @property
    def succeeded(self) -> bool:
        total = self.total
        return total is not None and total >= self.prepared.dc

    def provenance(self) -> dict[str, object]:
        p = self.prepared
        # Only saves that rest on such sources carry the key.
        authorities = {"authorities": p.authorities} if p.authorities else {}
        return {
            **authorities,
            "subject_kind": p.subject_kind,
            "subject_id": p.subject_id,
            "ability": p.ability.value,
            "dc": p.dc,
            "dc_source": p.dc_source,
            "modifier": p.modifier,
            "breakdown": p.breakdown,
            "raw_rolls": list(self.raw_rolls),
            "total": self.total,
            "outcome": "success" if self.succeeded else "failure",
            "advantage_sources": list(p.advantage_sources),
            "disadvantage_sources": list(p.disadvantage_sources),
            "automatic_failure": list(p.automatic_failure),
        }

    def provenance_json(self) -> str:
        return json.dumps(self.provenance(), sort_keys=True)


def condition_modifiers(
    subject: TurnSubject, index: AuthorityIndex, ability: AbilityScore | None
) -> tuple[list[str], list[str], list[str], int]:
    """Advantage, Disadvantage and automatic-failure sources the saver's
    recorded and implied conditions give a save of *ability* (``None``: a save
    that names no ability, such as a death save), and Exhaustion's reduction
    of the roll (:func:`.conditions.d20_reduction`)."""
    advantage: list[str] = []
    disadvantage: list[str] = []
    failure: list[str] = []
    # Recorded and implied conditions (Unconscious gives Incapacitated).
    found = effective(subject, index)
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
                spec = fact.roll
                if (
                    spec.actor is not RollActor.SUBJECT
                    or spec.context not in _SAVE_CONTEXTS
                    or spec.ability not in (None, ability)
                ):
                    continue
                where = f"{record.semantic_key}/{component.semantic_key}"
                if (
                    component.handling is not ComponentHandling.STRUCTURED
                    or component.applies_when is not None
                    or ef.qualifier is not None
                ):
                    raise _refuse(
                        RefusalKind.UNSUPPORTED_CAPABILITY,
                        f"{where} can affect this save under circumstances that "
                        "need judgement and is not executable here",
                    )
                if isinstance(fact, AutomaticOutcomeFact):
                    if fact.outcome is not AutomaticOutcome.FAILURE:
                        raise _refuse(
                            RefusalKind.UNSUPPORTED_CAPABILITY,
                            f"{where}: automatic {fact.outcome.value}",
                        )
                    failure.append(where)
                elif fact.state is AdvantageState.ADVANTAGE:
                    advantage.append(where)
                else:
                    disadvantage.append(where)
    return advantage, disadvantage, failure, reduction


def _held_keys(
    character: TurnCharacter, index: AuthorityIndex, extra: frozenset[str]
) -> set[str]:
    state = character.stored.state
    held = {f.feat_record_key for f in state.feats or ()}
    for cl in state.classes or ():
        held |= {
            e.entitlement_key
            for e in index.progression(cl.class_record_key)
            if e.level <= cl.level
        }
        if cl.subclass_record_key:
            prefix = cl.subclass_record_key + "."
            held |= {
                k
                for k in SAVE_CONTRIBUTORS.keys() | extra
                if k.startswith(prefix) and gained_by(index, k, cl.level)
            }
    return held


def refuse_contributors(
    subject: TurnSubject,
    index: AuthorityIndex,
    ability: AbilityScore | None,
    imposes: frozenset[ConditionKind],
    extra: frozenset[str] = frozenset(),
    executed: frozenset[str] = frozenset(),
    executed_features: frozenset[str] = frozenset(),
    executed_traits: frozenset[tuple[str, str]] = frozenset(),
    magical: bool | None = None,
    overrides: bool = True,
) -> None:
    """Refuse when anything not executed here could change *subject*'s save:
    an active effect (but the *executed* instances), a relevant feature,
    feat, trait or *extra* key (but the *executed_features* and
    *executed_traits*), a magical contagion or magic item; a creature's save
    override or a standing trait that changes saves. *magical*: whether the
    effect forcing the save is a spell or magical (``None``: not established
    by the caller), as :func:`_creature_trait` reads it. *overrides*
    ``False``: the caller judges a save override itself
    (:func:`_refuse_override`)."""
    from afterworlds.pipeline.rpg.defense import facts_of

    def unsupported(what: str) -> AdjudicationRefusal:
        return _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{what} can change this save and is not executable here",
        )

    state = subject.stored.state
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the saver records no active effects")
    unexecuted = [e for e in other_effects(subject) if e.instance_id not in executed]
    if unexecuted:
        raise unsupported(f"active effect {unexecuted[0].source.record_key}")
    if isinstance(subject, TurnCreature):
        template = template_of(subject)
        for fact in facts_of(index, template):
            if overrides and isinstance(fact, CreatureSaveOverrideFact):
                raise unsupported(f"{template}/{fact.entry} (a save override)")
            if isinstance(fact, CreatureRollModifierFact) and any(
                e.roll.context in _SAVE_CONTEXTS for e in fact.effects
            ):
                # Executed by _creature_traits when every save effect is the
                # holder's own Advantage/Disadvantage under an evaluable
                # circumstance; anything else refuses.
                _creature_trait(
                    subject, fact, ability, f"{template}/{fact.entry}", magical
                )
        # Its own Aura of Authority on every save route (#231 M1, WS-D).
        prose_holds.refuse_authority(subject)
        return
    character = subject.stored.state
    # Typed auras and Mindless Rage (C25 as proposed, #231 M1) are executed
    # by every save that reaches here: the bonus by :func:`prepare` and the
    # death save, the Immunities where a condition is applied.
    from afterworlds.pipeline.rpg import auras

    executed_features |= auras.executable(subject)
    held = _held_keys(subject, index, extra) - executed_features
    off: frozenset[str] = (
        frozenset() if rage.active(subject) is not None else _WHILE_RAGING
    )
    from afterworlds.pipeline.rpg.bystanders import settled_incapacitated

    if settled_incapacitated(subject):
        off |= _OFF_WHILE_INCAPACITATED
    held -= off
    # A subclass the sheet leaves unchosen could hold one (#231 AC2).
    refuse_unchosen_subclass(
        index,
        character,
        lambda k: k not in off
        and (
            k in extra
            or (
                k in SAVE_CONTRIBUTORS
                and _relevant(SAVE_CONTRIBUTORS[k], ability, imposes)
            )
        ),
    )
    found = sorted(
        k
        for k in held & SAVE_CONTRIBUTORS.keys()
        if _relevant(SAVE_CONTRIBUTORS[k], ability, imposes)
    )
    found += sorted(held & extra)
    if found:
        # Every one is named, so one found first (Aura of Protection) cannot
        # hide another (Aura of Devotion on a Charmed save, #231 M1).
        raise unsupported(f"feature or feat {', '.join(found)}")
    if character.species is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the saver records no species")
    if rerolls.luck_executable(character.species.record_key, index):
        # Luck, typed, is the dice path's post-roll reroll (CRD Issue 15d,
        # #231 M1), death saves included.
        executed_traits |= {rerolls.LUCK_TRAIT}
    for (record, trait), relevance in sorted(SAVE_CONTRIBUTING_TRAITS.items()):
        if (
            record == character.species.record_key
            and (record, trait) not in executed_traits
            and _relevant(relevance, ability, imposes)
        ):
            raise unsupported(f"species trait {record}/{trait}")
    if any(h.kind == "contagion" for h in character.hazards or ()):
        raise unsupported("a magical contagion")
    for item in subject.items:
        if index.kind(item.record_key) is RecordKind.MAGIC_ITEM and (
            item.equipped or item.attuned_subject_id
        ):
            raise unsupported(f"magic item {item.record_key}")


def _character(
    character: TurnCharacter,
    index: AuthorityIndex,
    ability: AbilityScore,
    imposes: frozenset[ConditionKind],
) -> tuple[int, dict[str, int], list[str], list[str], dict[str, str]]:
    from afterworlds.pipeline.rpg.checks import proficiency_bonus
    from afterworlds.pipeline.rpg.defense import (
        facts_of,
        untrained_armor,
        worn_training,
    )

    state = character.stored.state
    missing = [
        name
        for name, value in (
            ("ability_scores", state.ability_scores),
            ("ability_adjustments", state.ability_adjustments),
            ("classes", state.classes),
            ("saving_throw_proficiencies", state.saving_throw_proficiencies),
            ("active_effects", state.active_effects),
            ("feats", state.feats),
            ("species", state.species),
        )
        if value is None
    ]
    if missing:
        raise _refuse(
            RefusalKind.MISSING_STATE, f"the saver records no {', '.join(missing)}"
        )
    # #231 M2: a failure bringing a standing species trait's typed early end
    # (Draconic Flight's Incapacitated) records that end with the operation
    # that applies it (``species_traits.ended_in``, in ``resolve_turn``).
    from afterworlds.pipeline.rpg import channel_divinity

    if not channel_divinity.kept_through(character, imposes):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "this save's failure ends the saver's Divine Sense, and that end is "
            "not recorded by applying a condition",
        )

    # Rage, when C17 types it, is executed by this save (CRD Issue 15d): its
    # Strength Advantage applies, and its standing effect is no longer held.
    raging = rage.for_check(
        character, index, ability, frozenset({RollContext.SAVING_THROW})
    )
    # shortcut: a save whose failure imposes one of the Rage's typed early-end
    # conditions, or one bringing it (Stunned brings Incapacitated), keeps
    # the Rage held, since applying a condition records no end; execute it
    # when the condition-applying path records that end.
    # Only a standing Rage reads its authority: without one, an override on
    # Rage never blocks the save (#248).
    kept = (
        raging is not None
        and bool(raging.effects)
        and rage.kept_through(character, imposes)
    )
    sensed = _danger_sense(character, index, ability)
    traits, trait_adv, trait_dis, trait_sources = _condition_saves(
        character, index, imposes, ability
    )
    from afterworlds.pipeline.rpg import dodge

    # #231 M2 everyday: a Dodging saver's Dexterity save has Advantage.
    dodged, dodge_adv = dodge.on_save(character, ability)
    refuse_contributors(
        character,
        index,
        ability,
        imposes,
        executed=(raging.effects if raging is not None and kept else frozenset())
        | dodged,
        executed_features=(
            frozenset({DANGER_SENSE}) if sensed is not None else frozenset()
        ),
        executed_traits=traits,
    )

    score, _ = ability_score(index, state, ability)
    modifier = (score - 10) // 2
    breakdown = {f"{ability.value}_modifier": modifier}
    authorities: dict[str, str] = dict(raging.authorities) if raging else {}
    authorities |= trait_sources
    advantage = list(raging.advantage) if raging else []
    advantage += trait_adv
    advantage += dodge_adv
    if sensed is not None:
        advantage += sensed[0]
        authorities |= sensed[1]
    if save_proficiency(index, state, ability):
        component = index.component("play.proficiency", "saving_throw_proficiency")
        if not any(
            isinstance(f.fact, ProficiencyApplicationFact)
            and f.fact.proficiency is ProficiencyKind.SAVING_THROW
            for f in (component.facts if component else ())
        ):
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                "saving-throw proficiency's application is absent",
            )
        level = sum(c.level for c in state.classes or ())
        if level < 1:
            raise _refuse(RefusalKind.MISSING_STATE, "the saver records no level")
        bonus = proficiency_bonus(index, level)
        modifier += bonus
        breakdown["proficiency_bonus"] = bonus
        authorities |= {
            f"source:{g.source.record_key}": certify_template(
                index, g.source.record_key
            )
            for g in state.saving_throw_proficiencies or ()
            if g.ability is ability
        }
    disadvantage: list[str] = list(trait_dis)
    if untrained_armor(character, index):
        for f in facts_of(index, "equipment.armor", "light_medium_or_heavy_armor"):
            if isinstance(f, ArmorTrainingPenaltyFact) and ability in f.abilities:
                if f.d20_tests is not AdvantageState.DISADVANTAGE:
                    raise _refuse(
                        RefusalKind.MISSING_AUTHORITY,
                        "the armor training penalty is not typed as Disadvantage",
                    )
                disadvantage.append("equipment.armor/light_medium_or_heavy_armor")
    elif any(
        isinstance(f, ArmorTrainingPenaltyFact) and ability in f.abilities
        for f in facts_of(index, "equipment.armor", "light_medium_or_heavy_armor")
    ):
        # The worn armor's training is what spares this save the penalty.
        authorities |= worn_training(character, index)
    return modifier, breakdown, advantage, disadvantage, authorities


def _creature_trait(
    creature: TurnCreature,
    fact: CreatureRollModifierFact,
    ability: AbilityScore | None,
    where: str,
    magical: bool | None = None,
) -> bool | None:
    """Whether *fact* changes this save of *creature* (``None``: it does
    not concern this ability), or a refusal: its save effects must be the
    holder's own Advantage/Disadvantage, with no use limit or proficiency
    requirement, under a circumstance code derives (none, a condition it
    lacks, Bloodied, "while in sunlight" from this roll's determination, or
    Magic Resistance's "against spells and other magical effects" from the
    forcing effect's *magical*, which an unknown value refuses)."""
    from afterworlds.ingestion.mechanical.representation import (
        AdvantageFact,
        ContributorStated,
        EntrySubject,
        RollActor,
    )
    from afterworlds.pipeline.rpg.conditions import effective
    from afterworlds.pipeline.rpg.damage import bloodied
    from afterworlds.pipeline.rpg.defense import in_sunlight, only_in_sunlight

    saves = [e for e in fact.effects if e.roll.context in _SAVE_CONTEXTS]
    if fact.subject is not EntrySubject.SELF or any(
        not isinstance(e, AdvantageFact)
        or e.roll.actor is not RollActor.SUBJECT
        or e.use_limit is not None
        or e.requires_proficiencies
        for e in saves
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where} can change this save and is not executable here",
        )
    if not any(e.roll.ability in (None, ability) for e in saves):
        return None
    when = fact.applies_when
    if when is None:
        return True
    if only_in_sunlight(when):
        # CRD Issue 15d: settled by the determination made for this roll
        # (the GameMaster's, or its coin).
        return in_sunlight(creature, where)
    stated = when.stated
    applies = True
    if (
        stated is ContributorStated.FORCING_EFFECT_IS_A_SPELL_OR_MAGICAL
        and magical is not None
    ):
        # Magic Resistance (#231 M1): settled by the forcing effect's
        # classification (rules-glossary.md:1062), never assumed either way.
        stated, applies = None, magical
    if (
        stated is not None
        or when.ally_not is not None
        or when.ally_within_ft_of_target is not None
        or when.target_missing_hit_points
        or when.attack is not None
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{where}'s circumstance is not executable for a save",
        )
    if when.subject_bloodied:
        applies = applies and bloodied(creature)
    if when.subject_not is not None:
        assert creature.index is not None
        applies = applies and all(
            e.condition is not when.subject_not
            for e in effective(creature, creature.index)
        )
    return applies


def _creature_traits(
    creature: TurnCreature,
    index: AuthorityIndex,
    ability: AbilityScore,
    magical: bool | None = None,
) -> tuple[list[str], list[str]]:
    """The creature's own standing traits on this save."""
    from afterworlds.ingestion.mechanical.representation import (
        AdvantageFact,
        AdvantageState,
    )
    from afterworlds.pipeline.rpg.defense import facts_of

    template = template_of(creature)
    advantage: list[str] = []
    disadvantage: list[str] = []
    for fact in facts_of(index, template):
        if not isinstance(fact, CreatureRollModifierFact):
            continue
        where = f"{template}/{fact.entry}"
        if _creature_trait(creature, fact, ability, where, magical):
            for e in fact.effects:
                if (
                    isinstance(e, AdvantageFact)
                    and e.roll.context in _SAVE_CONTEXTS
                    and e.roll.ability in (None, ability)
                ):
                    (
                        advantage
                        if e.state is AdvantageState.ADVANTAGE
                        else disadvantage
                    ).append(where)
    return advantage, disadvantage


def _creature(
    creature: TurnCreature,
    index: AuthorityIndex,
    ability: AbilityScore,
    magical: bool | None = None,
) -> tuple[int, dict[str, int]]:
    from afterworlds.pipeline.rpg.defense import facts_of

    template = template_of(creature)
    if index.record(template) is None:
        raise _refuse(RefusalKind.MISSING_AUTHORITY, f"template {template} is absent")
    refuse_contributors(
        creature, index, ability, frozenset(), magical=magical, overrides=False
    )
    facts = facts_of(index, template)
    rows = [
        f
        for f in facts
        if isinstance(f, CreatureAbilityScoreFact) and f.ability is ability
    ]
    if len(rows) != 1 or rows[0].save_modifier is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{template} prints no single {ability.value} saving-throw column",
        )
    return rows[0].save_modifier, {f"{ability.value}_save": rows[0].save_modifier}


def prepare(
    subject: TurnSubject,
    ability: AbilityScore,
    dc: int,
    dc_source: str,
    imposes: frozenset[ConditionKind] = frozenset(),
    magical: bool | None = None,
) -> PreparedSave:
    """Derive *subject*'s save of *ability* against *dc*, or refuse (typed).

    *imposes* is every condition the causing effect applies on a failure, so
    a contributor limited to avoiding a condition is refused when relevant.
    *magical* is whether the causing effect is a spell or magical; a
    creature's Magic Resistance refuses while it is ``None``."""
    index = subject.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the saver's authority is not resolved"
        )
    disadvantage: list[str] = []
    trait_advantage: list[str] = []
    authorities: dict[str, str] = {}
    if isinstance(subject, TurnCreature):
        modifier, breakdown = _creature(subject, index, ability, magical)
        trait_advantage, disadvantage = _creature_traits(
            subject, index, ability, magical
        )
        kind = "creature"
    else:
        modifier, breakdown, trait_advantage, disadvantage, authorities = _character(
            subject, index, ability, imposes
        )
        kind = "character"
    advantage, dis2, failure, exhausted = condition_modifiers(subject, index, ability)
    if exhausted:
        modifier += exhausted
        breakdown = {**breakdown, "exhaustion": exhausted}
    from afterworlds.pipeline.rpg import auras

    aura = auras.save_bonus(subject)
    if aura is not None:
        # Aura of Protection, the holder's own or a covering ally's (#231 M1).
        modifier += aura[0]
        breakdown = {**breakdown, "aura_of_protection": aura[0]}
        authorities = {**authorities, **aura[2]}
    from afterworlds.pipeline.rpg import gear_use

    # #231 M2 gear: Antitoxin drunk, against the condition it names.
    trait_advantage = [*trait_advantage, *gear_use.advantage(subject, imposes)]
    if isinstance(subject, TurnCreature) and (failure or 1 + modifier < dc):
        # Legendary Resistance changes only a failed save (monsters-A-Z.md:75
        # "If the aboleth fails a saving throw, it can choose to succeed"):
        # a save no die can fail leaves it nothing to do (a natural 1
        # misses only an attack roll, playing-the-game.md:393). The schema
        # types no other override (SaveOverrideTrigger/Outcome: one value).
        from afterworlds.pipeline.rpg.defense import facts_of

        template = template_of(subject)
        for fact in facts_of(index, template):
            if isinstance(fact, CreatureSaveOverrideFact):
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{template}/{fact.entry} (a save override) can change this "
                    "save and is not executable here",
                )
    return PreparedSave(
        subject_kind=kind,
        subject_id=str(subject.subject_id),
        ability=ability,
        dc=dc,
        dc_source=dc_source,
        modifier=modifier,
        advantage_sources=tuple(advantage + trait_advantage),
        disadvantage_sources=tuple(disadvantage + dis2),
        automatic_failure=tuple(failure),
        breakdown=breakdown,
        authorities=authorities,
    )


def roll(prepared: PreparedSave, dice: DiceService) -> RolledSave:
    if prepared.automatic_failure:
        return RolledSave(prepared, (), None)
    result = request(
        dice,
        prepared.expression,
        RollRequest(
            purpose=RollPurpose.SAVING_THROW,
            roller=(prepared.subject_kind, prepared.subject_id),
            label=f"{prepared.ability.value.capitalize()} saving throw",
            modifiers=tuple(
                (key.replace("_", " ").capitalize(), value, prepared.dc_source)
                for key, value in prepared.breakdown.items()
            ),
            dc=prepared.dc,
            source_refs=(prepared.dc_source,),
        ),
    )
    return RolledSave(prepared, result.raw_rolls, result.chosen, result.bonus)
