"""CRD Issue 15d (#231) M1: four regressions reported open at #254, on the
selected release (C25, projection ``bca371d8-…``, then C26, ``e2a302e9-…``,
now C27, ``25e1654b-…``, each carrying these rules unchanged).

* #248: a save reads Rage's preservation only while a Rage stands, so an
  override on ``classes.barbarian.rage`` never blocks a character without one.
* #251: Heroic Inspiration regained mid-sequence (Human Resourceful on a
  Long Rest) can be spent by a later operation; one operation spends it once.
* #252: Heroic Rally heals up to the reduced Hit Point maximum.
* #253 (pure seam; the sheet path is in
  ``tests/services/dnd5e_state/test_order_role_retained_cantrip.py``): an
  Order role repair may keep a cantrip that only the replaced role cited.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    HeroicInspirationGainFact,
    RestKind,
)
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import RollPurpose
from afterworlds.pipeline.rpg import order_roles, rage, rerolls, saves
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import RollRequest
from afterworlds.pipeline.rpg.models import PlayerInputRequired
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state.turn import TurnCharacter, advanced
from tests.pipeline.rpg.test_champion_c24 import _begin, _champion, _con, _with
from tests.pipeline.rpg.test_order_cantrip_evidence import _access
from tests.pipeline.rpg.test_rage import _with_state, selected_index
from tests.pipeline.rpg.test_rage_combat import _raging
from tests.pipeline.rpg.test_rerolls import Scripted
from tests.pipeline.rpg.test_rest import (
    HUMAN,
    _barb,
    _long_finish,
    _run,
    _short_finish,
    _species,
    _start,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

#: The selected release: C31 now (#231 M2, schema 43), which carries these C25
#: rules unchanged.
SELECTED_PROJECTION = UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120")
SEQUENCE = UUID("5f2d1c3b-8a4e-4b6f-9c0d-2e1f3a4b5c6d")


def test_the_selected_release_is_c31() -> None:
    assert selected_index().binding.mechanical_projection_uuid == SELECTED_PROJECTION


# ---------------------------------------------------------------------------
# #248: Rage preservation only while a Rage stands
# ---------------------------------------------------------------------------


def _marked_rage() -> Any:
    return dataclasses.replace(selected_index(), overridden=frozenset({rage.RAGE}))


@pytest.mark.parametrize(
    "imposes",
    [frozenset(), frozenset({ConditionKind.PARALYZED})],
    ids=["no-condition", "paralyzed"],
)
def test_a_rage_override_never_blocks_a_wizards_save(imposes: Any) -> None:
    index = _marked_rage()
    wizard = srd_character(
        legal_character(selected_index(), "classes.wizard", 1), index=index
    )
    prepared = saves.prepare(wizard, AbilityScore.DEXTERITY, 13, "t", imposes)
    assert prepared.subject_kind == "character"
    assert not any(rage.RAGE in k for k in prepared.authorities)


def test_a_rage_override_still_refuses_the_raging_barbarians_save() -> None:
    """Control: the standing Rage's holder still depends on its authority."""
    barbarian = _raging(index=_marked_rage())
    with pytest.raises(AdjudicationRefusal) as caught:
        saves.prepare(barbarian, AbilityScore.DEXTERITY, 13, "t")
    # Under the override Rage's terms are unreadable, so its contributor hold
    # names it (before and after #248).
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert rage.RAGE in caught.value.detail


# ---------------------------------------------------------------------------
# #251: Heroic Inspiration regained by a later operation's Long Rest
# ---------------------------------------------------------------------------


def _resourceful_on_c25() -> None:
    """The recorded C25 types Resourceful as one Long Rest gain."""
    component = selected_index().component(HUMAN, "resourceful")
    assert component is not None
    gains = [f.fact for f in component.facts]
    assert gains == [HeroicInspirationGainFact(on_finishing=RestKind.LONG_REST)]


def _human() -> TurnCharacter:
    return _with_state(_species(_barb(), HUMAN), heroic_inspiration=True)


def _save(who: TurnCharacter) -> RollRequest:
    return RollRequest(
        purpose=RollPurpose.SAVING_THROW,
        roller=("character", str(who.subject_id)),
        label="Dexterity saving throw",
    )


def _sequence(human: TurnCharacter, dice: SequenceDice, rest: str) -> dict[str, Any]:
    """Op 0 rolls (Heroic Inspiration may reroll it), op 1 finishes a rest of
    kind *rest*, op 2 rolls again, each bound to the state it resolves
    against, as ``service`` binds them."""
    out: dict[str, Any] = {}
    rerolls.bind(dice, human, {})
    with dice.operation(0, False):
        out[0] = dice.roll_described("1d20", _save(human))
    spent0 = rerolls.spent(dice, 0)
    now, _ = advanced(human, {}, spent0)
    rested, _ = _run(
        _start(now, rest), _long_finish() if rest == "long" else _short_finish()
    )
    out["rested"] = rested.stored.state.heroic_inspiration
    rerolls.bind(dice, rested, {})
    with dice.operation(2, False):
        out[2] = dice.roll_described("1d20", _save(rested))
    out["spent"] = (len(spent0), len(rerolls.spent(dice, 2)))
    return out


