"""CRD Issue 15d (#231) M2 Owner route: one same-story, hands-on runner.

``review-15d-m2/preparation/turns/owner-route.md`` (read only), played in
one story ("M2 Ford") on the selected release (``CERTIFIED_RELEASE``):

* C1: the hero F (Brakka) through GM-led setup; the GameMaster binds R
  (Wren) and B (Oska) as classed companions in delivered Turns;
* E1: the ford ambush (Initiative and combat);
* SR1: a Short Rest for the hero and for Oska;
* X1: F climbs the mill wall (the player's own d20, the route's
  ``player_rolls``); the GameMaster has Wren pick the cellar lock;
* LR1: a Long Rest for the hero (Resourceful's Heroic Inspiration) and Oska;
* E2-E5, Q1, A2: the XP settlement and level 2;
* RS1: restart over the same store, compare, then continue playing.

The M1 runner's harness (``m1_owner_play``) serves the real ``create_app``,
with the same replacements and nothing more: the scripted provider transport,
the backend dice (companion and foe rolls only) and the in-memory keyring.
Every action is an HTTP request, sent here or by the Owner in the browser.
The one non-HTTP write is the TEST-ONLY hosted entitlement seed. Nothing is
seeded on a sheet. No XP is written, and no GameMaster ``challenge`` award
stands in for the route's settlement.

A step the release refuses is **BLOCKED**, with the refusal verbatim, and
every step that needs it is blocked with it. Neither is ever a PASS: a run
with a blocked step is not a completed route (``failed()``), however many
checks passed. Pending C28/C29 previews cannot be served here. Their
diagnostics are the rig-level ``test_m2_*`` tests, not this runner.

Prompts name their window: ``[THIS WINDOW]`` for this terminal, ``[BROWSER]``
for the app. In browser mode the bound story is re-read after every answer,
and a message that reached another story halts the runner by name.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import keyring
import pytest
from sqlalchemy import text

from afterworlds.models.dnd5e_state import Currency
from afterworlds.pipeline.rpg import starting_equipment
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import coordination, holdings
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.authority import (
    authority_index,
    current_binding,
)
from scripts.e2e_memory_keyring import MemoryKeyring
from scripts.e2e_memory_keyring import install as install_memory_keyring
from scripts.scripted_provider import SYNTHETIC_HOSTED_KEY, Reply
from tests.api._spine import Spine
from tests.ingestion.mechanical import m2_owner_sheets as cast
from tests.ingestion.mechanical.m1_owner_play import (
    Ask,
    Halt,
    Out,
    Playtest,
    _free_port,
    _served,
    _sheet_reply,
)
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    _CONFIG,
    PACKAGE,
    _audits,
    _edge_roll,
    _entry,
    _new,
    _op,
    _order,
    _post,
    _ref,
    _sheet,
    _sheet_id,
    _shown,
    _stored,
    _view,
)

TITLE = "M2 Ford"
#: The route's story settings: the hero's dice are the player's own.
CONFIG = {**_CONFIG, "dice_handling": "player_rolls"}
HOUR = 3600
SLEPT = {"sleep_seconds": 6 * HOUR, "light_activity_seconds": 2 * HOUR}
LIGHT = {"beyond_light_activity": False}
GOBLIN = "monsters.goblins.goblin_warrior"
BOSS = "monsters.goblins.goblin_boss"
FROG = "animals.giant_frog"
DIRE_WOLF = "animals.dire_wolf"
WOLF = "animals.wolf"
#: Each foe's attack entry (its stat block's name for it).
ATTACK = {GOBLIN: "Scimitar", BOSS: "Scimitar", FROG: "Bite", DIRE_WOLF: "Bite"}
#: owner-route.md's encounters: id, name, foes, each helper's XP total after.
FIGHTS = {
    "E1": (
        "Ford ambush",
        (
            ("Goblin A", GOBLIN),
            ("Goblin B", GOBLIN),
            ("Goblin C", GOBLIN),
            ("Frog", FROG),
        ),
        66,
    ),
    # ALTERNATE roster (Codex review 03:21, progress.md): owner-route.md's
    # camp is a Goblin Boss (200 XP) and 2 Goblin Warriors, but the Boss's
    # Redirect Attack is an M4 creature-Reaction gap that holds every attack
    # on it. Six Goblin Warriors (6 x 50) keep the same 300 XP, the party and
    # the thresholds; ``boss_hold`` keeps the Boss's refusal visible.
    "E2": (
        "Goblin camp (alternate: six Goblin Warriors, same 300 XP)",
        tuple((f"Goblin {c}", GOBLIN) for c in "DEFGHI"),
        166,
    ),
    "E3": (
        "Wolf pack",
        (("Dire Wolf", DIRE_WOLF), ("Wolf A", WOLF), ("Wolf B", WOLF)),
        266,
    ),
    "E4": ("Goblin scouts", (("Goblin J", GOBLIN), ("Goblin K", GOBLIN)), 299),
    "E5": ("Frog in the reeds", (("Reed Frog", FROG),), 315),
}
#: Each encounter's share: what its settlement adds to each helper's total.
GAIN = {
    eid: total - ([0, *(f[2] for f in FIGHTS.values())][n])
    for n, (eid, (_, _, total)) in enumerate(FIGHTS.items())
}
#: The precise cause the app logs when it refuses an attack on a Goblin Boss.
REDIRECT = "the target's Redirect Attack can answer this attack roll with a Reaction"
#: Foes that strike a party member once (foe name, member), each one that
#: still stands on its first turn: Goblin C on Brakka (his Hit Point Dice at
#: SR1), the Frog on Oska (his at SR1), Goblin F on Brakka (Second Wind).
STRIKES = {
    "E1": (("Goblin C", "Brakka"), ("Frog", "Oska")),
    "E2": (("Goblin F", "Brakka"),),
}
#: owner-route.md's optional events, each at its first legal turn: Oska's
#: Rage in E1 (regained one at SR1); Wren Helps Oska's attack and Brakka uses
#: Second Wind in E2 (owner-route.md rows E1, SR1, E2).
EVENTS = {"E1": ("rage",), "E2": ("help", "second_wind", "potion")}
POTION = "equipment.adventuring_gear.potion_of_healing"
#: The GameMaster's anatomy facts an entry needs: a frog grapples with its
#: one mouth (its stat block doesn't print how many parts grapple).
GRASP = {FROG: {"grasp_parts": 1, "grasp_part": 1}}


def name_of(names: dict[str, str], who: str) -> str:
    return next((n for n, w in names.items() if w == who), who)


def _recover(operation: str, **fields: Any) -> dict[str, Any]:
    """A healing operation (Second Wind, a healing item) by the hero."""
    return {
        "check_label": operation.replace("_", " ").title(),
        "subsystem_tag": "healing",
        "visibility": "shown",
        "operation": operation,
        **fields,
    }


def _rage(mode: str) -> dict[str, Any]:
    return {
        "check_label": "Rage",
        "subsystem_tag": "rage",
        "visibility": "shown",
        "operation": "rage",
        "rage": mode,
    }


def _help(enemy: str, ally: str) -> dict[str, Any]:
    """The Help action's attack option: *enemy* (within 5 feet, as the
    GameMaster states) distracted for *ally*'s next attack roll."""
    return {
        "check_label": "Help",
        "subsystem_tag": "help",
        "visibility": "shown",
        "operation": "help",
        "help": {
            "option": "attack_roll",
            "enemy": _ref(enemy),
            "enemy_within_5_feet": True,
            "allies": [_ref(ally, "character")],
        },
    }


#: How ``caller.choice_question_block`` opens the block it appends.
CHOICE_BLOCK = "[Companion choice] A classed companion you run faces a choice"


def choice_question(texts: list[str]) -> dict[str, Any]:
    """The question of the last appended ``[Companion choice]`` block: the
    JSON line right after its opening line. Instructions or earlier blocks
    elsewhere in the prompt (which may hold their own JSON) are not read."""
    joined = "\n".join(texts)
    at = joined.rfind(CHOICE_BLOCK)
    if at < 0:
        raise ValueError("no [Companion choice] block in the request")
    _, line, *_ = joined[at:].split("\n", 2)
    question: dict[str, Any] = json.loads(line)
    return question


