"""CRD Issue 15d (#231 M2): the Paladin's Channel Divinity on delivered Turns.

Divine Sense and the Oath of Devotion's Sacred Weapon through the
orchestrator, the real adjudication pass and the real action-resolution
sequence (``test_reroll_turn._world``), each sheet read back from the store,
for the hero (the Sojourner's choices) and a GameMaster-run classed companion
(the GameMaster's). Uses, the Bonus Action, durations, endings and a rest's
regain; the attack bonus and the per-hit damage type; only the sensed
creature types disclosed.

Authority: the selected C28 release, which types these rules itself (schema
40), exactly as the reviewed candidate (:mod:`tests.pipeline.rpg.c28_paladin`).
With a fact removed or reshaped in memory each refuses by name before any
die.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureDetectionFact,
    DamageType,
    DieSize,
    ImbuedWeaponFact,
)
from afterworlds.mapper import fixture
from afterworlds.mapper import store as map_store
from afterworlds.mapper.models import Token
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    HitPoints,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import channel_divinity
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from tests.pipeline.orchestrator import test_companion_turn as party
from tests.pipeline.orchestrator import test_reroll_turn as reroll
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m2_companion_recovery_turns import _Choices
from tests.pipeline.orchestrator.test_m2_recovery_turns import (  # noqa: F401
    _CALM,
    _bonus_used,
    _counter,
    _op,
    _pending,
    _records,
    _rest_instance,
    faces,
    opened,
)
from tests.pipeline.orchestrator.test_reroll_turn import (
    _club,
    _delivered,
    _edge,
    _ref,
    _World,
)
from tests.pipeline.rpg.c28_paladin import (
    CONSUMED_SHA256,
    consumed_digest,
    mismatches,
)
from tests.pipeline.rpg.c28_selected import overridden, typed, without
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character

COUNTER = "classes.paladin:channel_divinity"
DEVOTION = "classes.paladin.oath_of_devotion"


@pytest.fixture(scope="module")
def candidate() -> Any:
    """The selected C28 release: it types the Paladin's rules itself."""
    return selected_index()


def _paladin(charisma: int = 10, expended: int = 0) -> Any:
    def build(index: AuthorityIndex) -> Any:
        state = legal_character(
            index, "classes.paladin", 3, subclass=DEVOTION, hit_die=DieSize.D10
        )
        scores = state.ability_scores.model_copy(update={"charisma": charisma})
        counters = tuple(
            (
                c.model_copy(update={"expended": expended})
                if c.counter_id == COUNTER
                else c
            )
            for c in state.usage_counters or ()
        )
        return state.model_copy(
            update={"ability_scores": scores, "usage_counters": counters}
        )

    return build


