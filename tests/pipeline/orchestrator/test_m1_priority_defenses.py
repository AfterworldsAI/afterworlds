"""#231 M1 priority defenses on production paths (CRD Issue 15d).

Closes evidence gaps the M1 playtest crosswalk lists (review-15d-m1/
m1-playtest/README.md section 2), test-only: Shadowy Form by light and its
Psychic/Radiant exception, Defensive Tactics on a real attempted attack,
Goliath ancestries, the Monk's Unarmored Defense against a Shield, Stroke of
Luck. Turn tests reuse the m1-contributor rig (``test_m1_contributor_turns``):
the orchestrator and the real adjudication pass on the selected release. In
that rig the character's held items are supplied by the test's subject
reader, not read from holdings, and creatures are never stored, so a
control that would write a creature is a forced miss; a test that can only
show a refusal says it is preflight-only. Armor changed between moves is
proved on the product app (``test_armor_speed_on_published_release``).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import (
    DamageResponseKind,
    DamageType,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import defense, species_traits
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.spatial_turn import MOVE_REFUSED
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _club_attack,
    _faces,
    _foe,
    _me,
    _Pass,
    _refused_before_any_die,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge, _json
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    _hp,
    _Prepares,
    _stored,
    _turned,
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_weapon_attacks import CLUB, DAGGER, _creature, _wielded
from tests.rpg_characters import srd_character

NIGHT_SPIRIT = "feats.boon_of_the_night_spirit"
SHIELD = _wielded("equipment.armor.shield")
LEATHER = _wielded("equipment.armor.leather_armor")


def _rig(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    holder: TurnCharacter,
    foe: TurnCreature,
    items: tuple[Any, ...] = (CLUB,),
) -> tuple[spatial._Rig, _Pass]:
    """The m1-contributor rig around a prebuilt *holder* holding *items*."""
    monkeypatch.setattr(spatial, "srd_character", lambda: holder)
    adjudication = _Pass(session_factory, foe, items)
    rig = spatial._make_rig(session_factory, adjudication=adjudication)
    adjudication.sheet = rig.sheet
    return rig, adjudication


def _delivered(
    rig: spatial._Rig, adjudication: _Pass, proposals: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """A delivered Turn whose dice were drawn; its audited provenance."""
    adjudication.rolls, adjudication.raised = proposals, []
    result = rig.turn("I act.")
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    assert adjudication.dice is not None
    assert adjudication.dice.roll.call_args_list != []
    return [json.loads(r.modifiers_json) for r in spatial._audit_rows(rig)]


def _foes_turn(
    rig: spatial._Rig, foe: TurnCreature, entry: str, **facts: Any
) -> list[dict[str, Any]]:
    hit = _json(_bite(foe, rig.sheet, entry=entry, **facts))
    return [_edge("begin_turn", _foe(foe)), hit, _edge("end_turn", _foe(foe))]


def _hit(audited: list[dict[str, Any]]) -> dict[str, Any]:
    [damaged] = [p for p in audited if p.get("damage")]
    [hit] = damaged["damage"]
    return dict(hit)


# -- Shadowy Form (feats.md, Boon of the Night Spirit) ----------------------


def _night_spirit() -> TurnCharacter:
    """A Wizard 19 holding Boon of the Night Spirit through its Epic Boon, the
    Boon's own +1 (feats.md:169) recorded on Charisma, which nothing here reads."""
    return _character(
        {
            "cls": "classes.wizard",
            "level": 19,
            "feat": NIGHT_SPIRIT,
            "feat_source": ["classes.wizard.epic_boon", "epic_boon"],
            "increase": "charisma",
        }
    )


