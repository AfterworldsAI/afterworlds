"""CRD Issue 15d (#231) M1: created profiles' Initiative on delivered Turns.

The production app on the published C27 store (the fixtures of
``test_bounded_d20_on_published_release.py``, on the session's shared seed):
``POST /api/stories/{id}/turns`` with only the GameMaster's proposals
scripted. The creator is a legal sheet (``created_profile_builds.py``, judged
by the setup's validation in ``test_created_profile_builds.py``); each created
creature is an ordinary stored instance made through the 2b state service
(``service.create_creature``) with its recorded origin. Nothing casts a spell
or activates an item: a stored origin is a creature already in play, which
is what these Turns play. Where a creature stored mid-fight stands in for a
cast, the test says so.

"Reload" is a second ``create_app`` on the same store file: a fresh session
factory reads the encounter, the creatures and their origins back from the
store (module-level caches in this process are shared).
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from afterworlds.api.app import create_app
from afterworlds.api.config import ApiSettings
from afterworlds.api.pipeline_wiring import _make_rpg_subject_loader
from afterworlds.api.story_bootstrap import ensure_mode_session_state
from afterworlds.models.character_sheet import RpgCharacterSheetBase
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    GrantSource,
    HitPoints,
    SummonOrigin,
    ZeroHitPointTreatment,
)
from afterworlds.models.dnd5e_vocabulary import CreatureType
from afterworlds.models.enums import DiceHandling, RpgPlayStatus, StoryMode
from afterworlds.models.rpg import SubjectRef
from afterworlds.persistence.crud.character_sheet import create_rpg_base_sheet
from afterworlds.persistence.crud.session_state import (
    get_rpg_session_state_by_story,
    update_rpg_session_state,
)
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.created_profile_builds import creator, sustaining
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    _edge_roll,
    _rows,
    _turn,
    client,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _coordination,
    _d20,
    _entry,
    _order,
    _provenance,
    _ref,
    _replays,
)
from tests.services.dnd5e_state.builders import real_index

__all__ = ["client", "g1_store", "gm"]  # fixtures used by pytest

GM = list[list[dict[str, Any]]]
GOBLIN = "monsters.goblins.goblin_warrior"  # Initiative +2 (12), HP 10
#: Each concentration spell's creature and its Hit Points cast at the
#: spell's own level (``spells.md``:417 Medium, :2758, :5284).
SUSTAINED = {
    "spells.animate_objects": ("spells.animate_objects.animated_object", 10),
    "spells.giant_insect": ("spells.giant_insect.giant_insect", 30),
    "spells.summon_dragon": ("spells.summon_dragon.draconic_spirit", 50),
}
STEED = "spells.find_steed.otherworldly_steed"  # HP 5 + 10 x 2 (:2326)
AVATAR = "magic_items.mysterious_deck.avatar_of_death"  # Initiative +3 (13)
FLY = "magic_items.figurine_of_wondrous_power.giant_fly"  # Initiative +1 (11)


# ---------------------------------------------------------------------------
# Seeding: ordinary state-service writes, no Turn
# ---------------------------------------------------------------------------


def _story(client: TestClient, spell: str) -> tuple[str, str]:
    """A story in play whose character is *spell*'s legal creator."""
    resp = client.post(
        "/api/stories", json={"title": "15d", "mode": "rpg", "character_name": "Ilse"}
    )
    assert resp.status_code == 201, resp.text
    story = str(resp.json()["story_id"])
    with client.app.state.session_factory() as s:
        state = get_rpg_session_state_by_story(s, UUID(story))
        assert state is not None
        service.create_character(
            s, state.character_sheet_id, PACKAGE, creator(real_index(), spell), now=NOW
        )
        update_rpg_session_state(
            s,
            state.model_copy(
                update={
                    "play_status": RpgPlayStatus.IN_PLAY,
                    "dice_handling": DiceHandling.AI_ROLLS,
                    "gm_cheating": False,
                }
            ),
        )
        s.commit()
        return story, str(state.character_sheet_id)


