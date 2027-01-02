"""CRD Issue 15d (#231 M2, OD-M2-1, K-06): a classed companion's Orc
Relentless Endurance (``character-origins.md``:323) on ordinary delivered
Turns, through the orchestrator, the real adjudication pass and the
action-resolution sequence, on the selected release: nothing injected.

The wolf's Bite (1d6 + 2; every die 3: 5) lands on Oska, an Orc Barbarian 2
companion at 4 Hit Points. Before #231 M2 G1 any creature's damage that
could drop her refused before any die. Now the drop asks the GameMaster in
the same adjudication, shown or hidden (a companion holds no standing
preference), never the Sojourner: taken, she is at 1 Hit Point with the use
spent on her own row; declined, the drop stands; spent, nothing is asked.
The hero is untouched throughout.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    HitPoints,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import hit_defense, orc, steps
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator.test_m1_delivered_gap_turns import (
    BEAR,
    _creature_state,
)
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import (  # noqa: F401
    _Choices,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _hero,
    candidate,
)
from tests.pipeline.orchestrator.test_reroll_turn import _edge
from tests.pipeline.rpg.test_c22_grant_runtime import _sheet
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_relentless_endurance_c24 import _counter, _orc

_WIZARD = _hero("classes.wizard", 3, DieSize.D6, hp=20)


def _oska(w: Any, expended: int | None = None, current: int = 4) -> Any:
    state = _sheet("classes.barbarian", 2, species="orc").stored.state
    counters = tuple(state.usage_counters or ())
    if expended is not None:
        counters += (_counter(expended),)
    return party._companion(  # noqa: SLF001
        w,
        state,
        hit_points=HitPoints(current=current, maximum=25, temporary=0),
        usage_counters=counters,
    )


def _foe(w: Any, template: str, name: str, hp: int) -> SubjectReference:
    with w.rig.session_factory() as s:
        made = state_store.create_creature(
            s,
            w.rig.story_id,
            name,
            # Recorded counters: a Recharge entry reads them (none spent).
            _creature_state(template, hp).model_copy(update={"usage_counters": ()}),
            w.adjudication.index.binding,
            now="t",
        ).creature_id
        s.commit()
    return SubjectReference(kind="creature", subject_id=made)


def _strikes(
    w: Any, foe: SubjectReference, sheet: Any, *entries: str, choices: tuple[str, ...]
) -> tuple[Any, Any]:
    """*foe*'s turn: it begins, *entries* land on Oska (a Multiattack when
    several), it ends."""
    attacks = [
        {
            "check_label": f"{entry} on Oska",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "creature_attack",
            "creature_attack": {
                "attacker": {"kind": "creature", "subject_id": str(foe.subject_id)},
                "entry": entry,
                "target": {"kind": "character", "subject_id": str(sheet)},
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "allies_within_5_feet_of_target": [],
                "multiattack": len(entries) > 1,
            },
        }
        for entry in entries
    ]
    gm = _Choices(
        [_edge("begin_turn", foe), *attacks, _edge("end_turn", foe)], *choices
    )
    party._provide(w, gm)  # noqa: SLF001
    return w.rig.turn("It strikes at Oska."), gm


def _bite(w: Any, sheet: Any, visibility: str) -> dict[str, Any]:
    return {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": visibility,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": {"kind": "creature", "subject_id": str(w.wolf)},
            "entry": "Bite",
            "target": {"kind": "character", "subject_id": str(sheet)},
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }


def _turn(w: Any, sheet: Any, visibility: str, *choices: str) -> tuple[Any, Any]:
    gm = _Choices(
        [
            _edge("begin_turn", w.foe),
            _bite(w, sheet, visibility),
            _edge("end_turn", w.foe),
        ],
        *choices,
    )
    party._provide(w, gm)  # noqa: SLF001
    return w.rig.turn("The wolf leaps at Oska."), gm


def _delivered(w: Any, result: Any) -> None:
    assert result.disposition is PipelineDisposition.DELIVERED, (
        result.pipeline_error_summary,
        w.adjudication.raised,
    )


def _uses(state: Any) -> int | None:
    found = [
        c.expended
        for c in state.usage_counters or ()
        if c.counter_id == orc.RELENTLESS_ENDURANCE
    ]
    return found[0] if found else None


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_the_gamemaster_takes_a_companions_relentless_endurance(
    opened: Any, faces: list[int], visibility: str  # noqa: F811
) -> None:
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w)
    hero_before = w.state()
    faces[:] = [15]
    result, gm = _turn(w, sheet, visibility, orc.USE)
    _delivered(w, result)
    asked = gm.asked()
    assert len(asked) == 1 and "[Companion choice]" in asked[0], asked
    assert "Relentless Endurance" in asked[0]
    assert w.sequences.current(w.rig.story_id) is None  # never the player's
    # Read back from the store: 1 Hit Point, the use spent, not Unconscious.
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert oska.hit_points.current == 1
    assert _uses(oska) == 1
    assert not any(c.condition.value == "unconscious" for c in oska.conditions or ())
    assert w.state() == hero_before


def test_a_declined_use_lets_the_drop_stand(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w)
    faces[:] = [15]
    result, gm = _turn(w, sheet, "shown", orc.DROP)
    _delivered(w, result)
    assert len(gm.asked()) == 1
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert oska.hit_points.current == 0
    assert not _uses(oska)  # nothing spent
    assert any(c.condition.value == "unconscious" for c in oska.conditions or ())


def test_a_spent_use_is_an_ordinary_drop_and_asks_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, expended=1)
    faces[:] = [15]
    result, gm = _turn(w, sheet, "shown")
    _delivered(w, result)
    assert gm.asked() == []
    assert party._sheet(w, sheet).state.hit_points.current == 0  # noqa: SLF001


# -- G1 as played: the Ogre's Greatclub on full-HP Oska ------------------------

OGRE = "monsters.ogre.ogre"


def test_the_ogres_ordinary_hit_on_oska_delivers_and_asks_nothing(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """run1.log E6: refused before any die (its crit bound, 36, reaches 25).
    Every die 3: the Greatclub (2d8 + 4) deals 10."""
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=25)
    ogre = _foe(w, OGRE, "Ogre", 68)
    faces[:] = [15]
    result, gm = _strikes(w, ogre, sheet, "Greatclub", choices=())
    _delivered(w, result)
    assert gm.asked() == []
    assert party._sheet(w, sheet).state.hit_points.current == 25 - 10  # noqa: SLF001


def test_the_ogres_critical_hit_drops_oska_and_the_gamemaster_takes_it(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    """A Critical Hit on 8s: 4d8 + 4 = 36 drops her from 25."""
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=25)
    ogre = _foe(w, OGRE, "Ogre", 68)
    faces[:] = [20]
    w.others[:] = [8, 8, 8, 8]
    result, gm = _strikes(w, ogre, sheet, "Greatclub", choices=(orc.USE,))
    _delivered(w, result)
    assert len(gm.asked()) == 1 and "Relentless Endurance" in gm.asked()[0]
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert (oska.hit_points.current, _uses(oska)) == (1, 1)


@pytest.mark.parametrize(
    ("current", "left", "asked"),
    [(25, 25 - 6 - 6, 0), (10, 1, 1)],
    ids=["sum-leaves-her-standing", "second-hit-drops-her"],
)
def test_a_multiattack_on_a_companion_is_summed_not_refused(
    opened: Any, faces: list[int], current: int, left: int, asked: int  # noqa: F811
) -> None:
    """The Brown Bear's Bite and Claw (6 each on 3s) in one Turn. Before G1
    the Claw refused as needing a later Turn (``relentless_targets``); now
    both land, and a drop asks the GameMaster once."""
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=current)
    bear = _foe(w, BEAR, "Brown Bear", 34)
    result, gm = _strikes(w, bear, sheet, "Bite", "Claw", choices=(orc.USE,) * asked)
    _delivered(w, result)
    assert len(gm.asked()) == asked
    assert party._sheet(w, sheet).state.hit_points.current == left  # noqa: SLF001


# -- The other changed routes: a save effect, a Deflect redirect ----------------

WYRMLING = "monsters.black_dragons.black_dragon_wyrmling"


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_breath_weapon_drop_asks_the_gamemaster(
    opened: Any, faces: list[int], visibility: str  # noqa: F811
) -> None:
    """``creature_effects``: the Wyrmling's Acid Breath (5d8, 15 on 3s) on
    Oska at 10 Hit Points, whose Dexterity save fails. Before G1 its bound
    (40) refused before any die; now the drop asks the GameMaster."""
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=10)
    dragon = _foe(w, WYRMLING, "Wyrmling", 33)
    breath = {
        "check_label": "Acid Breath",
        "subsystem_tag": "breath",
        "visibility": visibility,
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": {"kind": "creature", "subject_id": str(dragon.subject_id)},
            "entry": "Acid Breath",
            "targets": [{"kind": "character", "subject_id": str(sheet)}],
            "auras_in_range": [],
        },
    }
    gm = _Choices(
        [_edge("begin_turn", dragon), breath, _edge("end_turn", dragon)], orc.USE
    )
    party._provide(w, gm)  # noqa: SLF001
    faces[:] = [1, 1]  # her save (Danger Sense: Advantage) fails
    _delivered(w, w.rig.turn("The wyrmling breathes."))
    asked = gm.asked()
    assert len(asked) == 1 and "Relentless Endurance" in asked[0], asked
    assert w.sequences.current(w.rig.story_id) is None
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert (oska.hit_points.current, _uses(oska)) == (1, 1)


def _monk(index: Any) -> Any:
    from tests.services.dnd5e_state.builders import legal_character

    state = legal_character(
        index, "classes.monk", 3, subclass="classes.monk.warrior_of_the_open_hand"
    )
    hp = state.hit_points.model_copy(update={"current": 20, "maximum": 20})
    return state.model_copy(update={"hit_points": hp})


def test_a_deflect_redirect_that_drops_the_companion_asks_the_gamemaster(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """``hit_defense``: the hero's Deflect Attacks covers the wolf's Bite and
    redirects it at Oska (4 Hit Points), whose Dexterity save fails: two d6
    (3 each) + Dexterity drop her. Before G1 the redirect's preflight refused
    her; now the player's Reaction is theirs and Oska's use the GameMaster's,
    asked by the delivery Turn after the player's answers (15b-44)."""
    from tests.pipeline.orchestrator.test_m2_hit_defense_turn import _answer, _resume

    w = opened(_monk, selected_index())
    sheet = _oska(w)
    bite = _bite(w, w.rig.sheet.sheet_id, "shown")
    bite["hit_defense"] = {
        "sees_attacker": True,
        "redirect_within": [{"kind": "character", "subject_id": str(sheet)}],
    }
    gm = _Choices([_edge("begin_turn", w.foe), bite, _edge("end_turn", w.foe)], orc.USE)
    party._provide(w, gm)  # noqa: SLF001
    # The delivery Turn's question: the real ``ask_reaction`` on the story's
    # provider binding, answered by the same scripted GameMaster.
    w.adjudication.ask_reaction = w.adjudication.service.ask_reaction
    binding = w.rig.orch._provider_resolver.resolve_for_turn(  # noqa: SLF001
        None, None
    ).adapter
    monkeypatch.setattr(type(binding), "call", lambda _self, request: gm.call(request))
    faces[:] = [15, 2, 2]  # the Bite hits; Oska's save (Advantage) fails
    _delivered(w, w.rig.turn("The wolf lunges at me."))
    assert gm.asked() == []  # nothing of Oska's before the player answers
    _answer(w, f"take:{hit_defense.DEFLECT_ATTACKS}")  # the player's own
    _, ready = _answer(w, "redirect:0")
    _delivered(w, _resume(w, ready.sequence_id))
    asked = gm.asked()
    assert len(asked) == 1 and "Relentless Endurance" in asked[0], asked
    assert w.sequences.current(w.rig.story_id) is None
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert (oska.hit_points.current, _uses(oska)) == (1, 1)


