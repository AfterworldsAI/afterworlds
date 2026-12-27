"""#231 M1 (CRD Issue 15d): prompt v53, the roster markers and the needed
fields the engine never asks for.

The scene marks every roster holder ``prose_holds.check_covering`` reads:
``start_turn_aura`` (Stench, Gibbering, Fear Aura, Vile Appearance) or
``aura_of_authority``, each with its printed reach (``aura_reach.REACH``),
and a character whose drop reward reads ``enemies_within_10_feet`` or
``target_is_enemy`` (``drop_reward``). The prompt and tool give each its own
test from its SRD line (``monsters-A-Z.md``), apply Total Cover to Emanations
only (``rules-glossary.md``:221), and no longer promise an ask the engine
never makes: a needed field left null fails the Turn.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.pipeline.rpg import aura_reach, fiend, prose_holds, scene
from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.pipeline.rpg.service import load_adjudication_prompt
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m1_gm_contract import _descriptions
from tests.pipeline.rpg.test_prose_holds import (
    _caught,
    _edge,
    _fighter,
    _lone_start,
    _many,
    _mob,
    _roster,
    _stating,
)

_M = "monsters."
CAPTAIN = _M + "hobgoblins.hobgoblin_captain"
SRD = "docs/sources/community/dnd-5e-srd-markdown/"


def _flat(text: str) -> str:
    return " ".join(text.split())


def _prompt() -> str:
    return _flat(load_adjudication_prompt())


def _tool() -> str:
    return json.dumps(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC)


# ---------------------------------------------------------------------------
# The scene marks each roster holder, with its reach
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("template", sorted(aura_reach.REACH))
def test_the_scene_marks_every_roster_holder_with_its_reach(template: str) -> None:
    marked = scene._subject(_mob(template), False)  # noqa: SLF001
    entry, feet = aura_reach.REACH[template]
    marker = (
        "start_turn_aura"
        if template in prose_holds.START_TURN_AURAS
        else "aura_of_authority"
    )
    assert (marked[marker], marked["aura_feet"]) == (entry, feet)
    other = {"start_turn_aura", "aura_of_authority"} - {marker}
    assert not other & marked.keys()


def test_every_check_covering_holder_has_a_reach_and_a_marker() -> None:
    """Recurrence guard: a holder added to either code table without a reach
    would go unmarked, so the GameMaster could never know to name it."""
    covering = prose_holds.START_TURN_AURAS.keys() | prose_holds.AURA_OF_AUTHORITY
    assert covering == aura_reach.REACH.keys()


def test_ordinary_subjects_carry_no_roster_marker() -> None:
    for subject in (
        _mob("animals.wolf"),
        _mob(_M + "shield_guardian.shield_guardian"),
        _fighter(),
    ):
        marked = scene._subject(subject, False)  # noqa: SLF001
        assert not {"start_turn_aura", "aura_of_authority", "aura_feet"} & set(marked)
    assert "drop_reward" not in scene._subject(_fighter(), False)  # noqa: SLF001


def test_without_its_reach_a_holder_is_unmarked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: the marker is read from ``aura_reach.REACH``."""
    hezrou = _mob(_M + "hezrou.hezrou")
    assert "start_turn_aura" in scene._subject(hezrou, False)  # noqa: SLF001
    monkeypatch.setattr(aura_reach, "REACH", {})
    assert "start_turn_aura" not in scene._subject(hezrou, False)  # noqa: SLF001


def test_the_scene_marks_a_drop_reward_holder() -> None:
    fiend_warlock = _character(
        {"cls": "classes.warlock", "level": 3, "sub": "classes.warlock.fiend_patron"}
    )
    assert fiend.holds(fiend_warlock)
    assert scene._subject(fiend_warlock, False)["drop_reward"] is True  # noqa: SLF001
    # Before the subclass level nothing can hold it.
    novice = _character({"cls": "classes.warlock", "level": 1})
    assert not fiend.holds(novice) and not fiend.may_hold(novice)
    assert "drop_reward" not in scene._subject(novice, False)  # noqa: SLF001


