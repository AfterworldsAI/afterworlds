"""Rage and Primal Knowledge in an ordinary turn — CRD Issue 15d (#231).

``classes.md``:234-256 (Rage) and :280-284 (Primal Knowledge). What runs here:

* entering Rage (``rage`` with ``enter``): the character's own Bonus Action
  on its own turn, the typed uses spent from its Rages counter, and a
  standing :class:`~afterworlds.models.dnd5e_state.ActiveEffect` lasting
  until the end of its next turn (a turn-bounded end, which the turn edges
  already expire: :func:`~.mastery.expiring`), with no game time elapsed;
* extending it with a Bonus Action (``extend``) on that next turn, on the
  player's explicit direction only: it then lasts until the end of the
  following turn. The attack means is below;
* the GameMaster's attestation (``elapsed``) of the total game time since
  this Rage was entered (Owner ruling A of #231, on the OD-15c-2 pattern):
  persisted on the instance, never moving back, a repeat adding nothing; at
  the typed longest duration code ends the Rage;
* the player's standing election (``elect``) of whether the character's
  attacks extend it, asked openly on entry and changeable while it stands;
* while it stands, the character's Strength checks have its typed Advantage,
  and with Primal Knowledge a check using one of the option's skills may be
  made as a Strength check: the player chooses (:mod:`.checks`).

Two clocks, neither derived from the other. Turns (contract G1): outside
initiative the GameMaster begins and ends the character's turns, so a Rage
lapses unless the player directs an extension; a chat Turn is never a game
turn. Elapsed time: only GameMaster-attested time counts toward the cap,
``elapsed`` here and the timed steps of a rest begun or resumed while it
stood (:mod:`.rest`); no round or turn is converted to seconds
(``known_unknowns.md``, a round has no length this layer may read).

Authority comes through one seam, :func:`terms`, reading the effective view's
typed facts: C17's entry cost and uses, duration, early end, extension,
longest duration and Strength Advantage, and C18's entry restriction
(:class:`EffectEntryRestrictionFact`, schema 30). A binding without C17's
facts refuses, so Rage is never entered on prose. The restriction is read as
typed, never from prose: entry in armor of its category is refused before
any use is spent. A source record without it predates C18, and entry there is
refused on certification; an override cannot reach this reader, since
:func:`.capability.certify_template` refuses a Rage record any override
touched. An equipped item whose armor category the binding does not type (a
prose-bound magic armor) refuses entry and the early-end read alike, never
passing as unarmored. Rage's effect on Concentration is not executed, so a
character its own state records as concentrating is refused entry and
extension. Recovery of its uses runs in ``rest`` (:mod:`.rest`): a rest's
benefits give them back through the typed ``feature_uses`` regains (one on a
Short Rest, all on a Long Rest), after the rest's attested time has ended a
standing Rage at its longest duration; they are refused while the Rage could
outlast that time.

The character's own saving throws are executed (:mod:`.saves`): Strength
saves have the typed Advantage, as Strength checks do. One whose failure
imposes a condition runs only when that condition leaves the Rage standing
(:func:`kept_through`); a condition its typed early end names, or one
bringing it, still refuses, as does such a hit effect of a creature's attack.

Rage's combat benefits (C19, schema 31, :func:`benefits`) are executed only
when the binding types all three; otherwise the readers that refuse an
unexecuted active effect (:func:`.mastery.other_effects`) refuse the raging
character's attacks, the damage it takes and attacks against it, as before
(:func:`executed`). Typed:

* Rage Damage (:func:`for_attack`): a weapon attack made using the typed
  ability adds the class column's amount at the Barbarian level; a flat
  bonus, never doubled on a Critical Hit, and not added to Graze, whose damage
  "can be increased only by increasing the ability modifier";
* Damage Resistance (:func:`resistances`), read with the target's other
  damage responses, so resistances never stack past one halving;
* an attack roll against an enemy on a later turn of the character's own
  (:func:`attack_extension`): the GameMaster identifies the enemy, the player
  chooses, hit or miss, with no Bonus Action. Reactions and other off-turn
  attacks never extend. The only forced save a character makes (Topple)
  follows an attack roll, so it adds no second means;
* damage leaving the character with a condition the typed early end names
  ends the Rage in the same mutation (:func:`ended_by`).

No Concentration or Spells is read but has no path to bind: there is no cast
operation, and entry or extension while concentrating stays refused.

Relentless Rage and Persistent Rage (``classes.md``:313-317, :327-331) are
executed on their C20 facts (schema 32), each refused by name where untyped:

* Persistent Rage (:func:`for_holder`): its holder's Rage is recorded with no
  turn edge or election, lasts its typed span on the attested clock and ends
  early only on the replacement early end (Unconscious, Heavy armor); it is
  not extended. On rolling Initiative the player may regain every expended
  use (:func:`initiative_regain`), once until the typed rest; over a running
  rest the offer waits on that rest's settlement (:func:`settlement_regain`);
* Relentless Rage (:func:`relentless_rage`): a raging holder dropped to 0 Hit
  Points without dying outright may make the typed save, its DC rising per
  use until its typed rests reset it (:func:`rest_reset`), asked shown or
  after hidden damage. A route that does not offer it refuses before any die
  (:func:`before_damage`) or at the drop (:func:`ended_by`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Literal

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    _CALENDAR_SECONDS,
    AbilityScore,
    ActionCost,
    ActionEconomyFact,
    AdvantageFact,
    AdvantageState,
    ArmorCategory,
    ArmorClassFormulaFact,
    AttackDamageBonusFact,
    AttackMadeWith,
    CheckAbilityOptionFact,
    ComponentReference,
    ConditionKind,
    DamageResponseFact,
    DamageResponseKind,
    DamageScope,
    DamageType,
    EarlyEnd,
    EffectDurationReplacementFact,
    EffectEndsEarlyFact,
    EffectEndsEarlyReplacementFact,
    EffectEntryRestrictionFact,
    EffectExtensionFact,
    EffectExtensionMeans,
    EffectLastsFact,
    EffectMaximumDurationFact,
    EffectProhibition,
    EffectProhibitionFact,
    FeatureUseRestorationFact,
    FeatureUsesFact,
    HitPointCeiling,
    HitPointCeilingFact,
    RecordKind,
    RecurrenceBoundary,
    RestKind,
    RollActor,
    RollContext,
    ShieldBonusFact,
    Skill,
    TurnBoundary,
    TurnOwner,
    TurnWhich,
    UseRestorationEvent,
    ZeroHitPointSaveOptionFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    Dnd5eCharacterState,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import RollProposal, SheetEffect, WeaponAttackSelection
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.conditions import cannot_act, effective
from afterworlds.pipeline.rpg.dice import (
    DecisionOption,
    DecisionRequest,
    DiceService,
    decide,
)
from afterworlds.pipeline.rpg.ids import new_id
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnSubject,
    with_effects,
)

__all__ = [
    "PRIMAL_KNOWLEDGE",
    "RAGE",
    "PERSISTENT_RAGE",
    "RELENTLESS_RAGE",
    "AttackRage",
    "Benefits",
    "CheckRage",
    "PreparedRage",
    "Terms",
    "active",
    "attack_extension",
    "benefits",
    "ended_by",
    "executed",
    "extension_window",
    "ELECTION",
    "PERSISTENT_COUNTER",
    "RELENTLESS_COUNTER",
    "Persistent",
    "RelentlessSave",
    "before_damage",
    "election",
    "for_attack",
    "for_holder",
    "initiative_preflight",
    "initiative_regain",
    "kept_through",
    "for_check",
    "regain_waits",
    "settlement_regain",
    "persistent_terms",
    "prepare",
    "relentless_holder",
    "relentless_rage",
    "relentless_save",
    "rest_reset",
    "require_enemy_fact",
    "resistances",
    "resolve",
    "strength_option",
    "terms",
]

RAGE = "classes.barbarian.rage"
PRIMAL_KNOWLEDGE = "classes.barbarian.primal_knowledge"
_ENTRY = (RAGE, "rage")
_ADVANTAGE = (RAGE, "strength_advantage")
_DURATION = (RAGE, "duration")
_OPTION = (PRIMAL_KNOWLEDGE, "primal_knowledge")
#: The selections a ``rage`` names besides its mode: none, but for
#: ``elapsed`` its ``attestation``.
_OTHER_SELECTIONS = (
    "check_identity",
    "ability",
    "skill",
    "difficulty",
    "tool_activity",
    "tool_variant",
    "weapon_attack",
    "subject",
    "creature_attack",
    "creature_save_effect",
    "species",
    "contest",
    "encounter",
    "reaction_to",
    "creature_move",
    "ready",
    "rest",
    "hit_point_dice",
    "rest_step",
    "rest_interruption",
    "rest_options",
    "rest_activity",
    "healing_item_id",
    "recipient_within",
    "utilize_as",
    "hit_defense",
    "grapple_end",
    # #231 M2 (:mod:`.species_traits`).
    "species_trait",
    "species_trait_step",
    "space_for_size",
    "jaunt_destination",
    "jaunt_out_of_reach",
    "breath_weapon",
    # #231 M2 Paladin (:mod:`.channel_divinity`).
    "channel_divinity",
)

#: The turn edge Rage's duration and each extension last to.
_NEXT_TURN_END = TurnBoundary(
    until=RecurrenceBoundary.END_OF_TURN, turn=TurnWhich.NEXT, turn_of=TurnOwner.SUBJECT
)


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


@dataclass(frozen=True)
class Terms:
    """What Rage is under one binding: its typed C17 facts, with the digest
    of the feature record they rest on."""

    entry_cost: ActionCost
    advantage: tuple[AdvantageFact, ...]
    uses: FeatureUsesFact
    ends_early: tuple[EarlyEnd, ...]
    extension: EffectExtensionFact
    #: The longest duration, in seconds of attested game time.
    cap_seconds: int
    authorities: dict[str, str] = field(default_factory=dict)
    #: The armor category entry is refused in (C18), or ``None`` when the
    #: binding types no entry restriction.
    entry_refused_in: ArmorCategory | None = None
    #: Read for a holder of Persistent Rage (:func:`for_holder`): its span
    #: and early end replace the turn-bound duration, and nothing extends it.
    persistent: bool = False


def _facts(index: AuthorityIndex, record: str, component: str) -> list[object]:
    found = index.component(record, component)
    if found is None:
        return []
    if found.applies_when is not None or any(
        f.qualifier is not None for f in found.facts
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} states a condition this runtime does not read",
        )
    return [f.fact for f in found.facts]


def _one[F](facts: list[object], family: type[F]) -> F | None:
    found = [f for f in facts if isinstance(f, family)]
    return found[0] if len(found) == 1 else None


def terms(index: AuthorityIndex) -> Terms:
    """Rage's terms under *index* (C17 revision 2), or a typed refusal: C16
    types none of them, and revision 1 not its uses, early end, extension or
    longest duration."""
    entry, duration = _facts(index, *_ENTRY), _facts(index, *_DURATION)
    cost = _one(entry, ActionEconomyFact)
    uses = _one(entry, FeatureUsesFact)
    lasts = _one(duration, EffectLastsFact)
    early = _one(duration, EffectEndsEarlyFact)
    extension = _one(duration, EffectExtensionFact)
    cap = _one(duration, EffectMaximumDurationFact)
    advantage = tuple(
        f for f in _facts(index, *_ADVANTAGE) if isinstance(f, AdvantageFact)
    )
    if (
        cost is None
        or uses is None
        or lasts is None
        or early is None
        or extension is None
        or cap is None
        or not advantage
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s entry cost, uses, duration, early end, extension, "
            "longest duration and Strength Advantage are not all typed under "
            "this binding",
        )
    if (
        lasts.duration != _NEXT_TURN_END
        or (extension.on_turn, extension.turn_of, extension.lasts)
        != (TurnWhich.NEXT, TurnOwner.SUBJECT, _NEXT_TURN_END)
        or EffectExtensionMeans.BONUS_ACTION not in extension.by_one_of
        or uses.expended_per_use < 1
        or cap.span.or_until is not None
        or any(
            f.state is not AdvantageState.ADVANTAGE
            or f.roll.actor is not RollActor.SUBJECT
            or f.roll.ability is not AbilityScore.STRENGTH
            or f.use_limit is not None
            for f in advantage
        )
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE}'s typed duration, extension, uses, cap or Advantage is not "
            "the one this runtime executes",
        )
    seconds = _CALENDAR_SECONDS.get(cap.span.unit)
    if seconds is None:
        # A round or turn has no length this layer may read.
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s longest duration is stated in {cap.span.unit.value}s, "
            "which have no stated length",
        )
    restrictions = [f for f in entry if isinstance(f, EffectEntryRestrictionFact)]
    if len(restrictions) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE} states two entry restrictions",
        )
    return Terms(
        entry_cost=cost.cost,
        advantage=advantage,
        uses=uses,
        ends_early=early.when,
        extension=extension,
        cap_seconds=cap.span.amount * seconds,
        authorities={f"feature:{RAGE}": certify_template(index, RAGE)},
        entry_refused_in=(
            restrictions[0].refused_while_wearing if restrictions else None
        ),
    )


_ENTRY_REF = ComponentReference(record_key=RAGE, component_key="rage")
_DURATION_REF = ComponentReference(record_key=RAGE, component_key="duration")


@dataclass(frozen=True)
class Persistent:
    """Persistent Rage as one binding types it (``classes.md``:329-331, C20
    schema 32): the Rage's span and early end for its holder, and the regain
    on rolling Initiative."""

    lasts_seconds: int
    ends_early: tuple[EarlyEnd, ...]
    restoration: FeatureUseRestorationFact
    authorities: dict[str, str]


def persistent_terms(index: AuthorityIndex) -> Persistent:
    """Persistent Rage's terms under *index*, or a typed refusal: up to C19
    it is prose, and its three facts are read together, never one without
    the others. An override is reported as one before the facts are read."""
    authority = certify_template(index, PERSISTENT_RAGE)
    facts = _facts(index, PERSISTENT_RAGE, "persistent_rage")
    lasts = [f for f in facts if isinstance(f, EffectDurationReplacementFact)]
    early = [f for f in facts if isinstance(f, EffectEndsEarlyReplacementFact)]
    regain = [f for f in facts if isinstance(f, FeatureUseRestorationFact)]
    if not (lasts or early or regain):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{PERSISTENT_RAGE} changes how long the character's Rage lasts and "
            "what ends it, and is not typed under this binding",
        )
    if (
        (len(lasts), len(early), len(regain)) != (1, 1, 1)
        or lasts[0].of != _DURATION_REF
        or early[0].of != _DURATION_REF
        or not early[0].when
        or lasts[0].lasts.or_until is not None
        or regain[0].uses_of != _ENTRY_REF
        or regain[0].on is not UseRestorationEvent.ROLLING_INITIATIVE
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{PERSISTENT_RAGE}'s typed span, early end and regain are not the "
            "ones this runtime executes",
        )
    seconds = _CALENDAR_SECONDS.get(lasts[0].lasts.unit)
    if seconds is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{PERSISTENT_RAGE}'s span is stated in {lasts[0].lasts.unit.value}s, "
            "which have no stated length",
        )
    return Persistent(
        lasts_seconds=lasts[0].lasts.amount * seconds,
        ends_early=early[0].when,
        restoration=regain[0],
        authorities={f"feature:{PERSISTENT_RAGE}": authority},
    )


def for_holder(
    found: Terms, index: AuthorityIndex, state: Dnd5eCharacterState
) -> Terms:
    """*found* as it applies to *state*: for a holder of Persistent Rage, its
    early end replaces Rage's, it lasts its typed span (within Rage's own
    longest duration, which stays in force) and nothing extends it; a
    refusal when the holder's Persistent Rage is untyped."""
    if not _holds(index, state, PERSISTENT_RAGE):
        return found
    kept = persistent_terms(index)
    return replace(
        found,
        ends_early=kept.ends_early,
        cap_seconds=min(found.cap_seconds, kept.lasts_seconds),
        authorities=found.authorities | kept.authorities,
        persistent=True,
    )


