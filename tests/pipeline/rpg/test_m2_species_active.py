"""#231 M2 (hero lane): active species traits executed on the C28 candidate
(test-only facts, ``c28_species``) through the adapter, economy and rest.

Every fact read is the candidate's own (nothing injected): the activation
costs are its ``action_economy`` rows. With one stripped, and on the selected
release (C27), each trait refuses by name before any effect.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ActionCost,
    ActionEconomyFact,
    ConditionKind,
    CreatureSize,
    RestKind,
)
from afterworlds.models.dnd5e_state import SubjectReference, TurnUse
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    BreathWeaponSelection,
    LifecycleAttestation,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.rpg import attacks, economy, species_traits
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.c28_pending import CANDIDATE
from tests.pipeline.rpg.c28_species import (
    ACTIVE,
    ANCESTRY,
    STONECUNNING,
    c27_species,
    facts,
    family,
    species_index,
    without_at,
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_martial import Script, _turn, _wolf
from tests.pipeline.rpg.test_rage import selected_index

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

FLIGHT, LARGE = species_traits.DRACONIC_FLIGHT, species_traits.LARGE_FORM


def _index(cost: bool = True) -> Any:
    """The selected release, which records the species facts (C28); without
    *cost*, Flight and Large Form lose their ``action_economy`` row in memory
    (a negative control)."""
    index = species_index(selected_index(), *ACTIVE, ANCESTRY, STONECUNNING)
    if cost:
        return index
    return without_at(
        index, (FLIGHT, LARGE), lambda f: isinstance(f, ActionEconomyFact)
    )


def _c27() -> Any:
    """A binding that types none of the species facts (as C27 did)."""
    return c27_species(selected_index())


@pytest.fixture(scope="module")
def typed() -> Any:
    return _index()


def _hero(index: Any, species: str, level: int = 5, **spec: Any) -> TurnCharacter:
    made = _character(
        {"cls": "classes.fighter", "level": level, "species": species, **spec}
    )
    return dataclasses.replace(made, index=index)


def _trait(name: str, step: str = "start", **fields: Any) -> RollProposal:
    return RollProposal(
        check_label=name,
        subsystem_tag="feature",
        visibility=RollVisibility.SHOWN,
        operation="species_trait",
        species_trait=name,  # type: ignore[arg-type]
        species_trait_step=step,  # type: ignore[arg-type]
        **fields,
    )


def _resolve(
    actor: TurnCharacter, proposal: RollProposal, dice: Any = None, **kw: Any
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        actor,
        None,
        dice if dice is not None else Script([]),
        gm_cheating=False,
        subjects=kw.get("subjects", {}),
        coordination=kw.get("document", _turn(actor)),
    )


def _me(actor: TurnCharacter) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=actor.subject_id)


def _costs(
    actor: TurnCharacter, proposal: RollProposal, subjects: Any = None
) -> list[str]:
    """The turn uses the service records for *proposal* (``economy.costs``)."""
    return [u.key for u in economy.costs(proposal, actor, subjects or {}, _turn(actor))]


def _after(actor: TurnCharacter, record: Any) -> TurnCharacter:
    return with_effects(actor, list(record.sheet_effects))  # type: ignore[return-value]


def _refused(call: Any, kind: RefusalKind, match: str) -> None:
    with pytest.raises(AdjudicationRefusal, match=match) as caught:
        call()
    assert caught.value.kind is kind


# ---------------------------------------------------------------------------
# C27 guards and the missing cost
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["draconic_flight", "large_form", "adrenaline_rush"])
def test_an_untyped_release_refuses_each_trait_by_name(name: str) -> None:
    species = {"draconic_flight": "dragonborn", "large_form": "goliath"}.get(
        name, "orc"
    )
    hero = _hero(_c27(), species)
    extra = {"space_for_size": True} if name == "large_form" else {}
    _refused(
        lambda: _resolve(hero, _trait(name, **extra)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        "types no activation and limited uses",
    )


def test_the_activation_cost_read_is_the_candidates_own(typed: Any) -> None:
    """The selected release records one cost per trait, equal to the
    reviewed candidate's payload."""
    for trait in (FLIGHT, LARGE):
        act = species_traits.activation(typed, trait)
        assert act is not None and act.cost is ActionCost.BONUS_ACTION
        recorded = [
            f.fact
            for c in typed.records[trait[0]].components
            if c.semantic_key == trait[1]
            for f in c.facts
            if isinstance(f.fact, ActionEconomyFact)
        ]
        candidate = [f for f in facts(trait)[trait] if isinstance(f, ActionEconomyFact)]
        assert len(recorded) == 1 and recorded == candidate, recorded