def _ghast(world: _World, index: Any) -> UUID:
    ghast = CreatureState(
        template_record_key="monsters.ghast.ghast",
        hit_points=HitPoints(current=36, maximum=36, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    with world.rig.session_factory() as s:
        made = state_store.create_creature(
            s, world.rig.story_id, "Ghast", ghast, index.binding, now="t"
        ).creature_id
        s.commit()
    return made


def _begin(world: _World) -> dict[str, Any]:
    # The ghast's Stench: the GameMaster states no aura covers the hero.
    return {**_edge("begin_turn", world.me), "auras_in_range": []}


def _sense(
    world: _World,
    *within: UUID,
    step: str = "start",
    hallowed: list[list[str]] | None = None,
) -> dict[str, Any]:
    return _op(
        "channel_divinity",
        channel_divinity={
            "effect": "divine_sense",
            "step": step,
            "within_range": [
                {"kind": "creature", "subject_id": str(c)} for c in within
            ],
            "hallowed": hallowed or [],
        },
    )


def _sacred(world: _World, **fields: Any) -> dict[str, Any]:
    roll = _club(world, fields.pop("visibility", "shown"))
    roll["weapon_attack"] = {**roll["weapon_attack"], **fields}
    return roll


def _attack(world: _World, sequence_id: UUID) -> dict[str, Any]:
    """The weapon attack's record in a paused-and-resumed sequence."""
    [found] = [
        m
        for r in reroll._records(world, sequence_id)  # noqa: SLF001
        if (m := json.loads(r["modifiers_json"])).get("operation") == "weapon_attack"
    ]
    return found  # type: ignore[no-any-return]


def _effects(state: Any, feature: tuple[str, str]) -> list[Any]:
    return [
        e
        for e in state.active_effects or ()
        if (e.source.record_key, e.source.component_key) == feature
    ]


def test_the_consumed_candidate_rows_are_pinned_and_selected_as_reviewed() -> None:
    assert consumed_digest() == CONSUMED_SHA256
    assert mismatches(selected_index()) == []


# ---------------------------------------------------------------------------
# Divine Sense
# ---------------------------------------------------------------------------


def test_divine_sense_spends_a_use_and_discloses_only_the_sensed_types(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_paladin())
    ghast = _ghast(world, candidate)
    world.adjudication.rolls = [
        _begin(world),
        _sense(world, ghast, world.wolf),
    ]
    result = _delivered(world.rig.turn("I open my awareness."))
    state = world.state()  # reloaded from the store
    assert _counter(world, COUNTER).expended == 1
    assert _bonus_used(world) == 1
    [effect] = _effects(state, channel_divinity.DIVINE_SENSE)
    assert effect.elapsed_seconds == 0 and effect.ends.amount == 10
    [record] = _records(world, "channel_divinity")
    # The Undead ghast with its type; the wolf (a Beast) not recorded at all.
    assert record["detected"] == [
        {
            "subject": {"kind": "creature", "subject_id": str(ghast)},
            "creature_type": "undead",
        }
    ]
    assert str(world.wolf) not in json.dumps(record)
    assert channel_divinity.label(record) == "Divine Sense: 1 Undead"
    assert str(ghast) not in (result.delivered_output or "")
    assert world.drawn == []
    # While it stands: re-read at no cost, nothing spent.
    world.adjudication.rolls = [_sense(world, ghast, step="detect")]
    _delivered(world.rig.turn("Is it still there?"))
    assert _counter(world, COUNTER).expended == 1 and _bonus_used(world) == 1


def test_divine_sense_with_no_use_left_refuses_and_spends_nothing(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_paladin(expended=2))
    ghast = _ghast(world, candidate)
    world.adjudication.rolls = [_begin(world), _sense(world, ghast)]
    refused = world.rig.turn("I open my awareness.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "no use of Channel Divinity is left" in (
        refused.pipeline_error_summary or ""
    )
    state = world.state()
    assert _counter(world, COUNTER).expended == 2
    assert not _effects(state, channel_divinity.DIVINE_SENSE)


def test_divine_sense_ends_at_its_span_and_a_short_rest_regains_one_use(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_paladin())
    ghast = _ghast(world, candidate)
    world.adjudication.rolls = [_begin(world), _sense(world, ghast)]
    _delivered(world.rig.turn("I open my awareness."))
    [effect] = _effects(world.state(), channel_divinity.DIVINE_SENSE)

    def attest(seconds: int) -> dict[str, Any]:
        return _op(
            "channel_divinity",
            channel_divinity={"effect": "divine_sense", "step": "elapsed"},
            attestation={"instance_id": effect.instance_id, "elapsed_seconds": seconds},
        )

    world.adjudication.rolls = [attest(300)]
    _delivered(world.rig.turn("Five minutes pass."))
    [half] = _effects(world.state(), channel_divinity.DIVINE_SENSE)
    assert half.elapsed_seconds == 300
    # Not ended at will.
    world.adjudication.rolls = [
        _op(
            "channel_divinity",
            channel_divinity={"effect": "divine_sense", "step": "end"},
        )
    ]
    assert world.rig.turn("Enough.").disposition is PipelineDisposition.PIPELINE_ERROR
    world.adjudication.rolls = [attest(600)]
    _delivered(world.rig.turn("Ten minutes pass."))
    assert not _effects(world.state(), channel_divinity.DIVINE_SENSE)
    assert channel_divinity.label(_records(world, "channel_divinity")[-1]) == (
        "Divine Sense ends"
    )
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _op("rest", check_label="Rest", rest_step="start", rest="short"),
    ]
    _delivered(world.rig.turn("We rest a while."))
    world.adjudication.rolls = [
        _op(
            "rest",
            check_label="Rest",
            rest_step="finish",
            hit_point_dice="decline",
            attestation={"instance_id": _rest_instance(world), "elapsed_seconds": 3600},
            **_CALM,
        )
    ]
    _delivered(world.rig.turn("An hour later."))
    assert _counter(world, COUNTER).expended == 0


def _untyped() -> AuthorityIndex:
    """The selected release less Divine Sense's detection and Sacred
    Weapon's imbuing, in memory (as C27)."""
    return without(
        without(
            selected_index(), *channel_divinity.DIVINE_SENSE, CreatureDetectionFact
        ),
        *channel_divinity.SACRED_WEAPON,
        ImbuedWeaponFact,
    )


def test_a_missing_or_reshaped_fact_refuses_by_name() -> None:
    from dataclasses import replace

    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    for feature in (channel_divinity.DIVINE_SENSE, channel_divinity.SACRED_WEAPON):
        with pytest.raises(AdjudicationRefusal, match="is not typed under this"):
            channel_divinity._terms(_untyped(), feature)  # noqa: SLF001
    [detection] = typed(
        selected_index(), *channel_divinity.DIVINE_SENSE, CreatureDetectionFact
    )
    reshaped = overridden(
        selected_index(),
        *channel_divinity.DIVINE_SENSE,
        replace(detection, lasts_minutes=0),
    )
    with pytest.raises(AdjudicationRefusal, match="typed in a shape not executed"):
        channel_divinity._terms(reshaped, channel_divinity.DIVINE_SENSE)  # noqa: SLF001


def test_without_its_typed_facts_channel_divinity_refuses_visibly(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_paladin(), index=_untyped())
    ghast = _ghast(world, _untyped())
    world.adjudication.rolls = [_begin(world), _sense(world, ghast)]
    refused = world.rig.turn("I open my awareness.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Divine Sense" in (refused.pipeline_error_summary or "")
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _sacred(world, sacred_weapon=True),
    ]
    refused = world.rig.turn("I swing my club at the wolf.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "Sacred Weapon" in (refused.pipeline_error_summary or "")
    assert world.drawn == [] and world.wolf_hp() == 40
    assert _counter(world, COUNTER).expended == 0


# ---------------------------------------------------------------------------
# Sacred Weapon
# ---------------------------------------------------------------------------


def test_sacred_weapon_adds_charisma_and_asks_the_type_on_each_hit(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_paladin(charisma=16))
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _sacred(world, sacred_weapon=True),
    ]
    _delivered(world.rig.turn("I imbue my club and strike the wolf."))
    asked = _pending(world)
    assert [o.option_id for o in asked.options] == ["normal_type", "radiant"]
    ready = world.answer("radiant")
    _delivered(world.resume(ready.sequence_id))
    state = world.state()
    assert _counter(world, COUNTER).expended == 1
    [effect] = _effects(state, channel_divinity.SACRED_WEAPON)
    [club] = world.adjudication.character().items
    assert effect.item_id == club.item_id and effect.ends.amount == 10
    record = _attack(world, ready.sequence_id)
    assert record["breakdown"]["sacred_weapon"] == 3
    assert record["sacred_weapon"]["damage_type"] == "radiant"
    assert record["sacred_weapon"]["light"] == {
        "bright_radius_ft": 20,
        "dim_beyond_ft": 20,
    }
    assert record["damage"]["taken"] > 0 and world.wolf_hp() < 40
    # The next turn: standing on the club, no use spent, asked again.
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _edge("begin_turn", world.me),
        _sacred(world),
    ]
    _delivered(world.rig.turn("Again."))
    ready = world.answer("normal_type")
    _delivered(world.resume(ready.sequence_id))
    later = _attack(world, ready.sequence_id)
    assert later["breakdown"]["sacred_weapon"] == 3
    assert later["sacred_weapon"]["result"] == "standing"
    assert later["sacred_weapon"]["damage_type"] == "bludgeoning"
    assert _counter(world, COUNTER).expended == 1


