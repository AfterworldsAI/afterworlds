"""#231 M2 martial: the counters advancement keeps through the sheet's own
route (``rpg_sheet.advance``): a Monk's Focus Points from level 2, one per
Monk level, and a Fighter's Action Surge from level 2.

The binding is the live route's with the C28 candidate's martial rows added
(``tests.pipeline.rpg.c28_martial``), test-only, never a product fallback.
Nothing here is acceptance or a recording.
"""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import advancement, martial
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from tests.pipeline.rpg.c28_pending import CANDIDATE
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_hero_level_choices import XP, _hero, _take_asi
from tests.services.dnd5e_state.test_sheet_advancement import Dice, Seeder, held
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

MONK, FIGHTER = "classes.monk", "classes.fighter"
FOCUS = "classes.monk:focus_points"
SURGE = "classes.fighter:classes.fighter.action_surge"


def _with_c28_martial(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every module binding ``authority_index`` at import reads the live
    index, required to record the martial rows (as ``with_c28_jumper``)."""
    from afterworlds.services.dnd5e_state import adoption, authority, holdings, turn
    from afterworlds.services.dnd5e_state import service as character_service
    from tests.pipeline.rpg.c28_martial import martial_index

    real = authority.authority_index

    def typed(*args: object, **kwargs: object) -> object:
        index = real(*args, **kwargs)  # type: ignore[arg-type]
        if martial.MONKS_FOCUS not in index.records:  # seeding, before records
            return index
        return martial_index(index)

    for module in (authority, rpg_sheet, character_service, turn, holdings, adoption):
        monkeypatch.setattr(module, "authority_index", typed)


def _maximum(state: object, counter_id: str) -> int | None:
    return next(
        (
            c.maximum
            for c in getattr(state, "usage_counters", None) or ()
            if c.counter_id == counter_id
        ),
        None,
    )


@pytest.mark.parametrize(
    ("class_key", "counter", "expected"),
    [
        (MONK, FOCUS, {1: None, 2: 2, 3: 3, 4: 4, 5: 5}),
        (FIGHTER, SURGE, {1: None, 2: 1, 3: 1, 4: 1, 5: 1}),
    ],
)
def test_advancing_keeps_the_martial_counters(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    class_key: str,
    counter: str,
    expected: dict[int, int | None],
) -> None:
    _with_c28_martial(monkeypatch)
    state = _hero(class_key, 1, XP[5])
    story, sheet = in_story(table, srd_content, state)
    assert _maximum(reloaded(table, sheet)[1], counter) == expected[1]
    for level in range(2, 6):
        found = review(table, story)
        if found.advancement_blockers:
            _take_asi(table, story, sheet)
            found = review(table, story)
        (offer,) = (o for o in held(found.offers) if o.class_record_key == class_key)
        assert offer.refusal is None, offer.refusal
        choose = tuple(
            o.key for c in offer.gain_choices for o in c.options[: c.remaining]
        )
        picks = advancement.LevelPicks(
            subclass=offer.subclass_options[0] if offer.subclass_options else None,
            primal_knowledge=None,
        )
        with table.factory() as s, s.begin():
            rpg_sheet.advance(
                s,
                story,
                class_key,
                "fixed",
                expected_revision=reloaded(table, sheet)[0],
                confirm=True,
                dice=Dice(1),
                now=NOW,
                picks=picks,
                choose=choose,
            )
        _, after = reloaded(table, sheet)
        assert _maximum(after, counter) == expected[level], level
        assert validation.validate_character(real_index(), after) == (), level
    if class_key == MONK:  # the readers resolve on the gained Monk 5
        from tests.pipeline.rpg.c28_martial import martial_index

        _, five = reloaded(table, sheet)
        # The bound release must record them itself (nothing is added).
        typed = martial_index(real_index())
        found = martial.focus(typed, five)
        assert found is not None and found.counter_id == FOCUS
        assert martial.flurry(typed, five) is not None
        assert martial.stunning_strike(typed, five) is not None
