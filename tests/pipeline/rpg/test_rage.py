"""CRD Issue 15d (#231) — Rage and Primal Knowledge in an ordinary turn.

Every Rage behaviour runs on the recorded, selected release
(``selected_index``, the certified projection). C19 and C20 leave Rage's
entry and duration components as C18 recorded them: C17's nine Rage and Primal
Knowledge facts, checked equal to the approved candidate's
(``review-15d-m1/candidate-c17/c17.json``, pinned by SHA-256), and the one
``EffectEntryRestrictionFact`` of the accepted C18 candidate
(``review-15d-m1/candidate-c18/c18.json``, pinned by SHA-256).

The superseded C18 (its pinned committed file, projection ``9fd11116-…``) is
the historical witness of that restriction. The superseded C17 (projection
``e43087f2-…``) predates C18: the negative control for entry. Both are
refused the 599/600 elapsed-time test at the release.
The superseded C16, which types none of Rage, is refused every operation.
Other in-memory variants (a changed early end, a cap in rounds, revision 1
alone) are named as such.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
    oracle_identity,
)
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ArmorCategory,
    ConditionKind,
    EarlyEnd,
    EffectEndsEarlyFact,
    EffectEntryRestrictionFact,
    EffectMaximumDurationFact,
    ElapsedSpan,
    MechanicalFact,
    Skill,
    TimeUnit,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ActiveTurn,
    ConditionInstance,
    EffectEnd,
    GrantSource,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import DiceResult, LifecycleAttestation, RollProposal
from afterworlds.pipeline.rpg import checks, mastery, rage, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, public_label
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    AdjudicationRefusal,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import (
    index_for,
    legal_character,
    real_index,
)

RAGE, PK = rage.RAGE, rage.PRIMAL_KNOWLEDGE
C17 = Path(__file__).parents[3] / "review-15d-m1" / "candidate-c17" / "c17.json"
#: Candidate revision 2 (supersedes ``61ccf10d…``).
C17_SHA256 = "0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd"  # pragma: allowlist secret  # noqa: E501
#: Revision 1's facts only: entry cost, duration, Advantage, the option.
REVISION_1 = frozenset(
    {"action_economy", "effect_lasts", "advantage", "check_ability_option"}
)


@lru_cache(maxsize=1)
def c17_facts() -> dict[tuple[str, str], tuple[MechanicalFact, ...]]:
    """The candidate's facts by component, exactly as the file states them."""
    raw = C17.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == C17_SHA256
    out: dict[tuple[str, str], list[MechanicalFact]] = defaultdict(list)
    for row in json.loads(raw)["facts"]:
        fact = fact_from_payload(row["fact"])
        out[(row["record_key"], row["component_key"])].append(fact)
    return {k: tuple(v) for k, v in out.items()}


@lru_cache(maxsize=1)
def c16_index() -> AuthorityIndex:
    """The superseded C16, from its committed file: it types none of Rage,
    and a story bound to it is refused every operation. The negative
    control."""
    from tests.pipeline.rpg.test_certification import _superseded_c16_index

    index: AuthorityIndex = _superseded_c16_index()
    return index


def _with_facts(
    facts: dict[tuple[str, str], tuple[MechanicalFact, ...]],
    base: AuthorityIndex | None = None,
) -> AuthorityIndex:
    """*base* (the selected release by default) with each named component's facts
    *replaced* in memory: a variant to test a shape the package does not
    state."""
    index = base or selected_index()
    records = dict(index.records)
    for (record_key, component), added in facts.items():
        record = records[record_key]
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        handling=ComponentHandling.MIXED,
                        facts=tuple(
                            EffectiveFact(fact_key=f"variant:{component}:{i}", fact=f)
                            for i, f in enumerate(added)
                        ),
                    )
                    if c.semantic_key == component
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


#: The superseded C17 successor's projection.
C17_PROJECTION = "e43087f2-c27a-5508-83e5-9b1fd6081252"
#: The superseded C18 successor's projection.
C18_PROJECTION = "9fd11116-626e-53dc-bd57-3c55374e5cb1"


def c17_index() -> AuthorityIndex:
    """The superseded C17, from its committed file under the projection it
    derives: nothing injected. It predates C18 (the pre-C18 control)."""
    from tests.pipeline.rpg.test_certification import _superseded_c17_index

    index: AuthorityIndex = _superseded_c17_index()
    assert str(index.binding.mechanical_projection_uuid) == C17_PROJECTION
    return index


C18 = Path(__file__).parents[3] / "review-15d-m1" / "candidate-c18" / "c18.json"
#: The candidate Codex accepted for recording (preview ``3ef499d0``).
C18_SHA256 = "0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e"  # pragma: allowlist secret  # noqa: E501


@lru_cache(maxsize=1)
def c18_fact() -> EffectEntryRestrictionFact:
    """C18's one fact, exactly as the accepted candidate states it."""
    raw = C18.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == C18_SHA256
    [row] = json.loads(raw)["facts"]
    assert (row["record_key"], row["component_key"]) == (RAGE, "rage")
    fact = fact_from_payload(row["fact"])
    assert isinstance(fact, EffectEntryRestrictionFact)
    return fact


C18_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
C18_ORACLE_IDENTITY = "f7dc123e8b817769aa0f28706464afdc4b58569cc3254eed2f4817e02d9d94c6"  # noqa: E501  # pragma: allowlist secret


@lru_cache(maxsize=1)
def c18_index() -> AuthorityIndex:
    """The superseded C18, from its pinned committed file under the
    projection it derives: nothing injected. The historical witness."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C18_FILE)
    assert oracle_identity(inputs.oracle) == C18_ORACLE_IDENTITY
    index = index_for(inputs)
    assert str(index.binding.mechanical_projection_uuid) == C18_PROJECTION
    return index


#: The superseded C19 successor's projection and pinned committed file.
C19_PROJECTION = "4b8a3123-4f46-55f8-9692-fa6e31a940ae"
C19_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
C19_ORACLE_IDENTITY = "245a05a432918905a19c3e7a9a646c0591ba8679cefba83390d2f3e9425a0007"  # noqa: E501  # pragma: allowlist secret


@lru_cache(maxsize=1)
def c19_index() -> AuthorityIndex:
    """The superseded C19, from its pinned committed file under the
    projection it derives: nothing injected. The predecessor control."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C19_FILE)
    assert oracle_identity(inputs.oracle) == C19_ORACLE_IDENTITY
    index = index_for(inputs)
    assert str(index.binding.mechanical_projection_uuid) == C19_PROJECTION
    return index


