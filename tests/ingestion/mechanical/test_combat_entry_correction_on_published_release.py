"""CRD Issue 15d review correction of combat entry, through
``POST /api/stories/{id}/turns`` on the published accepted release.

**Printed Initiative.** A creature rolls with the Initiative modifier its
stat block prints, at Initiative and on joining at the start of a round,
whether or not that modifier is its Dexterity's. A stat block that prints
none is never rolled in.

**An unseen arrival.** The map's own token says whether the party has seen a
combatant (``Token.hidden``); the proposal's ``visibility`` is the model's
and only advisory. Each test sends the contrary proposal (``shown``) for a
hidden token and reads every surface a player or the Writer gets.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg import encounters
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    REQUESTS,
    _rows,
    _rpg_story,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    GM,
    _bound,
    _creatures,
    _d20,
    _entry,
    _fight,
    _mapped,
    _new,
    _order,
    _provenance,
    _ref,
    _token,
)
from tests.ingestion.mechanical.test_rpg_actions_on_published_release import (
    _advanced,
    _pending,
    _resume,
    _roll,
    _sheet,
)

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest


ARCHMAGE = "monsters.mages.archmage"  # Initiative +7 (17); Dexterity +2
GRAY_OOZE = "monsters.gray_ooze.gray_ooze"  # Initiative -2 (13), as printed
GIANT_INSECT = "spells.giant_insect.giant_insect"  # prints no Initiative


def _audit(client: TestClient, story: str) -> list[tuple[str, str]]:
    """Each audit row of the story's latest Turn: visibility and source."""
    rows = _rows(
        client,
        "SELECT visibility, source FROM rpg_roll_audit WHERE story_id = :s"
        " AND turn_id = (SELECT turn_id FROM rpg_roll_audit WHERE story_id = :s"
        " ORDER BY global_sequence DESC LIMIT 1) ORDER BY global_sequence",
        s=story,
    )
    return [(r.visibility, r.source) for r in rows]


def _writer(since: int) -> str:
    """Everything the Writer was sent after request number *since*."""
    return "\n".join(
        block.text
        for request in REQUESTS[since:]
        if request.pass_id.value == "writer"
        for block in (*request.system_blocks, *request.rendered_blocks)
    )


def _public(client: TestClient, story: str) -> str:
    """The player's surfaces: the scene and the pending interaction."""
    scene = client.get(f"/api/stories/{story}/scene")
    assert scene.status_code == 200, scene.text
    pending = client.get(f"/api/stories/{story}/rpg/pending-interaction")
    return scene.text + pending.text