def test_sacred_weapon_on_a_ranged_weapon_or_outside_the_attack_action_refuses(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from uuid import uuid4

    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_paladin())
    hero = world.adjudication.character()
    base = dict(flag=True, item=uuid4(), thrown=False, hidden=False)
    with pytest.raises(AdjudicationRefusal, match="Melee weapon"):  # a longbow
        channel_divinity.for_attack(
            hero, melee_weapon=False, attack_action=True, **base  # type: ignore[arg-type]
        )
    with pytest.raises(AdjudicationRefusal, match="Attack action"):
        channel_divinity.for_attack(
            hero, melee_weapon=True, attack_action=False, **base  # type: ignore[arg-type]
        )
    assert _counter(world, COUNTER).expended == 0


def test_a_hidden_roll_asks_nothing_and_keeps_the_normal_type() -> None:
    # The hero's hidden melee attack is refused upstream (its knockout
    # offer); a hidden companion roll reaches here and asks nothing.
    imbued = channel_divinity.Imbued(1, DamageType.RADIANT, {}, (), {})

    class _Asks:
        def decide(self, *_a: Any) -> str:
            raise AssertionError("asked after a hidden roll's dice")

    kind, after = channel_divinity.choose_type(
        imbued, DamageType.BLUDGEONING, True, _Asks(), ("character", "x")
    )
    assert kind is DamageType.BLUDGEONING
    assert after.record["damage_type_choice"] == "not_asked"


