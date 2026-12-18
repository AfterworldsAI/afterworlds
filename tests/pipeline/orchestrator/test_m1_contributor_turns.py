"""#231 M1 contributor guards on delivered Turns (CRD Issue 15d).

One ordinary Turn per production path the m1-contributors batch guards,
through the orchestrator and the real adjudication pass on the selected
release: a character holding an unexecuted contributor fails the Turn closed
before any die, with nothing written. Shown, the player is told which
contributor; hidden (#231 AC6), only the refusal's kind, the cause staying
backend-only. The comparison (``test_ac1_contributor_comparison.py``) holds
the per-contributor seam cases; this file proves the paths are wired.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import pytest

from afterworlds.models.dnd5e_state import SubjectReference
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import AdjudicationPassError
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_rage_turn import (
    _edge,
    _FakeProvider,
    _json,
    _start_encounter,
)
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    _hp,
    _Prepares,
    _stored,
    _turned,
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_ac1_contributor_comparison import (
    _creature as _ac1_creature,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    DAGGER,
    _creature,
    _wielded,
    hands_for,
)


class _Pass:
    """The real adjudication pass; the character holds *items*, and every
    die drawn is recorded."""

    def __init__(self, factory: Any, goblin: TurnCreature, items: tuple[Any, ...]):
        self._factory, self.goblin, self.items = factory, goblin, items
        self.rolls: list[dict[str, Any]] = []
        self.dice: MagicMock | None = None
        self.raised: list[AdjudicationPassError] = []

    def is_adjudicable(self, sheet: Any) -> bool:
        return D20RulesSystemAdapter().is_adjudicable(sheet)

    def _held(self, sheet: TurnCharacter) -> TurnCharacter:
        return TurnCharacter(sheet.stored, sheet.readiness, self.items, sheet.index)

    def _subject(self, _story: UUID, ref: Any) -> Any:
        return self.goblin if ref.kind == "creature" else self._held(self.sheet)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        self.sheet = sheet
        self.dice = MagicMock(wraps=dice)
        service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=lambda story: _read(self._factory, story),
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        kw["provider"] = _FakeProvider(self.rolls)
        try:
            return service.adjudicate(ctx, state, self._held(sheet), self.dice, **kw)
        except AdjudicationPassError as exc:
            self.raised.append(exc)
            raise


def _read(factory: Any, story: UUID) -> Any:
    with factory() as s:
        return coordination.read(s, story)


def _story(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    spec: dict[str, Any],
    foe: TurnCreature | None = None,
) -> tuple[spatial._Rig, _Pass, TurnCreature]:
    holder = _character(spec)
    goblin = foe or _creature("monsters.goblins.goblin_warrior", hp=40)
    monkeypatch.setattr(spatial, "srd_character", lambda: holder)
    adjudication = _Pass(session_factory, goblin, (CLUB,))
    rig = spatial._make_rig(session_factory, adjudication=adjudication)
    adjudication.sheet = rig.sheet
    return rig, adjudication, goblin


def _me(rig: spatial._Rig) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=rig.sheet.sheet_id)


def _foe(goblin: TurnCreature) -> SubjectReference:
    return SubjectReference(kind="creature", subject_id=goblin.subject_id)


def _club_attack(goblin: TurnCreature, weapon: Any = CLUB) -> dict[str, Any]:
    selection: dict[str, Any] = {
        "weapon_item_id": str(weapon.item_id),
        "target": {"kind": "creature", "subject_id": str(goblin.subject_id)},
        "range": "within_reach",
        "cover": "none",
        "attacker_light": "bright",
        "target_light": "bright",
        "hands": hands_for(weapon).model_dump(mode="json"),
    }
    if weapon is DAGGER:  # a Finesse attack names its ability
        selection["ability"] = "dexterity"
    return {
        "check_label": "Club attack" if weapon is CLUB else "Dagger attack",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "weapon_attack",
        "weapon_attack": selection,
    }


def _turns(rig: spatial._Rig, goblin: TurnCreature, path: str) -> list[dict[str, Any]]:
    me, foe = _me(rig), _foe(goblin)
    if path == "begin_turn":
        return [_edge("begin_turn", me)]
    if path == "initiative":
        return [_start_encounter(me, foe)]
    if path == "attack":
        return [_edge("begin_turn", me), _club_attack(goblin)]
    if path == "finesse_attack":
        return [_edge("begin_turn", me), _club_attack(goblin, DAGGER)]
    slash = _json(_bite(goblin, rig.sheet, entry="Scimitar"))
    return [_edge("begin_turn", foe), slash, _edge("end_turn", foe)]


#: path, the holder, the contributor the refusal names.
CASES = [
    pytest.param(
        "damage",
        {"cls": "classes.warlock", "level": 10, "sub": "classes.warlock.fiend_patron"},
        "fiendish_resilience",
        id="damage-fiendish-resilience",
    ),
    # C23 types Retaliation (offered on delivered Turns: test_retaliation_turn);
    # outside an encounter no Reaction can be taken, so the hit still fails
    # closed before any die, naming it.
    pytest.param(
        "damage",
        {
            "cls": "classes.barbarian",
            "level": 10,
            "sub": "classes.barbarian.path_of_the_berserker",
        },
        "Retaliation",
        id="damage-retaliation-outside-an-encounter",
    ),
    # Sneak Attack needs a Finesse or a Ranged weapon (classes.md:6966): a
    # dagger attack; a Rogue's Club attack rolls (the AC1 sneak_attack row).
    pytest.param(
        "finesse_attack",
        {"cls": "classes.rogue", "level": 1},
        "sneak_attack",
        id="attack-sneak-attack",
    ),
    pytest.param(
        "initiative",
        {"cls": "classes.rogue", "level": 17, "sub": "classes.rogue.thief"},
        "thiefs_reflexes",
        id="initiative-thiefs-reflexes",
    ),
    # Historical: ``begin-turn-heroic-rally`` (a Bloodied Champion 18's
    # begin_turn failed closed naming ``heroic_rally``) held while C23 left
    # Heroic Rally untyped. C24 types it and ``champion.certain`` executes the
    # regain, so that Turn now plays: see
    # test_a_bloodied_champion_18_rallies_as_its_turn_begins below.
]


@pytest.mark.parametrize(("path", "spec", "names"), CASES)
def test_a_held_contributor_fails_the_turn_closed_before_any_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    spec: dict[str, Any],
    names: str,
) -> None:
    rig, adjudication, goblin = _story(session_factory, monkeypatch, spec)
    if path == "finesse_attack":
        adjudication.items = (DAGGER,)
    try:
        before = _stored(rig).stored.revision
        told: dict[RollVisibility, str] = {}
        for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
            adjudication.rolls = [
                p | {"visibility": visibility.value} for p in _turns(rig, goblin, path)
            ]
            adjudication.raised.clear()
            result = rig.turn("I act.")
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            told[visibility] = str(result.pipeline_error_summary)
            [exc] = adjudication.raised
            assert names in str(exc.__cause__ or exc)
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list == []
            assert _stored(rig).stored.revision == before
            assert spatial._audit_rows(rig) == []
            assert _read(rig.session_factory, rig.story_id).document.encounter is None
        assert names in told[RollVisibility.SHOWN]
        kind = told[RollVisibility.SHOWN].split("]", 1)[0] + "]"
        assert kind.startswith("adjudication pass failed: [")
        assert told[RollVisibility.HIDDEN].startswith(kind)
        assert names not in told[RollVisibility.HIDDEN]
    finally:
        rig.orch.close()


def test_an_unrelated_holder_plays_the_same_turns(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: a Wizard 3 holding none of them takes the goblin's
    Scimitar and rolls Initiative on the same delivered Turns."""
    rig, adjudication, goblin = _story(
        session_factory, monkeypatch, {"cls": "classes.wizard", "level": 3}
    )
    try:
        for path in ("damage", "initiative"):
            adjudication.rolls = _turns(rig, goblin, path)
            result = rig.turn("I act.")
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list != []
        assert _read(rig.session_factory, rig.story_id).document.encounter is not None
    finally:
        rig.orch.close()