def _holds(index: AuthorityIndex, state: Dnd5eCharacterState, feature: str) -> bool:
    """Whether a class level of *state* has gained *feature*."""
    return any(
        e.entitlement_key == feature and e.level <= cl.level
        for cl in state.classes or ()
        for e in index.progression(cl.class_record_key)
    )


def active(subject: TurnSubject) -> ActiveEffect | None:
    """*subject*'s standing Rage, if any. A stored Rage not of the shape
    :func:`resolve` records (the subject's own, ending at the end of its own
    turn, nothing else set) is refused: read as standing, it would grant its
    benefits without the turn edge that lapses it."""
    found = [
        e
        for e in subject.stored.state.active_effects or ()
        if (e.source.record_key, e.source.component_key) == _ENTRY
    ]
    if len(found) > 1:
        raise _refuse(RefusalKind.MISSING_STATE, "the subject records two Rages")
    if not found:
        return None
    standing = found[0]
    me = SubjectReference(kind="character", subject_id=subject.subject_id)
    turn = standing.ends.turn if standing.ends is not None else None
    # The player's standing election is the one selection a Rage records.
    picks = standing.selections
    means = {m.value for m in _ATTACK_MEANS}
    valid = picks is not None and all(
        isinstance(s, VocabularyChoice)
        and s.vocabulary == ELECTION
        and s.value in means
        for s in picks
    )
    elected = (
        picks
        if valid
        and picks is not None
        and len({getattr(s, "value", None) for s in picks}) == len(picks)
        else None
    )
    # A Persistent Rage holder's Rage has no turn edge and no election
    # (:func:`_ends`); one recorded with either would lapse or extend wrongly.
    index = subject.index
    persistent = (
        isinstance(subject, TurnCharacter)
        and index is not None
        and _holds(index, subject.stored.state, PERSISTENT_RAGE)
    )
    if persistent:
        assert index is not None  # noqa: S101 — checked above
        persistent_terms(index)  # untyped: refused by name, never misread
    # Kept as stored: created_in_turn is None in the preflight's preview, and
    # elapsed_seconds None reads as 0 attested; either still lapses at the edge.
    expected = ActiveEffect(
        instance_id=standing.instance_id,
        source=GrantSource(record_key=RAGE, component_key="rage"),
        concentration=False,
        caster=me,
        ends=_ends(me, None if turn is None else turn.created_in_turn, persistent),
        elapsed_seconds=standing.elapsed_seconds,
        selections=None if persistent else elected,
    )
    if standing != expected:
        wrong = [
            name
            for name in ActiveEffect.model_fields
            if getattr(standing, name) != getattr(expected, name)
        ]
        shape = (
            "lasting its Persistent Rage span, with no turn edge or election"
            if persistent
            else "ending at the end of its own turn"
        )
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored Rage {standing.instance_id!r} is not one this runtime "
            f"records ({', '.join(wrong)}: it must be the character's own, "
            f"{shape}); it is not read as standing. "
            "Correct or remove it in the saved character state",
        )
    return standing