def _declines(label: str) -> bool:
    """The default for a choice after a roll: keep the roll, spend nothing."""
    return any(
        w in label.lower()
        for w in ("decline", "keep", "don't", "do not", "unwilling", "no_", "no,")
    )


def _default_faces(roll: dict[str, Any], term: dict[str, Any], d20: str) -> str:
    """The player's default faces for one term: a d20 shows *d20*, any other
    die its highest face."""
    count, sides = term["count"], term["sides"]
    if "second wind" in roll["display_label"].lower():
        # A low default leaves Brakka hurt, so the Potion found next has a use.
        return " ".join(["1"] * count)
    return d20 if sides == 20 else " ".join([str(sides)] * count)


def _default_option(options: dict[str, dict[str, Any]]) -> str:
    """The default choice (its number): decline, else the first option."""
    return next(
        (i for i, o in options.items() if _declines(o["player_visible_label"])), "1"
    )


def _labelled(ask: Ask) -> Ask:
    """Every prompt names the window to act in."""

    def labelled(key: str, question: str, default: str) -> str:
        where = "[BROWSER]" if key.startswith("browser-") else "[THIS WINDOW]"
        return ask(key, f"{where} {question}", default)

    return labelled


def _check(label: str, ability: str, skill: str, **extra: Any) -> dict[str, Any]:
    """A shown, medium (DC 15) *ability* (*skill*) check."""
    return {
        "check_label": label,
        "subsystem_tag": "check",
        "visibility": "shown",
        "operation": "difficulty_check",
        "ability": ability,
        "skill": skill,
        "difficulty": "medium",
        **extra,
    }


def _rest(step: str, segment: str | None = None, **kw: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "check_label": "Rest",
        "subsystem_tag": "rest",
        "visibility": "shown",
        "operation": "rest",
        "rest_step": step,
        **kw,
    }
    if segment is not None:
        seconds = out.pop("seconds")
        out["attestation"] = {"instance_id": segment, "elapsed_seconds": seconds}
    return out


def _creature_attack(
    attacker: str, entry: str, sheet: str, **facts: Any
) -> dict[str, Any]:
    """*attacker*'s stat-block *entry* against *sheet*, in reach, with any
    GameMaster *facts* the entry needs (a grapple's grasping parts)."""
    return {
        "check_label": entry,
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref(attacker),
            "entry": entry,
            "target": _ref(sheet, "character"),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
            **facts,
        },
    }


class _Seen(logging.Handler):
    """The messages a server logger emits (the app runs in this process)."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(record.getMessage())


def _outfit(
    index: Any, name: str, member: str, wielded: tuple[str, ...]
) -> tuple[Any, dict[str, Any], Any]:
    """*member*'s sheet, its starting-equipment choice (option A from each
    source, *wielded* record-key suffixes worn or wielded) and that choice
    judged under the story's own authority *index*; the product judges it
    again where it is stated (setup Accept, companion bind)."""
    state = cast.sheet(member)
    choice: dict[str, Any] = {
        "options": {source: "A" for source in starting_equipment.sources(state)}
    }
    # The coins are what the chosen options leave (whole Gold Pieces here).
    funds = starting_equipment.judge(index, state, choice, ask=True).funds_gp
    state = state.model_copy(update={"currency": {Currency.GP: int(funds or 0)}})
    given = starting_equipment.judge(index, state, choice, ask=True).grants
    choice["equipped"] = [
        {"record_key": g.record_key, "component_key": g.component_key}
        for g in given
        if g.record_key.endswith(wielded)
    ]
    judged = starting_equipment.judge(index, state, choice, ask=True)
    if judged.problems:
        raise Halt(f"{name}'s starting equipment: {'; '.join(judged.problems)}")
    return state, choice, judged


def _bind(
    index: Any, name: str, member: str, wielded: tuple[str, ...]
) -> dict[str, Any]:
    """The GameMaster's bind of *member* with its starting equipment."""
    state, choice, judged = _outfit(index, name, member, wielded)
    return {
        "rolls": [],
        "companion_bind": {
            "name": name,
            "sheet": cast.dumped(state),
            "picks": [],
            "zero_hit_point_treatment": "character",
            "starting_equipment": choice,
            "holdings": [
                {
                    "record_key": g.record_key,
                    "component_key": g.component_key,
                    "quantity": g.quantity,
                    "equipped": g.equipped,
                }
                for g in judged.grants
            ],
            "reason": f"{name} joins Brakka at the ford",
        },
    }


