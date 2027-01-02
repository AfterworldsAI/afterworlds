"""Short and Long Rests as episodes — CRD Issue 15d (#231).

A rest is one persistent episode on the acting character
(:class:`~afterworlds.models.dnd5e_state.RestEpisode`, in ``rest_anchors``),
moved through normal GameMaster Turns by ``rest`` with a ``rest_step``:

* ``start`` — code names it (``rest-<n>``, once). The typed start
  requirement (``glossary.*_rest/starting``) is judged now, on the Hit Points
  the character has now; a Long Rest also needs the typed 16 hours since the
  last one ended (``glossary.long_rest/frequency``), which the GameMaster
  attests naming that rest.
* ``interrupt`` — the GameMaster attests the time rested in the running
  segment before the interruption. Initiative and damage the application
  executed are recorded by code as they happen (:mod:`.rest_marks`), and only
  code may name them; the GameMaster names what the application does not own
  (a spell other than a cantrip; exertion, attesting its own length against
  the typed hours). Each event must be one
  the typed ``rest_interruption`` lists. A Long Rest confers a Short Rest's
  benefits only if the segment since its start or latest resumption lasted the
  typed hour (Owner ruling, fresh hour); a Short Rest confers none and is over.
* ``resume`` — a Long Rest, on the typed ``rest_resumption``: a new segment.
* ``finish`` — after the typed length: a Short Rest's ``rest_duration``, a Long
  Rest's ``rest_minimum_duration`` (or the species' typed ``rest_alternative``,
  an Elf's Trance) plus the typed hours per interruption, counted over every
  segment rested; and what the character did, as the GameMaster attests it
  (``rest_activity``), within the typed ``rest_activity`` bounds.
* ``abandon`` — ends it, with no benefit; never while an interruption the
  application recorded is unsettled.

Every step after ``start`` names the episode's current ``segment``
(``rest-<n>.<k>``, a new one at each resumption), so a step proposed again,
after a resumption or a reload, is stale before any effect. An interruption
the application recorded is settled in combat or on a turn too
(:mod:`.economy`): what it earned is the character's from that moment.

The time each timed step attests also counts on a Rage that stood when the
rest began or was resumed (anchored on the episode), with or without
benefits: at least its anchored time plus the rest since (and an attested
exertion's own length, which is never rested), ending it at the typed longest
duration. Each resumption re-anchors it at its current total.

Benefits (a finished rest's, and a Short Rest's on a qualifying interruption)
run through one function: typed ``feature_uses`` regains come back (bound to
the feature record that types them), and a Long Rest restores all lost Hit
Points (typed ``healing``) and removes one Exhaustion level (typed
``condition_level``, CRD Issue 15d M2 P0-01). Every untyped benefit that
would change the character is refused by name before anything is written; a
rest's optional
changes (:data:`REST_OPTIONS`, the High Elf cantrip) are asked of the player,
declining keeps everything, taking one is refused by name. A species' typed
Heroic Inspiration gain on a Long Rest (Human Resourceful) is written in the
same record; one already held is a duplicate, lost in the story's
one-character group (ADR-015c), with nothing asked.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Any, Literal

from afterworlds.ingestion.mechanical.representation import (
    _CALENDAR_SECONDS,
    ConditionKind,
    ConditionLevelFact,
    CreatureEntryUsageFact,
    FeatureUsesFact,
    HealingFact,
    HeroicInspirationGainFact,
    HeroicInspirationLimitFact,
    LevelDirection,
    RestActivityFact,
    RestActivityLevel,
    RestAlternativeFact,
    RestBenefitFact,
    RestDurationFact,
    RestInterruptionFact,
    RestKind,
    RestMinimumDurationFact,
    RestResumptionFact,
    RestStartRequirementFact,
    RetryRestrictionFact,
    SwapScope,
    UsageKind,
    UsageLimitRuleFact,
    UsageRuleKind,
    WeaponMasteryChoiceFact,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ConditionInstance,
    CreatureState,
    Dnd5eCharacterState,
    OptionChoice,
    RecordChoice,
    RestAnchors,
    RestEpisode,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.rpg import (
    LifecycleAttestation,
    RestActivity,
    RollProposal,
    SheetEffect,
)
from afterworlds.pipeline.rpg import (
    mastery_legality,
    metabolism,
    open_maximum,
    orc,
    rage,
    recovery,
    riders,
    sheet_legality,
    species_traits,
)
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Certificate,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.checks import _features
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.dice import DecisionOption, DecisionRequest, decide
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
    with_effects,
)

__all__ = ["REST_OPTIONS", "PreparedRest", "prepare", "resolve"]

_KINDS: dict[str, RestKind] = {
    "short": RestKind.SHORT_REST,
    "long": RestKind.LONG_REST,
}
_RECORDS: dict[RestKind, str] = {
    RestKind.SHORT_REST: "glossary.short_rest",
    RestKind.LONG_REST: "glossary.long_rest",
}
_NAMES = {RestKind.SHORT_REST: "Short Rest", RestKind.LONG_REST: "Long Rest"}
#: Interruptions the application executes and records itself.
_EXECUTED = frozenset({"rolling_initiative", "taking_damage"})
#: Per step: the rest selections it may name besides ``rest_step``.
_STEP_SELECTIONS: dict[str, frozenset[str]] = {
    "start": frozenset({"rest"}),
    "interrupt": frozenset(
        {"rest_interruption", "hit_point_dice", "rest_options", "rest_activity"}
    ),
    "resume": frozenset(),
    "finish": frozenset({"hit_point_dice", "rest_options", "rest_activity"}),
    "abandon": frozenset(),
}
_REST_SELECTIONS = (
    "rest",
    "rest_interruption",
    "hit_point_dice",
    "rest_options",
    "rest_activity",
)
#: The selections a ``rest`` never names: a ``rage``'s others, less the
#: rest's own and ``subject`` (the creature resting, :func:`_resting`), and
#: ``rage`` itself.
_OTHER_SELECTIONS = (
    *(
        n
        for n in rage._OTHER_SELECTIONS
        if n not in (*_REST_SELECTIONS, "rest_step", "subject")
    ),
    "rage",
)
#: Where the typed limited-usage notations say how a creature's uses return
#: (``monsters.md``:427-433).
_LIMITED_USAGE = ("monsters.parts_of_a_stat_block", "limited_usage")
#: The counted entry usages a creature's counters record.
_COUNTED = {
    UsageKind.RECHARGE: UsageRuleKind.RECHARGE,
    UsageKind.PER_DAY: UsageRuleKind.PER_DAY,
}

_SHORT, _LONG = frozenset({RestKind.SHORT_REST}), frozenset({RestKind.LONG_REST})
_BOTH = _SHORT | _LONG
#: Optional changes finishing a rest offers the holder of a class feature
#: (SRD 5.2.1 ``classes.md``, each "Whenever/When you finish a ... Rest, you
#: can ..."), by rest. The player is asked; declining keeps everything;
#: taking runs each typed Weapon Mastery swap as its own decisions (#231 M2)
#: and names every untyped change as held, not executed. The High Elf's cantrip
#: (``character-origins.md``:216) is checked with the species.
REST_OPTIONS: tuple[tuple[str, frozenset[RestKind], str], ...] = (
    ("classes.barbarian.weapon_mastery", _LONG, "change a Weapon Mastery choice"),
    ("classes.fighter.weapon_mastery", _LONG, "change a Weapon Mastery choice"),
    ("classes.paladin.weapon_mastery", _LONG, "change Weapon Mastery choices"),
    ("classes.ranger.weapon_mastery", _LONG, "change Weapon Mastery choices"),
    ("classes.rogue.weapon_mastery", _LONG, "change Weapon Mastery choices"),
    ("classes.cleric.spellcasting", _LONG, "change prepared spells"),
    ("classes.druid.spellcasting", _LONG, "change prepared spells"),
    ("classes.paladin.spellcasting", _LONG, "replace a prepared spell"),
    ("classes.ranger.spellcasting", _LONG, "replace a prepared spell"),
    (
        "classes.wizard.spellcasting",
        _LONG,
        "change prepared spells or replace a cantrip",
    ),
    ("classes.druid.wild_shape", _LONG, "replace a known Wild Shape form"),
    (
        "classes.druid.circle_of_the_land.circle_of_the_land_spells",
        _LONG,
        "choose a type of land",
    ),
    (
        "classes.druid.circle_of_the_land.natural_recovery",
        _SHORT,
        "recover spell slots",
    ),
    ("classes.ranger.hunter.hunters_prey", _BOTH, "swap the Hunter's Prey option"),
    (
        "classes.ranger.hunter.defensive_tactics",
        _BOTH,
        "swap the Defensive Tactics option",
    ),
    ("classes.sorcerer.sorcerous_restoration", _SHORT, "regain Sorcery Points"),
    (
        "classes.warlock.fiend_patron.fiendish_resilience",
        _BOTH,
        "choose a damage type",
    ),
    (
        "classes.warlock.eldritch_invocation_options.pact_of_the_tome",
        _BOTH,
        "conjure a Book of Shadows",
    ),
    ("classes.wizard.arcane_recovery", _SHORT, "recover spell slots"),
    ("classes.wizard.memorize_spell", _SHORT, "replace a prepared spell"),
    ("classes.wizard.spell_mastery", _LONG, "replace a mastered spell"),
)
#: Spell slot pools a Short Rest leaves as they are: each class's
#: Spellcasting slots return only on a Long Rest (``classes.md``, "You regain
#: all expended slots when you finish a Long Rest"). Any other pool (Pact
#: Magic returns on a Short Rest too, :8917) is refused when expended.
_LONG_REST_SLOTS = frozenset(
    f"classes.{c}.spellcasting"
    for c in ("bard", "cleric", "druid", "paladin", "ranger", "sorcerer", "wizard")
)
_ELF, _HUMAN = "character_origins.elf", "character_origins.human"
_TIRELESS = "classes.ranger.tireless"
#: "Finishing a Long Rest removes 1 of your Exhaustion levels" (typed C27
#: ``condition_level``; CRD Issue 15d M2, P0-01).
_REMOVING_EXHAUSTION = ("glossary.exhaustion", "removing_exhaustion_levels")
#: Exhaustion a Long Rest cannot remove: it "can't be removed until the
#: creature drinks [eats] the full amount ... required for a day"
#: (``rules-glossary.md``:688, :1068). Water and food taken are not judged
#: yet, so a rest with only these levels to remove refuses by name.
_INTAKE_HELD = frozenset({"glossary.dehydration", "glossary.malnutrition"})


def _refuse(kind: RefusalKind, detail: str) -> AdjudicationRefusal:
    return AdjudicationRefusal(kind, detail)


def _untyped(detail: str) -> AdjudicationRefusal:
    return _refuse(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        f"{detail}, and that rest benefit is prose under this binding; nothing "
        "was written",
    )


#: ``offer``: a companion's duplicate, which the GameMaster may give to a
#: hero lacking Heroic Inspiration (A-21).
_Inspiration = Literal["gained", "lost", "unknown", "offer"]


@dataclass(frozen=True)
class _Benefits:
    """What a rest confers on this character, as it will be written."""

    kind: RestKind
    #: The counters given back.
    regained: tuple[tuple[UsageCounter, UsageCounter], ...]
    authorities: dict[str, str]
    #: A Long Rest's Hit Points before; ``None`` when none are restored.
    hit_points_before: int | None
    #: The optional changes the player was asked about and declined.
    declined: tuple[str, ...]
    #: Human Resourceful on a Long Rest (:func:`_resourceful`).
    inspired: _Inspiration | None = None
    #: A creature recording no usage counters: ``True`` when this rest gives
    #: back every use its stat block counts, so its counters are recorded
    #: (none spent); ``False`` when they stay unknown; ``None`` otherwise.
    uses_recorded: bool | None = None
    #: The Exhaustion instance a Long Rest takes one level from
    #: (:func:`_exhaustion`), as it stood.
    exhaustion: ConditionInstance | None = None
    #: A Long Rest's typed fixed restorations (:func:`_restores`), by effect
    #: target, in the order written.
    restored: tuple[tuple[str, object], ...] = ()
    #: A Short Rest's Hit Point Dice are spent (:func:`.recovery.hit_point_dice`).
    spends_dice: bool = False
    #: The Weapon Mastery features whose typed swap the player takes.
    swaps: tuple[str, ...] = ()
    #: Untyped optional changes the player takes: held, named, not executed.
    held_changes: tuple[str, ...] = ()
    #: A Lay on Hands pool never recorded, recorded full by the Long Rest
    #: that replenishes it (:func:`.recovery.unrecorded_pool`).
    recorded_pool: UsageCounter | None = None
    #: Timed effects whose remaining span the rest's time covers: ended.
    outlasted: tuple[ActiveEffect, ...] = ()


@dataclass(frozen=True)
class _RageTime:
    """A standing Rage's time once this step's rest is counted."""

    standing: ActiveEffect
    total: int
    cap: int
    authorities: dict[str, str]


@dataclass(frozen=True)
class PreparedRest:
    step: str
    character: TurnCharacter
    certificate: Certificate
    episode: RestEpisode
    #: ``rest_anchors`` as this step leaves them.
    anchors: RestAnchors
    benefits: _Benefits | None = None
    #: The step's own facts for the record (time, event, credit).
    detail: dict[str, object] | None = None
    rage_time: _RageTime | None = None
    #: The creature the GameMaster names resting (``subject``); ``None``:
    #: the acting character.
    creature: TurnCreature | None = None
    #: The open classed companion the GameMaster names resting (A-20).
    companion: TurnCharacter | None = None

    @property
    def resting(self) -> TurnSubject:
        return self.creature or self.companion or self.character


def _rage_time(
    index: AuthorityIndex, character: TurnSubject, episode: RestEpisode, rested: int
) -> _RageTime | None:
    """A standing Rage after *rested* seconds of this rest's game time in
    all (an interruption's attested exertion included): at least
    its time at the rest's anchor plus the rest since (time between segments
    is not counted, so this is a lower bound; a total already attested higher
    stands). Absolute, so applying it twice changes nothing."""
    if not isinstance(character, TurnCharacter):
        return None  # a creature holds no Rage
    standing = rage.active(character)
    if standing is None:
        return None
    if standing.instance_id != episode.rage_instance:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"Rage {standing.instance_id} was not standing when rest "
            f"{episode.instance_id} began or was resumed; attest its time "
            "(rage: elapsed) first",
        )
    terms = rage.for_holder(rage.terms(index), index, character.stored.state)
    total = max(
        standing.elapsed_seconds or 0,
        episode.rage_seconds + rested - episode.rage_rested_from,
    )
    return _RageTime(standing, total, terms.cap_seconds, terms.authorities)


def _anchored(character: TurnSubject, episode: RestEpisode) -> RestEpisode:
    """*episode* anchoring a Rage standing now at its current total, even
    the one already anchored: time attested on it while the rest was
    interrupted (``rage: elapsed``) is the new base, the rest's own time
    already in that total is not counted again."""
    if not isinstance(character, TurnCharacter):
        return episode
    standing = rage.active(character)
    if standing is None:
        return episode
    return episode.model_copy(
        update={
            "rage_instance": standing.instance_id,
            "rage_seconds": standing.elapsed_seconds or 0,
            "rage_rested_from": episode.rested_seconds,
        }
    )


def _uses_of(
    index: AuthorityIndex, counter: UsageCounter
) -> tuple[FeatureUsesFact, str] | None:
    """The typed ``feature_uses`` counting *counter*, with the feature record
    it is on: a feature its class grants, counted from that class's column of
    the counter's key."""
    owner = counter.source.record_key
    # A feature the progression grants at several levels (Action Surge at 2
    # and 17) is one record: read its facts once; distinct facts still refuse.
    features = dict.fromkeys(e.entitlement_key for e in index.progression(owner))
    found = [
        (f, feature)
        for feature in features
        for f in facts_of(index, feature)
        if isinstance(f, FeatureUsesFact)
        and f.count_from.record_key == owner
        and f.entitlement_key == counter.entitlement_key
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"two typed uses count {owner}'s {counter.entitlement_key!r}",
        )
    return found[0] if found else None


