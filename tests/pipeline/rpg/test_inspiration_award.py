"""CRD Issue 15d (#231 M1): the GameMaster's Heroic Inspiration award, the
rule (``pipeline/rpg/inspiration.py``), on the recorded releases.

``playing-the-game.md``:417-425 and ``rules-glossary.md``:865-869. Recorded
C25 types the award on ``play.d20_tests/gaining_heroic_inspiration`` as a
field-less ``heroic_inspiration_award`` (schema 37) and keeps the component's
``gamemaster_latitude``: the award executes. Recorded C24 (lifted to schema
37, content unchanged) leaves it prose: it refuses by name. C25 published but
not yet certified refuses as another release.

:func:`c25_selected` is the selected release as certified (``capability``'s
``CERTIFIED_RELEASE`` and ``AWARD_FINGERPRINT``): recorded C27 now, which
carries C25's award unchanged; nothing patched. Only the
negatives (C24, before certification, malformed shapes) patch them.
Delivered Turns: ``tests/pipeline/orchestrator/test_heroic_inspiration_award_turn.py``;
over HTTP on the published C25:
``tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py``.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from functools import cache
from typing import Any, ClassVar
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import ResolvedAdjudicationRecord, SheetEffect
from afterworlds.pipeline.rpg import capability, inspiration
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    AdjudicationRefusal,
    RefusalKind,
    governing_fingerprint,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import _barbarian, _with_facts, _with_state
from tests.services.dnd5e_state.builders import (
    PACKAGE,
    RELEASE,
    index_for,
    real_index,
    s1_index,
)

GAINING = ("play.d20_tests", "gaining_heroic_inspiration")
LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")
REASON = "Held the collapsing bridge so the villagers could cross"

#: Recorded C25, which typed the award, and the award's pin on it (the
#: certification owner's repin, ``review-15d-m1/m1-c25-cert/probe/probe-reads.json``).
#: Recorded C26 carried the award unchanged (``review-15d-m1/m1-c26-cert/recert/``),
#: and so do C27, C28, C29, C30 and the selected C31 (#231 M2, ``.claude-pr/m2-scratch/
#: cert28.md``, ``cert29.md`` and ``cert30.md``: the award set holds), so the pin
#: holds on it; ``c25``/``c25_selected`` keep their names for their importers
#: and are the selected C31.
C25_PROJECTION = UUID("bca371d8-c6cb-56de-a846-c5a08bf1e119")
C26_PROJECTION = UUID("e2a302e9-ace9-542f-93cb-ba29ed6a16ca")
C27_PROJECTION = UUID("25e1654b-2db5-5d8a-b340-f0a060407f29")
C31_PROJECTION = UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120")
C25_AWARD_PIN = "e57636d00c0d1d2203f3fa048bfd3a996356a9a6aaf05a60a2ac8116850b52da"  # noqa: E501  # pragma: allowlist secret
C25_ORACLE = "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
#: Recorded C24, superseded by C25, and the award's pin on it.
C24_ORACLE = "srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
C24_PROJECTION = UUID("6f4cce5b-dca9-5dca-bdc3-9dc9c64a0d57")
C24_AWARD_PIN = "3579333ebd4de71011bbccea953541be5fc5c94ba720e2b30ee96addb9685406"  # noqa: E501  # pragma: allowlist secret


def _release(projection: UUID) -> tuple[UUID, str, UUID]:
    return (UUID(PACKAGE), RELEASE, projection)


@cache
def c25() -> AuthorityIndex:
    """The recorded, selected release (C29, the award as C25 typed it):
    nothing injected."""
    index = real_index()
    assert index.binding.mechanical_projection_uuid == C31_PROJECTION
    return index


@cache
def c24_lifted() -> AuthorityIndex:
    """Recorded C24's content under this tree's schema (lifted to 37)."""
    return index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C24_ORACLE))


@pytest.fixture()
def c25_selected() -> AuthorityIndex:
    """The selected release as certified: nothing patched."""
    assert _release(C31_PROJECTION) == capability.CERTIFIED_RELEASE
    assert capability.AWARD_FINGERPRINT == C25_AWARD_PIN
    return c25()


@dataclass(frozen=True)
class FieldedAward:
    """A shape C25 does not type: the family with a field."""

    FAMILY: ClassVar[str] = "heroic_inspiration_award"
    awarded_by: str = "game_master"


@dataclass(frozen=True)
class LimitOf:
    FAMILY: ClassVar[str] = "heroic_inspiration_limit"
    at_most: int


def _hero(index: AuthorityIndex, held: bool | None = False) -> TurnCharacter:
    return _with_state(_barbarian(index=index), heroic_inspiration=held)


def _award(
    character: TurnCharacter, records: tuple[ResolvedAdjudicationRecord, ...] = ()
) -> ResolvedAdjudicationRecord:
    checked = inspiration.check(character)
    held = inspiration.held_after(character, records)
    return inspiration.record(character, REASON, checked, held=held, gm_cheating=False)


def _refused(kind: RefusalKind, character: TurnCharacter) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        inspiration.check(character)
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def test_recorded_c25_types_the_award_with_no_field(c25_selected: Any) -> None:
    component = c25_selected.component(*GAINING)
    assert component is not None
    assert component.irreducibility_reason_code == "gamemaster_latitude"
    [fact] = [ef.fact for ef in component.facts]
    assert type(fact).__name__ == "HeroicInspirationAwardFact"
    assert dataclasses.fields(fact) == ()
    assert capability.certify_award(c25_selected)["fingerprint"] == C25_AWARD_PIN


def test_c24_types_no_award_so_it_refuses_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    index = c24_lifted()
    component = index.component(*GAINING)
    assert component is not None and component.facts == ()
    assert component.irreducibility_reason_code == "gamemaster_latitude"
    # C24 as it was certified: its pin holds, then the untyped award refuses.
    monkeypatch.setattr(
        capability,
        "CERTIFIED_RELEASE",
        _release(index.binding.mechanical_projection_uuid),
    )
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C24_AWARD_PIN)
    capability.certify_award(index)
    for held in (False, True):
        detail = _refused(RefusalKind.MISSING_AUTHORITY, _hero(index, held))
        assert inspiration.AWARD_REF in detail


def test_a_story_still_bound_to_c24_is_another_release(c25_selected: Any) -> None:
    index = c24_lifted()
    stale = dataclasses.replace(
        index,
        binding=index.binding.model_copy(
            update={"mechanical_projection_uuid": C24_PROJECTION}
        ),
    )
    detail = _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(stale))
    assert "certified for release" in detail


def test_c25_before_its_certification_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Strict: a typed award selected (C28 now) but neither the release nor
    the award's pin moved, the award refuses; moved release, unmoved pin, it
    refuses too."""
    monkeypatch.setattr(capability, "CERTIFIED_RELEASE", _release(C24_PROJECTION))
    monkeypatch.setattr(capability, "AWARD_FINGERPRINT", C24_AWARD_PIN)
    _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(c25()))
    monkeypatch.setattr(capability, "CERTIFIED_RELEASE", _release(C31_PROJECTION))
    detail = _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(c25()))
    assert "Heroic Inspiration award rules differ" in detail