# -- A companion the GameMaster bound as a monster ------------------------------


def _bound_as_monster(w: Any, sheet: Any) -> None:
    """The bind as the GameMaster records "monster" (``companions.treatment_of``:
    no treat-as-character exception), in place of the rig's "character"."""
    import sqlalchemy as sa

    from afterworlds.persistence.orm.dnd5e_state import RpgCompanionEventORM

    with w.rig.session_factory() as s:
        row = s.scalars(
            sa.select(RpgCompanionEventORM).where(
                RpgCompanionEventORM.sheet_id == str(sheet)
            )
        ).one()
        row.payload = {**row.payload, "zero_hit_point_treatment": "monster"}
        s.commit()


@pytest.mark.parametrize("critical", [False, True], ids=["ordinary", "drops-her"])
def test_a_monster_treated_orc_companion_dies_outright_unasked(
    opened: Any, faces: list[int], critical: bool  # noqa: F811
) -> None:
    """Monster Death is Instant Death (``playing-the-game.md``:1209-1215), and
    the trait excludes being killed outright (``character-origins.md``:323):
    no pre-die hold, no offer. Both hits refused before G1's correction."""
    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=25)
    _bound_as_monster(w, sheet)
    ogre = _foe(w, OGRE, "Ogre", 68)
    faces[:] = [20 if critical else 15]
    if critical:
        w.others[:] = [8, 8, 8, 8]
    result, gm = _strikes(w, ogre, sheet, "Greatclub", choices=())
    _delivered(w, result)
    assert gm.asked() == []
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert oska.hit_points.current == (0 if critical else 15)
    assert oska.death_state.dead is critical
    assert _uses(oska) is None  # nothing offered or spent