#: The superseded C20 successor's projection and pinned committed file.
C20_PROJECTION = "70905440-dfe9-593e-a927-e3cef67b3df0"
C20_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
C20_ORACLE_IDENTITY = "67a188267fa6f107ef6d6981760c63301c5b572a878124ba931b9fcca9ede860"  # noqa: E501  # pragma: allowlist secret


@lru_cache(maxsize=1)
def c20_index() -> AuthorityIndex:
    """The superseded C20, from its pinned committed file under the
    projection it derives: nothing injected. The predecessor control."""
    inputs = load_accepted_inputs(COMMITTED_ORACLE_DIR / C20_FILE)
    assert oracle_identity(inputs.oracle) == C20_ORACLE_IDENTITY
    index = index_for(inputs)
    assert str(index.binding.mechanical_projection_uuid) == C20_PROJECTION
    return index


def selected_index() -> AuthorityIndex:
    """The recorded, selected release (``real_index``): nothing injected.
    Its projection is the certified one, never a superseded predecessor's."""
    index = real_index()
    projection = index.binding.mechanical_projection_uuid
    assert projection == CERTIFIED_RELEASE[2]
    assert str(projection) not in {C18_PROJECTION, C19_PROJECTION, C20_PROJECTION}
    return index


def reverted_to_c18(
    *keys: tuple[str, str], base: AuthorityIndex | None = None
) -> AuthorityIndex:
    """In-memory variant: *base* (the selected release by default) with the
    components at *keys* as the superseded C18 recorded them (no override
    marked): a binding not typing their C19 facts, for a reader's own
    no-fact branch."""
    index, before = base or selected_index(), c18_index()
    records = dict(index.records)
    for record_key, component in keys:
        old = before.component(record_key, component)
        assert old is not None
        records[record_key] = dataclasses.replace(
            records[record_key],
            components=tuple(
                old if c.semantic_key == component else c
                for c in records[record_key].components
            ),
        )
    return dataclasses.replace(index, records=records)


#: Rage's three combat-benefit components: prose on C18, typed by C19.
BENEFIT_COMPONENTS = ("rage_damage", "damage_resistance", "no_concentration_or_spells")


@lru_cache(maxsize=1)
def untyped_benefits() -> AuthorityIndex:
    """In-memory variant: the selected release with Rage's three benefit
    components as the superseded C18 recorded them (typing none). Rage is a
    template, certified per subject, so the binding still certifies."""
    return reverted_to_c18(*((RAGE, c) for c in BENEFIT_COMPONENTS))


@lru_cache(maxsize=1)
def revision_1_index() -> AuthorityIndex:
    """C17 cut back to revision 1's facts: no uses, early end, extension or
    longest duration."""
    return _with_facts(
        {
            key: kept
            for key, facts in c17_facts().items()
            if (kept := tuple(f for f in facts if f.FAMILY.value in REVISION_1))
        }
    )


def _me(character: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=character.subject_id)


def _rage_effect(
    character: TurnCharacter, created: int | None = 1, elapsed: int | None = 0
) -> ActiveEffect:
    me = _me(character)
    return ActiveEffect(
        instance_id="rage-1",
        source=GrantSource(record_key=RAGE, component_key="rage"),
        concentration=False,
        caster=me,
        ends=EffectEnd(
            kind="special",  # type: ignore[arg-type]
            turn=TurnBoundEnd(boundary="end", of=me, created_in_turn=created),
        ),
        elapsed_seconds=elapsed,
    )


def _with_state(character: TurnCharacter, **update: Any) -> TurnCharacter:
    state = character.stored.state.model_copy(update=update)
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _barbarian(
    *,
    level: int = 3,
    index: AuthorityIndex | None = None,
    raging: bool = False,
    created: int | None = 1,
    elapsed: int | None = 0,
    expended: int = 0,
    items: tuple[Any, ...] = (),
    conditions: tuple[ConditionInstance, ...] = (),
) -> TurnCharacter:
    """A Barbarian *level* (Strength 16), its Rages counter at *expended*."""
    index = index or selected_index()
    base = legal_character(real_index(), "classes.barbarian", level)
    assert base.ability_scores is not None
    counters = tuple(
        (
            c.model_copy(update={"expended": expended})
            if c.entitlement_key == "rages"
            else c
        )
        for c in base.usage_counters or ()
    )
    state = base.model_copy(
        update={
            "ability_scores": base.ability_scores.model_copy(update={"strength": 16}),
            "usage_counters": counters,
            "conditions": conditions,
        }
    )
    character = srd_character(state, items=items, index=index)
    if raging:
        character = _with_state(
            character,
            active_effects=(_rage_effect(character, created, elapsed),),
        )
    return character


def _rage(
    mode: str = "enter", seconds: int | None = None, instance: str = "rage-1"
) -> RollProposal:
    """A ``rage``; with *seconds*, the GameMaster's ``elapsed`` attestation
    of that total for the Rage *instance*."""
    return RollProposal(
        check_label="Rage",
        subsystem_tag="rage",
        visibility=RollVisibility.SHOWN,
        operation="rage",
        rage="elapsed" if seconds is not None else mode,  # type: ignore[arg-type]
        attestation=(
            None
            if seconds is None
            else LifecycleAttestation(instance_id=instance, elapsed_seconds=seconds)
        ),
    )


def _coordination(character: TurnCharacter, instance: int = 2) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_me(character), instance=instance),
        next_instance=instance + 1,
    )