def test_without_a_typed_cost_flight_refuses_by_name() -> None:
    hero = _hero(_index(cost=False), "dragonborn")
    _refused(
        lambda: _resolve(hero, _trait("draconic_flight")),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        "types no activation cost",
    )


# ---------------------------------------------------------------------------
# Draconic Flight
# ---------------------------------------------------------------------------


def test_flight_starts_spends_its_use_and_bonus_action(typed: Any) -> None:
    hero = _hero(typed, "dragonborn")
    record = _resolve(hero, _trait("draconic_flight"))
    assert _costs(hero, _trait("draconic_flight")) == [economy.BONUS_ACTION]
    assert _costs(hero, _trait("draconic_flight", "end")) == []
    flying = _after(hero, record)
    assert species_traits.flying(flying)
    (counter,) = [
        c
        for c in flying.stored.state.usage_counters or ()
        if c.counter_id.endswith("draconic_flight")
    ]
    assert (counter.maximum, counter.expended) == (1, 1)
    _refused(
        lambda: _resolve(flying, _trait("draconic_flight")),
        RefusalKind.INVALID_SELECTION,
        "stands",
    )
    landed = _after(flying, _resolve(flying, _trait("draconic_flight", "end")))
    assert not species_traits.flying(landed)
    _refused(
        lambda: _resolve(landed, _trait("draconic_flight")),
        RefusalKind.INVALID_SELECTION,
        "no use of Draconic Flight is left",
    )
    # A Long Rest restores it; a Short Rest does not.
    restored = species_traits.rest_reset(typed, counter, RestKind.LONG_REST)
    kept = species_traits.rest_reset(typed, counter, RestKind.SHORT_REST)
    assert (
        restored is not None and restored[0] is not None and restored[0].expended == 0
    )
    assert kept is not None and kept[0] is None


def test_with_its_cost_typed_the_level_5_gain_is_not_held(typed: Any) -> None:
    assert species_traits.held(typed, FLIGHT) is None
    assert species_traits.held(typed, LARGE) is None
    assert species_traits.held(_index(cost=False), FLIGHT) is not None


def test_flight_is_from_level_5(typed: Any) -> None:
    _refused(
        lambda: _resolve(_hero(typed, "dragonborn", 4), _trait("draconic_flight")),
        RefusalKind.INVALID_SELECTION,
        "from character level 5",
    )


def test_flight_time_is_attested_and_ends_at_ten_minutes(typed: Any) -> None:
    hero = _hero(typed, "dragonborn")
    flying = _after(hero, _resolve(hero, _trait("draconic_flight")))
    effect = species_traits.standing(flying, FLIGHT)
    assert effect is not None

    def elapsed(who: TurnCharacter, seconds: int) -> TurnCharacter:
        attested = LifecycleAttestation(
            instance_id=effect.instance_id, elapsed_seconds=seconds
        )
        return _after(
            who,
            _resolve(who, _trait("draconic_flight", "elapsed", attestation=attested)),
        )

    later = elapsed(flying, 120)
    assert species_traits.flying(later)
    assert species_traits.standing(later, FLIGHT).elapsed_seconds == 120  # type: ignore[union-attr]
    assert not species_traits.flying(elapsed(later, 600))


def test_incapacitated_ends_flight_and_a_path_that_would_refuses(typed: Any) -> None:
    hero = _hero(typed, "dragonborn")
    flying = _after(hero, _resolve(hero, _trait("draconic_flight")))
    assert not species_traits.kept_through(
        flying, frozenset({ConditionKind.UNCONSCIOUS})
    )
    assert species_traits.kept_through(flying, frozenset({ConditionKind.PRONE}))


# ---------------------------------------------------------------------------
# Large Form
# ---------------------------------------------------------------------------


def test_large_form_needs_space_then_grows_speeds_and_strengthens(typed: Any) -> None:
    hero = _hero(typed, "goliath")
    _refused(
        lambda: _resolve(hero, _trait("large_form", space_for_size=False)),
        RefusalKind.INVALID_SELECTION,
        "big enough space",
    )
    large = _after(hero, _resolve(hero, _trait("large_form", space_for_size=True)))
    assert species_traits.size(large) is CreatureSize.LARGE
    assert attacks._size(large) is CreatureSize.LARGE
    assert species_traits.speed_bonus_ft(large) == 10
    assert species_traits.check_advantage(large, "strength") is not None
    assert species_traits.check_advantage(large, "dexterity") is None
    assert species_traits.size(hero) is None


