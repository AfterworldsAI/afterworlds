"""CRD Issue 15d AC2 (#231) through the product: the GameMaster's award in an
ordinary Turn reaches level 2, and the player gains it from the sheet routes.

``create_app`` on a private copy of the published-release store (the
recorded C29 successor), the fake provider and an entitled Sojourner (the
15c ``client`` fixture). Only the GameMaster's adjudication output is
scripted; the Turn, the award, the sheet read and the level gain are the
production ones, over HTTP, on real persistence.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.rpg.creature_rewards import REFUSAL
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.services.dnd5e_state.builders import with_totals
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1, fighter

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

#: The recorded C31 successor's projection, pinned independently in
#: ``tests/pipeline/rpg/test_certification``. This witness
#: first ran on C14 (``0c04114b-…``, see EVIDENCE.md "In-play HTTP proof"),
#: then on C15 (``82d3eacc-…``), C16 (``ef142713-…``), C17 (``e43087f2-…``),
#: C18 (``9fd11116-…``), C19 (``4b8a3123-…``), C20 (``70905440-…``),
#: C21 (``cb7617d4-…``), C22 (``b5bfe933-…``), C23 (``4e35ede4-…``),
#: C24 (``6f4cce5b-…``), C25 (``bca371d8-…``), C26 (``e2a302e9-…``),
#: C27 (``25e1654b-…``), C28 (``23788f18-…``), C29 (``a79a4d5d-…``)
#: and C30 (``47a65e5a-…``).
C31_PROJECTION = UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120")
REASON = "Recovered the stolen reliquary and returned it to the shrine"


def _stored(client: TestClient, story: str) -> tuple[int, Any]:
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        return found.revision, found.state


def _events(client: TestClient, story: str) -> list[tuple[str, int, str | None]]:
    with client.app.state.session_factory() as s:
        rows = s.scalars(
            sa.select(RpgSheetAdvancementORM)
            .where(RpgSheetAdvancementORM.story_id == story)
            .order_by(RpgSheetAdvancementORM.sequence)
        ).all()
        return [(r.kind, r.sheet_revision, r.turn_id) for r in rows]


def _sheet(client: TestClient, story: str) -> dict[str, Any]:
    resp = client.get(f"/api/stories/{story}/rpg/sheet")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _award(**award: Any) -> dict[str, Any]:
    award.setdefault("basis", "challenge")
    return {"rolls": [], "experience_award": {"reason": REASON, **award}}


def _creature(client: TestClient, story: str, name: str, *, dead: bool) -> str:
    """A stored Wolf of the story, never shown to the Sojourner."""
    from afterworlds.models.dnd5e_state import (
        CreatureState,
        DeathState,
        HitPoints,
        ZeroHitPointTreatment,
    )

    with client.app.state.session_factory() as s:
        found = service.create_creature(
            s,
            UUID(story),
            name,
            PACKAGE,
            CreatureState(
                template_record_key="animals.wolf",
                hit_points=HitPoints(
                    current=0 if dead else 11, maximum=11, temporary=0
                ),
                conditions=(),
                active_effects=(),
                death_state=DeathState(
                    successes=0, failures=0, stable=False, dead=dead
                ),
                zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
            ),
            now=NOW,
        )
        s.commit()
        return str(found.creature_id)


def test_a_challenge_award_is_not_blocked_by_any_creature_of_the_story(
    client: TestClient, gm: list[Any]
) -> None:
    """rules-glossary.md "Experience Points": a challenge award is the
    GameMaster's own judgment. A hidden dead creature elsewhere in the story
    and a living one (say, one that surrendered) neither block it nor
    appear in what the Sojourner receives."""
    story = _rpg_story(client)
    hidden = _creature(client, story, "Crypt Wolf", dead=True)
    living = _creature(client, story, "Yielded Wolf", dead=False)
    start, before = _stored(client, story)

    gm.append(_award(amount=50))
    body = _turn(client, story, "I set the reliquary back on the shrine.")
    assert body["disposition"] == "delivered", body
    assert _stored(client, story)[1].experience_points == before.experience_points + 50
    assert _events(client, story) == [("awarded", start, str(body["turn_id"]))]
    seen = json.dumps(body)
    for leaked in (hidden, living, "Crypt Wolf", "Yielded Wolf"):
        assert leaked not in seen


@pytest.mark.parametrize(
    ("amount", "named"),
    [
        (None, None),
        (450, None),
        (None, "creature_ids"),
        (None, "hidden"),
        (450, "hidden"),
        (None, "living"),
    ],
    ids=[
        "no_creature",
        "an_amount",
        "an_unoffered_field",
        "a_dead_creature_no_attack_killed",
        "the_dead_one_with_an_amount",
        "a_living_neutralized_creature",
    ],
)
def test_a_creature_reward_without_a_proven_defeat_pays_nothing(
    client: TestClient, gm: list[Any], amount: int | None, named: str | None
) -> None:
    """monsters.md "Experience Points": a creature's XP is its printed
    stat-block value (C16), paid only for a defeat a delivered record proves.
    A claim in the retired one-creature shape (a Wolf stored dead with no
    attack behind it, or a living one that yielded), with the GameMaster's
    amount, or in a field the tool does not offer: each is refused before
    anything is written, in one fixed text naming no creature. The settled
    shape is covered in ``test_creature_reward_on_published_release``."""
    story = _rpg_story(client)
    hidden = _creature(client, story, "Crypt Wolf", dead=True)
    living = _creature(client, story, "Yielded Wolf", dead=False)
    start, before = _stored(client, story)

    claim = _award(basis="creatures")
    if amount is not None:
        claim["experience_award"]["amount"] = amount
    if named == "creature_ids":
        claim["experience_award"]["creature_ids"] = [hidden, living]
    elif named is not None:
        chosen = hidden if named == "hidden" else living
        claim["experience_award"]["creature"] = {
            "kind": "creature",
            "subject_id": chosen,
        }
    gm.append(claim)
    body = _turn(client, story, "The wolf lies still; the other yields.")
    assert body["disposition"] != "delivered", body
    summary = body["pipeline_error_summary"]
    assert summary.endswith(f"[unsupported_capability] {REFUSAL}")
    seen = json.dumps(body)
    for leaked in (hidden, living, "Crypt Wolf", "Yielded Wolf", REASON):
        assert leaked not in seen
    assert _stored(client, story) == (start, before)
    assert _events(client, story) == []

    # The refusal is the creature payout's alone: the next award delivers.
    gm.append(_award(amount=50))
    done = _turn(client, story, "I set the reliquary back on the shrine.")
    assert done["disposition"] == "delivered", done
    assert _stored(client, story)[1].experience_points == before.experience_points + 50


def test_an_award_to_300_is_gained_as_level_2_once_over_http(
    client: TestClient, gm: list[Any]
) -> None:
    story = _rpg_story(client)
    # The seeded wizard becomes a level 1 Fighter one point short of level 2.
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        assert found.binding.mechanical_projection_uuid == C31_PROJECTION
        service.update_character(
            s,
            rpg.character_sheet_id,
            fighter((LEVEL_1,), 11).model_copy(update={"experience_points": 299}),
            expected_revision=found.revision,
            now=NOW,
        )
        s.commit()
    start, _ = _stored(client, story)
    before = _sheet(client, story)
    assert (before["level"], before["experience_points"]) == (1, 299)
    assert (before["advancement_available"], before["next_level_at"]) == (False, 300)

    gm.append(_award(amount=1))
    body = _turn(client, story, "I set the reliquary back on the shrine.")
    assert body["disposition"] == "delivered", body
    awarded = start + 1
    assert _events(client, story) == [("awarded", start, str(body["turn_id"]))]

    view = _sheet(client, story)
    assert view["sheet_revision"] == awarded
    assert (view["level"], view["experience_points"]) == (1, 300)
    assert (view["advancement_available"], view["reached_level"]) == (True, 2)
    assert (view["maximum_hp"], view["problems"], view["asks"]) == (11, [], [])
    [offer] = [o for o in view["offers"] if o["class_level"] > 1]
    assert (offer["class_record_key"], offer["class_level"], offer["refusal"]) == (
        "classes.fighter",
        2,
        None,
    )

    advance = {
        "expected_sheet_revision": awarded,
        "class_record_key": "classes.fighter",
        "method": "fixed",
    }
    preview = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": False}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["level_gain"]["level"] == 2
    assert _stored(client, story)[0] == awarded  # a preview writes nothing

    done = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": True}
    )
    assert done.status_code == 200, done.text
    # Fighter fixed value 6, Constitution +1: 11 + 7.
    assert (done.json()["level"], done.json()["maximum_hp"]) == (2, 18)

    reread = _sheet(client, story)
    assert (reread["sheet_revision"], reread["level"]) == (awarded + 1, 2)
    assert (reread["maximum_hp"], reread["problems"], reread["asks"]) == (18, [], [])
    assert reread["advancement_available"] is False
    revision, state = _stored(client, story)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    assert (state.hit_points.maximum, state.experience_points) == (18, 300)
    with client.app.state.session_factory() as s:  # still bound to C29
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        assert found.binding.mechanical_projection_uuid == C31_PROJECTION

    # Repeating the confirmed request gains nothing more.
    again = client.post(
        f"/api/stories/{story}/rpg/sheet/advance", json={**advance, "confirm": True}
    )
    assert (again.status_code, again.json()["error_code"]) == (
        409,
        "sheet_revision_stale",
    )
    fresh = client.post(
        f"/api/stories/{story}/rpg/sheet/advance",
        json={**advance, "expected_sheet_revision": revision, "confirm": True},
    )
    # 300 Experience Points do not reach level 3: refused as an illegal change.
    assert reread["advancement_blockers"]
    assert (fresh.status_code, fresh.json()["error_code"]) == (422, "validation_failed")
    assert fresh.json()["detail"]["problems"] == "; ".join(
        reread["advancement_blockers"]
    )
    assert _stored(client, story) == (revision, state)
    assert [e[0] for e in _events(client, story)] == ["awarded", "advanced"]


MONK = "classes.monk"


def _fighter_at_300(client: TestClient, story: str, wisdom: int) -> None:
    """The seeded wizard as a level 1 Fighter at 300 XP with *wisdom*."""
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        assert found.binding.mechanical_projection_uuid == C31_PROJECTION
        state = with_totals(fighter((LEVEL_1,), 11), wisdom=wisdom)
        service.update_character(
            s,
            rpg.character_sheet_id,
            state.model_copy(update={"experience_points": 300}),
            expected_revision=found.revision,
            now=NOW,
        )
        s.commit()


def _offer(view: dict[str, Any], class_key: str) -> dict[str, Any]:
    (offer,) = [o for o in view["offers"] if o["class_record_key"] == class_key]
    return offer


def test_a_first_level_in_monk_is_offered_and_gained_over_http(
    client: TestClient,
) -> None:
    """On the published C29 release: a Fighter (Dexterity 14, Wisdom 13)
    sees Monk level 1 offered beside Fighter 2 and gains it with the fixed
    value; the reread sheet is Fighter 1 / Monk 1, maximum 11 + 5 + 1."""
    story = _rpg_story(client)
    _fighter_at_300(client, story, wisdom=13)
    view = _sheet(client, story)
    offer = _offer(view, MONK)
    assert (offer["class_level"], offer["die"], offer["refusal"]) == (1, "d8", None)
    assert [o["class_record_key"] for o in view["offers"] if not o["refusal"]] == [
        "classes.fighter",
        MONK,
    ]
    url = f"/api/stories/{story}/rpg/sheet/advance"
    advance = {
        "expected_sheet_revision": view["sheet_revision"],
        "class_record_key": MONK,
        "method": "fixed",
        "confirm": True,
    }
    done = client.post(url, json=advance)
    assert done.status_code == 200, done.text
    assert (done.json()["level"], done.json()["maximum_hp"]) == (2, 17)
    reread = _sheet(client, story)
    assert (reread["problems"], reread["asks"]) == ([], [])
    revision, state = _stored(client, story)
    assert revision == view["sheet_revision"] + 1
    assert [(c.class_record_key, c.level) for c in state.classes or ()] == [
        ("classes.fighter", 1),
        (MONK, 1),
    ]
    assert state.level_history == ("classes.fighter", MONK)
    assert state.hit_point_gains == (LEVEL_1, FIXED)
    with client.app.state.session_factory() as s:
        rpg = get_rpg_session_state_by_story(s, UUID(story))
        assert rpg is not None
        found = service.read_character(s, rpg.character_sheet_id)
        assert found.binding.mechanical_projection_uuid == C31_PROJECTION
    assert [e[0] for e in _events(client, story)] == ["advanced"]


def test_an_ineligible_first_level_is_refused_over_http_and_writes_nothing(
    client: TestClient,
) -> None:
    """Wisdom 12: the Monk offer states the prerequisite it fails, the
    confirmed request is ``422`` with that sentence, and a key that names
    no class is ``422`` too; the sheet and the log are unchanged."""
    story = _rpg_story(client)
    _fighter_at_300(client, story, wisdom=12)
    view = _sheet(client, story)
    reason = _offer(view, MONK)["refusal"]
    assert reason is not None and "falls short for Monk" in reason
    before = _stored(client, story)
    url = f"/api/stories/{story}/rpg/sheet/advance"
    for key, expected in ((MONK, reason), ("animals.wolf", None)):
        resp = client.post(
            url,
            json={
                "expected_sheet_revision": view["sheet_revision"],
                "class_record_key": key,
                "method": "fixed",
                "confirm": True,
            },
        )
        assert (resp.status_code, resp.json()["error_code"]) == (
            422,
            "validation_failed",
        )
        detail = resp.json()["detail"]["problems"]
        assert detail == expected if expected else "not a class" in detail
    assert _stored(client, story) == before
    assert _events(client, story) == []