def _regained(
    index: AuthorityIndex, state: Dnd5eCharacterState, kind: RestKind
) -> tuple[tuple[tuple[UsageCounter, UsageCounter], ...], dict[str, str]]:
    """Each expended counter as this rest leaves it, or a refusal naming the
    first whose recovery is not typed."""
    out = []
    authorities: dict[str, str] = {}
    for counter in state.usage_counters or ():
        if counter.expended == 0:
            continue
        # Relentless Rage's DC and Persistent Rage's regain (C20): their own
        # typed rests, read where Rage's uses are (a credited Short Rest too);
        # Relentless Endurance's use (C24) on its typed rest.
        reset = (
            rage.rest_reset(index, counter, kind)
            or orc.rest_reset(index, counter, kind)
            # #231 M2: the active species traits' uses (C28) on their rests.
            or species_traits.rest_reset(index, counter, kind)
            # #231 M2: Uncanny Metabolism's use (C28 healing) on its rest.
            or metabolism.rest_reset(index, counter, kind)
        )
        if reset is not None:
            after, by = reset
            authorities |= by
            if after is not None:
                out.append((counter, after))
            continue
        if counter.counter_id == recovery.LAY_ON_HANDS_COUNTER:
            # The pool refills on its typed rest (C28 ``healing_pool``, M2 D4).
            record, component = recovery.LAY_ON_HANDS
            pools = recovery.typed_facts(
                index, record, component, recovery.HEALING_POOL
            )
            if len(pools) != 1:
                raise _untyped(f"the character has drawn on {record}")
            authorities[f"source:{record}"] = certify_template(index, record)
            if pools[0].replenished_on is kind:
                out.append((counter, counter.model_copy(update={"expended": 0})))
            continue
        found = None if counter.item_id is not None else _uses_of(index, counter)
        if found is None:
            raise _untyped(f"the character has expended uses of {counter.counter_id}")
        uses, feature = found
        regain = [r for r in uses.regain if r.on is kind]
        # The regain rests on the class (the count) and the feature (the fact).
        for record in (counter.source.record_key, feature):
            authorities[f"source:{record}"] = certify_template(index, record)
        if not regain:
            continue  # this rest gives none back (the source says when)
        back = counter.expended if regain[0].all_uses else regain[0].uses or 0
        after = counter.model_copy(update={"expended": max(0, counter.expended - back)})
        out.append((counter, after))
    return tuple(out), authorities


