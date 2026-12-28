"""CRD Issue 15d (#231) M1 Owner playtest, played noninteractively.

Runs ``m1_owner_play.run`` (the runner behind
``review-15d-m1/m1-owner-play/play.py``) with scripted answers: the same
uvicorn-served app, the same HTTP requests, the same checks. Every prompt
must be answered here and every answer used.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.ingestion.mechanical.m1_owner_play import run
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import g1_store

__all__ = ["g1_store"]  # fixture used by pytest

#: The Owner's answers at the defaults: terminal play, the faulty, invented
#: and legal proposals in turn, #256's dice, both legacy seeds, fixed HP;
#: then the Sage's off-list increase and a Constitution increase (#265).
ANSWERS = {
    "mode": "t",
    "proposal#1": "1",
    "proposal#2": "2",
    "proposal#3": "3",
    "athletics-1-d20": "12",
    "seed-resistance": "y",
    "initiative-1-d20": "2 20 1",
    "bite-d20": "15",
    "hp-method": "fixed",
    "initiative-2-d20": "11 9",
    "seed-maximum": "y",
    "sage-bad-increase": "+2 strength and +1 wisdom",
    "sage-increase": "+2 constitution and +1 intelligence",
    "seed-increase": "y",
    "repair-increase": "+2 Constitution and +1 Intelligence",
}


def test_the_owner_playtest_plays_through_with_default_choices(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    cached = os.environ.get("CRD21_G1_STORE")
    store = Path(cached) if cached else request.getfixturevalue("g1_store")
    asked: list[str] = []
    lines: list[str] = []

    def ask(key: str, question: str, default: str) -> str:
        asked.append(key)
        assert key in ANSWERS, f"unanswered prompt {key!r}: {question}"
        assert ANSWERS[key] == default, (key, default)  # defaults are #256's run
        return ANSWERS[key]

    game = run(store, ask, lines.append, tmp_path)
    transcript = "\n".join(lines)
    assert sorted(asked) == sorted(ANSWERS), transcript
    failed = [label for label, ok in game.results if ok is not True]
    assert failed == [], transcript
    assert len(game.results) >= 40, transcript
    # What the Owner reads: the player's surfaces and the Writer's lines.
    assert "Sidebar: Brom, Fighter 2, HP 7/20" in transcript, transcript
    assert "Hit Points: 12 -> 7" in transcript, transcript
    assert "classes.fighter.tactical_mind" in transcript, transcript
    # The second character: the Owner's increase, derived HP after a restart.
    restarted = transcript.split("== 14.", 1)[1]
    assert "Sidebar: Ilse, Wizard 1, HP 8/8" in restarted, transcript
    assert "C25" not in transcript, transcript
    # The open increase: refused by name before any die, then picked.
    assert "make the choice on the sheet first" in transcript, transcript