def _resolve(
    character: TurnCharacter,
    proposal: RollProposal,
    coordination: TurnCoordination | None = None,
    dice: Any = None,
) -> Any:
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, character, {})
    return adapter.resolve_roll(
        proposal,
        character,
        None,
        dice or MagicMock(),
        gm_cheating=False,
        coordination=coordination,
    )


def _refused(
    kind: RefusalKind,
    character: TurnCharacter,
    proposal: RollProposal,
    coordination: TurnCoordination | None = None,
) -> AdjudicationRefusal:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(character, proposal, coordination or _coordination(character), dice)
    dice.roll.assert_not_called()
    assert caught.value.kind is kind, caught.value
    return caught.value


def _applied(character: TurnCharacter, record: Any) -> TurnCharacter:
    state = apply_effects(character.stored.state, record.sheet_effects)
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _standing(character: TurnCharacter) -> ActiveEffect:
    found = rage.active(character)
    assert found is not None
    return found


def _rages(character: TurnCharacter) -> Any:
    (counter,) = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.entitlement_key == "rages"
    ]
    return counter


# ---------------------------------------------------------------------------
# Entering, extending and ending
# ---------------------------------------------------------------------------


def test_the_candidate_is_revision_2_with_all_nine_facts() -> None:
    facts = c17_facts()
    assert sum(len(v) for v in facts.values()) == 9
    assert {f.FAMILY.value for f in facts[(RAGE, "duration")]} == {
        "effect_lasts",
        "effect_ends_early",
        "effect_extension",
        "effect_maximum_duration",
    }
    found = rage.terms(c17_index())
    assert found.cap_seconds == 600
    assert found.uses.entitlement_key == "rages"
    assert found.uses.expended_per_use == 1


def test_the_recorded_c17_carries_exactly_the_candidates_facts() -> None:
    """The witness that the runtime reads recorded data: each of the four
    components carries exactly C16's facts plus the candidate's (C16 typed
    only Primal Knowledge's skill choice there)."""
    recorded, control = c17_index(), c16_index()
    for (record, component), expected in c17_facts().items():
        found = recorded.component(record, component)
        before = control.component(record, component)
        assert found is not None and before is not None
        assert found.applies_when is None
        assert sorted(map(repr, (f.fact for f in found.facts))) == sorted(
            map(repr, (*(f.fact for f in before.facts), *expected))
        )
        assert all(f.qualifier is None for f in found.facts)
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.terms(control)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_the_recorded_c18_adds_exactly_the_candidates_restriction() -> None:
    """The recorded C18 (now superseded, loaded from its pinned file) is C17
    plus the accepted candidate's one fact on rage/rage; every other C17 Rage
    and Primal Knowledge component is equal."""
    recorded, control = c18_index(), c17_index()
    for record, component in {*c17_facts(), (RAGE, "rage")}:
        found = recorded.component(record, component)
        before = control.component(record, component)
        assert found is not None and before is not None
        added = (c18_fact(),) if (record, component) == (RAGE, "rage") else ()
        assert sorted(map(repr, (f.fact for f in found.facts))) == sorted(
            map(repr, (*(f.fact for f in before.facts), *added))
        )


def test_entering_spends_a_use_and_records_a_turn_bounded_rage() -> None:
    barbarian = _barbarian(expended=1)
    record = _resolve(barbarian, _rage(), _coordination(barbarian, 4))
    assert record.raw_rolls == () and record.outcome == "undetermined"
    after = _applied(barbarian, record)
    effect = _standing(after)
    assert effect.ends is not None and effect.ends.turn is not None
    assert effect.ends.turn.boundary == "end"
    assert effect.ends.turn.of == _me(barbarian)
    assert effect.ends.turn.created_in_turn == 4
    assert effect.elapsed_seconds == 0
    assert (_rages(after).expended, _rages(after).maximum) == (2, 3)
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "rage" and provenance["rage"] == "enter"
    assert provenance["uses"] == {
        "counter": "classes.barbarian:rages",
        "expended_before": 1,
        "expended_after": 2,
        "maximum": 3,
    }
    assert provenance["lasts_until_end_of_turn_after"] == 4
    assert set(provenance["authorities"]) == {f"feature:{RAGE}"}
    assert public_label(record) == "Rages"


def test_the_rage_lapses_at_the_end_of_the_next_turn_unless_extended() -> None:
    barbarian = _barbarian(raging=True, created=4, elapsed=90)
    me = _me(barbarian)
    # The end of the turn it began in leaves it standing.
    assert mastery.expiring(barbarian, "end", me, 4) == []
    # The end of the character's next turn ends it.
    [ended] = mastery.expiring(barbarian, "end", me, 6)
    assert ended.operation == "end_effect"
    assert json.loads(ended.value_json) == {"instance_id": "rage-1"}
    # Extended on that next turn, it survives that turn's end.
    record = _resolve(barbarian, _rage("extend"), _coordination(barbarian, 6))
    extended = _applied(barbarian, record)
    effect = _standing(extended)
    # The same instance, its attested time kept.
    assert effect.instance_id == "rage-1" and effect.elapsed_seconds == 90
    assert mastery.expiring(extended, "end", me, 6) == []
    assert len(mastery.expiring(extended, "end", me, 8)) == 1
    assert _rages(extended).expended == 0  # extending spends no use
    assert json.loads(record.modifiers_json)["elapsed_seconds"] == 90


def test_extensions_are_not_counted_toward_the_cap() -> None:
    """No turn count stands for time: a Rage extended over many turns with
    no time attested is still extended (the guessed 100-turn cutoff is gone)."""
    long = _barbarian(raging=True, created=500, elapsed=0)
    record = _resolve(long, _rage("extend"), _coordination(long, 502))
    assert _standing(_applied(long, record)).elapsed_seconds == 0


def _attest(character: TurnCharacter, seconds: int, **kw: Any) -> Any:
    """An attestation with no turn active: time passes outside turns."""
    return _resolve(character, _rage(seconds=seconds, **kw), TurnCoordination())