def _one[F](index: AuthorityIndex, record: str, component: str, family: type[F]) -> F:
    found = [f for f in facts_of(index, record, component) if isinstance(f, family)]
    if len(found) != 1:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{record}/{component} types no single {family.__name__}",
        )
    return found[0]


def _exhaustion(
    index: AuthorityIndex, state: Dnd5eCharacterState | CreatureState, who: str
) -> tuple[ConditionInstance | None, dict[str, str]]:
    """The Exhaustion instance a finished Long Rest takes one level from, by
    the typed rule (one level, removed), with the record it rests on; or
    ``None`` with nothing read when the subject has no Exhaustion. Levels add
    across instances (:func:`.conditions.d20_reduction`), so which one loses
    the level changes no total: the latest a Long Rest may remove. Only
    levels that cannot be removed yet (:data:`_INTAKE_HELD`) refuse."""
    found = [
        c for c in state.conditions or () if c.condition is ConditionKind.EXHAUSTION
    ]
    if not found:
        return None, {}
    rule = _one(index, *_REMOVING_EXHAUSTION, ConditionLevelFact)
    if (rule.condition, rule.direction, rule.amount, rule.all_levels) != (
        ConditionKind.EXHAUSTION,
        LevelDirection.REMOVE,
        1,
        False,
    ):
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{'/'.join(_REMOVING_EXHAUSTION)} is not the removal of one Exhaustion "
            "level under this binding",
        )
    removable = [
        c for c in found if c.source is None or c.source.record_key not in _INTAKE_HELD
    ]
    if not removable:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{who}'s Exhaustion came from dehydration or malnutrition, which "
            "can't be removed until the full day's water or food is taken, and "
            "that is not judged yet; nothing was written",
        )
    record = _REMOVING_EXHAUSTION[0]
    return removable[-1], {f"source:{record}": certify_template(index, record)}


#: Where the release types a Long Rest's fixed benefits (since C28).
_RESTORING = (
    ("glossary.long_rest", "benefits"),
    ("play.damage_and_healing", "duration"),
)


def _restores(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[tuple[tuple[str, object], ...], dict[str, str]]:
    """What a finished Long Rest restores beside Hit Points (C28
    ``rest_benefit``, M2 D4): the maximum's reduction ended, temporary Hit
    Points ended, all spent Hit Point Dice regained, reduced ability scores
    returned to normal; each as an absolute effect value. One that would
    change the character and is not typed refuses by name, before anything
    is written."""
    typed: dict[str, str] = {}
    for record, component in _RESTORING:
        for fact in recovery.typed_facts(index, record, component, RestBenefitFact):
            if fact.on is RestKind.LONG_REST:
                typed[fact.kind.value] = record
    hp = state.hit_points
    assert hp is not None  # noqa: S101 — prepare checked
    wanted = (
        (
            bool(hp.maximum_reduction),
            "restore_hit_point_maximum",
            "the character's Hit Point maximum is reduced",
            "hit_point_maximum_reduction",
            None,
        ),
        (
            bool(hp.temporary),
            "end_temporary_hit_points",
            "the character has temporary Hit Points",
            "temporary_hp",
            0,
        ),
        (
            any(p.expended for p in state.hit_point_dice or ()),
            "regain_all_spent_hit_point_dice",
            "the character has spent Hit Point Dice",
            "hit_point_dice",
            [
                p.model_copy(update={"expended": 0}).model_dump(mode="json")
                for p in state.hit_point_dice or ()
            ],
        ),
        (
            any(a.amount < 0 for a in state.ability_adjustments or ()),
            "restore_reduced_ability_scores",
            "an ability score of the character is reduced",
            "ability_adjustments",
            [
                a.model_dump(mode="json")
                for a in state.ability_adjustments or ()
                if a.amount >= 0
            ],
        ),
    )
    out: list[tuple[str, object]] = []
    authorities: dict[str, str] = {}
    for due, kind, what, target, value in wanted:
        if not due:
            continue
        if kind not in typed:
            raise _untyped(what)
        authorities[f"source:{typed[kind]}"] = certify_template(index, typed[kind])
        out.append((target, value))
    return tuple(out), authorities


def _rule[F](
    index: AuthorityIndex, kind: RestKind, component: str, family: type[F]
) -> F:
    """The one typed rule of *kind*'s record at *component* naming *kind*
    (schema 31 for all but a Short Rest's length), or a refusal: a binding
    without it executes no such step."""
    record = _RECORDS[kind]
    found = [
        f
        for f in facts_of(index, record, component)
        if isinstance(f, family) and getattr(f, "rest", None) is kind
    ]
    if not found:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            f"{record}/{component} types no {family.__name__} under this binding",
        )
    if len(found) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record}/{component} types two {family.__name__} facts",
        )
    return found[0]


def _interval(
    index: AuthorityIndex,
    anchors: RestAnchors,
    attestation: LifecycleAttestation | None,
) -> None:
    """A Long Rest starts the typed 16 hours after the last one ended, as the
    GameMaster attests naming that rest."""
    gap = _one(index, "glossary.long_rest", "frequency", RetryRestrictionFact)
    seconds = _CALENDAR_SECONDS.get(gap.unit)
    if seconds is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY, "the Long Rest interval has no length"
        )
    last = anchors.last_long_rest_marker
    if last is None:
        if attestation is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "the character records no earlier Long Rest to time this one from",
            )
        return
    if (
        attestation is None
        or attestation.instance_id != last
        or attestation.elapsed_seconds is None
    ):
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"attest the game time from the end of the character's last Long Rest "
            f"({last}) to now (attestation: instance_id {last!r}, elapsed_seconds)",
        )
    if attestation.elapsed_seconds < gap.amount * seconds:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a Long Rest starts at least {gap.amount} {gap.unit.value}s after "
            f"the last one ended; {attestation.elapsed_seconds} seconds are attested",
        )


def _held(state: Dnd5eCharacterState, index: AuthorityIndex) -> set[str]:
    """The :data:`REST_OPTIONS` features the character holds: gained by
    class level (a subclass's, conservatively, by holding the subclass), or
    chosen (an invocation)."""
    keys = frozenset(k for k, _, _ in REST_OPTIONS)
    chosen = {
        s.record_key
        for c in state.choices or ()
        for s in c.selected
        if isinstance(s, RecordChoice)
    }
    return (_features(state, index, keys) | chosen) & keys


def _human(state: Dnd5eCharacterState) -> bool:
    return state.species is not None and state.species.record_key == _HUMAN


def _high_elf(state: Dnd5eCharacterState) -> bool:
    return (
        state.species is not None
        and state.species.record_key == _ELF
        and any(
            isinstance(s, VocabularyChoice)
            and s.vocabulary == "elven_lineage"
            and s.value == "high_elf"
            for c in state.choices or ()
            for s in c.selected
        )
    )


_LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")


def _resourceful(
    index: AuthorityIndex, state: Dnd5eCharacterState
) -> tuple[_Inspiration | None, dict[str, str]]:
    """A Long Rest's typed Heroic Inspiration gain from the character's
    species (Human Resourceful): ``gained``; a duplicate ``lost``;
    ``unknown`` whether held before (the state records nothing; both ways
    end with one, under the typed limit); ``None`` none typed; with the
    records it rests on. A species gain not
    typed under this binding refuses by name when it would change anything:
    as an override when one changed the species record, as prose otherwise.

    ``unknown`` is the adapter's own fail-safe reading, not a play path: a
    sheet recording no ``heroic_inspiration`` is not ready (2b F12, missing
    is not ``False``), so its Turn fails closed at the readiness gate before
    any rest step; ADR-015c admits only a ready sheet to play.

    shortcut: the group is the story's one accepted player character
    (ADR-015c), so no one lacks a duplicate and it is lost unasked; a
    multi-character group would ask the player to give it to one who lacks it.
    """
    record = state.species.record_key if state.species is not None else None
    gains = [
        f
        for f in (facts_of(index, record) if record is not None else ())
        if isinstance(f, HeroicInspirationGainFact)
        and f.on_finishing is RestKind.LONG_REST
    ]
    if len(gains) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record} types two Heroic Inspiration gains on a Long Rest",
        )
    held = state.heroic_inspiration
    if not gains:
        if _human(state) and held is not True:
            # An override that removed the gain is reported as one; only an
            # unmodified record without it is prose under this binding.
            certify_template(index, _HUMAN)
            raise _untyped(
                f"{_HUMAN}/resourceful gives the character Heroic Inspiration"
            )
        return None, {}
    assert record is not None  # noqa: S101 — gains found on it
    authorities = {f"source:{record}": certify_template(index, record)}
    if held is False:
        return "gained", authorities
    # Held, or not recorded (never in play: see above): either way it ends
    # with one, the duplicate lost, but only under the typed limit of one.
    limit = _one(index, *_LIMIT, HeroicInspirationLimitFact)
    if limit.at_most != 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{_LIMIT[0]}/{_LIMIT[1]} lets a character hold {limit.at_most} "
            "Heroic Inspiration",
        )
    # The limit is a governing component of ``rest``: its certificate covers it.
    return ("lost" if held else "unknown"), authorities


