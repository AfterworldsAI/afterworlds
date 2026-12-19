"""#231 M1 (CRD Issue 15d): worn armor and a Shield price the Sojourner's
move on the product app, on the published accepted release.

Production's move pricer (``pipeline_wiring._make_spatial_turn_service``)
once read the stored sheet without its holdings, so equipped armor and a
Shield never reached Speed (lost subject state in production wiring). Here
every read and move goes through the product app (``GET /scene``, ``POST
/turns`` with a drawn route) against stored holdings written by the
holdings service; nothing in the pricing, the walk or the commit is
replaced. Only the GameMaster's (empty) proposals are scripted.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.mapper import coords, fixture, store
from afterworlds.mapper.models import MarkExplored, RefineArea, SetFeatureState
from afterworlds.mapper.updates import apply_all
from afterworlds.models.enums import RpgPlayStatus
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.services.dnd5e_state import holdings, service
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    NOW_AT,
    _map,
    _mapped,
    _token,
)
from tests.services.dnd5e_state.builders import legal_character, real_index

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

PLATE = "equipment.armor.plate_armor"
SHIELD = "equipment.armor.shield"


def _story(client: TestClient, cls: str, level: int, strength: int = 15) -> str:
    """An in-play RPG story whose character is a legal *cls* *level*."""
    resp = client.post(
        "/api/stories", json={"title": "Armor", "mode": "rpg", "character_name": "Ilse"}
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    state = legal_character(real_index(), cls, level)
    scores = state.ability_scores
    assert scores is not None
    state = state.model_copy(
        update={"ability_scores": scores.model_copy(update={"strength": strength})}
    )
    with client.app.state.session_factory() as s:
        session = get_rpg_session_state_by_story(s, UUID(story))
        assert session is not None
        service.create_character(s, session.character_sheet_id, PACKAGE, state, now=NOW)
        update_rpg_session_state(
            s,
            session.model_copy(
                update={"play_status": RpgPlayStatus.IN_PLAY, "gm_cheating": False}
            ),
        )
        s.commit()
    return story


def _hero(client: TestClient, story: str) -> str:
    with client.app.state.session_factory() as s:
        session = get_rpg_session_state_by_story(s, UUID(story))
        assert session is not None
        return str(session.character_sheet_id)


def _equip(client: TestClient, story: str, record: str) -> Any:
    """A *record* holding, equipped, written by the holdings service."""
    with client.app.state.session_factory() as s:
        made = holdings.create_item(
            s,
            real_index(),
            Holder(HolderKind.CHARACTER, UUID(_hero(client, story))),
            record,
            equipped=True,
            now=NOW,
        )
        s.commit()
        return made


def _doff(client: TestClient, item: Any) -> None:
    """Unequip *item* by the holdings service's own CAS write."""
    with client.app.state.session_factory() as s:
        holdings.update_item_use(
            s,
            item.item_id,
            expected_revision=item.revision,
            equipped=False,
            attuned=False,
            charges_remaining=None,
            now=NOW,
        )
        s.commit()


def _view(client: TestClient, story: str) -> dict[str, Any]:
    resp = client.get(f"/api/stories/{story}/scene")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _speed(client: TestClient, story: str) -> int:
    allowance = _view(client, story)["allowance"]
    assert allowance is not None
    return int(allowance["speed_ft"])


#: Around the hidden pit by E3 (30 feet) and through the open mill door into
#: the mill: 40 feet, no Dash.
FORTY_FT = ["B5", "C4", "D3", "E3", "F4", "G5", "H5", "I5", "J5"]


def _opened_mill(client: TestClient, story: str, hero: str) -> UUID:
    """The mill yard with the hero's token, the mill door open and the mill
    refined and explored (as ``test_crossing_a_closed_door_opens_it``),
    made the story's active scene in the real scene store."""
    snapshot = apply_all(
        fixture.build(
            fixture.FixtureRefs(
                hero_ref=f"character:{hero}",
                goblin_ref="story:goblin",
                lurker_ref="story:lurker",
            )
        ),
        [
            SetFeatureState(
                base_revision=0, feature_id=fixture.MILL_DOOR, state="open"
            ),
            RefineArea(base_revision=0, area="mill"),
            MarkExplored(
                base_revision=0,
                squares=tuple((c, r) for c in range(8, 12) for r in range(10)),
            ),
        ],
        current_revision=0,
        seed=fixture.SEED,
    )
    with client.app.state.session_factory() as s:
        record = store.begin_scene(
            s,
            story_id=UUID(story),
            place_key=fixture.PLACE_KEY,
            label=fixture.LABEL,
            snapshot=snapshot,
            seed=fixture.SEED,
            now=NOW_AT,
        )
        s.commit()
        return record.map_id