@pytest.mark.parametrize(
    ("superseded", "projection"),
    [(c17_index, C17_PROJECTION), (c18_index, C18_PROJECTION)],
    ids=["c17", "c18"],
)
def test_a_superseded_release_is_refused_a_time_attestation(
    superseded: Any, projection: str
) -> None:
    """The 599/600 control: a Rage standing on a superseded C17 or C18
    binding is refused at the release, before any time is read or recorded."""
    barbarian = _barbarian(raging=True, elapsed=0, index=superseded())
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        barbarian,
        _rage(seconds=599),
        TurnCoordination(),
    )
    assert refusal.detail.endswith(f"projection {projection}")
    assert (
        "certified for release 5.2.1-corpus.8781d4e0-a3b projection "
        f"{CERTIFIED_RELEASE[2]}" in refusal.detail
    )


def test_attested_time_accumulates_and_ends_the_rage_at_600_seconds() -> None:
    barbarian = _barbarian(raging=True, elapsed=0)
    record = _attest(barbarian, 599)
    provenance = json.loads(record.modifiers_json)
    assert provenance["result"] == "recorded"
    assert (provenance["elapsed_seconds_before"], provenance["elapsed_seconds"]) == (
        0,
        599,
    )
    assert provenance["longest_seconds"] == 600
    at_599 = _applied(barbarian, record)
    assert _standing(at_599).elapsed_seconds == 599
    assert public_label(record) == "Raging"
    # Still raging at 599: a Strength check has Rage's Advantage.
    dice = _Deciding(None, 3, 11)
    check = _resolve(at_599, _check("athletics", "strength"), dice=dice)
    assert dice.rolled == ["2d20kh1"]
    assert (
        f"{RAGE}/strength_advantage"
        in json.loads(check.modifiers_json)["advantage_sources"]
    )
    ended = _attest(at_599, 600)
    assert json.loads(ended.modifiers_json)["result"] == "ended"
    assert public_label(ended) == "Rage ends"
    after = _applied(at_599, ended)
    assert rage.active(after) is None
    assert _rages(after).expended == _rages(barbarian).expended
    # Not raging at 600: the same check rolls once, without Advantage.
    dice = _Deciding(None, 3, 11)
    _resolve(after, _check("athletics", "strength"), dice=dice)
    assert dice.rolled == ["1d20"]


def test_a_total_past_the_cap_ends_it_at_once() -> None:
    record = _attest(_barbarian(raging=True, elapsed=120), 3600)
    assert json.loads(record.modifiers_json)["result"] == "ended"
    [ended] = record.sheet_effects
    assert ended.operation == "end_effect"


def test_a_repeated_total_changes_nothing() -> None:
    barbarian = _barbarian(raging=True, elapsed=240)
    record = _attest(barbarian, 240)
    assert record.sheet_effects == ()
    assert json.loads(record.modifiers_json)["result"] == "unchanged"


@pytest.mark.parametrize(
    ("kwargs", "proposal", "detail"),
    [
        pytest.param(
            {"raging": True, "elapsed": 300},
            _rage(seconds=299),
            "only moves forward",
            id="lower-total",
        ),
        pytest.param(
            {"raging": True},
            _rage(seconds=60, instance="rage-0"),
            "not the character's standing Rage",
            id="earlier-instance",
        ),
        pytest.param(
            {}, _rage(seconds=60), "not the character's standing Rage", id="ended"
        ),
        pytest.param(
            {"raging": True},
            _rage().model_copy(
                update={
                    "rage": "elapsed",
                    "attestation": LifecycleAttestation(
                        instance_id="rage-1", elapsed_hours=1
                    ),
                }
            ),
            "total seconds",
            id="hours",
        ),
        pytest.param(
            {"raging": True},
            _rage("extend").model_copy(
                update={
                    "attestation": LifecycleAttestation(
                        instance_id="rage-1", elapsed_seconds=60
                    )
                }
            ),
            "attestation of its time",
            id="extend-with-time",
        ),
        pytest.param(
            {"raging": True},
            _rage().model_copy(update={"rage": "elapsed"}),
            "attestation of its time",
            id="elapsed-without-time",
        ),
    ],
)
def test_stale_contradictory_or_malformed_time_is_refused(
    kwargs: dict[str, Any], proposal: RollProposal, detail: str
) -> None:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(_barbarian(**kwargs), proposal, TurnCoordination(), dice)
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert detail in caught.value.detail


def test_a_restarted_rage_is_a_new_instance_with_its_own_time() -> None:
    """The time of an ended Rage never carries into the next one, and an
    attestation for the old instance is refused."""
    raging = _barbarian(raging=True)
    ended = _applied(raging, _attest(raging, 600))
    record = _resolve(ended, _rage(), _coordination(ended, 9))
    again = _applied(ended, record)
    fresh = _standing(again)
    assert fresh.instance_id != "rage-1" and fresh.elapsed_seconds == 0
    _refused(RefusalKind.INVALID_SELECTION, again, _rage(seconds=700))
    later = _attest(again, 30, instance=fresh.instance_id)
    assert _standing(_applied(again, later)).elapsed_seconds == 30


def test_the_scene_names_the_rage_and_its_attested_time() -> None:
    from afterworlds.pipeline.rpg import scene

    rendered = scene._subject(_barbarian(raging=True, elapsed=200), True)
    assert rendered["rage"] == [{"instance_id": "rage-1", "elapsed_seconds": 200}]
    assert "rage" not in scene._subject(_barbarian(), True)


def test_time_and_its_end_touch_nothing_but_the_rage() -> None:
    """Another condition and another standing effect, and the Rages counter,
    are untouched by an attestation and by the end at 600 seconds."""
    prone = ConditionInstance(
        instance_id="prone-1",
        condition=ConditionKind.PRONE,
        visibility=ConditionVisibility.VISIBLE,
    )
    barbarian = _barbarian(raging=True, conditions=(prone,), expended=1)
    other = ActiveEffect(
        instance_id="other-1",
        source=GrantSource(record_key="equipment.weapons.sap", component_key="sap"),
        concentration=False,
    )
    barbarian = _with_state(
        barbarian,
        active_effects=(*(barbarian.stored.state.active_effects or ()), other),
    )
    state = barbarian.stored.state
    for seconds in (300, 600):
        record = _attest(barbarian, seconds)
        assert {e.target for e in record.sheet_effects} == {"rage"}
        barbarian = _applied(barbarian, record)
    after = barbarian.stored.state
    assert rage.active(barbarian) is None
    assert after.conditions == state.conditions
    assert [e for e in after.active_effects or () if e.instance_id != "rage-1"] == [
        other
    ]
    assert after.usage_counters == state.usage_counters