def _swap_of(index: AuthorityIndex, key: str, kind: RestKind) -> SwapScope | None:
    """The typed Weapon Mastery swap *kind* allows under *key* (C27
    ``rest_swap``: change one, or any), or ``None``."""
    found = [
        f.rest_swap
        for f in facts_of(index, key)
        if isinstance(f, WeaponMasteryChoiceFact) and f.rest_swap is not None
    ]
    return found[0].change if len(found) == 1 and found[0].after is kind else None


def _options(
    state: Dnd5eCharacterState,
    index: AuthorityIndex,
    kind: RestKind,
    answer: str | None,
    chooser: str = "ask the player",
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """The rest's optional changes for this character, once the player (a
    companion's: the GameMaster, *chooser*) has answered: (declined; the
    typed Weapon Mastery swaps taken, run as decisions in :func:`resolve`,
    M2 D4; the untyped changes taken, held: named in the record, not
    executed); a refusal asks."""
    held = _held(state, index)
    offered = [
        (key, f"{key} ({what})")
        for key, rests, what in REST_OPTIONS
        if key in held and kind in rests
    ]
    if kind is RestKind.LONG_REST and _high_elf(state):
        offered.append(("", f"{_ELF}/elven_lineage (replace the High Elf cantrip)"))
    if not offered:
        if answer is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "this rest offers the character no optional change to answer",
            )
        return (), (), ()
    named = [n for _, n in offered]
    if answer is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{chooser} about this {_NAMES[kind]}'s optional changes, "
            f"{'; '.join(named)} (rest_options: decline or take)",
        )
    if answer == "take":
        # Each change on its own (#231 M2): a typed swap is asked kind by
        # kind (keep is always an option); an untyped one is named as held,
        # never refusing the others.
        swaps = tuple(
            k
            for k, _ in offered
            if _swap_of(index, k, kind) is not None
            # #231 M2: Hunter's Prey's typed option swap (:mod:`.riders`).
            or (
                k == riders.HUNTERS_PREY and kind.value in riders.prey_options(index)[1]
            )
        )
        return (), swaps, tuple(n for k, n in offered if k not in swaps)
    return tuple(named), (), ()


def _slots(state: Dnd5eCharacterState, kind: RestKind) -> None:
    """Refuse expended slots this rest would give back (all on a Long Rest;
    on a Short Rest, any pool but the Long-Rest-only Spellcasting ones)."""
    for pool in state.spell_slot_pools or ():
        if not any(s.expended for s in pool.levels):
            continue
        if kind is RestKind.LONG_REST or pool.source.record_key not in _LONG_REST_SLOTS:
            raise _untyped(f"the character has expended spell slots of {pool.pool_id}")


def _alternative(
    index: AuthorityIndex, state: Dnd5eCharacterState | CreatureState, kind: RestKind
) -> tuple[RestAlternativeFact, str] | None:
    """The typed other way the character's species finishes *kind* (an
    Elf's Trance), with its record."""
    # shortcut: a creature's recorded species grants no typed trance here;
    # read it when a creature's species traits are executed.
    if not isinstance(state, Dnd5eCharacterState) or state.species is None:
        return None
    record = state.species.record_key
    found = [
        f
        for f in facts_of(index, record)
        if isinstance(f, RestAlternativeFact) and f.rest is kind
    ]
    if len(found) > 1:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"{record} types two ways to finish a {_NAMES[kind]}",
        )
    return (found[0], record) if found else None


#: The attested fields each typed bound reads.
_READS = {
    "sleep_at_least_hours": "sleep_seconds",
    "light_activity_at_most_hours": "light_activity_seconds",
    "nothing_more_strenuous_than": "beyond_light_activity",
}


def _activity(
    index: AuthorityIndex,
    state: Dnd5eCharacterState | CreatureState,
    kind: RestKind,
    activity: RestActivity | None,
) -> tuple[int, dict[str, object], dict[str, str]]:
    """The rest's typed least length in seconds (before interruptions), once
    what the character did in it meets the typed bounds, with the record's
    detail and authorities; or a refusal naming the bound."""
    if kind is RestKind.SHORT_REST:
        least = _rule(index, kind, "short_rest", RestDurationFact).hours
    else:
        least = _rule(index, kind, "long_rest", RestMinimumDurationFact).at_least_hours
    rule = _rule(index, kind, kind.value, RestActivityFact)
    other = _alternative(index, state, kind)
    reads = {a for b, a in _READS.items() if getattr(rule, b) is not None}
    ask = (
        f"attest what the character did over the {_NAMES[kind]} (rest_activity: "
        f"{', '.join(sorted(reads))}"
        + (
            f"; or trance_seconds, for {other[1]}'s {other[0].spent_in.value}"
            if other is not None
            else ""
        )
        + ")"
    )
    if activity is None or activity.exertion_seconds is not None:
        raise _refuse(RefusalKind.MISSING_STATE, ask)
    if activity.trance_seconds is not None:
        if other is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the character has no typed other way to finish a {_NAMES[kind]}",
            )
        alternative, record = other
        if any(getattr(activity, a) is not None for a in _READS.values()):
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"a {_NAMES[kind]} finished in {alternative.spent_in.value} attests "
                "only trance_seconds",
            )
        hours = alternative.finish_in_hours
        if activity.trance_seconds < hours * 3600:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{record} finishes a {_NAMES[kind]} in {hours} hours spent in "
                f"{alternative.spent_in.value}; {activity.trance_seconds} seconds "
                "are attested",
            )
        return (
            hours * 3600,
            {"finished_by": alternative.spent_in.value},
            {f"source:{record}": certify_template(index, record)},
        )
    if any(getattr(activity, a) is None for a in reads) or any(
        getattr(activity, a) is not None for a in set(_READS.values()) - reads
    ):
        raise _refuse(RefusalKind.MISSING_STATE, ask)
    sleep, light = activity.sleep_seconds, activity.light_activity_seconds
    if rule.sleep_at_least_hours is not None and (sleep or 0) < (
        rule.sleep_at_least_hours * 3600
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a {_NAMES[kind]} sleeps at least {rule.sleep_at_least_hours} hours; "
            f"{sleep} seconds are attested",
        )
    if rule.light_activity_at_most_hours is not None and (light or 0) > (
        rule.light_activity_at_most_hours * 3600
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a {_NAMES[kind]} has at most {rule.light_activity_at_most_hours} "
            f"hours of light activity; {light} seconds are attested",
        )
    if (
        rule.nothing_more_strenuous_than is RestActivityLevel.LIGHT_ACTIVITY
        and activity.beyond_light_activity
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"a {_NAMES[kind]} has nothing more strenuous than light activity; "
            "abandon it",
        )
    return least * 3600, {"finished_by": "rest"}, {}


