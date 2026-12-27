"""CRD Issue 15d (#231): a creature's rest gives back its limited entries,
through the product on the selected release.

Harness as ``test_creature_uses_on_published_release``: the real
``create_app`` on a private copy of the published-release store, the
character created through setup, the Vrock minted by the GameMaster's own
``start_encounter``. Nothing seeds a creature's state and no rule is
patched; only the backend dice are scripted.

The Vrock's Stunning Screech (1/Day) is spent in a fight. Ending the fight
and starting another gives nothing back. A Short Rest the GameMaster names
for the Vrock does not return it; a Long Rest does (``monsters.md``:429), and
restores its Hit Points. Each rest is a code-named episode on the Vrock's
own state; the character's state is untouched by it.

A hidden rest reaches no public view, Turn response or pass but the
GameMaster's; a shown one reaches the Writer as the code's step label only.
Combat entry stops only the rests of those who roll Initiative.
"""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa

from afterworlds.pipeline.rpg import disclosure
from afterworlds.services.dnd5e_state import store
from tests.api._spine import Spine
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _edge_roll,
    g1_store,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    _entry,
    _new,
    _ref,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_creature_uses_on_published_release import (
    SCREECH,
    VROCK,
    _dice,
    _effect,
    _encounter,
    _fight,
    _replays,
    _spent,
    _turn_of,
)
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _audits,
    _delivered,
    _end_encounter,
    _play,
    _public,
    _rest,
    _set_up,
    _state,
)

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

HOUR = 3600


def _creature(s: Spine, creature: str) -> Any:
    with s.session_factory() as session:
        stored = store.get_creature(session, UUID(creature))
    assert stored is not None
    return stored


def _vrock_rests(s: Spine, story: str, vrock: str, kind: str, n: int) -> None:
    """The GameMaster's rest *n* for the Vrock, started and finished."""
    who = {"subject": _ref(vrock)}
    _delivered(s, story, _rest("start", rest=kind, **who))
    segment = {"instance_id": f"rest-{n}.1"}
    if kind == "short":
        finish = _rest(
            "finish",
            attestation=segment | {"elapsed_seconds": HOUR},
            hit_point_dice="decline",
            rest_activity={"beyond_light_activity": False},
            **who,
        )
    else:
        finish = _rest(
            "finish",
            attestation=segment | {"elapsed_seconds": 8 * HOUR},
            rest_activity={
                "sleep_seconds": 6 * HOUR,
                "light_activity_seconds": 2 * HOUR,
            },
            **who,
        )
    _delivered(s, story, finish)


def test_a_vrocks_long_rest_gives_back_its_daily_screech(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    counter = f"{VROCK}/{SCREECH}"
    # Each fight: Initiative the Barbarian's 1, the Vrock's 20; the Barbarian's
    # Constitution save against the Screech 20.
    _dice(monkeypatch, (1, 20, 20, 1, 20, 20))
    vrock = _fight(s, story, sheet, VROCK, "Skreel")
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
        _edge_roll("end_turn", vrock),
    )
    assert _spent(s, vrock, counter) == (1, 1)
    _delivered(s, story, *_turn_of(sheet, "character"))
    _end_encounter(s, story, sheet)
    # Ending a fight gives nothing back (re-entry unrested: the uses module).
    assert _spent(s, vrock, counter) == (1, 1)

    character = _state(s, sheet).state
    # A Short Rest named for the Vrock returns no X/Day use.
    _vrock_rests(s, story, vrock, "short", 1)
    assert _spent(s, vrock, counter) == (1, 1)
    # A Long Rest does, on the Vrock's own episode; the character is untouched.
    _vrock_rests(s, story, vrock, "long", 2)
    assert _spent(s, vrock, counter) == (0, 1)
    anchors = _creature(s, vrock).state.rest_anchors
    assert anchors is not None and anchors.episode is None
    assert (anchors.last_short_rest_marker, anchors.last_long_rest_marker) == (
        "rest-1",
        "rest-2",
    )
    assert _state(s, sheet).state == character
    [*_, finished] = _audits(s, story, "rest")
    assert finished["subject"]["subject_id"] == vrock
    assert finished["uses"] == [
        {"counter": counter, "expended_before": 1, "expended_after": 0}
    ]

    # The next fight: the Screech is usable again, and spent again.
    refs = [_ref(sheet, "character"), _ref(vrock)]
    _delivered(s, story, _entry("start_encounter", refs, refs))
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
    )
    assert _spent(s, vrock, counter) == (1, 1)
    assert _replays(s, story)


# ---------------------------------------------------------------------------
# What a creature's rest shows, and to whom
# ---------------------------------------------------------------------------


def _beyond_the_gamemaster(s: Spine, since: int) -> str:
    """Everything every pass but the GameMaster's was sent after provider
    call number *since*, as one lowercase text."""
    return "\n".join(
        text
        for call in s.provider.calls[since:]
        if call.pass_name != "rpg_adjudication"
        for text in call.texts
    ).lower()


