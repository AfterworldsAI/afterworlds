"""CRD Issue 15d (#231) — a stored Rage is read only in the shape it is recorded.

A persisted Rage matching the source but without the end at the end of its
own turn never lapses (:func:`~afterworlds.pipeline.rpg.mastery.expiring`
skips it), so read as standing it would grant Strength Advantage forever.
:func:`rage.active` refuses such a Rage before any die or effect; the saves
the runtime itself writes, the preflight's preview and an unattested clock
still read.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    EffectEnd,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import mastery, rage, saves, scene
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_rage import (
    RAGE,
    _applied,
    _barbarian,
    _check,
    _coordination,
    _Deciding,
    _me,
    _rage,
    _rage_effect,
    _refused,
    _resolve,
    _standing,
    _with_state,
)


def _other() -> SubjectReference:
    return SubjectReference(kind="character", subject_id=uuid4())


def _turn_end(boundary: str, of: SubjectReference) -> EffectEnd:
    return EffectEnd(
        kind="special",  # type: ignore[arg-type]
        turn=TurnBoundEnd(
            boundary=boundary, of=of, created_in_turn=4  # type: ignore[arg-type]
        ),
    )


_CORRUPT = {
    "no-end": lambda me: {"ends": None},
    "no-turn-end": lambda me: {"ends": EffectEnd(kind="special")},  # type: ignore
    "start-of-turn": lambda me: {"ends": _turn_end("start", me)},
    "another-subjects-turn": lambda me: {"ends": _turn_end("end", _other())},
    "another-caster": lambda me: {"caster": _other()},
    "no-caster": lambda me: {"caster": None},
    "concentration": lambda me: {"concentration": True},
}


def _corrupt(case: str) -> TurnCharacter:
    """A Barbarian whose stored Rage differs from a recorded one by *case*."""
    barbarian = _barbarian()
    effect = _rage_effect(barbarian, created=4, elapsed=90).model_copy(
        update=_CORRUPT[case](_me(barbarian))
    )
    return _with_state(barbarian, active_effects=(effect,))


@pytest.fixture(params=sorted(_CORRUPT))
def corrupt(request: pytest.FixtureRequest) -> TurnCharacter:
    return _corrupt(request.param)


def test_the_reproduced_save_never_lapses_and_is_refused_not_read() -> None:
    barbarian = _corrupt("no-end")
    # Nothing at any of its own turn edges ends it, even turn 99.
    assert mastery.expiring(barbarian, "end", _me(barbarian), 99) == []
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.active(barbarian)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "'rage-1'" in caught.value.detail and "ends" in caught.value.detail
    assert "Correct or remove it" in caught.value.detail


def test_every_corrupt_shape_is_refused_with_its_field(
    corrupt: TurnCharacter,
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.active(corrupt)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "rage-1" in caught.value.detail


@pytest.mark.parametrize(
    "proposal",
    [
        pytest.param(_check("athletics", "strength"), id="strength-check"),
        pytest.param(_check("stealth", "strength"), id="primal-knowledge-check"),
        pytest.param(_rage("enter"), id="enter"),
        pytest.param(_rage("extend"), id="extend"),
    ],
)
def test_no_check_or_rage_operation_reads_a_corrupt_rage(
    corrupt: TurnCharacter, proposal: RollProposal
) -> None:
    _refused(RefusalKind.MISSING_STATE, corrupt, proposal, _coordination(corrupt, 6))


def test_no_attestation_or_save_reads_a_corrupt_rage(corrupt: TurnCharacter) -> None:
    _refused(RefusalKind.MISSING_STATE, corrupt, _rage(seconds=120), TurnCoordination())
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(corrupt, AbilityScore.STRENGTH, 13, "t")
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_the_scene_still_lists_a_corrupt_rage_for_the_gamemaster() -> None:
    rendered = scene._subject(_corrupt("no-end"), True)
    assert rendered["rage"] == [{"instance_id": "rage-1", "elapsed_seconds": 90}]


def test_entered_extended_and_attested_saves_read_and_lapse() -> None:
    barbarian = _barbarian()
    entered = _applied(
        barbarian, _resolve(barbarian, _rage(), _coordination(barbarian, 4))
    )
    extended = _applied(
        entered, _resolve(entered, _rage("extend"), _coordination(entered, 6))
    )
    attested = _applied(
        extended,
        _resolve(
            extended,
            _rage(seconds=120, instance=_standing(extended).instance_id),
            TurnCoordination(),
        ),
    )
    standing = _standing(attested)
    assert standing.elapsed_seconds == 120
    record = _resolve(
        attested, _check("athletics", "strength"), dice=_Deciding(None, 6, 14)
    )
    assert f"{RAGE}/strength_advantage" in record.modifiers_json
    me = _me(attested)
    assert mastery.expiring(attested, "end", me, 6) == []
    assert len(mastery.expiring(attested, "end", me, 8)) == 1


@pytest.mark.parametrize(
    ("created", "elapsed"),
    [
        pytest.param(None, 0, id="preflight-preview-no-turn"),
        pytest.param(4, None, id="no-attested-clock"),
    ],
)
def test_the_kept_none_forms_still_read_and_lapse(
    created: int | None, elapsed: int | None
) -> None:
    barbarian = _barbarian(raging=True, created=created, elapsed=elapsed)
    standing = rage.active(barbarian)
    assert isinstance(standing, ActiveEffect)
    assert len(mastery.expiring(barbarian, "end", _me(barbarian), 99)) == 1
    record = _resolve(
        barbarian, _check("athletics", "strength"), dice=_Deciding(None, 6, 14)
    )
    assert f"{RAGE}/strength_advantage" in record.modifiers_json
