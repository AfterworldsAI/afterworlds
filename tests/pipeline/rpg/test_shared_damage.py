"""Bound and Confer Fire Resistance: another creature's trait on a damaged
creature (CRD Issue 15d, #231 M1 AC1, ``prose_holds.check_shared_damage``).

* Bound (``monsters-A-Z.md``:15129): half of any damage the amulet's wearer
  takes is transferred to a guardian within 60 feet of it.
* Confer Fire Resistance (:12322): a nightmare can grant its rider
  Resistance to Fire damage.

Neither is executed under C24, and no state records a wearer, a rider or a
grant: the GameMaster names a covering holder in ``auras_in_range``. Named,
the damage refuses before any die; unstated, it is asked; an empty list, the
damage to the guardian itself, and non-Fire damage beside a nightmare run.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import hit_reactions, prose_holds, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_masteries import GREATCLUB
from tests.pipeline.rpg.test_masteries import _fighter as _pusher
from tests.pipeline.rpg.test_prose_holds import (
    _caught,
    _dead,
    _low_dice,
    _mob,
    _roster,
    _stating,
    _turn_edge,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_turn_sequencing import actor_turn
from tests.pipeline.rpg.test_weapon_attacks import _proposal

GUARDIAN = "monsters.shield_guardian.shield_guardian"
NIGHTMARE = "monsters.nightmare.nightmare"
#: Words that would disclose the holder, its trait or its effect to the
#: player (a refusal's detail reaches the Turn's error summary).
_DISCLOSING = (
    "guardian",
    "nightmare",
    "bound",
    "confer",
    "amulet",
    "wearer",
    "rider",
    "half",
    "resistance",
    "fire",
    "60",
)


def _fighter() -> TurnCharacter:
    """A Fighter 1 holding a Greatclub (no subclass question at level 1)."""
    return _pusher("greatclub", items=(GREATCLUB,))


def _swing(target: Any) -> RollProposal:
    return _proposal(target, GREATCLUB)


def _on_its_turn(sheet: TurnCharacter, proposals: list[RollProposal]) -> list[Any]:
    """A creature's operation follows the sheet's turn ending and its own
    beginning, as a Turn a creature acts on does."""
    first = proposals[0]
    selection = first.creature_attack or first.creature_save_effect
    if selection is None:
        return proposals
    by = (
        first.creature_attack.attacker
        if first.creature_attack is not None
        else selection.source  # type: ignore[union-attr]
    )
    edges = [_turn_edge("end_turn", sheet), _turn_edge("begin_turn", sheet)]
    begin = edges[1].model_copy(update={"subject": by})
    return [edges[0], begin, *proposals]


def _guardian(**kw: Any) -> TurnCreature:
    return _mob(GUARDIAN, hp=142, **kw)


def _nightmare(**kw: Any) -> TurnCreature:
    return _mob(NIGHTMARE, hp=68, **kw)


def _play(
    sheet: TurnCharacter,
    proposals: list[RollProposal],
    *named: Any,
    stored: tuple[Any, ...] = (),
    document: Any = None,
    loader: Any = None,
) -> MagicMock:
    """A delivered Turn through the adjudication service. *named*: subjects
    the Turn's proposals name; *stored*: other creatures of the story, which
    only the story's template reader finds."""
    by_id = {str(s.subject_id): s for s in (sheet, *named, *stored)}
    if document is None:
        proposals = _on_its_turn(sheet, proposals)

    def templates(_story: Any, keys: frozenset[str]) -> list[Any]:
        return [
            s
            for s in stored
            if isinstance(s, TurnCreature)
            and s.stored.state.template_record_key in keys
        ]

    from afterworlds.services.dnd5e_state.coordination import StoredCoordination

    dice = _low_dice()
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=(
            actor_turn(sheet)
            if document is None
            else lambda _story: StoredCoordination(_STORY_ID, 1, document)
        ),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=loader or templates,
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def _undisclosed(refusal: AdjudicationRefusal, *holders: Any) -> None:
    for holder in holders:
        assert str(holder.subject_id) not in refusal.detail, refusal.detail
    lowered = refusal.detail.lower()
    for word in _DISCLOSING:
        assert word not in lowered, refusal.detail


def _wolf_bites(target: Any, *named: Any, stated: bool) -> tuple[Any, RollProposal]:
    wolf = _mob("animals.wolf", hp=40)
    bite = _bite(wolf, target)
    return wolf, (_stating(bite, *named) if stated else bite)


