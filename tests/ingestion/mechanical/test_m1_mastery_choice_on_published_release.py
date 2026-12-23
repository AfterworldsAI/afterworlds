"""CRD Issue 15d (#231) M1 AC2: a Weapon Mastery left unmade at GM-led setup
is completed by the player on the sheet, through the product.

The real ``create_app`` on the published-release store and the selected
binding, the scripted provider transport only (``rpg_spine``), as the M1
playtest. A Fighter 1 proposed with no Weapon Mastery choice (a proposal
cannot state the choice's schema) is accepted with a note; the sheet then
offers the choice whole (3 kinds, ``classes.md`` Fighter Weapon Mastery
column); a kind not offered, or one picked twice, is refused with nothing
written;
the whole choice is previewed (nothing written), confirmed and reloaded,
recorded under the component's current schema, and the play reader
(:func:`.grants.weapon_mastery`) admits exactly the kinds chosen.
"""

from __future__ import annotations

from typing import Any

from afterworlds.models.dnd5e_state import RecordChoice
from afterworlds.pipeline.rpg import grants
from afterworlds.pipeline.rpg import mastery_legality as ml
from afterworlds.services.dnd5e_state.authority import component_schema_id
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    PACKAGE,
    g1_store,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    _post,
    _propose,
    _sheet,
    _sheet_id,
    _stored,
)
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _CONFIG,
    _op,
    _view,
)
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.test_mastery_legality import FIGHTER_WM, _mastery
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest


def _mastery_choice(view: dict[str, Any]) -> dict[str, Any] | None:
    found = [
        c
        for c in view["grant_choices"]
        if c["options"] and all(o["key"].startswith(ml.PREFIX) for o in c["options"])
    ]
    assert len(found) <= 1, found
    return found[0] if found else None


def _set_up(s: Spine) -> str:
    """A story whose Fighter 1 the GameMaster proposed without the choice."""
    s.seed_hosted()
    resp = s.client.post(
        "/api/stories", json={"title": "Arms", "mode": "rpg", "character_name": "Ana"}
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    s.turn(story, "A border fort, and a long winter.")
    target = _view(s, story)["world_target"]
    _op(
        s, story, "confirm-world", {"expected_world_revision": target["world_revision"]}
    )
    _op(s, story, "rules-package", {"package_uuid": str(PACKAGE)})
    _propose(s, story, _mastery(fighter((LEVEL_1,), 11)), "A Fighter, 11 Hit Points.")
    candidate = _view(s, story)["candidate"]
    assert candidate["problems"] == [], candidate["problems"]
    notes = " | ".join(candidate.get("notes") or ())
    assert "Weapon Mastery (0 chosen)" in notes, notes
    _op(
        s,
        story,
        "accept-character",
        {"expected_candidate_revision": candidate["revision"]},
    )
    resp = s.client.post(
        f"/api/stories/{story}/setup",
        json={
            "mode": "rpg",
            **{k: v for k, v in _CONFIG.items() if v is not None},
            "expected_configuration_revision": _view(s, story)[
                "configuration_revision"
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    s.turn(story, "Ready to confirm settings.")
    revision = _view(s, story)["configuration_target"]["configuration_revision"]
    done = _op(s, story, "complete", {"expected_configuration_revision": revision})
    assert done["play_status"] == "in_play"
    return story


def test_an_unmade_weapon_mastery_from_setup_is_completed_on_the_sheet(
    rpg_spine: Spine,
) -> None:
    s = rpg_spine
    index = real_index()
    story = _set_up(s)
    sheet = _sheet_id(s, story)
    stored = _stored(s, sheet)
    assert not [c for c in stored.state.choices or () if c.source == FIGHTER_WM]

    view = _sheet(s, story)
    choice = _mastery_choice(view)
    assert choice is not None and choice["remaining"] == 3
    assert len(choice["options"]) >= 3
    at = view["sheet_revision"]
    keys = [o["key"] for o in choice["options"][:3]]
    kinds = [k.rsplit(":", 1)[-1] for k in keys]

    # A kind not offered, or a kind twice, writes nothing.
    for bad in ([*keys, f"{ml.PREFIX}{FIGHTER_WM.record_key}:x:y"], keys * 2):
        refused = _post(
            s,
            story,
            "repair",
            {"expected_sheet_revision": at, "choose": bad, "confirm": True},
        )
        assert refused.status_code == 422, refused.text
    assert _stored(s, sheet).revision == stored.revision

    body = {"expected_sheet_revision": at, "choose": keys}
    preview = _post(s, story, "repair", {**body, "confirm": False})
    assert preview.status_code == 200, preview.text
    assert _stored(s, sheet).revision == stored.revision
    done = _post(s, story, "repair", {**body, "confirm": True})
    assert done.status_code == 200, done.text

    reread = _sheet(s, story)
    assert reread["sheet_revision"] == at + 1
    assert _mastery_choice(reread) is None
    assert not [p for p in reread["grant_problems"] if "Weapon Mastery" in p["detail"]]
    after = _stored(s, sheet).state
    (record,) = [c for c in after.choices or () if c.source == FIGHTER_WM]
    component = index.component(FIGHTER_WM.record_key, "weapon_mastery")
    assert component is not None
    assert record.schema_id == component_schema_id(component)
    assert [x.record_key for x in record.selected if isinstance(x, RecordChoice)] == (
        kinds
    )
    assert ml.failures(index, after) == ()
    # The play reader admits the kinds chosen, and only those.
    unchosen = next(o["key"].rsplit(":", 1)[-1] for o in choice["options"][3:])
    for kind, held in ((kinds[0], True), (unchosen, False)):
        assert grants.weapon_mastery(index, after, kind, None) is held, kind