def _benefits(
    index: AuthorityIndex,
    character: TurnCharacter,
    kind: RestKind,
    proposal: RollProposal,
    rage_time: _RageTime | None,
) -> _Benefits:
    """What *kind*'s benefits do to this character, a standing Rage timed
    as *rage_time*, or a typed refusal before anything is written."""
    state = character.stored.state
    hp = state.hit_points
    assert hp is not None and state.conditions is not None  # noqa: S101 — checked
    held = {c.condition for c in state.conditions}
    if ConditionKind.UNCONSCIOUS in held:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the character is Unconscious: its own recovery ends that first",
        )
    standing = rage.active(character)
    others = [
        e for e in state.active_effects or () if standing is None or e != standing
    ]
    # #231 M2: a timed effect (Divine Sense, Sacred Weapon, Draconic Flight)
    # whose remaining span the attested rest time covers ends with the rest.
    attested = proposal.attestation
    rested = attested.elapsed_seconds if attested is not None else None
    outlasted = tuple(e for e in others if _outlasted(e, rested))
    others = [e for e in others if e not in outlasted]
    if others:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {others[0].source.record_key} is not executed across "
            "a rest",
        )
    authorities: dict[str, str] = {}
    if rage_time is not None:
        if rage_time.total < rage_time.cap:
            raise _refuse(
                RefusalKind.UNSUPPORTED_CAPABILITY,
                "the standing Rage could outlast this rest's attested time",
            )
        authorities |= rage_time.authorities
    _slots(state, kind)
    if (
        kind is RestKind.SHORT_REST
        and ConditionKind.EXHAUSTION in held
        and _TIRELESS in _features(state, index, frozenset({_TIRELESS}))
    ):
        raise _untyped(f"{_TIRELESS} reduces the character's Exhaustion")
    hit_points_before = None
    inspired: _Inspiration | None = None
    exhausted: ConditionInstance | None = None
    restored: tuple[tuple[str, object], ...] = ()
    spends = False
    # #231 M2 (K-06): a classed companion's rest choices are the GameMaster's.
    chooser = (
        "the GameMaster decides"
        if character.zero_hit_point_treatment is not None
        else "ask the player"
    )
    if kind is RestKind.SHORT_REST:
        if proposal.hit_point_dice is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{chooser} whether the character spends Hit Point Dice on "
                "this Short Rest (hit_point_dice: spend or decline)",
            )
        if proposal.hit_point_dice == "spend":
            # CRD Issue 15d AC2: no die is spent from a pool the class levels
            # do not give; the sheet's repair is named first.
            hold = sheet_legality.hit_point_dice_hold(index, state)
            if hold is not None:
                raise _refuse(RefusalKind.MISSING_STATE, hold)
            # M2 D4: spent one at a time in resolve, under the typed spend
            # (C28 ``hit_point_dice_spend``); untyped, refused here, before
            # any die.
            if not recovery.typed_facts(
                index, *recovery.SHORT_REST_BENEFITS, recovery.HIT_POINT_DICE_SPEND
            ):
                raise _untyped("the player spends Hit Point Dice")
            spends = True
    else:
        if proposal.hit_point_dice is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Hit Point Dice are spent on a Short Rest, not a Long Rest",
            )
        exhausted, removal = _exhaustion(index, state, "the character")
        authorities |= removal
        restored, restoring = _restores(index, state)
        authorities |= restoring
        inspired, inspiration = _resourceful(index, state)
        authorities |= inspiration
        healing = _one(index, "glossary.long_rest", "benefits", HealingFact)
        if not healing.restores_all_hit_points:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                "the Long Rest's typed healing is not the full restoration",
            )
        if open_maximum.rise(index, state) != 0:  # #231 M1 AC2
            open_maximum.refuse(
                index, state, "a Long Rest restores Hit Points to the Hit Point maximum"
            )
        hit_points_before = hp.current
    declined, swaps, untyped = _options(
        state, index, kind, proposal.rest_options, chooser
    )
    regained, uses = _regained(index, state, kind)
    return _Benefits(
        kind,
        regained,
        authorities | uses,
        hit_points_before,
        declined,
        inspired,
        exhaustion=exhausted,
        restored=restored,
        spends_dice=spends,
        swaps=swaps,
        held_changes=untyped,
        recorded_pool=recovery.unrecorded_pool(index, state, kind),
        outlasted=outlasted,
    )


def _outlasted(effect: ActiveEffect, rested: int | None) -> bool:
    """Whether *rested* seconds cover *effect*'s remaining timed span."""
    ends = effect.ends
    if rested is None or ends is None or ends.unit is None or effect.curse:
        return False
    if ends.kind.value != "timed" or ends.unit not in _CALENDAR_SECONDS:
        return False
    span = (ends.amount or 0) * _CALENDAR_SECONDS[ends.unit]
    return span > 0 and span - (effect.elapsed_seconds or 0) <= rested


def _creature_uses(
    index: AuthorityIndex, creature: TurnCreature, kind: RestKind
) -> tuple[tuple[tuple[UsageCounter, UsageCounter], ...], dict[str, str], bool | None]:
    """The creature's spent uses *kind* gives back by the typed limited-usage
    notations (``regain`` or ``also_regain``), with the records they rest on;
    and, when it records no counters (unknown, never assumed unspent),
    whether this rest gives back every use its stat block counts, so that
    none can be spent once it is over."""
    template = creature.stored.state.template_record_key
    record, component = _LIMITED_USAGE
    rules: dict[UsageRuleKind, UsageLimitRuleFact] = {}
    for fact in facts_of(index, record, component):
        if isinstance(fact, UsageLimitRuleFact):
            if fact.kind in rules:
                raise _refuse(
                    RefusalKind.UNSUPPORTED_CAPABILITY,
                    f"{record}/{component} types two {fact.kind.value} rules",
                )
            rules[fact.kind] = fact
    usages = {
        f.entry: f
        for f in facts_of(index, template)
        if isinstance(f, CreatureEntryUsageFact)
    }
    authorities = {
        f"source:{r}": certify_template(index, r) for r in (record, template)
    }

    def back(usage: CreatureEntryUsageFact) -> bool:
        rule = rules.get(_COUNTED[usage.kind])
        if rule is None:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                f"{record}/{component} types no {usage.kind.value} rule under this "
                "binding",
            )
        return kind in rule.regain or kind in rule.also_regain

    counters = creature.stored.state.usage_counters
    if counters is None:
        # Any other usage (legendary, form-only, a required entry) keeps it unknown.
        every = all(u.kind in _COUNTED and back(u) for u in usages.values())
        return (), authorities, every
    out = []
    for counter in counters:
        if not counter.expended:
            continue
        entry = counter.counter_id.removeprefix(f"{template}/")
        usage = usages.get(entry)
        if usage is None or usage.kind not in _COUNTED or entry == counter.counter_id:
            raise _untyped(f"the creature has expended uses of {counter.counter_id}")
        if back(usage):
            out.append((counter, counter.model_copy(update={"expended": 0})))
    return tuple(out), authorities, None


def _creature_benefits(
    index: AuthorityIndex,
    creature: TurnCreature,
    kind: RestKind,
    proposal: RollProposal,
) -> _Benefits:
    """What *kind*'s benefits do to this creature (the same typed rest, with
    no class feature, species option or Rage), or a typed refusal before
    anything is written."""
    state = creature.stored.state
    hp = state.hit_points
    assert hp is not None and state.conditions is not None  # noqa: S101 — checked
    held = {c.condition for c in state.conditions}
    if ConditionKind.UNCONSCIOUS in held:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "the creature is Unconscious: its own recovery ends that first",
        )
    if state.active_effects:
        raise _refuse(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            f"active effect {state.active_effects[0].source.record_key} is not "
            "executed across a rest",
        )
    if proposal.rest_options is not None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a creature's rest offers no optional change to answer",
        )
    hit_points_before = None
    exhausted: ConditionInstance | None = None
    removal: dict[str, str] = {}
    if kind is RestKind.SHORT_REST:
        if proposal.hit_point_dice is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "say whether the creature spends Hit Point Dice on this Short Rest "
                "(hit_point_dice: spend or decline)",
            )
        if proposal.hit_point_dice == "spend":
            raise _untyped("the creature spends Hit Point Dice")
    else:
        if proposal.hit_point_dice is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "Hit Point Dice are spent on a Short Rest, not a Long Rest",
            )
        exhausted, removal = _exhaustion(index, state, "the creature")
        if hp.maximum_reduction:
            raise _untyped("the creature's Hit Point maximum is reduced")
        if hp.temporary:
            raise _untyped("the creature has temporary Hit Points")
        if any(a.amount < 0 for a in state.ability_adjustments or ()):
            raise _untyped("an ability score of the creature is reduced")
        healing = _one(index, "glossary.long_rest", "benefits", HealingFact)
        if not healing.restores_all_hit_points:
            raise _refuse(
                RefusalKind.MISSING_AUTHORITY,
                "the Long Rest's typed healing is not the full restoration",
            )
        hit_points_before = hp.current
    regained, authorities, every = _creature_uses(index, creature, kind)
    return _Benefits(
        kind,
        regained,
        authorities | removal,
        hit_points_before,
        (),
        None,
        uses_recorded=every,
        exhaustion=exhausted,
    )


def _benefits_of(
    index: AuthorityIndex,
    resting: TurnSubject,
    kind: RestKind,
    proposal: RollProposal,
    rage_time: _RageTime | None,
    hero: TurnCharacter | None = None,
) -> _Benefits:
    """*resting*'s benefits; *hero* is the hero when a companion rests:
    the companion's duplicate Heroic Inspiration may go to a hero who lacks
    it, by the GameMaster's choice (A-21, ``rules-glossary.md``:869)."""
    if isinstance(resting, TurnCreature):
        return _creature_benefits(index, resting, kind, proposal)
    found = _benefits(index, resting, kind, proposal, rage_time)
    if (
        hero is not None
        and found.inspired == "lost"
        and hero.stored.state.heroic_inspiration is False
    ):
        return replace(found, inspired="offer")
    return found