class Route(Playtest):
    def __init__(self, db: Path, port: int, ask: Ask, out: Out) -> None:
        super().__init__(db, port, _labelled(ask), out)
        self.blocked: list[tuple[str, str]] = []
        self.waiting: str | None = None  # the refused step later XP needs
        #: Scripted browser mode (e2e_server only): the app is driven by a
        #: spec that enters each suggested default, verified in the ledger.
        #: Off for a person in the browser, whose own dice go unchecked.
        self.follows_hints = False
        self.watch = False  # record each Turn's starting point (E2-HOLD)
        self.records: dict[str, Any] = {}
        self.members: list[str] = []  # the party's sheets, for ``_records``
        self.provider.responders["decide_companion_choice"] = self._companion_choice

    def _companion_choice(self, texts: list[str]) -> Reply:
        """The scripted GameMaster's choice for a companion it runs (#231 M2:
        companion choices are the GameMaster's, never the Sojourner's): keep,
        decline or stay put where offered, else the first option."""
        question = choice_question(texts)
        options = question["options"]
        pick = next((o for o in options if _declines(json.dumps(o))), options[0])
        self.out(
            f"    The GameMaster decides for a companion: {question.get('prompt')}"
            f" -> {pick['option_id']}"
        )
        return Reply(
            tool_input={"option_id": pick["option_id"], "basis": "as she would"}
        )

    def failed(self) -> bool:
        """A failed check or any blocked step: the route did not complete."""
        return bool(self.blocked) or any(ok is False for _, ok in self.results)

    def block(self, step: str, why: str) -> None:
        self.blocked.append((step, why))
        self.out(f"    [BLOCKED] {step}: {why}")

    # -- acting ------------------------------------------------------------

    def _elsewhere(self, story: str) -> dict[str, int]:
        """Transcript lengths of every other story (browser wrong-story check)."""
        stories = self.s.client.get("/api/stories").json()["stories"]
        return {
            str(x["story_id"]): len(self.s.transcript(str(x["story_id"])))
            for x in stories
            if str(x["story_id"]) != story
        }

    def _pending(self, story: str) -> dict[str, Any] | None:
        """The pending roll or decision a delivered Turn opened, if any."""
        found = self._interaction(story)
        if found.get("pending_roll") or found.get("pending_decision"):
            return found
        return None

    def _interaction(self, story: str) -> dict[str, Any]:
        """The pending roll or decision, if any (what the app's panel shows)."""
        resp = self.s.client.get(f"/api/stories/{story}/rpg/pending-interaction")
        assert resp.status_code == 200, resp.text
        found: dict[str, Any] = resp.json().get("interaction") or {}
        return found

    @staticmethod
    def _hint(now: dict[str, Any], d20: str) -> str:
        """What the terminal would enter for the panel's current step, for
        the browser spec: ``faces <term> | <term>``, ``choose <label>`` or
        ``narrate``."""
        if roll := now.get("pending_roll"):
            return "faces " + " | ".join(
                _default_faces(roll, t, d20) for t in roll["terms"]
            )
        if asked := now.get("pending_decision"):
            options = {str(i): o for i, o in enumerate(asked["options"], 1)}
            return "choose " + options[_default_option(options)]["player_visible_label"]
        return "narrate"

    def _ledger(self, story: str) -> dict[str, dict[str, Any]]:
        """The story's accepted rolls and choices (the action-resolution
        event ledger, a backend read): event id -> payload."""
        with self.s.session_factory() as session:
            rows = session.execute(
                text(
                    "SELECT event_id, payload_json FROM action_resolution_events"
                    " WHERE story_id = :story"
                ),
                {"story": story},
            ).all()
        return {str(e): json.loads(p) for e, p in rows}

    def _entered_default(
        self, story: str, now: dict[str, Any], d20: str, seen: dict[str, Any]
    ) -> bool:
        """Whether the step the panel showed (*now*) was answered in the app
        with exactly the terminal's default: the faces of each term, or the
        default option. Read from the events accepted since *seen*."""
        new = [p for e, p in self._ledger(story).items() if e not in seen]
        if roll := now.get("pending_roll"):
            want = [
                {
                    "term_id": t["term_id"],
                    "values": [int(f) for f in _default_faces(roll, t, d20).split()],
                }
                for t in roll["terms"]
            ]
            got = [
                json.loads(p["raw_input_json"])
                for p in new
                if p.get("pending_roll_request_id") == roll["pending_roll_request_id"]
                and p.get("raw_input_json")
            ]
            ok = got == [want]
        elif asked := now.get("pending_decision"):
            options = {str(i): o for i, o in enumerate(asked["options"], 1)}
            want_id = options[_default_option(options)]["option_id"]
            got = [
                p["accepted_decision_option_id"]
                for p in new
                if p.get("kind") == "mechanical_decision"
                and p["decision_snapshot"].get("chooser", "sojourner") == "sojourner"
            ]
            ok = got == [want_id]
        else:
            # Ready for narration: nothing to enter; the narration must land.
            got, ok = [], not self._interaction(story)
        if not ok:
            self.out(f"    The app's entry differs from the default: {got}")
        return ok

    def _player_roll(
        self, key: str, story: str, opened: dict[str, Any], face: str
    ) -> str | None:
        """The player's own dice for *roll* and every roll or choice that
        follows it in the same action (attack, damage, Heroic Inspiration, a
        knockout): entered here, or in the app's roll panel. Each prompt is
        keyed ``<key>-<n>``. Returns the refusal, if any."""
        if self.browser:
            roll = opened.get("pending_roll")
            asked = (
                f"{roll['display_label']} ({roll['display_expression']})"
                if roll
                else opened["pending_decision"]["prompt"]
            )
            followed = True
            while now := self._interaction(story):
                seen = self._ledger(story)
                self.ask(
                    f"browser-roll-{key}",
                    f'In "{TITLE}", the roll panel asks for {asked}:'
                    " roll your dice, enter them there and answer any choice it"
                    " offers; press Enter here when the result shows"
                    f" (the terminal's default: {self._hint(now, face)})",
                    "",
                )
                if self.follows_hints:
                    followed &= self._entered_default(story, now, face, seen)
            if self.follows_hints:
                # Scripted browser (e2e_server only): the spec entered each
                # suggested default, and the ledger shows exactly that, so the
                # route's default-dependent checks stay checked.
                self.check(
                    f"{key}: the app entered each default (ledger read)", followed
                )
            else:
                self.defaults = False  # the Owner's own dice: totals are not checked
            return None
        state: dict[str, Any] = dict(opened)
        n = 0
        while True:
            n += 1
            if pending := state.get("pending_roll"):
                body = {
                    "source": "physical_self_report",
                    "pending_roll_request_id": pending["pending_roll_request_id"],
                    "expected_instruction_revision": pending["instruction_revision"],
                    "term_results": [
                        {
                            "term_id": t["term_id"],
                            "values": self._faces(key, n, pending, t, face),
                        }
                        for t in pending["terms"]
                    ],
                }
                resp = self.s.client.post(f"/api/stories/{story}/rpg/rolls", json=body)
            elif asked := state.get("pending_decision"):
                # A choice the rules offer (Heroic Inspiration, a knockout).
                options = {str(i): o for i, o in enumerate(asked["options"], 1)}
                listed = "; ".join(
                    f"[{i}] {o['player_visible_label']}" for i, o in options.items()
                )
                default = _default_option(options)
                pick = self.choose(
                    f"{key}-{n}",
                    f"{asked['prompt']} {listed}",
                    default,
                    "|".join(options),
                )
                resp = self.s.client.post(
                    f"/api/stories/{story}/rpg/decisions",
                    json={
                        "decision_request_id": asked["decision_request_id"],
                        "expected_decision_revision": asked["decision_revision"],
                        "option_id": options[pick]["option_id"],
                    },
                )
            else:
                break
            if resp.status_code != 200:
                return f"refused: {resp.status_code} {resp.text}"
            state = resp.json()
        if state.get("interaction_phase") != "ready_for_narration":
            return f"the action still awaits the player: {state}"
        seq = state["sequence_id"]
        resp = self.s.client.post(f"/api/stories/{story}/rpg/sequences/{seq}/resume")
        if resp.status_code != 200:
            return f"resume refused: {resp.status_code} {resp.text}"
        body = resp.json()
        if body.get("disposition") != "delivered":
            return str(body.get("pipeline_error_summary"))
        return None

    def _faces(
        self, key: str, n: int, roll: dict[str, Any], term: dict[str, Any], d20: str
    ) -> list[int]:
        """The faces the player rolled for one term: a d20 defaults to *d20*,
        any other die to its highest face."""
        count, sides = term["count"], term["sides"]
        default = _default_faces(roll, term, d20)
        one = "(?:" + "|".join(str(i) for i in range(sides, 0, -1)) + ")"
        answer = self.choose(
            f"{key}-{n}",
            f"{roll['display_label']} ({roll['display_expression']}): your"
            f" {count}d{sides}, each face separated by a space",
            default,
            one + rf"(?: {one}){{{count - 1}}}",
        )
        return [int(f) for f in answer.split()]

    def act(
        self,
        key: str,
        story: str,
        tool_input: dict[str, Any],
        said: str,
        *,
        d20: tuple[int, ...] = (),
        face: str = "12",
    ) -> str | None:
        """The GameMaster's proposal for one player message (sent here, or by
        the Owner in the browser), then any player roll it asks for. None when
        a Turn was delivered, else the refusal verbatim. Backend dice (foes,
        companions) take *d20*."""
        if self.watch:
            self.records = self._records(story)  # this Turn's starting point
        self.provider.push("rpg_adjudication", Reply(tool_input=tool_input))
        self.dice.d20[:] = list(d20)
        calls = len(self.provider.calls_for("rpg_adjudication"))
        before = len(self.s.transcript(story))
        summary: str | None = None
        if self.browser:
            others = self._elsewhere(story)
            question = f'In the story "{TITLE}", send: {said} (press Enter here after)'
            while len(self.provider.calls_for("rpg_adjudication")) == calls:
                answer = self.ask(f"browser-{key}", question, "")
                question = f'Nothing reached the GameMaster yet. In "{TITLE}", send it'
            if self.follows_hints and answer:
                # The spec's capture of the app's /turns response for an
                # undelivered Turn: the player-safe summary the app showed.
                summary = json.loads(answer).get("pipeline_error_summary")
        else:
            self.out(f"    You say: {said}")
            resp = self.s.client.post(
                f"/api/stories/{story}/turns", json={"user_input": said}
            )
            assert resp.status_code == 200, resp.text
            summary = resp.json().get("pipeline_error_summary")
        if self.provider._queues.get("rpg_adjudication"):  # noqa: SLF001
            raise RuntimeError("the GameMaster's queued proposal was not consumed")
        roll = self._pending(story)
        if roll is not None:
            # The "Roll needed" Turn is already delivered; the result must be too.
            refused = self._player_roll(key, story, roll, face)
            if refused is not None:
                return refused
            if any(x.startswith("Roll needed") for x in _shown(self.s)):
                return "the roll's result was not delivered"
        if len(self.s.transcript(story)) > before:
            return None
        if self.browser:
            moved = {k for k, n in self._elsewhere(story).items() if n != others.get(k)}
            if moved:
                raise Halt(
                    f"the message went to story {sorted(moved)}, not {story}"
                    f' ("{TITLE}"). Play only in "{TITLE}"'
                )
        return str(summary or f'not delivered in "{TITLE}" (the app shows why)')

    def must(
        self, key: str, story: str, tool_input: dict[str, Any], said: str, **kw: Any
    ) -> None:
        """A step the rest of the route stands on: refused ends the run."""
        refused = self.act(key, story, tool_input, said, **kw)
        kept, self.defaults = self.defaults, True  # delivery is checked whatever
        self.check(f"{key}: delivered", refused is None)
        self.defaults = kept
        if refused is not None:
            raise Halt(refused)

    # -- the route ---------------------------------------------------------

    def run(self) -> None:
        self.out(f"Store: {self.db}")
        self.out(f'This is the M2 route (story "{TITLE}", port {self.port}), not M1.')
        self.out(
            "Prompts start with [THIS WINDOW] (answer here) or [BROWSER] (act in"
            f" the app at http://127.0.0.1:{self.port}, then press Enter here)."
        )
        self.browser = (
            self.ask("mode", "Play the hero from the [t]erminal or the [b]rowser?", "t")
            == "b"
        )
        try:
            self.story()
        except Halt as halt:
            self.results.append(("the route ran to the end", False))
            self.out(f"    Refused: {halt}")
            self.out("    The route cannot continue from here. Run play.py again.")

    def story(self) -> None:
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            story, sheet = self.create()
            party = self.bind(story)

            def fight(eid: str) -> None:
                self.encounter(story, sheet, party, eid, *FIGHTS[eid])

            fight("E1")
            self.short_rest(story, sheet, party)
            self.explore(story, party)
            self.boss_hold(story, sheet, party)
            self.potion(story, sheet)
            fight("E2")
            self.long_rest(story, sheet, party)
            fight("E3")
            fight("E4")
            self.level_offer(story)
            fight("E5")
            self.level_two(story, sheet, party)
            kept = self.snapshot(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.reload(story, sheet, party, kept)

    def create(self) -> tuple[str, str]:
        self.step("C1. Create the hero: Brakka, Human Criminal Fighter 1")
        s = self.s
        s.seed_hosted("100000")  # TEST-ONLY: hosted entitlement on the temp store
        self.bound = None
        if self.here("create", f'Create an RPG story "{TITLE}", character Brakka'):
            resp = s.client.post(
                "/api/stories",
                json={"title": TITLE, "mode": "rpg", "character_name": "Brakka"},
            )
            assert resp.status_code == 201, resp.text
            self.bound = str(resp.json()["story_id"])
        else:
            stories = s.client.get("/api/stories").json()["stories"]
            found = [str(x["story_id"]) for x in stories if x["title"] == TITLE]
            if len(found) != 1:
                raise Halt(f"{len(found)} stories titled {TITLE!r}, not one: {found}")
            self.bound = found[0]
        story = self.bound
        self.setup_say(
            story, "A river ford on the old trade road; goblins in the reeds."
        )
        self.world(story)
        sheet = _sheet_id(s, story)
        # The scripted setup Writer reads the message as the builds' sheet,
        # with the starting equipment the Sojourner chose: option A from each
        # source, Chain Mail worn and the Greatsword wielded (AC 16).
        now = datetime.now(UTC).isoformat()
        with s.session_factory() as session:
            index = authority_index(
                session, current_binding(session, PACKAGE, now=now), now=now
            )
        state, choice, judged = _outfit(
            index, "Brakka", "F", ("chain_mail", "greatsword")
        )
        reply = _sheet_reply(state)
        reply.tool_input["result"]["starting_equipment"] = choice
        s.provider.push("rpg_setup_writer", reply)
        self.out(
            f"    You choose {choice['options']}; {len(judged.grants)} holdings,"
            f" {dict(state.currency or {})} in coin"
        )
        self.setup_say(
            story, "Brakka: a Human Criminal Fighter, Great Weapon Fighting."
        )
        candidate = _view(s, story)["candidate"]
        if candidate is None:
            raise Halt(f'no character proposed in "{TITLE}" (sent to another story?)')
        for problem in candidate["problems"]:
            self.out(f"    Setup names: {problem}")
        self.check("setup names no problem", candidate["problems"] == [])
        if self.here("accept", "Accept character"):
            _op(
                s,
                story,
                "accept-character",
                {"expected_candidate_revision": candidate["revision"]},
            )
        self.check("character accepted", _stored(s, sheet) is not None)
        with s.session_factory() as session:
            held = holdings.items_held_by(
                session, holdings.Holder(holdings.HolderKind.CHARACTER, UUID(sheet))
            )
        self.check(
            f"Brakka holds the {len(judged.grants)} chosen items (backend read)",
            len(held) == len(judged.grants),
        )
        self.wears("Brakka", sheet, ("chain_mail", "greatsword"))
        if self.here(
            "configure",
            "Save configuration (Campaign, Gritty, Player rolls, no GM cheating,"
            " content boundaries: no gore)",
        ):
            resp = s.client.post(
                f"/api/stories/{story}/setup",
                json={
                    "mode": "rpg",
                    **{k: v for k, v in CONFIG.items() if v is not None},
                    "expected_configuration_revision": _view(s, story)[
                        "configuration_revision"
                    ],
                },
            )
            assert resp.status_code == 200, resp.text
        self.setup_say(story, "Ready to confirm settings.")
        if self.here("complete", "Complete setup"):
            revision = _view(s, story)["configuration_target"]["configuration_revision"]
            _op(s, story, "complete", {"expected_configuration_revision": revision})
        done = _view(s, story)
        self.check(
            "in play", (done["phase"], done["play_status"]) == ("complete", "in_play")
        )
        saved = s.client.get(f"/api/stories/{story}/setup").json()["setup_state"]
        self.check("player_rolls saved", saved.get("dice_handling") == "player_rolls")
        created = _stored(s, sheet)
        self.check(
            "bound to the selected release's projection",
            created.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2],
        )
        self.reads(story)
        self.check(
            f"maximum {cast.level_1_maximum('F')} (the build's)",
            created.state.hit_points.maximum == cast.level_1_maximum("F"),
        )
        return story, sheet

    def _bound(self, proposal: dict[str, Any]) -> dict[str, Any]:
        bind = proposal["companion_bind"]
        self.out(
            f"    The GameMaster chooses {bind['starting_equipment']['options']};"
            f" {len(bind['holdings'])} holdings,"
            f" {bind['sheet'].get('currency')} in coin"
        )
        return proposal

    def bind(self, story: str) -> dict[str, str]:
        self.step("C1. The GameMaster binds Wren (Rogue 1) and Oska (Barbarian 1)")
        binding = _stored(self.s, _sheet_id(self.s, story)).binding
        with self.s.session_factory() as session:
            index = authority_index(session, binding, now=datetime.now(UTC).isoformat())
        for name, member, held in (
            ("Wren", "R", ("leather_armor", "shortsword")),
            ("Oska", "B", ("greataxe",)),
        ):
            self.must(
                f"bind-{name.lower()}",
                story,
                self._bound(_bind(index, name, member, held)),
                f"{name} joins us at the ford.",
            )
            self.writer()
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        party = {v.label: str(k) for k, v in found.items()}
        self.out(f"    Open companions (backend read): {sorted(party)}")
        self.out("    No player surface lists companions yet; the transcript says so.")
        self.check("Wren and Oska bound", sorted(party) == ["Oska", "Wren"])
        for name, member in (("Wren", "R"), ("Oska", "B")):
            if name in party:
                hp = _stored(self.s, party[name]).state.hit_points.maximum
                self.check(
                    f"{name}: maximum {cast.level_1_maximum(member)} (the build's)",
                    hp == cast.level_1_maximum(member),
                )
        if sorted(party) != ["Oska", "Wren"]:
            raise Halt("the party is not bound")
        self.wears("Wren", party["Wren"], ("leather_armor", "shortsword"))
        self.wears("Oska", party["Oska"], ("greataxe",))
        return party

    def wears(self, name: str, holder: str, suffixes: tuple[str, ...]) -> None:
        """Each of *suffixes* is an item *holder* holds equipped (backend read)."""
        with self.s.session_factory() as session:
            items = holdings.items_held_by(
                session, holdings.Holder(holdings.HolderKind.CHARACTER, UUID(holder))
            )
        for suffix in suffixes:
            on = [i.equipped for i in items if i.record_key.endswith(suffix)]
            self.check(f"{name} wears or wields {suffix} (backend read)", any(on))

    def encounter(
        self,
        story: str,
        sheet: str,
        party: dict[str, str],
        eid: str,
        title: str,
        foes: tuple[tuple[str, str], ...],
        total: int,
    ) -> bool:
        """Route encounter *eid*: Initiative, every turn until no foe stands,
        then its settlement. True when each party member's XP total is now
        *total*; a refusal is BLOCKED, verbatim, with what needs it."""
        names = ", ".join(n for n, _ in foes)
        self.step(f"{eid}. {title}: {names}")
        refs = [
            _ref(sheet, "character"),
            *(_ref(party[n], "character") for n in ("Wren", "Oska")),
        ]
        newcomers = tuple(_new(n, t) for n, t in foes)
        everyone = [*refs, *(f["subject"] for f in newcomers)]
        entry = _entry("start_encounter", everyone, everyone, newcomers)
        refused = self.act(
            f"{eid.lower()}-start",
            story,
            {"rolls": [entry]},
            f"{title}!",
            d20=(10,) * len(everyone),
        )
        if refused is not None:
            self.check("nothing started", _order(self.s, story) is None)
            return self.stop(f"{eid} Initiative", refused)
        self.writer()
        self.out(f"    Initiative order (backend read): {_order(self.s, story)}")
        admitted = _audits(self.s, story, "start_encounter")[-1]["admitted"]
        ids = {a["name"]: str(a["subject_id"]) for a in admitted}
        members = {"Brakka": sheet, **party}
        strikes = {
            ids[foe]: (dict(foes)[foe], members[member])
            for foe, member in STRIKES.get(eid, ())
        }
        refused = self.fight(eid, story, sheet, party, ids, strikes)
        if refused is not None:
            self.stop(f"{eid} rounds", refused)
            self.break_off(eid, story, sheet)
            return False
        return self.settle(eid, story, sheet, party, list(ids.values()), total)

    def break_off(self, eid: str, story: str, sheet: str) -> None:
        """Not won, so no XP: the GameMaster ends the encounter (the foes break
        off). Refused, the run ends: no rest is tried while combat goes on."""
        self.step(f"{eid} not won: the GameMaster ends it, no XP awarded")
        self.must(
            f"{eid.lower()}-broken-off",
            story,
            {
                "rolls": [
                    _edge_roll("end_encounter", sheet, "character") | {"subject": None}
                ]
            },
            "The rest break off and flee.",
        )
        self.check("the encounter ended", _order(self.s, story) is None)

    def boss_hold(self, story: str, sheet: str, party: dict[str, str]) -> None:
        """Regression for an existing M4 gap (Codex review 03:21): the Goblin
        Boss's Redirect Attack holds every attack on it, before any die. The
        refusal must stay visible, with its precise cause, until M4 types it;
        no XP is awarded and route E2 is played with the alternate roster."""
        self.step("E2-HOLD. Expected refusal (M4 creature-Reaction gap): a Goblin Boss")
        handler = _Seen()
        seen = handler.seen
        log = logging.getLogger("afterworlds.pipeline.rpg.disclosure")
        log.addHandler(handler)
        try:
            refs = [
                _ref(sheet, "character"),
                *(_ref(party[n], "character") for n in ("Wren", "Oska")),
            ]
            newcomers = (_new("Goblin Boss", BOSS),)
            everyone = [*refs, *(f["subject"] for f in newcomers)]
            before = {w: self._xp(w) for w in (sheet, *party.values())}
            refused = self.act(
                "boss-start",
                story,
                {"rolls": [_entry("start_encounter", everyone, everyone, newcomers)]},
                "A Goblin Boss blocks the path!",
                d20=(10,) * len(everyone),
            )
            if refused is not None:
                self.block("E2-HOLD Initiative", refused)
                return
            self.writer()
            admitted = _audits(self.s, story, "start_encounter")[-1]["admitted"]
            ids = {a["name"]: str(a["subject_id"]) for a in admitted}
            self.members, self.watch = [sheet, *party.values()], True
            try:
                refused = self.fight("boss", story, sheet, party, ids, {})
            finally:
                self.watch = False
        finally:
            log.removeHandler(handler)
        precise = [m for m in seen if REDIRECT in m]
        for line in precise[:1]:
            self.out(f"    Precise cause (server log): {line}")
        self.out(f"    The party is told: {refused}")
        # Server records from the refused Turn's start: nothing was written,
        # no die thrown, nothing pending, no creature or sheet changed.
        after = self._records(story)
        changed = sorted(k for k in after if after[k] != self.records.get(k))
        if changed:
            self.out(f"    Changed by the refused Turn: {changed}")
        self.check(
            "the refused attack recorded nothing: no Turn, roll, die or state change"
            " (backend read)",
            refused is not None and not changed,
        )
        if self.browser and not self.follows_hints:
            # A person in the browser: the runner never sees the app's reply.
            kept, self.defaults = self.defaults, False
        else:
            kept = self.defaults
        self.check(
            "an attack on the Goblin Boss is refused before any die",
            refused is not None and "[unsupported_capability]" in refused,
        )
        self.check(
            "the party is not told the hidden cause",
            refused is not None and "Redirect" not in refused,
        )
        self.defaults = kept
        self.check("the refusal's cause is the Boss's Redirect Attack", bool(precise))
        self.break_off("E2-HOLD", story, sheet)
        self.check(
            "no XP for the Boss",
            all(self._xp(w) == xp for w, xp in before.items()),
        )

    def _xp(self, who: str) -> int:
        return int(_stored(self.s, who).state.experience_points or 0)

    def stop(self, step: str, why: str) -> bool:
        """*step* is refused: it and everything that needs its XP is blocked."""
        self.block(step, why)
        self.waiting = step
        return False

    # -- E1: one action per turn, in the stored Initiative order -----------

    def _items(self, holder: str, kind: str = "character") -> list[Any]:
        with self.s.session_factory() as session:
            return list(
                holdings.items_held_by(
                    session, holdings.Holder(holdings.HolderKind(kind), UUID(holder))
                )
            )

    def _held(self, holder: str, kind: str, record: str) -> str:
        """The item id of *holder*'s *record* (backend read: the GameMaster's
        context names held items by id)."""
        items = self._items(holder, kind)
        for item in items:
            if item.record_key == record:
                return str(item.item_id)
        raise Halt(f"{holder} holds no {record}: {[i.record_key for i in items]}")

    def _records(self, story: str) -> dict[str, Any]:
        """What a refused Turn must leave untouched (backend reads): the
        transcript, the roll audit, the action-resolution ledger, the dice
        thrown, the pending interaction and every creature's stored state."""
        with self.s.session_factory() as session:
            counts = {
                table: session.execute(
                    text(
                        f"SELECT COUNT(*) FROM {table} WHERE story_id = :s"
                    ),  # noqa: S608
                    {"s": story},
                ).scalar_one()
                for table in ("rpg_roll_audit", "action_resolution_events")
            }
            creatures = session.execute(
                text("SELECT creature_id, document FROM dnd5e_creatures")
            ).all()
        return {
            "turns": len(self.s.transcript(story)),
            **counts,
            "dice thrown": len(self.thrown),
            "pending": self._interaction(story),
            "creatures": {str(c): str(d) for c, d in creatures},
            "sheets": {
                who: _stored(self.s, who).state.model_dump(mode="json")
                for who in self.members
            },
        }

    def _hp(self, creature: str) -> int:
        with self.s.session_factory() as session:
            [document] = session.execute(
                text("SELECT document FROM dnd5e_creatures WHERE creature_id = :c"),
                {"c": creature},
            ).one()
        found = document if isinstance(document, dict) else json.loads(document)
        return int(found["hit_points"]["current"])

    def _encounter(self, story: str) -> Any:
        with self.s.session_factory() as session:
            return coordination.read(session, UUID(story)).document.encounter

    def _swing(
        self, holder: str, record: str, target: str, hands: int, actor: bool
    ) -> dict[str, Any]:
        item = self._held(holder, "character", record)
        roll: dict[str, Any] = {
            "check_label": f"{record.rsplit('.', 1)[-1].title()} attack",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "weapon_attack",
            "weapon_attack": {
                "weapon_item_id": item,
                "target": _ref(target),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {
                    "held": [{"item_id": item, "hands": hands}],
                    "free_hands": 2 - hands,
                },
            },
        }
        if actor:
            roll["actor"] = _ref(holder, "character")
        # The GameMaster's statement (code derives no allegiance): every foe
        # the party swings at is its enemy (an attack on one extends Rage).
        roll["weapon_attack"]["target_is_enemy"] = True
        if record.endswith("shortsword"):  # Finesse: Wren uses her Dexterity
            roll["weapon_attack"]["ability"] = "dexterity"
            # The GameMaster's scene facts for Sneak Attack: in reach, and no
            # ally it places beside the target (the route models no positions).
            roll["weapon_attack"]["target_within_5_feet"] = True
            roll["weapon_attack"]["allies_within_5_feet_of_target"] = []
        return roll

    def fight(
        self,
        eid: str,
        story: str,
        sheet: str,
        party: dict[str, str],
        foes: dict[str, str],
        strikes: dict[str, tuple[str, str]],
    ) -> str | None:
        """Every combatant's turn in order until no foe stands: Brakka's
        greatsword (your dice), the GameMaster's companions (backend dice),
        each of *strikes* (foe id: its attack entry, the member it hits) once,
        the other foes holding. *eid*'s ``EVENTS`` are played where they are
        legal: Oska's Rage on his first turn, Wren's Help for Oska on hers,
        Brakka's Second Wind on his first turn below maximum. Returns the
        first refusal, verbatim."""
        key = eid.lower()
        events = set(EVENTS.get(eid, ()))
        weapons = {
            party["Wren"]: ("equipment.weapons.shortsword", 1),
            party["Oska"]: ("equipment.weapons.greataxe", 2),
        }
        opening: list[dict[str, Any]] = []
        helped = ""  # the foe Wren's Help is held on, until Oska attacks it
        self._oska = party["Oska"]
        for turn in range(1, 31):
            standing = [f for f in foes.values() if self._hp(f) > 0]
            if not standing:
                self.must(
                    f"{key}-end",
                    story,
                    {
                        "rolls": [
                            *opening,
                            _edge_roll("end_encounter", sheet, "character")
                            | {"subject": None},
                        ]
                    },
                    "The last foe falls. It is over.",
                )
                self.check("the fight ended", _order(self.s, story) is None)
                for missed in sorted(events):  # never silently skipped
                    self.block(f"{eid} {missed}", "the fight ended before its turn")
                return None
            encounter = self._encounter(story)
            who = encounter.next_subject
            subject = str(who.subject_id)
            after: tuple[str, str, int] | None = None  # an event to check
            name = next((n for n, f in foes.items() if f == subject), None)
            self.out(f"    Round {encounter.round}: {name or subject}'s turn")
            if subject == sheet:
                labels = {str(i): f for i, f in enumerate(standing, 1)}
                names = {f: n for n, f in foes.items()}
                pick = self.choose(
                    f"{key}-target-{turn}",
                    "Brakka attacks with the greatsword. Which foe? "
                    + "; ".join(f"[{i}] {names[f]}" for i, f in labels.items()),
                    "1",
                    "|".join(labels),
                )
                rolls = [*opening, _edge_roll("begin_turn", sheet, "character")]
                said = f"I swing my greatsword at {names[labels[pick]]}."
                hp = _stored(self.s, sheet).state.hit_points
                if "second_wind" in events and hp.current < hp.maximum:
                    events.discard("second_wind")
                    rolls.append(_recover("second_wind"))
                    said = "I catch my breath (Second Wind), then " + said[2:]
                    after = ("second_wind", sheet, hp.current)
                elif "potion" in events and hp.current < hp.maximum:
                    events.discard("potion")  # the Bonus Action, on his own turn
                    item = self._held(sheet, "character", POTION)
                    rolls.append(_recover("healing_item", healing_item_id=item))
                    said = "I gulp the potion, then " + said[2:]
                    after = ("potion", sheet, hp.current)
                rolls.append(
                    self._swing(
                        sheet, "equipment.weapons.greatsword", labels[pick], 2, False
                    )
                )
                opening = [_edge_roll("end_turn", sheet, "character")]
                d20: tuple[int, ...] = ()
            elif subject in weapons:
                if opening:  # the hero acts in a Turn of its own
                    refused = self.act(
                        f"{key}-{turn}-done", story, {"rolls": opening}, "Your go."
                    )
                    if refused is not None:
                        return f"Brakka's end of turn {turn}: {refused}"
                    self.writer()
                record, hands = weapons[subject]
                me = {"actor": _ref(subject, "character")}
                act: list[dict[str, Any]] = [
                    self._swing(subject, record, standing[0], hands, True)
                ]
                said = "The party fights on."
                if subject == party["Oska"] and "rage" in events:
                    events.discard("rage")
                    act.insert(0, _rage("enter") | me)
                    said = "Oska roars into a Rage and swings."
                    after = ("rages", subject, self._used(subject, "rages"))
                elif subject == party["Wren"] and "help" in events:
                    events.discard("help")
                    act = [_help(standing[0], party["Oska"]) | me]
                    said = f"Wren distracts {name_of(foes, standing[0])} for Oska."
                    after = ("help", standing[0], 0)
                elif subject == party["Oska"] and helped in standing:
                    act = [self._swing(subject, record, helped, hands, True)]
                    after = ("helped", helped, 0)
                    helped = ""
                rolls = [
                    _edge_roll("begin_turn", subject, "character") | me,
                    *act,
                    _edge_roll("end_turn", subject, "character") | me,
                ]
                opening, d20 = [], (15, 15)
            elif subject in strikes and self._hp(subject) > 0:
                template, target = strikes.pop(subject)
                facts = GRASP.get(template, {})
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    _creature_attack(subject, ATTACK[template], target, **facts),
                    _edge_roll("end_turn", subject),
                ]
                hit = "me" if target == sheet else name_of(party, target)
                said = f"{name} attacks {hit}."
                after = ("struck", target, self._hp_of(target))
                opening, d20 = [], (18,)
            else:
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    _edge_roll("end_turn", subject),
                ]
                said = "The fight goes on."
                opening, d20 = [], ()
            refused = self.act(
                f"{key}-{turn}", story, {"rolls": rolls}, said, d20=d20, face="15"
            )
            if refused is not None:
                return f"{name or subject}'s turn {turn}: {refused}"
            self.writer()
            if after is not None:
                self.event(*after)
                if after[0] == "help":
                    helped = after[1]
        return "no foe fell within 30 turns"

    def event(self, kind: str, who: str, before: int) -> None:
        """The stored effect of one optional event (backend reads)."""
        if kind == "second_wind":
            now = self._hp_of(who)
            self.out(f"    Brakka: {before} -> {now} HP (Second Wind)")
            self.check("Second Wind healed Brakka", now > before)
            self.check("a Second Wind use spent", self._used(who, "second_wind") == 1)
        elif kind == "help":
            helps = self._helps(who)
            self.check(
                "Wren's Help is held on the foe, for Oska (backend read)",
                [[str(t.subject_id) for t in h.targets] for h in helps]
                == [[self._oska]],
            )
        elif kind == "helped":
            self.check("Oska's attack spent Wren's Help", self._helps(who) == [])
        elif kind == "potion":
            now = self._hp_of(who)
            self.out(f"    Brakka: {before} -> {now} HP (Potion of Healing)")
            self.check("the Potion healed Brakka", now > before)
            left = [i for i in self._items(who) if i.record_key == POTION]
            self.check("the Potion is used up", all(i.quantity == 0 for i in left))
        elif kind == "rages":
            self.check(
                "Oska's Rage spent a use", self._used(who, "rages") == before + 1
            )
        elif kind == "struck":
            now = self._hp_of(who)
            self.out(f"    Struck: {before} -> {now} HP (backend read)")
            self.check("the strike landed (Hit Points fell)", now < before)

    def _helps(self, creature: str) -> list[Any]:
        """The Help effects *creature*'s stored state holds."""
        with self.s.session_factory() as session:
            stored = state_store.get_creature(session, UUID(creature))
        effects = stored.state.active_effects or () if stored else ()
        return [e for e in effects if e.source.record_key == "glossary.help"]

    def _hp_of(self, who: str) -> int:
        return int(_stored(self.s, who).state.hit_points.current)

    def _used(self, who: str, counter: str) -> int:
        """Expended uses of *who*'s counter whose id or entitlement names it."""
        found = [
            c.expended
            for c in _stored(self.s, who).state.usage_counters or ()
            if counter in (c.counter_id or "") or c.entitlement_key == counter
        ]
        return int(found[0]) if found else -1

    def settle(
        self,
        eid: str,
        story: str,
        sheet: str,
        party: dict[str, str],
        foes: list[str],
        total: int,
    ) -> bool:
        gain = GAIN[eid]
        self.step(f"{eid} settlement: each helper gains {gain} (route total {total})")
        members = (("Brakka", sheet), *party.items())
        before = {
            who: _stored(self.s, who).state.experience_points or 0 for _, who in members
        }
        award = {
            "basis": "creatures",
            "defeated": [
                {**_ref(f), "outcome": "killed", "rationale": "slain in the fight"}
                for f in foes
            ],
            "helpers": [
                {**_ref(x, "character"), "contribution": "fought beside the party"}
                for x in (sheet, party["Wren"], party["Oska"])
            ],
            "reason": f"{eid}: the foes are dead",
        }
        refused = self.act(
            f"{eid.lower()}-xp",
            story,
            {"rolls": [], "experience_award": award},
            "We catch our breath.",
        )
        if refused is not None:
            return self.stop(f"{eid} settlement", refused)
        self.writer()
        after = {}
        for name, who in members:
            after[who] = _stored(self.s, who).state.experience_points or 0
            self.out(f"    {name}: {after[who]} XP (backend read)")
            self.check(
                f"{name}: {before[who]} + {gain} XP", after[who] == before[who] + gain
            )
        if self.waiting is None:  # no earlier encounter was refused
            self.check(
                f"each helper's route total is {total}",
                set(after.values()) == {total},
            )
        return all(after[w] == before[w] + gain for w in after)

    def short_rest(self, story: str, sheet: str, party: dict[str, str]) -> None:
        self.step("SR1. Short Rest, one hour: Brakka, then Oska as its own subject")
        oska = _ref(party["Oska"], "character")
        finish = {"seconds": HOUR, "hit_point_dice": "decline", "rest_activity": LIGHT}
        hp = _stored(self.s, sheet).state.hit_points
        # owner-route.md: spend Hit Point Dice (d10 + 2) only while below maximum.
        spend = hp.current < hp.maximum
        self.out(
            f"    Brakka: {hp.current}/{hp.maximum} HP; "
            + ("you spend Hit Point Dice" if spend else "nothing to spend")
        )
        self.must(
            "rest",
            story,
            {"rolls": [_rest("start", rest="short")]},
            "We rest by the ford.",
        )
        self.must(
            "rest-end",
            story,
            {
                "rolls": [
                    _rest(
                        "finish",
                        "rest-1.1",
                        **finish | {"hit_point_dice": "spend" if spend else "decline"},
                    )
                ]
            },
            "The hour passes.",
        )
        self.writer()
        healed = _stored(self.s, sheet).state.hit_points.current
        self.out(f"    Brakka: {healed}/{hp.maximum} HP after the rest (backend read)")
        if spend:
            self.check("Hit Point Dice healed Brakka", healed > hp.current)
        self.must(
            "oska-rest",
            story,
            {
                "rolls": [
                    _rest("start", rest="short") | {"actor": oska, "subject": oska}
                ]
            },
            "Oska rests too.",
        )
        # The GameMaster spends Oska's Hit Point Die (d12 + 2, backend die) only
        # while he is below maximum; a Short Rest returns one expended Rage.
        who = party["Oska"]
        hp, rages = _stored(self.s, who).state.hit_points, self._used(who, "rages")
        hurt = hp.current < hp.maximum
        self.out(f"    Oska: {hp.current}/{hp.maximum} HP, {rages} Rage spent")
        self.must(
            "oska-rest-end",
            story,
            {
                "rolls": [
                    _rest(
                        "finish",
                        "rest-1.1",
                        **finish | {"hit_point_dice": "spend" if hurt else "decline"},
                    )
                    | {"actor": oska, "subject": oska}
                ]
            },
            "Oska's hour passes.",
        )
        self.writer()
        now, back = self._hp_of(who), self._used(who, "rages")
        self.out(f"    Oska: {now}/{hp.maximum} HP, {back} Rage spent (backend read)")
        if hurt:
            self.check("Oska's Hit Point Die healed him", now > hp.current)
        if rages > 0:
            self.check("the Short Rest returned one Rage", back == rages - 1)
        self.check(
            "Brakka's Second Wind unspent (none used before SR1)",
            self._used(sheet, "second_wind") == 0,
        )

    def potion(self, story: str, sheet: str) -> bool:
        """owner-route.md E2: a Potion of Healing is found at the goblin camp
        (the GameMaster's ``item_grant``). Brakka drinks it in the fight, a
        Bonus Action on his own turn, once he is hurt (``EVENTS``)."""
        self.step("E2 loot. A Potion of Healing is found at the camp's edge")
        grant = {
            "check_label": "Gear received",
            "subsystem_tag": "gear",
            "visibility": "shown",
            "operation": "item_grant",
            "item_grant": {
                "grant_key": "e2-camp-potion",
                "reason": "found in a goblin's pack at the camp's edge",
                "recipient": _ref(sheet, "character"),
                "items": [{"record_key": POTION}],
            },
        }
        refused = self.act(
            "potion-found", story, {"rolls": [grant]}, "I search the goblin's pack."
        )
        if refused is not None:
            self.block("E2 Potion found", refused)
            return False
        self.writer()
        held = any(i.record_key == POTION for i in self._items(sheet))
        self.check("Brakka holds the Potion (backend read)", held)
        return held

    def explore(self, story: str, party: dict[str, str]) -> None:
        self.step("X1. Brakka climbs the slick mill wall (your d20, DC 15)")
        climb = _check("Athletics check", "strength", "athletics")
        self.must("climb", story, {"rolls": [climb]}, "I climb the slick mill wall.")
        lines = self.writer()
        self.check(
            "Strength (Athletics) vs DC 15, +4 (Str 15, proficient)",
            any("Athletics" in x and "DC 15" in x and "rolled 16" in x for x in lines),
        )
        self.step("X1. The GameMaster has Wren pick the cellar lock (backend die)")
        wren = _ref(party["Wren"], "character")
        lock = _check("Pick the lock", "dexterity", "sleight_of_hand", actor=wren)
        said = "Wren picks the cellar lock."
        refused = self.act("lock", story, {"rolls": [lock]}, said, d20=(12,))
        if refused is not None:
            self.block("X1 Wren's lock check", refused)
            return
        lines = self.writer()
        self.check(
            "Wren's own check, backend d20 12 + Dex 3 + 2",
            any("Sleight of hand" in x and "rolled 17" in x for x in lines),
        )

    def long_rest(self, story: str, sheet: str, party: dict[str, str]) -> None:
        self.step("LR1. Long Rest, eight hours: Brakka, then Oska")
        oska = _ref(party["Oska"], "character")
        finish = {
            "seconds": 8 * HOUR,
            "rest_options": "decline",
            "rest_activity": SLEPT,
        }
        self.must(
            "long-rest",
            story,
            {"rolls": [_rest("start", rest="long")]},
            "We make camp for the night.",
        )
        self.must(
            "long-rest-end",
            story,
            {"rolls": [_rest("finish", "rest-2.1", **finish)]},
            "Dawn comes.",
        )
        self.writer()
        self.check(
            "Brakka gains Heroic Inspiration (Resourceful)",
            _stored(self.s, sheet).state.heroic_inspiration is True,
        )
        hp = _stored(self.s, sheet).state.hit_points
        self.check("Brakka's Hit Points restored", hp.current == hp.maximum)
        self.check(
            "Brakka's Second Wind use returned",
            self._used(sheet, "second_wind") == 0,
        )
        self.must(
            "oska-long-rest",
            story,
            {"rolls": [_rest("start", rest="long") | {"actor": oska, "subject": oska}]},
            "Oska sleeps by the fire.",
        )
        self.must(
            "oska-long-rest-end",
            story,
            {
                "rolls": [
                    _rest("finish", "rest-2.1", **finish)
                    | {"actor": oska, "subject": oska}
                ]
            },
            "Oska wakes.",
        )
        self.writer()

    def _advance(self, story: str, confirm: bool) -> Any:
        view = _sheet(self.s, story)
        body = {
            "expected_sheet_revision": view["sheet_revision"],
            "class_record_key": "classes.fighter",
            "method": "fixed",
            "confirm": confirm,
        }
        return _post(self.s, story, "advance", body)

    def level_offer(self, story: str) -> None:
        if self.waiting is not None:
            self.block("Q1 level offer refused at 299", f"needs {self.waiting}")
            return
        self.step("Q1. Brakka has 299 XP: the level offer is refused")
        view = _sheet(self.s, story)
        self.check("no level offered", view["advancement_available"] is False)
        refused = self._advance(story, False)
        detail = refused.json().get("detail")
        self.out(f"    Level up: {refused.status_code} {detail}")
        self.check(
            "refused naming 300 and 299",
            refused.status_code == 422
            and "300" in str(detail)
            and "299" in str(detail),
        )

    def level_two(self, story: str, sheet: str, party: dict[str, str]) -> None:
        if self.waiting is not None:
            self.block("A2F, A2R, A2B (level 2)", f"needs {self.waiting}")
            return
        self.step("A2F. Brakka reaches level 2 (fixed Hit Points)")
        hp = _stored(self.s, sheet).state.hit_points.current
        self.check("level up offered", _sheet(self.s, story)["advancement_available"])
        # The preview (confirm false), in every mode: offered, and it changes
        # nothing. In the browser the app shows its own preview first.
        at = _sheet(self.s, story)["sheet_revision"]
        kept = _stored(self.s, sheet).state.model_dump(mode="json")
        preview = self._advance(story, False)
        self.out(f"    Preview: {preview.status_code} {preview.text[:300]}")
        gain = preview.json().get("level_gain") if preview.status_code == 200 else None
        self.check(
            "a preview is offered: Fighter 2, maximum 12 -> 20, nothing rolled",
            bool(gain)
            and (gain["class_level"], gain["maximum_from"], gain["maximum_to"])
            == (2, 12, 20)
            and gain["roll"] is None,
        )
        self.check(
            "the preview changes nothing (backend read)",
            _sheet(self.s, story)["sheet_revision"] == at
            and _stored(self.s, sheet).state.model_dump(mode="json") == kept,
        )
        if self.here("level-up", "Level up, choose fixed Hit Points, Confirm level"):
            gained = self._advance(story, True)
            if gained.status_code != 200:
                self.stop("A2F", f"{gained.status_code} {gained.text}")
        self.reads(story)
        after = _stored(self.s, sheet).state.hit_points
        self.check("maximum 12 -> 20", after.maximum == 20)
        self.check("current HP unchanged", after.current == hp)
        for name, cls, method, face, maximum in (
            ("Wren", "classes.rogue", "rolled", 1, 13),
            ("Oska", "classes.barbarian", "fixed", 2, 23),
        ):
            self.step(f"A2. The GameMaster levels {name} ({method} Hit Points)")
            who = party[name]
            hp = _stored(self.s, who).state.hit_points.current
            self.dice.other = face  # the backend die, when rolled
            advance = {
                "subject": _ref(who, "character"),
                "class_record_key": cls,
                "hit_points": method,
                "reason": f"{name} has 315 Experience Points",
            }
            refused = self.act(
                f"advance-{name.lower()}",
                story,
                {"rolls": [], "companion_advance": advance},
                f"{name} has grown stronger.",
            )
            self.dice.other = 2
            if refused is not None:
                self.block(f"A2 {name}", refused)
                continue
            self.writer()
            after = _stored(self.s, who).state.hit_points
            self.out(f"    {name}: maximum {after.maximum} (backend read)")
            self.check(f"{name}: maximum {maximum}", after.maximum == maximum)
            self.check(f"{name}: current HP unchanged", after.current == hp)

    def snapshot(self, story: str, sheet: str, party: dict[str, str]) -> dict[str, Any]:
        return {
            "visible": self.s.visible(story),
            "sheet": _sheet(self.s, story),
            "stored": {
                n: _stored(self.s, x).state.model_dump(mode="json")
                for n, x in {"Brakka": sheet, **party}.items()
            },
            "turns": len(self.s.transcript(story)),
        }

    def reload(
        self, story: str, sheet: str, party: dict[str, str], kept: dict[str, Any]
    ) -> None:
        self.step("RS1. Restart the server over the same store; reload; continue")
        self.out("    The server restarted. Reload the browser and open the story.")
        if self.browser:
            self.ask(
                "browser-reload", f'Reload the app and open "{TITLE}"; press Enter', ""
            )
        self.reads(story)
        now = self.snapshot(story, sheet, party)
        self.check("same sidebar", now["visible"] == kept["visible"])
        self.check("same hero sheet", now["sheet"] == kept["sheet"])
        for name in kept["stored"]:
            self.check(
                f"{name}'s stored sheet unchanged",
                now["stored"][name] == kept["stored"][name],
            )
        self.check("same transcript", now["turns"] == kept["turns"])
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        self.check(
            "both companions still bound",
            {v.label: str(k) for k, v in found.items()} == party,
        )
        climb = _check("Athletics check", "strength", "athletics")
        self.must(
            "climb-again", story, {"rolls": [climb]}, "After the reload, I climb on."
        )
        lines = self.writer()
        self.check(
            "play continues: the same climb, the same +4",
            any("Athletics" in x and "rolled 16" in x for x in lines),
        )
        self.check(
            "Heroic Inspiration offered, kept and still held",
            _stored(self.s, sheet).state.heroic_inspiration is True,
        )