@pytest.mark.parametrize(
    ("creature", "entry", "light", "dealt", "taken"),
    [
        # Mace: 1d6 + 2 Bludgeoning (3) plus 1d4 Radiant (2).
        pytest.param("priests.priest_acolyte", "Mace", "dim", 5, 3, id="mace-dim"),
        pytest.param(
            "priests.priest_acolyte", "Mace", "bright", 5, 5, id="mace-bright"
        ),
        # Bone Cudgel: 1d6 + 3 Bludgeoning (4) plus 1d4 Psychic (2).
        pytest.param("grimlock.grimlock", "Bone Cudgel", "dim", 6, 4, id="cudgel-dim"),
        pytest.param(
            "grimlock.grimlock", "Bone Cudgel", "bright", 6, 6, id="cudgel-bright"
        ),
    ],
)
def test_shadowy_form_halves_by_light_but_never_psychic_or_radiant(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    creature: str,
    entry: str,
    light: str,
    dealt: int,
    taken: int,
) -> None:
    """Delivered Turns: in Dim Light the Bludgeoning part is halved (3 -> 1,
    4 -> 2) and the Radiant or Psychic part stays whole (the source's
    exception); in Bright Light nothing is halved. The sheet (7 Hit Points)
    loses exactly what is audited."""
    _faces(monkeypatch, {"d20": 15, "d6": 1, "d4": 2})
    foe = _creature(f"monsters.{creature}", hp=30)
    rig, adjudication = _rig(session_factory, monkeypatch, _night_spirit(), foe)
    try:
        before = _stored(rig).stored.state.hit_points
        assert before is not None
        hit = _hit(
            _delivered(
                rig, adjudication, _foes_turn(rig, foe, entry, target_light=light)
            )
        )
        assert (hit["rolled"], hit["taken"]) == (dealt, taken), hit
        after = _stored(rig).stored.state.hit_points
        assert after is not None and after.current == before.current - taken > 0
    finally:
        rig.orch.close()