def _selections(proposal: RollProposal, step: str) -> None:
    allowed = _STEP_SELECTIONS[step]
    attestation = proposal.attestation
    if (
        proposal.sunlight
        or any(getattr(proposal, n) is not None for n in _OTHER_SELECTIONS)
        or any(
            getattr(proposal, n) is not None
            for n in _REST_SELECTIONS
            if n not in allowed
        )
        or (attestation is not None and attestation.elapsed_hours is not None)
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"rest_step {step} names only {sorted(allowed | {'attestation'})}",
        )
    if step == "start":
        if proposal.rest is None:
            raise _refuse(RefusalKind.INVALID_SELECTION, "start names short or long")
        return
    if attestation is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{step} names the rest in progress (attestation.instance_id)",
        )
    timed = step in ("interrupt", "finish")
    if timed is (attestation.elapsed_seconds is None):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            (
                f"{step} attests the game time rested since the rest's start or "
                "latest resumption (attestation.elapsed_seconds)"
                if timed
                else f"{step} attests no time"
            ),
        )


def _named(
    anchors: RestAnchors, attestation: LifecycleAttestation, statuses: tuple[str, ...]
) -> RestEpisode:
    episode = anchors.episode
    if episode is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION, "the character has no rest in progress"
        )
    if attestation.instance_id != episode.segment:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"{attestation.instance_id!r} is not the segment of the rest in "
            f"progress ({episode.segment}); a step is named once",
        )
    if episode.status not in statuses:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"rest {episode.instance_id} is {episode.status}",
        )
    return episode


def _resting(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject],
) -> TurnSubject | None:
    """The creature, or the open classed companion (#231 M2, party contract
    K-11, A-20), the GameMaster names resting (``subject``), read under its
    own binding; ``None`` names the acting character."""
    ref = proposal.subject
    if ref is None:
        return None
    if ref.kind == "character" and ref.subject_id != character.subject_id:
        companion = subjects.get(("character", str(ref.subject_id)))
        if (
            isinstance(companion, TurnCharacter)
            and companion.zero_hit_point_treatment is not None
        ):
            return companion  # its own episode, on its own sheet
    if ref.kind != "creature":
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "a rest's subject names a creature or an open classed companion; "
            "leave it out for the acting character",
        )
    creature = subjects.get(("creature", str(ref.subject_id)))
    if not isinstance(creature, TurnCreature) or creature.stored.revision == 0:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"creature {ref.subject_id} is no creature of this story",
        )
    return creature


def prepare(
    proposal: RollProposal,
    character: TurnCharacter,
    subjects: dict[tuple[str, str], TurnSubject] | None = None,
) -> PreparedRest:
    """Validate a rest step, the acting character's or the creature the
    GameMaster names in ``subject``, before any effect, or refuse (typed)."""
    step = proposal.rest_step
    if step is None:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            "rest names its rest_step: start, interrupt, resume, finish or abandon",
        )
    _selections(proposal, step)
    other = _resting(proposal, character, subjects or {})
    creature = other if isinstance(other, TurnCreature) else None
    companion = other if isinstance(other, TurnCharacter) else None
    resting: TurnSubject = character if other is None else other
    index = resting.index
    if index is None:
        raise _refuse(
            RefusalKind.MISSING_AUTHORITY,
            "the resting subject's exact binding authority was not resolved",
        )
    certificate = certify(Operation.REST, index)
    state = resting.stored.state
    hp, death = state.hit_points, state.death_state
    who = (
        "the creature"
        if creature is not None
        else "the companion" if companion is not None else "the character"
    )
    if hp is None or death is None or state.conditions is None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"{who} records no hit points, death state or conditions",
        )
    if death.dead:
        raise _refuse(RefusalKind.INVALID_SELECTION, f"{who} is dead")
    anchors = state.rest_anchors or RestAnchors()
    attestation = proposal.attestation

    def done(
        episode: RestEpisode,
        after: RestAnchors,
        benefits: _Benefits | None = None,
        rage_time: _RageTime | None = None,
        **detail: object,
    ) -> PreparedRest:
        return PreparedRest(
            step,
            character,
            certificate,
            episode,
            after,
            benefits,
            detail,
            rage_time,
            creature,
            companion,
        )

    if step == "start":
        if anchors.episode is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"rest {anchors.episode.instance_id} is in progress "
                f"({anchors.episode.status}); finish, resume or abandon it first",
            )
        assert proposal.rest is not None  # noqa: S101 — _selections checked
        kind = _KINDS[proposal.rest]
        if ConditionKind.UNCONSCIOUS in {c.condition for c in state.conditions}:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"{who} is Unconscious: its own recovery ends that first",
            )
        need = _rule(index, kind, "starting", RestStartRequirementFact)
        if hp.current < need.minimum_hit_points:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"a {_NAMES[kind]} starts with at least {need.minimum_hit_points} "
                f"Hit Point(s); {who} has {hp.current}",
            )
        if kind is RestKind.LONG_REST:
            _interval(index, anchors, attestation)
        elif attestation is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION, "a Short Rest's start attests nothing"
            )
        name = f"rest-{anchors.begun + 1}"
        episode = _anchored(
            resting,
            RestEpisode(instance_id=name, rest=kind.value, segment=f"{name}.1"),
        )
        after = anchors.model_copy(
            update={"begun": anchors.begun + 1, "episode": episode}
        )
        return done(episode, after, hit_points=hp.current)

    assert attestation is not None  # noqa: S101 — _selections checked
    if step == "abandon":
        episode = _named(anchors, attestation, ("running", "interrupted"))
        if episode.stopped_by is not None:
            # What that interruption earned is settled first, never dropped.
            raise _refuse(
                RefusalKind.MISSING_STATE,
                f"rest {episode.instance_id} was stopped by {episode.stopped_by}; "
                "attest that interruption first (rest_step: interrupt)",
            )
        return done(episode, anchors.model_copy(update={"episode": None}))
    if step == "resume":
        episode = _named(anchors, attestation, ("interrupted",))
        _rule(index, RestKind.LONG_REST, "resuming", RestResumptionFact)
        resumed = _anchored(
            resting,
            episode.model_copy(
                update={
                    "status": "running",
                    "segment": f"{episode.instance_id}.{episode.interruptions + 1}",
                }
            ),
        )
        return done(resumed, anchors.model_copy(update={"episode": resumed}))

    episode = _named(anchors, attestation, ("running",))
    kind = RestKind(episode.rest)
    elapsed = attestation.elapsed_seconds
    assert elapsed is not None  # noqa: S101 — _selections checked
    if step == "interrupt":
        rule = _rule(index, kind, "interruptions", RestInterruptionFact)
        named = proposal.rest_interruption
        if episode.stopped_by is not None:
            if named not in (None, episode.stopped_by):
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"rest {episode.instance_id} was stopped by "
                    f"{episode.stopped_by}, as the application recorded it",
                )
            event: str = episode.stopped_by
        elif named is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "name what stopped the rest (rest_interruption)",
            )
        elif named in _EXECUTED:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"the application records the {named} it executes as it happens; "
                f"none stopped rest {episode.instance_id}",
            )
        else:
            event = named
        stopper = next((i for i in rule.stopped_by if i.event.value == event), None)
        if stopper is None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                f"a {_NAMES[kind]} is not stopped by {event}",
            )
        activity = proposal.rest_activity
        exertion = None if activity is None else activity.exertion_seconds
        if activity is not None and activity.model_dump(exclude_none=True).keys() != {
            "exertion_seconds"
        }:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "an interruption attests only rest_activity.exertion_seconds",
            )
        if stopper.hours is None and exertion is not None:
            raise _refuse(RefusalKind.INVALID_SELECTION, f"{event} is not timed")
        if stopper.hours is not None:
            # The exertion's own length, apart from the time rested before it.
            if exertion is None:
                raise _refuse(
                    RefusalKind.MISSING_STATE,
                    f"attest how long the {event} lasted "
                    "(rest_activity.exertion_seconds)",
                )
            if exertion < stopper.hours * 3600:
                raise _refuse(
                    RefusalKind.INVALID_SELECTION,
                    f"a {_NAMES[kind]} is stopped by at least {stopper.hours} "
                    f"hour(s) of {event}; {exertion} seconds are attested",
                )
        # Owner ruling (#231): the hour is counted from the rest's start or
        # its latest resumption, never across an earlier interruption.
        credited = (
            rule.benefits_of is not None
            and rule.if_rested_at_least_hours is not None
            and elapsed >= rule.if_rested_at_least_hours * 3600
        )
        # The exertion is game time apart from the rest: the Rage's, never
        # rested (benefits and the episode count only *elapsed*).
        rage_time = _rage_time(
            index,
            resting,
            episode,
            episode.rested_seconds + elapsed + (exertion or 0),
        )
        benefits = None
        if credited:
            assert rule.benefits_of is not None  # noqa: S101
            benefits = _benefits_of(
                index,
                resting,
                rule.benefits_of,
                proposal,
                rage_time,
                character if companion is not None else None,
            )
        elif proposal.hit_point_dice is not None or proposal.rest_options is not None:
            raise _refuse(
                RefusalKind.INVALID_SELECTION,
                "this interruption confers no benefits, so nothing is asked",
            )
        if kind is RestKind.LONG_REST:
            held = episode.model_copy(
                update={
                    "status": "interrupted",
                    "stopped_by": None,
                    "regain_waits": None,
                    "metabolism_waits": None,
                    "rested_seconds": episode.rested_seconds + elapsed,
                    "interruptions": episode.interruptions + 1,
                }
            )
            after = anchors.model_copy(update={"episode": held})
        else:
            held = episode
            after = anchors.model_copy(update={"episode": None})
        return done(
            held,
            after,
            benefits,
            rage_time,
            event=event,
            recorded_by="application" if event in _EXECUTED else "gamemaster",
            segment_seconds=elapsed,
            exertion_seconds=exertion,
            credited=credited,
        )

    # finish
    if episode.stopped_by is not None:
        raise _refuse(
            RefusalKind.MISSING_STATE,
            f"rest {episode.instance_id} was stopped by {episode.stopped_by}; "
            "attest that interruption first (rest_step: interrupt)",
        )
    activity = proposal.rest_activity
    required, how, authorities = _activity(index, state, kind, activity)
    if episode.interruptions:
        added = _rule(index, kind, "resuming", RestResumptionFact)
        required += episode.interruptions * added.added_hours_per_interruption * 3600
    rested = episode.rested_seconds + elapsed
    if rested < required:
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"rest {episode.instance_id} needs {required} seconds rested "
            f"({episode.interruptions} interruption(s)); {rested} are attested",
        )
    assert activity is not None  # noqa: S101 — _activity checked
    if (
        sum(
            activity.model_dump(
                exclude_none=True, exclude={"beyond_light_activity"}
            ).values()
        )
        > rested
    ):
        raise _refuse(
            RefusalKind.INVALID_SELECTION,
            f"the attested activity is longer than the {rested} seconds rested",
        )
    rage_time = _rage_time(index, resting, episode, rested)
    benefits = _benefits_of(
        index,
        resting,
        kind,
        proposal,
        rage_time,
        character if companion is not None else None,
    )
    benefits = replace(benefits, authorities=benefits.authorities | authorities)
    field = (
        "last_short_rest_marker"
        if kind is RestKind.SHORT_REST
        else "last_long_rest_marker"
    )
    after = anchors.model_copy(update={"episode": None, field: episode.instance_id})
    return done(
        episode,
        after,
        benefits,
        rage_time,
        segment_seconds=elapsed,
        rested_seconds=rested,
        activity=activity.model_dump(exclude_none=True),
        **how,
    )