def test_sacred_weapon_ends_at_will_and_is_refused_with_no_use_left(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_paladin(expended=1))
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _sacred(world, sacred_weapon=True),
    ]
    _delivered(world.rig.turn("I imbue my club."))
    _delivered(world.resume(world.answer("normal_type").sequence_id))
    assert _counter(world, COUNTER).expended == 2
    world.adjudication.rolls = [
        _op(
            "channel_divinity",
            channel_divinity={"effect": "sacred_weapon", "step": "end"},
        )
    ]
    _delivered(world.rig.turn("I let the light fade."))
    assert not _effects(world.state(), channel_divinity.SACRED_WEAPON)
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _edge("begin_turn", world.me),
        _sacred(world, sacred_weapon=True),
    ]
    refused = world.rig.turn("Again, with light.")
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "no use of Channel Divinity is left" in (
        refused.pipeline_error_summary or ""
    )
    assert _counter(world, COUNTER).expended == 2


# ---------------------------------------------------------------------------
# A GameMaster-run classed companion
# ---------------------------------------------------------------------------


def test_a_companions_channel_divinity_is_the_gamemasters_on_its_own_sheet(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    world = opened(_paladin())
    sheet = party._companion(world)  # noqa: SLF001 - a Paladin 3 like the hero
    ghast = _ghast(world, candidate)
    tamsin = SubjectReference(kind="character", subject_id=sheet)
    begin = {**_edge("begin_turn", tamsin), "auras_in_range": []}
    gm = _Choices([party._as(begin, sheet), party._as(_sense(world, ghast), sheet)])
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin opens her awareness."))
    assert gm.asked() == []
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert _counter(world, COUNTER).expended == 0  # the hero's untouched
    assert (
        next(c for c in companion.usage_counters if c.counter_id == COUNTER).expended
        == 1
    )
    assert _effects(companion, channel_divinity.DIVINE_SENSE)
    # Its Sacred Weapon's damage type is the GameMaster's, never the player's.
    club = party._club_of(world, sheet, sheet)  # noqa: SLF001
    club["weapon_attack"]["sacred_weapon"] = True
    gm = _Choices(
        [party._as(_edge("end_turn", tamsin), sheet), party._as(begin, sheet), club],
        "radiant",
    )
    party._provide(world, gm)  # noqa: SLF001
    _delivered(world.rig.turn("Tamsin imbues her club and strikes the wolf."))
    assert world.sequences.current(world.rig.story_id) is None  # never paused
    assert len(gm.asked()) == 1 and "Sacred Weapon" in gm.asked()[0]
    record = _records(world, "weapon_attack")[-1]
    assert record["sacred_weapon"]["damage_type"] == "radiant"
    assert record["sacred_weapon"]["damage_type_choice"] == "asked"
    companion = party._sheet(world, sheet).state  # noqa: SLF001
    assert (
        next(c for c in companion.usage_counters if c.counter_id == COUNTER).expended
        == 2
    )
    assert _counter(world, COUNTER).expended == 0
    assert _ref(world.me)["subject_id"] not in json.dumps(record["sacred_weapon"])


# ---------------------------------------------------------------------------
# Residuals: hallowed sites, the map, light, possession, rest, other reads
# ---------------------------------------------------------------------------


def _mapped(world: _World, ghast: UUID, square: tuple[int, int]) -> None:
    """The mill yard as the active scene: the hero beside the wolf, the
    ghast on *square* (5 feet a square)."""
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{world.rig.sheet.sheet_id}",
            goblin_ref=f"creature:{world.wolf}",
        ),
        with_hidden=False,
    )
    tokens = tuple(
        t.model_copy(update={"square": (5, 7)}) if t.token_id == fixture.HERO else t
        for t in snap.tokens
    )
    ghoul = Token(
        token_id="ghast",
        glyph="G",
        ref=f"creature:{ghast}",
        side="party",
        square=square,
    )
    with world.rig.session_factory() as s:
        map_store.begin_scene(
            s,
            story_id=world.rig.story_id,
            place_key="paladin-yard",
            label="The paladin yard",
            snapshot=snap.model_copy(update={"tokens": (*tokens, ghoul)}),
            seed=fixture.SEED,
            now=spatial.NOW,
        )
        s.commit()