def _ends(me: SubjectReference, instance: int | None, persistent: bool) -> EffectEnd:
    """How a Rage entered or extended after turn *instance* is recorded: at
    the end of the character's next turn, or, for a Persistent Rage holder,
    with no turn edge (its typed span runs on the attested clock)."""
    return EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=(
            None
            if persistent
            else TurnBoundEnd(boundary="end", of=me, created_in_turn=instance)
        ),
    )


def _ref(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _armor(
    character: TurnCharacter, index: AuthorityIndex, category: str
) -> str | None:
    """The worn armor of *category*, if any. A Shield and equipment outside
    the armor table are not armor; any other equipped item whose category
    the binding does not type (a prose-bound magic armor, an armor record
    without its formula, a record it lacks) refuses, unless armor of
    *category* is proved worn."""
    unproved = None
    for item in character.items:
        key = item.record_key
        if not item.equipped:
            continue
        record = index.record(key)
        facts = [f.fact for c in record.components for f in c.facts] if record else []
        formulas = [f for f in facts if isinstance(f, ArmorClassFormulaFact)]
        if len(formulas) == 1:
            if formulas[0].category.value == category:
                return key
            continue
        if not formulas and (
            any(isinstance(f, ShieldBonusFact) for f in facts)
            or (
                index.kind(key) is RecordKind.EQUIPMENT
                and not index.is_member("equipment.armor", key)
            )
        ):
            continue
        unproved = unproved or key
    if unproved is not None:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the character has {unproved} equipped, and whether it is "
            f"{category} armor is not typed under this binding",
        )
    return None


def _concentrating(character: TurnCharacter) -> None:
    """Refuse while the character's own state records it concentrating:
    Rage's effect on Concentration is not executed. Another caster's
    concentration effect on it, or a spell it merely receives, is not its
    own; one recording no caster is not proved another's."""
    me = _ref(character)
    for e in character.stored.state.active_effects or ():
        if e.concentration and e.caster in (me, None):
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                f"the character's state records Concentration on "
                f"{e.source.record_key}, and Rage's effect on Concentration "
                "is not executed",
            )


def _still_standing(
    character: TurnCharacter,
    index: AuthorityIndex,
    found: Terms,
    standing: ActiveEffect,
) -> None:
    """Refuse when the standing Rage has ended by its typed early end or
    longest duration but no operation recorded that end: nothing may read it
    as active."""
    held = {c.condition for c in effective(character, index)}
    ended = None
    for event in found.ends_early:
        armor = (
            None
            if event.dons_armor is None
            else _armor(character, index, event.dons_armor.value)
        )
        if armor is not None:
            ended = f"{armor} is worn"
        elif event.has_condition is not None and event.has_condition in held:
            ended = f"the character has the {event.has_condition.value} condition"
        if ended is not None:
            break
    if ended is None and (standing.elapsed_seconds or 0) >= found.cap_seconds:
        ended = f"{standing.elapsed_seconds} seconds attested"
    if ended is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character's Rage ended ({ended}), and its end is not recorded",
        )


def _option_fact(index: AuthorityIndex) -> CheckAbilityOptionFact:
    found = [
        f for f in _facts(index, *_OPTION) if isinstance(f, CheckAbilityOptionFact)
    ]
    if len(found) != 1 or found[0].while_active != ComponentReference(
        record_key=RAGE, component_key="rage"
    ):
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{PRIMAL_KNOWLEDGE}'s check option while Rage is active is not typed "
            "under this binding",
        )
    return found[0]


def strength_option(
    character: TurnCharacter, skill: Skill | None
) -> AbilityScore | None:
    """The other ability Primal Knowledge lets the character use for a check
    with *skill*: only while its Rage stands, and only for the option's
    skills. ``None`` when it does not apply."""
    index = character.index
    if skill is None or index is None or active(character) is None:
        return None
    if not _holds(index, character.stored.state, PRIMAL_KNOWLEDGE):
        return None
    fact = _option_fact(index)
    return fact.ability if skill in fact.skills else None


@dataclass(frozen=True)
class CheckRage:
    """What Rage and Primal Knowledge do to one of the character's checks:
    the features and effect executed here (so no longer held), and Rage's
    Advantage on it."""

    features: frozenset[str] = frozenset()
    effects: frozenset[str] = frozenset()
    advantage: tuple[str, ...] = ()
    authorities: dict[str, str] = field(default_factory=dict)


def for_check(
    character: TurnCharacter,
    index: AuthorityIndex,
    ability: AbilityScore,
    contexts: frozenset[RollContext],
) -> CheckRage | None:
    """Rage's part in the character's check, or ``None`` while its facts are
    untyped (the check's contributor hold then refuses as before). Not
    raging, Rage and Primal Knowledge change nothing; raging, Strength
    checks have Rage's typed Advantage."""
    state = character.stored.state
    standing = active(character)
    held = {f for f in (RAGE, PRIMAL_KNOWLEDGE) if _holds(index, state, f)}
    if not held and standing is None:
        return CheckRage()
    try:
        found = terms(index)
    except AdjudicationRefusal:
        return None
    advantage = found.advantage
    if RAGE not in held:
        raise _refuse(
            RefusalKind.MISSING_STATE, "the character records a Rage it never gained"
        )
    authorities = {f"feature:{f}": certify_template(index, f) for f in sorted(held)}
    if standing is None:
        return CheckRage(features=frozenset(held), authorities=authorities)
    found = for_holder(found, index, state)
    _still_standing(character, index, found, standing)
    if PRIMAL_KNOWLEDGE in held:
        _option_fact(index)
    component = index.component(*_ADVANTAGE)
    if component is None or component.handling is ComponentHandling.PROSE_BOUND:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, f"{RAGE}/strength_advantage is untyped"
        )
    applies = any(
        f.roll.context in contexts and f.roll.ability is ability for f in advantage
    )
    return CheckRage(
        features=frozenset(held),
        effects=frozenset({standing.instance_id}),
        advantage=(f"{RAGE}/strength_advantage",) if applies else (),
        authorities=authorities,
    )


# ---------------------------------------------------------------------------
# Rage's combat benefits (C19, schema 31)
# ---------------------------------------------------------------------------

_DAMAGE = (RAGE, "rage_damage")
_RESISTANCE = (RAGE, "damage_resistance")
_PROHIBITION = (RAGE, "no_concentration_or_spells")


@dataclass(frozen=True)
class Benefits:
    """Rage Damage, Damage Resistance and No Concentration or Spells as one
    binding types them (``classes.md``:242-248)."""

    damage: AttackDamageBonusFact
    resists: frozenset[DamageType]
    cannot: tuple[EffectProhibition, ...]