def _effect(
    subject: TurnSubject,
    target: str,
    value_json: str,
    operation: Literal[
        "set", "apply_effect", "end_effect", "apply_condition", "clear_condition"
    ] = "set",
) -> SheetEffect:
    return SheetEffect(
        target=target,
        operation=operation,
        value_json=value_json,
        subject_kind="creature" if isinstance(subject, TurnCreature) else "character",
        subject_id=subject.subject_id,
    )


KEEP = "keep"


def _mastery_swaps(
    character: TurnCharacter, keys: tuple[str, ...], dice: object
) -> tuple[list[SheetEffect], list[dict[str, object]]]:
    """The typed Weapon Mastery swap of a finished Long Rest (C27
    ``rest_swap``; M2 D4), per recorded kind: keep it, or one of the kinds
    the class's mastery admits now (:func:`.mastery_legality.choices` with
    that kind removed). ``one`` stops after the first change (Barbarian,
    Fighter: "change one of those weapon choices"); ``any`` asks of every
    kind (Paladin, Ranger, Rogue: "change the kinds of weapons you chose").
    Without a decision source nothing changes."""
    state, index = character.stored.state, character.index
    assert index is not None  # noqa: S101 — prepare checked
    effects: list[SheetEffect] = []
    record: list[dict[str, object]] = []
    for key in keys:
        class_key = key.rsplit(".", 1)[0]
        title = f"{mastery_legality._title(class_key)} Weapon Mastery"
        recorded = [
            c
            for c in state.choices or ()
            if c.choice_id == f"{class_key}:weapon_mastery"
        ]
        if len(recorded) != 1:
            continue  # nothing chosen yet: the sheet asks, not the rest
        choice, scope = recorded[0], _swap_of(index, key, RestKind.LONG_REST)
        selected = list(choice.selected)
        changes: list[dict[str, str]] = []
        for i, old in enumerate(choice.selected):
            if not isinstance(old, RecordChoice) or (
                scope is SwapScope.ONE and changes
            ):
                continue
            fewer = state.model_copy(
                update={
                    "choices": tuple(
                        (
                            c.model_copy(
                                update={
                                    "selected": tuple(selected[:i] + selected[i + 1 :])
                                }
                            )
                            if c is choice
                            else c
                        )
                        for c in state.choices or ()
                    )
                }
            )
            at = f"{mastery_legality.PREFIX}{choice.source.record_key}:"
            at += f"{choice.source.component_key or ''}:"
            options = [
                o
                for c in mastery_legality.choices(index, fewer)
                for o in c.options
                if o.key.startswith(at) and o.key.removeprefix(at) != old.record_key
            ]
            chosen = decide(
                dice,
                DecisionRequest(
                    # OD-M2-1: a classed companion's is the GameMaster's, the
                    # sequence routing it (steps.SequenceDice.decide, A-41).
                    decider=("character", str(character.subject_id)),
                    prompt=(
                        f"You finished a Long Rest: practise weapon drills and "
                        f"change {old.record_key.rsplit('.', 1)[-1].replace('_', ' ')} "
                        f"({title})?"
                    ),
                    options=(
                        DecisionOption(KEEP, "Keep it", ()),
                        *(DecisionOption(o.key, o.label, ()) for o in options),
                    ),
                    source_refs=(f"{key}/weapon_mastery",),
                ),
            )
            if chosen is not None and chosen != KEEP:
                kind = chosen.removeprefix(at)
                selected[i] = RecordChoice(record_key=kind)
                changes.append({"from": old.record_key, "to": kind})
        if changes:
            after = choice.model_copy(update={"selected": tuple(selected)})
            effects.append(_effect(character, "choice_record", after.model_dump_json()))
        record.append(
            {
                "feature": key,
                "scope": scope.value if scope else None,
                "changes": changes,
            }
        )
    return effects, record


def _prey_swap(
    character: TurnCharacter, dice: object
) -> tuple[list[SheetEffect], dict[str, object]]:
    """Hunter's Prey's option, replaced on a finished rest (#231 M2, C28
    ``feature_option_selection``): keep it, or the other typed option. The
    character's choice (a companion's, the GameMaster's). Without a recorded
    option the sheet asks, not the rest; without a decision source nothing
    changes."""
    index, state = character.index, character.stored.state
    assert index is not None  # noqa: S101 — prepare checked
    choice, old = riders.prey_choice(state), riders.prey_option(state)
    record: dict[str, object] = {"feature": riders.HUNTERS_PREY, "from": old}
    if choice is None or old is None:
        return [], record | {"result": "nothing_recorded"}
    others = [o for o in riders.prey_options(index)[0] if o != old]
    chosen = decide(
        dice,
        DecisionRequest(
            decider=("character", str(character.subject_id)),
            prompt=(
                f"You finished a rest: keep Hunter's Prey's "
                f"{old.replace('_', ' ')}, or replace it?"
            ),
            options=(
                DecisionOption(KEEP, "Keep it", ()),
                *(DecisionOption(o, o.replace("_", " ").title(), ()) for o in others),
            ),
            source_refs=(f"{riders.HUNTERS_PREY}/hunters_prey",),
        ),
    )
    if chosen is None or chosen == KEEP or chosen not in others:
        return [], record | {"result": "kept"}
    after = choice.model_copy(update={"selected": (OptionChoice(option_key=chosen),)})
    effect = _effect(character, "choice_record", after.model_dump_json())
    return [effect], record | {"result": "replaced", "to": chosen}


GIVE_TO_HERO, LOSE_DUPLICATE = "give_to_hero", "lose_duplicate"