def test_with_a_sequence_time_is_attested_like_any_dice_free_operation() -> None:
    result = _turn(
        _barbarian(raging=True, created=3, elapsed=60),
        _rage(seconds=90),
        sequences=True,
    )
    # Nothing to pause for: no sequence is opened, the record is delivered.
    assert result.sequence is None
    [timed] = result.proposals
    assert json.loads(timed.modifiers_json)["result"] == "recorded"
    assert timed.turn_uses == ()


def test_a_raging_character_rolls_initiative_unaffected() -> None:
    """Entering combat: Initiative is a Dexterity check, which Rage neither
    blocks nor gives Advantage, and it changes nothing about the Rage."""
    barbarian = _barbarian(raging=True, elapsed=200)
    dice = _Deciding(None, 12)
    proposal = RollProposal(
        check_label="Initiative",
        subsystem_tag="check",
        visibility=RollVisibility.SHOWN,
        operation="initiative",
    )
    record = _resolve(barbarian, proposal, dice=dice)
    assert dice.rolled == ["1d20"]
    assert f"{RAGE}/strength_advantage" not in json.loads(record.modifiers_json).get(
        "advantage_sources", []
    )
    assert not any(e.target == "rage" for e in record.sheet_effects)


def test_a_raging_characters_saves_read_rages_typed_advantage() -> None:
    """C17 types Advantage on Strength saving throws: a raging character's
    Strength save has it, its Constitution save does not, and neither is
    refused for the standing Rage. Untyped (C16), the Rage still refuses."""
    raging = _barbarian(raging=True, elapsed=200)
    strength = saves.prepare(raging, AbilityScore.STRENGTH, 13, "test")
    assert strength.advantage_sources == (f"{RAGE}/strength_advantage",)
    assert f"feature:{RAGE}" in strength.authorities
    assert "source:classes.barbarian" in strength.authorities  # still proficient
    constitution = saves.prepare(raging, AbilityScore.CONSTITUTION, 13, "test")
    assert constitution.advantage_sources == ()
    calm = saves.prepare(_barbarian(), AbilityScore.STRENGTH, 13, "test")
    assert calm.advantage_sources == ()
    # Untyped (the superseded C16), the Rage still refuses the save.
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(
            _barbarian(raging=True, index=c16_index()),
            AbilityScore.STRENGTH,
            13,
            "t",
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert RAGE in caught.value.detail
    # A Rage whose typed early end has come is not read as standing.
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(
            _barbarian(raging=True, conditions=(_incapacitated(),)),
            AbilityScore.STRENGTH,
            13,
            "t",
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # A failure imposing one of its typed early-end conditions, or one that
    # brings it (Stunned brings Incapacitated), keeps the Rage held: applying
    # it would record no end. Prone does neither.
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(
            raging, AbilityScore.STRENGTH, 13, "t", frozenset({ConditionKind.STUNNED})
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    prone = saves.prepare(
        raging, AbilityScore.STRENGTH, 13, "t", frozenset({ConditionKind.PRONE})
    )
    assert RAGE in caught.value.detail
    assert prone.advantage_sources == (f"{RAGE}/strength_advantage",)


def test_a_damaging_save_effect_on_a_raging_character_refuses_before_any_die() -> None:
    """The consumer the save change opens: a creature's breath on a raging
    character. On the untyped-benefits variant Rage's Damage Resistance is
    prose, so the target's damage preflight refuses before any die is rolled
    (the recorded C19's typed Resistance: ``test_rage_combat``)."""
    from tests.pipeline.rpg.test_creature_effects import (
        _breath,
        _subjects,
        _wyrmling,
    )

    dragon = _wyrmling()
    raging = _barbarian(raging=True, elapsed=60, index=untyped_benefits())
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _breath(dragon, raging), raging, None, dice, False, _subjects(dragon)
        )
    dice.roll.assert_not_called()
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert RAGE in caught.value.detail


def test_a_recorded_total_at_the_cap_is_not_read_as_raging() -> None:
    corrupt = _barbarian(raging=True, elapsed=600)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(corrupt, _check("athletics", "strength"))
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_cap_in_rounds_is_refused_not_converted() -> None:
    facts = dict(c17_facts())
    facts[(RAGE, "duration")] = tuple(
        (
            EffectMaximumDurationFact(
                span=ElapsedSpan(amount=100, unit=TimeUnit.ROUND, or_until=None)
            )
            if isinstance(f, EffectMaximumDurationFact)
            else f
        )
        for f in facts[(RAGE, "duration")]
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.terms(_with_facts(facts))
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert "rounds" in caught.value.detail


def _incapacitated() -> ConditionInstance:
    return ConditionInstance(
        instance_id="inc",
        condition=ConditionKind.INCAPACITATED,
        visibility=ConditionVisibility.VISIBLE,
    )


PLATE = dataclasses.replace(item("equipment.armor.plate_armor"), equipped=True)


@pytest.mark.parametrize(
    ("kwargs", "mode", "kind", "detail"),
    [
        ({"raging": True}, "enter", RefusalKind.INVALID_SELECTION, "already active"),
        ({"expended": 3}, "enter", RefusalKind.INVALID_SELECTION, "no Rage left"),
        # C18's typed entry restriction: not entered in Heavy armor.
        (
            {"items": (PLATE,)},
            "enter",
            RefusalKind.INVALID_SELECTION,
            "not entered in heavy armor",
        ),
        (
            {"conditions": (_incapacitated(),)},
            "enter",
            RefusalKind.INVALID_SELECTION,
            "Bonus Action",
        ),
        ({}, "extend", RefusalKind.INVALID_SELECTION, "no Rage to extend"),
        (
            {"raging": True, "items": (PLATE,)},
            "extend",
            RefusalKind.MISSING_STATE,
            "plate_armor is worn",
        ),
        (
            {"raging": True, "conditions": (_incapacitated(),)},
            "extend",
            RefusalKind.INVALID_SELECTION,
            "Bonus Action",
        ),
    ],
)
def test_refusals_come_before_any_effect(
    kwargs: dict[str, Any], mode: str, kind: RefusalKind, detail: str
) -> None:
    refusal = _refused(kind, _barbarian(**kwargs), _rage(mode))
    assert detail in refusal.detail


def test_a_typed_early_end_refuses_a_time_attestation_on_an_unrecorded_end() -> None:
    raging = _barbarian(raging=True, conditions=(_incapacitated(),))
    refusal = _refused(
        RefusalKind.MISSING_STATE, raging, _rage(seconds=60), TurnCoordination()
    )
    assert "incapacitated" in refusal.detail


SCALE = dataclasses.replace(item("equipment.armor.scale_mail"), equipped=True)
LEATHER = dataclasses.replace(item("equipment.armor.leather_armor"), equipped=True)


@pytest.mark.parametrize(
    "items",
    [
        pytest.param((), id="unarmored"),
        pytest.param((LEATHER,), id="light"),
        pytest.param((SCALE,), id="medium"),
    ],
)
def test_entry_outside_heavy_armor_spends_a_use(items: tuple[Any, ...]) -> None:
    barbarian = _barbarian(items=items)
    record = _resolve(barbarian, _rage(), _coordination(barbarian))
    after = _applied(barbarian, record)
    assert _standing(after).elapsed_seconds == 0
    assert _rages(after).expended == 1


def test_entry_already_in_heavy_armor_is_refused_before_a_use_is_spent() -> None:
    assert rage.terms(selected_index()).entry_refused_in is ArmorCategory.HEAVY
    for expended in (0, 3):  # the armor is refused before the counter is read
        refusal = _refused(
            RefusalKind.INVALID_SELECTION,
            _barbarian(items=(PLATE,), expended=expended),
            _rage(),
        )
        assert refusal.detail == (
            "the character wears equipment.armor.plate_armor, and "
            f"{RAGE}/rage is not entered in heavy armor"
        )


def test_donning_heavy_armor_while_raging_is_the_early_end_not_the_entry_bar() -> None:
    """Donning is C17's typed early end of a standing Rage; wearing is C18's
    entry restriction. Each is read from its own fact."""
    raging = _barbarian(raging=True, items=(PLATE,))
    for proposal in (_rage("extend"), _rage(seconds=60)):
        refusal = _refused(
            RefusalKind.MISSING_STATE, raging, proposal, TurnCoordination()
        )
        assert "plate_armor is worn" in refusal.detail
    # An early end naming no armor leaves the entry restriction in force.
    duration = tuple(
        (
            EffectEndsEarlyFact(
                when=(
                    EarlyEnd(
                        dons_armor=None, has_condition=ConditionKind.INCAPACITATED
                    ),
                )
            )
            if isinstance(f, EffectEndsEarlyFact)
            else f
        )
        for f in c17_facts()[(RAGE, "duration")]
    )
    index = _with_facts({(RAGE, "duration"): duration})
    assert rage.terms(index).entry_refused_in is ArmorCategory.HEAVY
    _refused(
        RefusalKind.INVALID_SELECTION, _barbarian(items=(PLATE,), index=index), _rage()
    )


@pytest.mark.parametrize("items", [(), (PLATE,)], ids=["unarmored", "heavy"])
def test_the_pre_c18_binding_is_refused_entry_on_certification(
    items: tuple[Any, ...],
) -> None:
    """The superseded C17 types no entry restriction (its donning early end
    is not one); it is no longer the selected release, so entry is refused
    at the release, armor or not, and no prose clause stands in. The
    restriction's own no-fact branch is proved on the selected binding with
    the fact removed in memory (no override marked)."""
    assert rage.terms(c17_index()).entry_refused_in is None
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(items=items, index=c17_index()),
        _rage(),
    )
    assert refusal.detail.endswith(f"projection {C17_PROJECTION}")
    without = _with_facts({(RAGE, "rage"): c17_facts()[(RAGE, "rage")]})
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(items=items, index=without),
        _rage(),
    )
    assert "types no entry restriction" in refusal.detail


def test_an_override_removing_the_restriction_is_refused_as_an_override() -> None:
    """In-memory variant: the selected release with the restriction removed and
    the Rage record marked as override-touched (as ``from_authority`` marks
    any applied override, suppression included). It is refused as an
    override before the no-fact branch, never read as pre-C18 or as no
    restriction; no use is spent."""
    removed = dataclasses.replace(
        _with_facts({(RAGE, "rage"): c17_facts()[(RAGE, "rage")]}),
        overridden=frozenset({RAGE}),
    )
    refusal = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(items=(PLATE,), index=removed),
        _rage(),
    )
    assert refusal.detail.startswith(f"an override changed {RAGE}")
    assert "types no entry restriction" not in refusal.detail