# -- After the drop: Long Rest and a failed delivery's retry --------------------


def test_a_long_rest_restores_the_companions_use(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from tests.pipeline.orchestrator.test_m2_recovery_turns import _op
    from tests.pipeline.orchestrator.test_rage_turn import _SLEPT, HOUR

    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=25)
    ogre = _foe(w, OGRE, "Ogre", 68)
    faces[:] = [20]
    w.others[:] = [8, 8, 8, 8]
    _delivered(w, _strikes(w, ogre, sheet, "Greatclub", choices=(orc.USE,))[0])
    assert _uses(party._sheet(w, sheet).state) == 1  # noqa: SLF001
    me = {"kind": "character", "subject_id": str(sheet)}
    start = _Choices(
        [
            party._as(_op("rest", subject=me, rest_step="start", rest="long"), sheet)
        ]  # noqa: SLF001
    )
    party._provide(w, start)  # noqa: SLF001
    _delivered(w, w.rig.turn("Oska sleeps."))
    episode = party._sheet(w, sheet).state.rest_anchors.episode  # noqa: SLF001
    finish = _op(
        "rest",
        subject=me,
        rest_step="finish",
        attestation={
            "instance_id": f"{episode.instance_id}.1",
            "elapsed_seconds": 8 * HOUR,
        },
        rest_activity=_SLEPT,
    )
    # Unstated, its optional Weapon Mastery change is the GameMaster's to
    # answer (K-06), never the player's: refused before anything changes.
    before = party._sheet(w, sheet)  # noqa: SLF001
    party._provide(w, _Choices([party._as(finish, sheet)]))  # noqa: SLF001
    unstated = w.rig.turn("Morning?")
    assert unstated.disposition is PipelineDisposition.PIPELINE_ERROR
    told = unstated.pipeline_error_summary or ""
    assert "the GameMaster decides about this Long Rest's optional changes" in told
    assert "ask the player" not in told, told
    after = party._sheet(w, sheet)  # noqa: SLF001
    assert (after.revision, after.state) == (before.revision, before.state)
    finish["rest_options"] = "decline"  # the GameMaster's answer
    party._provide(w, _Choices([party._as(finish, sheet)]))  # noqa: SLF001
    _delivered(w, w.rig.turn("Morning."))
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert _uses(oska) == 0
    assert oska.hit_points.current == oska.hit_points.maximum == 25