def _stored(
    client: TestClient,
    story: str,
    name: str,
    template: str,
    hp: int,
    summon: SummonOrigin | None = None,
    **extra: Any,
) -> str:
    state = CreatureState(
        template_record_key=template,
        hit_points=HitPoints(current=hp, maximum=hp, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
        hazards=(),
        summon=summon,
        **extra,
    )
    with client.app.state.session_factory() as s:
        made = service.create_creature(s, UUID(story), name, PACKAGE, state, now=NOW)
        s.commit()
        return str(made.creature_id)


def _origin(
    source: str,
    creator_id: str | None,
    component: str = "effect",
    effect: str | None = None,
) -> SummonOrigin:
    return SummonOrigin(
        source=GrantSource(record_key=source, component_key=component),
        summoner_subject=UUID(creator_id) if creator_id else None,
        effect_instance_id=effect,
    )


def _concentrating(client: TestClient, sheet: str, spell: str) -> None:
    """The creator's Concentration on *spell* recorded through the state
    service (instance ``made-1``)."""
    with client.app.state.session_factory() as s:
        stored = service.read_character(s, UUID(sheet))
        service.update_character(
            s,
            UUID(sheet),
            stored.state.model_copy(update={"active_effects": (sustaining(spell),)}),
            expected_revision=stored.revision,
            now=NOW,
        )
        s.commit()


@contextmanager
def _reloaded(tmp_path: Path) -> Iterator[TestClient]:
    """A second app on the same store file (the client fixture's copy)."""
    app = create_app(
        ApiSettings(
            database_url=f"sqlite:///{tmp_path / 'store.db'}",
            frontend_dist_dir=tmp_path / "x",
        )
    )
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Turns
# ---------------------------------------------------------------------------


def _refs(client: TestClient, story: str, hero: str) -> list[dict[str, str]]:
    return [
        _ref(s, "character" if s == hero else "creature")
        for s, _ in _order(client, story)
    ]


def _turns(
    client: TestClient, gm: GM, story: str, steed: str | None = None
) -> list[str]:
    """Every remaining turn of the round, each an empty turn on its own
    delivered Turn; the steed's names it unridden. The subjects in turn."""
    encounter = _coordination(client, story).encounter
    assert encounter is not None
    took: list[str] = []
    for _ in range(len(encounter.order) - encounter.upcoming):
        doc = _coordination(client, story).encounter
        assert doc is not None
        who = doc.next_subject
        subject = str(who.subject_id)
        begin = _edge_roll("begin_turn", subject, who.kind)
        if subject == steed:
            begin["riding"] = [{"steed": _ref(subject), "ridden": False}]
        gm.append([begin, _edge_roll("end_turn", subject, who.kind)])
        body = _turn(client, story, "The turn passes.")
        assert body["disposition"] == "delivered", body["pipeline_error_summary"]
        took.append(subject)
    return took


def _started(
    client: TestClient, gm: GM, story: str, hero: str, foe: str
) -> list[tuple[str, int]]:
    """Hero (15 + 2) against a goblin (5 + 2), and their first round run."""
    refs = [_ref(hero, "character"), _ref(foe)]
    gm.append([_entry("start_encounter", refs, refs)])
    body = _turn(client, story, "Steel is drawn.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    _turns(client, gm, story)
    return _order(client, story)


def _join(arriving: list[str], tie_order: list[dict[str, str]]) -> dict[str, Any]:
    return _entry("join_encounter", [_ref(a) for a in arriving], tie_order)


# ---------------------------------------------------------------------------
# The concentration spells: Animate Objects, Giant Insect, Summon Dragon
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("spell", sorted(SUSTAINED))
def test_a_concentrating_creator_cannot_start_a_fight_yet(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, spell: str
) -> None:
    """The limit, delivered: a legal creator concentrating on the spell that
    made its creature rolls Initiative, and the check refuses the
    unexecuted active effect before any die (``checks._refuse_contributors``,
    ``other_effects``). The spell grants its caster nothing on that roll;
    the refusal is an over-hold, not a rule (reported, not patched)."""
    template, hp = SUSTAINED[spell]
    story, hero = _story(client, spell)
    _concentrating(client, hero, spell)
    made = _stored(
        client, story, "Made", template, hp, _origin(spell, hero, effect="made-1")
    )
    foe = _stored(client, story, "Grik", GOBLIN, 10)
    rolled = _d20(monkeypatch, 15, 5)
    refs = [_ref(made), _ref(hero, "character"), _ref(foe)]
    gm.append([_entry("start_encounter", refs, refs)])
    body = _turn(client, story, "Battle is joined.")
    assert body["disposition"] == "pipeline_error", body
    assert f"active effect {spell} can contribute" in body["pipeline_error_summary"]
    assert rolled == []
    assert _coordination(client, story).encounter is None


@pytest.mark.parametrize("spell", sorted(SUSTAINED))
def test_a_sustained_creature_joins_behind_its_creator_and_keeps_it_on_reload(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    spell: str,
) -> None:
    """The creator fights a goblin; between rounds it is concentrating on the
    spell and its creature stands in the fight's area (the stored state
    stands in for a cast, which is not executed). At the next round's start
    the creature joins: no die, on its creator's count, immediately after
    it though the tie order puts it first (``spells.md``:406, :2750, :5275).
    Animate Objects makes two Medium objects (Intelligence 15: +2), each its
    own instance. A second app on the same store reads the same order back
    and runs the round: each creature's turn follows its creator's."""
    template, hp = SUSTAINED[spell]
    story, hero = _story(client, spell)
    foe = _stored(client, story, "Grik", GOBLIN, 10)
    _d20(monkeypatch, 15, 5)
    standing = _started(client, gm, story, hero, foe)
    assert standing == [(hero, 17), (foe, 7)]

    _concentrating(client, hero, spell)
    count = 2 if spell == "spells.animate_objects" else 1
    origin = _origin(spell, hero, effect="made-1")
    made = [
        _stored(client, story, f"Made {i}", template, hp, origin) for i in range(count)
    ]
    rolled = _d20(monkeypatch)
    gm.append([_join(made, [*map(_ref, made), *_refs(client, story, hero)])])
    body = _turn(client, story, "It comes to the fight.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == []
    expected = [(hero, 17), *((m, 17) for m in made), (foe, 7)]
    assert _order(client, story) == expected
    assert _replays(client, story)
    joined = _provenance(client, story, "join_encounter")
    assert [p["member"]["subject_id"] for p in joined["placed"]] == made
    assert {p["creator"]["subject_id"] for p in joined["placed"]} == {hero}
    assert len(set(made)) == count  # independent instances

    with _reloaded(tmp_path) as again:
        assert _order(again, story) == expected
        assert _turns(again, gm, story) == [s for s, _ in expected]
        assert _order(again, story) == expected
        rows = _rows(
            again,
            "SELECT creature_id, revision FROM dnd5e_creatures WHERE story_id = :s",
            s=story,
        )
        assert {str(r.creature_id) for r in rows} == {*made, foe}


#: Each control's precise refusal (``created_turns`` / ``encounters``), and
#: whether the party's summary keeps it or only its kind
#: (``disclosure.public_error``, which logs the precise text).
CONTROLS = {
    "concentration_ended": ("[invalid_selection]", "no longer has", True),
    "another_component": ("[invalid_selection]", "states no turn placement", False),
    "no_creator": ("[missing_state]", "records no creator", False),
    "another_spell": (
        "[unsupported_capability]",
        "was created by spells.animate_objects, which places its turn",
        False,
    ),
    "no_origin": ("[unsupported_capability]", "prints no Initiative entry", None),
}


DISCLOSURE = "afterworlds.pipeline.rpg.disclosure"


def _logged(caplog: pytest.LogCaptureFixture) -> list[str]:
    """What the disclosure logger recorded privately when it withheld a
    refusal's precise text from the party."""
    return [r.getMessage() for r in caplog.records if r.name == DISCLOSURE]


def _refusal(body: dict[str, Any], caplog: pytest.LogCaptureFixture, case: str) -> None:
    """The kind on the party's summary; the precise text there, or else
    only in the redaction log (``None``: either, not pinned)."""
    kind, detail, shown = CONTROLS[case]
    told = body["pipeline_error_summary"]
    assert kind in told, told
    logged = _logged(caplog)
    assert detail in told + "\n".join(logged), (told, logged)
    if shown is True:
        assert detail in told
    if shown is False:
        assert detail not in told and any(detail in m for m in logged)


@pytest.mark.parametrize("case", sorted(CONTROLS))
def test_a_join_without_an_established_creation_refuses_before_any_die(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    case: str,
) -> None:
    """Negative controls on the same delivered join (Giant Insect, a Druid
    7's): the sustaining effect gone, an origin naming the spell's
    ``descriptor``, no recorded creator, the insect recorded as another
    spell's creature, or no origin at all (absence: its stat block prints no
    Initiative). Each Turn fails closed with its own precise refusal: no
    die, the order unchanged."""
    spell = "spells.giant_insect"
    template, hp = SUSTAINED[spell]
    story, hero = _story(client, spell)
    foe = _stored(client, story, "Grik", GOBLIN, 10)
    _d20(monkeypatch, 15, 5)
    standing = _started(client, gm, story, hero, foe)
    if case != "concentration_ended":
        _concentrating(client, hero, spell)
    origin = {
        "concentration_ended": _origin(spell, hero, effect="made-1"),
        "another_component": _origin(spell, hero, component="descriptor"),
        "no_creator": _origin(spell, None, effect="made-1"),
        "another_spell": _origin("spells.animate_objects", hero),
        "no_origin": None,
    }[case]
    made = _stored(client, story, "Made", template, hp, origin)
    rolled = _d20(monkeypatch)
    gm.append([_join([made], [_ref(made), *_refs(client, story, hero)])])
    caplog.set_level("WARNING", logger="afterworlds.pipeline.rpg.disclosure")
    body = _turn(client, story, "It comes to the fight.")
    assert body["disposition"] == "pipeline_error", body
    _refusal(body, caplog, case)
    assert rolled == []
    assert _order(client, story) == standing


# ---------------------------------------------------------------------------
# Find Steed: Instantaneous, so a steed already in play needs no effect
# ---------------------------------------------------------------------------


def test_a_steed_in_play_shares_its_paladins_count_across_a_reload(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A Paladin 5's Otherworldly Steed (Fey, 25 HP) is in play before the
    fight. Unridden, it shares the Paladin's count with no die, the tie order
    putting it first (Owner Decision 2026-12-05 D2 a; ``spells.md``:2315).
    After a reload its turn begins only with riding stated again."""
    story, hero = _story(client, "spells.find_steed")
    steed = _stored(
        client,
        story,
        "Steed",
        STEED,
        25,
        _origin("spells.find_steed", hero),
        creature_type=CreatureType.FEY,  # the caster's choice (:2313)
    )
    foe = _stored(client, story, "Grik", GOBLIN, 10)
    rolled = _d20(monkeypatch, 15, 5)
    refs = [_ref(steed), _ref(hero, "character"), _ref(foe)]
    start = _entry("start_encounter", refs, refs)
    start["encounter"]["riding"] = [{"steed": _ref(steed), "ridden": False}]
    gm.append([start])
    body = _turn(client, story, "Battle is joined.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", "1d20"]  # the Paladin's and the goblin's
    expected = [(steed, 17), (hero, 17), (foe, 7)]
    assert _order(client, story) == expected
    assert _replays(client, story)

    with _reloaded(tmp_path) as again:
        assert _order(again, story) == expected
        before = _coordination(again, story)
        gm.append([_edge_roll("begin_turn", steed)])  # riding unstated
        body = _turn(again, story, "The steed waits.")
        assert body["disposition"] == "pipeline_error", body
        assert "is not stated" in body["pipeline_error_summary"]
        assert _coordination(again, story) == before
        assert _turns(again, gm, story, steed=steed) == [s for s, _ in expected]


def test_a_ridden_steed_refuses_before_any_die(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ridden, it is a controlled mount, which is not executed: no die, no
    encounter (``playing-the-game.md``:1112)."""
    story, hero = _story(client, "spells.find_steed")
    steed = _stored(
        client,
        story,
        "Steed",
        STEED,
        25,
        _origin("spells.find_steed", hero),
        creature_type=CreatureType.FEY,
    )
    rolled = _d20(monkeypatch)
    refs = [_ref(hero, "character"), _ref(steed)]
    start = _entry("start_encounter", refs, refs)
    start["encounter"]["riding"] = [{"steed": _ref(steed), "ridden": True}]
    gm.append([start])
    body = _turn(client, story, "I spur my steed into the fray.")
    assert body["disposition"] == "pipeline_error", body
    assert "controlled mount" in body["pipeline_error_summary"]
    assert rolled == []
    assert _coordination(client, story).encounter is None


# ---------------------------------------------------------------------------
# Printed profiles an item makes
# ---------------------------------------------------------------------------


def test_the_avatar_of_death_rolls_its_printed_initiative_across_a_reload(
    client: TestClient, gm: GM, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The Skull card's Avatar of Death (``magic-items.md``:2937) states no
    turn placement, so it rolls its own printed +3 like any combatant. Its
    Hit Points are half its summoner's maximum (47 // 2). Its origin is
    recorded and changes nothing; it keeps its place after a reload."""
    story, hero = _story(client, "spells.summon_dragon")  # a Wizard 9, 47 HP
    avatar = _stored(
        client,
        story,
        "Avatar",
        AVATAR,
        23,
        _origin("magic_items.mysterious_deck", hero, component="mysterious_deck"),
    )
    rolled = _d20(monkeypatch, 10, 10)
    refs = [_ref(hero, "character"), _ref(avatar)]
    gm.append([_entry("start_encounter", refs, refs)])
    body = _turn(client, story, "Death comes for me.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20", "1d20"]
    expected = [(avatar, 13), (hero, 12)]
    assert _order(client, story) == expected
    started = _provenance(client, story, "start_encounter")
    assert [r["modifier"] for r in started["rolls"]] == [2, 3]
    with _reloaded(tmp_path) as again:
        assert _order(again, story) == expected
        assert _turns(again, gm, story) == [s for s, _ in expected]


#: The fly's riding fact at either door: unstated, or ridden (a controlled
#: mount, not typed); each refusal's kind and precise text
#: (``created_turns``).
FLY_REFUSALS = (
    (None, "[invalid_selection]", "is not stated"),
    (True, "[unsupported_capability]", "is not typed"),
)


def _fly(client: TestClient, story: str, hero: str) -> str:
    return _stored(
        client,
        story,
        "Fly",
        FLY,
        19,
        _origin(
            "magic_items.figurine_of_wondrous_power",
            hero,
            component="figurine_of_wondrous_power",
        ),
    )


def _ridden(entry: dict[str, Any], fly: str, ridden: bool | None) -> dict[str, Any]:
    if ridden is not None:
        entry["encounter"]["riding"] = [{"steed": _ref(fly), "ridden": ridden}]
    return entry


def _refused(
    body: dict[str, Any], caplog: pytest.LogCaptureFixture, kind: str, detail: str
) -> None:
    """The kind on the party's summary; the precise text there or in the
    redaction log."""
    told = body["pipeline_error_summary"]
    assert body["disposition"] == "pipeline_error", body
    assert kind in told, told
    logged = _logged(caplog)
    assert detail in told + "\n".join(logged), (told, logged)


def test_a_figurines_giant_fly_follows_its_creator_only_stated_unridden(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    """The Ebony Fly's Giant Fly in play, its figurine origin recorded. The
    item: it "takes its turn immediately after you on your Initiative count"
    (``magic-items.md``:2094), typed on C27. It "can be ridden as a mount"
    (:2100), and nothing typed says how a ridden one acts. Riding unstated
    or ridden: refused before any die. Stated unridden: no die for the fly,
    the creator's count, immediately after it though the tie order puts it
    first; its own turn after a reload needs riding restated."""
    caplog.set_level("WARNING", logger="afterworlds.pipeline.rpg.disclosure")
    story, hero = _story(client, "spells.summon_dragon")
    fly = _fly(client, story, hero)
    refs = [_ref(fly), _ref(hero, "character")]
    for ridden, kind, detail in FLY_REFUSALS:
        rolled = _d20(monkeypatch)
        gm.append([_ridden(_entry("start_encounter", refs, refs), fly, ridden)])
        body = _turn(client, story, "The fly buzzes beside me.")
        _refused(body, caplog, kind, detail)
        assert rolled == []
        assert _coordination(client, story).encounter is None

    rolled = _d20(monkeypatch, 10)
    gm.append([_ridden(_entry("start_encounter", refs, refs), fly, False)])
    body = _turn(client, story, "The fly buzzes beside me.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == ["1d20"]  # the Wizard's alone
    expected = [(hero, 12), (fly, 12)]
    assert _order(client, story) == expected
    assert _replays(client, story)
    with _reloaded(tmp_path) as again:
        assert _order(again, story) == expected
        assert _turns(again, gm, story, steed=fly) == [s for s, _ in expected]


def test_a_figurines_giant_fly_joins_behind_its_creator_only_stated_unridden(
    client: TestClient,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    """The same at the join door: the creator fights a goblin; between rounds
    the fly stands in the fight (the stored state stands in for the
    figurine's activation, which is not executed). Unstated or ridden: no
    die, the order unchanged. Stated unridden: it joins on its creator's
    count with no die, immediately after it though the tie order puts it
    first, and keeps it across a reload."""
    caplog.set_level("WARNING", logger="afterworlds.pipeline.rpg.disclosure")
    story, hero = _story(client, "spells.summon_dragon")
    foe = _stored(client, story, "Grik", GOBLIN, 10)
    _d20(monkeypatch, 15, 5)
    standing = _started(client, gm, story, hero, foe)
    assert standing == [(hero, 17), (foe, 7)]
    fly = _fly(client, story, hero)
    tie = [_ref(fly), *_refs(client, story, hero)]
    for ridden, kind, detail in FLY_REFUSALS:
        rolled = _d20(monkeypatch)
        gm.append([_ridden(_join([fly], tie), fly, ridden)])
        body = _turn(client, story, "The fly buzzes in.")
        _refused(body, caplog, kind, detail)
        assert rolled == []
        assert _order(client, story) == standing

    rolled = _d20(monkeypatch)
    gm.append([_ridden(_join([fly], tie), fly, False)])
    body = _turn(client, story, "The fly buzzes in.")
    assert body["disposition"] == "delivered", body["pipeline_error_summary"]
    assert rolled == []
    expected = [(hero, 17), (fly, 17), (foe, 7)]
    assert _order(client, story) == expected
    assert _replays(client, story)
    joined = _provenance(client, story, "join_encounter")
    assert [p["member"]["subject_id"] for p in joined["placed"]] == [fly]
    with _reloaded(tmp_path) as again:
        assert _order(again, story) == expected
        assert _turns(again, gm, story, steed=fly) == [s for s, _ in expected]


# ---------------------------------------------------------------------------
# Heroic Inspiration's give-away: a second player character
# ---------------------------------------------------------------------------


def test_no_story_route_makes_a_second_player_character(client: TestClient) -> None:
    """The one production writer of a character identity row is
    ``ensure_mode_session_state``, which makes one per story and returns once
    the story's (unique) session state exists. Control: the subject loader
    would read a second sheet of the story if one existed, so the guarantee
    is the creation route, not the reader."""
    src = Path(__file__).resolve().parents[3] / "src" / "afterworlds"
    # Every call, by name, of the CRUD writer or the row's ORM constructor.
    # Limit: a call through an alias or a raw SQL insert is not seen.
    callers = set()
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            name = isinstance(node, ast.Call) and getattr(
                node.func, "id", getattr(node.func, "attr", None)
            )
            if name in ("create_rpg_base_sheet", "RpgCharacterSheetBaseORM"):
                callers.add((name, path.relative_to(src).as_posix()))
    assert callers == {
        ("create_rpg_base_sheet", "api/story_bootstrap.py"),
        ("RpgCharacterSheetBaseORM", "persistence/crud/character_sheet.py"),
        # A classed companion's own sheet, registered ``bound`` in the same
        # Turn (OD-M2-1): a GameMaster-run NPC, never a player character
        # (``test_companion_bind``). Any other new writer still fails here.
        ("create_rpg_base_sheet", "services/companions.py"),
    }
    sql = [
        p.relative_to(src).as_posix()
        for p in src.rglob("*.py")
        if "INSERT INTO rpg_character_sheet_bases" in p.read_text(encoding="utf-8")
    ]
    assert sql == [] or all(s.startswith("migrations/") for s in sql), sql

    story, hero = _story(client, "spells.summon_dragon")
    count = "SELECT count(*) AS n FROM rpg_character_sheet_bases WHERE story_id = :s"
    assert _rows(client, count, s=story)[0].n == 1
    with client.app.state.session_factory() as s:
        ensure_mode_session_state(s, UUID(story), StoryMode.RPG, character_name="X")
        s.commit()
    assert _rows(client, count, s=story)[0].n == 1

    # Control: a second sheet seeded below every route is readable.
    with client.app.state.session_factory() as s:
        other = create_rpg_base_sheet(
            s,
            RpgCharacterSheetBase(
                story_id=UUID(story),
                character_name="Second",
                created_at=datetime.fromisoformat(NOW),
                updated_at=datetime.fromisoformat(NOW),
            ),
        )
        service.create_character(
            s,
            other.sheet_id,
            PACKAGE,
            creator(real_index(), "spells.summon_dragon"),
            now=NOW,
        )
        s.commit()
    loaded = _make_rpg_subject_loader(client.app.state.session_factory)(
        UUID(story), SubjectRef(kind="character", subject_id=other.sheet_id)
    )
    assert str(loaded.subject_id) == str(other.sheet_id) != hero