def test_divine_sense_discloses_hallowed_presence_only_and_leaves_other_reads(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    from afterworlds.pipeline.rpg import creature_moves, creature_types, spatial_turn

    world = opened(_paladin())
    ghast = _ghast(world, candidate)
    world.adjudication.rolls = [
        _begin(world),
        _sense(world, ghast, hallowed=[["desecrated", "place"]]),
    ]
    _delivered(world.rig.turn("I open my awareness."))
    [record] = _records(world, "channel_divinity")
    assert record["hallowed"] == [{"kind": "desecrated", "what": "place"}]
    assert channel_divinity.label(record) == (
        "Divine Sense: 1 Undead, 1 desecrated place"
    )
    # Unstated where the typed detection reads them: refused by name.
    world.adjudication.rolls = [
        _op(
            "channel_divinity",
            channel_divinity={
                "effect": "divine_sense",
                "step": "detect",
                "within_range": [],
            },
        )
    ]
    refused = world.rig.turn("Anything hallowed?")
    assert "hallowed" in (refused.pipeline_error_summary or "")
    # Reloaded and standing, it holds no unrelated read: creature type, Speed.
    hero = world.adjudication.character()
    assert _effects(hero.stored.state, channel_divinity.DIVINE_SENSE)
    assert creature_types.target_type(hero, "the hero").type.value == "humanoid"
    assert channel_divinity.RECORDS <= spatial_turn._NOT_SPEED  # noqa: SLF001
    assert channel_divinity.RECORDS <= creature_moves._NOT_SPEED  # noqa: SLF001


def test_divine_sense_range_is_checked_against_the_scenes_map(
    opened: Any, faces: list[int], candidate: Any  # noqa: F811
) -> None:
    from types import SimpleNamespace

    from afterworlds.pipeline.rpg.aura_reach import _GENERIC
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_paladin())
    ghast = _ghast(world, candidate)
    # Delivered on the real map: the ghast stated within range, 20 feet off
    # (the yard is 55 feet across: no token can stand beyond 60).
    _mapped(world, ghast, (5 + 4, 7))
    world.adjudication.rolls = [_begin(world), _sense(world, ghast)]
    _delivered(world.rig.turn("I open my awareness."))
    assert _counter(world, COUNTER).expended == 1
    # Each contradiction against a measured map, before any effect.
    hero = world.adjudication.character()
    other = SimpleNamespace(subject_id=ghast)
    ref = SimpleNamespace(kind="creature", subject_id=ghast)

    def check(named: bool, feet: int, hidden: bool = False) -> None:
        proposal = SimpleNamespace(
            channel_divinity=SimpleNamespace(within_range=(ref,) if named else ()),
            actor=None,
        )
        placement = SimpleNamespace(feet=lambda *_: feet, hidden=lambda *_: hidden)
        channel_divinity.check_map(proposal, hero, [other], placement)  # type: ignore[arg-type]

    check(True, 60)
    check(False, 65)
    with pytest.raises(AdjudicationRefusal, match=r"map \(65 feet\)"):
        check(True, 65)  # stated within, measured beyond
    with pytest.raises(AdjudicationRefusal, match=r"map \(30 feet\)"):
        check(False, 30)  # omitted, measured within
    with pytest.raises(AdjudicationRefusal, match=_GENERIC):
        check(False, 30, hidden=True)  # names no hidden place


