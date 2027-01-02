"""#231 M2 (#267): a Dragonborn's Draconic Flight live on delivered Turns.

Nothing is patched into the mover: a level 5 Dragonborn Fighter, stored, on
the selected release (C31; Draconic Flight itself is typed since C29), read from the
store every Turn and priced as production prices it
(``mover_from_token_ref`` over ``price_character``, as ``api/pipeline_wiring``
wires it). Its own Turn starts Draconic Flight through the real adjudication
pass (provider stubbed: no paid call), spending the use and the Bonus Action
on the stored sheet; later Turns fly on that effect, and a hit that leaves it
Prone or at 0 Hit Points brings it down, its fall recorded after the hit's
damage on the same delivered Turn.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import MovementMode
from afterworlds.mapper import coords, fixture, heights
from afterworlds.mapper.models import Snapshot, Token
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    OriginSelection,
    SpeedGrant,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import DiceHandling, RpgInteractionPhase
from afterworlds.models.rpg import (
    MechanicalDecisionSubmission,
    PlayerRollTermResult,
    RawPlayerRollSubmission,
)
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import capability, species_traits
from afterworlds.pipeline.rpg import trait_legality as tl
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.pipeline.rpg.spatial_turn import (
    MOVE_REFUSED,
    SHARED_LANDING,
    DrawnRoute,
    mover_from_token_ref,
    price_character,
)
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import coordination, holdings
from afterworlds.services.dnd5e_state import store as state_store
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_reroll_turn import (  # noqa: F401 (fixture)
    _edge,
    _Pass,
    _ref,
    _World,
    faces,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

DRAGONBORN = species_traits.DRAGONBORN


class _Live:
    def __init__(self, rig: Any, adjudication: _Pass, wolf: UUID) -> None:
        self.rig, self.adjudication, self.wolf = rig, adjudication, wolf
        self.sequences: ActionResolutionService

    def resume(self, sequence_id: UUID) -> Any:
        return self.rig.orch.orchestrate_rpg_resume(
            self.rig.story_id,
            self.rig.node_id,
            sequence_id,
            access_path=RuntimeAccessPath.HOSTED,
            sojourner_id=spatial.SOJOURNER,
        )

    def answer(self, option_id: str) -> Any:
        view = self.sequences.current(self.rig.story_id)
        assert view is not None and view.pending_decision is not None
        decision = view.pending_decision
        return self.sequences.submit_decision(
            MechanicalDecisionSubmission(
                decision_request_id=decision.decision_request_id,
                expected_decision_revision=decision.decision_revision,
                option_id=option_id,
            )
        )

    def roll(self, face: int) -> Any:
        """The Sojourner's own die for the pending roll, *face* showing."""
        view = self.sequences.current(self.rig.story_id)
        assert view is not None and view.pending_roll is not None
        pending = view.pending_roll
        [term] = pending.terms
        return self.sequences.consume_roll(
            RawPlayerRollSubmission(
                source="physical_self_report",
                pending_roll_request_id=pending.pending_roll_request_id,
                expected_instruction_revision=pending.instruction_revision,
                term_results=(
                    PlayerRollTermResult(term_id=term.term_id, values=(face,)),
                ),
            )
        )

    @property
    def me(self) -> SubjectReference:
        return SubjectReference(kind="character", subject_id=self.rig.sheet.sheet_id)

    @property
    def foe(self) -> SubjectReference:
        return SubjectReference(kind="creature", subject_id=self.wolf)

    def state(self) -> Any:
        return self.adjudication.character().stored.state

    def turn(
        self, text: str, *proposals: dict[str, Any], drawn: DrawnRoute | None = None
    ) -> Any:
        self.adjudication.rolls = list(proposals)
        return self.rig.turn(text, drawn)

    def map(self) -> Snapshot:
        return self.rig.revisions()[-1].snapshot

    def where(self) -> tuple[str, int | None]:
        snap = self.map()
        token = snap.token(fixture.HERO)
        assert token is not None and token.square is not None
        return coords.label(token.square), heights.z_of(snap, token)

    def flight(self) -> Any:
        return species_traits.standing(self.adjudication.character(), _FLIGHT)

    def uses(self) -> int:
        """Draconic Flight's uses spent (no counter until the first)."""
        return sum(
            int(c.expended)
            for c in self.state().usage_counters or ()
            if (c.source.record_key, c.source.component_key) == _FLIGHT
        )


_FLIGHT = species_traits.DRACONIC_FLIGHT


def _dragonborn(index: Any, hp: int | None = None, **update: Any) -> Any:
    """A legal Fighter 5, its builder Elf swapped for a Dragonborn (none of
    the Elf's grants kept), as ``test_reroll_turn`` swaps species; at *hp*
    Hit Points when given."""
    state = legal_character(index, "classes.fighter", 5)
    if hp is not None:
        assert state.hit_points is not None
        update["hit_points"] = state.hit_points.model_copy(update={"current": hp})
    update["species"] = OriginSelection(record_key=DRAGONBORN)
    for name in type(state).model_fields:
        held = getattr(state, name)
        if isinstance(held, tuple) and any(hasattr(g, "source") for g in held):
            update[name] = tuple(
                g
                for g in held
                if getattr(g, "source", None) is None
                or g.source.record_key != "character_origins.elf"
            )
    update["speeds"] += (
        SpeedGrant(
            mode=MovementMode.WALK,
            feet=30,
            source=GrantSource(record_key=DRAGONBORN, component_key="speed"),
        ),
    )
    # Its Draconic Ancestry, red, picked through the sheet's own repair (as a
    # Sojourner picks it): the choice recorded under the bound schema and every
    # grant the species now determines (Fire Resistance) added.
    state, _, changes, _ = rpg_sheet._full_repair(
        index,
        state.model_copy(update=update),
        None,
        choose=(tl.choice_key("draconic_ancestor", "red"),),
    )
    assert changes
    assert tl.failures(index, state) == ()  # legal, not only ready
    return state


def _scene(sheet_id: UUID, wolf: UUID | None) -> Snapshot:
    """The mill yard, its hero token naming the story's character, as a
    production scene's party token does (``character:<sheet id>``); the
    wolf, when given, on the goblin's square (G8)."""
    refs = fixture.FixtureRefs(hero_ref=f"character:{sheet_id}")
    if wolf is not None:
        refs = fixture.FixtureRefs(
            hero_ref=refs.hero_ref, goblin_ref=f"creature:{wolf}"
        )
    return fixture.build(refs)