def _move(client: TestClient, story: str, squares: list[str]) -> Any:
    view = _view(client, story)
    return client.post(
        f"/api/stories/{story}/turns",
        json={
            "user_input": "I go.",
            "move_path": {"squares": squares, "view_hash": view["view_hash"]},
        },
    )


def _hero_square(client: TestClient, yard: UUID) -> Any:
    return _token(client, yard, "hero").square


def _square(label: str) -> Any:
    return coords.parse(label)


@pytest.mark.parametrize(
    ("cls", "level", "record", "worn", "bare"),
    [
        # Fast Movement: +10 "while you aren't wearing Heavy armor".
        pytest.param("classes.barbarian", 5, PLATE, 30, 40, id="barbarian-plate"),
        # Unarmored Movement: +10 at Monk 2 unless armored or with a Shield.
        pytest.param("classes.monk", 2, SHIELD, 30, 40, id="monk-shield"),
    ],
)
def test_equipped_armor_prices_the_view_and_a_doff_reprices_it(
    client: TestClient,
    gm: list[Any],
    cls: str,
    level: int,
    record: str,
    worn: int,
    bare: int,
) -> None:
    """The scene view's movement allowance reads the stored holdings: Speed
    *worn* while equipped, *bare* once unequipped by CAS revision."""
    story = _story(client, cls, level)
    _mapped(client, story, _hero(client, story))
    item = _equip(client, story, record)
    assert _speed(client, story) == worn
    _doff(client, item)
    assert _speed(client, story) == bare


def test_plate_below_its_strength_holds_the_move(
    client: TestClient, gm: list[Any]
) -> None:
    """Plate needs Strength 15: a Barbarian 5 at Strength 13 wearing it has
    its move held (no square is offered); unequipped, it walks 40 feet."""
    story = _story(client, "classes.barbarian", 5, strength=13)
    _mapped(client, story, _hero(client, story))
    plate = _equip(client, story, PLATE)
    assert _view(client, story)["allowance"]["costs"] == {}
    _doff(client, plate)
    assert _speed(client, story) == 40


def test_a_doff_between_moves_changes_the_actual_walk(
    client: TestClient, gm: list[Any]
) -> None:
    """Move Turns on a drawn 40-foot route, no Dash. In Plate the Barbarian
    5 (30 feet) is refused as over its movement budget before any Turn work,
    and the token and the map stay; Plate unequipped (CAS) between moves, the
    same route is walked and recorded with the delivered Turn."""
    story = _story(client, "classes.barbarian", 5)
    yard = _opened_mill(client, story, _hero(client, story))
    plate = _equip(client, story, PLATE)
    start, revision = _hero_square(client, yard), _map(client, yard).revision
    refused = _move(client, story, FORTY_FT)
    assert refused.status_code != 200, refused.text
    assert "over the movement budget" in refused.text
    assert (_hero_square(client, yard), _map(client, yard).revision) == (
        start,
        revision,
    )
    _doff(client, plate)
    walked = _move(client, story, FORTY_FT)
    assert walked.status_code == 200, walked.text
    assert walked.json()["disposition"] == "delivered", walked.json()
    assert _map(client, yard).revision > revision
    assert _hero_square(client, yard) == _square("J5")


def test_a_holdings_change_during_the_move_turn_rolls_it_back(
    client: TestClient, gm: list[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Plate is unequipped by another writer after the Turn priced the move
    (30 feet) and before it commits: the commit recheck refuses the Turn, the
    token and the map stay as they were, and the other writer's change
    stands. The next Turn is priced from it (40 feet) and delivered."""
    story = _story(client, "classes.barbarian", 5)
    yard = _mapped(client, story, _hero(client, story))
    plate = _equip(client, story, PLATE)
    spatial = client.app.state.orchestrator.spatial_turn_service
    priced = spatial._mover_resolver  # noqa: SLF001
    raced: list[int] = []

    def then_doffed(story_id: UUID, truth: Any) -> Any:
        mover = priced(story_id, truth)
        if not raced and mover is not None:
            raced.append(mover.profile.walk_ft)
            _doff(client, plate)
        return mover

    monkeypatch.setattr(spatial, "_mover_resolver", then_doffed)
    start, revision = _hero_square(client, yard), _map(client, yard).revision
    body = client.post(
        f"/api/stories/{story}/turns",
        json={"user_input": "I walk over to the mill door by way of E3."},
    ).json()
    assert raced == [30]
    assert body["disposition"] != "delivered", body
    assert "changed during the turn" in str(body["pipeline_error_summary"])
    assert (_hero_square(client, yard), _map(client, yard).revision) == (
        start,
        revision,
    )
    assert _speed(client, story) == 40