def test_two_entry_restrictions_are_refused() -> None:
    rage_facts = (*c17_facts()[(RAGE, "rage")], c18_fact())
    index = _with_facts(
        {
            (RAGE, "rage"): (
                *rage_facts,
                EffectEntryRestrictionFact(refused_while_wearing=ArmorCategory.MEDIUM),
            )
        }
    )
    _refused(RefusalKind.UNSUPPORTED_CAPABILITY, _barbarian(index=index), _rage())


def test_a_barbarian_1_enters_on_its_two_uses() -> None:
    barbarian = _barbarian(level=1, expended=1)
    record = _resolve(barbarian, _rage(), _coordination(barbarian))
    assert _rages(_applied(barbarian, record)).expended == 2
    _refused(RefusalKind.INVALID_SELECTION, _barbarian(level=1, expended=2), _rage())


def test_a_character_without_rage_or_its_counter_is_refused() -> None:
    wizard = srd_character(index=selected_index())
    _refused(RefusalKind.INVALID_SELECTION, wizard, _rage())
    countless = _with_state(_barbarian(), usage_counters=())
    _refused(RefusalKind.MISSING_STATE, countless, _rage())


def test_rage_is_its_own_turns_bonus_action() -> None:
    barbarian = _barbarian()
    other = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=uuid4()),
            instance=2,
        ),
        next_instance=3,
    )
    _refused(RefusalKind.INVALID_SELECTION, barbarian, _rage(), other)
    with pytest.raises(AdjudicationRefusal):
        _resolve(barbarian, _rage(), None)


