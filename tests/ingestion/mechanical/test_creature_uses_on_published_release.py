"""CRD Issue 15d (#231): a creature's limited entries (Recharge X–6, X/Day)
and Danger Sense on a monster's Dexterity save, through the product on the
selected release.

Harness as ``test_relentless_persistent_rage_on_published_release``: the
real ``create_app`` on a private copy of the published-release store
(``rpg_spine``), each character created through setup, every creature minted
by the GameMaster's own ``start_encounter`` or ``join_encounter``. Nothing
seeds a creature's state, and no feature, contributor set, certificate or
rule is patched; only the backend dice are scripted (``_dice``). One state is
set outside play, disclosed where used: a condition a prior scene left on
the character (``_save``).

Witnesses (all on the creature roster and the Initiative roster):

* Recharge 5–6: the Hell Hound's Fire Breath (DC 12 Dexterity, 5d6 Fire,
  half on a success), spent on use, recharged by its own start-of-turn d6;
* 1/Day: the Vrock's Stunning Screech (DC 15 Constitution), spent once and
  still spent in a later fight with no rest between (the Long Rest that
  returns it: ``test_creature_rest_on_published_release``);
* Danger Sense (Barbarian 2): Advantage on Dexterity saves unless
  Incapacitated (``classes.md``:270), against the Fire Breath; negatives at
  Barbarian 1, Incapacitated, and a Strength save (the Centaur Trooper's
  Trampling Charge). A Blinded Barbarian keeps it (SRD 5.2.1 dropped the
  earlier exception).

Each character is a Barbarian (the Relentless proof's setup); the limited
entries are proved against a Barbarian 1, which has no Danger Sense.
"""

from __future__ import annotations

import json
import logging
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import ConditionVisibility
from afterworlds.pipeline.rpg import disclosure
from afterworlds.services.dnd5e_state import coordination, store
from tests.api._spine import Spine
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _edge_roll,
    g1_store,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import (
    GOBLIN,
    _entry,
    _new,
    _ref,
)
from tests.ingestion.mechanical.test_crd21_rpg_spine import rpg_spine
from tests.ingestion.mechanical.test_relentless_persistent_rage_on_published_release import (  # noqa: E501
    _audits,
    _delivered,
    _end_encounter,
    _play,
    _public,
    _save,
    _set_up,
    _state,
)

__all__ = ["g1_store", "rpg_spine"]  # fixtures used by pytest

HOUND = "monsters.hell_hound.hell_hound"
BREATH = "Fire Breath"
VROCK = "monsters.vrock.vrock"
SCREECH = "Stunning Screech"
CENTAUR = "monsters.centaur.centaur_trooper"
CHARGE = "Trampling Charge"
DANGER_SENSE = "classes.barbarian.danger_sense"
#: The Turn's own refusal of a spent limited entry, before any die
#: (``RpgAdjudicationPassService._limited_uses``), as the party reads it: a
#: creature's remaining uses are withheld (#231 M1, AC6; the precise
#: "{entry} is used 1 times this turn; 0 use(s) left" is logged).
_NONE_LEFT = "[invalid_selection] this action can't be resolved here yet"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _dice(
    monkeypatch: pytest.MonkeyPatch, d20s: tuple[int, ...], d6s: tuple[int, ...] = ()
) -> list[str]:
    """Backend dice: each d20 the next of *d20s* (then 10), each single d6
    (a Recharge roll) the next of *d6s* (then 1, never recharging), any other
    die 2. Records each expression thrown."""
    twenties, sixes = list(d20s), list(d6s)

    def show(expression: str) -> tuple[int, ...]:
        count, _, rest = expression.partition("d")
        if rest.startswith("20"):
            return tuple(twenties.pop(0) if twenties else 10 for _ in range(int(count)))
        if expression == "1d6":
            return (sixes.pop(0) if sixes else 1,)
        return (2,) * int(count)

    return scripted_dice(monkeypatch, show)


def _encounter(s: Spine, story: str) -> Any:
    with s.session_factory() as session:
        found = coordination.read(session, UUID(story)).document.encounter
    assert found is not None
    return found