def test_a_typed_award_gives_it_once_with_its_provenance(c25_selected: Any) -> None:
    hero = _hero(c25_selected)
    record = _award(hero)
    [effect] = record.sheet_effects
    assert (effect.target, effect.operation, effect.value_json) == (
        "heroic_inspiration",
        "set",
        "true",
    )
    assert effect.subject_id == hero.subject_id
    assert record.expression == "" and record.raw_rolls == ()
    assert record.check_label == "Heroic Inspiration"
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == inspiration.AWARD
    assert (provenance["outcome"], provenance["before"], provenance["after"]) == (
        "gained",
        False,
        True,
    )
    assert provenance["reason"] == REASON
    assert set(provenance["authorities"]) == {
        f"source:{inspiration.AWARD_REF}",
        f"source:{inspiration.LIMIT_REF}",
    }
    assert provenance["certification"]["rules"] == "heroic_inspiration_award"
    assert provenance["certification"]["fingerprint"] == C25_AWARD_PIN
    assert UUID(provenance["binding"]["projection_uuid"]) == C31_PROJECTION
    assert apply_effects(hero.stored.state, record.sheet_effects).heroic_inspiration
    view = inspiration.writer_view(record)
    assert REASON not in view.model_dump_json()
    assert view.player_facing_summary == (
        "The GameMaster gives the character Heroic Inspiration."
    )


