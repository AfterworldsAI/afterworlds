"""Rests as episodes — CRD Issue 15d (#231).

Every case but the controls runs on the recorded, selected release, whose
rest rules are checked equal to the raw C19 candidate's below (on the
superseded C19's pinned file; the selected release carries them unchanged). The
superseded C18, loaded from its pinned file, types none of them and is
refused at the release (the historical control). In-memory variants (a
component reverted to C18's, or removed, or an override marked) are named as
such. Effects are applied as the store would, and each step reads the state
the last one left (reloaded from JSON where a test says so).
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DamageType,
    DieSize,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ActiveTurn,
    ChoiceRecord,
    ConditionInstance,
    Dnd5eCharacterState,
    GrantSource,
    HitPointDicePool,
    OriginSelection,
    RestAnchors,
    SlotLevel,
    SpellSlotPool,
    TurnCoordination,
    UsageCounter,
    VocabularyChoice,
)
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    LifecycleAttestation,
    RestActivity,
    RollProposal,
    SheetEffect,
)
from afterworlds.pipeline.rpg import capability, damage, economy, rage
from afterworlds.pipeline.rpg import rest as rest_rules
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter, _initiative_stops
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import (
    C18_PROJECTION,
    _applied,
    _barbarian,
    _me,
    _rage,
    _rage_effect,
    _rages,
    _resolve,
    _with_state,
    c18_index,
    c19_index,
    reverted_to_c18,
    selected_index,
)

LONG, SHORT = "glossary.long_rest", "glossary.short_rest"
ELF, HUMAN = "character_origins.elf", "character_origins.human"
_STOPPERS = [
    {"event": "rolling_initiative", "hours": None},
    {"event": "casting_spell_other_than_cantrip", "hours": None},
    {"event": "taking_damage", "hours": None},
    {"event": "physical_exertion", "hours": 1},
]
#: The C19 rest rules, as the candidate's schema-31 payloads.
C19_REST: dict[tuple[str, str], list[dict[str, Any]]] = {
    (LONG, "starting"): [
        {
            "family": "rest_start_requirement",
            "rest": "long_rest",
            "minimum_hit_points": 1,
        }
    ],
    (SHORT, "starting"): [
        {
            "family": "rest_start_requirement",
            "rest": "short_rest",
            "minimum_hit_points": 1,
        }
    ],
    (LONG, "long_rest"): [
        {"family": "rest_minimum_duration", "rest": "long_rest", "at_least_hours": 8},
        {
            "family": "rest_activity",
            "rest": "long_rest",
            "sleep_at_least_hours": 6,
            "light_activity_at_most_hours": 2,
            "nothing_more_strenuous_than": None,
        },
    ],
    (SHORT, "short_rest"): [
        {
            "family": "rest_activity",
            "rest": "short_rest",
            "sleep_at_least_hours": None,
            "light_activity_at_most_hours": None,
            "nothing_more_strenuous_than": "light_activity",
        }
    ],
    (LONG, "interruptions"): [
        {
            "family": "rest_interruption",
            "rest": "long_rest",
            "stopped_by": _STOPPERS,
            "benefits_of": "short_rest",
            "if_rested_at_least_hours": 1,
        }
    ],
    (SHORT, "interruptions"): [
        {
            "family": "rest_interruption",
            "rest": "short_rest",
            "stopped_by": _STOPPERS[:3],
            "benefits_of": None,
            "if_rested_at_least_hours": None,
        }
    ],
    (LONG, "resuming"): [
        {
            "family": "rest_resumption",
            "rest": "long_rest",
            "added_hours_per_interruption": 1,
        }
    ],
    (ELF, "trance"): [
        {
            "family": "rest_alternative",
            "rest": "long_rest",
            "finish_in_hours": 4,
            "spent_in": "trancelike_meditation",
            "retains_consciousness": True,
        }
    ],
    (HUMAN, "resourceful"): [
        {"family": "heroic_inspiration_gain", "on_finishing": "long_rest"}
    ],
    ("play.d20_tests", "only_one_heroic_inspiration"): [
        {
            "family": "heroic_inspiration_limit",
            "at_most": 1,
            "duplicate_may_go_to": "player_character_in_group_who_lacks_it",
        }
    ],
}
HOUR = 3600
C19 = Path(__file__).parents[3] / "review-15d-m1" / "candidate-c19" / "c19.json"


def test_the_recorded_c19_carries_exactly_the_candidates_rest_rules() -> None:
    """:data:`C19_REST` is exactly every ``rest_*`` and Heroic Inspiration
    fact the raw C19 candidate adds, where it adds it; the recorded C19 (its
    pinned file) carries each beside the superseded C18's own facts there,
    and nothing else; the selected release carries them unchanged (drift
    fails here, not in play)."""
    stated: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in json.loads(C19.read_text(encoding="utf-8"))["facts"]:
        if entry["fact"]["family"].startswith(("rest_", "heroic_inspiration_")):
            key = (entry["record_key"], entry["component_key"])
            stated.setdefault(key, []).append(entry["fact"])
    assert stated == C19_REST
    recorded, before = c19_index(), c18_index()
    for (record_key, component), payloads in C19_REST.items():
        found = recorded.component(record_key, component)
        prior = before.component(record_key, component)
        assert found is not None and prior is not None
        assert found.applies_when is None
        assert sorted(map(repr, (f.fact for f in found.facts))) == sorted(
            map(
                repr,
                (*(f.fact for f in prior.facts), *map(fact_from_payload, payloads)),
            )
        )
        now = selected_index().component(record_key, component)
        assert now is not None
        assert sorted(map(repr, (f.fact for f in now.facts))) == sorted(
            map(repr, (f.fact for f in found.facts))
        )


def _barb(**kw: Any) -> TurnCharacter:
    """The rage tests' Barbarian, as a Halfling: its species (a High Elf)
    brings a Trance and a Long Rest option, which the elf cases add back."""
    built = _barbarian(index=kw.pop("index", None) or selected_index(), **kw)
    state = built.stored.state
    return _with_state(
        built,
        species=OriginSelection(record_key="character_origins.halfling"),
        choices=tuple(c for c in state.choices or () if c.source.record_key != ELF),
    )


def _step(
    step: str,
    instance: str | None = None,
    seconds: int | None = None,
    **fields: Any,
) -> RollProposal:
    return RollProposal(
        check_label="Rest",
        subsystem_tag="rest",
        visibility=RollVisibility.SHOWN,
        operation="rest",
        rest_step=step,  # type: ignore[arg-type]
        attestation=(
            None
            if instance is None
            else LifecycleAttestation(instance_id=instance, elapsed_seconds=seconds)
        ),
        **fields,
    )


#: What the GameMaster attests: a Short Rest kept to light activity, a Long
#: Rest's 6 hours' sleep and 2 of light activity, an hour of exertion.
CALM = {"rest_activity": RestActivity(beyond_light_activity=False)}
SLEPT = {
    "rest_activity": RestActivity(
        sleep_seconds=6 * HOUR, light_activity_seconds=2 * HOUR
    )
}
DECLINE = {"hit_point_dice": "decline"}


def _exertion(seconds: int = HOUR) -> dict[str, Any]:
    return {
        "rest_interruption": "physical_exertion",
        "rest_activity": RestActivity(exertion_seconds=seconds),
    }


def _short_finish(instance: str = "rest-1.1", seconds: int = HOUR) -> RollProposal:
    return _step("finish", instance, seconds, **DECLINE, **CALM)


def _long_finish(
    seconds: int = 8 * HOUR, segment: str = "rest-1.1", **fields: Any
) -> RollProposal:
    return _step(
        "finish", segment, seconds, **{"rest_options": "decline", **SLEPT, **fields}
    )


def _run(character: TurnCharacter, proposal: RollProposal) -> tuple[TurnCharacter, Any]:
    record = _resolve(character, proposal)
    return _applied(character, record), record


def _refused(kind: RefusalKind, character: TurnCharacter, proposal: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(character, proposal)
    assert caught.value.kind is kind, caught.value
    return str(caught.value)


def _anchors(character: TurnCharacter) -> RestAnchors:
    found = character.stored.state.rest_anchors
    assert found is not None
    return found


def _episode(character: TurnCharacter) -> Any:
    found = _anchors(character).episode
    assert found is not None
    return found


def _hurt(character: TurnCharacter, current: int) -> TurnCharacter:
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(character, hit_points=hp.model_copy(update={"current": current}))


def _current_hp(character: TurnCharacter) -> int:
    hp = character.stored.state.hit_points
    assert hp is not None
    return hp.current


def _reloaded(character: TurnCharacter) -> TurnCharacter:
    """The character as a fresh read of its stored JSON gives it."""
    state = Dnd5eCharacterState.model_validate_json(
        character.stored.state.model_dump_json()
    )
    return dataclasses.replace(
        character, stored=dataclasses.replace(character.stored, state=state)
    )


def _start(character: TurnCharacter, kind: str = "short") -> TurnCharacter:
    after, _ = _run(character, _step("start", rest=kind))
    return after


def _untyped(monkeypatch: pytest.MonkeyPatch) -> AuthorityIndex:
    """The selected release less its recovery facts, in memory (a binding
    that types none, as C27 did), checked behind ``rest``'s certificate
    against the selected release so each reader's own named refusal shows;
    the certificate's own refusal is
    ``test_m2_recovery.test_an_override_of_a_governed_rest_fact_refuses_certification``.
    """
    from tests.pipeline.rpg.test_m2_recovery import untyped

    original = rest_rules.certify
    monkeypatch.setattr(
        rest_rules,
        "certify",
        lambda op, index: original(
            op, selected_index() if index is untyped() else index
        ),
    )
    return untyped()


# ---------------------------------------------------------------------------
# The episode
# ---------------------------------------------------------------------------


def test_a_short_rest_is_named_by_code_and_finishes_after_its_typed_hour() -> None:
    barbarian = _hurt(_barb(expended=3), 5)
    started = _start(barbarian)
    assert (_episode(started).instance_id, _episode(started).rest) == (
        "rest-1",
        "short_rest",
    )
    assert _episode(started).status == "running" and _anchors(started).begun == 1
    assert "needs 3600 seconds" in _refused(
        RefusalKind.INVALID_SELECTION, started, _short_finish(seconds=HOUR - 1)
    )
    after, record = _run(started, _short_finish())
    assert _rages(after).expended == 2
    assert _current_hp(after) == 5  # a Short Rest restores none
    assert _anchors(after) == RestAnchors(last_short_rest_marker="rest-1", begun=1)
    provenance = json.loads(record.modifiers_json)
    assert provenance["step"] == "finish" and provenance["rested_seconds"] == HOUR
    assert provenance["activity"] == {"beyond_light_activity": False}
    assert record.raw_rolls == ()


def test_a_short_rest_is_kept_to_light_activity() -> None:
    started = _start(_barb(expended=1))
    assert "rest_activity: beyond_light_activity" in _refused(
        RefusalKind.MISSING_STATE, started, _step("finish", "rest-1.1", HOUR, **DECLINE)
    )
    assert "nothing more strenuous than light activity" in _refused(
        RefusalKind.INVALID_SELECTION,
        started,
        _step(
            "finish",
            "rest-1.1",
            HOUR,
            **DECLINE,
            rest_activity=RestActivity(beyond_light_activity=True),
        ),
    )
    # A Long Rest's bounds are not a Short Rest's.
    _refused(
        RefusalKind.MISSING_STATE,
        started,
        _step("finish", "rest-1.1", HOUR, **DECLINE, **SLEPT),
    )
    assert _rages(started).expended == 1


def test_start_judges_the_typed_hit_points_now_and_one_rest_runs_at_a_time() -> None:
    assert "at least 1 Hit Point" in _refused(
        RefusalKind.INVALID_SELECTION, _hurt(_barb(), 0), _step("start", rest="short")
    )
    knocked_out = ConditionInstance(
        instance_id="ko",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        _barb(conditions=(knocked_out,)),
        _step("start", rest="short"),
    )
    started = _start(_barb())
    for kind in ("short", "long"):  # another rest, of either kind, waits
        assert "is in progress" in _refused(
            RefusalKind.INVALID_SELECTION, started, _step("start", rest=kind)
        )


def test_no_bare_or_stale_rest_is_finished_twice_or_across_kinds() -> None:
    """A/B/A and cross-kind credit: only the code-named rest in progress can
    finish, once; a new rest gets a new name."""
    barbarian = _barb(expended=3)
    assert "no rest in progress" in _refused(
        RefusalKind.INVALID_SELECTION, barbarian, _short_finish()
    )
    one = _start(barbarian)
    _refused(RefusalKind.INVALID_SELECTION, one, _short_finish("nap-a"))
    one, _ = _run(one, _short_finish())
    assert _rages(one).expended == 2
    _refused(RefusalKind.INVALID_SELECTION, one, _short_finish())
    two = _start(one)
    assert _episode(two).instance_id == "rest-2"
    _refused(RefusalKind.INVALID_SELECTION, two, _short_finish("rest-1.1"))
    two, _ = _run(two, _short_finish("rest-2.1"))
    assert _rages(two).expended == 1
    # A Long Rest started after them is a third rest; neither earlier name
    # reaches it, and a Short Rest's finish is not a Long Rest's.
    three = _start(two, "long")
    _refused(RefusalKind.INVALID_SELECTION, three, _short_finish("rest-2.1"))
    _refused(
        RefusalKind.MISSING_STATE,
        three,
        _step("finish", "rest-3.1", 8 * HOUR, **CALM, rest_options="decline"),
    )
    assert _rages(three).expended == 1


def test_the_owners_worked_case() -> None:
    """70 minutes, interrupted: a Short Rest's benefits (one Rage use).
    Resumed, 10 minutes, interrupted again: nothing, although 80 minutes have
    been rested. Resumed and finished: 8 hours plus 2."""
    resting = _start(_hurt(_barb(expended=3), 5), "long")
    resting, record = _run(
        resting, _step("interrupt", "rest-1.1", 70 * 60, **_exertion(), **DECLINE)
    )
    assert _rages(resting).expended == 2
    provenance = json.loads(record.modifiers_json)
    assert (provenance["credited"], provenance["benefits_of"]) == (True, "short_rest")
    assert provenance["recorded_by"] == "gamemaster"
    assert provenance["exertion_seconds"] == HOUR
    assert _current_hp(resting) == 5  # never a Long Rest's healing
    assert _anchors(resting).last_long_rest_marker is None
    held = _episode(resting)
    assert (held.status, held.rested_seconds, held.interruptions) == (
        "interrupted",
        4200,
        1,
    )
    resting, _ = _run(resting, _step("resume", "rest-1.1"))
    assert _episode(resting).segment == "rest-1.2"
    # The first interruption proposed again names a segment that is over.
    first = _step("interrupt", "rest-1.1", 70 * 60, **_exertion(), **DECLINE)
    assert "not the segment" in _refused(RefusalKind.INVALID_SELECTION, resting, first)
    assert _rages(resting).expended == 2
    # Ten fresh minutes: no benefit, and none is asked.
    assert "confers no benefits" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step("interrupt", "rest-1.2", 600, **_exertion(), **DECLINE),
    )
    resting, record = _run(resting, _step("interrupt", "rest-1.2", 600, **_exertion()))
    assert json.loads(record.modifiers_json)["credited"] is False
    assert _rages(resting).expended == 2
    resting, _ = _run(resting, _step("resume", "rest-1.2"))
    # 8 + 2 hours over every segment: 4200 + 600 rested so far.
    short_by = 10 * HOUR - 4800 - 1
    assert "needs 36000 seconds rested (2 interruption(s))" in _refused(
        RefusalKind.INVALID_SELECTION, resting, _long_finish(short_by, "rest-1.3")
    )
    after, record = _run(resting, _long_finish(short_by + 1, "rest-1.3"))
    assert _rages(after).expended == 0
    hp = after.stored.state.hit_points
    assert hp is not None and hp.current == hp.maximum
    assert _anchors(after) == RestAnchors(last_long_rest_marker="rest-1", begun=1)
    provenance = json.loads(record.modifiers_json)
    assert provenance["options_declined"] == [
        "classes.barbarian.weapon_mastery (change a Weapon Mastery choice)"
    ]
    assert provenance["finished_by"] == "rest"


def test_a_fresh_hour_after_resuming_qualifies_again() -> None:
    resting = _start(_barb(expended=3), "long")
    for n, (seconds, credited) in enumerate(
        ((70 * 60, True), (HOUR - 1, False), (HOUR, True)), start=1
    ):
        fields = DECLINE if credited else {}
        segment = f"rest-1.{n}"
        resting, record = _run(
            resting, _step("interrupt", segment, seconds, **_exertion(), **fields)
        )
        assert json.loads(record.modifiers_json)["credited"] is credited
        resting, _ = _run(resting, _step("resume", segment))
    assert _rages(resting).expended == 1
    assert _episode(resting).interruptions == 3


def test_an_hour_of_exertion_is_measured_apart_from_the_rest() -> None:
    """59 minutes of exertion does not stop a Long Rest; 60 does, whatever
    the time rested before it."""
    resting = _start(_barb(expended=2), "long")
    assert "rest_activity.exertion_seconds" in _refused(
        RefusalKind.MISSING_STATE,
        resting,
        _step(
            "interrupt",
            "rest-1.1",
            2 * HOUR,
            rest_interruption="physical_exertion",
            **DECLINE,
        ),
    )
    assert "at least 1 hour(s) of physical_exertion; 3540" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step("interrupt", "rest-1.1", 2 * HOUR, **_exertion(59 * 60), **DECLINE),
    )
    # Two hours' rest before 60 minutes' exertion: credited; the exertion is
    # not rest time.
    after, record = _run(
        resting, _step("interrupt", "rest-1.1", 2 * HOUR, **_exertion(HOUR), **DECLINE)
    )
    assert _episode(after).rested_seconds == 2 * HOUR
    assert json.loads(record.modifiers_json)["credited"] is True
    # Only the timed event takes a length; nothing else is attested there.
    timed = RestActivity(exertion_seconds=HOUR)
    assert "is not timed" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step(
            "interrupt",
            "rest-1.1",
            2 * HOUR,
            rest_interruption="casting_spell_other_than_cantrip",
            rest_activity=timed,
            **DECLINE,
        ),
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step(
            "interrupt",
            "rest-1.1",
            2 * HOUR,
            rest_interruption="physical_exertion",
            rest_activity=RestActivity(exertion_seconds=HOUR, sleep_seconds=60),
            **DECLINE,
        ),
    )


def test_a_long_rest_finishes_only_within_its_typed_sleep_and_activity() -> None:
    resting = _start(_barb(expended=3), "long")
    for activity, needle in (
        (None, "sleep_seconds"),
        (RestActivity(sleep_seconds=6 * HOUR), "light_activity_seconds"),
        (
            RestActivity(sleep_seconds=6 * HOUR - 1, light_activity_seconds=0),
            "sleeps at least 6 hours",
        ),
        (
            RestActivity(sleep_seconds=6 * HOUR, light_activity_seconds=2 * HOUR + 1),
            "at most 2 hours",
        ),
        (
            RestActivity(sleep_seconds=7 * HOUR, light_activity_seconds=2 * HOUR),
            "longer than",
        ),
    ):
        _refused_any = pytest.raises(AdjudicationRefusal)
        with _refused_any as caught:
            _resolve(resting, _long_finish(rest_activity=activity))
        assert needle in str(caught.value), caught.value
    assert _rages(resting).expended == 3
    # It can be given up, with nothing conferred.
    after, _ = _run(resting, _step("abandon", "rest-1.1"))
    assert _anchors(after).episode is None and _rages(after).expended == 3
    assert _anchors(after).last_long_rest_marker is None


def test_an_interrupted_short_rest_is_over_with_nothing() -> None:
    resting = _start(_barb(expended=2))
    assert "not stopped by physical_exertion" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step("interrupt", "rest-1.1", 2 * HOUR, **_exertion()),
    )
    after, record = _run(
        resting,
        _step(
            "interrupt",
            "rest-1.1",
            2 * HOUR,
            rest_interruption="casting_spell_other_than_cantrip",
        ),
    )
    assert _anchors(after).episode is None and _rages(after).expended == 2
    assert json.loads(record.modifiers_json)["credited"] is False
    _refused(RefusalKind.INVALID_SELECTION, after, _step("resume", "rest-1.1"))


# ---------------------------------------------------------------------------
# Interruptions the application executes
# ---------------------------------------------------------------------------


def test_damage_stops_the_rest_and_only_code_names_it() -> None:
    resting = _start(_barb(expended=2), "long")
    assert "records the taking_damage it executes" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step(
            "interrupt", "rest-1.1", HOUR, rest_interruption="taking_damage", **DECLINE
        ),
    )
    taken = damage.take_damage(resting, 3, DamageType.SLASHING, critical=False)
    assert len([e for e in taken.effects if e.target == "rest_anchors"]) == 1
    hit = _with_state(
        resting, **dict(apply_effects(resting.stored.state, taken.effects))
    )
    assert _episode(hit).stopped_by == "taking_damage"
    # A second hit keeps the first record.
    again = damage.take_damage(hit, 2, DamageType.SLASHING, critical=False)
    assert not [e for e in again.effects if e.target == "rest_anchors"]
    assert "attest that interruption first" in _refused(
        RefusalKind.MISSING_STATE, hit, _long_finish()
    )
    assert "as the application recorded it" in _refused(
        RefusalKind.INVALID_SELECTION,
        hit,
        _step("interrupt", "rest-1.1", HOUR, **_exertion(), **DECLINE),
    )
    # What it earned is settled, never dropped by giving the rest up.
    assert "attest that interruption first" in _refused(
        RefusalKind.MISSING_STATE, hit, _step("abandon", "rest-1.1")
    )
    after, record = _run(hit, _step("interrupt", "rest-1.1", HOUR, **DECLINE))
    provenance = json.loads(record.modifiers_json)
    assert (provenance["event"], provenance["recorded_by"]) == (
        "taking_damage",
        "application",
    )
    assert _rages(after).expended == 1
    # No rest, no record.
    plain = damage.take_damage(_barb(), 3, DamageType.SLASHING, critical=False)
    assert not [e for e in plain.effects if e.target == "rest_anchors"]


def test_the_scene_shows_the_rest_in_progress_and_what_stopped_it() -> None:
    from afterworlds.pipeline.rpg import scene

    resting = _start(_barb(), "long")
    taken = damage.take_damage(resting, 1, DamageType.SLASHING, critical=False)
    hit = _with_state(
        resting, **dict(apply_effects(resting.stored.state, taken.effects))
    )
    assert scene._subject(hit, True)["rests"] == {
        "begun": 1,
        "episode": {
            "instance_id": "rest-1",
            "rest": "long_rest",
            "status": "running",
            "rested_seconds": 0,
            "interruptions": 0,
            "stopped_by": "taking_damage",
            "segment": "rest-1.1",
            "rage_seconds": 0,
            "rage_rested_from": 0,
        },
    }


def test_initiative_stops_each_rollers_own_rest() -> None:
    """Independent subjects: each roller's rest is stopped on its own sheet;
    a character that does not roll keeps resting."""
    first = _start(_barb(expended=1), "long")
    second = _start(_barb(expended=2))
    second = dataclasses.replace(
        second, stored=dataclasses.replace(second.stored, sheet_id=uuid4())
    )
    assert first.subject_id != second.subject_id
    subjects = {("character", str(second.subject_id)): second}
    both = _initiative_stops((_me(first), _me(second)), first, subjects)
    assert [
        (e.subject_id, json.loads(e.value_json)["episode"]["stopped_by"]) for e in both
    ] == [
        (first.subject_id, "rolling_initiative"),
        (second.subject_id, "rolling_initiative"),
    ]
    only = _initiative_stops((_me(second),), first, subjects)
    assert [e.subject_id for e in only] == [second.subject_id]
    # A resting character's own Initiative roll stops its rest in its record.
    roll = RollProposal(
        check_label="Initiative",
        subsystem_tag="combat",
        visibility=RollVisibility.SHOWN,
        operation="initiative",
    )
    previewed = D20RulesSystemAdapter().preview_effects(roll, first, {}, None)
    assert [e.target for e in previewed] == ["rest_anchors"]


# ---------------------------------------------------------------------------
# Benefits: what applies, what is asked, what is refused
# ---------------------------------------------------------------------------


def test_a_standing_rage_ends_before_its_uses_come_back() -> None:
    resting = _start(_barb(raging=True, expended=1))
    record = _resolve(resting, _short_finish())
    assert [(e.target, e.operation) for e in record.sheet_effects] == [
        ("rage", "end_effect"),
        ("usage_counter", "set"),
        ("rest_anchors", "set"),
    ]
    after = _applied(resting, record)
    assert rage.active(after) is None and _rages(after).expended == 0
    assert json.loads(record.modifiers_json)["rage_ended"] == "rage-1"


SPELL = {"rest_interruption": "casting_spell_other_than_cantrip"}


def _rage_seconds(character: TurnCharacter) -> int | None:
    standing = rage.active(character)
    return None if standing is None else standing.elapsed_seconds


@pytest.mark.parametrize(
    ("before", "rested", "after"),
    [(599, 1, None), (0, 30 * 60, None), (200, 300, 500)],
    ids=["599+1", "30-minutes", "200+300"],
)
def test_rest_time_counts_on_a_standing_rage_with_or_without_benefits(
    before: int, rested: int, after: int | None
) -> None:
    """An interrupted Short Rest confers nothing, but its time is the Rage's
    too: at the typed ten minutes it ends; short of them it is recorded, and
    the same record again counts nothing twice."""
    resting = _start(_barb(raging=True, elapsed=before, expended=1))
    assert (_episode(resting).rage_instance, _episode(resting).rage_seconds) == (
        "rage-1",
        before,
    )
    record = _resolve(resting, _step("interrupt", "rest-1.1", rested, **SPELL))
    done = _applied(resting, record)
    assert _rage_seconds(done) == after and _rages(done).expended == 1
    assert _rage_seconds(_applied(done, record)) == after


def test_a_rages_time_is_not_counted_twice_across_segments() -> None:
    resting = _start(_barb(raging=True, elapsed=100, expended=1), "long")
    resting, _ = _run(resting, _step("interrupt", "rest-1.1", 200, **SPELL))
    assert _rage_seconds(resting) == 300
    resting, _ = _run(resting, _step("resume", "rest-1.1"))
    # Re-anchored at the total that already holds the first segment.
    assert (_episode(resting).rage_seconds, _episode(resting).rage_rested_from) == (
        300,
        200,
    )
    resting, _ = _run(resting, _step("interrupt", "rest-1.2", 250, **SPELL))
    assert _rage_seconds(resting) == 550  # 100 + 200 + 250, not 300 + 450
    # A Rage entered after the rest began is not timed by it.
    other = _with_state(
        resting,
        active_effects=tuple(
            e.model_copy(update={"instance_id": "rage-2"})
            for e in resting.stored.state.active_effects or ()
        ),
    )
    resumed, _ = _run(other, _step("resume", "rest-1.2"))
    assert _episode(resumed).rage_instance == "rage-2"  # anchored at resuming
    calm = _start(_barb(), "long")
    unanchored = _with_state(calm, active_effects=(_rage_effect(calm),))
    assert "was not standing" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        unanchored,
        _step("interrupt", "rest-1.1", 60, **SPELL),
    )


def test_rage_time_attested_while_interrupted_is_the_resumed_base() -> None:
    """The same Rage, its total attested to 500 between segments, is
    re-anchored at resuming: 100 more seconds rested end it at ten minutes."""
    resting = _start(_barb(raging=True, elapsed=100, expended=1), "long")
    resting, _ = _run(resting, _step("interrupt", "rest-1.1", 200, **SPELL))
    assert _rage_seconds(resting) == 300
    resting = _applied(
        resting, _resolve(resting, _rage(seconds=500), TurnCoordination())
    )
    assert _rage_seconds(resting) == 500
    resting, _ = _run(resting, _step("resume", "rest-1.1"))
    assert _episode(resting).rage_instance == "rage-1"
    assert (_episode(resting).rage_seconds, _episode(resting).rage_rested_from) == (
        500,
        200,
    )
    resting, record = _run(resting, _step("interrupt", "rest-1.2", 100, **SPELL))
    assert rage.active(resting) is None
    provenance = json.loads(record.modifiers_json)
    assert provenance["rage_ended"] == "rage-1"
    assert provenance["rage_time"]["elapsed_seconds"] == 600
    assert _episode(resting).rested_seconds == 300


def test_an_hours_exertion_ends_a_rage_but_is_never_rested() -> None:
    """A minute's rest, then an hour's exertion: the exertion is game time
    apart from the rest, so the Rage ends; only the minute is rested, and it
    earns nothing."""
    resting = _start(_barb(raging=True, elapsed=0, expended=1), "long")
    resting, record = _run(resting, _step("interrupt", "rest-1.1", 60, **_exertion()))
    assert rage.active(resting) is None
    provenance = json.loads(record.modifiers_json)
    assert provenance["rage_ended"] == "rage-1"
    assert provenance["rage_time"]["elapsed_seconds"] == 60 + HOUR
    assert provenance["credited"] is False and "benefits_of" not in provenance
    assert _episode(resting).rested_seconds == 60 and _rages(resting).expended == 1


def test_the_regain_is_bound_to_the_feature_that_types_it() -> None:
    resting = _start(_barb(expended=1))
    record = _resolve(resting, _short_finish())
    authorities = json.loads(record.modifiers_json)["authorities"]
    assert {f"source:{rage.RAGE}", "source:classes.barbarian"} <= set(authorities)
    touched = dataclasses.replace(selected_index(), overridden=frozenset({rage.RAGE}))
    resting = _start(_barb(expended=1, index=touched))
    assert f"an override changed {rage.RAGE}" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, resting, _short_finish()
    )


def test_hit_point_dice_and_options_are_the_players(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The rage Barbarian records three d6: not a Barbarian's d12 (AC2).
    dice = (HitPointDicePool(die=DieSize.D12, total=3, expended=0),)
    legal = _with_state(_barb(), hit_point_dice=dice)
    resting = _start(legal)
    assert "ask the player" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step("finish", "rest-1.1", HOUR, **CALM),
    )
    spend = _step("finish", "rest-1.1", HOUR, hit_point_dice="spend", **CALM)
    # Spending runs on the selected release (test_m2_recovery); a binding
    # that does not type it refuses by name.
    untyped = _start(
        _with_state(_barb(index=_untyped(monkeypatch)), hit_point_dice=dice)
    )
    assert "Hit Point Dice" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, untyped, spend
    )
    # From a pool its class levels do not give, no die is spent: the sheet's
    # repair is named first (declining still finishes, as the other cases show).
    assert "repair the sheet before spending any" in _refused(
        RefusalKind.MISSING_STATE, _start(_barb()), spend
    )
    # A Barbarian's Short Rest offers no optional change.
    assert "no optional change" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step("finish", "rest-1.1", HOUR, rest_options="decline", **DECLINE, **CALM),
    )
    long = _start(_barb(), "long")
    assert "weapon_mastery" in _refused(
        RefusalKind.INVALID_SELECTION, long, _long_finish(rest_options=None)
    )
    # M2 D4: the Barbarian's swap is typed (C27 rest_swap); taking it runs as
    # decisions (tests/pipeline/rpg/test_m2_recovery.py), none here: no change.
    taken = json.loads(_resolve(long, _long_finish(rest_options="take")).modifiers_json)
    assert all(not s["changes"] for s in taken["weapon_mastery_swaps"])
    _refused(RefusalKind.INVALID_SELECTION, long, _long_finish(**DECLINE))


def _species(
    character: TurnCharacter, key: str, *choices: ChoiceRecord
) -> TurnCharacter:
    state = character.stored.state
    return _with_state(
        character,
        species=OriginSelection(
            record_key=key, choice_ids=tuple(c.choice_id for c in choices)
        ),
        choices=(*(state.choices or ()), *choices),
    )


def test_human_resourceful_gives_heroic_inspiration_in_the_same_record() -> None:
    """A Human finishing a Long Rest without Heroic Inspiration gains it, in
    the record that finishes the rest; applying the record again changes
    nothing and the step itself is not proposed twice."""
    resting = _start(_species(_barb(expended=1), HUMAN), "long")
    assert resting.stored.state.heroic_inspiration is False
    record = _resolve(resting, _long_finish())
    targets = [e.target for e in record.sheet_effects]
    assert targets[-2:] == ["heroic_inspiration", "rest_anchors"]
    assert {e.subject_id for e in record.sheet_effects} == {resting.subject_id}
    provenance = json.loads(record.modifiers_json)
    assert provenance["heroic_inspiration"] == {
        "by": f"{HUMAN}/resourceful",
        "before": False,
        "after": True,
        "duplicate_lost": False,
    }
    assert f"source:{HUMAN}" in provenance["authorities"]
    assert not any("resourceful" in d for d in provenance["options_declined"])
    after = _applied(resting, record)
    assert after.stored.state.heroic_inspiration is True
    assert _rages(after).expended == 0
    assert _applied(after, record).stored.state == after.stored.state
    assert "no rest in progress" in _refused(
        RefusalKind.INVALID_SELECTION, after, _long_finish()
    )


@pytest.mark.parametrize(
    ("operation", "value"),
    [("set", "1"), ("set", '"yes"'), ("set", "null"), ("delta", "true")],
)
def test_heroic_inspiration_is_only_set_true_or_false(
    operation: str, value: str
) -> None:
    state = _barb().stored.state
    bad = SheetEffect(
        target="heroic_inspiration",
        operation=operation,  # type: ignore[arg-type]
        value_json=value,
    )
    with pytest.raises(ValueError, match="set true or false"):
        apply_effects(state, (bad,))
    good = SheetEffect(target="heroic_inspiration", operation="set", value_json="true")
    assert apply_effects(state, (good,)).heroic_inspiration is True


def test_an_inspired_humans_duplicate_is_lost_unasked() -> None:
    """Already inspired: the duplicate is lost in the one-character group
    (ADR-015c), with no prompt and no other subject named."""
    inspired = _with_state(_species(_barb(), HUMAN), heroic_inspiration=True)
    resting = _start(inspired, "long")
    record = _resolve(resting, _long_finish())
    assert "heroic_inspiration" not in [e.target for e in record.sheet_effects]
    provenance = json.loads(record.modifiers_json)
    assert provenance["heroic_inspiration"]["duplicate_lost"] is True
    assert provenance["certificate"]["fingerprint"] == (
        capability.MANIFEST[Operation.REST].fingerprint
    )
    assert not any("resourceful" in d for d in provenance["options_declined"])
    assert _applied(resting, record).stored.state.heroic_inspiration is True


def test_resourceful_fails_safe_on_its_authority_and_state() -> None:
    human = _species(_barb(), HUMAN)
    # A Short Rest, or a Long Rest's credited interruption, gives none.
    short = _resolve(_start(human), _short_finish())
    assert "heroic_inspiration" not in json.loads(short.modifiers_json)
    # The adapter alone, on state recording none: held or not, it ends with
    # one under the typed limit; its past is recorded as unknown. Not a play
    # path: such a sheet is not ready, and its delivered Turn fails at the
    # readiness gate first (test_rage_turn's not-ready test).
    unknown = _start(
        _with_state(_species(_barb(expended=1), HUMAN), heroic_inspiration=None),
        "long",
    )
    after, record = _run(unknown, _long_finish())
    assert after.stored.state.heroic_inspiration is True
    assert _rages(after).expended == 0
    provenance = json.loads(record.modifiers_json)
    assert provenance["heroic_inspiration"] == {
        "by": f"{HUMAN}/resourceful",
        "before": None,
        "after": True,
        "duplicate_lost": None,
    }
    assert f"source:{HUMAN}" in provenance["authorities"]
    assert _applied(after, record).stored.state == after.stored.state
    # An override on the Human record is not the certified authority.
    touched = dataclasses.replace(selected_index(), overridden=frozenset({HUMAN}))
    overridden = _start(_species(_barb(index=touched), HUMAN), "long")
    assert f"an override changed {HUMAN}" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION, overridden, _long_finish()
    )
    # An override that removed the gain is reported as an override, never as
    # prose; already inspired, there is nothing for it to change.
    removed = dataclasses.replace(
        reverted_to_c18((HUMAN, "resourceful")), overridden=frozenset({HUMAN})
    )
    by_override = _species(_barb(index=removed), HUMAN)
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _start(by_override, "long"),
        _long_finish(),
    )
    assert f"an override changed {HUMAN}" in detail
    _, record = _run(
        _start(_with_state(by_override, heroic_inspiration=True), "long"),
        _long_finish(),
    )
    assert "heroic_inspiration" not in json.loads(record.modifiers_json)
    # A binding without the typed gain: prose, refused by name when it
    # would change the character, nothing to refuse when already inspired.
    untyped = _species(_barb(index=reverted_to_c18((HUMAN, "resourceful"))), HUMAN)
    assert f"{HUMAN}/resourceful" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _start(untyped, "long"), _long_finish()
    )
    kept, record = _run(
        _start(_with_state(untyped, heroic_inspiration=True), "long"), _long_finish()
    )
    assert "heroic_inspiration" not in json.loads(record.modifiers_json)
    assert kept.stored.state.heroic_inspiration is True


LIMIT = ("play.d20_tests", "only_one_heroic_inspiration")


def _absent(index: AuthorityIndex, key: tuple[str, str]) -> AuthorityIndex:
    """*index* whose record at *key* lacks that component altogether."""
    record = index.records[key[0]]
    kept = tuple(c for c in record.components if c.semantic_key != key[1])
    assert len(kept) == len(record.components) - 1
    return dataclasses.replace(
        index,
        records={
            **index.records,
            key[0]: dataclasses.replace(record, components=kept),
        },
    )


@pytest.mark.parametrize("held", [True, None, False], ids=["held", "legacy", "not"])
def test_the_limit_is_a_governing_component_of_rest(held: bool | None) -> None:
    """Only One Heroic Inspiration governs ``rest`` (pinned in its
    fingerprint). A binding not typing the limit the pin was taken with, or
    lacking the component, is not the certified authority: no rest step runs
    for any character, held, unrecorded or not, before anything is written."""
    assert LIMIT in capability._REST_PROCEDURE
    for index, kind, why in (
        (
            reverted_to_c18(LIMIT),
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
            "an override changed a governing component",
        ),
        (
            _absent(selected_index(), LIMIT),
            RefusalKind.MISSING_AUTHORITY,
            f"governing component {LIMIT[0]}/{LIMIT[1]} is absent",
        ),
    ):
        character = _with_state(
            _species(_barb(index=index), HUMAN), heroic_inspiration=held
        )
        assert why in _refused(kind, character, _step("start", rest="long"))


def test_an_elf_finishes_a_long_rest_in_four_hours_of_trance() -> None:
    elf = _species(_barb(expended=3), ELF)
    resting = _start(elf, "long")
    trance = {"rest_activity": RestActivity(trance_seconds=4 * HOUR)}
    assert "trance_seconds, for character_origins.elf's trancelike_meditation" in (
        _refused(
            RefusalKind.MISSING_STATE,
            resting,
            _long_finish(4 * HOUR, rest_activity=None),
        )
    )
    assert "4 hours spent in trancelike_meditation" in _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _long_finish(4 * HOUR, rest_activity=RestActivity(trance_seconds=4 * HOUR - 1)),
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _long_finish(
            4 * HOUR,
            rest_activity=RestActivity(trance_seconds=4 * HOUR, sleep_seconds=60),
        ),
    )
    after, record = _run(resting, _long_finish(4 * HOUR, **trance))
    assert _rages(after).expended == 0
    provenance = json.loads(record.modifiers_json)
    assert provenance["finished_by"] == "trancelike_meditation"
    assert f"source:{ELF}" in provenance["authorities"]
    # Each interruption still adds its typed hour to the trance's four.
    resting, _ = _run(after, _step("start", "rest-1", 16 * HOUR, rest="long"))
    resting, _ = _run(
        resting,
        _step(
            "interrupt",
            "rest-2.1",
            30 * 60,
            rest_interruption="casting_spell_other_than_cantrip",
        ),
    )
    resting, _ = _run(resting, _step("resume", "rest-2.1"))
    trance5 = {"rest_activity": RestActivity(trance_seconds=4 * HOUR)}
    _refused(
        RefusalKind.INVALID_SELECTION,
        resting,
        _step(
            "finish",
            "rest-2.2",
            5 * HOUR - 30 * 60 - 1,
            rest_options="decline",
            **trance5,
        ),
    )
    finished, _ = _run(
        resting,
        _step(
            "finish", "rest-2.2", 5 * HOUR - 30 * 60, rest_options="decline", **trance5
        ),
    )
    assert _anchors(finished).last_long_rest_marker == "rest-2"
    # The ordinary way is still the elf's, and a non-elf has no trance.
    _run(_start(elf, "long"), _long_finish())
    assert "no typed other way" in _refused(
        RefusalKind.INVALID_SELECTION, _start(_barb(), "long"), _long_finish(**trance)
    )


def test_a_high_elfs_cantrip_is_an_option_asked() -> None:
    lineage = ChoiceRecord(
        choice_id="lineage",
        source=GrantSource(record_key=ELF, component_key="elven_lineage"),
        schema_id="elven-lineage",
        selected=(VocabularyChoice(vocabulary="elven_lineage", value="high_elf"),),
    )
    resting = _start(_species(_barb(), ELF, lineage), "long")
    assert "High Elf cantrip" in _refused(
        RefusalKind.INVALID_SELECTION, resting, _long_finish(rest_options=None)
    )
    # #231 M2: each change on its own. The Barbarian's swap is typed (asked
    # as decisions, none here); the untyped cantrip is named held, not done.
    taken = json.loads(
        _resolve(resting, _long_finish(rest_options="take")).modifiers_json
    )
    assert ["High Elf cantrip" in n for n in taken["options_held"]] == [True]
    assert "weapon_mastery" not in json.dumps(taken["options_held"])
    after, record = _run(resting, _long_finish())
    assert len(json.loads(record.modifiers_json)["options_declined"]) == 2
    assert _anchors(after).last_long_rest_marker == "rest-1"


def _slots(character: TurnCharacter, record_key: str) -> TurnCharacter:
    pool = SpellSlotPool(
        pool_id="pool",
        source=GrantSource(record_key=record_key),
        levels=(SlotLevel(level=1, total=2, expended=1),),
    )
    return _with_state(character, spell_slot_pools=(pool,))


def test_slots_are_refused_only_by_the_rest_that_returns_them() -> None:
    wizardly = _slots(_barb(), "classes.wizard.spellcasting")
    _run(_start(wizardly), _short_finish())  # kept, untouched
    assert "spell slots of pool" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _start(wizardly, "long"), _long_finish()
    )
    pact = _slots(_barb(), "classes.warlock.pact_magic")
    assert "spell slots of pool" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _start(pact), _short_finish()
    )
    # A credited interruption is a Short Rest's benefits: the same judgement.
    _run(
        _start(wizardly, "long"),
        _step("interrupt", "rest-1.1", HOUR, **_exertion(), **DECLINE),
    )


EXHAUSTED = ConditionInstance(
    instance_id="ex",
    condition=ConditionKind.EXHAUSTION,
    visibility=ConditionVisibility.VISIBLE,
    level=1,
)


def _temporary(character: TurnCharacter) -> TurnCharacter:
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(character, hit_points=hp.model_copy(update={"temporary": 3}))


def _spent_dice(character: TurnCharacter) -> TurnCharacter:
    pools = character.stored.state.hit_point_dice or ()
    assert pools
    return _with_state(
        character,
        hit_point_dice=(pools[0].model_copy(update={"expended": 1}), *pools[1:]),
    )


@pytest.mark.parametrize(
    ("make", "needle"),
    [
        (_temporary, "temporary Hit Points"),
        (_spent_dice, "spent Hit Point Dice"),
    ],
)
def test_untyped_long_rest_benefits_refuse_by_name_but_a_short_rest_runs(
    make: Any, needle: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    character = make(_barb(expended=1, index=_untyped(monkeypatch)))
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _start(character, "long"), _long_finish()
    )
    assert needle in detail and "nothing was written" in detail
    after, _ = _run(_start(character), _short_finish())
    assert _rages(after).expended == 0


def _exhausted(*instances: ConditionInstance) -> TurnCharacter:
    return _hurt(_barb(conditions=instances, expended=1), 5)


def _levels(character: TurnCharacter) -> dict[str, int | None]:
    return {
        c.instance_id: c.level
        for c in character.stored.state.conditions or ()
        if c.condition is ConditionKind.EXHAUSTION
    }


def test_a_long_rest_removes_one_exhaustion_level_and_a_short_rest_none() -> None:
    """CRD Issue 15d M2, P0-01 (typed ``glossary.exhaustion/
    removing_exhaustion_levels``): a finished Long Rest takes Exhaustion 2
    to 1, keeping the instance, with every other benefit; it survives
    reload, and the record applied again changes nothing. From 1 the
    condition ends. A Short Rest (inapplicable pair) removes none."""
    two = EXHAUSTED.model_copy(update={"level": 2})
    shortened, _ = _run(_start(_exhausted(two)), _short_finish())
    assert _levels(shortened) == {"ex": 2}
    after, record = _run(_start(_exhausted(two), "long"), _long_finish())
    after = _reloaded(after)
    assert _levels(after) == {"ex": 1}
    hp = after.stored.state.hit_points
    assert hp is not None and hp.current == hp.maximum
    provenance = json.loads(record.modifiers_json)
    assert provenance["exhaustion"] == {
        "instance": "ex",
        "level_before": 2,
        "level_after": 1,
    }
    assert "source:glossary.exhaustion" in provenance["authorities"]
    again = _applied(after, record)
    assert _levels(again) == {"ex": 1}
    ended, _ = _run(_start(_exhausted(EXHAUSTED), "long"), _long_finish())
    assert _levels(ended) == {}


#: Exhaustion a hazard caused, by its source record.
def _from(record: str, instance: str) -> ConditionInstance:
    return EXHAUSTED.model_copy(
        update={"instance_id": instance, "source": GrantSource(record_key=record)}
    )


def test_dehydration_exhaustion_waits_for_water_and_another_level_goes() -> None:
    """``rules-glossary.md``:688 and :1068: Exhaustion caused by dehydration
    or malnutrition can't be removed until the day's water or food is taken,
    which is not judged yet. Beside a removable level, the Long Rest takes
    that one; with only hazard levels it refuses by name before anything is
    written."""
    thirst = _from("glossary.dehydration", "thirst")
    march = EXHAUSTED.model_copy(update={"instance_id": "march"})
    after, _ = _run(_start(_exhausted(thirst, march), "long"), _long_finish())
    assert _levels(after) == {"thirst": 1}
    for record in ("glossary.dehydration", "glossary.malnutrition"):
        only = _start(_exhausted(_from(record, "hazard")), "long")
        detail = _refused(RefusalKind.UNSUPPORTED_CAPABILITY, only, _long_finish())
        assert "dehydration or malnutrition" in detail
        assert "nothing was written" in detail


def test_a_use_whose_recovery_is_not_typed_refuses_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    barbarian = _barb(index=_untyped(monkeypatch))
    other = UsageCounter(
        counter_id="classes.fighter:second_wind",
        source=GrantSource(record_key="classes.fighter"),
        entitlement_key="second_wind",
        maximum=2,
        expended=1,
    )
    spent = _with_state(
        barbarian,
        usage_counters=(*(barbarian.stored.state.usage_counters or ()), other),
    )
    assert "classes.fighter:second_wind" in _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _start(spent), _short_finish()
    )


def test_another_active_effect_refuses_the_benefits() -> None:
    sap = ActiveEffect(
        instance_id="sap-1",
        source=GrantSource(record_key="equipment.weapons.sap", component_key="sap"),
        concentration=False,
    )
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _start(_with_state(_barb(), active_effects=(sap,))),
        _short_finish(),
    )


# ---------------------------------------------------------------------------
# Timing, reload, replay and older state
# ---------------------------------------------------------------------------


def test_a_long_rest_starts_the_typed_16_hours_after_the_last_ended() -> None:
    rested = _with_state(
        _barb(), rest_anchors=RestAnchors(last_long_rest_marker="night-1")
    )
    assert "attest the game time" in _refused(
        RefusalKind.MISSING_STATE, rested, _step("start", rest="long")
    )
    _refused(
        RefusalKind.MISSING_STATE,
        rested,
        _step("start", "night-0", 16 * HOUR, rest="long"),
    )
    _refused(
        RefusalKind.INVALID_SELECTION,
        rested,
        _step("start", "night-1", 16 * HOUR - 1, rest="long"),
    )
    started, _ = _run(rested, _step("start", "night-1", 16 * HOUR, rest="long"))
    assert _anchors(started).episode is not None
    _refused(
        RefusalKind.INVALID_SELECTION,
        _barb(),
        _step("start", "night-1", 16 * HOUR, rest="long"),
    )


def test_the_episode_survives_reload_and_a_replay_credits_nothing() -> None:
    resting = _reloaded(_start(_barb(expended=3), "long"))
    interrupt = _step("interrupt", "rest-1.1", 70 * 60, **_exertion(), **DECLINE)
    record = _resolve(resting, interrupt)
    once = _reloaded(_applied(resting, record))
    # The same record applied again leaves the same sheet (absolute sets).
    assert _applied(once, record).stored.state == once.stored.state
    # The same step proposed again is refused: the rest is no longer running.
    assert "is interrupted" in _refused(RefusalKind.INVALID_SELECTION, once, interrupt)
    resumed, _ = _run(once, _step("resume", "rest-1.1"))
    resumed = _reloaded(resumed)
    _refused(RefusalKind.INVALID_SELECTION, resumed, _step("resume", "rest-1.1"))
    # After the resumption and a reload, the old interruption is still stale:
    # 3 spent -> 2, never -> 1.
    assert "not the segment" in _refused(
        RefusalKind.INVALID_SELECTION, resumed, interrupt
    )
    assert _rages(resumed).expended == 2


def test_older_anchors_load_and_every_step_names_what_it_may() -> None:
    legacy = RestAnchors.model_validate({"last_short_rest_marker": "nap-1"})
    assert (legacy.begun, legacy.episode) == (0, None)
    started = _start(_with_state(_barb(), rest_anchors=legacy))
    assert _episode(started).instance_id == "rest-1"
    assert _anchors(started).last_short_rest_marker == "nap-1"
    for bad in (
        _step("start"),
        _step("start", rest="short", hit_point_dice="decline"),
        _step("start", rest="short", **CALM),
        _step("finish", "rest-1.1", HOUR, rest="short", **DECLINE, **CALM),
        _step("finish", "rest-1.1", **DECLINE, **CALM),
        _step("resume", "rest-1.1", 60),
        _step("abandon"),
        _step("abandon", "rest-1.1", **CALM),
        _step("finish", "rest-1.1", HOUR, rage="enter", **DECLINE, **CALM),
        RollProposal(
            check_label="Rest",
            subsystem_tag="rest",
            visibility=RollVisibility.SHOWN,
            operation="rest",
        ),
    ):
        _refused(RefusalKind.INVALID_SELECTION, started, bad)


def test_a_rest_step_is_taken_outside_combat_and_any_turn() -> None:
    barbarian = _barb(expended=1)
    proposal = _step("start", rest="short")
    assert economy.costs(proposal, barbarian, {}, TurnCoordination()) == []
    turn = TurnCoordination(
        active=ActiveTurn(subject=_me(barbarian), instance=2), next_instance=3
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        economy.costs(proposal, barbarian, {}, turn)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_the_superseded_c18_types_no_rest_start() -> None:
    """Historical control, on the pinned C18 file: it types no start
    requirement (C19 added it), and a story still bound to it is refused at
    the release, so no rest starts and nothing is written."""
    for rest in (LONG, SHORT):
        found = c18_index().component(rest, "starting")
        assert found is not None
        assert not [f for f in found.facts if f.fact.FAMILY.value.startswith("rest_")]
    assert f"projection {C18_PROJECTION}" in _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        _barbarian(index=c18_index()),
        _step("start", rest="short"),
    )
