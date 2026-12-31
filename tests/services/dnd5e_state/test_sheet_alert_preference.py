"""#231 M2 -- Alert taken as a level's feat is recorded by the sheet's
repair, so its hidden-Initiative swap preference is set with that pick:
offered only by a pick gaining the feat typed, refused on any other repair
and where the binding types neither rule.

The bound release (C28) types both rules; an untyped binding is stood in by
patching :func:`.alert.typed` to ``False`` (its reader's own refusals are in
``tests/pipeline/rpg/test_m2_alert.py``). Savage Attacker's typing stays
patched in: its reader is the martial lane's.
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import alert, riders
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import Seeder
from tests.services.dnd5e_state.test_sheet_repair import review
from tests.services.dnd5e_state.test_sheet_savage_preference import (
    _fighter_4,
    _repair,
)

TAKE = "take_higher"


def _stored(table: Table, story: object) -> object:
    with table.factory() as s:
        stored, _ = rpg_sheet._load(s, story, now=NOW)  # type: ignore[arg-type]  # noqa: SLF001
    return stored.state.alert_hidden_initiative


@pytest.mark.parametrize("value", [TAKE, None])
def test_the_alert_pick_sets_the_preference(
    table: Table,
    srd_content: Seeder,
    value: str | None,
) -> None:
    story, _, picked = _fighter_4(table, srd_content)
    _repair(table, story, picked, alert_hidden_initiative=value)
    assert _stored(table, story) == value


def test_another_pick_or_an_untyped_binding_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    story, savage, picked = _fighter_4(table, srd_content)
    monkeypatch.setattr(alert, "typed", lambda _index: False)
    with pytest.raises(InvalidStateError, match="Alert"):
        _repair(table, story, picked, alert_hidden_initiative=TAKE)
    monkeypatch.undo()
    with pytest.raises(InvalidStateError, match="Alert"):
        _repair(table, story, savage, alert_hidden_initiative=TAKE)
    assert _stored(table, story) is None


def test_the_preview_names_the_preference_and_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, savage, picked = _fighter_4(table, srd_content)
    for pick, field, value, line in (
        (picked, "alert_hidden_initiative", TAKE, "Alert: on a hidden Initiative"),
        (savage, "savage_attacker_hidden_hit", "use", "Savage Attacker: on a hidden"),
    ):
        with table.factory() as s, s.begin():
            shown = rpg_sheet.repair(
                s,
                story,  # type: ignore[arg-type]
                None,
                expected_revision=1,
                confirm=False,
                now=NOW,
                choose=(pick,),
                **{field: value},  # type: ignore[arg-type]
            )
        assert any(g.startswith(line) for g in shown.grants), shown.grants
    assert _stored(table, story) is None


def test_the_review_names_the_feats_whose_pick_carries_one(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sheet panel shows a pick's preference only where the review offers
    it: nothing where neither is typed, both feats once typed."""
    story, _, _ = _fighter_4(table, srd_content)
    monkeypatch.setattr(alert, "typed", lambda _index: False)
    monkeypatch.setattr(riders, "savage_typed", lambda _index: False)
    assert review(table, story).feat_preference_offers == ()
    monkeypatch.undo()
    assert review(table, story).feat_preference_offers == (
        alert.ALERT,
        riders.SAVAGE_ATTACKER,
    )