def run(
    store: Path,
    ask: Ask,
    out: Out,
    work: Path,
    port: int | None = None,
    *,
    follows_hints: bool = False,
) -> Route:
    """Play the M2 route on a copy of the published *store* in the empty
    directory *work* (the caller disposes of it). Everything else this
    changes (environment, dice, keyring, provider transport) is restored on
    return. *follows_hints* is for ``e2e_server.py`` only: the browser is a
    spec entering every suggested default, which the runner verifies."""
    db = work / "store.db"
    shutil.copyfile(store, db)
    mp = pytest.MonkeyPatch()
    previous = keyring.get_keyring()
    game = Route(db, port or _free_port(), ask, out)
    game.follows_hints = follows_hints
    try:
        for name in (
            "AFTERWORLDS_FAKE_PROVIDER",
            "AFTERWORLDS_CI",
            "OPENROUTER_API_KEY",
        ):
            mp.delenv(name, raising=False)
        mp.setenv("ANTHROPIC_API_KEY", SYNTHETIC_HOSTED_KEY)
        mp.setenv("AFTERWORLDS_RETRIEVAL_PERSIST_DIRECTORY", str(work / "chroma"))
        install_memory_keyring()
        if not isinstance(keyring.get_keyring(), MemoryKeyring):
            raise RuntimeError("refusing to serve: the in-memory keyring is not active")
        game.provider.install()
        game.thrown = scripted_dice(mp, game.dice.faces)
        game.run()
    finally:
        game.provider.uninstall()
        keyring.set_keyring(previous)
        mp.undo()
    passed = sum(1 for _, ok in game.results if ok)
    failed = [label for label, ok in game.results if ok is False]
    unchecked = sum(1 for _, ok in game.results if ok is None)
    out("")
    out(f"Selected release: projection {CERTIFIED_RELEASE[2]}")
    out(f"Checks: {passed} passed, {len(failed)} failed, {unchecked} not checked.")
    for label in failed:
        out(f"  FAILED: {label}")
    out(f"Blocked steps: {len(game.blocked)}")
    for step, why in game.blocked:
        out(f"  BLOCKED: {step}: {why}")
    if game.failed():
        out("ROUTE NOT COMPLETE. This run is not M2 acceptance.")
    return game