def _refused_before_any_die(
    rig: spatial._Rig, adjudication: _Pass, proposals: list[dict[str, Any]], names: str
) -> None:
    before = _stored(rig).stored.revision
    adjudication.rolls, adjudication.raised = proposals, []
    result = rig.turn("I hold my ground.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    [exc] = adjudication.raised
    assert names in str(exc.__cause__ or exc)
    assert adjudication.dice is not None
    assert adjudication.dice.roll.call_args_list == []
    assert _stored(rig).stored.revision == before
    assert spatial._audit_rows(rig) == []


def test_a_bites_poison_part_against_a_dwarf_plays(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dwarven Resilience runs on its C22 typed grant (#231 M1): the Venomous
    Snake's Bite (1d4 + 2 Piercing plus 1d6 Poison) hits on a 15, not a
    Critical Hit; on a 3 and a 6 the Dwarf takes 5 Piercing and 3 of the 6
    Poison (8 of 11, audited with its Resistance), and the sheet records it."""
    faces = {"d20": 15, "d4": 3, "d6": 6}

    def roll(self: object, expression: str) -> DiceResult:
        [face] = [v for die, v in faces.items() if die in expression]
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    snake = _creature("animals.venomous_snake", hp=20)
    spec = {"cls": "classes.wizard", "level": 3, "species": "dwarf"}
    rig, adjudication, _ = _story(session_factory, monkeypatch, spec, snake)
    try:
        before = _stored(rig).stored.state.hit_points
        assert before is not None
        foe = _foe(snake)
        bite = _json(_bite(snake, rig.sheet))
        adjudication.rolls = [_edge("begin_turn", foe), bite, _edge("end_turn", foe)]
        result = rig.turn("I hold my ground.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        [audited] = [
            json.loads(r.modifiers_json)
            for r in spatial._audit_rows(rig)
            if json.loads(r.modifiers_json).get("damage")
        ]
        [hit] = audited["damage"]
        assert (hit["rolled"], hit["taken"], hit["responses"]) == (
            11,
            8,
            ["resistance"],
        ), hit
        after = _stored(rig).stored.state.hit_points
        assert after is not None and after.current == max(0, before.current - 8)
    finally:
        rig.orch.close()


def test_a_breath_on_an_unrecorded_dragonborn_refuses_before_any_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A save effect's damage is read before its save die: Acid Breath on a
    Dragonborn whose ancestry is not recorded (it could resist Acid)."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    dragon = _wyrmling()
    spec = {"cls": "classes.wizard", "level": 3, "species": "dragonborn"}
    rig, adjudication, _ = _story(session_factory, monkeypatch, spec, dragon)
    try:
        foe = _foe(dragon)
        breath = _json(_breath(dragon, rig.sheet))
        _refused_before_any_die(
            rig,
            adjudication,
            [_edge("begin_turn", foe), breath, _edge("end_turn", foe)],
            "damage_resistance",
        )
    finally:
        rig.orch.close()


# Heroic Rally's second guard, at resolution (``adapter._resolve_edge``), is
# not reachable through a delivered Turn: one actor turn begins per Turn and a
# creature cannot attack outside its own, so nothing can leave the Champion
# Bloodied between the preflight and its begin. The AC1 ``heroic_rally``
# probes drive ``resolve_roll``, which reaches that guard with no preflight.


def test_a_bloodied_champion_18_rallies_as_its_turn_begins(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ordinary play replacing the retired ``begin-turn-heroic-rally`` refusal:
    a Bloodied Champion 18 with 3 Hit Points begins its turn, and Heroic Rally
    (``classes.md``:4819) regains 5 plus its Constitution modifier, with no
    die, written to the sheet and the audit."""
    spec = {
        "cls": "classes.fighter",
        "level": 18,
        "sub": "classes.fighter.champion",
        "hp": 3,
    }
    rig, adjudication, goblin = _story(session_factory, monkeypatch, spec)
    try:
        adjudication.rolls = _turns(rig, goblin, "begin_turn")
        result = rig.turn("I steady myself.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        [rally] = [
            json.loads(r.modifiers_json)["heroic_rally"]
            for r in spatial._audit_rows(rig)
            if "heroic_rally" in json.loads(r.modifiers_json)
        ]
        assert rally["feature"] == "classes.fighter.champion.survivor/heroic_rally"
        hp = _stored(rig).stored.state.hit_points
        assert hp is not None
        assert rally["before"] == 3 and hp.current == rally["after"] >= 3 + 5 - 1
    finally:
        rig.orch.close()


def test_a_fighter_2_enters_an_encounter_on_a_delivered_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The over-refusal removed: Tactical Mind (a failed check) cannot reach
    an Initiative roll, so a Fighter 2 rolls it and the encounter starts."""
    rig, adjudication, goblin = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 2}
    )
    try:
        adjudication.rolls = _turns(rig, goblin, "initiative")
        result = rig.turn("I draw.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert _read(rig.session_factory, rig.story_id).document.encounter is not None
    finally:
        rig.orch.close()


def test_a_fall_onto_a_slow_fall_monk_fails_the_turn_closed(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811 (the imported fixture)
) -> None:
    """The fall refuses before its die (#231 M1, the move's dice guarded),
    naming no hidden pit: no die, sequence, map revision, sheet change or
    audit row; the precise refusal is logged."""
    monk = _character({"cls": "classes.monk", "level": 4})
    for rig, sequences in _turned(session_factory, monkeypatch, _Prepares(), monk):
        before, hp = rig.revisions(), _hp(_stored(rig))
        result = rig.turn("I walk over to the mill door.")
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = result.pipeline_error_summary or ""
        assert "nothing was rolled" in summary and "slow_fall" not in summary
        assert sequences.current(rig.story_id) is None
        assert rig.revisions() == before
        assert _hp(_stored(rig)) == hp
        assert spatial._audit_rows(rig) == []
        assert rolled == []


def _faces(monkeypatch: pytest.MonkeyPatch, faces: dict[str, int]) -> None:
    def roll(self: object, expression: str) -> DiceResult:
        [face] = [v for die, v in faces.items() if die in expression]
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)


def _enchanting_bow(sprite: TurnCreature, target: Any) -> dict[str, Any]:
    return _json(
        _bite(
            sprite,
            target,
            entry="Enchanting Bow",
            range="within_normal_range",
            hostiles_within_5_feet=(),
        )
    )


@pytest.mark.parametrize(
    ("spec", "names"),
    [
        pytest.param(
            {
                "cls": "classes.paladin",
                "level": 7,
                "sub": "classes.paladin.oath_of_devotion",
                "species": "human",
            },
            "aura_of_devotion",
            id="aura-of-devotion",
        ),
        pytest.param(
            {
                "cls": "classes.barbarian",
                "level": 6,
                "sub": "classes.barbarian.path_of_the_berserker",
                "raging": True,
            },
            "mindless_rage",
            id="mindless-rage",
        ),
    ],
)
def test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    spec: dict[str, Any],
    names: str,
) -> None:
    """m1-playtest-combat: a Sprite's Enchanting Bow charms on a hit with no
    save, so Aura of Protection cannot mask it. Aura of Devotion
    (classes.md:5978) and a raging Berserker's Mindless Rage (:361) give
    Immunity to Charmed, untyped under C24: the Turn fails closed before any
    die, naming it, with nothing written (it was charmed before)."""
    sprite = _creature("monsters.sprite.sprite", hp=10)
    rig, adjudication, _ = _story(session_factory, monkeypatch, spec, sprite)
    try:
        foe = _foe(sprite)
        bow = _enchanting_bow(sprite, rig.sheet)
        _refused_before_any_die(
            rig,
            adjudication,
            [_edge("begin_turn", foe), bow, _edge("end_turn", foe)],
            names,
        )
    finally:
        rig.orch.close()


def test_a_paladin_6_is_charmed_by_the_same_turn(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: a Devotion Paladin 6 (Aura of Protection only, which
    changes no save here) is hit and charmed: the real pass rolls and records
    the Charmed rider. This rig never stores the Sprite, so the commit of a
    condition naming it as its referent fails afterwards; that is the rig's
    limit, not the guard's (the AC1 aura_of_devotion[4] case shows the
    applied effect)."""
    _faces(monkeypatch, {"d20": 15})
    sprite = _creature("monsters.sprite.sprite", hp=10)
    spec = {
        "cls": "classes.paladin",
        "level": 6,
        "sub": "classes.paladin.oath_of_devotion",
        "species": "human",
    }
    rig, adjudication, _ = _story(session_factory, monkeypatch, spec, sprite)
    try:
        foe = _foe(sprite)
        bow = _enchanting_bow(sprite, rig.sheet)
        adjudication.rolls = [_edge("begin_turn", foe), bow, _edge("end_turn", foe)]
        result = rig.turn("I hold my ground.")
        assert adjudication.raised == [], result.pipeline_error_summary
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list != []
        assert "conditions[" in str(result.pipeline_error_summary)  # the rig's limit
    finally:
        rig.orch.close()


LONGSWORD = _wielded("equipment.weapons.longsword")
SICKLE = _wielded("equipment.weapons.sickle")


@pytest.mark.parametrize(
    ("hp", "weapon", "runs"),
    [
        pytest.param(40, LONGSWORD, False, id="longsword-bloodied"),
        pytest.param(94, LONGSWORD, False, id="longsword-unhurt"),
        pytest.param(94, SICKLE, True, id="sickle-unhurt"),
    ],
)
def test_a_longsword_on_a_troll_and_loathsome_limbs(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    hp: int,
    weapon: Any,
    runs: bool,
) -> None:
    """m1-playtest-combat: Loathsome Limbs (monsters-A-Z.md:17246) severs a
    limb when the Troll ends a turn Bloodied after 15+ Slashing; no state
    records that, so Slashing runs only on a Troll at its maximum with a bound
    under 15: a Longsword (a Critical Hit can deal 16+) fails the Turn closed
    before any die, naming it, Bloodied or not; a Sickle (at most 8 + 3 on a
    Critical Hit) on an unhurt Troll is rolled by the real pass (this rig
    never stores the Troll, so the commit of its Hit Points fails afterwards:
    the rig's limit)."""
    _faces(monkeypatch, {"d20": 15, "d8": 3, "d4": 3})
    troll = _ac1_creature({"creature": "monsters.troll.troll", "hp": hp, "max_hp": 94})
    # Fighter 2: below the subclass, whose Improved Critical holds every
    # Champion 3+ attack (an unchosen one refuses, #231 AC2).
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, {"cls": "classes.fighter", "level": 2}, troll
    )
    adjudication.items = (weapon,)
    try:
        proposals = [_edge("begin_turn", _me(rig)), _club_attack(troll, weapon)]
        if not runs:
            _refused_before_any_die(rig, adjudication, proposals, "Loathsome Limbs")
            return
        adjudication.rolls = proposals
        result = rig.turn("I swing.")
        assert adjudication.raised == [], result.pipeline_error_summary
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list != []
    finally:
        rig.orch.close()