def _drive(
    human: TurnCharacter, faces: tuple[int, ...], answers: list[str], rest: str
) -> tuple[dict[str, Any], list[list[str]]]:
    """Run the sequence, pausing at each question and resuming with the
    ledger the earlier runs accepted, as the sequence service does."""
    backend = Scripted(*faces)
    rolls: dict[int, list[Any]] = {}
    decisions: dict[int, list[Any]] = {}
    accept: Any = None
    asked: list[list[str]] = []
    while True:
        dice = SequenceDice(
            backend=backend,
            sequence_id=SEQUENCE,
            actor=("character", str(human.subject_id)),
            player_rolls=False,
            rolls={k: list(v) for k, v in rolls.items()},
            decisions={k: list(v) for k, v in decisions.items()},
            accept=accept,
        )
        try:
            return _sequence(human, dice, rest), asked
        except PlayerInputRequired as pause:
            for step in dice.new_steps:
                if step.roll is not None:
                    rolls.setdefault(step.operation, []).append(step.roll)
                else:
                    assert step.decision is not None
                    decisions.setdefault(step.operation, []).append(step.decision)
            snapshot, op, index = pause.decision
            asked.append([o.option_id for o in snapshot.options])
            accept = AcceptedDecision(snapshot, answers.pop(0), op, index)


def test_a_long_rest_lets_a_later_operation_spend_heroic_inspiration_again() -> None:
    _resourceful_on_c25()
    out, asked = _drive(_human(), (3, 12, 2, 17), ["heroic_inspiration:0"] * 2, "long")
    assert out["rested"] is True
    # Both rolls were offered the reroll, each across a pause and resume.
    assert asked == [["heroic_inspiration:0", "keep"]] * 2
    assert (out[0].chosen, out[2].chosen) == (12, 17)
    assert out["spent"] == (1, 1)  # one expenditure per operation


def test_a_short_rest_gives_no_heroic_inspiration_back() -> None:
    """Control: Resourceful is a Long Rest gain; the spent one stays spent."""
    out, asked = _drive(_human(), (3, 12, 2), ["heroic_inspiration:0"], "short")
    assert out["rested"] is False
    assert asked == [["heroic_inspiration:0", "keep"]]
    assert (out[0].chosen, out[2].chosen) == (12, 2)
    assert out["spent"] == (1, 0)


def test_one_operation_still_spends_heroic_inspiration_once() -> None:
    """Control: rebinding within an operation (a turn start's gain) does not
    reopen what that operation already spent."""
    human = _with_state(
        _human(), heroic_inspiration_hidden_reroll=rerolls.HIDDEN_NATURAL_1
    )
    dice = SequenceDice(
        backend=Scripted(1, 1, 1),
        sequence_id=SEQUENCE,
        actor=("character", str(human.subject_id)),
        player_rolls=False,
    )
    rerolls.bind(dice, human, {})
    with dice.operation(0, True):
        first = dice.roll_described("1d20", _save(human))
        rerolls.bind(dice, human, {})
        second = dice.roll_described("1d20", _save(human))
    assert (first.chosen, second.chosen) == (1, 1)
    assert len(rerolls.spent(dice, 0)) == 1


# ---------------------------------------------------------------------------
# #252: Heroic Rally stops at the reduced maximum
# ---------------------------------------------------------------------------


def _reduced(reduction: int | None) -> TurnCharacter:
    champion = _champion(18, hp=3, maximum=100, inspired=True)
    hp = champion.stored.state.hit_points
    assert hp is not None
    return _with(
        champion, hit_points=hp.model_copy(update={"maximum_reduction": reduction})
    )


def test_heroic_rally_stops_at_the_reduced_maximum() -> None:
    champion = _reduced(94)
    assert 3 + 5 + _con(champion) > 6  # the unreduced cap would overshoot
    provenance, effects = _begin(champion, MagicMock())
    assert ("current_hp", "6") in effects
    assert provenance["heroic_rally"]["after"] == 6


def test_heroic_rally_without_a_reduction_heals_in_full() -> None:
    """Control: no recorded reduction, the full regain."""
    champion = _reduced(None)
    provenance, effects = _begin(champion, MagicMock())
    after = 3 + 5 + _con(champion)
    assert ("current_hp", str(after)) in effects
    assert provenance["heroic_rally"]["after"] == after


