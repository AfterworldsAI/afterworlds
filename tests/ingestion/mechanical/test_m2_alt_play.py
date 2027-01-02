"""CRD Issue 15d (#231) M2 alternate party route ("M2 Vale"), played
noninteractively: ``m2_alt_play.run`` (``play.py --party vale``) with the
terminal's defaults on the selected release. The Monk hero, the Paladin and
Ranger companions, their earned XP, levels, rests, restarts and martial
features. Diagnostics, never M2 acceptance; the owner route's F/R/B pins
stay in ``test_m2_owner_play.py``."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID

import pytest

from afterworlds.pipeline.rpg import trait_legality
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from tests.ingestion.mechanical import m2_alt_sheets as alt
from tests.ingestion.mechanical.m2_alt_play import HERO, run
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import g1_store
from tests.services.dnd5e_state.builders import real_index

__all__ = ["g1_store"]  # fixture used by pytest

C31 = UUID("89a0913e-2c1d-5c0c-a9ad-f3fdb9884120")
TOTALS = (66, 166, 266, 299, 315)
LATER_TOTALS = (465, 665, 848, 914, 1297, 1697, 2080, 2446, 2812)
LATER_TOTALS += (3262, 3762, 4245, 4745, 5245, 5728, 6228, 6728, 6911)
NAMES = ((HERO, "M"), ("Tova", "P"), ("Kesh", "N"))


def test_the_alternate_sheets_leave_only_the_heros_origin_choice_open() -> None:
    """The companions' sheets are complete (origin choices made, the Dwarf's
    Poison resistance recorded, no stray cantrip). The hero's Wood Elf lineage
    is left for the Sojourner's own ``origin-choice``."""
    index = real_index()
    for member in ("P", "N"):
        state = alt.sheet(member)
        assert trait_legality.origin_choices(index, state) == (), member
        assert state.hit_points.maximum == alt.level_1_maximum(member)
        cls = alt.vector(member)["class_key"]
        assert not any(a.source.record_key == cls for a in state.spell_access or ())
    resist = {str(r.damage_type) for r in alt.sheet("P").damage_responses or ()}
    assert any("poison" in r for r in resist), resist
    hero = alt.hero_sheet("M")
    [open_] = trait_legality.origin_choices(index, hero)
    assert "wood_elf" in open_.values
    assert alt.equipment_options("P") == {
        "classes.paladin": "A",
        "character_origins.acolyte": "B",
    }


def _store(request: pytest.FixtureRequest) -> Path:
    cached = os.environ.get("M2_OWNER_STORE") or os.environ.get("CRD21_G1_STORE")
    return Path(cached) if cached else Path(request.getfixturevalue("g1_store"))


def _played(request: pytest.FixtureRequest, tmp_path: Path, **kw: bool) -> str:
    if CERTIFIED_RELEASE[2] != C31:
        pytest.skip("the selected release is not C31: re-pin the route's outcome")
    lines: list[str] = []

    def ask(key: str, question: str, default: str) -> str:
        assert question.startswith("[THIS WINDOW] "), question
        return "t" if key == "mode" else default

    try:
        game = run(_store(request), ask, lines.append, tmp_path, **kw)
    finally:
        # Kept beside the played store (pytest's ``--basetemp`` keeps it), for
        # review, also when the run stops with an error.
        transcript = "\n".join(lines)
        (tmp_path / "transcript.log").write_text(transcript, encoding="utf-8")
    assert [label for label, ok in game.results if ok is not True] == [], transcript
    assert game.blocked == [], transcript
    assert not game.failed(), transcript
    return transcript


def test_the_alternate_party_plays_to_level_2_and_survives_a_restart(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    transcript = _played(request, tmp_path)
    for held in (
        "origin choice made: Wood Elf",
        "Accept offers Unarmored Defense against the ordinary base",
        f"{HERO}'s base AC is the chosen monk_unarmored_defense (stored sheet)",
        "Tova and Kesh bound",
        "Tova's Lay on Hands pool is recorded full at bind (5, none spent)",
        "Tova's Lay on Hands healed Sorrel before the party's first rest",
        "Tova's pool paid for it (backend read)",
        "Martial Arts: the Bonus Action Unarmed Strike (stored records)",
        "Kesh's longbow spends one of Kesh's arrows a shot (stored holdings)",
        "Tova's Lay on Hands pool restored",
        "refused naming 300 and 299",
        f"{HERO} is level 2",
        "Tova takes the Defense Fighting Style (stored feats)",
        "Kesh takes the Archery Fighting Style (stored feats)",
        "same transcript",
        "both companions still bound",
        "play continues: the same vault, the same +4",
    ):
        assert f"[PASS] {held}" in transcript, (held, transcript)
    for xp in TOTALS:
        assert transcript.count(f": {xp} XP (backend read)") == 3, (xp, transcript)
    for name, member in NAMES:
        top = alt.vector(member)["levels"][1]["expect"]["hp_max"]
        assert f"[PASS] {name}: maximum {top} (the build's)" in transcript


def test_the_alternate_party_reaches_level_5_and_survives_the_restarts(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    # shortcut: owner-route.md's whole ledger (about as long as the owner
    # route's extended run), so opt-in; a scheduled job if it must guard.
    if os.environ.get("M2_ALT_EXTENDED") != "1":
        pytest.skip("set M2_ALT_EXTENDED=1 to play the alternate party to level 5")
    transcript = _played(request, tmp_path, extended=True)
    for xp in (*TOTALS, *LATER_TOTALS):
        assert transcript.count(f": {xp} XP (backend read)") == 3, (xp, transcript)
    for held in (
        "Flurry of Blows spent a Focus Point",
        "Archery: +2 on Kesh's longbow attack roll (stored records)",
        "Deflect Attacks was offered and taken (ledger read)",
        "Open Hand Technique's topple was resolved (stored records)",
        "Sacred Weapon spent a Channel Divinity use",
        "Colossus Slayer's die on the hurt foe (stored records)",
        "Stunning Strike was resolved (stored records)",
        f"{HERO}'s Extra Attack: two attacks in one Attack action",
        "Tova's Extra Attack: two attacks in one Attack action",
        "Kesh's Extra Attack: two attacks in one Attack action",
        f"{HERO} is a Warrior_Of_The_Open_Hand",
        "Tova takes oath_of_devotion",
        "Kesh takes hunter",
        f"{HERO} took feats.ability_score_improvement",
        f"{HERO} is level 5 after the restart",
        "Tova is level 5 after the restart",
        "Kesh is level 5 after the restart",
        "each member has 6911 XP after the restart",
    ):
        assert f"[PASS] {held}" in transcript, (held, transcript)
    for name, member in NAMES:
        for level in (3, 4, 5):
            top = alt.vector(member)["levels"][level - 1]["expect"]["hp_max"]
            assert f"[PASS] {name}: maximum {top} (the build's)" in transcript