def test_rage_names_nothing_else() -> None:
    proposal = _rage().model_copy(update={"skill": "athletics"})
    _refused(RefusalKind.INVALID_SELECTION, _barbarian(), proposal)


def test_the_superseded_c16_is_refused_every_rage_operation() -> None:
    """Negative control: a story still bound to C16 (which types none of
    Rage) is refused entry, extension and an attestation before any effect,
    on its binding, and C16 alone gives no Rage terms."""
    for kw, proposal in (
        ({}, _rage()),
        ({"raging": True}, _rage("extend")),
        ({"raging": True}, _rage(seconds=60)),
    ):
        _refused(
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            _barbarian(index=c16_index(), **kw),
            proposal,
        )


def test_revision_1_facts_alone_do_not_spend_a_use() -> None:
    """Without revision 2's uses, early end, extension and longest duration
    a Rages column is no authority to spend, nor time to end a Rage."""
    barbarian = _barbarian(index=revision_1_index())
    refusal = _refused(RefusalKind.MISSING_AUTHORITY, barbarian, _rage())
    assert "uses" in refusal.detail
    raging = _barbarian(index=revision_1_index(), raging=True)
    _refused(RefusalKind.MISSING_AUTHORITY, raging, _rage(seconds=60))


# ---------------------------------------------------------------------------
# Checks while raging
# ---------------------------------------------------------------------------


def _check(skill: str, ability: str, hidden: bool = False) -> RollProposal:
    from afterworlds.models.rpg import PerceptionSight

    return RollProposal(
        check_label=f"{skill} check",
        subsystem_tag="check",
        visibility=RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
        operation="difficulty_check",
        ability=ability,
        skill=skill,
        difficulty="medium",
        # Perception by ear: stated, as the GameMaster must (null light = not
        # by sight); these tests are about the ability, not what is seen.
        perception_sight=PerceptionSight(light=None) if skill == "perception" else None,
    )


class _Deciding:
    """Dice that roll *faces* and answer the ability choice with *choice*."""

    def __init__(self, choice: str | None, *faces: int) -> None:
        self.choice, self.faces = choice, faces
        self.asked: list[Any] = []
        self.rolled: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        pick = max(self.faces) if expression == "2d20kh1" else self.faces[0]
        return DiceResult(expression=expression, raw_rolls=self.faces, chosen=pick)

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.choice


def test_the_player_makes_an_option_check_with_strength() -> None:
    """Intimidation (Primal Knowledge's proficiency) as a Strength check:
    Strength modifier, its ordinary training and Rage's Advantage."""
    dice = _Deciding("strength", 4, 12)
    record = _resolve(
        _barbarian(raging=True), _check("intimidation", "charisma"), dice=dice
    )
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == ["charisma", "strength"]
    assert asked.source_refs == (f"{PK}/primal_knowledge",)
    assert dice.rolled == ["2d20kh1"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["breakdown"] == {"strength_modifier": 3, "proficiency_bonus": 2}
    assert provenance["ability_options"] == ["charisma", "strength"]
    assert provenance["ability_chosen_by"] == "player"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert record.total == 12 + 5
    assert {f"feature:{RAGE}", f"feature:{PK}"} <= set(provenance["authorities"])


def test_the_player_keeps_the_usual_ability_without_advantage() -> None:
    dice = _Deciding("wisdom", 9)
    record = _resolve(
        _barbarian(raging=True), _check("perception", "wisdom"), dice=dice
    )
    assert dice.rolled == ["1d20"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "wisdom"
    assert provenance["ability_chosen_by"] == "player"
    assert f"{RAGE}/strength_advantage" not in provenance.get("advantage_sources", [])


def test_the_gamemaster_proposal_stands_without_a_decision() -> None:
    # A plain dice source cannot ask. A hidden check applies the player's
    # standing preference instead (test_primal_hidden_preference.py).
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(7, 15), chosen=15
    )
    record = _resolve(_barbarian(raging=True), _check("stealth", "strength"), dice=dice)
    provenance = json.loads(record.modifiers_json)
    assert provenance["ability"] == "strength"
    assert provenance["ability_chosen_by"] == "gamemaster"


def test_athletics_has_rage_advantage_and_no_choice() -> None:
    dice = _Deciding("strength", 3, 11)
    record = _resolve(
        _barbarian(raging=True), _check("athletics", "strength"), dice=dice
    )
    assert dice.asked == [] and dice.rolled == ["2d20kh1"]
    provenance = json.loads(record.modifiers_json)
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]
    assert "ability_options" not in provenance