def test_an_attack_in_darkness_is_judged_by_sight_before_shadowy_form(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With vision typed (C28+) Darkness is judged on each side's senses, not
    masked: C29 prints the Priest Acolyte no sense, so the Night Spirit in
    Darkness is computed unseen (Disadvantage) and the Turn is delivered,
    no distance needed. Without typed vision the sight guard still refuses
    (attack tests); a sense's range needing the distance is the Grimlock's
    case (``test_m1_integrated_masks``)."""
    _faces(monkeypatch, {"d20": 15, "d6": 1, "d4": 2})
    foe = _creature("monsters.priests.priest_acolyte", hp=30)
    rig, adjudication = _rig(session_factory, monkeypatch, _night_spirit(), foe)
    try:
        audited = _delivered(
            rig, adjudication, _foes_turn(rig, foe, "Mace", target_light="darkness")
        )
        assert "play.combat/unseen_target" in json.dumps(audited)
    finally:
        rig.orch.close()


@pytest.mark.parametrize("light", ["darkness", "magical_darkness", None])
def test_shadowy_form_in_darkness_or_unstated_light_at_the_seam(
    light: str | None,
) -> None:
    """Seam assertion, not a Turn witness: in Darkness Necrotic is resisted
    and Psychic and Radiant are not; with no light stated, Necrotic (where
    the light is material) refuses and Psychic or Radiant (immaterial)
    does not."""
    holder = _night_spirit()
    for excepted in (DamageType.PSYCHIC, DamageType.RADIANT):
        assert defense.damage_responses(holder, excepted, light) == ()
    if light is None:
        with pytest.raises(AdjudicationRefusal, match="light here is not"):
            defense.damage_responses(holder, DamageType.NECROTIC, light)
    else:
        assert defense.damage_responses(holder, DamageType.NECROTIC, light) == (
            DamageResponseKind.RESISTANCE,
        )


def test_a_breath_with_no_light_refuses_on_a_night_spirit_before_any_die(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preflight-only proof (a refusal; no delivered control here): a save
    effect carries no light, so Acid Breath on the Night Spirit (Acid is not
    excepted, so the light is material) fails the Turn closed before its save
    die, naming Shadowy Form, with nothing written. This rig never stores
    the dragon, so a boonless breath cannot commit here; the live
    no-light control is the delivered pit fall below
    (``test_a_pit_fall_with_no_light_on_a_night_spirit[False]``)."""
    from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling

    dragon = _wyrmling()
    rig, adjudication = _rig(session_factory, monkeypatch, _night_spirit(), dragon)
    try:
        breath = _json(_breath(dragon, rig.sheet))
        _refused_before_any_die(
            rig,
            adjudication,
            [
                _edge("begin_turn", _foe(dragon)),
                breath,
                _edge("end_turn", _foe(dragon)),
            ],
            "shadowy_form",
        )
    finally:
        rig.orch.close()


@pytest.mark.parametrize("boon", [True, False])
def test_a_pit_fall_with_no_light_on_a_night_spirit(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    rolled: list[str],  # noqa: F811 (the imported fixture)
    boon: bool,
) -> None:
    """A move into the mill yard's hidden pit: a fall carries no light, and
    its Bludgeoning is not excepted. With the boon the Turn fails closed
    before the fall's die, naming no hidden pit: no die, sequence, map
    revision, sheet change or audit row. Without it the same fall rolls and
    lands."""
    holder = (
        _night_spirit() if boon else _character({"cls": "classes.wizard", "level": 19})
    )
    for rig, sequences in _turned(session_factory, monkeypatch, _Prepares(), holder):
        before, hp = rig.revisions(), _hp(_stored(rig))
        result = rig.turn("I walk over to the mill door.")
        if boon:
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            summary = result.pipeline_error_summary or ""
            assert MOVE_REFUSED in summary and "pit" not in summary
            assert sequences.current(rig.story_id) is None
            assert rig.revisions() == before
            assert _hp(_stored(rig)) == hp
            assert spatial._audit_rows(rig) == []
            assert rolled == []
        else:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert rolled != [] and _hp(_stored(rig)) < hp


# -- Defensive Tactics (classes.md:6756), on a real attempted attack -------


@pytest.mark.parametrize(("level", "refused"), [(7, True), (6, False)])
def test_a_scimitar_against_a_hunter_and_defensive_tactics(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, level: int, refused: bool
) -> None:
    """A Goblin Warrior's Scimitar against a Hunter Ranger: at 7 (Defensive
    Tactics gained) the Turn fails closed before any die, naming it, with
    nothing written; at 6 the same attack rolls and lands."""
    _faces(monkeypatch, {"d20": 15, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    hunter = _character(
        {
            "cls": "classes.ranger",
            "level": level,
            "sub": "classes.ranger.hunter",
            "species": "human",
        }
    )
    rig, adjudication = _rig(session_factory, monkeypatch, hunter, goblin)
    try:
        proposals = _foes_turn(rig, goblin, "Scimitar")
        if refused:
            _refused_before_any_die(rig, adjudication, proposals, "defensive_tactics")
            return
        hp = _stored(rig).stored.state.hit_points
        hit = _hit(_delivered(rig, adjudication, proposals))
        after = _stored(rig).stored.state.hit_points
        assert hp is not None and after is not None
        assert after.current == hp.current - hit["taken"] < hp.current
    finally:
        rig.orch.close()


# -- Goliath Giant Ancestry (character-origins.md:263-273) -----------------


def _goliath(ancestry: str | None) -> TurnCharacter:
    """A Goliath Wizard 3; *ancestry* ``None``: no Giant Ancestry recorded."""
    spec: dict[str, Any] = {"cls": "classes.wizard", "level": 3, "species": "goliath"}
    if ancestry is not None:
        spec["choose"] = ["giant_ancestry", ancestry]
    return _character(spec)


def _held_untyped(
    monkeypatch: pytest.MonkeyPatch,
    rig: spatial._Rig,
    adjudication: _Pass,
    proposals: list[dict[str, Any]],
    names: str,
) -> None:
    """On a release leaving the Giant Ancestry benefits untyped (C27), the
    Turn fails closed before any die naming *names*, writing nothing, so the
    same rig then plays the selected release."""
    with monkeypatch.context() as untyped:
        untyped.setattr(species_traits, "benefit", lambda subject: None)
        _refused_before_any_die(rig, adjudication, proposals, names)


@pytest.mark.parametrize(
    ("ancestry", "refused"),
    [
        # Typed on the selected release, each is asked after the damage die,
        # which this rig (no decision route) cannot ask: still held pre-die.
        pytest.param("stone_giant", "character_origins.goliath", id="stone-endurance"),
        pytest.param("storm_giant", "Storm's Thunder", id="storm-thunder"),
        pytest.param(None, "giant_ancestry", id="unrecorded"),
        pytest.param("cloud_giant", None, id="cloud-jaunt"),
        pytest.param("fire_giant", None, id="fire-burn"),
        pytest.param("frost_giant", None, id="frost-chill"),
        pytest.param("hill_giant", None, id="hill-tumble"),
    ],
)
def test_a_scimitar_against_a_goliath_by_ancestry(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    ancestry: str | None,
    refused: str | None,
) -> None:
    """Taking a hit: Stone's Endurance (reduce the damage) and Storm's
    Thunder (a Reaction to it) are typed on the selected release but answer
    after the damage die, so with no decision route the Turn fails closed
    before any die naming the answering feature; where untyped, naming
    giant_ancestry, as with no ancestry recorded (it could be Stone). Cloud,
    Fire, Frost and Hill change no damage taken, so the same hit lands."""
    _faces(monkeypatch, {"d20": 15, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    rig, adjudication = _rig(session_factory, monkeypatch, _goliath(ancestry), goblin)
    try:
        proposals = _foes_turn(rig, goblin, "Scimitar")
        if ancestry in ("stone_giant", "storm_giant"):
            _held_untyped(monkeypatch, rig, adjudication, proposals, "giant_ancestry")
        if refused is not None:
            _refused_before_any_die(rig, adjudication, proposals, refused)
            return
        assert _hit(_delivered(rig, adjudication, proposals))["taken"] > 0
    finally:
        rig.orch.close()


@pytest.mark.parametrize(
    ("ancestry", "refused"),
    [
        pytest.param("fire_giant", False, id="fire-burn"),
        pytest.param("frost_giant", False, id="frost-chill"),
        pytest.param("hill_giant", False, id="hill-tumble"),
        pytest.param(None, True, id="unrecorded"),
        pytest.param("cloud_giant", False, id="cloud-jaunt"),
        pytest.param("stone_giant", False, id="stone-endurance"),
        pytest.param("storm_giant", False, id="storm-thunder"),
    ],
)
def test_a_goliaths_club_attack_by_ancestry(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    ancestry: str | None,
    refused: bool,
) -> None:
    """Attacking: Fire's Burn, Frost's Chill and Hill's Tumble act on a hit;
    typed on the selected release (``species_traits.hit_rider``), the Club
    attack rolls, and where untyped it fails closed before any die naming
    the Goliath, as with no ancestry recorded. Cloud, Stone and Storm change
    no attack the Goliath makes, so it rolls. Each roll is a 2: a miss, so
    the unstored goblin is not written."""
    _faces(monkeypatch, {"d20": 2})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    rig, adjudication = _rig(session_factory, monkeypatch, _goliath(ancestry), goblin)
    try:
        proposals = [_edge("begin_turn", _me(rig)), _club_attack(goblin)]
        if ancestry in ("fire_giant", "frost_giant", "hill_giant"):
            _held_untyped(
                monkeypatch, rig, adjudication, proposals, "character_origins.goliath"
            )
        if refused:
            _refused_before_any_die(
                rig, adjudication, proposals, "character_origins.goliath"
            )
            return
        audited = _delivered(rig, adjudication, proposals)
        assert any(p.get("hit") is False for p in audited), audited
    finally:
        rig.orch.close()


# -- Monk Unarmored Defense (classes.md:5072) against armor and a Shield ---


@pytest.mark.parametrize(
    ("level", "items", "ac"),
    [
        pytest.param(2, (), 15, id="unarmored"),  # 10 + Dex 2 + Wis 3
        # 10 + Dex 2; no Shield training, so no +2 (defense.py's training gate).
        pytest.param(2, (SHIELD,), 12, id="shield"),
        pytest.param(2, (LEATHER,), 13, id="leather"),  # 11 + Dex 2
        # From Monk 3, Deflect Attacks (untyped) is the first refusal and
        # masks the Armor Class read: named, nothing written.
        pytest.param(3, (), None, id="monk-3-deflect-attacks-masks"),
    ],
)
def test_a_scimitar_reads_a_monks_armor_class(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    level: int,
    items: tuple[Any, ...],
    ac: int | None,
) -> None:
    """A Monk 2 (Dexterity 14, Wisdom 16) recording Unarmored Defense as its
    base: unarmored, the goblin's Scimitar (14) misses AC 15; behind a Shield
    or in Leather the feature is inert and the ordinary base applies, and the
    same roll hits. Each Turn is delivered with the audited Armor Class."""
    _faces(monkeypatch, {"d20": 10, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    base = _character({"cls": "classes.monk", "level": level, "species": "human"})
    scores = base.stored.state.ability_scores
    assert scores is not None
    monk = srd_character(
        base.stored.state.model_copy(
            update={
                "ability_scores": scores.model_copy(
                    update={"dexterity": 14, "wisdom": 16}
                ),
                "base_armor_class": validation.base_armor_class_of(
                    "monk_unarmored_defense"
                ),
            }
        ),
        index=base.index,
    )
    rig, adjudication = _rig(session_factory, monkeypatch, monk, goblin, items)
    try:
        proposals = _foes_turn(rig, goblin, "Scimitar")
        if ac is None:
            _refused_before_any_die(
                rig, adjudication, proposals, "classes.monk.deflect_attacks"
            )
            return
        audited = _delivered(rig, adjudication, proposals)
        [attack] = [p for p in audited if "target_ac" in p]
        assert attack["target_ac"] == ac, attack
        assert attack["hit"] is (ac <= 14)  # the Scimitar totals 14
    finally:
        rig.orch.close()


# -- Stroke of Luck (classes.md:7050), a result replacement -----------------


@pytest.mark.parametrize(
    ("level", "weapon", "names"),
    [
        pytest.param(20, CLUB, "stroke_of_luck", id="rogue-20-club"),
        # A Finesse Dagger: Sneak Attack does not mask it on this path.
        pytest.param(20, DAGGER, "stroke_of_luck", id="rogue-20-dagger"),
        pytest.param(19, CLUB, None, id="rogue-19-club"),
    ],
)
def test_a_rogues_attack_and_stroke_of_luck(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    level: int,
    weapon: Any,
    names: str | None,
) -> None:
    """A Rogue 20 could turn a failed attack roll into a 20; no sheet records
    its use, so its Club attack fails closed before any die naming it. With
    a Dagger, where Sneak Attack could apply, Stroke of Luck is still the
    refusal named (the attack guard sets Sneak Attack aside), so Sneak Attack
    does not mask its omission here. A Rogue 19 (not yet gained) rolls the
    same Club attack (a 2: a miss)."""
    _faces(monkeypatch, {"d20": 2})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    rogue = _character({"cls": "classes.rogue", "level": level, "species": "human"})
    rig, adjudication = _rig(session_factory, monkeypatch, rogue, goblin, (weapon,))
    try:
        proposals = [_edge("begin_turn", _me(rig)), _club_attack(goblin, weapon)]
        if names is not None:
            _refused_before_any_die(rig, adjudication, proposals, names)
            return
        audited = _delivered(rig, adjudication, proposals)
        assert any(p.get("hit") is False for p in audited), audited
    finally:
        rig.orch.close()


# Armor changed between moves: the live product-app regressions are in
# tests/ingestion/mechanical/test_armor_speed_on_published_release.py.