def _creature_id(s: Spine, story: str, sheet: str) -> str:
    """The one creature in the encounter."""
    [other] = [
        str(e.subject.subject_id)
        for e in _encounter(s, story).order
        if str(e.subject.subject_id) != sheet
    ]
    return other


def _counters(s: Spine, creature: str) -> Any:
    with s.session_factory() as session:
        stored = store.get_creature(session, UUID(creature))
    assert stored is not None
    return stored.state.usage_counters


def _spent(s: Spine, creature: str, counter: str) -> tuple[int, int] | None:
    """(expended, maximum) of *counter*, or None if none is recorded."""
    found = [c for c in _counters(s, creature) or () if c.counter_id == counter]
    return (found[0].expended, found[0].maximum) if found else None


def _revision(s: Spine, creature: str) -> int:
    with s.session_factory() as session:
        stored = store.get_creature(session, UUID(creature))
    assert stored is not None
    return int(stored.revision)


def _failed(s: Spine, story: str, *rolls: dict[str, Any]) -> str:
    body = _play(s, story, *rolls)
    assert body["disposition"] == "pipeline_error", body
    return str(body["pipeline_error_summary"])


def _effect(
    source: str, entry: str, sheet: str, visibility: str = "shown"
) -> dict[str, Any]:
    return {
        "check_label": entry,
        "subsystem_tag": "creature_effect",
        "visibility": visibility,
        "operation": "creature_save_effect",
        "creature_save_effect": {
            "source": _ref(source),
            "entry": entry,
            "targets": [_ref(sheet, "character")],
        },
    }


def _turn_of(subject: str, kind: str = "creature") -> tuple[dict[str, Any], ...]:
    return (
        _edge_roll("begin_turn", subject, kind),
        _edge_roll("end_turn", subject, kind),
    )


def _replays(s: Spine, story: str) -> bool:
    """The stored coordination is what its event log rebuilds."""
    with s.session_factory() as session:
        return (
            coordination.replay(coordination.logged(session, UUID(story)))
            == coordination.read(session, UUID(story)).document
        )


def _fight(
    s: Spine,
    story: str,
    sheet: str,
    template: str,
    name: str,
    visibility: str = "shown",
) -> str:
    """An encounter with one newly minted *template*, through the GameMaster's
    ``start_encounter``; the creature's id. The dice are the caller's."""
    newcomer = _new(name, template=template)
    refs = [_ref(sheet, "character"), newcomer["subject"]]
    _delivered(
        s, story, _entry("start_encounter", refs, refs, (newcomer,), (), visibility)
    )
    return _creature_id(s, story, sheet)


# ---------------------------------------------------------------------------
# Recharge
# ---------------------------------------------------------------------------