def benefits(index: AuthorityIndex) -> Benefits:
    """Rage's combat benefits under *index*, or a typed refusal: up to C18
    all three are prose, and a reader executing one while another stays prose
    would drop it silently."""
    damage = [
        f for f in _facts(index, *_DAMAGE) if isinstance(f, AttackDamageBonusFact)
    ]
    resist = [
        f for f in _facts(index, *_RESISTANCE) if isinstance(f, DamageResponseFact)
    ]
    cannot = [
        f for f in _facts(index, *_PROHIBITION) if isinstance(f, EffectProhibitionFact)
    ]
    if len(damage) != 1 or not resist or len(cannot) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}'s Rage Damage, Damage Resistance and No Concentration or "
            "Spells are not all typed under this binding (C19, schema 31)",
        )
    if any(
        f.response is not DamageResponseKind.RESISTANCE
        or f.scope is not DamageScope.SPECIFIC
        or f.damage_type is None
        or f.except_types
        for f in resist
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RAGE}'s typed damage response is not the plain Resistance this "
            "runtime executes",
        )
    return Benefits(
        damage=damage[0],
        resists=frozenset(f.damage_type for f in resist if f.damage_type),
        cannot=cannot[0].cannot,
    )


def executed(subject: TurnSubject) -> frozenset[str]:
    """The standing Rage of *subject* when its binding types every combat
    benefit, so the attack, damage and Armor Class readers execute it rather
    than refuse it as an unexecuted effect; empty otherwise."""
    index = subject.index
    if not isinstance(subject, TurnCharacter) or index is None:
        return frozenset()
    standing = active(subject)
    if standing is None:
        return frozenset()
    try:
        benefits(index)
    except AdjudicationRefusal:
        return frozenset()
    return frozenset({standing.instance_id})


#: Higher-level Barbarian features that change what Rage does
#: (``classes.md``:313-331), executed on their C20 facts (schema 32) and
#: refused by name where untyped. Persistent Rage changes how long a Rage
#: lasts and what ends it (:func:`for_holder`) and regains its uses on rolling
#: Initiative (:func:`initiative_regain`); Relentless Rage applies where a
#: raging holder drops to 0 Hit Points (:func:`relentless_rage`).
PERSISTENT_RAGE = "classes.barbarian.persistent_rage"
RELENTLESS_RAGE = "classes.barbarian.relentless_rage"
#: The counters these features keep, created on first use: Relentless Rage's
#: uses since the DC last reset, and Persistent Rage's regain once spent.
RELENTLESS_COUNTER = f"{RELENTLESS_RAGE}/relentless_rage"
PERSISTENT_COUNTER = f"{PERSISTENT_RAGE}/persistent_rage"


def _standing_benefits(
    character: TurnCharacter, standing: ActiveEffect
) -> tuple[Terms, Benefits]:
    index = character.index
    assert index is not None  # noqa: S101 — callers hold a resolved binding
    found = for_holder(terms(index), index, character.stored.state)
    _still_standing(character, index, found, standing)
    return found, benefits(index)


def _owner(index: AuthorityIndex, state: Dnd5eCharacterState) -> tuple[str, int]:
    """The class whose progression grants Rage to *state*, and its level."""
    found = [
        (cl.class_record_key, cl.level)
        for cl in state.classes or ()
        if any(
            e.entitlement_key == RAGE and e.level <= cl.level
            for e in index.progression(cl.class_record_key)
        )
    ]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the character records no single class level granting its Rage",
        )
    return found[0]


def _bonus(fact: AttackDamageBonusFact, level: int) -> int:
    """The printed column row of *level* (``classes.md``:66-232)."""
    rows = [r.bonus for r in fact.bonus_by_level if r.level == level]
    if len(rows) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{RAGE}/rage_damage states no single bonus at level {level}",
        )
    return rows[0]


@dataclass(frozen=True)
class AttackRage:
    """What the attacker's standing Rage does to one weapon attack."""

    instance_id: str
    #: Rage Damage added to the attack's damage (0: not made using its
    #: ability, or not with a weapon).
    damage_bonus: int
    #: The GameMaster's identification of the target as an enemy: private,
    #: never shown to the player or asked about.
    target_is_enemy: bool | None
    #: The typed means of extension an attack can carry (attack roll, forced
    #: saving throw).
    means: frozenset[EffectExtensionMeans] = frozenset()
    #: A hidden roll never asks the player anything.
    hidden: bool = False
    authorities: dict[str, str] = field(default_factory=dict)


#: The means an attack can carry: its roll, and a save it forces (Topple).
_ATTACK_MEANS = frozenset(
    {
        EffectExtensionMeans.ATTACK_ROLL_AGAINST_ENEMY,
        EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW,
    }
)


def for_attack(
    character: TurnCharacter,
    ability: AbilityScore,
    selection: WeaponAttackSelection,
    hidden: bool,
    made_with: AttackMadeWith = AttackMadeWith.WEAPON,
) -> AttackRage | None:
    """Rage's part in *character*'s attack made using *ability* with
    *made_with* (a weapon or an Unarmed Strike), or ``None`` when it is not
    raging. The bonus is added only to an attack made using the typed ability
    with a typed means; it is not a die, so a Critical Hit does not double
    it."""
    standing = active(character)
    if standing is None:
        return None
    index = character.index
    assert index is not None  # noqa: S101 — attacks.prepare checked
    found, typed = _standing_benefits(character, standing)
    owner, level = _owner(index, character.stored.state)  # the row's level
    bonus = 0
    if typed.damage.ability is ability and made_with in typed.damage.made_with:
        bonus = _bonus(typed.damage, level)
    return AttackRage(
        instance_id=standing.instance_id,
        damage_bonus=bonus,
        target_is_enemy=selection.target_is_enemy,
        means=frozenset(found.extension.by_one_of) & _ATTACK_MEANS,
        hidden=hidden,
        authorities={
            f"feature:{RAGE}": certify_template(index, RAGE),
            f"source:{owner}": certify_template(index, owner),
        },
    )


def extension_window(
    character: TurnCharacter, coordination: TurnCoordination | None
) -> ActiveEffect | None:
    """The standing Rage an attack may extend now, or ``None``: on the
    character's own turn after the one the Rage was entered or last extended
    in (``classes.md``:250 "on your next turn"), with an attack means typed.
    A Reaction or another subject's turn is never in it."""
    turn = coordination.active if coordination is not None else None
    standing = active(character)
    index = character.index
    if (
        turn is None
        or turn.subject != _ref(character)
        or standing is None
        or index is None
        or standing.ends is None
        or standing.ends.turn is None
        or standing.ends.turn.created_in_turn is None
        or standing.ends.turn.created_in_turn >= turn.instance
    ):
        return None
    try:
        means = frozenset(terms(index).extension.by_one_of) & _ATTACK_MEANS
    except AdjudicationRefusal:
        return None
    return standing if means else None


#: The vocabulary of the player's standing election, on the Rage itself.
ELECTION = "effect_extension_means"


def election(character: TurnCharacter) -> frozenset[EffectExtensionMeans] | None:
    """The means by which the player elected, on entering the standing Rage,
    that the character's attacks extend it, shown or hidden: empty when they
    declined; ``None`` when they were never asked (then a shown attack asks
    and a hidden one cannot extend)."""
    standing = active(character)
    if standing is None or standing.selections is None:
        return None
    return election_of(standing)


def election_of(effect: ActiveEffect) -> frozenset[EffectExtensionMeans]:
    """The means a Rage's recorded election names."""
    return frozenset(
        EffectExtensionMeans(s.value)
        for s in effect.selections or ()
        if isinstance(s, VocabularyChoice) and s.vocabulary == ELECTION
    )


def _electable(index: AuthorityIndex) -> frozenset[EffectExtensionMeans]:
    """The attack means of extension an election can name: none unless the
    binding types Rage's combat benefits."""
    try:
        benefits(index)
        return frozenset(terms(index).extension.by_one_of) & _ATTACK_MEANS
    except AdjudicationRefusal:
        return frozenset()


def _elect(
    character: TurnCharacter, dice: object | None
) -> tuple[VocabularyChoice, ...] | None:
    """On entry, where the binding types Rage's combat benefits and an
    attack means of extension: the player's standing election, asked once
    through the decision source before anything else is known (no target,
    no roll). ``None``: not asked, or no decision source."""
    index = character.index
    assert index is not None  # noqa: S101 — prepare checked
    means = _electable(index)
    if not means or dice is None:
        return None
    force = EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW
    options = [
        DecisionOption("extend_rage", "Yes, whenever an attack can extend it", ())
    ]
    if force in means:
        options.append(
            DecisionOption(
                "extend_rage_if_save", "Only by forcing a saving throw (Topple)", ()
            )
        )
    options.append(DecisionOption("keep_rage", "No, attacks never extend it", ()))
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(character.subject_id)),
            prompt=(
                "While this Rage lasts, should your attacks extend it to the end "
                "of your next turn whenever they can, including attacks rolled "
                "in secret? It costs no Bonus Action."
            ),
            options=tuple(options),
            source_refs=(f"{RAGE}/duration",),
        ),
    )
    elected = {
        "extend_rage": means,
        "extend_rage_if_save": means & {force},
        "keep_rage": frozenset(),
    }.get(chosen or "")
    if elected is None:
        return None
    return tuple(
        VocabularyChoice(vocabulary=ELECTION, value=m.value)
        for m in sorted(elected, key=lambda m: m.value)
    )