def test_a_duplicate_is_lost_never_stacked(c25_selected: Any) -> None:
    record = _award(_hero(c25_selected, True))
    assert record.sheet_effects == ()
    provenance = json.loads(record.modifiers_json)
    assert (provenance["outcome"], provenance["before"]) == ("lost", True)
    assert "lost" in inspiration.writer_view(record).player_facing_summary
    hidden = inspiration.writer_view(record, beside_hidden=True)
    assert "lost" not in hidden.player_facing_summary


def _setting(
    hero: TurnCharacter, value: bool, *, subject: UUID | None = None
) -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="x",
        visibility=RollVisibility.SHOWN,
        expression="1d20",
        raw_rolls=(10,),
        modifiers_json="{}",
        total=10,
        outcome="success",
        sheet_effects=(
            SheetEffect(
                target="heroic_inspiration",
                operation="set",
                value_json=json.dumps(value),
                subject_kind="character",
                subject_id=subject or hero.subject_id,
            ),
        ),
        source="ai",
        gm_cheating_at_roll=False,
    )


def test_the_award_lands_after_the_turns_own_spend_or_gain(c25_selected: Any) -> None:
    """Ordered after the Turn's operations: spent on one of them, it is
    gained again; gained by one (Heroic Warrior, a rest), it is lost."""
    held = _hero(c25_selected, True)
    spent = _award(held, (_setting(held, False),))
    assert json.loads(spent.modifiers_json)["outcome"] == "gained"
    assert apply_effects(
        apply_effects(held.stored.state, _setting(held, False).sheet_effects),
        spent.sheet_effects,
    ).heroic_inspiration
    lacking = _hero(c25_selected, False)
    gained = _award(lacking, (_setting(lacking, True),))
    assert json.loads(gained.modifiers_json)["outcome"] == "lost"
    assert gained.sheet_effects == ()
    # Another character's holding is not this one's.
    other = _award(lacking, (_setting(lacking, True, subject=uuid4()),))
    assert json.loads(other.modifiers_json)["outcome"] == "gained"


def test_a_sheet_recording_no_holding_is_refused(c25_selected: Any) -> None:
    _refused(RefusalKind.MISSING_STATE, _hero(c25_selected, None))


def _pinned(monkeypatch: pytest.MonkeyPatch, index: AuthorityIndex) -> AuthorityIndex:
    """*index*'s own pin, so a shape check is reached (negative cases only)."""
    monkeypatch.setattr(
        capability,
        "AWARD_FINGERPRINT",
        capability._fingerprint(index, capability.AWARD_RULES),
    )
    return index


@pytest.mark.parametrize(
    "facts",
    [("twice",), (FieldedAward(),)],
    ids=["two_awards", "with_a_field"],
)
def test_a_shape_not_executed_refuses(
    facts: tuple[Any, ...], c25_selected: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    [real] = [ef.fact for ef in c25_selected.component(*GAINING).facts]
    typed = (real, real) if facts == ("twice",) else facts
    index = _pinned(monkeypatch, _with_facts({GAINING: typed}, c25_selected))
    detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, _hero(index))
    assert inspiration.AWARD_REF in detail


