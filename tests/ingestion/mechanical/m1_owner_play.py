"""CRD Issue 15d (#231) M1 Owner playtest: an interactive, local-only runner.

The same story as ``test_m1_playtest_on_published_release`` (#256), made
playable, then a second character built through the scripted GM-led
conversation (``scripts/e2e_gm_led.py``) whose background increase is the
Owner's own choice (#265). The real ``create_app`` (production provider
resolver, readiness and binding) is served by uvicorn on 127.0.0.1 over a
disposable copy of the published store of the certified release
(``CERTIFIED_RELEASE``), with the built frontend when ``frontend/dist``
exists.
Replaced, and only these, all in this process:

* the provider transport (``scripts/scripted_provider.py``): the runner
  queues the setup Writer's sheet and the GameMaster's proposal for each
  step; code still validates them. The scripted Writer narrates the
  code-authored result lines it is handed, so a browser player reads them;
* the backend dice (``SystemRandomDiceService.roll``): the d20 faces the
  Owner chooses; every other die shows ``Dice.other``;
* credential storage (the in-memory keyring) and a synthetic hosted key.

Every player and GameMaster action is an HTTP request to the served app,
sent by this runner or, in browser mode, by the Owner in the built app.
Two steps seed a legacy sheet (``_save``, ``TEST-ONLY SEEDING``) on the
temporary store only. Expected results are #256's scripted numbers (and, for
the second character, ``test_e2e_gm_led_setup_on_published_release``'s),
checked only while the Owner keeps the default choice; nothing is computed
here.

In browser mode every player action, setup included, is the Owner's in the
built app; each waits on a prompt keyed ``browser-<action>``.

Entry points: ``review-15d-m1/m1-owner-play/play.py`` (interactive),
``tests/ingestion/mechanical/test_m1_owner_play.py`` (scripted answers,
terminal) and ``frontend/e2e/m1-owner-play.spec.ts`` (Playwright, browser,
through ``scripts/e2e_m1_play_server.py``).
"""

from __future__ import annotations

import json
import re
import shutil
import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import keyring
import pytest

import afterworlds
from afterworlds.api.app import create_app
from afterworlds.api.config import ApiSettings
from afterworlds.ingestion.mechanical.representation import AbilityScore, MovementMode
from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    DamageResponseKind,
    DamageType,
    SpeedGrant,
)
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from scripts.e2e_gm_led import compose, responder
from scripts.e2e_memory_keyring import MemoryKeyring
from scripts.e2e_memory_keyring import install as install_memory_keyring
from scripts.scripted_provider import SYNTHETIC_HOSTED_KEY, Reply, ScriptedProvider
from tests.api._spine import Spine
from tests.ingestion.mechanical.sequence_stack import scripted_dice
from tests.ingestion.mechanical.test_e2e_gm_led_setup_on_published_release import (
    _WITHOUT,
    _reply,
    _said,
)
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    _CONFIG,
    APE,
    ARCHMAGE,
    LEVEL_1_MAX,
    LEVEL_2_MAX,
    PACKAGE,
    SNAKE,
    _athletics,
    _audits,
    _bite,
    _dwarf_fighter,
    _edge_roll,
    _entry,
    _new,
    _op,
    _order,
    _post,
    _ref,
    _save,
    _sheet,
    _sheet_id,
    _shown,
    _stored,
    _view,
)
from tests.services.dnd5e_state.builders import SAGE, real_index
from tests.services.dnd5e_state.test_sheet_revision import FIXED, LEVEL_1
from tests.test_e2e_gm_led import _STATED

ROOT = Path(__file__).resolve().parents[3]
D20 = "(?:[1-9]|1[0-9]|20)"  # one d20 face
DIST = ROOT / "frontend" / "dist"

#: ask(key, question, default) -> answer; out(line).
Ask = Callable[[str, str, str], str]
Out = Callable[[str], None]


class Halt(Exception):
    """A turn the story needs was not delivered."""


@dataclass
class Dice:
    """Backend dice: each d20 takes the next queued face (then 10); every
    other die shows ``other`` (2 reproduces #256's damage)."""

    d20: list[int] = field(default_factory=list)
    other: int = 2

    def faces(self, expression: str) -> tuple[int, ...]:
        count, _, rest = expression.partition("d")
        n = int(count or 1)
        if rest.startswith("20"):
            return tuple(self.d20.pop(0) if self.d20 else 10 for _ in range(n))
        return (self.other,) * n


def _narrate_results(texts: list[str]) -> Reply | None:
    """The scripted Writer narrates the code-authored result lines it is
    handed, so a browser player reads each roll's outcome in the transcript
    (the default narration only echoes the player's words)."""
    for line in "\n".join(texts).splitlines():
        if line.startswith('{"pending_player_roll_instruction"'):
            lines = [v["player_facing_summary"] for v in json.loads(line)["views"]]
            return Reply(text=" ".join(lines)) if lines else None
    return None


def _sheet_reply(state: Any) -> Reply:
    """The scripted setup Writer's reading of a message as *state* (as
    ``_propose`` queues it)."""
    return Reply(
        tool_input={
            "schema_version": 1,
            "gm_text": "Here is your Dwarf as written.",
            "result": {
                "kind": "character_proposal",
                "path": "completed_sheet",
                "character": state.model_dump(mode="json"),
                "unresolved": [],
            },
        }
    )


def _lore(ability: str, skill: str) -> dict[str, Any]:
    """An easy, shown *ability* (*skill*) check, proposed by the GameMaster."""
    return {
        "check_label": f"{skill.title()} check",
        "subsystem_tag": "lore",
        "visibility": "shown",
        "operation": "difficulty_check",
        "ability": ability,
        "skill": skill,
        "difficulty": "easy",
    }


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def _served(db: Path, port: int) -> Iterator[httpx.Client]:
    """The real app over *db* on 127.0.0.1:*port*, in this process (so the
    scripted transport and dice reach it); an ``httpx`` client to it."""
    import uvicorn

    app = create_app(
        ApiSettings(database_url=f"sqlite:///{db}", frontend_dist_dir=DIST)
    )
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError(f"the app did not start on port {port}")
        time.sleep(0.05)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=600) as client:
            client.app = app  # type: ignore[attr-defined]  # Spine's store reads
            yield client
    finally:
        server.should_exit = True
        thread.join()