def test_a_recharge_entry_is_spent_refused_until_its_d6_and_recharged(
    rpg_spine: Spine,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A Hell Hound minted by ``start_encounter`` records no use spent. Its
    Fire Breath spends the entry; a second breath before it recharges is
    refused before any die, writing nothing. At the start of its next turn
    a d6 of 4 leaves it spent; at the start of the turn after, a 5 recharges
    it and it breathes again, this time hidden: nothing of the hidden breath
    reaches the Sojourner. The encounter's log rebuilds its stored state."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    counter = f"{HOUND}/{BREATH}"
    # Initiative: the Barbarian's 1, the hound's 20 (it acts first); then the
    # Barbarian's Dexterity saves, 18 each (half damage, 5).
    rolled = _dice(monkeypatch, (1, 20, 18, 18), (4, 5))
    hound = _fight(s, story, sheet, HOUND, "Cinder")
    assert _counters(s, hound) == ()  # minted from its stat block: none spent
    assert str(_encounter(s, story).order[0].subject.subject_id) == hound

    _delivered(
        s,
        story,
        _edge_roll("begin_turn", hound),
        _effect(hound, BREATH, sheet),
        _edge_roll("end_turn", hound),
    )
    assert _spent(s, hound, counter) == (1, 1)
    hp = _state(s, sheet).state.hit_points
    assert hp.current == hp.maximum - 5
    _delivered(s, story, *_turn_of(sheet, "character"))

    # Round 2: the d6 shows 4 (Recharge 5–6): still spent, and a breath is
    # refused before any die (the Turn's limited-use check), writing nothing.
    before = len(rolled)
    _delivered(s, story, _edge_roll("begin_turn", hound))
    assert rolled[before:] == ["1d6"], rolled
    assert _spent(s, hound, counter) == (1, 1)
    revision, thrown = _revision(s, hound), len(rolled)
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
        summary = _failed(s, story, _effect(hound, BREATH, sheet))
    assert _NONE_LEFT in summary and "use(s) left" not in summary, summary
    assert f"{BREATH} is used 1 times this turn; 0 use(s) left" in caplog.text
    assert (_revision(s, hound), len(rolled)) == (revision, thrown)
    assert _spent(s, hound, counter) == (1, 1)
    _delivered(s, story, _edge_roll("end_turn", hound))
    _delivered(s, story, *_turn_of(sheet, "character"))

    # Round 3: a 5 recharges it, and the hidden breath spends it again.
    _delivered(s, story, _edge_roll("begin_turn", hound))
    assert _spent(s, hound, counter) == (0, 1)
    baseline = _public(s, story)
    hidden = _play(
        s,
        story,
        _effect(hound, BREATH, sheet, "hidden"),
        _edge_roll("end_turn", hound),
    )
    assert hidden["disposition"] == "delivered", hidden
    assert _spent(s, hound, counter) == (1, 1)
    assert _state(s, sheet).state.hit_points.current == hp.maximum - 10
    audits = _audits(s, story, "creature_save_effect")
    assert len(audits) == 2  # the refused attempts recorded no effect
    body = json.dumps({k: v for k, v in hidden.items() if k != "visible_state"}).lower()
    shown = _public(s, story)
    for secret in ("fire breath", "hell hound", "hell_hound", "creature_save_effect"):
        assert secret not in body, secret
        assert shown.count(secret) <= baseline.count(secret), secret
    assert _replays(s, story)


def test_a_creature_joining_a_fight_can_use_its_limited_entry(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Hell Hound that joins a fight under way (at the top of round 2) is
    minted with no use spent and breathes on its first turn, spending it;
    the join is in the encounter's log."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    # Initiative: the Barbarian's 10, the goblin's 1; the hound joins on a 20
    # (ahead of both); then the Barbarian's Dexterity save, 18.
    _dice(monkeypatch, (10, 1, 20, 18))
    goblin = _fight(s, story, sheet, GOBLIN, "Grik")
    _delivered(s, story, *_turn_of(sheet, "character"))
    _delivered(s, story, *_turn_of(goblin))
    arriving = _new("Cinder", template=HOUND)
    everyone = [
        _ref(sheet, "character"),
        _ref(goblin),
        arriving["subject"],
    ]
    _delivered(
        s,
        story,
        _entry("join_encounter", [arriving["subject"]], everyone, (arriving,)),
    )
    [hound] = [
        str(e.subject.subject_id)
        for e in _encounter(s, story).order
        if str(e.subject.subject_id) not in (sheet, goblin)
    ]
    assert _counters(s, hound) == ()
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", hound),
        _effect(hound, BREATH, sheet),
        _edge_roll("end_turn", hound),
    )
    assert _spent(s, hound, f"{HOUND}/{BREATH}") == (1, 1)
    assert [a["operation"] for a in _audits(s, story, "join_encounter")] == [
        "join_encounter"
    ]
    assert _replays(s, story)


# ---------------------------------------------------------------------------
# X/Day
# ---------------------------------------------------------------------------


def test_a_daily_entry_stays_spent_into_a_later_fight(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Vrock's Stunning Screech (1/Day) is spent on use. Used again in
    the same fight, or once the Vrock re-enters a later fight with no rest
    between, it is refused before any die, writing nothing."""
    s = rpg_spine
    story, sheet = _set_up(s, 1)
    counter = f"{VROCK}/{SCREECH}"
    spent = _NONE_LEFT
    # Initiative: the Barbarian's 1, the vrock's 20; the Constitution save 20.
    _dice(monkeypatch, (1, 20, 20, 1, 20))
    vrock = _fight(s, story, sheet, VROCK, "Skreel")
    assert _counters(s, vrock) == ()
    _delivered(
        s,
        story,
        _edge_roll("begin_turn", vrock),
        _effect(vrock, SCREECH, sheet),
        _edge_roll("end_turn", vrock),
    )
    assert _spent(s, vrock, counter) == (1, 1)
    _delivered(s, story, *_turn_of(sheet, "character"))
    _delivered(s, story, _edge_roll("begin_turn", vrock))
    revision = _revision(s, vrock)
    assert spent in _failed(s, story, _effect(vrock, SCREECH, sheet))
    assert _revision(s, vrock) == revision
    _delivered(s, story, _edge_roll("end_turn", vrock))
    _end_encounter(s, story, sheet)

    # A later fight: the same Vrock re-enters with its use still spent.
    refs = [_ref(sheet, "character"), _ref(vrock)]
    _delivered(s, story, _entry("start_encounter", refs, refs))
    assert _spent(s, vrock, counter) == (1, 1)
    _delivered(s, story, _edge_roll("begin_turn", vrock))
    assert spent in _failed(s, story, _effect(vrock, SCREECH, sheet))
    assert _spent(s, vrock, counter) == (1, 1)
    assert _replays(s, story)


# ---------------------------------------------------------------------------
# Danger Sense
# ---------------------------------------------------------------------------


def _save_dice(rolled: list[str]) -> list[str]:
    """The d20 expressions among *rolled* (the effect's damage is rolled once
    for all targets, before their saves)."""
    return [e for e in rolled if "d20" in e]


def _condition(kind: ConditionKind) -> ConditionInstance:
    return ConditionInstance(
        instance_id=f"prior-{kind.value}",
        condition=kind,
        visibility=ConditionVisibility.VISIBLE,
    )


@pytest.mark.parametrize(
    ("level", "condition", "expression"),
    [
        pytest.param(2, None, "2d20kh1", id="barbarian-2"),
        pytest.param(2, ConditionKind.BLINDED, "2d20kh1", id="blinded-keeps-it"),
        pytest.param(2, ConditionKind.INCAPACITATED, "1d20", id="incapacitated"),
        pytest.param(1, None, "1d20", id="barbarian-1"),
    ],
)
def test_danger_sense_on_a_monsters_dexterity_save(
    rpg_spine: Spine,
    monkeypatch: pytest.MonkeyPatch,
    level: int,
    condition: ConditionKind | None,
    expression: str,
) -> None:
    """A Barbarian 2 makes the Hell Hound's Fire Breath save (Dexterity)
    with Advantage, naming Danger Sense, unless Incapacitated; Blinded does
    not remove it. A Barbarian 1 has no Danger Sense. The condition is the
    one a prior scene left (set outside play)."""
    s = rpg_spine
    story, sheet = _set_up(s, level)
    rolled = _dice(monkeypatch, (1, 20, 5, 18))
    hound = _fight(s, story, sheet, HOUND, "Cinder")
    if condition is not None:
        _save(s, sheet, conditions=(_condition(condition),))
    _delivered(s, story, _edge_roll("begin_turn", hound))
    before = len(rolled)
    _delivered(s, story, _effect(hound, BREATH, sheet))
    assert _save_dice(rolled[before:]) == [expression], rolled[before:]
    [audit] = _audits(s, story, "creature_save_effect")
    if expression == "2d20kh1":
        assert DANGER_SENSE in json.dumps(audit), audit
    elif level == 1:
        assert DANGER_SENSE not in json.dumps(audit), audit
    # Incapacitated: one d20; the record may say why Danger Sense did not apply.


def test_danger_sense_leaves_a_strength_save_alone(
    rpg_spine: Spine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Centaur Trooper's Trampling Charge is a Strength save: a Barbarian
    2 (not raging) rolls it with one d20, and nothing names Danger Sense."""
    s = rpg_spine
    story, sheet = _set_up(s, 2)
    rolled = _dice(monkeypatch, (1, 20, 18))
    centaur = _fight(s, story, sheet, CENTAUR, "Trooper")
    _delivered(s, story, _edge_roll("begin_turn", centaur))
    before = len(rolled)
    _delivered(s, story, _effect(centaur, CHARGE, sheet))
    assert _save_dice(rolled[before:]) == ["1d20"], rolled[before:]
    [audit] = _audits(s, story, "creature_save_effect")
    assert DANGER_SENSE not in json.dumps(audit)