def test_a_failed_delivery_writes_nothing_and_the_retry_spends_once(
    opened: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    from tests.pipeline.orchestrator import test_spatial_turn as spatial

    w = opened(_WIZARD, selected_index())
    sheet = _oska(w, current=25)
    ogre = _foe(w, OGRE, "Ogre", 68)
    before = party._sheet(w, sheet)  # noqa: SLF001
    real = spatial._Writer.write  # noqa: SLF001

    def fail(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("writer unavailable")

    monkeypatch.setattr(spatial._Writer, "write", fail)  # noqa: SLF001
    faces[:] = [20]
    w.others[:] = [8, 8, 8, 8]
    blocked, gm = _strikes(w, ogre, sheet, "Greatclub", choices=(orc.USE,))
    assert blocked.disposition is not PipelineDisposition.DELIVERED
    assert len(gm.asked()) == 1
    after = party._sheet(w, sheet)  # noqa: SLF001
    assert (after.revision, after.state) == (before.revision, before.state)
    monkeypatch.setattr(spatial._Writer, "write", real)  # noqa: SLF001
    faces[:] = [20]
    w.others[:] = [8, 8, 8, 8]
    done, gm = _strikes(w, ogre, sheet, "Greatclub", choices=(orc.USE,))
    _delivered(w, done)
    assert len(gm.asked()) == 1
    oska = party._sheet(w, sheet).state  # noqa: SLF001
    assert (oska.hit_points.current, _uses(oska)) == (1, 1)


# -- Who may be asked (no Turn) -------------------------------------------------


def _as_companion(subject: str = "character", exception: str | None = None) -> Any:
    return dataclasses.replace(
        _orc(4, index=selected_index()),
        zero_hit_point_treatment=ZeroHitPointTreatment(
            subject=subject, gamemaster_exception=exception  # type: ignore[arg-type]
        ),
    )


def test_only_an_askable_character_treated_companion_is_the_gamemasters() -> None:
    assert orc.gm_asks(_as_companion())
    # The GameMaster's treat-as-character exception keeps the trait.
    assert orc.gm_asks(_as_companion("monster", "treat_as_character"))
    # An unregistered sheet: the pre-die hold stands (test_non_acting_orc_turn).
    unregistered = _orc(4, index=selected_index())
    assert orc.holds(unregistered) and not orc.gm_asks(unregistered)
    assert orc.judged_on_hit_points(unregistered, offered=False)
    # Bound as a monster: it dies outright at 0, so nothing holds or offers.
    monster = _as_companion("monster")
    assert not orc.holds(monster) and not orc.gm_asks(monster)
    assert not orc.judged_on_hit_points(monster, offered=False)
    assert not orc.unanswered(monster, offered=False)
    with steps.deciding(False):  # a Turn that cannot ask the GameMaster
        assert not orc.gm_asks(_as_companion())
        assert orc.judged_on_hit_points(_as_companion(), offered=True)


def test_relentless_targets_sums_a_companion_no_gamemaster_can_answer() -> None:
    """The interrupted-move case (``service.py`` reads ``relentless_targets``
    under ``deciding(decisions and not interrupted)``): where the GameMaster
    can't be asked, a later operation is judged on what earlier ones leave."""
    from uuid import uuid4

    from afterworlds.models.rpg import RollProposal
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    companion = _as_companion()
    hero = _orc(20, index=selected_index())
    proposal = RollProposal.model_validate(
        {
            "check_label": "Bite",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "creature_attack",
            "creature_attack": {
                "attacker": {"kind": "creature", "subject_id": str(uuid4())},
                "entry": "Bite",
                "target": {
                    "kind": "character",
                    "subject_id": str(companion.subject_id),
                },
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "allies_within_5_feet_of_target": [],
            },
        }
    )
    key = ("character", str(companion.subject_id))
    adapter = D20RulesSystemAdapter()
    assert adapter.relentless_targets(proposal, hero, {key: companion}) == set()
    with steps.deciding(False):
        assert adapter.relentless_targets(proposal, hero, {key: companion}) == {key}