def test_an_unreadable_drop_reward_sheet_still_renders_marked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A legacy sheet ``fiend.holds`` refuses must not break the scene for
    the whole story; it is marked, since a stated field is never wrong."""
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    def refuse(_s: Any) -> bool:
        raise AdjudicationRefusal(RefusalKind.INVALID_SELECTION, "legacy sheet")

    monkeypatch.setattr(fiend, "holds", refuse)
    marked = scene._subject(_fighter(), False)  # noqa: SLF001
    assert marked["drop_reward"] is True


def test_without_the_feature_reader_no_drop_reward_is_marked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: the marker is the feature's own reader."""
    holder = _character(
        {"cls": "classes.warlock", "level": 3, "sub": "classes.warlock.fiend_patron"}
    )
    monkeypatch.setattr(fiend, "holds", lambda _s: False)
    monkeypatch.setattr(fiend, "may_hold", lambda _s: False)
    assert "drop_reward" not in scene._subject(holder, False)  # noqa: SLF001


# ---------------------------------------------------------------------------
# Each marker's test, from its source line
# ---------------------------------------------------------------------------


def _source(name: str) -> str:
    with open(SRD + name, encoding="utf-8") as f:
        return f.read()


def test_the_source_lines_the_prompt_restates() -> None:
    """The printed tests the prompt hands the GameMaster, read from source."""
    monsters = _source("monsters-A-Z.md")
    for line in (
        "any creature that starts its turn in a 5-foot Emanation originating"
        " from the ghast",
        "_Success:_ The target is immune to this ghast's Stench for 24 hours.",
        "any creature that starts its turn within 20 feet of the mouther",
        "any creature that starts its turn in a 10-foot Emanation originating"
        " from the hezrou",
        "any enemy that starts its turn in the aura",
        "any Beast or Humanoid that starts its turn within 30 feet of the hag"
        " and can see the hag's true form",
        "While in a 10-foot Emanation originating from the hobgoblin, the"
        " hobgoblin and its allies have Advantage on attack rolls and saving"
        " throws",
        "If the guardian is within 60 feet of the amulet's wearer",
        "while the wearer is within 5 feet of the guardian",
    ):
        assert line in monsters, line
    hezrou = monsters.index("in a 10-foot Emanation originating from the hezrou")
    assert "immune" not in monsters[hezrou : monsters.index("\n", hezrou)]
    glossary = _source("rules-glossary.md")
    assert "To block a line, an obstruction must provide Total Cover." in glossary
    assert "An Emanation is an area of effect" in glossary
    classes = _source("classes.md")
    assert "protective, unseeable aura in a 10-foot Emanation" in classes


def test_the_prompt_gives_each_roster_marker_its_own_test() -> None:
    prompt = _prompt()
    # v53 introduced them; it stays in the history under v54.
    assert "; v53 (CRD Issue 15d, #231 M1 roster markers" in prompt
    for marker in ("start_turn_aura", "aura_of_authority", "aura_feet", "drop_reward"):
        assert f"`{marker}`" in prompt, marker
    for entry, _ in aura_reach.REACH.values():
        assert entry in prompt, entry
    for text in (
        # Start auras: every begin_turn, the predicates only the GM knows.
        "On a `begin_turn` of any other subject, name it",
        "`Fear Aura` covers only the pit fiend's enemies",
        "`Vile Appearance` only a Beast or Humanoid that can see the hag's true"
        " form",
        "in the last 24 hours is immune and is left out",
        "a hezrou's `Stench` and `Gibbering` give no such immunity",
        "Dying or not, while the scene marks a `start_turn_aura` creature other"
        " than the subject, give `auras_in_range` too",
        # Authority: allies other than itself; its own roll is the engine's.
        "whose roller other than the holder is the holder's ally within its reach",
        "Its own attack roll or save needs no naming",
        "don't retry it with another list",
        # What naming does, and what omission does.
        "the engine refuses that operation before any die, naming no creature",
        "which is a wrong result, never a way to avoid the refusal",
        # Total Cover on Emanations only.
        "blocked by an obstruction giving Total Cover is not in it",
        "Aura of Protection) is an area of effect",
        "so Total Cover does not take a creature out of it",
        "every naming states what the map shows",
        "A naming the map contradicts can be refused before any die",
        "The engine does not ask again; the Turn fails.",
        # Only what the engine reads (see the off-roster residual below).
        "for a combatant of the encounter, or a creature the operation itself"
        " names, the engine refuses",
        "A marked creature outside both is not read for this yet.",
        # Protection is judged from Bound's naming, never narrowed.
        "apply Bound's 60 feet even when the wearer is beyond 5 feet",
    ):
        assert text in prompt, text
    # The superseded unmarked bullet is gone.
    assert "A combatant whose start-of-turn aura reaches a subject" not in prompt