class Playtest:
    def __init__(self, db: Path, port: int, ask: Ask, out: Out) -> None:
        self.db, self.port, self._ask, self.out = db, port, ask, out
        self.bound: str | None = None  # the story the current steps play
        self.provider = ScriptedProvider()
        self.provider.responders["writer"] = _narrate_results
        self.dice = Dice()
        self.thrown: list[str] = []
        self.results: list[tuple[str, bool | None]] = []
        self.browser = False
        self.defaults = True  # the current step's choices are all defaults
        self.deviated = False  # any choice so far differed from its default
        self.delivered = False  # the last turn added to the transcript
        self.level_2: dict[str, Any] = {"method": "fixed"}  # step 7's Hit Points
        self.sage_default = True  # step 13's increase was the default
        self.s: Spine

    def ask(self, key: str, question: str, default: str) -> str:
        """The Owner's answer; then, in browser mode, the bound story must
        still exist (the app can delete it while the runner waits), else
        ``Halt``. One read per answer, never a timed poll; terminal mode
        skips it (the runner's own next request fails on a missing story)."""
        answer = self._ask(key, question, default)
        if self.browser and self.bound is not None:
            resp = self.s.client.get(f"/api/stories/{self.bound}")
            if resp.status_code == 404:
                raise Halt(
                    f"story {self.bound} no longer exists (deleted in the app?);"
                    " the runner plays only the story bound when it was created."
                    " Do not delete or replace it during the playtest"
                )
        return answer

    # -- reporting ---------------------------------------------------------

    def check(self, label: str, ok: bool) -> None:
        if not self.defaults:
            self.results.append((label, None))
            self.out(f"    [not checked: a choice differs from the default] {label}")
            return
        self.results.append((label, ok))
        self.out(f"    [{'PASS' if ok else 'FAIL'}] {label}")

    def choose(self, key: str, question: str, default: str, valid: str) -> str:
        """Ask until the answer fully matches the regex *valid*."""
        while not re.fullmatch(
            valid, answer := self.ask(key, question, default).strip() or default
        ):
            self.out(f"    Not a valid answer: {answer!r}")
        if answer != default:
            self.defaults = False
            self.deviated = True
        return answer

    def step(self, title: str) -> None:
        self.defaults = True
        self.out("")
        self.out(f"== {title}")

    def reads(self, story: str) -> None:
        """What the player's own surfaces show: sidebar and sheet."""
        c = self.s.visible(story)["character"]
        self.out(
            f"    Sidebar: {c['character_name']}, {c['character_class']},"
            f" HP {c['current_hp']}/{c['maximum_hp']}"
        )
        v = _sheet(self.s, story)
        self.out(
            f"    Sheet: level {v['level']}, maximum {v['maximum_hp']},"
            f" revision {v['sheet_revision']}, problems {v['problems'] or 'none'},"
            f" grant problems {[p['path'] for p in v['grant_problems']] or 'none'}"
        )

    def writer(self) -> list[str]:
        lines = _shown(self.s)
        for line in lines:
            self.out(f"    Handed to the Writer: {line}")
        return lines

    # -- acting ------------------------------------------------------------

    def turn(
        self,
        story: str,
        tool_input: dict[str, Any],
        said: str,
        d20: list[int],
        refused: bool = False,
    ) -> dict[str, Any] | None:
        """Queue the GameMaster's proposal and the dice, then send one player
        message (here, or by the Owner in the browser). Returns the turn body
        when sent here. A turn that is not delivered, unless *refused* is
        expected, ends the story (``Halt``)."""
        self.provider.push("rpg_adjudication", Reply(tool_input=tool_input))
        self.dice.d20[:] = d20
        calls = len(self.provider.calls_for("rpg_adjudication"))
        before = len(self.s.transcript(story))
        body: dict[str, Any] | None = None
        if self.browser:
            question = "Send any message in the browser; press Enter when it answers"
            while len(self.provider.calls_for("rpg_adjudication")) == calls:
                self.ask("browser-turn", f"{question} (say: {said})", "")
                question = "No message reached the GameMaster yet; send one, then Enter"
        else:
            self.out(f"    You say: {said}")
            resp = self.s.client.post(
                f"/api/stories/{story}/turns", json={"user_input": said}
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
        if len(self.provider.calls_for("rpg_adjudication")) != calls + 1:
            raise RuntimeError("the GameMaster's queued proposal was not consumed")
        self.delivered = len(self.s.transcript(story)) > before
        if not refused:
            if not self.delivered and self.deviated:
                self.defaults = False  # an earlier choice may be the cause
            self.check("delivered", self.delivered)
            if not self.delivered:
                why = body["pipeline_error_summary"] if body else "no Turn delivered"
                raise Halt(str(why))
        return body

    def here(self, key: str, what: str) -> bool:
        """True when the runner performs *what*; in browser mode the Owner
        does it in the app first (prompt ``browser-<key>``)."""
        if self.browser:
            self.ask(
                f"browser-{key}", f"In the browser: {what}. Press Enter when done", ""
            )
            return False
        return True

    # -- the story ---------------------------------------------------------

    def run(self) -> None:
        port = self.port
        self.out(f"Store: {self.db}")
        url = f"http://127.0.0.1:{port}"
        if DIST.is_dir():
            self.out(f"Open {url} to watch or play in the built app.")
        else:
            self.out("frontend/dist is absent: terminal play only (see README).")
        self.browser = (
            self.ask(
                "mode",
                "Send player actions from the [t]erminal or the [b]rowser?",
                "t",
            )
            == "b"
        )
        try:
            self.story()
        except Halt as halt:
            # Always a failure (whatever the choices): play.py's exit status
            # and the summary read only ``results``.
            self.results.append(("the story ran to the end", False))
            self.out(f"    Refused: {halt}")
            self.out("    The story cannot continue from here. Run play.py again.")

    def story(self) -> None:
        port = self.port
        with _served(self.db, port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            story, sheet = self.create()
            self.check_fighter_1(story)
            seeded = self.seed_resistance(story, sheet)
            snake = self.snake_fight(story, sheet)
            hp = self.bite(story, sheet, snake)
            if seeded:
                self.repair_grant(story, sheet)
            self.advance(story, hp)
            self.check_fighter_2(story, sheet)
            order = self.ape_fight(story, sheet)
            sidebar = self.s.visible(story)["character"]
            view = _sheet(self.s, story)
        with _served(self.db, port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.restarted(story, sheet, sidebar, view, order)
            repaired = self.repair_maximum(story, sheet)
        with _served(self.db, port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.step("12. Restart again: the repaired maximum survives")
            self.out("    The server restarted. Reload the browser.")
            if self.browser:
                self.ask("browser-reload", "Reload the app; press Enter", "")
            self.reads(story)
            if repaired is not None:
                self.check(
                    "sheet identical after restart", _sheet(self.s, story) == repaired
                )
            sage, sage_sheet, sage_view = self.sage()
        with _served(self.db, port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.sage_restarted(sage, sage_sheet, sage_view)
            self.open_increase(sage, sage_sheet)
        self.step("16. Review the protected and open rows")
        self.out(
            "    python review-15d-m1/m1-integrated-play/priority_rows.py (read-only)"
        )

    def new_story(self, title: str = "Deep", name: str = "Brom") -> str:
        """The RPG story *title* for *name*: created here, or by the Owner
        (prompt ``browser-create``, or ``browser-create-<title>`` for any
        story but the first)."""
        key = "create" if title == "Deep" else f"create-{title.lower()}"
        what = f'Create an RPG story "{title}", character name {name}'
        self.bound = None  # the earlier story's steps are done
        if self.here(key, what):
            resp = self.s.client.post(
                "/api/stories",
                json={"title": title, "mode": "rpg", "character_name": name},
            )
            assert resp.status_code == 201, resp.text
            self.bound = str(resp.json()["story_id"])
            return self.bound
        stories = self.s.client.get("/api/stories").json()["stories"]
        found = [str(x["story_id"]) for x in stories if x["title"] == title]
        if len(found) != 1:
            raise Halt(f"{len(found)} stories titled {title!r}, not one: {found}")
        self.bound = found[0]
        return self.bound

    def world(self, story: str) -> None:
        """Confirm the world, then select the certified Rules Package."""
        s = self.s
        if self.here("confirm-world", "Confirm world, then Use this Rules Package"):
            target = _view(s, story)["world_target"]
            _op(
                s,
                story,
                "confirm-world",
                {"expected_world_revision": target["world_revision"]},
            )
            _op(s, story, "rules-package", {"package_uuid": str(PACKAGE)})
        self.check(
            "world confirmed, the certified Rules Package selected",
            _view(s, story)["selected_package_uuid"] == str(PACKAGE),
        )
        self.out(f"    Story {story}: world confirmed, Rules Package selected.")

    def configure(self, story: str) -> None:
        """Save the playtest's configuration and complete setup."""
        s = self.s
        if self.here(
            "configure",
            "Save configuration (Campaign, Gritty, AI rolls, no GM cheating,"
            " content boundaries: no gore)",
        ):
            resp = s.client.post(
                f"/api/stories/{story}/setup",
                json={
                    "mode": "rpg",
                    **{k: v for k, v in _CONFIG.items() if v is not None},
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
        configured = s.client.get(f"/api/stories/{story}/setup").json()["setup_state"]
        self.check(
            "the playtest's configuration saved",
            all(configured.get(k) == v for k, v in _CONFIG.items()),
        )

    def setup_say(self, story: str, said: str) -> None:
        """One setup message to the GameMaster: sent here, or by the Owner
        in the browser (prompt ``browser-setup``)."""
        if not self.browser:
            self.out(f"    You say: {said}")
            self.s.turn(story, said)
            return
        calls = len(self.provider.calls_for("rpg_setup_writer"))
        question = "Send this in the browser; press Enter when the GameMaster answers"
        while len(self.provider.calls_for("rpg_setup_writer")) == calls:
            self.ask("browser-setup", f"{question} (say: {said})", "")
            question = (
                "No setup message reached the GameMaster yet; send it, then Enter"
            )

    def create(self) -> tuple[str, str]:
        self.step("1. Create: a Dwarf Fighter 1 through GM-led setup")
        s = self.s
        # TEST-ONLY: hosted entitlement on the temp store. 1000 credits barely
        # covered the default story; Owner retries and extra turns need more.
        s.seed_hosted("100000")
        story = self.new_story()
        self.setup_say(
            story, "A mountain hold under siege by things from the deep roads."
        )
        self.world(story)
        sheet = _sheet_id(s, story)
        legal = _dwarf_fighter(LEVEL_1_MAX, resilience=True)
        [walk], [poison] = legal.speeds, legal.damage_responses
        proposals = {
            "1": (
                "maximum 11 Hit Points, no Poison Resistance",
                _dwarf_fighter(11, resilience=False),
                (
                    "hit_points.maximum: maximum 11 is not the 12",
                    "dwarven_resilience grants resistance to poison",
                ),
            ),
            "2": (
                "an invented Swim Speed and Fire Resistance",
                legal.model_copy(
                    update={
                        "speeds": (
                            walk,
                            SpeedGrant(
                                mode=MovementMode.SWIM, feet=30, source=walk.source
                            ),
                        ),
                        "damage_responses": (
                            poison,
                            DamageResponseGrant(
                                damage_type=DamageType.FIRE,
                                response=DamageResponseKind.RESISTANCE,
                                source=poison.source,
                            ),
                        ),
                    }
                ),
                (
                    "swim Speed 30 ft. from character_origins.dwarf/speed is not a "
                    "Speed this source grants",
                    "resistance to fire damage from character_origins.dwarf/"
                    "dwarven_resilience is not a damage response this source grants",
                ),
            ),
            "3": ("the legal sheet (maximum 12, Poison Resistance)", legal, ()),
        }
        n = 0
        while True:
            n += 1
            self.defaults = True
            pick = self.choose(
                f"proposal#{n}",
                "Which sheet should the GameMaster propose? [1] faulty maximum and "
                "omitted grant, [2] invented grants, [3] legal",
                str(min(n, 3)),
                "[123]",
            )
            said, state, faults = proposals[pick]
            # The scripted setup Writer reads the message as this sheet.
            s.provider.push("rpg_setup_writer", _sheet_reply(state))
            self.setup_say(story, f"My Dwarf: {said}.")
            candidate = _view(s, story)["candidate"]
            for problem in candidate["problems"]:
                self.out(f"    Setup names: {problem}")
            named = " | ".join(candidate["problems"])
            for fault in faults:
                self.check(f"named: {fault}", fault in named)
            if faults or self.here("accept", "Accept character"):
                # A faulty sheet's Accept is also sent here: the app's button
                # is disabled, and the server must refuse it all the same.
                accept = s.client.post(
                    f"/api/stories/{story}/rpg/setup/accept-character",
                    json={"expected_candidate_revision": candidate["revision"]},
                )
                self.out(f"    Accept character: {accept.status_code}")
                if faults:
                    self.check("Accept refused (422)", accept.status_code == 422)
                    self.check("nothing stored", _stored(s, sheet) is None)
                    continue
                assert accept.status_code == 200, accept.text
            break
        self.defaults = True
        self.check("character accepted", _stored(s, sheet) is not None)
        self.configure(story)
        created = _stored(s, sheet)
        self.check(
            "bound to the certified release's projection",
            created.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2],
        )
        self.reads(story)
        self.check("maximum 12", created.state.hit_points.maximum == LEVEL_1_MAX)
        return story, sheet

    def check_fighter_1(self, story: str) -> None:
        self.step("2. Athletics check at Fighter 1 (Tactical Mind not yet held)")
        face = int(self.choose("athletics-1-d20", "d20 face for the check", "12", D20))
        self.turn(story, {"rolls": [_athletics()]}, "I climb the broken gate.", [face])
        lines = self.writer()
        self.check(
            "rolled 11 vs DC 15, failure",
            any("rolled 11" in x and "DC 15" in x and "failure" in x for x in lines),
        )

    def seed_resistance(self, story: str, sheet: str) -> bool:
        self.step("3. Legacy sheet: Poison Resistance omitted")
        seed = self.choose(
            "seed-resistance",
            "Seed a legacy sheet omitting Dwarven Resilience's Resistance? [y/n]",
            "y",
            "[yn]",
        )
        if seed != "y":
            self.out("    Not seeded: the Bite meets the recorded Resistance.")
            return False
        _save(self.s, sheet, damage_responses=())  # TEST-ONLY SEEDING
        view = _sheet(self.s, story)
        for problem in view["grant_problems"]:
            self.out(f"    Sheet names: {problem}")
        self.check(
            "sheet names the omitted grant",
            [p["path"] for p in view["grant_problems"]] == ["damage_responses"],
        )
        return True

    def snake_fight(self, story: str, sheet: str) -> str:
        self.step(
            "4. Fight: an Archmage (refused by the old roster) and a Venomous Snake"
        )
        faces = self.choose(
            "initiative-1-d20",
            "d20 faces for Brom, the snake, the Archmage (the snake must act first)",
            "2 20 1",
            rf"{D20} {D20} {D20}",
        )
        snake_new, mage_new = _new("Hiss", SNAKE), _new("Vess", ARCHMAGE)
        refs = [_ref(sheet, "character"), snake_new["subject"], mage_new["subject"]]
        entry = _entry("start_encounter", refs, refs, (snake_new, mage_new))
        self.turn(
            story,
            {"rolls": [entry]},
            "I raise my axe.",
            [int(f) for f in faces.split()],
        )
        self.writer()
        mage = _audits(self.s, story, "start_encounter")[-1]["rolls"][2]
        self.check(
            "Archmage rolls its printed +7 (d20 1 -> 8)",
            (mage["breakdown"], mage["raw_rolls"], mage["total"])
            == ({"initiative_modifier": 7}, [1], 8),
        )
        self.out(f"    Stored order (backend read): {_order(self.s, story)}")
        # The snake entered first, so it is the first admitted newcomer.
        return str(
            _audits(self.s, story, "start_encounter")[-1]["admitted"][0]["subject_id"]
        )

    def bite(self, story: str, sheet: str, snake: str) -> int:
        self.step("5. Formerly silent defense: the snake's Bite")
        hp = self.s.visible(story)["character"]["current_hp"]
        face = int(
            self.choose(
                "bite-d20", "d20 face for the Bite (15 hits; 1 misses)", "15", D20
            )
        )
        body = self.turn(
            story,
            {
                "rolls": [
                    _edge_roll("begin_turn", snake),
                    _bite(snake, sheet),
                    _edge_roll("end_turn", snake),
                ]
            },
            "I brace against the snake.",
            [face],
        )
        self.writer()
        after = self.s.visible(story)["character"]["current_hp"]
        self.out(f"    Hit Points: {hp} -> {after}")
        parts = _audits(self.s, story, "creature_attack")[-1]["damage"]
        self.out(f"    Damage record: {parts}")
        self.check(
            "6 rolled, 5 taken, Resistance (Poison only)",
            [(p["rolled"], p["taken"], p["responses"]) for p in parts]
            == [(6, 5, ["resistance"])],
        )
        self.check("HP 12 -> 7", (hp, after) == (LEVEL_1_MAX, LEVEL_1_MAX - 5))
        if body is not None:
            self.check(
                "the turn's own HP",
                body["visible_state"]["character"]["current_hp"] == after,
            )
        self.defaults = True
        self.out("    The GameMaster ends the fight.")
        self.turn(
            story,
            {
                "rolls": [
                    _edge_roll("end_encounter", sheet, "character") | {"subject": None}
                ]
            },
            "The snake lies still.",
            [],
        )
        self.check("fight ended", _order(self.s, story) is None)
        return int(after)

    def repair_grant(self, story: str, sheet: str) -> None:
        self.step("6. Repair the omitted grant (sheet: Repair)")
        at = _sheet(self.s, story)["sheet_revision"]
        if self.here(
            "repair-grant", "open the sheet, review the repair and confirm it"
        ):
            preview = _post(
                self.s,
                story,
                "repair",
                {"expected_sheet_revision": at, "confirm": False},
            )
            assert preview.status_code == 200, preview.text
            for grant in preview.json()["proposal"]["grants"]:
                self.out(f"    Preview: {grant}")
            self.check(
                "a preview writes nothing", _stored(self.s, sheet).revision == at
            )
            fixed = _post(
                self.s,
                story,
                "repair",
                {"expected_sheet_revision": at, "confirm": True},
            )
            assert fixed.status_code == 200, fixed.text
        view = _sheet(self.s, story)
        self.reads(story)
        self.check("grant problems cleared", view["grant_problems"] == [])
        self.check(
            "Poison Resistance stored",
            [
                (r.damage_type, r.response)
                for r in _stored(self.s, sheet).state.damage_responses
            ]
            == [(DamageType.POISON, DamageResponseKind.RESISTANCE)],
        )

    def advance(self, story: str, hp: int) -> None:
        self.step("7. Advance: the GameMaster awards 300 XP; Level up")
        award = {
            "basis": "challenge",
            "reason": "Held the gate against the deep-road raid",
            "amount": 300,
        }
        self.turn(
            story, {"rolls": [], "experience_award": award}, "We hold the gate.", []
        )
        view = _sheet(self.s, story)
        self.check(
            "level up offered",
            (view["level"], view["advancement_available"]) == (1, True),
        )
        method = self.choose(
            "hp-method",
            "Hit Points at level 2: [fixed] or [rolled]?",
            "fixed",
            "fixed|rolled",
        )
        self.level_2 = {"method": method}
        if method == "rolled":
            face = self.choose(
                "hp-d10", "d10 face for the Hit Point roll", "3", "[1-9]|10"
            )
            self.dice.other = int(face)
            self.level_2["roll"] = int(face)
        at = view["sheet_revision"]
        advance = {
            "expected_sheet_revision": at,
            "class_record_key": "classes.fighter",
            "method": method,
        }
        if self.here(
            "level-up", f"Level up, choose {method} Hit Points, Confirm level"
        ):
            preview = _post(self.s, story, "advance", {**advance, "confirm": False})
            assert preview.status_code == 200, preview.text
            self.check(
                "a preview writes nothing",
                _sheet(self.s, story)["sheet_revision"] == at,
            )
            gained = _post(self.s, story, "advance", {**advance, "confirm": True})
            assert gained.status_code == 200, gained.text
        self.dice.other = 2
        view = _sheet(self.s, story)
        self.reads(story)
        self.check(
            "level 2, maximum 20, no problems",
            (view["level"], view["maximum_hp"], view["problems"])
            == (2, LEVEL_2_MAX, []),
        )
        self.check(
            "current HP unchanged",
            self.s.visible(story)["character"]["current_hp"] == hp,
        )
        again = _post(self.s, story, "advance", {**advance, "confirm": True})
        code = again.json().get("error_code")
        self.out(f"    The same confirm again: {again.status_code} {code}")
        self.check("stale confirm refused (409)", again.status_code == 409)
        fresh = _post(
            self.s,
            story,
            "advance",
            {
                **advance,
                "expected_sheet_revision": view["sheet_revision"],
                "confirm": True,
            },
        )
        detail = fresh.json().get("detail")
        self.out(f"    At the fresh revision: {fresh.status_code} {detail}")
        self.check("300 XP does not reach level 3 (422)", fresh.status_code == 422)

    def _second_wind(self, sheet: str) -> int:
        """Second Wind uses expended, read from the store (Tactical Mind's)."""
        counters = _stored(self.s, sheet).state.usage_counters or ()
        return next(
            c.expended
            for c in counters
            if c.counter_id == "classes.fighter:second_wind"
        )

    def check_fighter_2(self, story: str, sheet: str) -> None:
        # M1 (C25-C27) refused this check naming Tactical Mind, before any
        # die (the Runs below record it). Since C28 it plays: offered on the
        # failure, after the d20 (#231 M2, ``pipeline/rpg/tactical.py``).
        self.step("8. The same Athletics check at Fighter 2: Tactical Mind offered")
        face = int(
            self.choose(
                "tactical-d10",
                "d10 face for Tactical Mind (4 turns 11 into 15, DC 15)",
                "4",
                "[1-9]|10",
            )
        )
        sheet_before = _sheet(self.s, story)
        used = self._second_wind(sheet)
        dice = len(self.thrown)
        self.turn(
            story, {"rolls": [_athletics()]}, "I climb the broken gate again.", [12]
        )
        resp = self.s.client.get(f"/api/stories/{story}/rpg/pending-interaction")
        assert resp.status_code == 200, resp.text
        asked = (resp.json().get("interaction") or {}).get("pending_decision") or {}
        prompt = str(asked.get("prompt"))
        self.out(f"    Asked: {prompt}")
        self.check(
            "the d20 alone thrown before the answer", self.thrown[dice:] == ["1d20"]
        )
        self.check(
            "Tactical Mind offered, never the total or the DC",
            "Tactical Mind" in prompt and "11" not in prompt and "15" not in prompt,
        )
        self.check(
            "sheet unchanged before the answer", _sheet(self.s, story) == sheet_before
        )
        self.dice.other = face
        if self.here("tactical-mind", "in the roll panel, choose Use Tactical Mind"):
            options = {o["option_id"]: o for o in asked.get("options", ())}
            pick = self.choose(
                "tactical-mind", f"{prompt} [use] or [keep]?", "use", "use|keep"
            )
            resp = self.s.client.post(
                f"/api/stories/{story}/rpg/decisions",
                json={
                    "decision_request_id": asked.get("decision_request_id"),
                    "expected_decision_revision": asked.get("decision_revision"),
                    "option_id": options[pick]["option_id"],
                },
            )
            assert resp.status_code == 200, resp.text
            ready = resp.json()
            self.check(
                "ready for narration",
                ready["interaction_phase"] == "ready_for_narration",
            )
            seq = ready["sequence_id"]
            resp = self.s.client.post(
                f"/api/stories/{story}/rpg/sequences/{seq}/resume"
            )
            assert resp.status_code == 200, resp.text
            if resp.json()["disposition"] != "delivered":
                raise Halt(str(resp.json()["pipeline_error_summary"]))
        self.dice.other = 2
        lines = self.writer()
        [record] = [
            a["tactical_mind"]
            for a in _audits(self.s, story, "difficulty_check")[-1:]
            if "tactical_mind" in a
        ] or [{}]
        self.out(f"    Tactical Mind record: {record}")
        if record.get("choice") != "use":
            self.defaults = False  # the Owner kept the roll in the app
        self.check(
            "the d10 thrown on the answer", self.thrown[dice:] == ["1d20", "1d10"]
        )
        self.check(
            "11 + 4 = 15 meets DC 15, chosen by the player",
            (
                record.get("total_before"),
                record.get("bonus"),
                record.get("total_after"),
                record.get("dc"),
                record.get("chosen_by"),
            )
            == (11, 4, 15, 15, "decision"),
        )
        self.check(
            "Writer: rolled 15 vs DC 15, success",
            any("rolled 15" in x and "DC 15" in x and "success" in x for x in lines),
        )
        self.check(
            "one Second Wind use expended (stored)",
            record.get("use_expended") is True and self._second_wind(sheet) == used + 1,
        )

    def ape_fight(self, story: str, sheet: str) -> list[tuple[str, int]] | None:
        self.step("9. Fighter 2 fights a Giant Ape (also refused by the old roster)")
        faces = self.choose(
            "initiative-2-d20", "d20 faces for Brom, the ape", "11 9", rf"{D20} {D20}"
        )
        ape_new = _new("Grak", APE)
        refs = [_ref(sheet, "character"), ape_new["subject"]]
        self.turn(
            story,
            {"rolls": [_entry("start_encounter", refs, refs, (ape_new,))]},
            "I face the ape.",
            [int(f) for f in faces.split()],
        )
        self.writer()
        brom, ape = _audits(self.s, story, "start_encounter")[-1]["rolls"]
        self.check(
            "Brom 11 + 2 = 13 (Dexterity)",
            (brom["total"], brom["breakdown"]) == (13, {"dexterity_modifier": 2}),
        )
        self.check(
            "ape 9 + 5 = 14 (printed)",
            (ape["total"], ape["breakdown"]) == (14, {"initiative_modifier": 5}),
        )
        order = _order(self.s, story)
        self.out(f"    Stored order (backend read): {order}")
        return order

    def restarted(
        self,
        story: str,
        sheet: str,
        sidebar: dict[str, Any],
        view: dict[str, Any],
        order: list[tuple[str, int]] | None,
    ) -> None:
        self.step("10. Restart the server; reload; end the fight")
        self.out("    The server restarted over the same store. Reload the browser.")
        if self.browser:
            self.ask("browser-reload", "Reload the app; press Enter", "")
        self.reads(story)
        self.check("same sidebar", self.s.visible(story)["character"] == sidebar)
        self.check("same sheet", _sheet(self.s, story) == view)
        self.check("the fight survived the restart", _order(self.s, story) == order)
        self.turn(
            story,
            {
                "rolls": [
                    _edge_roll("end_encounter", sheet, "character") | {"subject": None}
                ]
            },
            "The ape flees.",
            [],
        )
        self.check(
            "play continues: the fight ends",
            self.delivered and _order(self.s, story) is None,
        )

    def repair_maximum(self, story: str, sheet: str) -> dict[str, Any] | None:
        self.step("11. Legacy sheet: maximum 30 with no Hit Point evidence")
        if (
            self.choose(
                "seed-maximum",
                "Seed a legacy maximum of 30 with no evidence? [y/n]",
                "y",
                "[yn]",
            )
            != "y"
        ):
            return None
        hp = _stored(self.s, sheet).state.hit_points
        _save(
            self.s,
            sheet,
            hit_point_gains=None,
            hit_points=hp.model_copy(update={"maximum": 30}),
        )  # TEST-ONLY SEEDING
        view = _sheet(self.s, story)
        self.reads(story)
        self.check(
            "named, asking for levels 1 and 2",
            bool(view["problems"]) and [a["level"] for a in view["asks"]] == [1, 2],
        )
        at = view["sheet_revision"]
        # The evidence is what step 7 actually did; only "fixed" gives 20.
        level_2 = self.level_2
        if level_2 != {"method": "fixed"}:
            self.defaults = False
        body = {
            "expected_sheet_revision": at,
            "hit_point_evidence": [{"method": "level_1"}, level_2],
        }
        said = " ".join(str(v) for v in level_2.values())
        if self.here(
            "repair-maximum",
            "Reload the app (the seed changed the sheet behind the page); Repair:"
            f" level 1 maximum, level 2 {said}; review; confirm",
        ):
            preview = _post(self.s, story, "repair", {**body, "confirm": False})
            assert preview.status_code == 200, preview.text
            proposal = preview.json()["proposal"]
            span = f"{proposal['maximum_from']} -> {proposal['maximum_to']}"
            self.out(f"    Preview: maximum {span}")
            self.check(
                "preview 30 -> 20, nothing written",
                (
                    proposal["maximum_from"],
                    proposal["maximum_to"],
                    _stored(self.s, sheet).revision,
                )
                == (30, LEVEL_2_MAX, at),
            )
            fixed = _post(self.s, story, "repair", {**body, "confirm": True})
            assert fixed.status_code == 200, fixed.text
        view = _sheet(self.s, story)
        self.reads(story)
        self.check(
            "maximum 20, no problems",
            (view["maximum_hp"], view["problems"]) == (LEVEL_2_MAX, []),
        )
        self.check(
            "evidence stored (level 1, fixed)",
            _stored(self.s, sheet).state.hit_point_gains == (LEVEL_1, FIXED),
        )
        return view

    def gm_says(self, story: str) -> str:
        """The setup GameMaster's last reply, as the transcript shows it."""
        text = str(self.s.transcript(story)[-1]["assistant_output"])
        self.out(f"    GameMaster: {text}")
        return text

    def sage(self) -> tuple[str, str, dict[str, Any]]:
        self.step(
            "13. A second character: a Sage Wizard 1 through the GM-led"
            " conversation; you choose the background's ability score increase"
        )
        s = self.s
        index = real_index()
        story = self.new_story("Sage", "Ilse")
        self.setup_say(story, "A drowned library city where the tides keep secrets.")
        self.world(story)
        sheet = _sheet_id(s, story)
        # From here the scripted GameMaster builds the sheet only from what
        # the player says (scripts/e2e_gm_led.py); code still judges it.
        s.provider.responders["rpg_setup_writer"] = responder(index)
        for said in _said(_WITHOUT):
            self.setup_say(story, said)
        asked = self.gm_says(story)
        self.check(
            "the GameMaster asks for the increase; nothing proposed",
            "background increase" in asked and _view(s, story)["candidate"] is None,
        )
        bad = self.choose(
            "sage-bad-increase",
            "State an increase the Sage does not offer (it lists Constitution,"
            " Intelligence and Wisdom)",
            "+2 strength and +1 wisdom",
            r"[^.;\n]+",
        )
        self.setup_say(story, f"Background increase: {bad}.")
        asked = self.gm_says(story)
        self.check(
            "asked again with the Sage's options; nothing proposed",
            "choose one of:" in asked and _view(s, story)["candidate"] is None,
        )
        # A GameMaster that records the off-list pick anyway: production
        # setup must name it and refuse Accept. The composed sheet with the
        # default increase, its Intelligence entry moved to Strength.
        full, _ = compose(_STATED, index)
        assert full is not None
        moved = [
            (
                a | {"ability": AbilityScore.STRENGTH.value}
                if a["ability"] == AbilityScore.INTELLIGENCE.value
                else a
            )
            for a in full["ability_adjustments"]
        ]
        s.provider.push(
            "rpg_setup_writer", _reply({**full, "ability_adjustments": moved})
        )
        self.defaults = True  # a fixed proposal, whatever was said above
        self.out("    The GameMaster records +2 Strength from the Sage anyway.")
        self.setup_say(story, "Record the increase as I said.")
        candidate = _view(s, story)["candidate"]
        for problem in candidate["problems"]:
            self.out(f"    Setup names: {problem}")
        self.check(
            "named at ability_adjustments",
            any("at ability_adjustments" in p for p in candidate["problems"]),
        )
        # The app's button is disabled; the server must refuse it all the same.
        accept = s.client.post(
            f"/api/stories/{story}/rpg/setup/accept-character",
            json={"expected_candidate_revision": candidate["revision"]},
        )
        self.out(f"    Accept character: {accept.status_code}")
        self.check("Accept refused (422)", accept.status_code == 422)
        self.check("nothing stored", _stored(s, sheet) is None)
        self.defaults = True
        while True:
            pick = self.choose(
                "sage-increase",
                "Your background increase (+2 to one and +1 to another, or +1 to"
                " all three, of Constitution, Intelligence and Wisdom; in the"
                " browser, type the same increase you answer here)",
                "+2 constitution and +1 intelligence",
                r"[^.;\n]+",
            )
            self.setup_say(story, f"Background increase: {pick}.")
            candidate = _view(s, story)["candidate"]
            if candidate is not None and not candidate["problems"]:
                break
            self.gm_says(story)
            self.out("    No legal proposal yet; state the increase again.")
        self.gm_says(story)
        self.sage_default = self.defaults  # the expected maximum is the default's
        self.defaults = True  # any legal pick is accepted and plays
        if self.here("accept", "Accept character"):
            _op(
                s,
                story,
                "accept-character",
                {"expected_candidate_revision": candidate["revision"]},
            )
        created = _stored(s, sheet)
        self.check("character accepted", created is not None)
        self.defaults = self.sage_default
        self.check(
            "stored: the pick from the Sage, maximum 8 (d6 + Constitution 15's +2)",
            created is not None
            and created.state.hit_points.maximum == 8
            and {
                (a.ability, a.amount, a.source.record_key)
                for a in created.state.ability_adjustments or ()
            }
            == {
                (AbilityScore.CONSTITUTION, 2, SAGE),
                (AbilityScore.INTELLIGENCE, 1, SAGE),
            },
        )
        self.defaults = True
        self.configure(story)
        self.reads(story)
        view = _sheet(s, story)
        self.check(
            "sheet: Wizard 1, no problems",
            (view["level"], view["problems"]) == (1, []),
        )
        self.defaults = self.sage_default
        self.check("sheet: maximum 8", view["maximum_hp"] == 8)
        return story, sheet, view

    def sage_restarted(self, story: str, sheet: str, view: dict[str, Any]) -> None:
        self.step("14. Restart: the second character's derived maximum survives")
        self.out("    The server restarted. Reload the browser and open Sage.")
        if self.browser:
            self.ask(
                "browser-reload-sage",
                'Reload the app and open the story "Sage"; press Enter',
                "",
            )
        self.reads(story)
        self.check("sheet identical after restart", _sheet(self.s, story) == view)
        stored = _stored(self.s, sheet).state
        self.defaults = self.sage_default
        self.check(
            "stored: maximum 8, Constitution 13 + 2 from the Sage",
            (stored.hit_points.maximum, stored.ability_scores.constitution) == (8, 13)
            and (AbilityScore.CONSTITUTION, 2)
            in {(a.ability, a.amount) for a in stored.ability_adjustments or ()},
        )

    def open_increase(self, story: str, sheet: str) -> None:
        self.step(
            "15. Legacy sheet: the Sage's increase unrecorded; play refuses what"
            " it may raise; pick it on the sheet"
        )
        if (
            self.choose(
                "seed-increase",
                "Seed a legacy sheet with the Sage's increase unrecorded? [y/n]",
                "y",
                "[yn]",
            )
            != "y"
        ):
            return
        _save(self.s, sheet, ability_adjustments=())  # TEST-ONLY SEEDING
        self.reads(story)
        view = _sheet(self.s, story)
        [choice] = [
            c for c in view["grant_choices"] if c["kind"] == "ability score increase"
        ] or [None]
        self.check(
            "the sheet offers the Sage's increase",
            choice is not None and choice["source"].startswith(SAGE),
        )
        if choice is None:
            return
        for option in choice["options"]:
            self.out(f"    Sheet offers: {option['label']}")
        dice = len(self.thrown)
        body = self.turn(
            story,
            {"rolls": [_lore("intelligence", "investigation")]},
            "I search the shelves for the drowned index.",
            [12],
            refused=True,
        )
        if body is not None:
            self.out(f"    Refused: {body['pipeline_error_summary']}")
            self.check(
                "refused, naming the choice to make on the sheet",
                body["disposition"] == "pipeline_error"
                and SAGE in str(body["pipeline_error_summary"])
                and "make the choice on the sheet first"
                in str(body["pipeline_error_summary"]),
            )
        self.check("no Turn", not self.delivered)
        self.check("no die thrown", len(self.thrown) == dice)
        self.check("sheet unchanged", _sheet(self.s, story) == view)
        self.out("    Control: Charisma, which the Sage's increase cannot raise.")
        self.turn(
            story,
            {"rolls": [_lore("charisma", "persuasion")]},
            "I talk the archivist into letting me in.",
            [12],
        )
        self.writer()
        self.check("a die thrown", len(self.thrown) == dice + 1)
        labels = {o["label"]: o["key"] for o in choice["options"]}
        label = self.choose(
            "repair-increase",
            "Which increase does the sheet record? In the browser, tick the"
            " same one. (" + "; ".join(labels) + ")",
            "+2 Constitution and +1 Intelligence",
            "|".join(re.escape(x) for x in labels),
        )
        hp = self.s.visible(story)["character"]["current_hp"]
        at = view["sheet_revision"]
        repair = {"expected_sheet_revision": at, "choose": [labels[label]]}
        if self.here(
            "repair-increase",
            f"on the sheet, tick {label} under {choice['source']}, then Review"
            " sheet changes, Confirm repair",
        ):
            preview = _post(self.s, story, "repair", {**repair, "confirm": False})
            assert preview.status_code == 200, preview.text
            self.out(f"    Preview: {preview.json()['proposal']}")
            self.check(
                "a preview writes nothing", _stored(self.s, sheet).revision == at
            )
            fixed = _post(self.s, story, "repair", {**repair, "confirm": True})
            assert fixed.status_code == 200, fixed.text
        self.reads(story)
        after = _sheet(self.s, story)
        increase_default = self.defaults
        self.defaults = True
        self.check(
            "no increase left to choose, no problems",
            not [
                c
                for c in after["grant_choices"]
                if c["kind"] == "ability score increase"
            ]
            and after["problems"] == [],
        )
        self.check(
            "current HP unchanged",
            self.s.visible(story)["character"]["current_hp"] == hp,
        )
        self.defaults = increase_default
        self.check("maximum 8", after["maximum_hp"] == 8)
        self.defaults = True
        self.turn(
            story,
            {"rolls": [_lore("intelligence", "investigation")]},
            "I search the shelves again.",
            [12],
        )
        lines = self.writer()
        self.defaults = increase_default
        self.check(
            "it plays with Intelligence 16 (+3): rolled 15 vs DC 10",
            any("rolled 15" in x and "DC 10" in x for x in lines),
        )


def run(
    store: Path, ask: Ask, out: Out, work: Path, port: int | None = None
) -> Playtest:
    """Play the M1 story on a copy of the published *store* in the empty
    directory *work* (the caller disposes of it). Everything else this
    changes (environment, dice, keyring, provider transport) is restored on
    return."""
    afterworlds_file = Path(afterworlds.__file__).resolve()
    if not afterworlds_file.is_relative_to(ROOT):
        raise RuntimeError(f"afterworlds imported from {afterworlds_file}, not {ROOT}")
    db = work / "store.db"
    shutil.copyfile(store, db)
    mp = pytest.MonkeyPatch()
    previous = keyring.get_keyring()
    game = Playtest(db, port or _free_port(), ask, out)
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
    out(f"Certified release: projection {CERTIFIED_RELEASE[2]}")
    out(f"Checks: {passed} passed, {len(failed)} failed, {unchecked} not checked.")
    for label in failed:
        out(f"  FAILED: {label}")
    return game
