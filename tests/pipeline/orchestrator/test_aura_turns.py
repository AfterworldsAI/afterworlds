"""Paladin auras and Mindless Rage on delivered Turns — CRD Issue 15d (#231)
M1, on recorded C25 (selected in the worktree; nothing published).

The Sprite's Enchanting Bow, which failed the Turn closed under C24 (the
retired ``test_m1_contributor_turns`` no-save-charm cases), plays through the
orchestrator and the real pass: the hit rolls, the damage lands, and no
Charmed is recorded (the holder is immune). C24's refusals stay shown on the
superseded index in ``tests/pipeline/rpg/test_auras.py``.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import DeathState, HitPoints, SubjectReference
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import auras
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator import test_m1_contributor_turns as m1
from tests.pipeline.orchestrator import test_reroll_turn as rr
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_rage_turn import _edge, _json
from tests.pipeline.orchestrator.test_relentless_fall_turn import _stored
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 - fixtures
    faces,
    opened,
)
from tests.pipeline.rpg.test_auras import C25
from tests.pipeline.rpg.test_weapon_attacks import _creature


class _C25Pass(m1._Pass):
    """The real pass on the store's binding (recorded C25), each result
    kept."""

    returned: list[Any] = []

    def _held(self, sheet: TurnCharacter) -> TurnCharacter:
        held = super()._held(sheet)
        assert held.index is not None and held.index.binding == C25.binding
        return held

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        found = super().adjudicate(ctx, state, sheet, dice, **kw)
        self.returned = [*self.returned, found]
        return found


@pytest.mark.parametrize(
    "spec",
    [
        pytest.param(
            {
                "cls": "classes.paladin",
                "level": 7,
                "sub": "classes.paladin.oath_of_devotion",
                "species": "human",
            },
            id="aura-of-devotion",
        ),
        pytest.param(
            {
                "cls": "classes.barbarian",
                "level": 6,
                "sub": "classes.barbarian.path_of_the_berserker",
                "species": "human",
                "raging": True,
            },
            id="mindless-rage",
        ),
    ],
)
def test_an_immune_holder_is_hit_and_not_charmed(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, spec: dict[str, Any]
) -> None:
    m1._faces(monkeypatch, {"d20": 15, "d4": 1, "d6": 1, "d8": 1})
    sprite = _creature("monsters.sprite.sprite", hp=10)
    monkeypatch.setattr(m1, "_Pass", _C25Pass)
    rig, adjudication, _ = m1._story(session_factory, monkeypatch, spec, sprite)
    try:
        assert isinstance(adjudication, _C25Pass)
        before = _stored(rig).stored.state
        foe = m1._foe(sprite)
        bow = m1._enchanting_bow(sprite, rig.sheet)
        adjudication.rolls = [_edge("begin_turn", foe), bow, _edge("end_turn", foe)]
        result = rig.turn("I hold my ground.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert adjudication.raised == []
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list != []
        after = _stored(rig).stored.state
        assert ConditionKind.CHARMED not in {
            c.condition for c in after.conditions or ()
        }
        # It was hit: the damage is audited (a raging Barbarian's Resistance
        # may halve the Sprite's 1 Piercing to 0).
        hits = [
            json.loads(r.modifiers_json)["damage"]
            for r in spatial._audit_rows(rig)
            if json.loads(r.modifiers_json).get("damage")
        ]
        assert hits, [r.modifiers_json for r in spatial._audit_rows(rig)]
        # The Immunity that left the hit without its Charmed is on the
        # record, with its own feature's certified digest (#231 M1).
        feature = auras.MINDLESS_RAGE if spec.get("raging") else auras.DEVOTION
        [immunity] = [
            found["aura_immunities"]
            for r in spatial._audit_rows(rig)
            if isinstance(found := json.loads(r.modifiers_json), dict)
            and "aura_immunities" in found
        ]
        [(_, charmed)] = [
            (k, v["charmed"]) for k, v in immunity.items() if "charmed" in v
        ]
        assert charmed["authorities"] == {
            f"feature:{feature}": auras.certify_template(C25, feature)
        }, charmed
        assert before.hit_points is not None and after.hit_points is not None
        assert after.hit_points.current == before.hit_points.current - sum(
            h["taken"] for hit in hits for h in hit
        )
    finally:
        rig.orch.close()


# -- Integrated saves on delivered Turns (#231 M1, PR #255 review) -----------
#
# The real pass, the real action-resolution sequence and the store: the
# character and the wolf are stored, as is the wyrmling; the Paladin 6 holder
# (Charisma 16, +3) is the story's aura reader's.


def _holder(world: Any) -> dict[str, str]:
    from afterworlds.models.character_sheet import RpgCharacterSheetBase
    from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
    from tests.pipeline.orchestrator.test_spatial_turn import NOW
    from tests.pipeline.rpg.test_auras import PALADIN, _pc

    index = world.adjudication.index
    state = _pc(PALADIN, 6, charisma=16).stored.state
    holder_id = uuid4()
    factory = world.rig.session_factory
    with factory() as s:
        create_rpg_base_sheet(
            s,
            RpgCharacterSheetBase(
                sheet_id=holder_id,
                story_id=world.rig.story_id,
                character_name="Aldric",
                created_at=NOW,
                updated_at=NOW,
            ),
        )
        state_store.create_character_state(s, holder_id, state, index.binding, now="t")
        s.commit()

    def story(_story: Any) -> list[TurnCharacter]:
        # Read from the store each time, as production's reader does.
        with factory() as s:
            stored = state_store.get_character(s, holder_id)
        assert stored is not None
        return [TurnCharacter(stored, (), (), index)]

    world.adjudication.service._aura_loader = story  # noqa: SLF001
    return {"kind": "character", "subject_id": str(holder_id)}


def _dying(open_: Any, **kw: Any) -> Any:
    return open_(
        species="human",
        hit_points=HitPoints(current=0, maximum=7, temporary=0),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        **kw,
    )


def _death_rows(world: Any) -> list[Any]:
    """The death save's record rows (a paused sequence's per-die rows carry
    a modifier list instead, and are left out)."""
    return [
        r
        for r in rr._audit(world)
        if isinstance(found := json.loads(r.modifiers_json), dict)
        and found.get("operation") == "death_saving_throw"
    ]


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_covered_death_save_is_delivered_with_its_total(
    opened: Any, faces: list[int], visibility: str  # noqa: F811
) -> None:
    """Face 8 + the aura's 3 reaches 10: the audit row, its provenance and
    the sheet agree on 11 and a success, the raw roll keeps the 8. The
    Writer is told 11 when shown and no number when hidden."""
    world = _dying(opened)
    holder = _holder(world)
    faces[:] = [8]
    world.adjudication.rolls = [
        rr._edge("begin_turn", world.me)
        | {"visibility": visibility, "auras_in_range": [holder]}
    ]
    result = rr._delivered(world.rig.turn("I fight to stay alive."))
    [row] = _death_rows(world)
    assert json.loads(row.raw_rolls_json) == [8]
    assert (row.total, row.dc, row.outcome) == (11, 10, "success")
    provenance = json.loads(row.modifiers_json)
    assert provenance["aura_holder"] == holder["subject_id"]
    assert (provenance["aura_of_protection"], provenance["total"]) == (3, 11)
    after = world.state().death_state
    assert (after.successes, after.failures) == (1, 0)
    totals = [
        v.total
        for v in result.rpg_adjudication_result.writer_views
        if v.total is not None
    ]
    assert totals == ([11] if visibility == "shown" else []), totals


def test_an_uncovered_death_save_keeps_the_face_as_its_total(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = _dying(opened)
    _holder(world)
    faces[:] = [8]
    world.adjudication.rolls = [
        rr._edge("begin_turn", world.me) | {"auras_in_range": []}
    ]
    rr._delivered(world.rig.turn("I fight to stay alive."))
    [row] = _death_rows(world)
    assert (row.total, row.outcome) == (8, "failure")
    assert "aura_of_protection" not in row.modifiers_json
    assert world.state().death_state.failures == 1


def test_a_resumed_covered_death_save_keeps_its_total(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Heroic Inspiration pauses the death save after its 4: rerolled to 8,
    the resumed record from the ledger totals 8 + 3, as a direct one does."""
    world = _dying(opened, heroic_inspiration=True)
    holder = _holder(world)
    faces[:] = [4, 8]
    world.adjudication.rolls = [
        rr._edge("begin_turn", world.me) | {"auras_in_range": [holder]}
    ]
    rr._delivered(world.rig.turn("I fight to stay alive."))
    assert _death_rows(world) == []  # paused: nothing audited yet
    ready = world.answer(rr.HEROIC_AT_0)
    resumed = rr._delivered(world.resume(ready.sequence_id))
    # A paused sequence audits each die (as for every reroll): the first die
    # with the aura's modifier, the reroll die bare; the composed result is
    # the sequence's record, the Writer's source.
    dice = [(json.loads(r.raw_rolls_json), r.total) for r in rr._audit(world)]
    assert dice == [([4], 7), ([8], 8)], dice
    [record] = [
        r
        for r in rr._records(world, ready.sequence_id)
        if json.loads(r["modifiers_json"]).get("operation") == "death_saving_throw"
    ]
    assert (record["total"], record["outcome"]) == (11, "success"), record
    assert world.state().death_state.successes == 1
    assert world.state().heroic_inspiration is False
    assert 11 in [v.total for v in resumed.rpg_adjudication_result.writer_views]