def _imbued(world: _World) -> None:
    world.adjudication.rolls = [
        _edge("begin_turn", world.me),
        _sacred(world, sacred_weapon=True),
    ]
    _delivered(world.rig.turn("I imbue my club and strike the wolf."))
    _delivered(world.resume(world.answer("normal_type").sequence_id))


def test_sacred_weapon_light_reaches_the_scene_and_sight_after_reload(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from afterworlds.pipeline.rpg import scene
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    world = opened(_paladin(charisma=14))
    _imbued(world)
    hero = world.adjudication.character()  # read back from the store
    [club] = hero.items
    lit = scene._subject(hero, True)["light"]  # noqa: SLF001
    assert lit == [
        {
            "item_id": str(club.item_id),
            "item": "classes.paladin.oath_of_devotion.sacred_weapon/sacred_weapon",
            "bright_radius_ft": 20,
            "dim_beyond_ft": 20,
            "elapsed_seconds": 0,
        }
    ]
    for stated in ("dim", "darkness"):
        with pytest.raises(AdjudicationRefusal, match="sheds Bright Light"):
            channel_divinity.check_light(hero, stated, "hide.hider_light")
    channel_divinity.check_light(hero, "magical_darkness", "hide.hider_light")
    channel_divinity.check_light(hero, "bright", "target_light")


def test_sacred_weapon_ends_when_its_weapon_leaves_the_paladins_holdings(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    from afterworlds.services.dnd5e_state.holdings import (
        Holder,
        HolderKind,
        transfer_item,
    )

    world = opened(_paladin(charisma=14))
    _imbued(world)
    sheet = party._companion(world)  # noqa: SLF001
    [club] = world.adjudication.character().items
    with world.rig.session_factory() as s:  # given away
        transfer_item(
            s,
            club.item_id,
            Holder(HolderKind.CHARACTER, sheet),
            expected_revision=club.revision,
            now="t",
        )
        s.commit()
    hero = world.adjudication.character()
    assert channel_divinity.shown(hero) == []
    channel_divinity.check_light(hero, "darkness", "target_light")  # no light
    world.adjudication.rolls = [
        _op(
            "channel_divinity",
            channel_divinity={"effect": "sacred_weapon", "step": "end"},
        )
    ]
    _delivered(world.rig.turn("My club is gone; its light with it."))
    assert not _effects(world.state(), channel_divinity.SACRED_WEAPON)
    assert _records(world, "channel_divinity")[-1]["reason"] == "not_carried"


def test_a_rest_that_outlasts_sacred_weapon_ends_it_and_regains_a_use(
    opened: Any, faces: list[int]  # noqa: F811
) -> None:
    world = opened(_paladin())
    _imbued(world)
    [effect] = _effects(world.state(), channel_divinity.SACRED_WEAPON)
    world.adjudication.rolls = [
        _edge("end_turn", world.me),
        _op("rest", check_label="Rest", rest_step="start", rest="short"),
    ]
    _delivered(world.rig.turn("We rest a while."))
    world.adjudication.rolls = [
        _op(
            "rest",
            check_label="Rest",
            rest_step="finish",
            hit_point_dice="decline",
            attestation={"instance_id": _rest_instance(world), "elapsed_seconds": 3600},
            **_CALM,
        )
    ]
    _delivered(world.rig.turn("An hour later."))
    assert not _effects(world.state(), channel_divinity.SACRED_WEAPON)
    assert _records(world, "rest")[-1]["effects_ended"] == [effect.instance_id]
    assert _counter(world, COUNTER).expended == 0
