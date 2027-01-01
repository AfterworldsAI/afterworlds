"""#231 M2 everyday — seeing from light, obscurement and senses
(:mod:`afterworlds.pipeline.rpg.vision`). The selected release (C28) records
the ``light_level`` and ``perception_rule`` facts and Heavily Obscured's
qualified Blinded; removing them in memory still refuses by name. C28 binds
creature Senses as prose, so creature observers keep their C29 controls.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import GrantSource, SenseGrant
from afterworlds.pipeline.rpg import vision
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.recovery import typed_facts
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_pending import _entries, without_families
from tests.pipeline.rpg.c28_selected import fact_class
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character


def typed_index() -> AuthorityIndex:
    """The selected release (C28), which records the vision facts."""
    return selected_index()


def _hero(*senses: tuple[str, int], index: AuthorityIndex | None = None) -> Any:
    index = index or typed_index()
    state = legal_character(index, "classes.fighter", 1)
    grants = tuple(
        SenseGrant(sense_record_key=k, range_feet=r, source=GrantSource(record_key=k))
        for k, r in senses
    )
    return srd_character(state.model_copy(update={"senses": grants}), index=index)


def _blinded(hero: TurnCharacter) -> TurnCharacter:
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from tests.pipeline.rpg.test_m2_dodge import _with_condition

    return _with_condition(hero, ConditionKind.BLINDED)


def test_without_light_levels_it_refuses_by_name() -> None:
    untyped = without_families(selected_index(), "light_level")
    assert not vision.typed(untyped)
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.sees(_hero(index=untyped), light="bright", distance_ft=10)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_without_light_levels_an_attack_into_darkness_keeps_the_sight_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control for ``attacks``' sight guard: untyped vision never
    judges Darkness, it refuses before any die. (Certification refuses such
    a binding first; it is read as the selected one to reach the guard.)"""
    from afterworlds.pipeline.rpg import capability
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _proposal

    original = capability.governing_fingerprint
    monkeypatch.setattr(
        capability,
        "governing_fingerprint",
        lambda _index, operation: original(selected_index(), operation),
    )
    untyped = without_families(selected_index(), "light_level")
    wolf = dataclasses.replace(_creature(), index=untyped)
    hero = dataclasses.replace(_attacker(CLUB), index=untyped)
    from afterworlds.pipeline.rpg import attacks

    with pytest.raises(AdjudicationRefusal) as caught:
        attacks.prepare(
            _proposal(wolf, target_light="darkness", distance_ft=5),
            hero,
            {("creature", str(wolf.subject_id)): wolf},
            None,
        )
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "sight in darkness" in caught.value.detail


def _plain(value: Any) -> Any:
    return None if value is None else vision._v(value)  # noqa: SLF001


def test_the_selected_release_types_it_as_the_candidate() -> None:
    index = selected_index()
    assert vision.typed(index)
    keys = {*vision._LIGHTS, *vision._RULES}  # noqa: SLF001
    for e in _entries():
        family, where = e["fact"]["family"], (e["record_key"], e["component_key"])
        if where not in keys or family not in ("light_level", "perception_rule"):
            continue
        body = {k: v for k, v in e["fact"].items() if k != "family"}
        assert [
            f
            for f in typed_facts(index, *where, fact_class(family))
            if {k: _plain(getattr(f, k)) for k in body} == body
        ], (where, body)


def test_obscurement_is_judged_on_the_seen_space_only() -> None:
    """Heavily Obscured blinds only for seeing into it: the observer's own
    light is never an input, so one standing in Darkness sees a lit target."""
    hero = _hero()
    assert vision.sees(hero, light="bright", distance_ft=None) == vision.Seen(
        True, "sight"
    )
    assert not vision.sees(hero, light="darkness", distance_ft=30).sees
    dim = vision.sees(hero, light="dim", distance_ft=30)
    assert (dim.sees, dim.lightly_obscured) == (True, True)


def test_darkvision_sees_dim_as_bright_and_darkness_as_dim_in_gray() -> None:
    hero = _hero((vision.DARKVISION, 60))
    dim = vision.sees(hero, light="dim", distance_ft=30)
    assert (dim.by, dim.lightly_obscured, dim.gray) == (vision.DARKVISION, False, False)
    dark = vision.sees(hero, light="darkness", distance_ft=30)
    assert (dark.sees, dark.lightly_obscured, dark.gray) == (True, True, True)
    # Beyond its range Darkness stays Heavily Obscured.
    assert not vision.sees(hero, light="darkness", distance_ft=90).sees
    # Magical Darkness is not Darkvision's.
    assert not vision.sees(hero, light="magical_darkness", distance_ft=10).sees


def test_blindsight_in_range_lifts_darkvisions_obscurement_but_not_its_gray() -> None:
    """Blindsight sees within its range without physical sight, even in
    Darkness (``rules-glossary.md``:265): Darkness seen by Darkvision is
    Lightly Obscured (:662) only beyond it. Colors stay Darkvision's gray."""
    hero = _hero((vision.DARKVISION, 60), (vision.BLINDSIGHT, 10))
    at = vision.sees(hero, light="darkness", distance_ft=10)
    assert at == vision.Seen(True, vision.BLINDSIGHT, gray=True)
    beyond = vision.sees(hero, light="darkness", distance_ft=11)
    assert beyond == vision.Seen(
        True, vision.DARKVISION, lightly_obscured=True, gray=True
    )
    assert not vision.sees(
        hero, light="darkness", distance_ft=10, total_cover=True
    ).sees
    # Darkvision alone is unchanged.
    alone = vision.sees(
        _hero((vision.DARKVISION, 60)), light="darkness", distance_ft=10
    )
    assert alone == vision.Seen(
        True, vision.DARKVISION, lightly_obscured=True, gray=True
    )