def require_enemy_fact(
    proposal: RollProposal,
    character: TurnCharacter,
    coordination: TurnCoordination | None,
) -> None:
    """Before any die: a non-Reaction attack inside the extension window
    names whether its target is an enemy, whatever the standing election: a
    ``rage: elect`` earlier in the same Turn can change it after this check
    (preflight cannot know the player's answer)."""
    sel = proposal.weapon_attack
    if (
        sel is not None
        and proposal.reaction_to is None
        and sel.target_is_enemy is None
        and extension_window(character, coordination) is not None
        and executed(character)  # else the attack refuses on the Rage itself
    ):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            "the attacker's Rage can be extended by this attack: name whether "
            "the target is an enemy (target_is_enemy)",
        )


def _lasting(
    character: TurnCharacter, standing: ActiveEffect, instance: int | None
) -> ActiveEffect:
    """*standing* lasting until the end of the character's next turn after
    turn *instance*."""
    me = _ref(character)
    ends = EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(boundary="end", of=me, created_in_turn=instance),
    )
    return standing.model_copy(update={"ends": ends})


def attack_extension(
    character: TurnCharacter,
    coordination: TurnCoordination | None,
) -> tuple[SheetEffect, SheetEffect]:
    """The effects extending the Rage in the window: it then lasts until the
    end of the character's next turn. No Bonus Action is spent."""
    standing = extension_window(character, coordination)
    assert standing is not None and coordination is not None  # noqa: S101
    assert coordination.active is not None  # noqa: S101 — the window's turn
    lasting = _lasting(character, standing, coordination.active.instance)
    return (
        _end(character, standing),
        _effect(character, "apply_effect", lasting.model_dump_json()),
    )


def resistances(
    character: TurnCharacter, damage_type: DamageType
) -> tuple[DamageResponseKind, ...]:
    """Rage's Resistance to *damage_type* while it stands, or a typed refusal
    when the binding does not type it: damage to a raging character is never
    taken unresisted on prose."""
    standing = active(character)
    if standing is None:
        return ()
    _, typed = _standing_benefits(character, standing)
    return (DamageResponseKind.RESISTANCE,) if damage_type in typed.resists else ()


def ended_by(
    character: TurnCharacter,
    effects: tuple[SheetEffect, ...],
    relentless: bool = False,
) -> SheetEffect | None:
    """The end of *character*'s standing Rage when *effects* give it a
    condition its typed early end names (Unconscious brings Incapacitated;
    for a Persistent Rage holder only its own early end counts), recorded in
    the same mutation so nothing reads it as standing. A drop to 0 Hit Points
    of a Relentless Rage holder refuses unless the caller then offers its
    save (*relentless*: :func:`relentless_rage`)."""
    standing = active(character)
    index = character.index
    if standing is None or index is None:
        return None
    after = with_effects(character, list(effects))
    hp, death = after.stored.state.hit_points, after.stored.state.death_state
    if (
        not relentless
        and hp is not None
        and hp.current <= 0
        and not (death is not None and death.dead)
        and _holds(index, character.stored.state, RELENTLESS_RAGE)
    ):
        # Before any mutation: its optional save would change this result.
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the raging character drops to 0 Hit Points, where {RELENTLESS_RAGE}'s "
            "Constitution saving throw applies, and this route cannot offer it",
        )
    held = {c.condition for c in effective(after, index)}
    ends = for_holder(terms(index), index, character.stored.state).ends_early
    if any(e.has_condition is not None and e.has_condition in held for e in ends):
        return _end(character, standing)
    return None


def relentless_holder(character: TurnCharacter) -> bool:
    """Whether damage dropping *character* to 0 could ask its player
    Relentless Rage's question: it is raging and holds the feature."""
    index = character.index
    return (
        index is not None
        and active(character) is not None
        and _holds(index, character.stored.state, RELENTLESS_RAGE)
    )


def before_damage(character: TurnCharacter, relentless: bool = False) -> None:
    """Before any die of damage to *character*, a raging Relentless Rage
    holder: any damage might drop it to 0 Hit Points, where the optional save
    applies. Refused unless the route offers it (*relentless*: it asks the
    damaged character's own player, shown or after hidden damage, #231 Owner
    ruling A); otherwise everything the save needs is checked
    now (:func:`relentless_save`), so nothing refuses after the dice."""
    index = character.index
    if (
        index is None
        or active(character) is None
        or not _holds(index, character.stored.state, RELENTLESS_RAGE)
    ):
        return
    if not relentless:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"damage to the raging character could drop it to 0 Hit Points, where "
            f"{RELENTLESS_RAGE}'s optional Constitution saving throw applies, and "
            "this route does not offer it to the character's player",
        )
    relentless_save(character)


def kept_through(character: TurnCharacter, imposes: frozenset[ConditionKind]) -> bool:
    """Whether the conditions *imposes* leave *character*'s Rage standing:
    none is, or brings, a condition its typed early end names (Unconscious,
    Paralyzed, Petrified and Stunned bring Incapacitated; for a Persistent
    Rage holder, only its own early end: Unconscious)."""
    index = character.index
    assert index is not None  # noqa: S101 — callers hold a resolved binding
    probe = tuple(
        ConditionInstance(
            instance_id=f"probe-{kind.value}",
            condition=kind,
            visibility=ConditionVisibility.HIDDEN,
            level=1 if kind is ConditionKind.EXHAUSTION else None,
        )
        for kind in imposes
    )
    state = character.stored.state.model_copy(update={"conditions": probe})
    subject = replace(character, stored=replace(character.stored, state=state))
    held = {c.condition for c in effective(subject, index)}
    ends = for_holder(terms(index), index, character.stored.state).ends_early
    return not any(e.has_condition in held for e in ends)


# ---------------------------------------------------------------------------
# Relentless Rage (classes.md:313-317, C20 schema 32)
# ---------------------------------------------------------------------------


def _relentless_fact(
    index: AuthorityIndex,
) -> tuple[ZeroHitPointSaveOptionFact, dict[str, str]]:
    """Relentless Rage's one typed save option, with the record it rests on;
    an override is reported as one before the fact is read."""
    authority = certify_template(index, RELENTLESS_RAGE)
    found = [
        f
        for f in _facts(index, RELENTLESS_RAGE, "relentless_rage")
        if isinstance(f, ZeroHitPointSaveOptionFact)
    ]
    if not found:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"the raging character can drop to 0 Hit Points, where "
            f"{RELENTLESS_RAGE}'s Constitution saving throw applies, and it is "
            "not typed under this binding",
        )
    if len(found) > 1 or found[0].while_active != _ENTRY_REF or found[0].dc < 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{RELENTLESS_RAGE}'s typed save is not the one this runtime executes",
        )
    return found[0], {f"feature:{RELENTLESS_RAGE}": authority}


#: Each feature counter this runtime keeps: its id and its maximum (none:
#: Relentless Rage counts uses without a limit; Persistent Rage's regain is
#: one use).
_OWN_COUNTERS: dict[str, int | None] = {RELENTLESS_COUNTER: None, PERSISTENT_COUNTER: 1}


def _blank(counter_id: str) -> UsageCounter:
    record, component = counter_id.split("/")
    return UsageCounter(
        counter_id=counter_id,
        source=GrantSource(record_key=record, component_key=component),
        maximum=_OWN_COUNTERS[counter_id],
        expended=0,
    )


def _own_counter(state: Dnd5eCharacterState, counter_id: str) -> UsageCounter:
    """The feature's counter *counter_id*, or a blank one before its first
    use: a sheet from before C20 never used either feature (both were refused
    until then). One stored in another shape refuses."""
    found = [c for c in state.usage_counters or () if c.counter_id == counter_id]
    if not found:
        return _blank(counter_id)
    if found[0].model_copy(update={"expended": 0}) != _blank(counter_id):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the stored counter {counter_id!r} is not one this runtime records",
        )
    return found[0]


def _set_counter(
    character: TurnCharacter, counter: UsageCounter, expended: int
) -> SheetEffect:
    return SheetEffect(
        target="usage_counter",
        operation="set",
        value_json=counter.model_copy(update={"expended": expended}).model_dump_json(),
        subject_kind="character",
        subject_id=character.subject_id,
    )


