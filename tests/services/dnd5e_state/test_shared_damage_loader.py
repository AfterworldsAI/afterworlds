"""The production story reader for Bound and Confer Fire Resistance holders
(CRD Issue 15d, #231 M1, ``pipeline_wiring._make_rpg_template_loader``).

It filters stored creatures on their document's ``template_record_key``
before loading any, so the filter must match a row the real store wrote: a
wrong key would find no holder and leave the damage silent with every
injected-reader test green. The bounded release's creature stands in for a
holder template (the reader takes the templates as an argument)."""

from __future__ import annotations

from uuid import UUID

from afterworlds.api.pipeline_wiring import _make_rpg_template_loader
from afterworlds.models.dnd5e_state import CreatureState, HitPoints
from afterworlds.services.dnd5e_state import service
from afterworlds.services.dnd5e_state.turn import TurnCreature
from tests.services.dnd5e_state.conftest import CREATURE_KEY, NOW, Table, new_story


def _stored(table: Table, story: UUID, name: str) -> UUID:
    with table.factory() as s, s.begin():
        created = service.create_creature(
            s,
            story,
            name,
            table.package,
            CreatureState(
                template_record_key=CREATURE_KEY,
                hit_points=HitPoints(current=5, maximum=5, temporary=0),
                conditions=(),
                active_effects=(),
            ),
            now=NOW,
        )
    return created.creature_id


def test_the_reader_finds_a_stored_holder_of_the_story_only(table: Table) -> None:
    with table.factory() as s, s.begin():
        story, other = new_story(s), new_story(s)
    mine = _stored(table, story, "Holder")
    _stored(table, other, "Elsewhere")
    load = _make_rpg_template_loader(table.factory)

    found = load(story, frozenset({CREATURE_KEY}))
    assert [type(c) for c in found] == [TurnCreature]
    assert [c.subject_id for c in found] == [mine]
    assert found[0].stored.revision >= 1  # read like any subject: rechecked
    assert load(story, frozenset({"monsters.shield_guardian.shield_guardian"})) == []