#: What the audit alone may hold of a creature's rest.
_REST_INTERNALS = (
    "rest-1",
    "rest-2",
    "rest_anchors",
    "rest_instance",
    "usage_counter",
    "expended",
    "authorities",
    "physical_exertion",
    "screech",
)


def _leaks(
    s: Spine,
    story: str,
    bodies: list[Any],
    since: int,
    secrets: tuple[str, ...],
    baseline: str,
) -> list[str]:
    """*secrets* found in the Sojourner's public views and the Turn
    responses *bodies*, or in what passes other than the GameMaster's were
    sent since call *since* and not already in *baseline* (a Turn with no
    rest: their standing prompt text)."""
    public, beyond = _public(s, story, *bodies), _beyond_the_gamemaster(s, since)
    return [x for x in secrets if x in public or (x in beyond and x not in baseline)]


def _quiet_turn(s: Spine, story: str, sheet: str) -> str:
    """A Turn with no rest, ending the fight: what the passes beyond the
    GameMaster are always sent."""
    since = len(s.provider.calls)
    _end_encounter(s, story, sheet)
    return _beyond_the_gamemaster(s, since)


def test_a_hidden_creature_rest_reaches_no_one_but_the_gamemaster(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Vrock, its Screech spent, takes a hidden Long Rest: interrupted by
    its exertion after an hour (a Short Rest's benefits), resumed and
    finished (its Screech back). No public view, Turn response, Writer or
    other pass learns of it: not the Vrock, its name, the rest, its
    interruption, Hit Points or uses. The character's state is untouched;
    each step is audited hidden."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    counter = f"{VROCK}/{SCREECH}"
    _dice(monkeypatch, (1, 20, 20))
    vrock = _fight(s, story, sheet, VROCK, "Skreel")
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
        _edge_roll("end_turn", vrock),
    )
    # A delivered Turn begins at most one actor turn: the character's is next.
    _delivered(s, story, *_turn_of(sheet, "character"))
    baseline = _quiet_turn(s, story, sheet)
    character = _state(s, sheet).state
    since = len(s.provider.calls)
    who = {"subject": _ref(vrock), "visibility": "hidden"}
    steps = (
        _rest("start", rest="long", **who),
        _rest(
            "interrupt",
            attestation={"instance_id": "rest-1.1", "elapsed_seconds": HOUR},
            rest_interruption="physical_exertion",
            rest_activity={"exertion_seconds": HOUR},
            hit_point_dice="decline",
            **who,
        ),
        _rest("resume", attestation={"instance_id": "rest-1.1"}, **who),
        _rest(
            "finish",
            attestation={"instance_id": "rest-1.2", "elapsed_seconds": 8 * HOUR},
            rest_activity={
                "sleep_seconds": 6 * HOUR,
                "light_activity_seconds": 2 * HOUR,
            },
            **who,
        ),
    )
    bodies = [_delivered(s, story, step) for step in steps]
    assert _spent(s, vrock, counter) == (0, 1)
    assert _creature(s, vrock).state.rest_anchors.last_long_rest_marker == "rest-1"
    assert _state(s, sheet).state == character
    secrets = (
        vrock,
        "skreel",
        "short rest",
        "long rest",
        "interrupt",
        *_REST_INTERNALS,
    )
    assert _leaks(s, story, bodies, since, secrets, baseline) == []
    writer = "\n".join(t for c in s.provider.calls_for("writer")[-4:] for t in c.texts)
    assert writer.count("The scene continues.") >= 4
    hidden = [
        (r["step"], r["subject"]["subject_id"]) for r in _audits(s, story, "rest")
    ]
    assert hidden == [
        (step, vrock) for step in ("start", "interrupt", "resume", "finish")
    ]
    with s.session_factory() as session:
        visibilities = (
            session.execute(
                sa.text(
                    "SELECT visibility FROM rpg_roll_audit WHERE story_id = :s"
                    ' AND modifiers_json LIKE \'%"operation": "rest"%\''
                ),
                {"s": story},
            )
            .scalars()
            .all()
        )
    assert visibilities == ["hidden"] * 4


def test_a_shown_creature_rest_gives_the_writer_its_label_alone(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shown, each step of the Vrock's Short Rest reaches the Writer as the
    code's label of the step, and no public view or other pass gets the
    audit's internals: the segment, uses, authorities or the creature."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    _dice(monkeypatch, (1, 20))
    vrock = _fight(s, story, sheet, VROCK, "Skreel")
    # A delivered Turn begins at most one actor turn.
    _delivered(s, story, *_turn_of(vrock))
    _delivered(s, story, *_turn_of(sheet, "character"))
    baseline = _quiet_turn(s, story, sheet)
    since = len(s.provider.calls)
    who = {"subject": _ref(vrock)}
    bodies = [
        _delivered(s, story, _rest("start", rest="short", **who)),
        _delivered(
            s,
            story,
            _rest(
                "finish",
                attestation={"instance_id": "rest-1.1", "elapsed_seconds": HOUR},
                hit_point_dice="decline",
                rest_activity={"beyond_light_activity": False},
                **who,
            ),
        ),
    ]
    writer = _beyond_the_gamemaster(s, since)
    assert "a creature's short rest begins" in writer  # the code's label
    secrets = (vrock, "skreel", *_REST_INTERNALS)
    assert _leaks(s, story, bodies, since, secrets, baseline) == []


#: A creature no story holds: a hidden rest naming it is refused.
SENTINEL = "5e471e1d-0000-4000-8000-00000000a6c7"
SUMMARY = "pipeline_error_summary"


def test_a_refused_hidden_creature_rest_names_nothing_at_the_api(
    rpg_spine: Spine, caplog: pytest.LogCaptureFixture
) -> None:
    """#231 AC6, through the turn route: a hidden rest for a creature no
    story holds is refused, alone or beside the character's own shown rest
    in either order. The Turn response, the public views and the Turn
    history say neither the creature nor that a rest was asked: only the
    refusal's kind, the shown control's. Nothing is written. Shown, the
    same refusal keeps its kind and names no uuid (#231 M1, AC6)."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    stranger = {"subject": _ref(SENTINEL)}
    hidden = _rest("start", rest="long", visibility="hidden", **stranger)
    mine = _rest("start", rest="short")
    character = _state(s, sheet).state

    def refused(*rolls: dict[str, Any]) -> dict[str, Any]:
        body = _play(s, story, *rolls)
        assert body["disposition"] == "pipeline_error", body
        return body

    bodies = [refused(hidden), refused(mine, hidden), refused(hidden, mine)]
    # Every public route and the hidden Turns' own responses, the Turn
    # history included, before any shown Turn names the sentinel.
    assert SENTINEL not in _public(s, story, *bodies)
    assert _audits(s, story, "rest") == []
    assert _state(s, sheet).state == character

    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
        shown = str(refused(_rest("start", rest="long", **stranger))[SUMMARY])
    # #231 M1 (AC6): shown too, a creature the party's view doesn't hold is
    # never named by uuid. The precise refusal names it in the log: the
    # sentinel is reachable, so the proof is not vacuous.
    assert SENTINEL not in shown and "can't be resolved here yet" in shown
    assert SENTINEL in caplog.text
    kind = shown.split("]", 1)[0] + "]"
    assert kind.startswith("adjudication pass failed: [")
    for body in bodies:
        told = str(body[SUMMARY])
        assert told.startswith(kind), told  # the client's error kind is kept
        for secret in ("rest", "creature", "hidden", "long"):
            assert secret not in told.lower(), (secret, told)


def test_rests_stay_each_subjects_own_through_combat_entry(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The character and the Vrock Skreel each rest. A fight between the
    character and a newly minted Vrock, Gnash, stops the character's rest
    (it rolls Initiative), not Skreel's, and Gnash records no rest; Skreel
    joining stops its own rest alone."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    _dice(monkeypatch, ())
    skreel = _fight(s, story, sheet, VROCK, "Skreel")
    _end_encounter(s, story, sheet)
    _delivered(s, story, _rest("start", rest="short"))
    _delivered(s, story, _rest("start", rest="long", subject=_ref(skreel)))

    def episode(subject: Any) -> Any:
        anchors = subject.state.rest_anchors
        return None if anchors is None else anchors.episode

    mine = episode(_state(s, sheet))
    assert (mine.segment, episode(_creature(s, skreel)).segment) == (
        "rest-1.1",
        "rest-1.1",
    )
    gnash = _new("Gnash", template=VROCK)
    refs = [_ref(sheet, "character"), gnash["subject"]]
    _delivered(s, story, _entry("start_encounter", refs, refs, (gnash,)))
    order = [str(e.subject.subject_id) for e in _encounter(s, story).order]
    [gnash_id] = [x for x in order if x not in (sheet, skreel)]
    assert episode(_state(s, sheet)).stopped_by == "rolling_initiative"
    assert episode(_creature(s, skreel)).stopped_by is None
    assert _creature(s, gnash_id).state.rest_anchors is None

    mine = episode(_state(s, sheet))
    everyone = [_ref(x, "character" if x == sheet else "creature") for x in order] + [
        _ref(skreel)
    ]
    _delivered(s, story, _entry("join_encounter", [_ref(skreel)], everyone))
    assert episode(_creature(s, skreel)).stopped_by == "rolling_initiative"
    assert episode(_state(s, sheet)) == mine
    assert _creature(s, gnash_id).state.rest_anchors is None
    assert _replays(s, story)