@dataclass(frozen=True)
class RelentlessSave:
    """Relentless Rage's save as the raging holder would make it now."""

    fact: ZeroHitPointSaveOptionFact
    counter: UsageCounter
    dc: int
    #: Its Hit Points on a success: the typed multiple of its class level,
    #: within its effective Hit Point maximum.
    hit_points: int
    authorities: dict[str, str]


def relentless_save(character: TurnCharacter) -> RelentlessSave:
    """The save the raging holder makes on dropping to 0 Hit Points, or a
    typed refusal, derived before any die: the DC rises by the typed step
    for each use since it last reset (a use is a save made, success or
    failure), and the save itself is prepared so nothing it needs refuses
    after the damage dice."""
    from afterworlds.pipeline.rpg import saves

    index = character.index
    assert index is not None  # noqa: S101 — callers hold a resolved binding
    state = character.stored.state
    fact, authorities = _relentless_fact(index)
    counter = _own_counter(state, RELENTLESS_COUNTER)
    dc = fact.dc + fact.dc_increase_per_later_use * counter.expended
    multiple = fact.hit_points_on_success
    levels = [
        cl.level
        for cl in state.classes or ()
        if cl.class_record_key == multiple.class_record_key
    ]
    hp = state.hit_points
    if len(levels) != 1 or hp is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character records no single {multiple.class_record_key} level "
            "or no Hit Points",
        )
    maximum = hp.maximum - (hp.maximum_reduction or 0)
    restored = multiple.times * levels[0]
    if restored > maximum:
        ceiling = [
            f
            for f in _facts(index, _HEALING, _CEILING)
            if isinstance(f, HitPointCeilingFact)
        ]
        if (
            len(ceiling) != 1
            or ceiling[0].at_most is not HitPointCeiling.HIT_POINT_MAXIMUM
        ):
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{RELENTLESS_RAGE} would set {restored} Hit Points, above the "
                f"character's effective maximum of {maximum}, and {_HEALING}/"
                f"{_CEILING} types no single Hit Point ceiling",
            )
        # shortcut: the whole record is certified (any override on it refuses),
        # since pinning this one component needs capability.py; pin it there
        # once native proof allows edits to it.
        authorities[f"rule:{_HEALING}"] = certify_template(index, _HEALING)
        restored = maximum
    authorities[f"source:{multiple.class_record_key}"] = certify_template(
        index, multiple.class_record_key
    )
    saves.prepare(character, fact.save, dc, f"{RELENTLESS_RAGE}/relentless_rage")
    return RelentlessSave(fact, counter, dc, restored, authorities)


#: Where the Hit Point ceiling is typed (playing-the-game.md:1205).
_HEALING = "play.damage_and_healing"
_CEILING = "receiving_healing"


#: What a successful save replaces of the damage's effects: the drop to 0
#: (Hit Points, falling Unconscious, the death state) and the Rage's end.
_DROP = frozenset({"current_hp", "unconscious", "death_state"})


def relentless_rage(
    character: TurnCharacter, effects: tuple[SheetEffect, ...], dice: DiceService
) -> tuple[tuple[SheetEffect, ...], dict[str, object]] | None:
    """After damage drops *character* (as it stood before that damage) to 0
    Hit Points without killing it outright: ``None`` unless it was raging
    and holds Relentless Rage; otherwise the damage's *effects* as the
    player's choice leaves them, and the record. The player is asked whether
    to make the save (``classes.md``:315 "you can"); without a decision
    source nothing is chosen for them and the drop stands. On a success its
    Hit Points instead change to the typed amount, so it never falls
    Unconscious and the Rage stands."""
    from afterworlds.pipeline.rpg import saves

    index = character.index
    if (
        index is None
        or active(character) is None
        or not _holds(index, character.stored.state, RELENTLESS_RAGE)
    ):
        return None
    found = relentless_save(character)
    record: dict[str, object] = {
        "feature": RELENTLESS_RAGE,
        "dc": found.dc,
        "uses_before": found.counter.expended,
        "authorities": found.authorities,
    }
    save = found.fact.save.value.capitalize()
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(character.subject_id)),
            prompt=(
                "You drop to 0 Hit Points while raging. Make a DC "
                f"{found.dc} {save} saving throw (Relentless Rage)? On a "
                f"success your Hit Points become {found.hit_points} instead."
            ),
            options=(
                DecisionOption("relentless_rage", f"Make the DC {found.dc} save", ()),
                DecisionOption("drop_to_0", "No, drop to 0 Hit Points", ()),
            ),
            source_refs=(f"{RELENTLESS_RAGE}/relentless_rage",),
        ),
    )
    if chosen != "relentless_rage":
        record["result"] = "not_asked" if chosen is None else "declined"
        return effects, record
    prepared = saves.prepare(
        character, found.fact.save, found.dc, f"{RELENTLESS_RAGE}/relentless_rage"
    )
    rolled = saves.roll(prepared, dice)
    used = _set_counter(character, found.counter, found.counter.expended + 1)
    record |= {"save": rolled.provenance(), "uses_after": found.counter.expended + 1}
    if not rolled.succeeded:
        record["result"] = "failed"
        return (*effects, used), record
    kept = tuple(
        e
        for e in effects
        if e.target not in _DROP
        and not (e.target == "rage" and e.operation == "end_effect")
    )
    hit_points = SheetEffect(
        target="current_hp",
        operation="set",
        value_json=json.dumps(found.hit_points),
        subject_kind="character",
        subject_id=character.subject_id,
    )
    record |= {"result": "succeeded", "hit_points": found.hit_points}
    return (*kept, hit_points, used), record


# ---------------------------------------------------------------------------
# Persistent Rage's regain on rolling Initiative (classes.md:329)
# ---------------------------------------------------------------------------


def _regain_due(
    character: TurnCharacter, counters: tuple[UsageCounter, ...] | None = None
) -> tuple[UsageCounter, UsageCounter, Persistent] | None:
    """The Rages counter and the regain's own counter when the regain is the
    player's to take now: a holder with a use of Rage expended and the regain
    not spent since its typed rest. ``None`` otherwise: with nothing
    expended there is nothing to regain, and nothing is offered or spent.
    *counters* replaces the stored ones (a rest's credit already applied)."""
    index = character.index
    state = character.stored.state
    if counters is not None:
        state = state.model_copy(update={"usage_counters": counters})
    if index is None or not _holds(index, state, PERSISTENT_RAGE):
        return None
    found = persistent_terms(index)
    rages = _counter(state, terms(index).uses.entitlement_key)
    limit = _own_counter(state, PERSISTENT_COUNTER)
    if rages.expended == 0 or limit.expended >= 1:
        return None
    return rages, limit, found


def initiative_preflight(character: TurnCharacter) -> None:
    """Before the Initiative dice: the regain's typed terms and counters,
    read where it is due (a refusal names what is missing)."""
    _regain_due(character)


#: How a regain waiting on a rest's settlement is settled
#: (``RestEpisode.regain_waits``): ask the player, or the hidden roll's
#: standing preference as of that roll.
WaitMark = Literal["ask", "regain_expended_uses"]
_REGAIN: Literal["regain_expended_uses"] = "regain_expended_uses"


def _prefers_regain(character: TurnCharacter) -> bool:
    """The standing hidden-Initiative preference (#231 Owner decision of 12
    December 2026): absent, as on every earlier sheet, saves it for later."""
    state = character.stored.state
    return getattr(state, "persistent_rage_hidden_initiative", None) == _REGAIN


def regain_waits(character: TurnCharacter, hidden: bool) -> WaitMark | None:
    """How the regain due as *character* rolls Initiative waits on the
    running rest that roll stops, settled after any benefits that
    interruption earned, for the uses still expended (the engine's
    application of the Owner's player-favourable rule, #231): ``ask`` for a
    shown roll or a classed companion's (the GameMaster's question), the
    standing preference for the hero's hidden one. ``None`` when
    nothing waits: nothing due, no running rest, or a hidden roll whose
    preference saves the regain."""
    if _regain_due(character) is None:
        return None
    anchors = character.stored.state.rest_anchors
    episode = anchors.episode if anchors is not None else None
    if episode is None or episode.status != "running":
        return None
    if not hidden or character.zero_hit_point_treatment is not None:
        return "ask"  # a companion's is the GameMaster's, hidden or not (A-41)
    return _REGAIN if _prefers_regain(character) else None