def _offer_duplicate(prepared: PreparedRest, dice: object) -> dict[str, Any]:
    """A companion's Resourceful duplicate: the GameMaster gives it to the
    hero, who lacks Heroic Inspiration, or lets it go (A-21, P-HI-02; the
    Sojourner is never asked). Without a decision source it is lost."""
    assert prepared.companion is not None  # noqa: S101 — only offered then
    chosen = decide(
        dice,
        DecisionRequest(
            # The companion's choice: the sequence asks the GameMaster (A-41).
            decider=("character", str(prepared.companion.subject_id)),
            prompt=(
                "The companion already has Heroic Inspiration, so Resourceful's "
                "new one is a duplicate. Give it to the hero, who has none, or "
                "let it be lost?"
            ),
            options=(
                DecisionOption(GIVE_TO_HERO, "Give it to the hero", ()),
                DecisionOption(LOSE_DUPLICATE, "Let it be lost", ()),
            ),
            source_refs=(f"{_HUMAN}/resourceful", "/".join(_LIMIT)),
            question={
                "holder": {
                    "kind": "character",
                    "id": str(prepared.companion.subject_id),
                },
                "duplicate": "heroic_inspiration",
                "hero": str(prepared.character.subject_id),
            },
        ),
    )
    return {
        "by": f"{_HUMAN}/resourceful",
        "before": True,
        "after": True,
        "duplicate_lost": chosen != GIVE_TO_HERO,
        "given_to_hero": chosen == GIVE_TO_HERO,
        "chosen_by": "gamemaster" if chosen is not None else "not_asked",
    }


def resolve(
    prepared: PreparedRest, dice: object = None
) -> tuple[tuple[SheetEffect, ...], str]:
    """The step's effects, in order (a Rage's end before any use is given
    back, the episode last, as one absolute set), and its provenance.
    Settling an interruption that a Persistent Rage regain waited on offers
    that regain through *dice*'s decision source, after what the
    interruption earned (without one, nothing is chosen or spent)."""
    character = prepared.resting
    state = character.stored.state
    effects: list[SheetEffect] = []
    provenance: dict[str, object] = {
        "operation": Operation.REST.value,
        "step": prepared.step,
        "rest": prepared.episode.rest,
        "rest_instance": prepared.episode.instance_id,
        "certificate": prepared.certificate.as_json(),
        **(prepared.detail or {}),
    }
    if prepared.creature is not None:
        provenance["subject"] = {
            "kind": "creature",
            "subject_id": str(prepared.creature.subject_id),
        }
    elif prepared.companion is not None:
        provenance["subject"] = {
            "kind": "character",
            "subject_id": str(prepared.companion.subject_id),
            "companion": True,
        }
    timed = prepared.rage_time
    if timed is not None:
        # The rest's time counts on a standing Rage, with or without benefits.
        standing, before = timed.standing, timed.standing.elapsed_seconds or 0
        end = _effect(
            character,
            "rage",
            json.dumps({"instance_id": standing.instance_id}),
            "end_effect",
        )
        if timed.total >= timed.cap:
            effects.append(end)
            provenance["rage_ended"] = standing.instance_id
        elif timed.total > before:
            later = standing.model_copy(update={"elapsed_seconds": timed.total})
            effects += [
                end,
                _effect(character, "rage", later.model_dump_json(), "apply_effect"),
            ]
        provenance["rage_time"] = {
            "effect": standing.instance_id,
            "elapsed_seconds_before": before,
            "elapsed_seconds": timed.total,
            "longest_seconds": timed.cap,
            "authorities": timed.authorities,
        }
    benefits = prepared.benefits
    if benefits is not None:
        provenance["benefits_of"] = benefits.kind.value
        provenance["authorities"] = benefits.authorities
        provenance["options_declined"] = list(benefits.declined)
        for gone in benefits.outlasted:
            effects.append(
                _effect(
                    character,
                    "rest",
                    json.dumps({"instance_id": gone.instance_id}),
                    "end_effect",
                )
            )
        if benefits.outlasted:
            provenance["effects_ended"] = [e.instance_id for e in benefits.outlasted]
        if benefits.held_changes:
            # Taken but not executable under this binding: told, not done.
            provenance["options_held"] = list(benefits.held_changes)
        if benefits.recorded_pool is not None:
            pool = benefits.recorded_pool
            effects.append(_effect(character, "usage_counter", pool.model_dump_json()))
            provenance["recorded_pool"] = {
                "counter": pool.counter_id,
                "full": pool.maximum,
            }
        for _, after in benefits.regained:
            effects.append(_effect(character, "usage_counter", after.model_dump_json()))
        provenance["uses"] = [
            {
                "counter": before.counter_id,
                "expended_before": before.expended,
                "expended_after": after.expended,
            }
            for before, after in benefits.regained
        ]
        if benefits.uses_recorded is not None:
            # Uses never recorded stay unknown unless this rest gave them all back.
            provenance["uses_recorded"] = benefits.uses_recorded
            if benefits.uses_recorded:
                effects.append(_effect(character, "usage_counters", "[]"))
        for target, value in benefits.restored:
            # The maximum's reduction ends before Hit Points fill to it.
            effects.append(_effect(character, target, json.dumps(value)))
        if benefits.restored:
            provenance["restored"] = [t for t, _ in benefits.restored]
        mastery_keys = tuple(k for k in benefits.swaps if k != riders.HUNTERS_PREY)
        if mastery_keys:
            assert isinstance(character, TurnCharacter)  # noqa: S101
            swapped, swaps = _mastery_swaps(character, mastery_keys, dice)
            effects += swapped
            provenance["weapon_mastery_swaps"] = swaps
        if riders.HUNTERS_PREY in benefits.swaps:
            assert isinstance(character, TurnCharacter)  # noqa: S101
            swapped, swap = _prey_swap(character, dice)
            effects += swapped
            provenance["hunters_prey_swap"] = swap
        if benefits.spends_dice:
            assert isinstance(character, TurnCharacter)  # noqa: S101
            assert character.index is not None  # noqa: S101 — prepare checked
            spent, record, by = recovery.hit_point_dice(
                character.index, character, dice
            )
            effects += spent
            provenance["hit_point_dice"] = record
            provenance["authorities"] = benefits.authorities | by
        if benefits.hit_points_before is not None:
            assert state.hit_points is not None  # noqa: S101 — prepare checked
            effects.append(
                _effect(character, "current_hp", json.dumps(state.hit_points.maximum))
            )
            provenance["hit_points"] = {
                "before": benefits.hit_points_before,
                "after": state.hit_points.maximum,
            }
        tired = benefits.exhaustion
        if tired is not None:
            # One level off one instance; at 0 the condition ends (the typed
            # rule's own threshold). The instance keeps its identity.
            level = tired.level or 0
            effects.append(
                _effect(
                    character,
                    "conditions",
                    json.dumps({"instance_id": tired.instance_id}),
                    "clear_condition",
                )
            )
            if level > 1:
                effects.append(
                    _effect(
                        character,
                        "conditions",
                        tired.model_copy(update={"level": level - 1}).model_dump_json(),
                        "apply_condition",
                    )
                )
            provenance["exhaustion"] = {
                "instance": tired.instance_id,
                "level_before": level,
                "level_after": level - 1,
            }
        if benefits.inspired == "offer":
            offered = _offer_duplicate(prepared, dice)
            provenance["heroic_inspiration"] = offered
            if offered["given_to_hero"]:
                effects.append(
                    _effect(prepared.character, "heroic_inspiration", "true")
                )
        elif benefits.inspired is not None:
            # Resourceful: gained, a duplicate lost, or (not recorded before)
            # held after either way; the unknown is never audited as either.
            if benefits.inspired != "lost":
                effects.append(_effect(character, "heroic_inspiration", "true"))
            held = {"gained": False, "lost": True, "unknown": None}[benefits.inspired]
            provenance["heroic_inspiration"] = {
                "by": f"{_HUMAN}/resourceful",
                "before": held,
                "after": True,
                "duplicate_lost": held,
            }
    stopped = state.rest_anchors.episode if state.rest_anchors else None
    if prepared.step == "interrupt" and stopped is not None and stopped.regain_waits:
        # The credit first, then the regain for the uses still expended (the
        # engine's application of the Owner's player-favourable rule, #231).
        credited = {
            (b.counter_id, b.item_id): a
            for b, a in (benefits.regained if benefits else ())
        }
        counters = tuple(
            credited.get((c.counter_id, c.item_id), c)
            for c in state.usage_counters or ()
        )
        # Only the acting character's Initiative marks a regain as waiting.
        assert isinstance(character, TurnCharacter)  # noqa: S101
        regained, record = rage.settlement_regain(
            character, counters, dice, stopped.regain_waits
        )
        effects += regained
        provenance["persistent_rage"] = record
    waits = stopped.metabolism_waits if stopped is not None else None
    if prepared.step == "interrupt" and waits is not None:
        # #231 M2: Uncanny Metabolism after what the interruption earned (its
        # Focus and Hit Points applied first), offered only if a benefit remains.
        assert isinstance(character, TurnCharacter)  # noqa: S101
        earned = with_effects(
            character,
            [e for e in effects if e.subject_id in (None, character.subject_id)],
        )
        fed, record = metabolism.settlement(earned, dice, waits)
        effects += fed
        provenance["uncanny_metabolism"] = record
    effects.append(
        _effect(character, "rest_anchors", prepared.anchors.model_dump_json())
    )
    return tuple(effects), json.dumps(provenance, sort_keys=True)