def _live(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    on_map: bool = False,
    foe: str = "animals.wolf",
    entry: str = "Bite",
    second: tuple[str, str, str] | None = None,
    unseen_at: str | None = None,
    player: bool = False,
    also: tuple[Token, ...] = (),
    **update: Any,
) -> _Live:
    """*on_map*: the wolf stands at G8 (reacting as a map creature does), in
    an encounter where the hero's turn has begun; else it is off the map.
    *second*: another foe on the map, as ``(template, entry, square)``;
    *unseen_at*: a hidden creature's square; *player*: player-rolls mode;
    *also*: more tokens on the map (a story-placed bystander)."""
    index = selected_index()
    hero = srd_character(_dragonborn(index, **update), index=index)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    monkeypatch.setattr(holdings, "require_current", lambda *_a, **_k: None)
    monkeypatch.setattr(holdings, "authority_index", lambda *_a, **_k: index)
    adjudication = _Pass(session_factory, index)
    wolf, other = uuid4(), uuid4()
    snapshot = _scene(hero.sheet_id, wolf if on_map else None)
    if second is not None:
        snapshot = snapshot.model_copy(
            update={
                "tokens": (
                    *snapshot.tokens,
                    Token(
                        token_id="foe-2",
                        glyph="A",
                        ref=f"creature:{other}",
                        side="hostile",
                        square=coords.parse(second[2]),
                    ),
                )
            }
        )
    if unseen_at is not None:
        hidden = Token(
            token_id="unseen",
            glyph="g",
            ref="creature:unseen",
            side="hostile",
            square=coords.parse(unseen_at),
            hidden=True,
        )
        snapshot = snapshot.model_copy(update={"tokens": (*snapshot.tokens, hidden)})
    snapshot = snapshot.model_copy(update={"tokens": (*snapshot.tokens, *also)})
    rig = spatial._make_rig(
        session_factory,
        snapshot,
        adjudication=adjudication,
        subject_loader=adjudication._subject,  # noqa: SLF001
    )
    adjudication.sheet_id = rig.sheet.sheet_id
    wolf_state = CreatureState(
        template_record_key=foe,
        hit_points=HitPoints(current=40, maximum=40, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    with session_factory() as s:
        state_store.create_creature(
            s,
            rig.story_id,
            "Wolf",
            wolf_state,
            index.binding,
            now="t",
            creature_id=wolf,
        )
        if second is not None:
            state_store.create_creature(
                s,
                rig.story_id,
                "Other",
                wolf_state.model_copy(update={"template_record_key": second[0]}),
                index.binding,
                now="t",
                creature_id=other,
            )
        s.commit()
    entries = {str(wolf): entry, str(other): second[1] if second else entry}
    session_state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001
    if player:
        session_state = session_state.model_copy(
            update={"dice_handling": DiceHandling.PLAYER_ROLLS}
        )
    # Production's readers: the sheet, its mover and the coordination, each
    # read from the store on every Turn.
    rig.orch._rpg_session_sheet_resolver = lambda _s: (  # noqa: SLF001
        session_state,
        adjudication.character(),
    )
    rig.spatial._mover_resolver = mover_from_token_ref(  # noqa: SLF001
        "character", lambda _s: price_character(adjudication.character())
    )
    rig.spatial._coordination_reader = lambda s: (  # noqa: SLF001
        adjudication._coordination(s).document  # noqa: SLF001
    )
    world = _Live(rig, adjudication, wolf)
    world.sequences = ActionResolutionService(
        adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        rig.orch._rpg_session_sheet_resolver,  # noqa: SLF001
    )
    rig.orch._rpg_sequence_service = world.sequences  # noqa: SLF001
    if on_map:
        order = (
            InitiativeEntry(subject=world.me, total=20),
            InitiativeEntry(subject=world.foe, total=10),
            *(
                ()
                if second is None
                else (
                    InitiativeEntry(
                        subject=SubjectReference(kind="creature", subject_id=other),
                        total=5,
                    ),
                )
            ),
        )
        with session_factory() as s:
            read = coordination.read(s, rig.story_id)
            doc, start = coordination.start_encounter(
                read.document, order, encounter_id=uuid4()
            )
            doc, begin = coordination.apply_edge(
                doc, "begin", world.me, begun_this_turn=False
            )
            coordination.commit(s, read, doc, (start, begin), turn_id=uuid4(), now="t")
            s.commit()
        scripted = adjudication.adjudicate

        def adjudicate(*args: Any, **kw: Any) -> Any:
            # The GameMaster takes every Opportunity Attack code finds.
            adjudication.rolls = [
                *adjudication.rolls,
                *(
                    _bite(
                        world,
                        t.trigger_id,
                        entries[str(t.reactor.subject_id)],
                        by=t.reactor,
                        # A reach-10 Tail, as the GameMaster states it: from
                        # 10 ft away (D10 to F10).
                        far=entries[str(t.reactor.subject_id)] == "Tail",
                    )
                    for t in kw.get("triggers") or ()
                ),
            ]
            return scripted(*args, **kw)

        adjudication.adjudicate = adjudicate  # type: ignore[method-assign]
    return world


@pytest.fixture()
def live(session_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    opened: list[_Live] = []

    def open_(**update: Any) -> _Live:
        opened.append(_live(session_factory, monkeypatch, **update))
        return opened[-1]

    yield open_
    for w in opened:
        w.rig.orch.close()


def _delivered(result: Any) -> Any:
    assert (
        result.disposition is PipelineDisposition.DELIVERED
    ), result.pipeline_error_summary
    return result


def _start_flight() -> dict[str, Any]:
    return {
        "check_label": "Draconic Flight",
        "subsystem_tag": "feature",
        "visibility": "shown",
        "operation": "species_trait",
        "species_trait": "draconic_flight",
        "species_trait_step": "start",
    }


def _spread(world: _Live) -> None:
    """Its own turn: begun, Draconic Flight started (a Bonus Action)."""
    _delivered(
        world.turn(
            "I spread my spectral wings.",
            _edge("begin_turn", world.me),
            _start_flight(),
        )
    )


def test_draconic_flight_starts_on_a_delivered_turn_and_flies_on_the_next(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    world = live()
    assert world.flight() is None
    before = world.uses()
    _spread(world)
    # The stored sheet: the effect stands and its use is spent.
    assert world.flight() is not None
    assert world.uses() == before + 1
    with world.rig.session_factory() as s:
        document = coordination.read(s, world.rig.story_id).document
    assert [u.key for u in document.uses if u.subject == world.me] == [
        "play.actions/one_bonus_action"
    ]
    # The next Turn flies on the effect read from the store: its Fly Speed
    # equals its Speed (30 ft), priced as production prices it.
    _delivered(world.turn("I fly 10 feet up."))
    assert world.where() == ("B5", 10)
    moved = [json.loads(c) for n, c in world.rig.seen.writer if n == "rpg_movement"]
    assert moved[-1]["refused"] is None


def _bite(
    world: _Live,
    trigger: str | None = None,
    entry: str = "Bite",
    by: SubjectReference | None = None,
    far: bool = False,
) -> dict[str, Any]:
    """The foe's (or *by*'s) *entry* (the wolf's Bite) on the hero;
    *trigger*: as its Opportunity Attack; *far*: from beyond 5 feet."""
    reaction = {} if trigger is None else {"reaction_to": trigger}
    distance = {"target_within_5_feet": False} if far else {}
    return {
        **reaction,
        "check_label": f"The foe's {entry}",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(by or world.foe),
            "entry": entry,
            "target": _ref(world.me),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
            **distance,
        },
    }


def _wolf_turn(world: _Live, text: str = "I hover.", entry: str = "Bite") -> Any:
    return world.turn(
        text,
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _bite(world, entry=entry),
        _edge("end_turn", world.foe),
    )


def _told(world: _Live) -> list[str]:
    """What the Writer was told of the last Turn's records, in order."""
    last = [c for n, c in world.rig.seen.writer if n == "rpg_adjudication"][-1]
    return [v["check_label"] for v in json.loads(last)["views"]]


def _fell_after_the_bite(world: _Live, feet: int, entry: str = "Bite") -> None:
    told = _told(world)
    assert told.index(f"Falling {feet} ft") > told.index(entry), told


def _aloft(world: _Live, feet: int = 5) -> None:
    _spread(world)
    _delivered(world.turn(f"I fly {feet} feet up."))
    assert world.where() == ("B5", feet)


def test_a_bite_that_knocks_the_flier_prone_brings_it_down_after_its_damage(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The wolf's Bite (1d6 + 2, and Prone): Draconic Flight stands, but a
    Prone flier falls (``glossary.flying``). The fall comes after the Bite's
    damage, on the Hit Points it left."""
    world = live()
    _aloft(world)
    hp = int(world.state().hit_points.current)
    _delivered(_wolf_turn(world))
    _fell_after_the_bite(world, 5)
    assert world.where() == ("B5", 0)
    assert world.flight() is not None  # Prone doesn't end it
    # 5 from the Bite (3 + 2), then the 5-ft fall: too short to roll.
    assert int(world.state().hit_points.current) == hp - 5


def test_a_flight_then_a_bite_on_one_turn_falls_where_the_flight_ended(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The move resolves first, then the wolf's turn: the flier, knocked
    Prone at C5 5 ft up, falls there; the move and the fall are one staged
    revision with the Turn."""
    world = live()
    _spread(world)
    before = len(world.rig.revisions())
    hp = int(world.state().hit_points.current)
    _delivered(
        world.turn(
            "I fly up to C5.",
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            _bite(world),
            _edge("end_turn", world.foe),
            drawn=DrawnRoute(squares=("B5", "C5"), z_ft=(0, 5)),
        )
    )
    _fell_after_the_bite(world, 5)
    moved = [json.loads(c) for n, c in world.rig.seen.writer if n == "rpg_movement"]
    assert moved[-1]["final_position"] == "C5" and moved[-1]["refused"] is None
    assert world.where() == ("C5", 0)
    assert len(world.rig.revisions()) == before + 1
    assert int(world.state().hit_points.current) == hp - 5


def test_a_paralyzing_touch_ends_the_flight_on_the_hit_and_the_flier_falls(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """A Lich's Paralyzing Touch (no save): Paralyzed brings Incapacitated,
    which ends Draconic Flight in the hit's own mutation (as damage's
    Unconscious does), and the flier falls 10 ft after the hit."""
    # Enough Hit Points (a Fighter 5's 44) that the 3d6 + 5 Cold leaves it up.
    world = live(
        foe="monsters.lich.lich",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _aloft(world, 10)
    _delivered(_wolf_turn(world, entry="Paralyzing Touch"))
    assert int(world.state().hit_points.current) > 0
    _fell_after_the_bite(world, 10, "Paralyzing Touch")
    assert world.flight() is None
    held = [c.condition.value for c in world.state().conditions or ()]
    assert "paralyzed" in held and "prone" in held
    assert world.where() == ("B5", 0)


def test_a_failed_save_against_a_ghasts_claw_ends_the_flight_and_it_falls(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """A Ghast's Claw: on a failed Constitution save the flier is Paralyzed.
    The save's Incapacitated ends Draconic Flight in the hit's own mutation
    (``species_traits.ended_in``), and the flier falls 10 ft after it."""
    world = live(
        foe="monsters.ghast.ghast",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _aloft(world, 10)
    faces[:] = [18, 1]  # the Claw hits; the save shows a natural 1
    _delivered(_wolf_turn(world, entry="Claw"))
    _fell_after_the_bite(world, 10, "Claw")
    assert world.flight() is None
    held = [c.condition.value for c in world.state().conditions or ()]
    assert "paralyzed" in held and "prone" in held
    assert world.where() == ("B5", 0)
    assert 0 < int(world.state().hit_points.current) < 44


def test_a_flier_killed_outright_falls_as_a_corpse_and_flies_no_more(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The builder's 7 Hit Points against the Lich's 3d6 + 5 is Instant
    Death. A Fly Speed keeps a creature aloft "until you land, fall, or die"
    (``glossary.fly_speed``): the corpse falls at once, though Draconic
    Flight's effect is left standing to its own end (nothing ends a timed
    trait on death here). It lands with no die, no Prone and no death save,
    and with no Fly Speed it flies no more."""
    world = live(foe="monsters.lich.lich")
    _aloft(world, 10)
    _delivered(_wolf_turn(world, entry="Paralyzing Touch"))
    state = world.state()
    assert state.death_state.dead and state.hit_points.current == 0
    assert world.where() == ("B5", 0)
    assert "Falling 10 ft" in _told(world)
    assert world.flight() is not None  # the effect stands; it gives no flight
    held = [c.condition.value for c in state.conditions or ()]
    assert "prone" not in held
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    world.turn("I fly 10 feet up.")
    assert world.where() == ("B5", 0)
    assert world.state().death_state == state.death_state
    assert _World.drawn == drawn  # type: ignore[attr-defined]


#: Past the wolf at G8 (its trigger at F8) and on to E9, 5 ft up.
PAST_WOLF = DrawnRoute(
    squares=("B5", "C6", "D7", "E8", "F8", "E9"), z_ft=(0, 5, 5, 5, 5, 5)
)


def _bitten_in_flight(
    live: Any,
    dice: list[int],
    route: DrawnRoute = PAST_WOLF,
    entry: str = "Bite",
    at: str = "F8",
    asks: bool = False,
    **update: Any,
) -> _Live:
    """Started, then flown past the wolf: its Opportunity Bite hits at F8 and
    knocks the flier Prone. The hit's Turn narrates the hit and the fall
    (ADR-015b 15b-50), and asks nothing more: down, the rest of the flight
    lapses, so no route is left to keep going along (15b-45). *asks*: the
    fall's die is the Sojourner's (player-rolled), so the hit's Turn narrates
    the hit and asks for it, the fall its own sequence."""
    world = live(on_map=True, entry=entry, **update)
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    dice[:] = [18]
    _delivered(world.turn("I fly past the foe.", drawn=route))
    assert world.where() == (at, 0), [
        c for n, c in world.rig.seen.writer if n == "rpg_movement"
    ][-1:]
    assert "prone" in [c.condition.value for c in world.state().conditions or ()]
    assert route.z_ft is not None
    told = _told(world)
    feet = route.z_ft[route.squares.index(at)]
    assert told.index(entry) < told.index(f"Falling {feet} ft"), told
    assert "Decision" not in told
    view = world.sequences.current(world.rig.story_id)
    if not asks:
        assert view is None
        return world
    assert view is not None and view.pending_roll is not None
    assert view.pending_decision is None
    return world


def test_an_opportunity_bite_knocks_the_flier_down_and_ends_the_move(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """No "keep going?": the rest of the route was a flight and the flier
    is on the ground. Delivered, with Draconic Flight still standing (Prone
    ends nothing; it is down); nothing waits, and the 5-ft fall drew no die."""
    world = _bitten_in_flight(live, faces)
    assert world.flight() is not None
    # The Bite's attack and damage only: a 5-ft fall rolls nothing.
    assert _World.drawn == ["1d20", "1d6"]  # type: ignore[attr-defined]


#: 10 ft up past a reach-10 foe at G8, out of its reach at E9 → D10: a fall
#: there rolls (1d6).
HIGH_PAST = DrawnRoute(
    squares=(*PAST_WOLF.squares, "D10"), z_ft=(0, 5, 10, 10, 10, 10, 10)
)


def test_a_damaging_fall_from_an_opportunity_hit_lands_once_on_its_turn(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """10 ft up past an Ankylosaurus (its Tail reaches 10 ft and knocks
    Prone) at 44 Hit Points: the Tail (1d10 + 4: 7) and the fall's 1d6 (3)
    land on the hit's Turn, once, with one audit row for the fall; a new
    reader on the store sees the same, and a later Turn draws no fall."""
    world = _bitten_in_flight(
        live,
        faces,
        HIGH_PAST,
        "Tail",
        "E9",
        foe="animals.ankylosaurus",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    state = world.state()
    assert int(state.hit_points.current) == 44 - 7 - 3
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    assert drawn.count("1d6") == 1
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert reader.character().stored.state.hit_points == state.hit_points
    _delivered(world.turn("I look around."))
    assert _World.drawn.count("1d6") == 1  # type: ignore[attr-defined]
    assert world.where() == ("E9", 0)


def test_a_player_rolled_fall_from_an_opportunity_hit_asks_the_sojourners_die(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Player-rolled, the flier's fall die is its own (the fall names the
    mover as roller, ``SequenceDice.player_owned``): the hit's Turn delivers
    the Tail and the landing and asks for the 1d6, drawing none; the
    Sojourner's 3 resolves the fall on the sheet the Tail left, delivered
    once (one audit row, a fresh reader agrees), and a second resume is
    refused. The foe's own dice stay the backend's."""
    world = _bitten_in_flight(
        live,
        faces,
        HIGH_PAST,
        "Tail",
        "E9",
        asks=True,
        foe="animals.ankylosaurus",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        player=True,
    )
    assert int(world.state().hit_points.current) == 44 - 7  # the Tail only
    assert "1d6" not in _World.drawn  # type: ignore[attr-defined]
    assert "1d10" in _World.drawn  # type: ignore[attr-defined]  # the Tail's
    ready = world.roll(3)
    _delivered(world.resume(ready.sequence_id))
    state = world.state()
    assert int(state.hit_points.current) == 44 - 7 - 3
    assert world.where() == ("E9", 0)
    assert "prone" in [c.condition.value for c in state.conditions or ()]
    assert "1d6" not in _World.drawn  # type: ignore[attr-defined]
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert reader.character().stored.state.hit_points == state.hit_points


def test_a_fall_from_an_opportunity_hit_may_ask_its_reroll_on_its_turn(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The announce-Turn hold is lifted: a Heroic Inspiration holder knocked
    down 10 ft by the Tail is asked whether to reroll the fall's die. The
    hit's Turn delivers the Tail; the fall is its own sequence (as any
    ordinary Turn's fall that asks), its die drawn once, the reroll's die
    once, Heroic Inspiration spent once; the landing and the hit are kept
    when the fall's question waits. A second resume is refused."""
    world = live(
        on_map=True,
        entry="Tail",
        foe="animals.ankylosaurus",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        heroic_inspiration=True,
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18]
    _delivered(world.turn("I fly past the foe.", drawn=HIGH_PAST))
    assert int(world.state().hit_points.current) == 44 - 7  # the Tail only
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    options = [o.option_id for o in view.pending_decision.options]
    assert "keep" in options and any(o.startswith("heroic") for o in options)
    assert _World.drawn.count("1d6") == 1  # type: ignore[attr-defined]
    ready = world.answer(next(o for o in options if o.startswith("heroic")))
    _delivered(world.resume(ready.sequence_id))
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    assert drawn.count("1d6") == 2  # the fall's die, then its reroll
    state = world.state()
    assert world.where() == ("E9", 0)
    assert "prone" in [c.condition.value for c in state.conditions or ()]
    assert state.heroic_inspiration is False
    hp = int(state.hit_points.current)
    assert hp < 44 - 7
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    rows = _audits(world)
    # The fall's die and its reroll, each audited once.
    assert [r.check_label for r in rows if r.check_label.startswith("Fall")] == [
        "Falling 10 ft",
        "Falling 10 ft: reroll (Heroic Inspiration)",
    ]
    steps = [r.step_id for r in rows if r.step_id is not None]
    assert len(steps) == len(set(steps)) == 2
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    again = reader.character().stored.state
    assert int(again.hit_points.current) == hp and again.heroic_inspiration is False


def test_a_bite_on_the_turn_after_the_pause_is_ordinary_play(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Down since the hit's Turn, the flier owes no fall: the wolf's own
    Bite on a later Turn is delivered like any hit on a Prone creature."""
    world = _bitten_in_flight(live, faces)
    hp = int(world.state().hit_points.current)
    _delivered(_wolf_turn(world))
    assert int(world.state().hit_points.current) < hp
    assert world.where() == ("F8", 0)


#: Past a goblin warrior at G8 (its Scimitar's trigger at F8, 5 ft up), then
#: climbing to 10 ft past an Ankylosaurus at D10 (its reach-10 Tail's trigger
#: at F10), with Dash.
PAST_TWO = DrawnRoute(
    squares=("B5", "C6", "D7", "E8", "F8", "E9", "E10", "F10", "G10"),
    z_ft=(0, 5, 5, 5, 5, 10, 10, 10, 10),
    dash=True,
)


def _audits(world: _Live) -> list[Any]:
    from afterworlds.persistence.orm.rpg import RpgRollAuditORM

    with world.rig.session_factory() as s:
        return list(
            s.query(RpgRollAuditORM).filter_by(story_id=str(world.rig.story_id))
        )


def test_a_later_grounding_hit_lands_the_flier_on_the_resumed_delivery(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Scimitar's hit at F8 (5) leaves the flier flying; it keeps going.
    The Tail's hit at F10 (7, Prone) brings it down there, 10 ft: the
    continuation knows F10 is met aloft (``MoveContinuation.aloft``), so the
    hit asks no "keep going?" on resume either (15b-45) and the resumed Turn
    is the final delivery, which narrates the Tail and the fall. Its
    narration fails once: nothing of it lands, but the fall's die stays on
    the sequence's ledger, and the retry serves it, never draws again; it
    moves nothing further and applies nothing twice."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("animals.ankylosaurus", "Tail", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]  # both attacks hit
    _delivered(world.turn("I dash past them.", drawn=PAST_TWO))
    assert world.where() == ("F8", 5)
    assert int(world.state().hit_points.current) == 44 - 5
    assert not world.state().conditions and world.flight() is not None
    due = world.answer("keep_going")
    revisions = len(world.rig.revisions())
    before = list(_World.drawn)  # type: ignore[attr-defined]
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(due.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    # Rolled back: no Tail damage, no move, no fall, no map revision.
    assert int(world.state().hit_points.current) == 44 - 5
    assert world.where() == ("F8", 5) and not world.state().conditions
    assert len(world.rig.revisions()) == revisions
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    assert drawn == [*before, "1d6"]  # the fall's die, drawn once, kept
    writer.raise_exc = None
    _delivered(world.resume(due.sequence_id))
    assert _World.drawn == drawn  # type: ignore[attr-defined]  # served
    told = _told(world)
    assert told.index("Tail") < told.index("Falling 10 ft"), told
    assert "Decision" not in told
    assert world.sequences.current(world.rig.story_id) is None
    hp = 44 - 5 - 7 - 3
    assert int(world.state().hit_points.current) == hp
    # Down: the rest of the flight (G10) is not flown.
    assert world.where() == ("F10", 0)
    assert "prone" in [c.condition.value for c in world.state().conditions or ()]
    assert world.resume(due.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    rows = _audits(world)
    steps = [r.step_id for r in rows if r.step_id is not None]
    assert len(steps) == len(set(steps)), "a step audited twice"
    assert sum(r.check_label.startswith("Fall") for r in rows) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert int(reader.character().stored.state.hit_points.current) == hp


def test_a_resumed_fall_that_asks_is_held_and_its_turn_is_a_checkpoint(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Player-rolled, as above: the Tail at F10 grounds the flier on what was
    the final delivery, and the fall's 1d6 is the Sojourner's. The fall is
    held on the sequence (``hold_fall``) and that Turn is a checkpoint: it
    narrates the Tail and asks for the die, applies the Tail and lands the
    flier. Its narration fails once: nothing of it lands and nothing is
    drawn; the retry asks the same. It must be narrated before the die is
    taken; the answer resolves the fall on the sheet the Tail left, and the
    final delivery applies it once."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("animals.ankylosaurus", "Tail", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        player=True,
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_TWO))
    assert world.where() == ("F8", 5)
    ready = world.answer("keep_going")
    revisions = len(world.rig.revisions())
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert int(world.state().hit_points.current) == 44 - 5
    assert world.where() == ("F8", 5) and not world.state().conditions
    assert len(world.rig.revisions()) == revisions
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    # The Scimitar's and the Tail's dice only: the fall's 1d6 is not drawn.
    assert drawn == ["1d20", "1d6", "1d20", "1d10"]
    # Held, not yet narrated: its Turn is next, and no die is offered yet.
    held = world.sequences.current(world.rig.story_id)
    assert held is not None and held.pending_roll is None
    assert held.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    told = _told(world)
    assert told.index("Tail") < told.index("Falling 10 ft") == len(told) - 1, told
    assert int(world.state().hit_points.current) == 44 - 5 - 7
    assert world.where() == ("F10", 0)
    assert "prone" in [c.condition.value for c in world.state().conditions or ()]
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    # Delivered once: a second resume before the die is refused.
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    done = world.roll(3)
    _delivered(world.resume(done.sequence_id))
    hp = 44 - 5 - 7 - 3
    assert int(world.state().hit_points.current) == hp
    assert world.where() == ("F10", 0)
    assert world.sequences.current(world.rig.story_id) is None
    assert world.resume(done.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert _World.drawn == drawn  # type: ignore[attr-defined]
    rows = _audits(world)
    steps = [r.step_id for r in rows if r.step_id is not None]
    assert len(steps) == len(set(steps)), "a step audited twice"
    assert sum(r.check_label.startswith("Fall") for r in rows) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert int(reader.character().stored.state.hit_points.current) == hp


def test_a_resumed_fall_whose_reroll_asks_keeps_its_die_through_a_retry(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """As above with the backend's dice and Heroic Inspiration: the fall's
    1d6 is drawn at what was the final delivery, then its reroll is asked,
    so the fall is held with that die on the ledger. The failed narration
    keeps the die and spends nothing; the retry asks the same and draws
    nothing; the reroll's die is drawn once, Heroic Inspiration spent once,
    and each die audited once."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("animals.ankylosaurus", "Tail", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        heroic_inspiration=True,
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_TWO))
    # The Scimitar's pause asks "keep going?" and Heroic Inspiration's reroll.
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    ready = world.answer("keep_going")
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert int(world.state().hit_points.current) == 44 - 5
    assert world.where() == ("F8", 5) and world.state().heroic_inspiration is True
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    assert drawn == ["1d20", "1d6", "1d20", "1d10", "1d6"]  # the fall's, once
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert _World.drawn == drawn  # type: ignore[attr-defined]  # served
    told = _told(world)
    assert told.index("Tail") < len(told) - 1 and told[-1] == "Decision", told
    assert int(world.state().hit_points.current) == 44 - 5 - 7
    assert world.where() == ("F10", 0)
    assert world.state().heroic_inspiration is True
    asked = world.sequences.current(world.rig.story_id)
    assert asked is not None and asked.pending_decision is not None
    options = [o.option_id for o in asked.pending_decision.options]
    done = world.answer(next(o for o in options if o.startswith("heroic")))
    assert _World.drawn == [*drawn, "1d6"]  # type: ignore[attr-defined]
    _delivered(world.resume(done.sequence_id))
    state = world.state()
    assert state.heroic_inspiration is False
    hp = int(state.hit_points.current)
    assert hp < 44 - 5 - 7
    assert world.where() == ("F10", 0)
    assert world.resume(done.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert _World.drawn == [*drawn, "1d6"]  # type: ignore[attr-defined]
    rows = _audits(world)
    assert [r.check_label for r in rows if r.check_label.startswith("Fall")] == [
        "Falling 10 ft",
        "Falling 10 ft: reroll (Heroic Inspiration)",
    ]
    steps = [r.step_id for r in rows if r.step_id is not None]
    assert len(steps) == len(set(steps)), "a step audited twice"
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    again = reader.character().stored.state
    assert int(again.hit_points.current) == hp and again.heroic_inspiration is False


def test_a_plan_stored_before_the_held_fall_reads_and_dumps_the_same() -> None:
    """Old-plan compatibility: a plan and a continuation stored before
    ``_Plan.fell`` and ``MoveContinuation.aloft`` load with neither set (so
    every hit asks its "keep going?" as it did, and no fall is held), and
    dump back to the same JSON; set, they round-trip."""
    from dataclasses import replace

    from afterworlds.pipeline.rpg.sequence import _Plan
    from afterworlds.pipeline.rpg.steps import MoveContinuation

    moved = MoveContinuation("hero", ("B5", "C6"), 0, (("t1", 1),), z_ft=(0, 5))
    plan = _Plan(proposals=[], gm_cheating=False, player_rolls=True)
    plan.continuation = moved
    old = plan.dump()
    assert '"fell"' not in old and '"aloft"' not in old
    loaded = _Plan.load(old)
    assert loaded.fell is False and loaded.continuation == moved
    assert loaded.continuation is not None and loaded.continuation.aloft == ()
    assert loaded.dump() == old
    plan.fell, plan.continuation = True, replace(moved, aloft=("t1",))
    again = _Plan.load(plan.dump())
    assert again.fell is True
    assert again.continuation is not None and again.continuation.aloft == ("t1",)


#: As :data:`PAST_TWO`, 5 ft up throughout, past a Lich at D10 (its
#: Paralyzing Touch's trigger at E10).
PAST_LOW = DrawnRoute(
    squares=("B5", "C6", "D7", "E8", "F8", "E9", "E10", "F10"),
    z_ft=(0, 5, 5, 5, 5, 5, 5, 5),
    dash=True,
)


def test_a_later_paralyzing_hit_lands_the_flier_on_the_final_delivery(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Kept going past the Scimitar, the flier is Paralyzed by the Lich's
    touch at E10: no "keep going?" (it can't), so the final delivery is the
    Turn that narrates the hit, and it lands the fall there, 5 ft, with the
    flight ended. A failed attempt keeps nothing; the retry delivers it once."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("monsters.lich.lich", "Paralyzing Touch", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_LOW))
    assert world.where() == ("F8", 5)
    ready = world.answer("keep_going")
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    assert world.resume(ready.sequence_id).disposition is (
        PipelineDisposition.PIPELINE_ERROR
    )
    assert world.where() == ("F8", 5) and world.flight() is not None
    assert int(world.state().hit_points.current) == 44 - 5
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    assert world.where() == ("E10", 0) and world.flight() is None
    # A 5-ft fall deals no damage, so it lands without Prone.
    held = [c.condition.value for c in world.state().conditions or ()]
    assert held == ["paralyzed"]
    assert int(world.state().hit_points.current) == 44 - 5 - 14  # 3d6 + 5
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )


#: Up to hover 5 ft over the foe at G8.
OVER_FOE = DrawnRoute(
    squares=("B5", "C6", "D7", "E8", "F8", "G8"), z_ft=(0, 5, 5, 5, 5, 5)
)


def _over_the_foe(live: Any, foe: str) -> _Live:
    world = live(
        on_map=True,
        foe=foe,
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up over it.", drawn=OVER_FOE))
    assert world.where() == ("G8", 5)
    return world


def _conditions(world: _Live) -> list[str]:
    return [c.condition.value for c in world.state().conditions or ()]


def _ended(world: _Live) -> Any:
    """The hero's last ``end_turn`` judgement of the shared space
    (``play.combat › ending_in_occupied_space``), from its audit row."""
    from afterworlds.pipeline.rpg import shared_space

    loaded = (json.loads(r.modifiers_json) for r in _audits(world))
    rows = [m.get(shared_space.COMPONENT) for m in loaded if isinstance(m, dict)]
    judged = [j for j in rows if j is not None]
    assert judged, "no end was judged"
    return judged[-1]


def _my_turn(world: _Live) -> Any:
    """The hero's next turn, begun and ended where it lies."""
    return world.turn(
        "I lie still.", _edge("begin_turn", world.me), _edge("end_turn", world.me)
    )


def test_a_fall_into_a_creatures_space_is_judged_at_the_fliers_next_turn_end(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Hovering over a Lich, after its own turn ends, the flier is Paralyzed
    by its touch and falls 5 ft into its space: no damage, so not Prone. C31
    types playing-the-game.md:1015 (``play.combat ›
    ending_in_occupied_space``): the Turn is delivered, and the landing owes
    nothing yet. The rule reads at the end of the flier's own next turn, on
    the map then: still sharing a Medium creature's space (Paralyzed, it
    can't move clear), it is Prone there."""
    world = _over_the_foe(live, "monsters.lich.lich")
    _delivered(_wolf_turn(world, entry="Paralyzing Touch"))
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    told = " ".join(_told(world))
    assert SHARED_LANDING not in told
    assert world.where() == ("G8", 0)
    assert _conditions(world) == ["paralyzed"]  # not Prone on landing
    hp = int(world.state().hit_points.current)
    assert hp == 44 - 14  # 3d6 + 5 Cold
    _delivered(_my_turn(world))
    assert "prone" in _conditions(world)
    assert _ended(world)["status"] == "owed"
    assert world.where() == ("G8", 0)
    assert int(world.state().hit_points.current) == hp


def _lich_moves(world: _Live, *route: str) -> dict[str, Any]:
    return {
        "check_label": "The lich moves",
        "subsystem_tag": "movement",
        "visibility": "shown",
        "operation": "creature_move",
        "creature_move": {
            "mover": _ref(world.foe),
            "route": list(route),
            "dash": False,
            "disengage": False,
            "aware_of": [fixture.HERO],
        },
    }


def test_a_fall_into_a_space_its_creature_leaves_owes_nothing_at_the_end(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The control: as above, but the Lich moves clear on its own turn after
    its touch (one square, staying in the flier's reach). At the flier's next
    turn end nobody shares its space, so it ends alone and isn't Prone."""
    world = _over_the_foe(live, "monsters.lich.lich")
    _delivered(
        world.turn(
            "I hover.",
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            _bite(world, entry="Paralyzing Touch"),
        )
    )
    assert world.where() == ("G8", 0)
    # Its move on a Turn of its own (the same Turn is below).
    _delivered(
        world.turn(
            "It drifts aside.",
            _lich_moves(world, "F8"),
            _edge("end_turn", world.foe),
        )
    )
    lich = world.map().token(fixture.GOBLIN)
    assert lich is not None and lich.square is not None
    assert coords.label(lich.square) == "F8"
    _delivered(_my_turn(world))
    assert _conditions(world) == ["paralyzed"]
    assert _ended(world)["status"] == "alone"


def _at(snap: Snapshot, token_id: str) -> tuple[str, int | None]:
    token = snap.token(token_id)
    assert token is not None and token.square is not None
    return coords.label(token.square), heights.z_of(snap, token)


def _touch_and_step(world: _Live) -> Any:
    return world.turn(
        "I hover.",
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _bite(world, entry="Paralyzing Touch"),
        _lich_moves(world, "F8"),
        _edge("end_turn", world.foe),
    )


def test_a_fall_and_its_creatures_move_on_one_turn_both_land(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The Lich's touch grounds the flier and the Lich steps clear, on one
    Turn. Both moves are staged in its transaction: the Lich's on the
    revision the Turn read, then the landing on the revision that staged
    (the fall follows the records). A fresh read of the stored map has the
    flier landed at G8 and the Lich at F8, each on its own revision; the
    flier's next end is alone."""
    world = _over_the_foe(live, "monsters.lich.lich")
    before = world.rig.revisions()
    _delivered(_touch_and_step(world))
    stored = world.rig.revisions()  # a fresh session on the store
    moved, landed = stored[len(before) :]
    assert moved.parent_revision == before[-1].revision
    assert landed.parent_revision == moved.revision
    assert _at(moved.snapshot, fixture.GOBLIN) == ("F8", 0)
    assert _at(moved.snapshot, fixture.HERO) == ("G8", 5)  # aloft until it falls
    assert _at(landed.snapshot, fixture.GOBLIN) == ("F8", 0)
    assert _at(landed.snapshot, fixture.HERO) == ("G8", 0)
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    assert _conditions(world) == ["paralyzed"]
    assert int(world.state().hit_points.current) == 44 - 14
    _delivered(_my_turn(world))
    assert _conditions(world) == ["paralyzed"]
    assert _ended(world)["status"] == "alone"


def test_a_fall_and_a_creatures_move_on_a_map_moved_since_are_refused(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The same Turn, but another writer stages a revision while it is
    narrated: the Lich's move no longer rests on the stored map, so the Turn
    is refused ("the map moved on") and nothing of it is kept: no move, no
    landing, no touch."""
    from datetime import UTC, datetime

    from afterworlds.mapper import store as map_store
    from afterworlds.mapper.models import MarkExplored

    world = _over_the_foe(live, "monsters.lich.lich")
    writer = world.rig.orch._writer_service  # noqa: SLF001
    write = writer.write

    def outside(*a: Any, **k: Any) -> Any:
        head = world.rig.revisions()[-1]
        with world.rig.session_factory() as s:
            map_store.stage_revision(
                s,
                map_id=head.map_id,
                updates=[
                    MarkExplored(
                        base_revision=head.revision, squares=(coords.parse("A1"),)
                    )
                ],
                base_revision=head.revision,
                now=datetime.now(UTC),
            )
            s.commit()
        return write(*a, **k)

    writer.write = outside  # type: ignore[method-assign]
    result = _touch_and_step(world)
    writer.write = write  # type: ignore[method-assign]
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "the map moved on" in str(result.pipeline_error_summary)
    snap = world.map()  # the outside revision, and nothing of the Turn
    assert _at(snap, fixture.HERO) == ("G8", 5)
    assert _at(snap, fixture.GOBLIN) == ("G8", 0)
    assert not world.state().conditions
    assert int(world.state().hit_points.current) == 44


def test_a_fall_before_the_fliers_own_end_in_one_turn_lands_before_that_end(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """README residual 3, in ordinary play: on the Lich's turn, a Turn
    narrating the round on, its touch and then the flier's own next end.
    The fall happened at the touch, so it is told and applied right after
    it, before both ends, and each end is judged on the landed map: the
    Lich's (Medium in the Medium flier's space) and the flier's own are
    Prone. Only turn edges came between, so nothing read the aloft state."""
    world = _over_the_foe(live, "monsters.lich.lich")
    _delivered(
        world.turn(
            "I hover.", _edge("end_turn", world.me), _edge("begin_turn", world.foe)
        )
    )
    _delivered(
        world.turn(
            "I hover through the round.",
            _bite(world, entry="Paralyzing Touch"),
            _edge("end_turn", world.foe),
            _edge("begin_turn", world.me),
            _edge("end_turn", world.me),
        )
    )
    told = _told(world)
    assert told.index("Paralyzing Touch") < told.index("Falling 5 ft"), told
    assert told.index("Falling 5 ft") == told.index("Paralyzing Touch") + 1, told
    assert world.where() == ("G8", 0)
    assert "prone" in _conditions(world) and "paralyzed" in _conditions(world)
    assert _ended(world)["status"] == "owed"


def test_a_fall_before_the_fliers_own_end_after_another_operation_is_held(
    live: Any, faces: list[int], caplog: pytest.LogCaptureFixture  # noqa: F811
) -> None:
    """The order still held: a record that isn't a turn edge (the Lich's
    step after its touch) came between the grounding touch and the flier's
    own end, resolved on the map as the flier was aloft. The Turn is held
    with the generic movement refusal (the reason is logged), and nothing is
    kept."""
    world = _over_the_foe(live, "monsters.lich.lich")
    _delivered(
        world.turn(
            "I hover.", _edge("end_turn", world.me), _edge("begin_turn", world.foe)
        )
    )
    revisions = len(world.rig.revisions())
    result = world.turn(
        "I hover through the round.",
        _bite(world, entry="Paralyzing Touch"),
        _lich_moves(world, "F8"),
        _edge("end_turn", world.foe),
        _edge("begin_turn", world.me),
        _edge("end_turn", world.me),
    )
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    _neutral(result)
    assert world.where() == ("G8", 5) and not world.state().conditions
    assert int(world.state().hit_points.current) == 44
    assert len(world.rig.revisions()) == revisions
    assert SHARED_LANDING in caplog.text


def test_a_second_wind_before_the_end_and_a_touch_after_it_lands_later(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """README limitation 3, narrowed to the record that grounds the flier.
    On one Turn the hovering flier takes Second Wind (it changes the flier
    but doesn't ground it), ends its turn, and the Lich's touch then
    Paralyzes it. Its 5-ft fall lands after its end, so the landing in the
    Lich's space is left to its next own end, as any knock-down after the
    end is: delivered, Second Wind healed, not Prone on landing; Prone at
    that next end, which is judged on the landed map."""
    world = live(
        on_map=True,
        foe="monsters.lich.lich",
        hit_points=HitPoints(current=30, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up over it.", drawn=OVER_FOE))
    assert world.where() == ("G8", 5)
    _delivered(
        world.turn(
            "I hover.", _edge("end_turn", world.me), _edge("begin_turn", world.foe)
        )
    )
    _delivered(
        world.turn(
            "It waits.", _edge("end_turn", world.foe), _edge("begin_turn", world.me)
        )
    )
    faces[:] = [4, 18]  # Second Wind's 1d10, then the touch hits
    _delivered(
        world.turn(
            "I catch my breath and hover.",
            {
                "check_label": "Second Wind",
                "subsystem_tag": "healing",
                "visibility": "shown",
                "operation": "second_wind",
                "tactical_move": False,
            },
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            _bite(world, entry="Paralyzing Touch"),
            _edge("end_turn", world.foe),
        )
    )
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    assert world.where() == ("G8", 0)
    assert _conditions(world) == ["paralyzed"]  # not Prone on landing
    told = _told(world)
    assert told.index("Second Wind") < told.index("Paralyzing Touch"), told
    assert 30 < int(world.state().hit_points.current) + 14 <= 30 + 15
    _delivered(_my_turn(world))
    assert "prone" in _conditions(world)
    assert _ended(world)["status"] == "owed"


def _neutral(result: Any) -> None:
    """The party reads the generic movement refusal (15b-55): never that a
    creature is there, or the held rule that would say so."""
    told = str(result.pipeline_error_summary)
    assert told.endswith(MOVE_REFUSED), told
    assert SHARED_LANDING not in told and "creature" not in told


def test_a_resumed_fall_onto_an_unseen_creature_lands_without_telling(
    live: Any, faces: list[int], caplog: pytest.LogCaptureFixture  # noqa: F811
) -> None:
    """Kept going past the Scimitar, the flier is Paralyzed by the Lich's
    touch at E10, over a creature the party can't see (in no initiative
    order). The resumed delivery has no end of the flier's turn, so its 5-ft
    fall lands there, told as any landing: nothing names or reveals the
    creature. The flier's own end then can't judge a creature outside the
    roster: it is refused with the generic movement words (15b-55), keeping
    nothing, and again on a retry."""
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("monsters.lich.lich", "Paralyzing Touch", "D10"),
        unseen_at="E10",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    faces[:] = [18, 18]
    _delivered(world.turn("I dash past them.", drawn=PAST_LOW))
    assert world.where() == ("F8", 5)
    ready = world.answer("keep_going")
    seen = len(world.rig.seen.writer)
    _delivered(world.resume(ready.sequence_id))
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    assert world.where() == ("E10", 0) and world.flight() is None
    assert _conditions(world) == ["paralyzed"]
    hp = 44 - 5 - 14
    assert int(world.state().hit_points.current) == hp
    # Nothing the Writer was told names or places the unseen creature.
    for _name, content in world.rig.seen.writer[seen:]:
        assert "unseen" not in content and SHARED_LANDING not in content
    unseen = world.map().token("unseen")
    assert unseen is not None and unseen.hidden
    assert SHARED_LANDING not in caplog.text  # no landing held
    revisions = len(world.rig.revisions())
    for _ in range(2):
        result = world.turn("I end my turn.", _edge("end_turn", world.me))
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        _neutral(result)
        assert world.where() == ("E10", 0)
        assert _conditions(world) == ["paralyzed"]
        assert int(world.state().hit_points.current) == hp
        assert len(world.rig.revisions()) == revisions
        unseen = world.map().token("unseen")
        assert unseen is not None and unseen.hidden


def test_a_prone_fall_into_a_creatures_space_owes_nothing_more(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The control: hovering over the wolf, its Bite knocks the flier Prone
    and it falls 5 ft into the wolf's space. Already Prone, it owes nothing
    the shared space would add, so the Turn is delivered."""
    world = _over_the_foe(live, "animals.wolf")
    _delivered(_wolf_turn(world))
    assert world.where() == ("G8", 0)
    assert "prone" in [c.condition.value for c in world.state().conditions or ()]


def test_a_bite_to_0_hit_points_ends_the_flight_and_the_fall_after_it_counts(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """At 3 Hit Points, 10 ft up: the Bite's 5 drops it to 0, Unconscious,
    which ends Draconic Flight (Incapacitated) on the stored sheet; it falls
    10 ft (1d6, 3) after the Bite, and damage at 0 Hit Points is a failed
    Death Saving Throw."""
    world = live(hp=3)
    _aloft(world, 10)
    result = _delivered(_wolf_turn(world))
    assert world.where() == ("B5", 0)
    state = world.state()
    assert state.hit_points.current == 0
    assert world.flight() is None
    assert state.death_state is not None and state.death_state.failures == 1
    assert _World.drawn[-1] == "1d6"  # type: ignore[attr-defined]  # the fall's
    told = [c for _, c in world.rig.seen.writer]
    assert any("Fell 10 ft" in c for c in told), result.pipeline_error_summary
    # Reloaded: a new reader on the store sees what the Turn committed.
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    again = reader.character()
    assert again.stored.state.hit_points == state.hit_points
    assert again.stored.state.death_state == state.death_state
    assert species_traits.standing(again, _FLIGHT) is None
    assert again.stored.state.usage_counters == state.usage_counters


def _lapse_flight(world: _Live) -> None:
    """Draconic Flight gone from the stored sheet between Turns, as its 10
    minutes running out leaves it, the flier still aloft on the map."""
    with world.rig.session_factory() as s:
        stored = state_store.get_character(s, world.rig.sheet.sheet_id)
        assert stored is not None
        effects = tuple(
            e
            for e in stored.state.active_effects or ()
            if (e.source.record_key, e.source.component_key) != _FLIGHT
        )
        state_store.save_state(
            s,
            "character",
            world.rig.sheet.sheet_id,
            stored.state.model_copy(update={"active_effects": effects}),
            expected_revision=stored.revision,
            expected_binding=stored.binding,
            now="t",
        )
        s.commit()
    assert world.flight() is None


def test_a_flight_lost_before_the_turn_falls_first_and_its_hits_follow(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """10 ft up with Draconic Flight gone from the stored sheet between Turns
    (state entering outside a Turn: a settled sheet correction, an older
    store): the next Turn, though the wolf's Bite changes Hit Points, is
    delivered. The fall comes first (R7: when the flight was lost), 1d6 (3)
    on the Hit Points read, then the Bite (5) on the sheet the fall left,
    narrated in that order; a new reader sees the same, and the next Turn
    draws no fall."""
    world = live(hit_points=HitPoints(current=44, maximum=44, temporary=0))
    _aloft(world, 10)
    _lapse_flight(world)
    revisions = len(world.rig.revisions())
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = _wolf_turn(world)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    # Rolled back: no fall, no Bite, no landing.
    assert world.where() == ("B5", 10) and not world.state().conditions
    assert int(world.state().hit_points.current) == 44
    assert len(world.rig.revisions()) == revisions
    assert not any(r.check_label.startswith("Fall") for r in _audits(world))
    writer.raise_exc = None
    _delivered(_wolf_turn(world))
    told = _told(world)
    assert told[0] == "Falling 10 ft" and len(told) > 1, told
    assert world.where() == ("B5", 0)
    state = world.state()
    assert int(state.hit_points.current) == 44 - 3 - 5
    assert "prone" in [c.condition.value for c in state.conditions or ()]
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert reader.character().stored.state.hit_points == state.hit_points
    drawn = list(_World.drawn)  # type: ignore[attr-defined]
    _delivered(world.turn("I get my bearings."))
    assert _World.drawn == drawn  # type: ignore[attr-defined]


def test_a_player_rolled_fall_from_a_flight_lost_before_the_turn_asks_first(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """Player-rolled, the predated fall's 1d6 is the Sojourner's. The fall
    happened before anything the Turn does, so it is that Turn's only
    operation (README limitation 2, lifted): the Turn the wolf would bite is
    delivered with the landing and the question alone. No model is asked, no
    Bite resolves and no die is drawn. The Sojourner's 3 lands once (a second
    resume refused, one audit row, a fresh reader agrees), and the Bite is
    then ordinary play on the Hit Points the fall left. A failed narration of
    the asking Turn keeps nothing."""
    world = live(hit_points=HitPoints(current=44, maximum=44, temporary=0), player=True)
    _aloft(world, 10)
    _lapse_flight(world)
    revisions = len(world.rig.revisions())
    before = list(_World.drawn)  # type: ignore[attr-defined]
    asked: list[int] = []
    scripted = world.adjudication.adjudicate
    world.adjudication.adjudicate = (  # type: ignore[method-assign]
        lambda *a, **k: asked.append(1) or scripted(*a, **k)
    )
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = _wolf_turn(world)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.where() == ("B5", 10) and not world.state().conditions
    assert len(world.rig.revisions()) == revisions
    assert world.sequences.current(world.rig.story_id) is None
    writer.raise_exc = None
    with world.rig.session_factory() as s:
        turn_before = coordination.read(s, world.rig.story_id).document
    _delivered(_wolf_turn(world))
    assert not asked  # no model was asked, on either attempt
    # The Sojourner is told first that what they stated hasn't happened.
    assert _told(world) == ["Your action waits", "Falling 10 ft"], _told(world)
    last = [c for n, c in world.rig.seen.writer if n == "rpg_adjudication"][-1]
    assert "what you said you would do has not happened" in last
    notes = [c for n, c in world.rig.seen.writer if n == "rpg_action_deferred"]
    assert len(notes) == 1 and "was not taken: do not narrate it" in notes[0]
    assert turn_before.active is not None  # the hero's turn, begun
    assert world.where() == ("B5", 0)
    assert int(world.state().hit_points.current) == 44  # no Bite, no fall yet
    assert _World.drawn == before  # type: ignore[attr-defined]  # the die is theirs
    ready = world.roll(3)
    _delivered(world.resume(ready.sequence_id))
    frames = [c for n, c in world.rig.seen.writer if n == "rpg_resume_continuation"]
    assert "was not taken: do not narrate it" in frames[-1], frames[-1]
    # Nothing of the turn was spent: it is still the hero's, its uses unchanged.
    with world.rig.session_factory() as s:
        turn_after = coordination.read(s, world.rig.story_id).document
    assert (turn_after.active, turn_after.uses) == (
        turn_before.active,
        turn_before.uses,
    )
    state = world.state()
    assert int(state.hit_points.current) == 44 - 3
    assert "prone" in [c.condition.value for c in state.conditions or ()]
    assert _World.drawn == before  # type: ignore[attr-defined]
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1
    reader = _Pass(world.rig.session_factory, selected_index())
    reader.sheet_id = world.adjudication.sheet_id
    assert reader.character().stored.state.hit_points == state.hit_points
    _delivered(_wolf_turn(world))
    assert int(world.state().hit_points.current) == 44 - 3 - 5


def test_draconic_flights_ten_minutes_end_on_a_hit_turn_and_the_fall_follows(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The production timed end: the GameMaster attests 600 seconds of
    Draconic Flight (its whole span) on the Turn the wolf bites. The flight
    ends as that Turn's record, so the flier falls after the Turn's records
    (R7 on the hit's Turn, as any record-caused loss), on the Hit Points they
    leave: 44 − 5 (Bite) − 3 (10-ft fall), Prone, the effect gone."""
    world = live(hit_points=HitPoints(current=44, maximum=44, temporary=0))
    _aloft(world, 10)
    standing = world.flight()
    assert standing is not None
    result = world.turn(
        "I keep flying as the wolf lunges.",
        {
            "check_label": "Draconic Flight",
            "subsystem_tag": "feature",
            "visibility": "shown",
            "operation": "species_trait",
            "species_trait": "draconic_flight",
            "species_trait_step": "elapsed",
            "attestation": {
                "instance_id": standing.instance_id,
                "elapsed_seconds": 600,
            },
        },
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _bite(world),
        _edge("end_turn", world.foe),
    )
    _delivered(result)
    assert world.flight() is None
    _fell_after_the_bite(world, 10)
    assert world.where() == ("B5", 0)
    state = world.state()
    assert int(state.hit_points.current) == 44 - 5 - 3
    assert "prone" in [c.condition.value for c in state.conditions or ()]
    assert sum(r.check_label.startswith("Fall") for r in _audits(world)) == 1


def _paused_end_turn(world: _Live, gm: Any, drawn: DrawnRoute | None = PAST_LOW) -> Any:
    """The Turn that flies *drawn*. The GameMaster (*gm*, answering the size
    question too) takes every Opportunity Attack (the goblin's Scimitar at
    F8, the Lich's touch at E10), then the hero's own turn ends. On PAST_LOW
    that end comes after the pause at F8, so it resolves on resume."""

    def adjudicate(ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        gm.rolls[:] = [
            *(
                _bite(
                    world,
                    t.trigger_id,
                    (
                        "Scimitar"
                        if t.reactor.subject_id == world.wolf
                        else "Paralyzing Touch"
                    ),
                    by=t.reactor,
                )
                for t in kw.get("triggers") or ()
            ),
            _edge("end_turn", world.me),
        ]
        kw["provider"] = gm
        return world.adjudication.service.adjudicate(ctx, state, sheet, dice, **kw)

    world.adjudication.adjudicate = adjudicate  # type: ignore[method-assign]
    return world.rig.turn("I dash past them.", drawn)


def _plan_sizes(world: _Live) -> list[Any]:
    """The sizes the paused sequence carries on its persisted proposals."""
    from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM

    with world.rig.session_factory() as s:
        [row] = s.query(ActionResolutionSequenceORM).filter_by(
            story_id=str(world.rig.story_id)
        )
        plan = json.loads(row.plan_json)
    return [b for p in plan["proposals"] for b in p.get("bystander_sizes") or ()]


@pytest.mark.parametrize("hidden", [False, True])
@pytest.mark.parametrize(("size", "status"), [("medium", "owed"), ("tiny", "exempt")])
def test_a_size_established_before_a_pause_is_used_on_resume(
    live: Any,
    faces: list[int],  # noqa: F811
    caplog: pytest.LogCaptureFixture,
    size: str,
    status: str,
    hidden: bool,
) -> None:
    """README limitations 3 and 5 in ordinary play (ADR-015b 15b-56). The
    miller, a creature the story placed at E10 with no instance, seen by the
    party or hidden from it, stands under the flier's route. The Scimitar's
    hit at F8 pauses the move ("keep going?"). The hero's own end comes
    after that pause, so it resolves on resume, which asks no GameMaster.
    The flier may come down at E10, where the Lich waits, so the size is
    asked once, privately, before any die. It is durable on the paused
    sequence, and the Sojourner is never asked. Kept going, the Lich's touch
    Paralyzes the flier at E10, and it falls 5 ft into the miller's space.
    The resumed end is judged on that landing (no longer held) with the size
    the pause carried (Medium: Prone; Tiny: not). The resume asks nothing
    more and commits the size as the story's ``size`` event. Nothing the
    party reads states the size or its basis; hidden, nothing names it."""
    import logging

    from tests.pipeline.rpg.test_m2_bystander_sizes import _GM, BASIS, TOKEN, _answer

    caplog.set_level(logging.DEBUG)
    miller = Token(
        token_id=TOKEN,
        glyph="b",
        ref=f"story:{TOKEN}",
        side="hostile" if hidden else "neutral",
        label="The miller",
        square=coords.parse("E10"),
        hidden=hidden,
    )
    world = live(
        on_map=True,
        foe="monsters.goblins.goblin_warrior",
        entry="Scimitar",
        second=("monsters.lich.lich", "Paralyzing Touch", "D10"),
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
        also=(miller,),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    gm = _GM([], [_answer(size)])
    faces[:] = [18, 18]  # both attacks hit
    _delivered(_paused_end_turn(world, gm))
    assert world.where() == ("F8", 5)
    assert len(gm.asked) == 1  # asked once, before the pause
    [carried] = _plan_sizes(world)  # a fresh read of the stored sequence
    assert (carried["token"], carried["size"]) == (TOKEN, size)
    view = world.sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert "size" not in view.pending_decision.prompt.lower()  # never the player's
    seen = len(world.rig.seen.writer)
    ready = world.answer("keep_going")
    # A failed narration of the resume whose end lapses saves no size.
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    with world.rig.session_factory() as s:
        assert coordination.read(s, world.rig.story_id).document.sizes == ()
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    with world.rig.session_factory() as s:
        kept = coordination.read(s, world.rig.story_id).document.sizes
    assert [(f.token, f.size.value) for f in kept] == [(TOKEN, size)]  # once
    assert len(gm.asked) == 1  # the resume asked nothing
    _fell_after_the_bite(world, 5, "Paralyzing Touch")
    assert world.where() == ("E10", 0)
    # The hit stopped the move, so the Turn's planned end lapsed: the
    # Sojourner's turn goes on, and nothing is Prone yet.
    assert _conditions(world) == ["paralyzed"]
    _delivered(_paused_end_turn(world, gm, None))  # no move: the end alone
    assert len(gm.asked) == 1  # the size established before the pause
    assert ("prone" in _conditions(world)) is (status == "owed")
    assert _ended(world)["status"] == status
    if hidden:
        for _name, content in world.rig.seen.writer[seen:]:
            assert TOKEN not in content and "miller" not in content.lower()
    with world.rig.session_factory() as s:
        remembered = coordination.read(s, world.rig.story_id).document.sizes
    assert [(f.token, f.size.value) for f in remembered] == [(TOKEN, size)]
    # The miller is in the party's sight; its size and the basis are not.
    for _name, content in world.rig.seen.writer:
        assert BASIS not in content and "broad-shouldered" not in content
    assert BASIS not in caplog.text


def test_a_changed_flight_authority_refuses_the_hit_turn_aloft_and_keeps_nothing(
    live: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The hero lane's certificate on this path: aloft, the flight pin
    changed (``capability.FLIGHT_FINGERPRINT``), a Turn whose Bite knocks it
    Prone can decide neither staying up nor falling, so it is not delivered
    and nothing of it is kept."""
    world = live()
    _aloft(world)
    monkeypatch.setattr(capability, "FLIGHT_FINGERPRINT", "0" * 64)
    hp = int(world.state().hit_points.current)
    revisions = len(world.rig.revisions())
    result = _wolf_turn(world)
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    assert int(world.state().hit_points.current) == hp
    assert len(world.rig.revisions()) == revisions
    assert world.where() == ("B5", 5)
    assert not world.state().conditions


def _flight_elapsed(world: _Live) -> dict[str, Any]:
    standing = world.flight()
    assert standing is not None
    return {
        "check_label": "Draconic Flight",
        "subsystem_tag": "feature",
        "visibility": "shown",
        "operation": "species_trait",
        "species_trait": "draconic_flight",
        "species_trait_step": "elapsed",
        "attestation": {"instance_id": standing.instance_id, "elapsed_seconds": 600},
    }


_SECOND_WIND = {
    "check_label": "Second Wind",
    "subsystem_tag": "healing",
    "visibility": "shown",
    "operation": "second_wind",
    "tactical_move": False,
}


def _landed_in_the_wolfs_space(live: Any, player: bool) -> _Live:
    """Hovering 5 ft over the wolf, the flight's ten minutes run out on the
    wolf's turn, after the hero's own end: it falls 5 ft into the wolf's
    space (no damage, so not Prone), and the round comes back to it."""
    world = live(
        on_map=True,
        player=player,
        hit_points=HitPoints(current=30, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up over it.", drawn=OVER_FOE))
    assert world.where() == ("G8", 5)
    _delivered(
        world.turn(
            "I hover as the wolf circles.",
            _edge("end_turn", world.me),
            _edge("begin_turn", world.foe),
            _flight_elapsed(world),
            _edge("end_turn", world.foe),
        )
    )
    assert world.where() == ("G8", 0)
    assert "prone" not in _conditions(world)
    # The wolf's own end came after the landing, so it is judged on the
    # landed map: Medium in the hero's space, it is Prone (residual 3's sibling).
    assert _told(world).index("Falling 5 ft") < len(_told(world)) - 1
    assert _ended(world)["status"] == "owed"
    _delivered(world.turn("My turn comes round.", _edge("begin_turn", world.me)))
    return world


def _hovering_over(live: Any, foe: str) -> _Live:
    world = live(
        on_map=True, foe=foe, hit_points=HitPoints(current=30, maximum=44, temporary=0)
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up over it.", drawn=OVER_FOE))
    assert world.where() == ("G8", 5)
    return world


def _grounded_on_its_turn(world: _Live, *between: dict[str, Any]) -> Any:
    """The flight runs out on the foe's turn; *between*, then its end."""
    return world.turn(
        "I hover as it circles.",
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _flight_elapsed(world),
        *between,
        _edge("end_turn", world.foe),
    )


def _foe_conditions(world: _Live) -> list[str]:
    with world.rig.session_factory() as s:
        stored = state_store.get_creature(s, world.wolf)
    assert stored is not None
    return [c.condition.value for c in stored.state.conditions or ()]


@pytest.mark.parametrize(
    ("foe", "status"),
    [
        ("animals.wolf", "owed"),  # Medium in the Medium hero's space
        ("animals.rat", "exempt"),  # Tiny
        ("animals.riding_horse", "exempt"),  # Large: larger than the hero
    ],
)
def test_a_creatures_end_after_the_fliers_landing_is_judged_on_the_landed_map(
    live: Any, faces: list[int], foe: str, status: str  # noqa: F811
) -> None:
    """The flight ends on the foe's turn with the hero hovering over it: the
    hero falls into its space then, before the foe's own end, which is judged
    on the landed map (not the map with the hero aloft): Prone unless the
    foe is Tiny or larger than the hero. The fall is told where it happened."""
    world = _hovering_over(live, foe)
    _delivered(_grounded_on_its_turn(world))
    assert world.where() == ("G8", 0)
    told = _told(world)
    assert told.index("Falling 5 ft") == len(told) - 2, told  # before its end
    assert _ended(world)["status"] == status
    assert ("prone" in _foe_conditions(world)) is (status == "owed")
    assert "prone" not in _conditions(world)


def test_a_creatures_end_after_it_steps_clear_of_the_landing_is_unchanged(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """A real operation between the grounding and the foe's end: the Lich's
    touch grounds the hero over it, then it steps from under the landing to
    F8. On the landed map it still ends alone, so its judgement stands and the
    Turn is delivered, the hero landed at G8 (the move started in the
    landing square, so it entered none the landed hero holds)."""
    world = _over_the_foe(live, "monsters.lich.lich")
    _delivered(
        world.turn(
            "I hover.", _edge("end_turn", world.me), _edge("begin_turn", world.foe)
        )
    )
    _delivered(
        world.turn(
            "It touches me and drifts aside.",
            _bite(world, entry="Paralyzing Touch"),
            _lich_moves(world, "F8"),
            _edge("end_turn", world.foe),
        )
    )
    assert world.where() == ("G8", 0)
    lich = world.map().token(fixture.GOBLIN)
    assert lich is not None and lich.square is not None
    assert coords.label(lich.square) == "F8"
    assert _ended(world)["status"] == "alone"
    assert "prone" not in _foe_conditions(world)


def test_a_creatures_end_after_the_landing_and_its_bite_on_the_flier_is_withheld(
    live: Any, faces: list[int], caplog: pytest.LogCaptureFixture  # noqa: F811
) -> None:
    """The wolf bites the grounded hero before its own end: its end, judged
    on the map with the hero aloft, would owe Prone on the landed map, and
    the Bite's damage can't be ordered with the fall's landing. That Turn is
    withheld with the generic movement refusal: nothing is kept (no landing,
    no Bite, no flight spent, no sequence)."""
    world = _hovering_over(live, "animals.wolf")
    revisions = len(world.rig.revisions())
    faces[:] = [18, 3]  # the Bite hits
    result = _grounded_on_its_turn(world, _bite(world))
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    _neutral(result)
    assert SHARED_LANDING in caplog.text  # held here, the reason logged only
    assert world.where() == ("G8", 5)
    assert int(world.state().hit_points.current) == 30
    assert world.flight() is not None
    assert len(world.rig.revisions()) == revisions
    assert world.sequences.current(world.rig.story_id) is None
    assert _foe_conditions(world) == []
    _delivered(_grounded_on_its_turn(world))  # the same Turn, without the Bite


def test_a_tiny_creatures_end_after_its_bite_on_the_landed_flier_is_exempt(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """The precision control for the withheld Bite: a Tiny rat, not the
    wolf. Landed on, it owes no Prone either way, so only its record changes
    (``exempt``, not ``alone``): the Turn is delivered, the fall left after
    the Bite it can't be ordered with."""
    world = _hovering_over(live, "animals.rat")
    faces[:] = [18, 1]  # the Bite hits
    _delivered(_grounded_on_its_turn(world, _bite(world)))
    assert world.where() == ("G8", 0)
    assert int(world.state().hit_points.current) < 30
    assert _ended(world)["status"] == "exempt"
    assert _foe_conditions(world) == []


#: Up to hover 10 ft over the foe at G8: a fall with a die.
HIGH_OVER_FOE = DrawnRoute(squares=OVER_FOE.squares, z_ft=(0, 5, 10, 10, 10, 10))


@pytest.mark.parametrize(
    ("foe", "withheld"), [("animals.wolf", True), ("animals.rat", False)]
)
def test_a_creatures_end_after_a_landing_whose_die_waits(
    live: Any,
    faces: list[int],  # noqa: F811
    caplog: pytest.LogCaptureFixture,
    foe: str,
    withheld: bool,
) -> None:
    """In a player-rolled story a 10-ft fall asks the Sojourner's die, so it
    resolves after the Turn's records are delivered. The foe's end after the
    landing would owe Prone on the landed map if the hero lives: that waits on
    the die, so the Turn is withheld (nothing kept, no sequence). A Tiny foe
    owes none either way, so its Turn is delivered and the die asked."""
    world = live(
        on_map=True,
        foe=foe,
        player=True,
        hit_points=HitPoints(current=30, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up over it.", drawn=HIGH_OVER_FOE))
    assert world.where() == ("G8", 10)
    revisions = len(world.rig.revisions())
    result = _grounded_on_its_turn(world)
    if not withheld:
        _delivered(result)
        view = world.sequences.current(world.rig.story_id)
        assert view is not None and view.pending_roll is not None  # the fall's die
        assert _foe_conditions(world) == []
        return
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    _neutral(result)
    assert SHARED_LANDING in caplog.text
    assert world.where() == ("G8", 10) and world.flight() is not None
    assert len(world.rig.revisions()) == revisions
    assert world.sequences.current(world.rig.story_id) is None
    assert _foe_conditions(world) == []


#: Up to hover 5 ft over F8, beside the foe at G8.
BESIDE_FOE = DrawnRoute(squares=("B5", "C6", "D7", "E8", "F8"), z_ft=(0, 5, 5, 5, 5))


def test_a_creatures_move_into_the_landed_fliers_square_is_withheld(
    live: Any, faces: list[int], caplog: pytest.LogCaptureFixture  # noqa: F811
) -> None:
    """The Lich's touch grounds the hero hovering beside it, then it steps
    into F8, the square the hero fell into: that move was planned with the
    hero aloft there. The Turn is withheld, nothing kept."""
    world = live(
        on_map=True,
        foe="monsters.lich.lich",
        hit_points=HitPoints(current=44, maximum=44, temporary=0),
    )
    _delivered(world.turn("I spread my spectral wings.", _start_flight()))
    _delivered(world.turn("I fly up beside it.", drawn=BESIDE_FOE))
    assert world.where() == ("F8", 5)
    _delivered(
        world.turn(
            "I hover.", _edge("end_turn", world.me), _edge("begin_turn", world.foe)
        )
    )
    revisions = len(world.rig.revisions())
    result = world.turn(
        "It touches me and steps under me.",
        _bite(world, entry="Paralyzing Touch"),
        _lich_moves(world, "F8"),
        _edge("end_turn", world.foe),
    )
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    _neutral(result)
    assert SHARED_LANDING in caplog.text
    assert world.where() == ("F8", 5) and not world.state().conditions
    assert len(world.rig.revisions()) == revisions


def _my_end_judged(world: _Live) -> Any:
    """The hero's ``end_turn`` judgement of the shared space, as the
    sequence's stored records hold it (a resumed edge draws no audit row)."""
    from afterworlds.persistence.orm.rpg import ActionResolutionSequenceORM
    from afterworlds.pipeline.rpg import shared_space

    with world.rig.session_factory() as s:
        [row] = s.query(ActionResolutionSequenceORM).filter_by(
            story_id=str(world.rig.story_id)
        )
        records = json.loads(row.records_json)
    mine = [
        m[shared_space.COMPONENT]
        for r in records
        if isinstance(m := json.loads(r["modifiers_json"]), dict)
        and shared_space.COMPONENT in m
        and m.get("subject", {}).get("kind") == "character"
    ]
    assert len(mine) == 1, mine
    return mine[0]


def _paused_second_wind(world: _Live) -> Any:
    """In a player-rolled story, Second Wind's 1d10 is the Sojourner's, so
    the Turn pauses before the hero's end; the wolf's turn follows."""
    return world.turn(
        "I catch my breath.",
        _SECOND_WIND,
        _edge("end_turn", world.me),
        _edge("begin_turn", world.foe),
        _bite(world),
        _edge("end_turn", world.foe),
    )


def test_a_resumed_end_in_a_creatures_space_is_prone_before_the_bite_after_it(
    live: Any, faces: list[int]  # noqa: F811
) -> None:
    """README limitation 4 in ordinary play. The hero starts its turn in the
    wolf's space (landed there 5 ft on the wolf's turn: not Prone). Its
    Second Wind die is its own, so the Turn pauses before its end, and the
    wolf's turn follows on the same Turn. The resume judges the hero's end in
    operation order on the map it reads (ADR-015b 15b-50 note): Prone there,
    before the wolf's Bite resolves. The wolf is Prone too (its own end in
    the hero's space, after the landing), so the Bite's Disadvantage meets
    the Advantage of a Prone target within 5 ft: one d20 (without the hero's
    Prone in order it would be ``2d20kl1``). Once this Turn was the refusal
    ``shared_space.LATER``. A failed narration keeps the dice, the retry
    serves them, nothing is drawn or healed twice, and a second resume is
    refused."""
    world = _landed_in_the_wolfs_space(live, player=True)
    _delivered(_paused_second_wind(world))
    assert "prone" not in _conditions(world)
    before = list(_World.drawn)  # type: ignore[attr-defined]
    faces[:] = [18, 3]
    ready = world.roll(4)
    drawn = _World.drawn[len(before) :]  # type: ignore[attr-defined]
    assert drawn == ["1d20", "1d6"], drawn  # Advantage and Disadvantage cancel
    writer = world.rig.orch._writer_service  # noqa: SLF001
    writer.raise_exc = RuntimeError("writer down")
    failed = world.resume(ready.sequence_id)
    assert failed.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "prone" not in _conditions(world)
    assert int(world.state().hit_points.current) == 30
    writer.raise_exc = None
    _delivered(world.resume(ready.sequence_id))
    assert _World.drawn[len(before) :] == drawn  # type: ignore[attr-defined]
    assert "prone" in _conditions(world)
    assert _my_end_judged(world)["status"] == "owed"
    # Second Wind 4 + 5, then the Bite's 3 + 2.
    assert int(world.state().hit_points.current) == 30 + 9 - 5
    assert [r.check_label for r in _audits(world)].count("Second Wind") == 1
    assert world.resume(ready.sequence_id).disposition is not (
        PipelineDisposition.DELIVERED
    )


def test_a_map_moved_after_the_resume_judged_the_end_refuses_its_delivery(
    live: Any, faces: list[int], monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """The stale guard: the replay judged the hero's end on the map revision
    it read, and the delivery finds the map moved since, so it refuses and
    applies nothing. On the map the replay read, it delivers."""
    world = _landed_in_the_wolfs_space(live, player=True)
    _delivered(_paused_second_wind(world))
    faces[:] = [18, 3]
    ready = world.roll(4)
    spatial_service = world.rig.orch._spatial  # noqa: SLF001
    real = spatial_service.prepare

    def moved(*a: Any, **k: Any) -> Any:
        scene = real(*a, **k)
        bumped = scene.revision.model_copy(
            update={"revision": scene.revision.revision + 1}
        )
        return dataclasses.replace(scene, revision=bumped)

    monkeypatch.setattr(spatial_service, "prepare", moved)
    refused = world.resume(ready.sequence_id)
    assert refused.disposition is PipelineDisposition.PIPELINE_ERROR
    assert "map changed" in str(refused.pipeline_error_summary)
    assert "prone" not in _conditions(world)
    assert int(world.state().hit_points.current) == 30
    monkeypatch.setattr(spatial_service, "prepare", real)
    _delivered(world.resume(ready.sequence_id))
    assert "prone" in _conditions(world)