def initiative_regain(
    character: TurnCharacter, dice: object, hidden: bool
) -> tuple[tuple[SheetEffect, ...], dict[str, object] | None]:
    """When *character* rolls Initiative: regaining every expended use of
    Rage, spending the regain until its typed rest (``classes.md``:329), and
    its record. A shown roll asks the player; declining, or no decision
    source, changes nothing and spends nothing. A hidden roll never asks the
    player or reveals itself: the standing preference decides, and absent it
    saves the regain for later. A classed companion holds no preference, so
    its regain is the GameMaster's to decide, hidden or not (#231 M2, A-41;
    no player is ever asked). Over a running rest the regain waits on that
    rest's settlement (:func:`regain_waits`)."""
    due = _regain_due(character)
    if due is None:
        return (), None
    record = _regain_record(due, hidden)
    if regain_waits(character, hidden) is not None:
        record["result"] = "after_rest_settlement"
        return (), record
    # #231 M2 (A-41): a classed companion holds no standing preference; the
    # GameMaster decides its regain, hidden or not, and no player is asked.
    if hidden and character.zero_hit_point_treatment is None:
        if _prefers_regain(character):
            return _take(character, due, record)
        record["result"] = "saved_for_later"
        return (), record
    return _offer_regain(
        character,
        due,
        dice,
        f"You roll Initiative with {due[0].expended} use(s) of Rage expended.",
    )


def settlement_regain(
    character: TurnCharacter,
    counters: tuple[UsageCounter, ...],
    dice: object,
    how: WaitMark,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    """The regain that waited on a rest's interruption, settled with it:
    *counters* already carry what that interruption earned, so only the
    uses still expended are regained, and with none nothing is offered or
    spent (#231). *how* is as of the roll: the player is asked, or the hidden
    roll's preference regains without a question."""
    hidden = how == _REGAIN
    due = _regain_due(character, counters)
    if due is None:
        record: dict[str, object] = {
            "feature": PERSISTENT_RAGE,
            "result": "nothing_to_regain",
        }
        if hidden:
            record["chosen_by"] = "standing_preference"
        return (), record
    if hidden:
        return _take(character, due, _regain_record(due, hidden))
    return _offer_regain(
        character,
        due,
        dice,
        "Your rest was interrupted when you rolled Initiative; after what it "
        f"earned, {due[0].expended} use(s) of Rage are still expended.",
    )


def _regain_record(
    due: tuple[UsageCounter, UsageCounter, Persistent], hidden: bool
) -> dict[str, object]:
    record: dict[str, object] = {
        "feature": PERSISTENT_RAGE,
        "expended_before": due[0].expended,
        "authorities": due[2].authorities,
    }
    if hidden:
        record["chosen_by"] = "standing_preference"
    return record


def _take(
    character: TurnCharacter,
    due: tuple[UsageCounter, UsageCounter, Persistent],
    record: dict[str, object],
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    rages, limit, _ = due
    record |= {"result": "regained", "expended_after": 0}
    return (
        _set_counter(character, rages, 0),
        _set_counter(character, limit, 1),
    ), record


def _offer_regain(
    character: TurnCharacter,
    due: tuple[UsageCounter, UsageCounter, Persistent],
    dice: object,
    situation: str,
) -> tuple[tuple[SheetEffect, ...], dict[str, object]]:
    record = _regain_record(due, False)
    found = due[2]
    rest = found.restoration.not_again_until_finishing
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(character.subject_id)),
            prompt=(
                f"{situation} Regain them all now (Persistent Rage)? You can't do "
                f"so again until you finish a {rest.value.replace('_', ' ').title()}."
            ),
            options=(
                DecisionOption("regain_rage", "Regain all expended uses of Rage", ()),
                DecisionOption("keep_persistent_rage", "Not now; keep it", ()),
            ),
            source_refs=(f"{PERSISTENT_RAGE}/persistent_rage",),
        ),
    )
    if chosen != "regain_rage":
        record["result"] = "not_asked" if chosen is None else "declined"
        return (), record
    return _take(character, due, record)


def rest_reset(
    index: AuthorityIndex, counter: UsageCounter, kind: RestKind
) -> tuple[UsageCounter | None, dict[str, str]] | None:
    """What finishing *kind* (or gaining its benefits) does to one of the
    counters this module keeps: Relentless Rage's DC resets on its typed
    rests, Persistent Rage's regain returns on its typed rest. ``None`` for
    any other counter; a refusal when the feature is untyped."""
    if counter.counter_id == RELENTLESS_COUNTER:
        fact, authorities = _relentless_fact(index)
        resets = kind in fact.dc_resets_on_finishing
    elif counter.counter_id == PERSISTENT_COUNTER:
        found = persistent_terms(index)
        resets = kind is found.restoration.not_again_until_finishing
        authorities = found.authorities
    else:
        return None
    return (counter.model_copy(update={"expended": 0}) if resets else None), authorities


# ---------------------------------------------------------------------------
# The ``rage`` operation
# ---------------------------------------------------------------------------


Mode = Literal["enter", "extend", "elapsed", "elect"]


@dataclass(frozen=True)
class PreparedRage:
    mode: Mode
    character: TurnCharacter
    terms: Terms
    certificate: Certificate
    #: ``extend``, ``elapsed``: the Rage it extends or times.
    standing: ActiveEffect | None = None
    #: ``enter``: the Rages counter it spends from.
    counter: UsageCounter | None = None
    #: ``elapsed``: the attested total seconds since the Rage was entered.
    elapsed: int | None = None


def _counter(state: Dnd5eCharacterState, spends: str) -> UsageCounter:
    found = [
        c
        for c in state.usage_counters or ()
        if c.entitlement_key == spends and c.item_id is None
    ]
    if len(found) != 1 or found[0].maximum is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"the character records no single counter of its {spends!r} uses",
        )
    return found[0]


def prepare(proposal: RollProposal, character: TurnCharacter) -> PreparedRage:
    """Validate a ``rage`` before any effect, or refuse (typed). Whose turn
    it is and the Bonus Action it spends are the economy's
    (:mod:`.economy`)."""
    mode = proposal.rage
    if mode is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rage names enter, extend, elapsed or elect",
        )
    if (
        proposal.sunlight
        or any(getattr(proposal, name) is not None for name in _OTHER_SELECTIONS)
        or (mode == "elapsed") != (proposal.attestation is not None)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rage names only whether the acting character enters or extends "
            "it, or, for elapsed, the attestation of its time",
        )
    index = character.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the character's exact binding authority was not resolved",
        )
    certificate = certify(Operation.RAGE, index)
    state = character.stored.state
    if not _holds(index, state, RAGE):
        raise _refuse(RefusalKind.INVALID_SELECTION, "the character has no Rage")
    found = for_holder(terms(index), index, state)
    if found.persistent and mode in ("extend", "elect"):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"with {PERSISTENT_RAGE} the character's Rage lasts its span without "
            "being extended, so there is nothing to extend or elect",
        )
    if found.entry_cost is not ActionCost.BONUS_ACTION:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            "Rage's typed entry cost is not the Bonus Action this runtime spends",
        )
    if state.active_effects is None:
        raise _refuse(RefusalKind.MISSING_STATE, "the character records no effects")
    standing = active(character)
    if mode == "elapsed":
        return _timed(proposal, character, found, certificate, standing)
    if mode == "elect":
        # The player's own standing choice, no action: asked openly whenever
        # they change it, so a later attack (shown or hidden) applies it.
        if proposal.visibility is RollVisibility.HIDDEN:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "a Rage election is the player's own choice, asked openly",
            )
        if standing is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character has no Rage whose election could change",
            )
        _still_standing(character, index, found, standing)
        if not _electable(index):
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{RAGE} types no combat benefit or attack means of extension "
                "under this binding: there is nothing to elect",
            )
        return PreparedRage(mode, character, found, certificate, standing=standing)
    blocked = cannot_act(character, ActionCost.BONUS_ACTION)
    if blocked:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the character cannot take a Bonus Action ({blocked})",
        )
    if mode == "enter":
        if proposal.visibility is RollVisibility.HIDDEN:
            # Entry asks the player's standing election (C19): asked for a
            # hidden proposal, the question would reveal it.
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "entering Rage is the character's own visible Bonus Action; "
                "it is proposed shown",
            )
        if standing is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character's Rage is already active; it is extended on its "
                "next turn",
            )
        anchors = state.rest_anchors
        unsettled = anchors.episode if anchors is not None else None
        if unsettled is not None and unsettled.stopped_by is not None:
            # What the interruption earned (and a waiting Persistent Rage
            # regain) counts the uses spent before it, never this Rage's.
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"rest {unsettled.instance_id} has an unsettled interruption: "
                "settle it first (rest_step: interrupt), then enter Rage",
            )
        refused_in = found.entry_refused_in
        if refused_in is None:
            # A source record (overrides were refused in terms) that predates
            # C18: classes.md:236's armor clause is untyped, so no entry.
            raise _refuse(
                RefusalKind.INCOMPATIBLE_CERTIFICATION,
                f"{RAGE}/rage types no entry restriction under this binding "
                "(C18, schema 30): entry is not certified on it",
            )
        armor = _armor(character, index, refused_in.value)
        if armor is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character wears {armor}, and {RAGE}/rage is not entered "
                f"in {refused_in.value} armor",
            )
        _concentrating(character)
        counter = _counter(state, found.uses.entitlement_key)
        assert counter.maximum is not None  # noqa: S101 — _counter checked
        if counter.expended + found.uses.expended_per_use > counter.maximum:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character has no Rage left ({counter.expended} of "
                f"{counter.maximum} expended)",
            )
        from afterworlds.pipeline.rpg.auras import mindless_entry

        mindless_entry(character)  # refuses an untyped Mindless Rage it would end
        return PreparedRage(mode, character, found, certificate, counter=counter)
    if standing is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no Rage to extend"
        )
    _still_standing(character, index, found, standing)
    _concentrating(character)
    return PreparedRage(mode, character, found, certificate, standing=standing)