def test_every_auras_in_range_field_names_the_roster_markers() -> None:
    found = list(
        _descriptions(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC, "auras_in_range")
    )
    assert len(found) >= 2, found
    for text in found:
        flat = _flat(text)
        assert "aura_of_authority" in flat and "aura_feet" in flat, flat
        assert "Total Cover" in flat and "state what it shows" in flat, flat
        assert "Also, unmarked" not in flat, flat
    top = [t for t in found if "start_turn_aura" in t]
    assert top, "the begin_turn list names the start aura marker"
    assert "never narrowed to 5 feet" in _tool()


# ---------------------------------------------------------------------------
# No promised ask the engine never makes
# ---------------------------------------------------------------------------


def test_no_field_promises_an_ask_the_engine_does_not_make() -> None:
    prompt, tool = _prompt(), _flat(_tool())
    for stale in (
        "when the engine asks for it (it names no creature when it asks)",
        "Null when not asked",
        "Points when the engine asks (an attacker whose feature rewards",
        "stated when the engine asks",
    ):
        assert stale not in prompt, stale
        assert stale not in tool, stale
    assert prompt.count("The engine does not ask for it") == 2
    assert "the engine never asks, and a needed list left null fails the Turn" in tool


# ---------------------------------------------------------------------------
# The engine answers the shapes the contract describes
# ---------------------------------------------------------------------------


def test_a_start_aura_stated_empty_named_and_unstated() -> None:
    """The begin_turn shapes: [] (out of reach, behind Total Cover, immune)
    starts the turn; named refuses before any die; unstated asks nothing
    of the GameMaster again: the Turn's refusal is final."""
    fighter, hezrou = _fighter(), _mob(_M + "hezrou.hezrou", hp=136)
    _many(
        fighter, [_stating(_edge(fighter))], hezrou, document=_roster(fighter, hezrou)
    )
    named = _caught(lambda: _lone_start(hezrou, hezrou))
    assert named.kind is RefusalKind.UNSUPPORTED_CAPABILITY, named
    unstated = _caught(lambda: _lone_start(hezrou))
    assert unstated.kind is RefusalKind.MISSING_STATE, unstated


def test_residual_a_marked_creature_off_the_roster_is_not_read() -> None:
    """Pins the residual the prompt states ("not read for this yet"): a
    story Hezrou the scene marks, but neither a combatant nor named by the
    operation, is ignored even when named. When the service reads it, this
    flips: drop the prompt sentence and this test together."""
    fighter, hezrou = _fighter(), _mob(_M + "hezrou.hezrou", hp=136)
    _many(
        fighter, [_stating(_edge(fighter), hezrou)], hezrou, document=_roster(fighter)
    )


def test_a_captains_ally_named_refuses_and_its_own_roll_needs_no_naming() -> None:
    """Authority: a roller other than the Captain named as its ally refuses;
    stated empty, the roll goes on; the Captain's own save is refused
    whatever the list says (``refuse_authority``)."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg import saves

    captain = _mob(CAPTAIN)
    own = _caught(lambda: saves.prepare(captain, AbilityScore.DEXTERITY, 15, "held"))
    assert own.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    holders = [captain]
    roller = {"someone"}
    assert prose_holds.check_covering(holders, None, roller, ()) == {
        str(captain.subject_id)
    }
    named = _caught(
        lambda: prose_holds.check_covering(holders, None, roller, (_ref_of(captain),))
    )
    assert named.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    # Its own roll alone asks nothing of the list.
    assert (
        prose_holds.check_covering(holders, None, {str(captain.subject_id)}, None)
        == set()
    )


def _ref_of(subject: Any) -> Any:
    from tests.pipeline.rpg.test_creature_attacks import _ref

    return _ref(subject)
