"""#231 M2 -- Savage Attacker taken as a level's feat (``feats.md``: an Origin
feat any feat choice may take) is recorded by the sheet's repair, so its
hidden-hit preference is set with that pick: offered only by a pick gaining
the feat typed, refused on any other repair, and removed with the feat.

The bound release (C28) types the feat's rule; the remaining patches of
:func:`.riders.savage_typed` are harmless there, and model C27 as ``False``.
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import proficiency_legality, riders, sheet_legality
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import Seeder, _at
from tests.services.dnd5e_state.test_sheet_repair import in_story, review


def _fighter_4(table: Table, srd_content: Seeder) -> tuple[object, str, str]:
    """A Fighter 4 whose level-4 feat is open: its story, and the view's own
    keys for Savage Attacker and for Alert."""
    before = _at("classes.fighter", 4)
    maximum, why = sheet_legality.stated_maximum(real_index(), before)
    assert maximum is not None, why
    hp = before.hit_points
    assert hp is not None
    before = before.model_copy(
        update={
            "hit_points": hp.model_copy(update={"maximum": maximum, "current": maximum})
        }
    )
    story, _ = in_story(table, srd_content, before)
    keys = [o.key for c in review(table, story).build_choices for o in c.options]
    [savage] = [k for k in keys if k.endswith(riders.SAVAGE_ATTACKER)]
    [alert] = [k for k in keys if k.endswith("feats.alert")]
    return story, savage, alert


def _repair(table: Table, story: object, pick: str, **kw: object) -> None:
    with table.factory() as s, s.begin():
        rpg_sheet.repair(
            s,
            story,  # type: ignore[arg-type]
            None,
            expected_revision=1,
            confirm=True,
            now=NOW,
            choose=(pick,),
            **kw,  # type: ignore[arg-type]
        )


def _stored(table: Table, story: object) -> object:
    with table.factory() as s:
        stored, _ = rpg_sheet._load(s, story, now=NOW)  # type: ignore[arg-type]  # noqa: SLF001
    return stored.state.savage_attacker_hidden_hit


@pytest.mark.parametrize("value", ["use", None])
def test_the_feat_pick_sets_the_preference(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    value: str | None,
) -> None:
    monkeypatch.setattr(riders, "savage_typed", lambda _index: True)
    story, savage, _ = _fighter_4(table, srd_content)
    _repair(table, story, savage, savage_attacker_hidden_hit=value)
    assert _stored(table, story) == value


def test_skilled_as_a_level_feat_opens_its_picks_and_closes(
    table: Table, srd_content: Seeder
) -> None:
    """The owner route's sibling gate: Skilled taken with the level's feat
    asks its three skill or tool picks on the sheet, and making them leaves
    nothing open (the next level waits only on Experience Points)."""
    story, _, _ = _fighter_4(table, srd_content)
    # The builder leaves the Fighter's own class skills open: not ours.
    own = review(table, story).choices
    keys = [o.key for c in review(table, story).build_choices for o in c.options]
    [skilled] = [k for k in keys if k.endswith("feats.skilled")]
    _repair(table, story, skilled)
    found = review(table, story)
    asked = [c for c in found.choices if c.source.record_key == "feats.skilled"]
    assert asked and sum(c.remaining for c in asked) == 3, found.choices
    picked = tuple(
        proficiency_legality.grant_key(o.grant)
        for o in [o for c in asked for o in c.options if o.overlap is None][:3]
    )
    with table.factory() as s, s.begin():
        rpg_sheet.repair(
            s, story, None, expected_revision=2, confirm=True, now=NOW, choose=picked
        )
    after = review(table, story)
    assert not [c for c in after.choices if c.source.record_key == "feats.skilled"]
    # Nothing left to choose; the fixture's 0 XP still rightly holds level 5.
    assert [(c.source, c.remaining) for c in after.choices] == [
        (c.source, c.remaining) for c in own
    ]
    assert after.build_choices == ()
    assert all("Experience Points" in b for b in after.advancement_blockers)


def test_another_pick_or_the_bound_release_refuses_it(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    story, savage, alert = _fighter_4(table, srd_content)
    # Typed (C28): another feat's pick offers no Savage Attacker preference.
    with pytest.raises(InvalidStateError, match="Savage Attacker"):
        _repair(table, story, alert, savage_attacker_hidden_hit="use")
    # Untyped (as C27): its own pick offers none either.
    monkeypatch.setattr(riders, "savage_typed", lambda _index: False)
    with pytest.raises(InvalidStateError, match="Savage Attacker"):
        _repair(table, story, savage, savage_attacker_hidden_hit="use")
    assert _stored(table, story) is None