def test_a_player_rolled_covered_death_save_reads_11_everywhere(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Sojourner rolls the death save (an 8): the ledger's die row, the
    sequence's record and the roll evidence all read 11 and a success."""
    world = _dying(opened, _player=True)
    holder = _holder(world)
    world.adjudication.rolls = [
        rr._edge("begin_turn", world.me) | {"auras_in_range": [holder]}
    ]
    rr._delivered(world.rig.turn("I fight to stay alive."))
    ready = world.report(8)
    resumed = rr._delivered(world.resume(ready.sequence_id))
    [row] = [r for r in rr._audit(world) if r.expression]
    assert json.loads(row.raw_rolls_json) == [8]
    assert (row.total, row.outcome) == (11, "success")
    [record] = [
        r
        for r in rr._records(world, ready.sequence_id)
        if json.loads(r["modifiers_json"]).get("operation") == "death_saving_throw"
    ]
    assert (record["total"], record["outcome"]) == (11, "success")
    [evidence] = rr._evidence(world)
    assert evidence.facts is not None and evidence.facts.total == 11, evidence
    assert 11 in [v.total for v in resumed.rpg_adjudication_result.writer_views]
    assert world.state().death_state.successes == 1


def _area_turn(world: Any, **selection: Any) -> list[dict[str, Any]]:
    """A stored wyrmling's Acid Breath on the character and the stored wolf."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    with world.rig.session_factory() as s:
        stored = state_store.create_creature(
            s,
            world.rig.story_id,
            "Wyrmling",
            _wyrmling().stored.state,
            world.adjudication.index.binding,
            now="t",
        )
        s.commit()
    foe = SubjectReference(kind="creature", subject_id=stored.creature_id)
    read = world.adjudication._subject  # noqa: SLF001
    dragon = read(world.rig.story_id, foe)
    wolf = read(world.rig.story_id, world.foe)
    breath = _json(_breath(dragon, world.adjudication.character(), wolf))
    breath["creature_save_effect"] |= selection
    return [_edge("begin_turn", foe), breath, _edge("end_turn", foe)]


def test_an_area_save_covers_only_the_target_its_coverage_names(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """Delivered: one breath, two savers, the aura named for the character
    alone. Its save carries the bonus and the holder's authority; the wolf's
    does not. The bare list naming the holder for both fails the Turn closed
    before any die."""
    world = opened(species="human")
    holder = _holder(world)
    me = {"kind": "character", "subject_id": str(world.me.subject_id)}
    faces[:] = [8, 8]
    world.adjudication.rolls = _area_turn(
        world,
        auras_in_range=[],
        aura_coverage=[{"holder": holder, "covers": [me]}],
    )
    rr._delivered(world.rig.turn("I brace."))
    [effect] = [
        json.loads(r.modifiers_json)
        for r in rr._audit(world)
        if json.loads(r.modifiers_json).get("operation") == "creature_save_effect"
    ]
    saved = {t["subject"]["subject_id"]: t["save"] for t in effect["targets"]}
    mine, its = saved[me["subject_id"]], saved[str(world.wolf)]
    assert "aura_of_protection" in json.dumps(mine), mine
    assert f"character:{holder['subject_id']}" in json.dumps(mine)
    assert "aura_of_protection" not in json.dumps(its), its


def test_an_area_save_with_one_list_for_two_savers_draws_no_die(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(species="human")
    holder = _holder(world)
    world.adjudication.rolls = _area_turn(world, auras_in_range=[holder])
    result = world.rig.turn("I brace.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.drawn == []
    assert rr._audit(world) == []
    assert "aura_coverage" in str(world.adjudication.raised), world.adjudication.raised


def test_a_paladin_6_saves_against_a_breath_with_its_aura(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its own Aura of Protection through the orchestrator: a wyrmling's
    breath forces the Paladin's save, and the real pass's record carries its
    Charisma modifier with the feature's authority. (Recorded C24 refuses
    this save before any die: ``test_save_contributor_discovery``.) This rig
    never stores the dragon, so committing its breath's recharge fails
    afterwards: the rig's limit (as ``test_m1_contributor_turns``' Paladin 6
    control), not the aura's; the pass itself raised nothing."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    m1._faces(monkeypatch, {"d20": 10, "d6": 1, "d8": 1, "d10": 1})
    dragon = _wyrmling()
    spec = {"cls": "classes.paladin", "level": 6, "species": "human"}
    monkeypatch.setattr(m1, "_Pass", _C25Pass)
    rig, adjudication, _ = m1._story(session_factory, monkeypatch, spec, dragon)
    try:
        foe = m1._foe(dragon)
        breath = m1._json(_breath(dragon, rig.sheet))
        adjudication.rolls = [_edge("begin_turn", foe), breath, _edge("end_turn", foe)]
        result = rig.turn("I brace.")
        assert adjudication.raised == [], result.pipeline_error_summary
        assert isinstance(adjudication, _C25Pass)
        [passed] = adjudication.returned
        saved = [
            json.loads(r.modifiers_json)
            for r in passed.proposals
            if "aura_of_protection" in r.modifiers_json
        ]
        assert saved, [r.modifiers_json for r in passed.proposals]
        assert "feature:classes.paladin.aura_of_protection" in json.dumps(saved)
        assert "no longer current" in str(result.pipeline_error_summary)  # the rig
    finally:
        rig.orch.close()