def _timed(
    proposal: RollProposal,
    character: TurnCharacter,
    found: Terms,
    certificate: Certificate,
    standing: ActiveEffect | None,
) -> PreparedRage:
    """Validate the GameMaster's attestation of a standing Rage's total
    elapsed time: its own instance, never less than what is recorded."""
    attestation = proposal.attestation
    assert attestation is not None  # noqa: S101 — prepare checked
    if attestation.elapsed_seconds is None or attestation.elapsed_hours is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a Rage's elapsed time is attested in total seconds since it was "
            "entered",
        )
    if standing is None or standing.instance_id != attestation.instance_id:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.instance_id!r} is not the character's standing Rage",
        )
    assert character.index is not None  # noqa: S101 — prepare checked
    _still_standing(character, character.index, found, standing)
    recorded = standing.elapsed_seconds or 0
    if attestation.elapsed_seconds < recorded:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.elapsed_seconds} seconds contradicts the {recorded} "
            "already attested for this Rage: its time only moves forward",
        )
    return PreparedRage(
        "elapsed",
        character,
        found,
        certificate,
        standing=standing,
        elapsed=attestation.elapsed_seconds,
    )


def _effect(
    holder: TurnCharacter,
    operation: Literal["apply_effect", "end_effect"],
    value_json: str,
) -> SheetEffect:
    return SheetEffect(
        target="rage",
        operation=operation,
        value_json=value_json,
        subject_kind="character",
        subject_id=holder.subject_id,
    )


def _end(holder: TurnCharacter, standing: ActiveEffect) -> SheetEffect:
    return _effect(
        holder, "end_effect", json.dumps({"instance_id": standing.instance_id})
    )


def _elapsed(
    prepared: PreparedRage,
    standing: ActiveEffect,
    total: int,
    provenance: dict[str, object],
) -> tuple[tuple[SheetEffect, ...], str]:
    """The attested total recorded on the Rage, or its end at the longest
    duration. The same total again changes nothing."""
    character, cap = prepared.character, prepared.terms.cap_seconds
    recorded = standing.elapsed_seconds or 0
    effects: tuple[SheetEffect, ...] = ()
    if total >= cap:
        result = "ended"
        effects = (_end(character, standing),)
    elif total == recorded:
        result = "unchanged"
    else:
        result = "recorded"
        timed = standing.model_copy(update={"elapsed_seconds": total})
        effects = (
            _end(character, standing),
            _effect(character, "apply_effect", timed.model_dump_json()),
        )
    provenance |= {
        "effect": standing.instance_id,
        "elapsed_seconds_before": recorded,
        "elapsed_seconds": total,
        "longest_seconds": cap,
        "result": result,
    }
    return effects, json.dumps(provenance, sort_keys=True)


def _reelect(
    character: TurnCharacter,
    standing: ActiveEffect,
    dice: object | None,
    provenance: dict[str, object],
) -> tuple[tuple[SheetEffect, ...], str]:
    """``elect``: the player's new standing election, asked as on entry,
    recorded on the same Rage instance; nothing else about it changes. The
    preflight (no *dice*), or a call with no decision source (as on entry),
    cannot ask: it records nothing, never a choice made for the player, and
    never refuses after the Turn's earlier operations."""
    chosen = None if dice is None else _elect(character, dice)
    if chosen is None:
        provenance |= {"effect": standing.instance_id, "result": "not_asked"}
        return (), json.dumps(provenance, sort_keys=True)
    elected = standing.model_copy(update={"selections": chosen})
    provenance |= {
        "effect": standing.instance_id,
        "extension_election_before": (
            None
            if standing.selections is None
            else sorted(m.value for m in election_of(standing))
        ),
        "extension_election": sorted(m.value for m in election_of(elected)),
    }
    return (
        _end(character, standing),
        _effect(character, "apply_effect", elected.model_dump_json()),
    ), json.dumps(provenance, sort_keys=True)


def resolve(
    prepared: PreparedRage,
    coordination: TurnCoordination | None,
    *,
    instance_id: str | None = None,
    dice: object | None = None,
) -> tuple[tuple[SheetEffect, ...], str]:
    """The effects of a prepared ``rage`` and its provenance. Entered or
    extended, the Rage lasts until the end of the character's next turn after
    the active one, whose instance it records; only the preflight's view (an
    *instance_id* given) is computed without the turn. An elapsed-time
    attestation needs no turn. Entering asks the player's standing extension
    election through *dice*'s decision source (:func:`_elect`)."""
    character = prepared.character
    me = _ref(character)
    standing = prepared.standing
    provenance: dict[str, object] = {
        "operation": Operation.RAGE.value,
        "rage": prepared.mode,
        "certificate": prepared.certificate.as_json(),
        "authorities": prepared.terms.authorities,
    }
    if prepared.mode == "elapsed":
        assert standing is not None and prepared.elapsed is not None  # noqa: S101
        return _elapsed(prepared, standing, prepared.elapsed, provenance)
    if prepared.mode == "elect":
        assert standing is not None  # noqa: S101 — prepare checked
        return _reelect(character, standing, dice, provenance)
    turn = coordination.active if coordination is not None else None
    instance = turn.instance if turn is not None and turn.subject == me else None
    if instance is None and (coordination is not None or instance_id is None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "Rage is entered or extended on the character's own turn",
        )
    persistent = prepared.terms.persistent
    effect = (
        _lasting(character, standing, instance)
        if standing is not None
        else ActiveEffect(
            instance_id=instance_id if instance_id is not None else new_id(),
            source=GrantSource(record_key=RAGE, component_key="rage"),
            concentration=False,
            caster=me,
            ends=_ends(me, instance, persistent),
            elapsed_seconds=0,
            # Nothing extends a Persistent Rage: no election is asked.
            selections=(
                None
                if instance_id is not None or persistent
                else _elect(character, dice)
            ),
        )
    )
    effects: list[SheetEffect] = []
    provenance |= {
        "effect": effect.instance_id,
        "lasts_until_end_of_turn_after": None if persistent else instance,
        "elapsed_seconds": effect.elapsed_seconds,
    }
    if persistent:
        provenance["lasts_seconds"] = prepared.terms.cap_seconds
    if effect.selections is not None:
        provenance["extension_election"] = sorted(m.value for m in election_of(effect))
    if standing is not None:
        effects.append(_end(character, standing))
    effects.append(_effect(character, "apply_effect", effect.model_dump_json()))
    if prepared.mode == "enter":
        from afterworlds.pipeline.rpg.auras import MINDLESS_RAGE, mindless_entry

        ended = mindless_entry(character)
        if ended:
            # Mindless Rage (#231 M1): entering ends a Charmed or Frightened.
            effects += ended
            provenance[MINDLESS_RAGE] = sorted(e.target for e in ended)
            assert character.index is not None  # noqa: S101 — prepare checked
            provenance["authorities"] = {
                **prepared.terms.authorities,
                f"feature:{MINDLESS_RAGE}": certify_template(
                    character.index, MINDLESS_RAGE
                ),
            }
    counter = prepared.counter
    if counter is not None:
        spent = counter.model_copy(
            update={"expended": counter.expended + prepared.terms.uses.expended_per_use}
        )
        effects.append(
            SheetEffect(
                target="usage_counter",
                operation="set",
                value_json=spent.model_dump_json(),
                subject_kind="character",
                subject_id=character.subject_id,
            )
        )
        provenance["uses"] = {
            "counter": counter.counter_id,
            "expended_before": counter.expended,
            "expended_after": spent.expended,
            "maximum": counter.maximum,
        }
    return tuple(effects), json.dumps(provenance, sort_keys=True)