def test_the_held_templates_exist_in_the_bound_index() -> None:
    records = selected_index().records
    assert sorted(k for k in prose_holds.SHARED_DAMAGE if k not in records) == []
    assert prose_holds.SHARED_DAMAGE.keys() >= prose_holds.SHARED_IN_RANGE


# ---------------------------------------------------------------------------
# Bound: a story guardian the Turn never names
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stated", "named", "outcome"),
    [
        (False, False, RefusalKind.MISSING_STATE),  # unstated: asked
        (True, True, RefusalKind.UNSUPPORTED_CAPABILITY),  # wearer within 60 ft
        (True, False, None),  # no wearer here, or out of range
    ],
)
def test_a_creatures_hit_on_a_possible_wearer_beside_a_stored_guardian(
    stated: bool, named: bool, outcome: RefusalKind | None
) -> None:
    fighter, guardian = _fighter(), _guardian()
    wolf, bite = _wolf_bites(fighter, *((guardian,) if named else ()), stated=stated)

    def run() -> MagicMock:
        return _play(fighter, [bite], wolf, stored=(guardian,))

    if outcome is None:
        assert run().roll.called
        return
    refusal = _caught(run)
    assert refusal.kind is outcome, refusal
    _undisclosed(refusal, guardian)


def test_the_characters_own_attack_on_a_wearer_is_held_too() -> None:
    fighter, guardian = _fighter(), _guardian()
    victim = _mob("animals.wolf", hp=40)
    swing = _stating(_swing(victim), guardian)
    refusal = _caught(lambda: _play(fighter, [swing], victim, stored=(guardian,)))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    _undisclosed(refusal, guardian)
    # Unstated, the same attack asks; stated empty, it rolls.
    unstated = _swing(victim)
    asked = _caught(lambda: _play(fighter, [unstated], victim, stored=(guardian,)))
    assert asked.kind is RefusalKind.MISSING_STATE
    assert "auras_in_range" in asked.detail
    plain = _stating(unstated)
    assert _play(fighter, [plain], victim, stored=(guardian,)).roll.called


def test_the_guardians_own_fist_is_asked_unless_stated() -> None:
    """The roster entries the roster fixture states empty (true negative):
    unstated, the guardian's Fist at a possible wearer is still asked."""
    fighter, guardian = _fighter(), _guardian()
    fist = _bite(guardian, fighter, entry="Fist", target_within_5_feet=True)
    asked = _caught(lambda: _play(fighter, [fist], guardian))
    assert asked.kind is RefusalKind.MISSING_STATE, asked
    _undisclosed(asked, guardian)
    assert _play(fighter, [_stating(fist)], guardian).roll.called


def test_damage_to_the_guardian_itself_asks_nothing() -> None:
    fighter, guardian = _fighter(), _guardian()
    swing = _swing(guardian)  # no auras_in_range stated
    assert _play(fighter, [swing], guardian).roll.called


def test_a_save_effect_on_a_possible_wearer_is_asked_and_held() -> None:
    """The wearer may be any creature: here a wolf in the breath."""
    fighter, guardian, dragon = _fighter(), _guardian(), _wyrmling()
    wearer = _mob("animals.wolf", hp=40)
    breath = _breath(dragon, wearer)

    def run(proposal: RollProposal) -> MagicMock:
        return _play(fighter, [proposal], dragon, wearer, stored=(guardian,))

    asked = _caught(lambda: run(breath))
    assert asked.kind is RefusalKind.MISSING_STATE, asked
    _undisclosed(asked, guardian)
    held = _caught(lambda: run(_stating(breath, guardian)))
    assert held.kind is RefusalKind.UNSUPPORTED_CAPABILITY, held
    assert run(_stating(breath)).roll.called


