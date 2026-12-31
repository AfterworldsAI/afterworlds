"""#231 M2 builds: the origin controls of ``review-15d-m2/preparation/builds``
(``invalid.json``) and their legal alternatives, through the product's own
judges and repair. The prep probe judged these only on the builders' Elf
Sage; here each runs with its own species and background.

* ``ctl.versatile_repeats_alert``: a Human Criminal's Versatile feat may not
  be Alert again (the Criminal grants it). Not offered, refused by name.
* ``ctl.versatile_general_feat``: Versatile grants an Origin feat, not the
  Ability Score Improvement. Not offered, refused by name.
  Alternatives: Skilled and Savage Attacker, offered and raising nothing.
* ``ctl.dwarf_max_omits_toughness``: the stated maximum carries Dwarven
  Toughness (+1 per level); a maximum without it is refused.
* ``ctl.dwarf_resistance_omitted``: the omitted Poison resistance is named
  and the sheet's own repair adds it, cited to Dwarven Resilience.
* ``ctl.lineage_unknown``: an Elven Lineage outside the vocabulary is
  refused when the sheet is read.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    OriginSelection,
)
from afterworlds.pipeline.rpg import feat_legality, sheet_legality, trait_legality
from afterworlds.services import rpg_sheet
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    rebackgrounded,
)
from tests.services.dnd5e_state.test_sheet_advancement import FIXED, LEVEL_1

HUMAN = "character_origins.human"
DWARF = "character_origins.dwarf"
VERSATILE = GrantSource(record_key=HUMAN, component_key="versatile")


def _human_criminal() -> Dnd5eCharacterState:
    index = real_index()
    base = legal_character(index, "classes.fighter", 1)
    human = base.model_copy(update={"species": OriginSelection(record_key=HUMAN)})
    return rebackgrounded(index, human, "character_origins.criminal")


def _versatile(state: Dnd5eCharacterState, feat: str) -> Dnd5eCharacterState:
    taken = FeatSelection(feat_record_key=feat, source=VERSATILE)
    return state.model_copy(update={"feats": (*(state.feats or ()), taken)})


def test_versatile_offers_only_origin_feats_the_character_may_still_take() -> None:
    state = _human_criminal()
    assert [f.feat_record_key for f in state.feats or ()] == ["feats.alert"]
    (offer,) = feat_legality.choices(real_index(), state)
    assert offer.source == f"{HUMAN}/versatile" and offer.remaining == 1
    assert sorted(o.key.rsplit(":", 1)[1] for o in offer.options) == [
        "feats.magic_initiate",
        "feats.savage_attacker",
        "feats.skilled",
    ]


@pytest.mark.parametrize(
    ("feat", "named"),
    [
        ("feats.alert", "selected 2 times"),
        ("feats.ability_score_improvement", "does not grant"),
    ],
)
def test_versatile_refuses_a_repeat_or_a_general_feat_by_name(
    feat: str, named: str
) -> None:
    index = real_index()
    state = _versatile(_human_criminal(), feat)
    (failure,) = feat_legality.blocking(index, state)
    assert failure.path == f"feats[{feat}]" and named in failure.detail
    with pytest.raises(Exception, match=named):
        rpg_sheet._judge_revision(index, _human_criminal(), state)


@pytest.mark.parametrize("feat", ["feats.skilled", "feats.savage_attacker"])
def test_a_legal_versatile_alternative_raises_nothing(feat: str) -> None:
    state = _versatile(_human_criminal(), feat)
    assert feat_legality.blocking(real_index(), state) == ()
    assert not any(
        c.source == f"{HUMAN}/versatile"
        for c in feat_legality.choices(real_index(), state)
    )


@pytest.mark.parametrize("level", [1, 4])
def test_the_dwarfs_stated_maximum_carries_dwarven_toughness(level: int) -> None:
    index = real_index()
    base = legal_character(index, "classes.fighter", level, hit_die=DieSize.D10)
    base = base.model_copy(
        update={"hit_point_gains": (LEVEL_1, *(FIXED,) * (level - 1))}
    )
    dwarf = base.model_copy(update={"species": OriginSelection(record_key=DWARF)})
    without, _ = sheet_legality.stated_maximum(index, base)
    top, _ = sheet_legality.stated_maximum(index, dwarf)
    assert without is not None and top == without + level
    assert dwarf.hit_points is not None
    omits = dwarf.model_copy(
        update={
            "hit_points": dwarf.hit_points.model_copy(
                update={"maximum": without, "current": without}
            )
        }
    )
    (failure,) = sheet_legality.hit_point_failures(index, omits)
    assert f"not the {top}" in failure.detail and "dwarven_toughness" in failure.detail


def test_the_dwarfs_omitted_resistance_is_named_and_repaired() -> None:
    index = real_index()
    base = legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10)
    dwarf = base.model_copy(update={"species": OriginSelection(record_key=DWARF)})
    assert any(
        f.path == "damage_responses" and "poison" in f.detail
        for f in trait_legality.failures(index, dwarf)
    )
    after, _, changes, _ = rpg_sheet._full_repair(index, dwarf, None)
    assert any("poison" in c and "dwarven_resilience" in c for c in changes)
    assert [
        (r.damage_type, r.source.component_key)
        for r in after.damage_responses or ()
        if r.source.record_key == DWARF
    ] == [("poison", "dwarven_resilience")]
    assert not any(
        f.path == "damage_responses" for f in trait_legality.failures(index, after)
    )


def test_an_unknown_elven_lineage_is_refused_when_read() -> None:
    state = legal_character(real_index(), "classes.fighter", 1)
    data = state.model_dump(mode="json")
    (lineage,) = [c for c in data["choices"] if c["choice_id"] == "elf-lineage"]
    lineage["selected"][0]["value"] = "sea_elf"
    with pytest.raises(ValidationError, match="'sea_elf' is not a elven_lineage"):
        Dnd5eCharacterState.model_validate(data)