def test_blindsight_in_range_lifts_dim_lights_obscurement() -> None:
    hero = _hero((vision.BLINDSIGHT, 10))
    assert vision.sees(hero, light="dim", distance_ft=10) == vision.Seen(
        True, vision.BLINDSIGHT
    )
    assert vision.sees(hero, light="dim", distance_ft=11) == vision.Seen(
        True, "sight", lightly_obscured=True
    )
    # Seen either way: an unstated distance is not asked for here.
    assert vision.sees(hero, light="dim", distance_ft=None).sees
    # Darkvision in range keeps its own answer (no obscurement either way).
    both = _hero((vision.DARKVISION, 60), (vision.BLINDSIGHT, 10))
    assert vision.sees(both, light="dim", distance_ft=5).by == vision.DARKVISION


def test_perception_takes_no_dim_light_disadvantage_within_blindsight() -> None:
    from afterworlds.models.rpg import PerceptionSight

    hero = _hero((vision.BLINDSIGHT, 10))

    def sources(subject: Any, distance: int | None, light: str = "dim") -> Any:
        sight = PerceptionSight(light=light, distance_ft=distance)  # type: ignore[arg-type]
        return vision.perception_sources(subject, sight)

    assert sources(hero, 10) == ()
    assert sources(hero, 11) == (vision.LIGHTLY_OBSCURED,)
    with pytest.raises(AdjudicationRefusal) as caught:
        sources(hero, None)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    both = _hero((vision.DARKVISION, 60), (vision.BLINDSIGHT, 10))
    assert sources(both, 10, "darkness") == ()
    assert sources(both, 11, "darkness") == (vision.LIGHTLY_OBSCURED,)
    # An observer without Blindsight: unchanged, and never asked a distance.
    assert sources(_hero(), None) == (vision.LIGHTLY_OBSCURED,)


@pytest.mark.parametrize(
    ("template", "blind", "dark"),
    [
        ("animals.giant_wolf_spider", 10, 60),
        ("monsters.black_dragons.young_black_dragon", 30, 120),
    ],
)
def test_printed_overlapping_blindsight_and_darkvision(
    template: str, blind: int, dark: int
) -> None:
    """C29's printed ranges: Blindsight decides Darkness up to its edge,
    Darkvision's gray dim sight beyond it, nothing past Darkvision."""
    from tests.pipeline.rpg.test_prose_holds import _mob

    seer = _mob(template)
    assert vision.creature_senses(seer) is not None
    assert dict(vision.creature_senses(seer) or ()) == {
        vision.BLINDSIGHT: blind,
        vision.DARKVISION: dark,
    }
    at = vision.sees(seer, light="darkness", distance_ft=blind)
    assert at == vision.Seen(True, vision.BLINDSIGHT, gray=True)
    out = vision.sees(seer, light="darkness", distance_ft=blind + 1)
    assert out == vision.Seen(True, vision.DARKVISION, lightly_obscured=True, gray=True)
    assert not vision.sees(seer, light="darkness", distance_ft=dark + 1).sees
    assert vision.sees(seer, light="dim", distance_ft=blind + 1).by == vision.DARKVISION


def test_a_sense_without_a_stated_distance_refuses_never_defaults_to_seen() -> None:
    hero = _hero((vision.DARKVISION, 60))
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.sees(hero, light="darkness", distance_ft=None)
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_invisible_is_seen_only_by_blindsight_or_truesight_in_range() -> None:
    assert not vision.sees(
        _hero((vision.DARKVISION, 60)), light="bright", distance_ft=5, invisible=True
    ).sees
    truesight = _hero((vision.TRUESIGHT, 30))
    assert vision.sees(
        truesight, light="magical_darkness", distance_ft=20, invisible=True
    ) == vision.Seen(True, vision.TRUESIGHT)
    assert not vision.sees(
        truesight, light="heavily_obscured", distance_ft=20, invisible=True
    ).sees
    blindsight = _hero((vision.BLINDSIGHT, 10))
    assert vision.sees(blindsight, light="bright", distance_ft=10, invisible=True).sees
    assert not vision.sees(
        blindsight, light="bright", distance_ft=10, invisible=True, total_cover=True
    ).sees


def test_blinded_sees_only_by_blindsight() -> None:
    assert not vision.sees(_blinded(_hero()), light="bright", distance_ft=5).sees
    seen = vision.sees(
        _blinded(_hero((vision.BLINDSIGHT, 10))), light="darkness", distance_ft=5
    )
    assert seen == vision.Seen(True, vision.BLINDSIGHT)


def test_a_creature_observer_sees_by_its_printed_senses() -> None:
    """C29 types the wolf's Darkvision 60: computed, the range needing the
    distance. Negative control: under prose senses (C27/C28) where a sense
    would decide it refuses for the statement, never guessed."""
    from tests.pipeline.rpg.test_m2_hide import _prose_wolf

    wolf = dataclasses.replace(_creature(), index=typed_index())
    assert vision.sees(wolf, light="bright", distance_ft=None).sees
    assert vision.sees(wolf, light="darkness", distance_ft=10).by == vision.DARKVISION
    assert not vision.sees(wolf, light="darkness", distance_ft=90).sees
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.sees(wolf, light="darkness", distance_ft=None)
    assert "distance" in caught.value.detail
    prose = _prose_wolf()
    dim = vision.sees(prose, light="dim", distance_ft=None)
    assert (dim.sees, dim.lightly_obscured) == (True, None)
    with pytest.raises(AdjudicationRefusal) as caught:
        vision.sees(prose, light="darkness", distance_ft=10)
    assert caught.value.kind is RefusalKind.MISSING_STATE