@pytest.mark.parametrize(
    ("named", "kind"),
    [
        ("guardian", RefusalKind.UNSUPPORTED_CAPABILITY),  # Bound, not an aura
        # Its save aura, unexecuted: superseded C24 left it untyped; on
        # recorded C25 an override leaves it uncertified (#231 M1).
        ("paladin", RefusalKind.UNSUPPORTED_CAPABILITY),
        ("both", RefusalKind.UNSUPPORTED_CAPABILITY),
        ("none", None),
        # Executed (recorded C25): the Paladin's aura plays and is no damage
        # cover; with the guardian also named, only the Bound trait refuses.
        ("executed", None),
        ("executed_both", RefusalKind.UNSUPPORTED_CAPABILITY),
    ],
)
def test_one_list_names_save_auras_and_damage_covers_without_collision(
    named: str, kind: RefusalKind | None
) -> None:
    """A save effect's one ``auras_in_range`` serves both the save auras
    (``bystanders.check_auras``) and the damage covers: the guardian is no
    unknown aura holder, and the Paladin is no damage cover."""
    from afterworlds.pipeline.rpg import auras
    from tests.pipeline.rpg.test_award_aura_certification import _feature_overridden
    from tests.pipeline.rpg.test_creature_attacks import _medium_wizard, _ref
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import complete_character, real_index

    dragon, wizard, guardian = _wyrmling(), _medium_wizard(), _guardian()
    index = (
        real_index()
        if named.startswith("executed")
        else _feature_overridden(auras.PROTECTION)
    )
    paladin = srd_character(
        complete_character(index, "classes.paladin", 6), index=index
    )
    refs = {
        "guardian": (_ref(guardian),),
        "paladin": (_ref(paladin),),
        "both": (_ref(paladin), _ref(guardian)),
        "none": (),
        "executed": (_ref(paladin),),
        "executed_both": (_ref(paladin), _ref(guardian)),
    }[named]
    breath = _breath(dragon, wizard)
    assert breath.creature_save_effect is not None
    breath = breath.model_copy(
        update={
            "creature_save_effect": breath.creature_save_effect.model_copy(
                update={"auras_in_range": refs}
            )
        }
    )
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: dragon,
        coordination_loader=actor_turn(dragon),
        aura_loader=lambda _story: [paladin, wizard],
        template_loader=lambda _story, _keys: [guardian],
    )
    dice = _low_dice()

    def run() -> Any:
        return service.adjudicate(
            _make_assembled(),
            _make_session(DiceHandling.AI_ROLLS),
            wizard,
            dice,
            provider=_FakeProvider([breath.model_dump(mode="json", exclude_none=True)]),
            story_id=_STORY_ID,
            originating_turn_id=_TURN_ID,
        )

    if kind is None:
        run()
        assert dice.roll.called
        return
    refusal = _caught(run)
    assert refusal.kind is kind, refusal
    assert "holds no such aura" not in refusal.detail
    assert ("trait changes this damage" in refusal.detail) == (
        named in ("guardian", "executed_both")
    )
    assert not dice.roll.called


def test_a_dead_guardian_asks_nothing() -> None:
    """A dead holder's trait is off, as every held trait in prose_holds."""
    fighter = _fighter()
    wolf, bite = _wolf_bites(fighter, stated=False)
    assert _play(fighter, [bite], wolf, stored=(_dead(_guardian()),)).roll.called


def test_a_roster_guardian_is_found_without_the_story_reader() -> None:
    """The encounter path: the roster's guardian is read for the Turn."""
    fighter, guardian = _fighter(), _guardian()
    wolf, bite = _wolf_bites(fighter, stated=False)
    document = _roster(wolf, fighter, guardian, begun=wolf)
    refusal = _caught(
        lambda: _play(
            fighter,
            [bite],
            wolf,
            guardian,
            document=document,
            loader=lambda _story, _keys: [],
        )
    )
    assert refusal.kind is RefusalKind.MISSING_STATE, refusal
    _undisclosed(refusal, guardian)


def test_an_unreadable_story_creature_fails_closed_unnamed() -> None:
    fighter = _fighter()
    wolf, bite = _wolf_bites(fighter, stated=True)

    def broken(_story: Any, _keys: Any) -> list[Any]:
        raise ValueError("bound under a non-current binding")

    refusal = _caught(lambda: _play(fighter, [bite], wolf, loader=broken))
    assert refusal.kind is RefusalKind.MISSING_STATE, refusal
    _undisclosed(refusal)


def test_a_pushed_guardians_range_needs_a_later_turn() -> None:
    """Bound's 60 feet is a spatial fact: a Push earlier in the Turn makes
    the later hit's stated range stale. Without the Push, it rolls."""
    fighter, guardian = _fighter(), _guardian()
    wolf, bite = _wolf_bites(fighter, stated=True)
    tail = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", wolf), bite]
    push = _proposal(guardian, GREATCLUB, mastery=True, push_ft=10)
    refusal = _caught(lambda: _play(fighter, [push, *tail], guardian, wolf))
    assert refusal.kind is RefusalKind.INVALID_SELECTION, refusal
    assert "need a later turn" in refusal.detail
    plain = _proposal(guardian, GREATCLUB)
    assert _play(fighter, [plain, *tail], guardian, wolf).roll.called


