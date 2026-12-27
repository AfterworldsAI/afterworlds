"""Combat entry through ordinary RPG play (CRD Issue 15d, #231; Owner
decisions of 2026-12-06) on the published accepted release.

Every Turn goes through ``POST /api/stories/{id}/turns`` on the product app;
only the GameMaster's proposals and, where a test says so, backend dice are
scripted. A creature the story narrates has no mechanical instance until it
is a combatant: at Initiative, or when it joins a fight under way at the
start of a round.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from afterworlds.mapper import fixture, store, views
from afterworlds.mapper.models import (
    CoarsePlacement,
    PlaceCoarse,
    Relate,
    Relation,
    Token,
)
from afterworlds.mapper.updates import UpdateRefused
from afterworlds.models.dnd5e_state import TurnCoordination
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import NewCombatant, SubjectRef, TokenBinding
from afterworlds.pipeline.rpg import disclosure, encounters
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.spatial_turn import SpatialTurnService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    _attack,
    _edge_roll,
    _request_text,
    _rows,
    _rpg_story,
    _turn,
    _turns,
    _wolf_and_club,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_rpg_actions_on_published_release import (
    _advanced,
    _pending,
    _resume,
    _roll,
    _sheet,
)
from tests.services.dnd5e_state.builders import real_index

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
GOBLIN = "monsters.goblins.goblin_warrior"
WOLF = "animals.wolf"
NOW_AT = datetime(2026, 12, 5, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _ref(subject_id: str, kind: str = "creature") -> dict[str, str]:
    return {"kind": kind, "subject_id": subject_id}


def _new(name: str, template: str = GOBLIN, **over: Any) -> dict[str, Any]:
    """A newcomer under a placeholder id no store knows."""
    return {"subject": _ref(str(uuid4())), "name": name, "template": template, **over}


def _entry(
    operation: str,
    combatants: list[dict[str, str]],
    tie_order: list[dict[str, str]],
    newcomers: tuple[dict[str, Any], ...] = (),
    surprised: tuple[dict[str, str], ...] = (),
    visibility: str = "shown",
) -> dict[str, Any]:
    return {
        "check_label": "Initiative",
        "subsystem_tag": "combat",
        "visibility": visibility,
        "operation": operation,
        "encounter": {
            "combatants": combatants,
            "surprised": list(surprised),
            "tie_order": tie_order,
            "newcomers": list(newcomers),
        },
    }


def _creatures(client: TestClient, story: str) -> list[Any]:
    rows = _rows(
        client,
        "SELECT creature_id, display_name, revision, document, projection_uuid"
        " FROM dnd5e_creatures WHERE story_id = :s ORDER BY display_name",
        s=story,
    )
    return [
        (
            r.creature_id,
            r.display_name,
            r.revision,
            r.document if isinstance(r.document, dict) else json.loads(r.document),
        )
        for r in rows
    ]


def _coordination(client: TestClient, story: str) -> TurnCoordination:
    with client.app.state.session_factory() as s:
        return coordination.read(s, UUID(story)).document


def _order(client: TestClient, story: str) -> list[tuple[str, int]]:
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    return [(str(e.subject.subject_id), e.total) for e in encounter.order]


def _edge_kinds(client: TestClient, story: str) -> list[str]:
    with client.app.state.session_factory() as s:
        return [e.kind for _, e in coordination.logged(s, UUID(story))]


def _replays(client: TestClient, story: str) -> bool:
    """The stored coordination is what its event log rebuilds."""
    with client.app.state.session_factory() as s:
        return (
            coordination.replay(coordination.logged(s, UUID(story)))
            == coordination.read(s, UUID(story)).document
        )


def _d20(monkeypatch: pytest.MonkeyPatch, *faces: int) -> list[str]:
    """Backend dice: each d20 thrown takes the next of *faces* (then 10);
    any other die shows 2."""
    queue = list(faces)

    def show(expression: str) -> tuple[int, ...]:
        count, _, rest = expression.partition("d")
        if not rest.startswith("20"):
            return (2,) * int(count)
        return tuple(queue.pop(0) if queue else 10 for _ in range(int(count)))

    return scripted_dice(monkeypatch, show)


def _provenance(client: TestClient, story: str, operation: str) -> dict[str, Any]:
    rows = _rows(
        client,
        "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
        " ORDER BY global_sequence",
        s=story,
    )
    found = [
        json.loads(r.modifiers_json)
        for r in rows
        if json.loads(r.modifiers_json).get("operation") == operation
    ]
    assert found, f"no {operation} audit row"
    return dict(found[-1])


def _round(client: TestClient, gm: GM, story: str) -> None:
    """Every combatant takes an empty turn: the round under way finishes."""
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    for _ in range(len(encounter.order) - encounter.upcoming):
        doc = _coordination(client, story).encounter
        assert doc is not None
        nxt = doc.next_subject
        gm.append(
            [
                _edge_roll("begin_turn", str(nxt.subject_id), nxt.kind),
                _edge_roll("end_turn", str(nxt.subject_id), nxt.kind),
            ]
        )
        body = _turn(client, story, "The turn passes.")
        assert body["disposition"] == "delivered", body["pipeline_error_summary"]


# ---------------------------------------------------------------------------
# Entry at Initiative
# ---------------------------------------------------------------------------


def test_a_narrated_creature_enters_at_initiative_and_acts_on_its_stat_block(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The story has narrated a goblin; nothing mechanical exists. The
    GameMaster starts combat naming it as a newcomer: its instance is created
    with the Initiative order, under the story's exact binding, and on its
    turn it attacks with the Goblin Warrior's printed Scimitar."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    assert _creatures(client, story) == []
    _d20(monkeypatch, 1, 20)  # the hero, then the goblin

    goblin = _new("Grik")
    refs = [_ref(hero, "character"), goblin["subject"]]
    gm.append([_entry("start_encounter", refs, refs[::-1], (goblin,))])
    body = _turn(client, story, "I draw steel as the goblin snarls.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    # The GameMaster was shown the stat blocks it may name.
    assert f'"{GOBLIN}"' in _request_text("rpg_adjudication")

    ((creature_id, name, revision, document),) = _creatures(client, story)
    assert creature_id != goblin["subject"]["subject_id"]  # code mints the id
    assert (name, revision) == ("Grik", 1)
    assert document["template_record_key"] == GOBLIN
    assert document["hit_points"] == {
        **document["hit_points"],
        "current": 10,
        "maximum": 10,
        "temporary": 0,
    }
    (bound,) = _rows(
        client,
        "SELECT projection_uuid, override_set_uuid FROM dnd5e_creatures"
        " WHERE creature_id = :c",
        c=creature_id,
    )
    binding = real_index().binding
    assert (bound.projection_uuid, bound.override_set_uuid) == (
        str(binding.mechanical_projection_uuid),
        str(binding.override_set_uuid),
    )
    order = _order(client, story)
    assert [s for s, _ in order] == [creature_id, hero]
    assert order[0][1] == 22  # 20 + the printed Dexterity modifier (+2)
    # The creation is reconstructable from the audit row and the event log.
    started = _provenance(client, story, "start_encounter")
    assert started["admitted"] == [
        {
            "subject_id": creature_id,
            "name": "Grik",
            "template": GOBLIN,
            "hit_points": 10,
            "treat_as_character": False,
        }
    ]
    assert _edge_kinds(client, story) == ["start_encounter"]
    assert _replays(client, story)

    # Its own turn: the scene now lists it, and it attacks on its stat block.
    gm.append(
        [
            _edge_roll("begin_turn", creature_id),
            {
                "check_label": "Scimitar",
                "subsystem_tag": "attack",
                "visibility": "shown",
                "operation": "creature_attack",
                "creature_attack": {
                    "attacker": _ref(creature_id),
                    "entry": "Scimitar",
                    "target": _ref(hero, "character"),
                    "range": "within_reach",
                    "cover": "none",
                    "attacker_light": "bright",
                    "target_light": "bright",
                    "target_within_5_feet": True,
                    "allies_within_5_feet_of_target": [],
                },
            },
        ]
    )
    _d20(monkeypatch, 3)  # a miss: no damage to resolve
    body = _turn(client, story, "The goblin lunges.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert creature_id in _request_text("rpg_adjudication")
    attack = _provenance(client, story, "creature_attack")
    assert attack["visible_total"] == 4  # the Goblin Warrior's printed +4
    assert len(_creatures(client, story)) == 1


def test_two_individuals_on_one_stat_block_keep_independent_state(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    _, club = _wolf_and_club(client, story)  # the hero's Club; the wolf sits out
    _d20(monkeypatch, 20, 1)  # the hero first; the goblins share one roll
    one, two = _new("Grik"), _new("Snag")
    refs = [_ref(hero, "character"), one["subject"], two["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (one, two))])
    body = _turn(client, story, "Two goblins rush me.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]

    creatures = {name: (cid, doc) for cid, name, _, doc in _creatures(client, story)}
    grik, snag = creatures["Grik"][0], creatures["Snag"][0]
    assert grik != snag
    order = dict(_order(client, story))
    assert order[grik] == order[snag] == 3  # identical creatures, one roll

    _d20(monkeypatch, 19)
    gm.append([_edge_roll("begin_turn", hero, "character"), _attack(grik, club)])
    body = _turn(client, story, "I club the nearer goblin.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    after = {name: doc for _, name, _, doc in _creatures(client, story)}
    assert after["Grik"]["hit_points"]["current"] < 10
    assert after["Snag"]["hit_points"]["current"] == 10
    assert after["Wolf"]["hit_points"]["current"] == 11


def test_an_uninvolved_bystander_gets_no_instance(client: TestClient, gm: GM) -> None:
    """The innkeeper is narrated and stays out of the fight: only the
    combatant is instantiated. A newcomer who is not a combatant is refused
    before anything is created."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    gm.append([])  # a narrative mention alone proposes nothing
    body = _turn(client, story, "I nod to the innkeeper and the goblin by the fire.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert _creatures(client, story) == []

    goblin, innkeeper = _new("Grik"), _new("Innkeeper", "monsters.commoner")
    refs = [_ref(hero, "character"), goblin["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (goblin, innkeeper))])
    body = _turn(client, story, "The goblin attacks.")
    assert body["disposition"] == "pipeline_error", body
    assert "[invalid_selection]" in body["pipeline_error_summary"]
    assert _creatures(client, story) == []

    gm.append([_entry("start_encounter", refs, refs, (goblin,))])
    body = _turn(client, story, "The goblin attacks.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert [name for _, name, _, _ in _creatures(client, story)] == ["Grik"]


# ---------------------------------------------------------------------------
# Retry and failed resolution
# ---------------------------------------------------------------------------


def test_a_failed_entry_admits_no_one_and_a_retry_admits_each_once(
    client: TestClient, gm: GM
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    goblin = _new("Grik")
    # One admissible newcomer beside one with no such stat block.
    ghost = _new("Ghost", "monsters.no_such_block")
    refs = [_ref(hero, "character"), goblin["subject"], ghost["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (goblin, ghost))])
    body = _turn(client, story, "They attack.")
    assert body["disposition"] == "pipeline_error", body
    assert "[invalid_selection]" in body["pipeline_error_summary"]
    assert _creatures(client, story) == []
    assert _coordination(client, story).encounter is None
    assert _edge_kinds(client, story) == [] and _turns(client) == 0

    refs = refs[:2]
    gm.append([_entry("start_encounter", refs, refs, (goblin,))])
    assert _turn(client, story, "It attacks.")["disposition"] == "delivered"
    assert len(_creatures(client, story)) == 1

    # The same proposal delivered again: combat is already tracked, so
    # nothing is admitted a second time.
    gm.append([_entry("start_encounter", refs, refs, (goblin,))])
    body = _turn(client, story, "It attacks.")
    assert body["disposition"] == "pipeline_error", body
    assert len(_creatures(client, story)) == 1
    assert _edge_kinds(client, story) == ["start_encounter"]


def test_a_second_delivery_of_one_entry_cannot_create_the_instance_twice(
    client: TestClient,
) -> None:
    """The instance is keyed by the id the Turn named: creating it again,
    whatever path redelivers the Turn, fails and rolls back."""
    story = _rpg_story(client)
    factory = client.app.state.session_factory
    with factory() as s:
        actor = load_turn_character(s, UUID(_sheet(client, story)), now=NOW)
    new = NewCombatant(
        subject=SubjectRef(kind="creature", subject_id=uuid4()),
        name="Grik",
        template=GOBLIN,
    )
    made = encounters.newcomer(UUID(story), new, actor)
    place = SimpleRecord(made.subject_id)
    with factory() as s:
        encounters.admit(s, UUID(story), [place], [made], now=NOW)
        s.commit()
    with factory() as s, pytest.raises(sa.exc.IntegrityError):
        encounters.admit(s, UUID(story), [place], [made], now=NOW)
    assert len(_creatures(client, story)) == 1
    # A newcomer whose operation is not delivered is left unmade.
    other = encounters.newcomer(
        UUID(story), new.model_copy(update={"subject": _subject()}), actor
    )
    with factory() as s:
        encounters.admit(s, UUID(story), [place], [other], now=NOW)
        s.commit()
    assert len(_creatures(client, story)) == 1


def _subject() -> SubjectRef:
    return SubjectRef(kind="creature", subject_id=uuid4())


class SimpleRecord:
    """A delivered record whose encounter event puts one subject in order."""

    def __init__(self, subject_id: UUID) -> None:
        from afterworlds.models.rpg import EncounterEvent, InitiativePlace

        self.tokens_bound: tuple[TokenBinding, ...] = ()
        self.encounter_event = EncounterEvent(
            kind="join",
            order=(
                InitiativePlace(
                    subject=SubjectRef(kind="creature", subject_id=subject_id),
                    total=1,
                ),
            ),
        )


def test_a_paused_entry_creates_nothing_until_its_turn_is_delivered(
    client: TestClient, gm: GM
) -> None:
    """The Sojourner rolls their own Initiative: the Turn pauses for their
    die. Until the resumed Turn is delivered there is no instance and no
    encounter; then there is exactly one of each."""
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    goblin = _new("Grik")
    refs = [_ref(hero, "character"), goblin["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (goblin,))])
    body = _turn(client, story, "I charge the goblin.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    view = _pending(client, story)
    assert view["interaction_phase"] == "pending_roll"
    assert _creatures(client, story) == []
    assert _coordination(client, story).encounter is None

    advanced = _advanced(_roll(client, story, view["pending_roll"], 15))
    assert _creatures(client, story) == []  # still nothing before delivery
    sequence = advanced["sequence_id"]
    resumed = _resume(client, story, sequence)
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.text
    ((creature_id, name, _, _),) = _creatures(client, story)
    assert name == "Grik"
    assert {s for s, _ in _order(client, story)} == {creature_id, hero}
    # Resuming again admits nothing more.
    again = _resume(client, story, sequence)
    assert again.status_code != 200 or again.json()["disposition"] != "delivered"
    assert len(_creatures(client, story)) == 1 and _replays(client, story)


# ---------------------------------------------------------------------------
# Joining a fight under way
# ---------------------------------------------------------------------------


def _fight(client: TestClient, gm: GM, story: str) -> tuple[str, str]:
    """Combat between the hero and a Wolf of the story, started."""
    hero = _sheet(client, story)
    wolf, _ = _wolf_and_club(client, story)
    refs = [_ref(hero, "character"), _ref(wolf)]
    gm.append([_entry("start_encounter", refs, refs)])
    assert _turn(client, story, "The wolf attacks.")["disposition"] == "delivered"
    return hero, wolf


def test_a_newcomer_joins_at_the_start_of_a_round_and_can_act_first(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    _d20(monkeypatch, 10, 10)
    hero, wolf = _fight(client, gm, story)
    before = _coordination(client, story).encounter
    assert before is not None
    standing = _order(client, story)

    # Mid-round (a turn is active) nobody joins, and nothing is created.
    first = before.next_subject
    gm.append([_edge_roll("begin_turn", str(first.subject_id), first.kind)])
    assert _turn(client, story, "The fight is on.")["disposition"] == "delivered"
    goblin = _new("Grik")
    everyone = [
        goblin["subject"],
        *(_ref(s, "character" if s == hero else "creature") for s, _ in standing),
    ]
    gm.append([_entry("join_encounter", [goblin["subject"]], everyone, (goblin,))])
    body = _turn(client, story, "A goblin bursts in.")
    assert body["disposition"] == "pipeline_error", body
    assert "start of a round" in body["pipeline_error_summary"]
    assert [name for _, name, _, _ in _creatures(client, story)] == ["Wolf"]

    # The round finishes; at the top of the next the goblin enters, alert.
    gm.append([_edge_roll("end_turn", str(first.subject_id), first.kind)])
    assert _turn(client, story, "On.")["disposition"] == "delivered"
    _round(client, gm, story)
    at_boundary = _coordination(client, story).encounter
    assert at_boundary is not None
    assert (at_boundary.round, at_boundary.upcoming) == (2, 0)

    rolled = _d20(monkeypatch, 20)
    gm.append([_entry("join_encounter", [goblin["subject"]], everyone, (goblin,))])
    body = _turn(client, story, "A goblin bursts in.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20"]  # alert: an ordinary roll
    grik = next(cid for cid, name, _, _ in _creatures(client, story) if name == "Grik")
    after = _coordination(client, story).encounter
    assert after is not None
    # The same encounter and round; the standing totals and order stand.
    assert (after.encounter_id, after.round) == (before.encounter_id, 2)
    assert _order(client, story) == [(grik, 22), *standing]
    assert str(after.next_subject.subject_id) == grik  # it can act first
    assert _edge_kinds(client, story)[-1] == "join" and _replays(client, story)
    joined = _provenance(client, story, "join_encounter")
    assert [a["name"] for a in joined["admitted"]] == ["Grik"]

    gm.append([_edge_roll("begin_turn", grik), _edge_roll("end_turn", grik)])
    assert _turn(client, story, "The goblin acts.")["disposition"] == "delivered"
    assert len(_creatures(client, story)) == 2
    del wolf


def test_an_unaware_arrival_rolls_with_disadvantage_and_stays_private(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unaware arrival the party does not see: Disadvantage on its
    Initiative, a hidden record, and neither its name nor its stat block on
    any player surface. It takes its count wherever that falls."""
    story = _rpg_story(client)
    _d20(monkeypatch, 10, 10)
    hero, _ = _fight(client, gm, story)
    standing = _order(client, story)
    lurker = _new("Skulk the Unseen")
    everyone = [
        *(_ref(s, "character" if s == hero else "creature") for s, _ in standing),
        lurker["subject"],
    ]
    rolled = _d20(monkeypatch, 18, 2)
    gm.append(
        [
            _entry(
                "join_encounter",
                [lurker["subject"]],
                everyone,
                (lurker,),
                surprised=(lurker["subject"],),
                visibility="hidden",
            )
        ]
    )
    body = _turn(client, story, "I press the attack.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["2d20kl1"]
    skulk = next(c for c, name, _, _ in _creatures(client, story) if "Skulk" in name)
    assert _order(client, story) == [*standing, (skulk, 4)]  # 2 + 2, last
    joined = _provenance(client, story, "join_encounter")
    assert joined["rolls"][0]["surprised"] is True
    (row,) = _rows(
        client,
        "SELECT visibility, source FROM rpg_roll_audit WHERE story_id = :s"
        " ORDER BY global_sequence DESC LIMIT 1",
        s=story,
    )
    assert (row.visibility, row.source) == ("hidden", "hidden")
    shown = json.dumps(body)
    assert "Skulk" not in shown and GOBLIN not in shown and skulk not in shown
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction")
    assert "Skulk" not in pending.text


def test_a_wounded_individual_returns_as_itself(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The wolf is hurt, leaves the fight and comes back: the same instance,
    its current Hit Points, and no second one. Naming it as a newcomer is
    refused, and a later fight reuses it again."""
    story = _rpg_story(client)
    _d20(monkeypatch, 20, 1)
    hero, wolf = _fight(client, gm, story)
    _, club = (None, _rows(client, "SELECT item_id FROM dnd5e_item_instances")[0][0])
    _d20(monkeypatch, 19)
    gm.append([_edge_roll("begin_turn", hero, "character"), _attack(wolf, club)])
    assert _turn(client, story, "I club it.")["disposition"] == "delivered"
    ((_, _, _, hurt),) = _creatures(client, story)
    wounded = hurt["hit_points"]["current"]
    assert wounded < 11

    gm.append(
        [
            _edge_roll("end_turn", hero, "character"),
            {**_edge_roll("leave_encounter", wolf), "check_label": "The wolf flees"},
        ]
    )
    assert _turn(client, story, "It bolts.")["disposition"] == "delivered"
    assert [s for s, _ in _order(client, story)] == [hero]

    # Named as a newcomer it would be a second wolf: refused.
    again = {"subject": _ref(wolf), "name": "Wolf", "template": WOLF}
    back = [_ref(hero, "character"), _ref(wolf)]
    gm.append([_entry("join_encounter", [_ref(wolf)], back, (again,))])
    body = _turn(client, story, "It comes back.")
    assert body["disposition"] == "pipeline_error", body
    # #231 M1 (AC6): no map shows the party the wolf, so its uuid's refusal
    # reads generically.
    assert disclosure.GENERIC in body["pipeline_error_summary"]

    gm.append([_entry("join_encounter", [_ref(wolf)], back)])
    body = _turn(client, story, "It comes back.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    ((creature_id, _, _, document),) = _creatures(client, story)
    assert creature_id == wolf
    assert document["hit_points"]["current"] == wounded
    assert {s for s, _ in _order(client, story)} == {hero, wolf}

    # A new fight later: the same wolf, still wounded.
    gm.append([_edge_roll("end_encounter", hero, "character") | {"subject": None}])
    assert _turn(client, story, "It is over.")["disposition"] == "delivered"
    gm.append([_entry("start_encounter", back, back)])
    assert _turn(client, story, "Again.")["disposition"] == "delivered"
    ((creature_id, _, _, document),) = _creatures(client, story)
    assert (creature_id, document["hit_points"]["current"]) == (wolf, wounded)
    assert _replays(client, story)


# ---------------------------------------------------------------------------
# A combatant the story already placed on the map (mapper #211 M3)
# ---------------------------------------------------------------------------


def _mapped(
    client: TestClient,
    story: str,
    hero: str,
    place: str = fixture.PLACE_KEY,
    **tokens: dict[str, Any],
) -> UUID:
    """A place of the story in the real scene store, made the active scene:
    the mill yard with the hero's token, and the goblin and the hidden lurker
    as the narration leaves them, ``story:`` and the token's own id with no
    instance behind either. *tokens* edits a token by id."""
    snapshot = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{hero}",
            goblin_ref="story:goblin",
            lurker_ref="story:lurker",
        )
    )
    snapshot = snapshot.model_copy(
        update={
            "tokens": tuple(
                t.model_copy(update=tokens.get(t.token_id, {})) for t in snapshot.tokens
            )
        }
    )
    with client.app.state.session_factory() as s:
        record = store.begin_scene(
            s,
            story_id=UUID(story),
            place_key=place,
            label=place,
            snapshot=snapshot,
            seed=fixture.SEED,
            now=NOW_AT,
        )
        s.commit()
        return record.map_id


def _map(client: TestClient, map_id: UUID) -> Any:
    """The place's latest revision, read from the store."""
    with client.app.state.session_factory() as s:
        return store.revisions(s, map_id)[-1]


def _token(client: TestClient, map_id: UUID, token_id: str) -> Any:
    token = _map(client, map_id).snapshot.token(token_id)
    assert token is not None
    return token


def _bound(subject: dict[str, str], token: str) -> dict[str, Any]:
    return {"subject": subject, "token": token}


def _start_mapped(
    gm: GM,
    hero: str,
    new: dict[str, Any],
    token: str,
    operation: str = "start_encounter",
) -> None:
    refs = [_ref(hero, "character"), new["subject"]]
    entry = _entry(operation, refs, refs, (new,))
    entry["encounter"]["tokens"] = [_bound(new["subject"], token)]
    gm.append([entry])


def test_a_mapped_creature_enters_as_its_own_token_and_moves_as_itself(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The narration put a goblin on the map (``story:goblin``). Entering
    combat it becomes a creature of the story, and that same token, where it
    stands, is now that creature: it walks on the map under its new id, and
    is still itself after the party leaves the place and returns."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    before = _token(client, yard, "goblin")
    _d20(monkeypatch, 1, 20)  # the hero, then the goblin

    goblin = _new("Grik")
    _start_mapped(gm, hero, goblin, "goblin")
    body = _turn(client, story, "I draw steel as the goblin snarls.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert "token goblin is story:goblin" in _request_text("rpg_adjudication")

    ((creature_id, name, _, _),) = _creatures(client, story)
    assert name == "Grik"
    bound = _token(client, yard, "goblin")
    # The token is the creature; nothing else about it changed.
    assert bound == before.model_copy(update={"ref": f"creature:{creature_id}"})
    assert _token(client, yard, "lurker").ref == "story:lurker"
    revision = _map(client, yard)
    assert [u.op for u in revision.updates] == ["rebind_token"]
    assert revision.turn_id is not None
    started = _provenance(client, story, "start_encounter")
    assert started["bound"] == [
        {"subject": _ref(creature_id), "token": "goblin", "map_id": str(yard)}
    ]

    # Its own turn: it walks two squares west as the creature it now is.
    gm.append(
        [
            _edge_roll("begin_turn", creature_id),
            {
                "check_label": "The goblin moves",
                "subsystem_tag": "movement",
                "visibility": "shown",
                "operation": "creature_move",
                "creature_move": {
                    "mover": _ref(creature_id),
                    "route": ["E8"],
                    "dash": False,
                    "disengage": False,
                    "aware_of": [],
                },
            },
        ]
    )
    body = _turn(client, story, "I hold my ground.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert f"token goblin is creature:{creature_id}" in _request_text(
        "rpg_adjudication"
    )
    moved = _token(client, yard, "goblin")
    assert (moved.ref, moved.square) == (f"creature:{creature_id}", (4, 7))

    # The party leaves and returns: the place is found as left.
    _mapped(client, story, hero, "the road")
    with client.app.state.session_factory() as s:
        store.resume_scene(s, story_id=UUID(story), place_key=fixture.PLACE_KEY)
        s.commit()
        active = store.active_scene(s, UUID(story))
    assert active is not None and active[0].map_id == yard
    assert active[1].snapshot.token("goblin") == moved
    assert len(_creatures(client, story)) == 1


def test_a_token_already_bound_is_never_bound_or_made_again(
    client: TestClient, gm: GM
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    _start_mapped(gm, hero, _new("Grik"), "goblin")
    assert _turn(client, story, "It attacks.")["disposition"] == "delivered"
    ((creature_id, *_),) = _creatures(client, story)
    revisions = _map(client, yard).revision

    # A later arrival claimed for the same token: refused before any die.
    _start_mapped(gm, hero, _new("Grik again"), "goblin", "join_encounter")
    body = _turn(client, story, "Another one?")
    assert body["disposition"] == "pipeline_error", body
    # #231 M1 (AC6): the seen creature by the party's name, not its uuid.
    summary = body["pipeline_error_summary"]
    assert "token goblin already stands for goblin warrior:" in summary, summary
    assert str(creature_id) not in summary
    assert len(_creatures(client, story)) == 1
    assert _map(client, yard).revision == revisions
    # And at the store, whatever path redelivers it: the swap fails.
    record = SimpleRecord(uuid4())
    record.tokens_bound = (
        TokenBinding(subject=_subject(), token="goblin", map_id=yard),
    )
    with (
        client.app.state.session_factory() as s,
        pytest.raises(UpdateRefused, match="no longer stands for story:goblin"),
    ):
        encounters.bind(s, UUID(story), [record], now=NOW_AT, turn_id=uuid4())
    # Nor may another story's Turn bind a token of this map.
    record.tokens_bound = (
        TokenBinding(subject=_subject(), token="lurker", map_id=yard),
    )
    with (
        client.app.state.session_factory() as s,
        pytest.raises(UpdateRefused, match="not this story's"),
    ):
        encounters.bind(s, uuid4(), [record], now=NOW_AT, turn_id=uuid4())
    assert _token(client, yard, "lurker").ref == "story:lurker"


def test_same_named_tokens_and_places_bind_only_the_token_named(
    client: TestClient, gm: GM
) -> None:
    """Two tokens the story both calls "goblin", and a token with the same
    id in another place: the binding goes by the token id on the map the
    GameMaster was shown, so each individual is its own creature."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    same = {"label": "goblin", "hidden": False}
    yard = _mapped(client, story, hero, goblin=same, lurker=same)
    road = _mapped(client, story, hero, "the road")  # now the active scene

    _start_mapped(gm, hero, _new("Road goblin"), "goblin")
    assert _turn(client, story, "It attacks.")["disposition"] == "delivered"
    ((on_road, *_),) = _creatures(client, story)
    assert _token(client, road, "goblin").ref == f"creature:{on_road}"
    assert _map(client, yard).revision == 0  # the yard's goblin is not it

    gm.append(
        [
            {
                "check_label": "Combat ends",
                "subsystem_tag": "combat",
                "visibility": "shown",
                "operation": "end_encounter",
            }
        ]
    )
    assert _turn(client, story, "It flees.")["disposition"] == "delivered"
    with client.app.state.session_factory() as s:
        store.resume_scene(s, story_id=UUID(story), place_key=fixture.PLACE_KEY)
        s.commit()
    _start_mapped(gm, hero, _new("Yard lurker"), "lurker")
    body = _turn(client, story, "Back in the yard, one leaps out.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    ids = {name: creature for creature, name, _, _ in _creatures(client, story)}
    assert len(ids) == 2 and ids["Road goblin"] == on_road
    assert _token(client, yard, "lurker").ref == f"creature:{ids['Yard lurker']}"
    assert _token(client, yard, "goblin").ref == "story:goblin"  # same label
    assert _token(client, road, "goblin").ref == f"creature:{on_road}"


def test_a_binding_the_map_cannot_take_admits_no_one_and_a_retry_binds_once(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    story = _rpg_story(client)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    goblin = _new("Grik")

    # No such token: refused before any die.
    _start_mapped(gm, hero, goblin, "ogre")
    body = _turn(client, story, "It attacks.")
    assert body["disposition"] == "pipeline_error", body
    assert "the map has no token ogre" in body["pipeline_error_summary"]

    # The map fails the binding at delivery: the instance and the order the
    # same transaction made go with it.
    real = store.stage_revision

    def moved_on(*args: Any, **kwargs: Any) -> Any:
        raise UpdateRefused("the map moved on")

    monkeypatch.setattr(store, "stage_revision", moved_on)
    _start_mapped(gm, hero, goblin, "goblin")
    body = _turn(client, story, "It attacks.")
    assert body["disposition"] == "pipeline_error", body
    assert "map token binding failed" in body["pipeline_error_summary"]
    assert _creatures(client, story) == []
    assert _coordination(client, story).encounter is None
    assert _edge_kinds(client, story) == [] and _turns(client) == 0
    assert _map(client, yard).revision == 0

    monkeypatch.setattr(store, "stage_revision", real)
    _start_mapped(gm, hero, goblin, "goblin")
    assert _turn(client, story, "It attacks.")["disposition"] == "delivered"
    ((creature_id, *_),) = _creatures(client, story)
    assert _token(client, yard, "goblin").ref == f"creature:{creature_id}"
    assert _map(client, yard).revision == 1


def test_a_hidden_mapped_arrival_stays_off_the_public_map(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lurker the party has not seen joins the fight under way. The
    hero and the Wolf fight with no token bound for either (the Wolf has
    none: no map is asked of it). The lurker's token becomes its creature
    and stays hidden: the scene the browser gets never had it and still
    doesn't."""
    story = _rpg_story(client)
    yard = _mapped(client, story, _sheet(client, story))
    _d20(monkeypatch, 10, 10)
    hero, _ = _fight(client, gm, story)
    assert _map(client, yard).revision == 0

    def public() -> str:
        resp = client.get(f"/api/stories/{story}/scene")
        assert resp.status_code == 200, resp.text
        return resp.text

    assert "lurker" not in public()
    standing = _order(client, story)
    lurker = _new("Skulk the Unseen")
    everyone = [
        *(_ref(s, "character" if s == hero else "creature") for s, _ in standing),
        lurker["subject"],
    ]
    _d20(monkeypatch, 18, 2)
    entry = _entry(
        "join_encounter",
        [lurker["subject"]],
        everyone,
        (lurker,),
        surprised=(lurker["subject"],),
        visibility="hidden",
    )
    entry["encounter"]["tokens"] = [_bound(lurker["subject"], "lurker")]
    gm.append([entry])
    body = _turn(client, story, "I press the attack.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    skulk = next(c for c, name, _, _ in _creatures(client, story) if "Skulk" in name)
    token = _token(client, yard, "lurker")
    assert (token.ref, token.hidden, token.square) == (
        f"creature:{skulk}",
        True,
        (0, 9),
    )
    shown = public() + json.dumps(body)
    assert "lurker" not in shown and skulk not in shown and "Skulk" not in shown


def test_a_stored_creature_takes_the_token_the_story_gave_it(
    client: TestClient, gm: GM
) -> None:
    """A Wolf the engine already has, and a token the narration placed for
    it: the token is bound to that Wolf, no second instance is made, and the
    Wolf cannot then take a second token."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    wolf, _ = _wolf_and_club(client, story)
    refs = [_ref(hero, "character"), _ref(wolf)]
    entry = _entry("start_encounter", refs, refs)
    entry["encounter"]["tokens"] = [_bound(_ref(wolf), "goblin")]
    gm.append([entry])
    body = _turn(client, story, "The wolf attacks.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert _token(client, yard, "goblin").ref == f"creature:{wolf}"
    assert [c for c, *_ in _creatures(client, story)] == [wolf]

    # #231 M1 (AC6): the seen wolf by the party's name; a refusal naming the
    # hidden lurker's token reads generically (the precise one is logged).
    for token, subject, why in (
        ("lurker", _ref(wolf), "goblin warrior already has a token on this map"),
        ("lurker", _ref(str(uuid4())), disclosure.GENERIC),
    ):
        entry = _entry("join_encounter", refs, refs)
        entry["encounter"]["tokens"] = [_bound(subject, token)]
        gm.append([entry])
        body = _turn(client, story, "Again.")
        assert body["disposition"] == "pipeline_error", body
        assert why in body["pipeline_error_summary"]
    assert _token(client, yard, "lurker").ref == "story:lurker"


def test_a_paused_entry_binds_its_token_only_when_the_turn_is_delivered(
    client: TestClient, gm: GM
) -> None:
    """The Sojourner rolls their own Initiative, so the Turn pauses: the
    token is still the story's until the resumed Turn is delivered, and is
    then bound on the map it was checked against."""
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    _start_mapped(gm, hero, _new("Grik"), "goblin")
    body = _turn(client, story, "I charge the goblin.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    view = _pending(client, story)
    advanced = _advanced(_roll(client, story, view["pending_roll"], 15))
    assert _creatures(client, story) == []
    assert _token(client, yard, "goblin").ref == "story:goblin"

    resumed = _resume(client, story, advanced["sequence_id"])
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.text
    ((creature_id, *_),) = _creatures(client, story)
    assert _token(client, yard, "goblin").ref == f"creature:{creature_id}"
    assert _map(client, yard).revision == 1


def test_a_coarsely_placed_creature_keeps_its_coarse_place_when_bound(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The shape the narration writes: a creature placed at the story's
    precision, with no square, a coarse placement and a relation naming it.
    Bound, it is the same token in the same coarse place. It has no square
    to walk from until its area is drawn, which is the mapper's to do."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    story_token = Token(
        token_id="snarl", glyph="S", ref="story:snarl", side="hostile", label="Snarl"
    )
    with client.app.state.session_factory() as s:
        store.stage_revision(
            s,
            map_id=yard,
            updates=[
                PlaceCoarse(
                    base_revision=0,
                    token=story_token,
                    placement=CoarsePlacement(
                        token_id="snarl", zone_id="yard-west", text="by the gate"
                    ),
                ),
                Relate(
                    base_revision=0,
                    relation=Relation(
                        subject="snarl", relation="near", object=fixture.HERO
                    ),
                ),
            ],
            base_revision=0,
            now=NOW_AT,
        )
        s.commit()
    before = _map(client, yard).snapshot
    _d20(monkeypatch, 1, 20)

    _start_mapped(gm, hero, _new("Snarl"), "snarl")
    body = _turn(client, story, "Snarl bares its teeth.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    ((creature_id, *_),) = _creatures(client, story)
    after = _map(client, yard).snapshot
    assert after.token("snarl") == story_token.model_copy(
        update={"ref": f"creature:{creature_id}"}
    )
    assert after.coarse == before.coarse
    assert after.model_copy(update={"tokens": before.tokens}) == before

    gm.append(
        [
            _edge_roll("begin_turn", creature_id),
            {
                "check_label": "Snarl moves",
                "subsystem_tag": "movement",
                "visibility": "shown",
                "operation": "creature_move",
                "creature_move": {
                    "mover": _ref(creature_id),
                    "route": ["E8"],
                    "dash": False,
                    "disengage": False,
                    "aware_of": [],
                },
            },
        ]
    )
    # Bound, it has no square, so the party's projection (the mapper's alone)
    # doesn't show it: its refusal names nothing (#231 AC6).
    assert views.player_snapshot(after).token("snarl") is None
    raised: list[AdjudicationRefusal] = []
    real = SpatialTurnService.creature_planner

    def spied(self: SpatialTurnService, base: Any) -> Any:
        planner = real(self, base)

        def plan(*args: Any, **kwargs: Any) -> Any:
            try:
                return planner(*args, **kwargs)
            except AdjudicationRefusal as exc:
                raised.append(exc)
                raise

        return plan

    monkeypatch.setattr(SpatialTurnService, "creature_planner", spied)
    held = _map(client, yard)
    body = _turn(client, story, "I wait.")
    assert body["disposition"] == "pipeline_error", body
    summary = body["pipeline_error_summary"]
    assert "the GameMaster's creature move can't be resolved here" in summary
    for leak in ("snarl", "Snarl", str(creature_id), "E8", "yard-west", "no token"):
        assert leak not in summary, (leak, summary)
    # Refused for the reason it always was: no placed square to walk from.
    [refused] = raised
    cause = refused.__cause__
    assert isinstance(cause, AdjudicationRefusal)
    assert cause.detail == f"creature {creature_id} has no token placed on the map"
    # Nothing moved: the same token, in the same coarse place, at the same revision.
    now = _map(client, yard)
    assert now.revision == held.revision and now.snapshot == held.snapshot
    assert now.snapshot.token("snarl") == after.token("snarl")
    assert now.snapshot.coarse == before.coarse
    assert [c[0] for c in _creatures(client, story)] == [creature_id]