def test_an_archmage_enters_at_initiative_with_its_printed_modifier(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An ordinary narrated Archmage: its printed +7 is not its Dexterity
    (+2). It enters at Initiative and takes its place on 10 + 7."""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    rolled = _d20(monkeypatch, 1, 10)  # the hero, then the Archmage
    mage = _new("Vess", ARCHMAGE)
    refs = [_ref(hero, "character"), mage["subject"]]
    gm.append([_entry("start_encounter", refs, refs, (mage,))])
    body = _turn(client, story, "I face the archmage.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", "1d20"]
    ((vess, name, _, document),) = _creatures(client, story)
    assert (name, document["template_record_key"]) == ("Vess", ARCHMAGE)
    assert _order(client, story)[0] == (vess, 17)
    started = _provenance(client, story, "start_encounter")
    assert started["rolls"][1]["breakdown"] == {"initiative_modifier": 7}


def test_printed_modifiers_are_used_as_recorded_on_joining(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the start of a round an Archmage (+7) and a Gray Ooze (printed
    -2 beside a score of 13) join: each rolls a d20 and adds what its stat
    block prints. The score is never used in place of the roll."""
    story = _rpg_story(client)
    _d20(monkeypatch, 10, 10)
    hero, _ = _fight(client, gm, story)
    standing = _order(client, story)
    mage, ooze = _new("Vess", ARCHMAGE), _new("The Seep", GRAY_OOZE)
    everyone = [
        mage["subject"],
        *(_ref(s, "character" if s == hero else "creature") for s, _ in standing),
        ooze["subject"],
    ]
    rolled = _d20(monkeypatch, 10, 10)
    arriving = [mage["subject"], ooze["subject"]]
    gm.append([_entry("join_encounter", arriving, everyone, (mage, ooze))])
    body = _turn(client, story, "More of them.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", "1d20"]
    ids = {name: cid for cid, name, _, _ in _creatures(client, story)}
    order = dict(_order(client, story))
    assert (order[ids["Vess"]], order[ids["The Seep"]]) == (17, 8)
    assert all(order[s] == total for s, total in standing)  # the rest stand
    joined = _provenance(client, story, "join_encounter")
    assert [r["modifier"] for r in joined["rolls"]] == [7, -2]


@pytest.mark.parametrize("operation", ["start_encounter", "join_encounter"])
def test_a_stat_block_with_no_printed_initiative_enters_by_neither_door(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """A Giant Insect is brought by its spell, which says when it acts. Named
    as an ordinary combatant it is refused before any die, and no instance
    is made. (A narrated one is refused on its Hit Points, which its stat
    block does not print as a number either; an instance the engine holds
    is refused on the missing Initiative entry:
    ``tests/pipeline/rpg/test_printed_initiative.py``.)"""
    story = _rpg_story(client)
    hero = _sheet(client, story)
    refs = [_ref(hero, "character")]
    if operation == "join_encounter":
        _d20(monkeypatch, 10, 10)
        hero, wolf = _fight(client, gm, story)
        refs = [
            _ref(s, "character" if s == hero else "creature")
            for s, _ in _order(client, story)
        ]
        del wolf
    before = _creatures(client, story)
    rolled = _d20(monkeypatch)
    insect = _new("The Mantis", GIANT_INSECT)
    arriving = (
        [insect["subject"]]
        if operation == "join_encounter"
        else [*refs, insect["subject"]]
    )
    gm.append([_entry(operation, arriving, [*refs, insect["subject"]], (insect,))])
    body = _turn(client, story, "A giant mantis looms.")
    assert body["disposition"] == "pipeline_error", body
    assert GIANT_INSECT in body["pipeline_error_summary"]
    assert rolled == [] and _creatures(client, story) == before


# ---------------------------------------------------------------------------
# An unseen arrival
# ---------------------------------------------------------------------------


def test_a_shown_join_of_a_hidden_token_is_recorded_hidden(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lurker's token is hidden; the GameMaster proposes its join as
    ``shown``. Code goes by the token: the record is hidden, and the Writer
    is not told anyone joined."""
    story = _rpg_story(client)
    yard = _mapped(client, story, _sheet(client, story))
    _d20(monkeypatch, 10, 10)
    hero, _ = _fight(client, gm, story)
    standing = _order(client, story)
    lurker = _new("Skulk the Unseen")
    everyone = [
        *(_ref(s, "character" if s == hero else "creature") for s, _ in standing),
        lurker["subject"],
    ]
    entry = _entry("join_encounter", [lurker["subject"]], everyone, (lurker,))
    assert entry["visibility"] == "shown"  # the contrary proposal
    entry["encounter"]["tokens"] = [_bound(lurker["subject"], "lurker")]
    gm.append([entry])
    before = len(REQUESTS)
    body = _turn(client, story, "I press the attack.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]

    skulk = next(c for c, name, _, _ in _creatures(client, story) if "Skulk" in name)
    token = _token(client, yard, "lurker")
    assert (token.ref, token.hidden) == (f"creature:{skulk}", True)
    assert _audit(client, story) == [("hidden", "hidden")]
    told = _writer(before)
    assert told and "Joins combat" not in told
    shown = _public(client, story) + json.dumps(body) + told
    assert "lurker" not in shown and skulk not in shown and "Skulk" not in shown


def test_a_mixed_start_shows_the_seen_and_hides_the_unseen(
    client: TestClient, gm: GM
) -> None:
    """Combat starts with the hero, the goblin in plain view and the hidden
    lurker, proposed ``shown`` in a story whose Sojourner rolls. The start
    stays public and the hero's die stays theirs; the goblin's die is rolled
    in the open, the lurker's hidden, and they do not share one."""
    story = _rpg_story(client, dice=DiceHandling.PLAYER_ROLLS)
    hero = _sheet(client, story)
    yard = _mapped(client, story, hero)
    grik, skulk = _new("Grik"), _new("Skulk the Unseen")
    # The creatures first, so their dice are thrown before the Turn pauses.
    refs = [skulk["subject"], grik["subject"], _ref(hero, "character")]
    entry = _entry("start_encounter", refs, refs, (grik, skulk))
    entry["encounter"]["tokens"] = [
        _bound(grik["subject"], "goblin"),
        _bound(skulk["subject"], "lurker"),
    ]
    # Whatever a model puts in the code-owned field is overwritten.
    entry["encounter"]["unseen"] = [grik["subject"]]
    gm.append([entry])
    before = len(REQUESTS)
    body = _turn(client, story, "I draw steel as the goblin snarls.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]

    # Paused for the hero's own Initiative die, both creatures' dice thrown.
    view = _pending(client, story)
    assert view["interaction_phase"] == "pending_roll"
    kinds = [
        r.kind
        for r in _rows(
            client,
            "SELECT kind FROM action_resolution_events WHERE story_id = :s"
            " AND kind LIKE '%roll' ORDER BY event_order",
            s=story,
        )
    ]
    assert kinds == ["hidden_roll", "ai_roll"]  # the lurker's, then the goblin's
    paused = _public(client, story) + json.dumps(body) + _writer(before)
    assert "Skulk" not in paused and "lurker" not in paused

    advanced = _advanced(_roll(client, story, view["pending_roll"], 15))
    before = len(REQUESTS)
    resumed = _resume(client, story, advanced["sequence_id"])
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["disposition"] == "delivered", resumed.text

    ids = {name: cid for cid, name, _, _ in _creatures(client, story)}
    assert _token(client, yard, "goblin").ref == f"creature:{ids['Grik']}"
    lurking = _token(client, yard, "lurker")
    assert (lurking.ref, lurking.hidden) == (
        f"creature:{ids['Skulk the Unseen']}",
        True,
    )
    assert {s for s, _ in _order(client, story)} == {hero, *ids.values()}
    # The start is public (the hero and the goblin are in it): one audit row
    # per die, the lurker's alone hidden ...
    assert _audit(client, story) == [
        ("hidden", "hidden"),
        ("shown", "ai"),
        ("player", "player"),
    ]
    told = _writer(before)
    assert "Combat begins" in told
    # ... and the lurker is on no player or Writer surface.
    shown = _public(client, story) + resumed.text + told
    assert "Skulk" not in shown and ids["Skulk the Unseen"] not in shown
    assert "lurker" not in shown


# ---------------------------------------------------------------------------
# The code-owned stamp
# ---------------------------------------------------------------------------

MAP = uuid4()


def _proposal(combatants: list[UUID], **encounter: Any) -> RollProposal:
    refs = [_ref(str(c)) for c in combatants]
    return RollProposal.model_validate(
        {
            "check_label": "Initiative",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": "join_encounter",
            "encounter": {"combatants": refs, "tie_order": refs, **encounter},
        }
    )


def _mint(proposal: RollProposal, tokens: encounters.MapTokens | None) -> RollProposal:
    (out,) = encounters.mint([proposal], uuid4(), lambda ref: True, tokens)
    return out


def test_a_stored_creature_on_a_hidden_token_is_unseen_without_a_binding() -> None:
    """A creature already bound to a hidden token joins with no
    ``encounter.tokens``: the map still says the party has not seen it."""
    wolf, dog = uuid4(), uuid4()
    tokens = encounters.MapTokens(
        MAP,
        {"w": f"creature:{wolf}", "d": f"creature:{dog}", "h": "character:x"},
        hidden=frozenset({"w", "h"}),
    )
    out = _mint(_proposal([wolf]), tokens)
    assert out.encounter is not None
    assert out.encounter.unseen == (SubjectRef(kind="creature", subject_id=wolf),)
    assert out.visibility.value == "hidden"  # nobody in it is seen
    mixed = _mint(_proposal([wolf, dog]), tokens)
    assert mixed.encounter is not None
    assert [r.subject_id for r in mixed.encounter.unseen] == [wolf]
    assert mixed.visibility.value == "shown"  # the dog's arrival is public


def test_the_stamp_is_the_maps_and_never_the_models() -> None:
    wolf = uuid4()
    claimed = _proposal([wolf], unseen=[_ref(str(wolf))])
    seen = encounters.MapTokens(MAP, {"w": f"creature:{wolf}"})
    for tokens in (seen, None):
        out = _mint(claimed, tokens)
        assert out.encounter is not None and out.encounter.unseen == ()
        assert out.visibility.value == "shown"