def test_the_holder_read_is_part_of_the_prepared_turn() -> None:
    """Replay: the story's guardian is a read subject, so its revision is
    rechecked at commit and a resumed Turn reads it again."""
    fighter, guardian = _fighter(), _guardian()
    wolf, bite = _wolf_bites(fighter, stated=True)
    by_id = {str(s.subject_id): s for s in (fighter, wolf)}
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(fighter),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, _keys: [guardian],
    )
    turn = _on_its_turn(fighter, [bite])
    first = service.prepare_turn(_STORY_ID, fighter, turn)
    again = service.prepare_turn(_STORY_ID, fighter, turn)
    key = ("creature", str(guardian.subject_id))
    assert first.subjects[key] is guardian and again.subjects[key] is guardian
    # What commit and resume compare: the guardian's revision and binding.
    read = f"creature:{guardian.subject_id}"
    assert read in first.reads()["subjects"]
    assert first.reads() == again.reads()


# ---------------------------------------------------------------------------
# Confer Fire Resistance: Fire only
# ---------------------------------------------------------------------------


def _hooves(attacker: TurnCreature, target: Any) -> RollProposal:
    return _bite(attacker, target, entry="Hooves")  # Bludgeoning plus Fire


def test_fire_damage_beside_a_steed_is_asked_held_or_run() -> None:
    fighter, steed, foe = _fighter(), _nightmare(), _nightmare()
    hooves = _hooves(foe, fighter)
    asked = _caught(lambda: _play(fighter, [hooves], foe, stored=(steed,)))
    assert asked.kind is RefusalKind.MISSING_STATE, asked
    _undisclosed(asked, steed, foe)
    held = _caught(
        lambda: _play(fighter, [_stating(hooves, steed)], foe, stored=(steed,))
    )
    assert held.kind is RefusalKind.UNSUPPORTED_CAPABILITY, held
    _undisclosed(held, steed)
    # No rider, or no grant: the empty list runs.
    assert _play(fighter, [_stating(hooves)], foe, stored=(steed,)).roll.called


def test_non_fire_damage_beside_a_steed_asks_nothing() -> None:
    fighter, steed = _fighter(), _nightmare()
    wolf, bite = _wolf_bites(fighter, steed, stated=True)  # named, Piercing only
    assert _play(fighter, [bite], wolf, stored=(steed,)).roll.called
    unstated = _bite(wolf, fighter)
    assert _play(fighter, [unstated], wolf, stored=(steed,)).roll.called


def test_a_nightmares_own_fire_is_not_its_own_question() -> None:
    """Damage to the nightmare itself: no rider question about it."""
    fighter, steed = _fighter(), _nightmare()
    swing = _swing(steed)
    assert _play(fighter, [swing], steed).roll.called


# ---------------------------------------------------------------------------
# GameMaster scene and controlled negatives
# ---------------------------------------------------------------------------


def test_the_gamemaster_scene_marks_each_holder() -> None:
    assert scene._subject(_guardian(), False)["damage_cover"] == "Bound"
    assert (
        scene._subject(_nightmare(), False)["damage_cover"] == "Confer Fire Resistance"
    )
    assert "damage_cover" not in scene._subject(_mob("animals.wolf"), False)


@pytest.mark.parametrize("holder", [GUARDIAN, NIGHTMARE])
def test_dropping_the_table_entry_lets_covered_damage_run_silently(
    holder: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controlled negative: without the entry, the damage a GameMaster says
    the holder covers rolls unchanged, the wrong answer this guards."""
    fighter, stored = _fighter(), _mob(holder, hp=60)
    foe = _nightmare()
    hit = _stating(_hooves(foe, fighter), stored)
    with pytest.raises(AdjudicationRefusal):
        _play(fighter, [hit], foe, stored=(stored,))
    monkeypatch.delitem(prose_holds.SHARED_DAMAGE, holder)
    # Protection, read for the guardian whatever Bound's table holds (#231
    # M1), would otherwise refuse the same named hit.
    monkeypatch.setattr(hit_reactions, "BYSTANDER", {})
    assert _play(fighter, [hit], foe, stored=(stored,)).roll.called