def _check(ability: str, skill: str | None) -> RollProposal:
    return RollProposal(
        check_label="check",
        subsystem_tag="check",
        visibility=RollVisibility.SHOWN,
        operation="difficulty_check",
        ability=ability,
        skill=skill,
        difficulty="easy",
    )


def test_large_form_on_a_real_check_and_move_then_its_end_and_reset(
    typed: Any,
) -> None:
    """character-origins.md:275: Advantage on Strength checks and Speed +10
    for 10 minutes or until ended (no action); one use per Long Rest."""
    from afterworlds.pipeline.rpg.spatial_turn import price_character

    # Level 5 records its subclass (the SRD's Champion). Its Remarkable
    # Athlete covers Athletics, so the Strength check here is a plain one.
    from tests.pipeline.rpg.test_m2_giant_ancestry import ancestry

    made = _hero(typed, "goliath", sub="classes.fighter.champion")
    goliath = ancestry(made.stored.state, "stone_giant")
    hero = dataclasses.replace(
        made, stored=dataclasses.replace(made.stored, state=goliath)
    )
    before = price_character(hero)
    large = _after(hero, _resolve(hero, _trait("large_form", space_for_size=True)))
    after = price_character(large)
    assert before is not None and after is not None
    assert (after[0].size, after[0].walk_ft, after[0].held) == (
        "large",
        before[0].walk_ft + 10,
        before[0].held,
    )
    # A real Strength check: two d20s, the higher kept (3 then 18).
    dice = Script([3, 18])
    record = _resolve(large, _check("strength", None), dice)
    assert "kh" in dice.calls[0] and record.outcome == "success"
    plain = Script([18])  # no Advantage on another ability's check
    _resolve(large, _check("dexterity", "acrobatics"), plain)
    assert "kh" not in plain.calls[0]
    # Ended at will, at no cost: size and Speed return.
    assert _costs(large, _trait("large_form", "end")) == []
    ended = _after(large, _resolve(large, _trait("large_form", "end")))
    assert species_traits.size(ended) is None
    assert price_character(ended)[0].walk_ft == before[0].walk_ft  # type: ignore[index]
    # Its 10 minutes elapsed end it too.
    effect = species_traits.standing(large, LARGE)
    assert effect is not None
    timed = LifecycleAttestation(instance_id=effect.instance_id, elapsed_seconds=600)
    over = _resolve(large, _trait("large_form", "elapsed", attestation=timed))
    assert species_traits.size(_after(large, over)) is None
    # Once per Long Rest: spent until one, not restored by a Short Rest.
    _refused(
        lambda: _resolve(ended, _trait("large_form", space_for_size=True)),
        RefusalKind.INVALID_SELECTION,
        "no use of Large Form is left",
    )
    (counter,) = [
        c
        for c in ended.stored.state.usage_counters or ()
        if c.counter_id.endswith("large_form")
    ]
    long = species_traits.rest_reset(typed, counter, RestKind.LONG_REST)
    short = species_traits.rest_reset(typed, counter, RestKind.SHORT_REST)
    assert long is not None and long[0] is not None and long[0].expended == 0
    assert short is not None and short[0] is None


# ---------------------------------------------------------------------------
# Adrenaline Rush
# ---------------------------------------------------------------------------


def test_adrenaline_rush_takes_the_dash_with_pb_temporary_hit_points(
    typed: Any,
) -> None:
    orc = _hero(typed, "orc", 1)
    record = _resolve(orc, _trait("adrenaline_rush"))
    rush = _trait("adrenaline_rush")
    assert _costs(orc, rush) == [economy.BONUS_ACTION, economy.DASHED]
    # A Dash already taken this turn: the Rush's own Dash refuses by name.
    dashed = _turn(orc, (TurnUse(instance=1, subject=_me(orc), key=economy.DASHED),))
    with pytest.raises(AdjudicationRefusal, match="already took the Dash"):
        economy.costs(rush, orc, {}, dashed)
    rushed = _after(orc, record)
    hp = rushed.stored.state.hit_points
    assert hp is not None and hp.temporary == 2
    # Proficiency Bonus uses: two at level 1, then none left.
    second = _after(rushed, _resolve(rushed, _trait("adrenaline_rush")))
    _refused(
        lambda: _resolve(second, _trait("adrenaline_rush")),
        RefusalKind.INVALID_SELECTION,
        r"no use of Adrenaline Rush is left \(2 of 2",
    )
    (counter,) = [
        c
        for c in second.stored.state.usage_counters or ()
        if c.counter_id.endswith("adrenaline_rush")
    ]
    after = species_traits.rest_reset(typed, counter, RestKind.SHORT_REST)
    assert after is not None and after[0] is not None and after[0].expended == 0


