"""CRD Issue 15d (#231 M2): every hero level 2 to 5 the sheet view offers
without a refusal previews, through the real service, with picks taken only
from that offer (the browser's path: ``GET`` the view, then ``advance``
with ``confirm`` false). An offer shown as available whose preview refuses
is a gap the player meets only after choosing; an offer the service cannot
gain must carry its refusal instead."""

from __future__ import annotations

import pytest

from afterworlds.pipeline.rpg import advancement, proficiency_legality, sheet_legality
from afterworlds.services import rpg_sheet
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_advancement import (
    Dice,
    Seeder,
    _at,
    held,
    with_xp,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, review

#: The Experience Points that reach each level (the bound table).
XP = {2: 300, 3: 900, 4: 2700, 5: 6500}


def _picks(
    offer: rpg_sheet.LevelOffer,
) -> tuple[advancement.LevelPicks, tuple[str, ...]]:
    """The first of each choice the offer asks for, by its own keys."""
    primal = offer.primal_knowledge_options[:1]
    picks = advancement.LevelPicks(
        subclass=offer.subclass_options[0] if offer.subclass_options else None,
        primal_knowledge=(
            proficiency_legality.grant_key(primal[0]) if primal else None
        ),
    )
    choose = tuple(o.key for c in offer.gain_choices for o in c.options[: c.remaining])
    return picks, choose


@pytest.mark.parametrize(
    ("class_key", "level"),
    sorted(k for k in advancement.REVIEWED_LEVELS if 2 <= k[1] <= 5),
)
def test_each_offered_hero_level_previews_with_its_own_picks(
    table: Table, srd_content: Seeder, class_key: str, level: int
) -> None:
    before = with_xp(_at(class_key, level - 1), XP[level])
    # The maximum the build states (the builder leaves it unmatched).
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
    found = review(table, story)
    revision = 1
    for _ in range(3):
        if not found.build_choices:
            break
        # Level 4's open feat blocks level 5 until made on the sheet, then the
        # ability score increase it opens: the browser's repairs, each by the
        # view's own keys.
        picked = tuple(
            o.key for c in found.build_choices for o in c.options[: c.remaining]
        )
        with table.factory() as s, s.begin():
            rpg_sheet.repair(
                s,
                story,
                None,
                expected_revision=revision,
                confirm=True,
                now=NOW,
                choose=picked,
            )
        revision += 1
        found = review(table, story)
    assert found.advancement_blockers == ()
    (offer,) = [o for o in held(found.offers) if o.class_record_key == class_key]
    assert offer.class_level == level
    if offer.refusal is not None:
        return  # named before any choice: not a gap
    picks, choose = _picks(offer)
    with table.factory() as s, s.begin():
        gained = rpg_sheet.advance(
            s,
            story,
            class_key,
            "fixed",
            expected_revision=revision,
            confirm=False,
            dice=Dice(1),
            now=NOW,
            weapon_mastery=offer.weapon_mastery_options[
                : offer.weapon_mastery_count or 0
            ],
            picks=picks,
            choose=choose,
        )
    assert (gained.class_level, gained.roll) == (level, None)