@pytest.mark.parametrize(
    ("kwargs", "skill"),
    [
        pytest.param({}, "perception", id="not-raging"),
        pytest.param({"raging": True, "level": 2}, "perception", id="no-option"),
        pytest.param({"raging": True}, "insight", id="not-an-option-skill"),
    ],
)
def test_a_strength_check_outside_the_option_is_refused(
    kwargs: dict[str, Any], skill: str
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(_barbarian(**kwargs), _check(skill, "strength"))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_non_raging_barbarian_checks_once_rage_is_typed() -> None:
    proposal = _check("athletics", "strength")
    dice = _Deciding(None, 10)
    record = _resolve(_barbarian(), proposal, dice=dice)
    provenance = json.loads(record.modifiers_json)
    assert dice.rolled == ["1d20"] and "ability_options" not in provenance
    # Revision 1 alone (no early end or cap) keeps the contributor hold.
    with pytest.raises(AdjudicationRefusal):
        _resolve(_barbarian(index=revision_1_index()), proposal)


def test_a_raging_check_refuses_once_the_rage_ended_unrecorded() -> None:
    barbarian = _barbarian(raging=True, conditions=(_incapacitated(),))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(barbarian, _check("athletics", "strength"))
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_a_raging_contest_with_the_option_is_refused() -> None:
    barbarian = _barbarian(raging=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.contest_check(
            barbarian,
            AbilityScore.WISDOM,
            Skill.PERCEPTION,
            MagicMock(),
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_a_raging_strength_contest_has_rage_advantage() -> None:
    prepared = checks.contest_check(
        _barbarian(raging=True), AbilityScore.STRENGTH, Skill.ATHLETICS, MagicMock()
    )
    assert f"{RAGE}/strength_advantage" in prepared.advantage_sources


# ---------------------------------------------------------------------------
# Through the adjudication turn service
# ---------------------------------------------------------------------------


def _turn(
    character: TurnCharacter,
    *proposals: RollProposal,
    dice: Any = None,
    instance: int = 5,
    sequences: bool = False,
) -> Any:
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    document = _coordination(character, instance)
    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: None,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        character,
        dice or _Deciding(None, 10),
        provider=_FakeProvider(
            [
                # perception_sight.light is required but nullable: keep it.
                p.model_dump(mode="json", exclude_none=True)
                | (
                    {"perception_sight": p.perception_sight.model_dump(mode="json")}
                    if p.perception_sight is not None
                    else {}
                )
                for p in proposals
            ]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=sequences,
    )


def test_with_a_sequence_the_turn_pauses_for_the_players_choice() -> None:
    """Production persists an action-resolution sequence. Entering, the Turn
    first pauses for Rage's standing election (C19 types the benefits and
    the attack means of extension); with a Rage standing, it pauses to ask
    which ability the check uses. Nothing is rolled before an answer."""
    dice = MagicMock()
    entering = _turn(
        _barbarian(),
        _rage(),
        _check("perception", "wisdom"),
        dice=dice,
        sequences=True,
    )
    start = entering.sequence
    assert start is not None
    snapshot, operation, _ = start.pause.decision
    assert operation == 0
    assert snapshot.prompt.startswith("While this Rage lasts")
    raging = _turn(
        _barbarian(raging=True, created=4),
        _check("perception", "wisdom"),
        dice=dice,
        sequences=True,
    )
    start = raging.sequence
    assert start is not None
    snapshot, operation, _ = start.pause.decision
    assert operation == 0
    assert "Primal Knowledge" in snapshot.prompt
    dice.roll.assert_not_called()


def test_entering_then_checking_in_one_turn() -> None:
    """The preflight checks the Strength-option check against the Rage the
    same Turn enters. The player is asked Rage's election at entry, then
    chooses Strength for the check."""
    dice = _Deciding("strength", 6, 14)
    result = _turn(_barbarian(), _rage(), _check("intimidation", "charisma"), dice=dice)
    entered, check = result.proposals
    assert [u.key for u in entered.turn_uses] == ["play.actions/one_bonus_action"]
    election, ability = dice.asked
    assert election.source_refs == (f"{RAGE}/duration",)
    assert [o.option_id for o in ability.options] == ["charisma", "strength"]
    assert dice.rolled == ["2d20kh1"]
    provenance = json.loads(check.modifiers_json)
    assert provenance["ability"] == "strength"
    assert f"{RAGE}/strength_advantage" in provenance["advantage_sources"]


def test_a_strength_option_check_before_the_rage_is_refused() -> None:
    dice = _Deciding("strength", 10)
    with pytest.raises(AdjudicationRefusal):
        _turn(_barbarian(), _check("perception", "strength"), _rage(), dice=dice)
    assert dice.rolled == []


def test_one_bonus_action_a_turn() -> None:
    dice = _Deciding(None, 10)
    with pytest.raises(AdjudicationRefusal):
        _turn(_barbarian(raging=True, created=3), _rage("extend"), _rage("extend"))
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(_barbarian(raging=True, created=5), _rage("extend"), dice=dice)
    assert "next turn" in caught.value.detail
    assert dice.rolled == []
    result = _turn(_barbarian(raging=True, created=3), _rage("extend"))
    [record] = result.proposals
    assert [u.key for u in record.turn_uses] == ["play.actions/one_bonus_action"]


def test_attesting_time_spends_no_action_beside_an_extension() -> None:
    result = _turn(
        _barbarian(raging=True, created=3, elapsed=60),
        _rage(seconds=180),
        _rage("extend"),
    )
    timed, extended = result.proposals
    assert timed.turn_uses == ()
    assert [u.key for u in extended.turn_uses] == ["play.actions/one_bonus_action"]
    provenance = json.loads(extended.modifiers_json)
    assert provenance["elapsed_seconds"] == 180  # read from the Rage it timed


def test_a_rage_ended_by_time_cannot_be_extended_in_the_same_turn() -> None:
    dice = _Deciding(None, 10)
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(
            _barbarian(raging=True, created=3, elapsed=60),
            _rage(seconds=600),
            _rage("extend"),
            dice=dice,
        )
    assert "no Rage to extend" in caught.value.detail
    assert dice.rolled == []


def test_attacks_and_saves_while_raging_stay_refused() -> None:
    """On the untyped-benefits variant Rage Damage and Damage Resistance are
    not executed: a raging character's attacks refuse before any die
    (``mastery.other_effects``). The recorded C19 executes them
    (``test_rage_combat``)."""
    from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal

    wolf = _creature(hp=40)
    club = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
    barbarian = _barbarian(raging=True, items=(club,), index=untyped_benefits())
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _proposal(wolf, club),
            barbarian,
            None,
            dice,
            gm_cheating=False,
            subjects={("creature", str(wolf.subject_id)): wolf},
            coordination=_coordination(barbarian),
        )
    dice.roll.assert_not_called()
    assert f"active effect {RAGE}" in caught.value.detail