def test_adrenaline_rush_has_no_end_or_time(typed: Any) -> None:
    _refused(
        lambda: _resolve(_hero(typed, "orc", 1), _trait("adrenaline_rush", "end")),
        RefusalKind.INVALID_SELECTION,
        "taken, not standing",
    )


# ---------------------------------------------------------------------------
# Breath Weapon
# ---------------------------------------------------------------------------


def _breath(target: Any, shape: str = "cone") -> RollProposal:
    return RollProposal(
        check_label="Breath Weapon",
        subsystem_tag="feature",
        visibility=RollVisibility.SHOWN,
        operation="breath_weapon",
        breath_weapon=BreathWeaponSelection(
            shape=shape,  # type: ignore[arg-type]
            targets=(SubjectRef(kind="creature", subject_id=target.subject_id),),
        ),
    )


@pytest.mark.parametrize(("save", "taken"), [(2, 10), (19, 5)])
def test_breath_weapon_deals_its_ancestry_damage_halved_on_a_save(
    typed: Any, save: int, taken: int
) -> None:
    hero = _hero(typed, "dragonborn", choose=["draconic_ancestor", "red"])
    wolf = _wolf()
    dice = Script([6, 4, save])  # 2d10 at level 5, then the wolf's save
    record = _resolve(
        hero, _breath(wolf), dice, subjects={attacks.subject_key(wolf): wolf}
    )
    assert dice.calls[0] == "2d10"
    assert any(
        k.startswith("glossary.attack/attack_roll#1")
        for k in _costs(hero, _breath(wolf), {attacks.subject_key(wolf): wolf})
    )
    mine = [e for e in record.sheet_effects if e.subject_id == wolf.subject_id]
    assert [e.target for e in record.sheet_effects if e not in mine] == [
        "usage_counter"
    ]
    hit = with_effects(wolf, mine)
    assert hit.stored.state.hit_points.current == 60 - taken  # type: ignore[union-attr]
    assert '"damage_type": "fire"' in record.modifiers_json


def _vrock() -> Any:
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _creature

    return _creature({"creature": "monsters.vrock.vrock", "hp": 60})


def test_breath_weapon_is_magical_to_magic_resistance(typed: Any) -> None:
    """C28 labels Breath Weapon's exhalation a magical effect (Codex 14:42),
    so the Vrock's Magic Resistance gives its save Advantage."""
    hero = _hero(typed, "dragonborn", choose=["draconic_ancestor", "black"])
    vrock = _vrock()
    dice = Script([6, 4, 2, 19])  # 2d10 acid, then the Vrock's two d20s
    _resolve(hero, _breath(vrock), dice, subjects={attacks.subject_key(vrock): vrock})
    assert "kh" in dice.calls[1], dice.calls


def test_untyped_magic_the_magic_resistant_save_refuses() -> None:
    """The control: without the C28 label whether it is magical is unknown,
    and the Vrock's save refuses before any die, as on C27."""
    breath = species_traits.BREATH_WEAPON
    hero = _hero(
        without_at(_index(), (breath,), lambda f: family(f) == "magical_effect"),
        "dragonborn",
        choose=["draconic_ancestor", "black"],
    )
    vrock = _vrock()
    dice = Script([])
    with pytest.raises(AdjudicationRefusal, match="Magic Resistance"):
        _resolve(
            hero, _breath(vrock), dice, subjects={attacks.subject_key(vrock): vrock}
        )
    assert dice.calls == []


def test_breath_weapon_needs_a_recorded_ancestry_and_c28(typed: Any) -> None:
    wolf = _wolf()
    subjects = {attacks.subject_key(wolf): wolf}
    _refused(
        lambda: _resolve(_hero(typed, "dragonborn"), _breath(wolf), subjects=subjects),
        RefusalKind.MISSING_STATE,
        "Draconic Ancestry",
    )
    _refused(
        lambda: _resolve(
            _hero(_c27(), "dragonborn", choose=["draconic_ancestor", "red"]),
            _breath(wolf),
            subjects=subjects,
        ),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        "types no area save",
    )