# ---------------------------------------------------------------------------
# #253: an Order role repair may keep the replaced role's cantrip
# ---------------------------------------------------------------------------

CLERIC_ORDER = "classes.cleric.divine_order"
DRUID_ORDER = "classes.druid.primal_order"
GUIDANCE = "spells.guidance"


def _caster(cls: str, *access: Any) -> Dnd5eCharacterState:
    from tests.services.dnd5e_state.test_origin_setup import listed

    state = listed(legal_character(selected_index(), cls, 1))
    return state.model_copy(
        update={"spell_access": (*(state.spell_access or ()), *access)}
    )


def _offers(state: Dnd5eCharacterState, feature: str) -> set[str]:
    return {
        o.key
        for c in order_roles.choices(selected_index(), state)
        if c.source == feature
        for o in c.options
    }


def _protector_and(cls: str, feature: str, role: str, *access: Any) -> Any:
    """Both roles recorded: the alternative's training and *access*."""
    alternative = "protector" if role == "thaumaturge" else "warden"
    trained, _ = order_roles.chosen(
        selected_index(),
        _caster(cls),
        (f"{order_roles.ROLE_PREFIX}{feature}:{alternative}",),
    )
    return trained.model_copy(
        update={"spell_access": (*(trained.spell_access or ()), *access)}
    )


@pytest.mark.parametrize(
    ("cls", "feature", "role"),
    [
        ("classes.cleric", CLERIC_ORDER, "thaumaturge"),
        ("classes.druid", DRUID_ORDER, "magician"),
    ],
    ids=["thaumaturge", "magician"],
)
def test_both_roles_recorded_may_keep_the_role_cantrip(
    cls: str, feature: str, role: str
) -> None:
    index = selected_index()
    state = _protector_and(cls, feature, role, _access(role, GUIDANCE))
    assert order_roles.failures(index, state)  # both roles: named
    keep = f"{order_roles.ROLE_PREFIX}{feature}:{role}:{GUIDANCE}"
    assert keep in _offers(state, feature)
    after, _ = order_roles.chosen(index, state, (keep,))
    assert [a.spell_record_key for a in after.spell_access or ()].count(GUIDANCE) == 1
    assert order_roles.failures(index, after) == ()


def test_two_cantrips_on_one_role_may_keep_either() -> None:
    from tests.services.dnd5e_state.test_origin_setup import class_cantrip

    index = selected_index()
    other = next(
        s
        for s in order_roles._list_cantrips(index, "classes.cleric")
        if s not in {GUIDANCE, class_cantrip("classes.cleric")}
    )
    state = _caster(
        "classes.cleric",
        _access("thaumaturge", GUIDANCE),
        _access("thaumaturge", other),
    )
    assert order_roles.failures(index, state)
    offered = _offers(state, CLERIC_ORDER)
    for spell in (GUIDANCE, other):
        key = f"{order_roles.ROLE_PREFIX}{CLERIC_ORDER}:thaumaturge:{spell}"
        assert key in offered
        after, _ = order_roles.chosen(index, state, (key,))
        assert order_roles.failures(index, after) == ()


def test_a_cantrip_known_from_a_surviving_source_is_still_excluded() -> None:
    """Control: the class's own cantrip survives the role replacement, so the
    role may not take it a second time."""
    from tests.services.dnd5e_state.test_origin_setup import class_cantrip

    own = class_cantrip("classes.cleric")
    state = _protector_and(
        "classes.cleric", CLERIC_ORDER, "thaumaturge", _access("thaumaturge", GUIDANCE)
    )
    assert own in {a.spell_record_key for a in state.spell_access or ()}
    offered = _offers(state, CLERIC_ORDER)
    assert f"{order_roles.ROLE_PREFIX}{CLERIC_ORDER}:thaumaturge:{own}" not in offered


def test_guidance_also_cited_to_the_class_stays_excluded() -> None:
    """Control: Guidance cited both to the replaced role and to the class
    survives through the class entry, so the role may not keep it."""
    from afterworlds.models.dnd5e_state import GrantSource, SpellAccess

    by_class = SpellAccess(
        pool_id="classes.cleric",
        spell_record_key=GUIDANCE,
        mode="cantrip_known",
        source=GrantSource(record_key="classes.cleric"),
    )
    state = _protector_and(
        "classes.cleric",
        CLERIC_ORDER,
        "thaumaturge",
        _access("thaumaturge", GUIDANCE),
        by_class,
    )
    offered = _offers(state, CLERIC_ORDER)
    assert offered  # the role is still offered, with other cantrips
    assert (
        f"{order_roles.ROLE_PREFIX}{CLERIC_ORDER}:thaumaturge:{GUIDANCE}" not in offered
    )