@pytest.mark.parametrize("limit", [(), (LimitOf(at_most=2),)], ids=["none", "two"])
def test_the_limit_of_one_must_be_typed(
    limit: tuple[Any, ...], c25_selected: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = _pinned(monkeypatch, _with_facts({LIMIT: limit}, c25_selected))
    detail = _refused(RefusalKind.MISSING_AUTHORITY, _hero(index))
    assert inspiration.LIMIT_REF in detail


def _supplied_by_override(index: AuthorityIndex, key: str) -> AuthorityIndex:
    record = index.records["play.d20_tests"]
    return dataclasses.replace(
        index,
        records={
            **index.records,
            "play.d20_tests": dataclasses.replace(
                record,
                components=tuple(
                    (
                        dataclasses.replace(c, supplied_by_override_id="house-rule")
                        if c.semantic_key == key
                        else c
                    )
                    for c in record.components
                ),
            ),
        },
    )


def test_an_override_or_another_release_is_not_the_certified_authority(
    c25_selected: Any,
) -> None:
    # Elsewhere in the record (not authentic S1): the shared reroll policy.
    touched = dataclasses.replace(c25_selected, overridden=frozenset({GAINING[0]}))
    assert "an override changed" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(touched)
    )
    # On either rule itself, its exact payload kept: the pinned pair moves.
    for key in (GAINING[1], LIMIT[1]):
        house = _supplied_by_override(c25_selected, key)
        _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(house))
    record = c25_selected.records["play.d20_tests"]
    removed = dataclasses.replace(
        touched,
        records={
            **touched.records,
            "play.d20_tests": dataclasses.replace(
                record,
                components=tuple(
                    c for c in record.components if c.semantic_key != GAINING[1]
                ),
            ),
        },
    )
    assert "absent" in _refused(RefusalKind.MISSING_AUTHORITY, _hero(removed))
    other = dataclasses.replace(
        c25_selected,
        binding=c25_selected.binding.model_copy(
            update={"release_version": "5.2.1-other"}
        ),
    )
    assert "certified for release" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, _hero(other)
    )


def test_the_authentic_s1_binding_keeps_the_award(c25_selected: Any) -> None:
    s1 = s1_index()
    assert s1.overridden == frozenset({"play.d20_tests"})
    record = _award(_hero(s1))
    assert json.loads(record.modifiers_json)["outcome"] == "gained"


def test_typing_the_award_moves_no_certified_operation() -> None:
    """C25's award sits on a component no operation governs: from C24 to C25
    every operation's fingerprint holds; only the award's own pin moved.
    Recorded C25 is read from its committed file (the selected release has
    moved on: C28 moved every operation's fingerprint with its own data)."""
    before = c24_lifted()
    after = index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C25_ORACLE))
    assert after.binding.mechanical_projection_uuid == C25_PROJECTION
    for operation in MANIFEST:
        try:
            was = governing_fingerprint(before, operation)
        except AdjudicationRefusal:
            continue  # the contest without S1: absent either way
        assert governing_fingerprint(after, operation) == was, operation
    assert capability._fingerprint(before, capability.AWARD_RULES) == C24_AWARD_PIN
    assert C24_AWARD_PIN != C25_AWARD_PIN


@pytest.mark.parametrize("sequences", [False, True], ids=["completed", "paused"])
def test_a_move_interrupted_for_a_reaction_keeps_the_award(
    c25_selected: Any, monkeypatch: pytest.MonkeyPatch, sequences: bool
) -> None:
    """The Reactions a move triggers are code-found, possibly by hidden
    creatures: they never refuse the award. The goblin's Opportunity Attack
    hits; without a sequence the award follows it in the Turn, and when the
    hit asks the Sojourner to keep going, the sequence holds it."""
    from tests.pipeline.rpg import test_adjudication_service as service_tests
    from tests.pipeline.rpg import test_opportunity_attacks as oa

    class _Awarding(service_tests._FakeProvider):
        def call(self, request: Any) -> Any:
            result = super().call(request)
            [part] = result.content_parts
            part.tool_input["heroic_inspiration_award"] = {"reason": REASON}
            return result

    monkeypatch.setattr(oa, "HERO", _with_state(oa.HERO, heroic_inspiration=False))
    monkeypatch.setattr(oa, "_FakeProvider", _Awarding)
    goblin = oa._goblin()
    document = oa._document(goblin)
    [trigger] = oa._triggers(document, goblin)
    result = oa._adjudicate(
        document,
        [goblin],
        [oa._strike(goblin, trigger.trigger_id)],
        (trigger,),
        oa._dice((18,), (3,)),
        sequences=sequences,
    )
    assert result.stopped_by == trigger.trigger_id
    told = json.dumps([v.model_dump(mode="json") for v in result.writer_views])
    assert REASON not in told
    if not sequences:
        hit, award = result.proposals
        assert hit.reaction is not None and award == result.heroic_inspiration_award
        assert json.loads(award.modifiers_json)["outcome"] == "gained"
        assert result.writer_views[-1].check_label == inspiration.LABEL
        return
    assert result.sequence is not None and result.sequence.award == REASON
    assert result.heroic_inspiration_award is None
    assert inspiration.LABEL not in [r.check_label for r in result.proposals]
    assert "Heroic Inspiration" not in told
