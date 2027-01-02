"""CRD Issue 15d (#231) M2 alternate party route: "M2 Vale".

The complementary party to the owner route's "M2 Ford" (Fighter, Rogue,
Barbarian), played in one story on the selected release by the same
runner (``m2_owner_play.Route``: the real app over HTTP, the scripted
GameMaster, backend dice for companions and foes only):

* C1: the hero Sorrel (Wood Elf Sage Monk 1) through GM-led setup. The
  Sojourner makes the Wood Elf lineage choice (``origin-choice``) and the
  base Armor Class choice at Accept (Unarmored Defense). The GameMaster then
  binds Tova (Dwarf Acolyte Paladin 1) and Kesh (Dragonborn Soldier Ranger 1)
  in delivered Turns.
* E1: the ford ambush. Sorrel's Unarmed Strikes with Martial Arts' Bonus
  Action strike, Tova's longsword, Kesh's longbow with arrows. A goblin hurts
  Sorrel, and **Tova's Lay on Hands heals him before the party's first
  rest** (the GameMaster's choices).
* SR1, X1 (Sorrel's Acrobatics; Kesh's Stealth), E2, LR1 (the Lay on Hands
  pool restored), E3, E4, Q1, E5: earned XP to 315. Then A2: Sorrel's
  level 2 on the sheet, and the GameMaster's for Tova (Defense) and Kesh
  (Archery, Deft Explorer).
* RS1: a restart over the same store, then play continues.

With ``extended`` the same story plays owner-route.md's ledger (E6-E23, the
same foes and XP totals) to level 5, through the runner's own level-ups and
restarts. On the way it plays:

* Sorrel's Flurry of Blows, Deflect Attacks, Open Hand topple and Stunning
  Strike;
* Tova's Sacred Weapon;
* Kesh's Colossus Slayer;
* Extra Attack for all three.

Casting stays M3: no spell is cast, and Hunter's Mark, Divine Smite and the
species spells go unused. This is not M2 acceptance.
"""

from __future__ import annotations

import contextlib
import json
from typing import Any
from uuid import UUID

from afterworlds.pipeline.rpg import recovery
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import holdings
from afterworlds.services.dnd5e_state.authority import (
    authority_index,
    current_binding,
)
from scripts.scripted_provider import Reply
from tests.api._spine import Spine
from tests.ingestion.mechanical import m2_alt_sheets as alt
from tests.ingestion.mechanical import m2_owner_play as base
from tests.ingestion.mechanical.m1_owner_play import Halt, _served, _sheet_reply
from tests.ingestion.mechanical.m2_owner_play import (
    ATTACK,
    FIGHTS,
    GRASP,
    HOUR,
    LATER,
    LIGHT,
    SLEPT,
    Route,
    _check,
    _creature_attack,
    _outfit,
    _rest,
    choice_question,
    level_features,
)
from tests.ingestion.mechanical.test_m1_playtest_on_published_release import (
    PACKAGE,
    _edge_roll,
    _op,
    _ref,
    _sheet_id,
    _stored,
    _view,
)

TITLE = "M2 Vale"
HERO = "Sorrel"
MEMBER = {"Sorrel": "M", "Tova": "P", "Kesh": "N"}
#: What each member wears or wields (record-key suffixes of its holdings).
WIELDS = {
    "Sorrel": ("quarterstaff",),
    "Tova": ("chain_mail", "shield", "longsword"),
    "Kesh": ("studded_leather_armor", "longbow"),
}
LONGSWORD = "equipment.weapons.longsword"
SHIELD = "equipment.armor.shield"
LONGBOW = "equipment.weapons.longbow"
SCIMITAR = "equipment.weapons.scimitar"
#: Kesh holds 20 arrows and C31 does not execute recovering half after a
#: fight (capability.py: "the source rule is kept, not executed"), so Kesh
#: looses the longbow on the first turn of these encounters only, where its
#: witnesses are (the arrow spent, Archery's +2 from level 2, Colossus
#: Slayer, Extra Attack), and otherwise strikes with the held scimitar.
BOW_AT = ("E1", "E6", "E10", "E23")
#: Foes that strike a member once on their first standing turn. E1's goblin
#: hurts Sorrel, so Tova's Lay on Hands has a use before the first rest.
#: Later strikes meet Deflect Attacks (Monk 3+) and Defense (Tova 2+).
STRIKES = {
    "E1": (("Goblin C", HERO),),
    "E2": (("Goblin F", "Tova"),),
    "E10": (("Owlbear", HERO),),
    "E13": (("Owlbear", "Kesh"),),
    "E18": (("Ogre A", "Tova"),),
    "E23": (("Hobgoblin", HERO),),
}
#: Optional class features, each at its first legal turn in the encounter:
#: E1 is Martial Arts' bonus strike and Lay on Hands before any rest (F1);
#: level 2 (E6) is Flurry of Blows; level 3 (E10) is the Open Hand topple,
#: Sacred Weapon and Colossus Slayer; level 5 (E23) is Stunning Strike.
EVENTS = {
    "E1": ("martial_arts", "lay_on_hands"),
    "E6": ("flurry",),
    "E10": ("topple", "sacred", "colossus"),
    "E23": ("stun",),
}
#: Upper bounds on one hit's damage with the route's dice (the player's
#: highest faces; backend damage dice show 2): an Unarmed Strike (Martial
#: Arts d8 + Dexterity 3 at most), the longsword and the longbow (2 + 3,
#: Colossus Slayer's 2). A further attack never names a foe already down.
BOUND = {"unarmed": 12, "longsword": 8, "longbow": 8}
DEFLECT = "classes.monk.deflect_attacks"
#: The rest options a member may be offered. A finish answering none is
#: refused ("offers the character no optional change"), so it is retried
#: without ``rest_options``.
NO_OPTION = "offers the character no optional change"


class Vale(Route):
    title = TITLE
    hero_name = HERO
    hero_class = "classes.monk"
    companion_names = ("Tova", "Kesh")
    cast_ids = MEMBER
    strikes = STRIKES
    vector = staticmethod(alt.vector)
    level_five_kinds = ("extra", "tova_extra", "kesh_extra")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._first_rest_done = False
        self._sacred_at = -1
        self._bowed: set[str] = set()

    # -- the player's and the GameMaster's defaults ------------------------

    def _default_choice(self, options: dict[str, dict[str, Any]]) -> str:
        """The player takes Deflect Attacks when offered (a Monk's Reaction,
        the player's choice); otherwise the runner's default (decline)."""
        for i, o in options.items():
            if str(o["option_id"]) == f"take:{DEFLECT}":
                return i
        return super()._default_choice(options)

    def _companion_choice(self, texts: list[str]) -> Reply:
        """As the base GameMaster, except for an amount: the most the choice
        offers (Lay on Hands' Hit Points from the pool)."""
        question = choice_question(texts)
        ids = [str(o["option_id"]) for o in question["options"]]
        if ids and all(i.isdigit() for i in ids):
            pick = max(ids, key=int)
            self.out(
                f"    The GameMaster decides for a companion: {question.get('prompt')}"
                f" -> {pick}"
            )
            return Reply(tool_input={"option_id": pick, "basis": "as she would"})
        return super()._companion_choice(texts)

    def _plan(self, name: str, level: int) -> dict[str, Any]:
        """The vector's level, with the further picks the route wants the
        GameMaster to make from the offer: the Fighting Style at its level,
        Deft Explorer's Expertise at 2 and Colossus Slayer at Hunter 3."""
        plan = dict(super()._plan(name, level))
        v = self.vector(self.cast_ids[name])
        style = v.get("fighting_style") or {}
        want: list[str] = []
        if style.get("level") == level:
            want.append(style["key"])
        if level == 2:
            want += v["skills"].get("deft_explorer", [])
        if level == 3 and v["class_key"] == "classes.ranger":
            want.append("colossus_slayer")
        plan["want"] = want
        return plan

    # -- the story ---------------------------------------------------------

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
            fight("E2")
            self.night(story, "LR1", {HERO: sheet, **party})
            fight("E3")
            fight("E4")
            self.level_offer(story)
            fight("E5")
            self.level_two(story, sheet, party)
            kept = self.snapshot(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.reload(story, sheet, party, kept)
            if not self.extended:
                return
            pending = self.to_level_five(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.level_five(story, sheet, party, pending)
            kept = self.snapshot(story, sheet, party)
        with _served(self.db, self.port) as client:
            self.s = Spine(client, self.provider)  # type: ignore[arg-type]
            self.reload_at_five(story, sheet, party, kept)

    def create(self) -> tuple[str, str]:
        self.step(f"C1. Create the hero: {HERO}, Wood Elf Sage Monk 1")
        s = self.s
        s.seed_hosted("100000")  # TEST-ONLY: hosted entitlement on the temp store
        self.bound = None
        if self.here("create", f'Create an RPG story "{TITLE}", character {HERO}'):
            resp = s.client.post(
                "/api/stories",
                json={"title": TITLE, "mode": "rpg", "character_name": HERO},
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
        self.setup_say(story, "A wooded vale above the river; goblins in the pines.")
        self.world(story)
        sheet = _sheet_id(s, story)
        now = base.datetime.now(base.UTC).isoformat()
        with s.session_factory() as session:
            index = authority_index(
                session, current_binding(session, PACKAGE, now=now), now=now
            )
        state, choice, judged = _outfit(
            index,
            HERO,
            "M",
            WIELDS[HERO],
            sheet=alt.hero_sheet,
            options=alt.equipment_options("M"),
        )
        reply = _sheet_reply(state)
        reply.tool_input["result"]["starting_equipment"] = choice
        s.provider.push("rpg_setup_writer", reply)
        self.out(
            f"    You choose {choice['options']}; {len(judged.grants)} holdings,"
            f" {dict(state.currency or {})} in coin"
        )
        self.setup_say(story, f"{HERO}: a Wood Elf Sage Monk.")
        candidate = _view(s, story)["candidate"]
        if candidate is None:
            raise Halt(f'no character proposed in "{TITLE}" (sent to another story?)')
        for problem in candidate["problems"]:
            self.out(f"    Setup names: {problem}")
        self.origin(story, alt.vector("M")["species"].get("choices", {}))
        candidate = _view(s, story)["candidate"]
        self.check("setup names no problem", candidate["problems"] == [])
        offered = list(candidate.get("base_armor_class_options") or [])
        self.out(f"    Base Armor Class offered at Accept: {offered}")
        self.check(
            "Accept offers Unarmored Defense against the ordinary base",
            "monk_unarmored_defense" in offered and "default" in offered,
        )
        base_ac = self.choose(
            "base-ac",
            f"{HERO}'s base Armor Class: " + " or ".join(f"[{o}]" for o in offered),
            "monk_unarmored_defense",
            "|".join(offered) or "default",
        )
        if self.here("accept", f"Accept character with base AC {base_ac}"):
            _op(
                s,
                story,
                "accept-character",
                {
                    "expected_candidate_revision": candidate["revision"],
                    "base_armor_class": base_ac,
                },
            )
        self.check("character accepted", _stored(s, sheet) is not None)
        with s.session_factory() as session:
            held = holdings.items_held_by(
                session, holdings.Holder(holdings.HolderKind.CHARACTER, UUID(sheet))
            )
        self.check(
            f"{HERO} holds the {len(judged.grants)} chosen items (backend read)",
            len(held) == len(judged.grants),
        )
        if self.here(
            "configure",
            "Save configuration (Campaign, Gritty, Player rolls, no GM cheating,"
            " content boundaries: no gore)",
        ):
            resp = s.client.post(
                f"/api/stories/{story}/setup",
                json={
                    "mode": "rpg",
                    **{k: v for k, v in base.CONFIG.items() if v is not None},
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
        created = _stored(s, sheet)
        self.check(
            "bound to the selected release's projection",
            created.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2],
        )
        self.reads(story)
        state = created.state
        self.check(
            f"maximum {alt.level_1_maximum('M')} (the build's)",
            state.hit_points.maximum == alt.level_1_maximum("M"),
        )
        self.check(
            f"{HERO}'s base AC is the chosen {base_ac} (stored sheet)",
            state.base_armor_class is not None
            and (
                (state.base_armor_class.source is None and base_ac == "default")
                or (
                    state.base_armor_class.source is not None
                    and state.base_armor_class.source.record_key
                    == "classes.monk.unarmored_defense"
                )
            ),
        )
        return story, sheet

    def origin(self, story: str, wanted: dict[str, str]) -> None:
        """The Sojourner's own origin picks (setup's ``origin-choice``): each
        open choice the candidate lists, the build's value by default."""
        for n in range(4):
            candidate = _view(self.s, story)["candidate"]
            open_ = candidate.get("origin_choices") or []
            if not open_:
                return
            choice = open_[0]
            labels = {o["label"]: o["key"] for o in choice["options"]}
            want = [k for k in labels.values() if any(v in k for v in wanted.values())]
            label = self._one_of(
                f"origin-{n}",
                f"{choice['source']} ({choice['kind']})",
                list(labels),
                [next((lb for lb, k in labels.items() if k in want), "")],
            )
            if self.here(f"origin-{n}", f"Choose {label} for {choice['source']}"):
                _op(
                    self.s,
                    story,
                    "origin-choice",
                    {
                        "expected_candidate_revision": candidate["revision"],
                        "choose": [labels[label]],
                    },
                )
            self.check(
                f"origin choice made: {label}",
                not any(
                    c["source"] == choice["source"]
                    for c in _view(self.s, story)["candidate"].get("origin_choices")
                    or []
                ),
            )
        raise Halt("origin choices still open after four picks")

    def _bind_proposal(self, index: Any, name: str) -> dict[str, Any]:
        member = MEMBER[name]
        state, choice, judged = _outfit(
            index,
            name,
            member,
            WIELDS[name],
            sheet=alt.sheet,
            options=alt.equipment_options(member),
        )
        proposal = {
            "rolls": [],
            "companion_bind": {
                "name": name,
                "sheet": state.model_dump(mode="json"),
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
                "reason": f"{name} joins {HERO} in the vale",
            },
        }
        return self._bound(proposal)

    def bind(self, story: str) -> dict[str, str]:
        self.step("C1. The GameMaster binds Tova (Paladin 1) and Kesh (Ranger 1)")
        binding = _stored(self.s, _sheet_id(self.s, story)).binding
        with self.s.session_factory() as session:
            index = authority_index(
                session, binding, now=base.datetime.now(base.UTC).isoformat()
            )
        for name in self.companion_names:
            self.must(
                f"bind-{name.lower()}",
                story,
                self._bind_proposal(index, name),
                f"{name} joins us in the vale.",
            )
            self.writer()
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(story))
        party = {v.label: str(k) for k, v in found.items()}
        self.out(f"    Open companions (backend read): {sorted(party)}")
        self.check("Tova and Kesh bound", sorted(party) == ["Kesh", "Tova"])
        if sorted(party) != ["Kesh", "Tova"]:
            raise Halt("the party is not bound")
        for name in self.companion_names:
            state = _stored(self.s, party[name]).state
            hp = state.hit_points.maximum
            maximum = alt.level_1_maximum(MEMBER[name])
            self.check(f"{name}: maximum {maximum} (the build's)", hp == maximum)
            self.wears(name, party[name], WIELDS[name])
        pool = self._pool(party["Tova"])
        self.out(f"    Tova's Lay on Hands pool at bind (backend read): {pool}")
        self.check(
            "Tova's Lay on Hands pool is recorded full at bind (5, none spent)",
            pool == (5, 0),
        )
        return party

    # -- fights ------------------------------------------------------------

    def _pool(self, who: str) -> tuple[int, int] | None:
        for c in _stored(self.s, who).state.usage_counters or ():
            if c.counter_id == recovery.LAY_ON_HANDS_COUNTER:
                return int(c.maximum), int(c.expended)
        return None

    def _punch(self, target: str, **facts: Any) -> dict[str, Any]:
        """The hero's Unarmed Strike (the damage option), no weapon in hand."""
        return {
            "check_label": "Unarmed Strike",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "weapon_attack",
            "weapon_attack": {
                "weapon_item_id": None,
                "unarmed_strike": "damage_option",
                "target": _ref(target),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {"held": [], "free_hands": 2},
                # Dexterous Attacks: the attacker's choice, stated.
                "ability": "dexterity",
                "target_is_enemy": True,
                # The GameMaster's aura statement: no save aura in the scene.
                "auras_in_range": [],
                **facts,
            },
        }

    def _sword(self, who: str, target: str, **facts: Any) -> dict[str, Any]:
        roll = self._swing(who, LONGSWORD, target, 1, True)
        shield = self._held(who, "character", SHIELD)
        sword = roll["weapon_attack"]["weapon_item_id"]
        roll["weapon_attack"]["hands"] = {
            "held": [{"item_id": sword, "hands": 1}, {"item_id": shield, "hands": 1}],
            "free_hands": 0,
        }
        roll["weapon_attack"].update(facts)
        return roll

    def _shot(self, who: str, target: str) -> dict[str, Any]:
        roll = self._swing(who, LONGBOW, target, 2, True)
        arrows = next(
            i
            for i in self._items(who)
            if i.record_key.endswith("arrows") and (i.quantity or 0) > 0
        )
        roll["weapon_attack"].update(
            range="within_normal_range",
            hostiles_within_5_feet=[],
            # The GameMaster's fact: Kesh shoots from beyond 5 feet (a Prone
            # target's attacks-against rule turns on it).
            target_within_5_feet=False,
            ammunition_item_id=str(arrows.item_id),
        )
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
        """Every combatant's turn in order until no foe stands: Sorrel's
        Unarmed Strikes (your dice), Tova's longsword and Kesh's longbow
        (backend dice), each of *strikes* once, the other foes holding.
        *eid*'s ``EVENTS`` are played at their first legal turn."""
        key = eid.lower()
        events = set(EVENTS.get(eid, ()))
        tova, kesh = party["Tova"], party["Kesh"]
        opening: list[dict[str, Any]] = []
        self._captains = [f for n, f in foes.items() if n.startswith("Captain")]
        for turn in range(1, 201):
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
                self.check("the fight ended", base._order(self.s, story) is None)
                for missed in sorted(events):
                    self.block(f"{eid} {missed}", "the fight ended before its turn")
                return None
            encounter = self._encounter(story)
            subject = str(encounter.next_subject.subject_id)
            afters: list[tuple[str, str, int]] = []
            name = next((n for n, f in foes.items() if f == subject), None)
            self.out(f"    Round {encounter.round}: {name or subject}'s turn")
            face, d20 = "15", ()
            if subject == sheet:
                rolls, said, afters, d20 = self._hero_turn(
                    key, turn, sheet, foes, standing, events, opening
                )
                opening = [_edge_roll("end_turn", sheet, "character")]
            elif subject in (tova, kesh):
                if opening:  # the hero acts in a Turn of its own
                    refused = self.act(
                        f"{key}-{turn}-done", story, {"rolls": opening}, "Your go."
                    )
                    if refused is not None:
                        return f"{HERO}'s end of turn {turn}: {refused}"
                    self.writer()
                opening = []
                me = {"actor": _ref(subject, "character")}
                if subject == tova:
                    act, said, afters = self._tova_turn(
                        sheet, tova, standing, events, eid
                    )
                else:
                    act, said, afters = self._kesh_turn(kesh, standing, events, eid)
                rolls = [
                    _edge_roll("begin_turn", subject, "character") | me,
                    *act,
                    _edge_roll("end_turn", subject, "character") | me,
                ]
                d20 = (15,) * 4
            elif subject in strikes and self._hp(subject) > 0:
                template, target = strikes.pop(subject)
                strike = _creature_attack(
                    subject, ATTACK[template], target, **GRASP.get(template, {})
                )
                deflects = target == sheet and self._level(sheet) >= 3
                if deflects:
                    # The GameMaster's scene fact for Deflect Attacks (bright
                    # light, face to face); taking it is the player's choice,
                    # and it may cancel the damage, so no fall is expected.
                    strike["hit_defense"] = {
                        "sees_attacker": True,
                        "redirect_within": [],
                    }
                    afters.append(("deflect", target, self._hp_of(target)))
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    strike,
                    _edge_roll("end_turn", subject),
                ]
                hit = "me" if target == sheet else base.name_of(party, target)
                said = f"{name} attacks {hit}."
                if not deflects:
                    afters.append(("struck", target, self._hp_of(target)))
                opening, d20 = [], (18,)
            else:
                rolls = [
                    *opening,
                    _edge_roll("begin_turn", subject),
                    _edge_roll("end_turn", subject),
                ]
                said = "The fight goes on."
                opening = []
            refused = self.act(
                f"{key}-{turn}", story, {"rolls": rolls}, said, d20=d20, face=face
            )
            if refused is not None:
                return f"{name or subject}'s turn {turn}: {refused}"
            self.lines = self.writer()
            for after in afters:
                self.event(*after)
        return "no foe fell within 200 turns"

    def _hero_turn(
        self,
        key: str,
        turn: int,
        sheet: str,
        foes: dict[str, str],
        standing: list[str],
        events: set[str],
        opening: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], str, list[tuple[str, str, int]], tuple[int, ...]]:
        """Sorrel's Attack action of Unarmed Strikes (two from level 5), then
        his Bonus Action: Martial Arts' strike, or Flurry of Blows (two
        strikes, 1 Focus Point) where the route plays it."""
        names = {f: n for n, f in foes.items()}
        labels = {str(i): f for i, f in enumerate(standing, 1)}
        pick = self.choose(
            f"{key}-target-{turn}",
            f"{HERO} strikes. Which foe? "
            + "; ".join(f"[{i}] {names[f]}" for i, f in labels.items()),
            "1",
            "|".join(labels),
        )
        level = self._level(sheet)
        order = [labels[pick], *(f for f in standing if f != labels[pick])]
        swings = 2 if level >= 5 else 1
        flurry = level >= 2 and bool(events & {"flurry", "topple"})
        bonus = 2 if flurry else 1
        aimed = self._aim(order, swings + bonus, BOUND["unarmed"])
        afters: list[tuple[str, str, int]] = []
        d20: tuple[int, ...] = ()
        rolls = [*opening, _edge_roll("begin_turn", sheet, "character")]
        said = f"I strike {names[aimed[0]]} with my fists."
        attack_facts: dict[str, Any] = {}
        if "stun" in events and level >= 5:
            events.discard("stun")
            attack_facts["stunning_strike"] = True
            d20 = (2,)  # the foe's Constitution save (a backend die) fails
            afters.append(("stun", sheet, self._used(sheet, "focus_points")))
            said = "I strike to stun " + names[aimed[0]] + "."
        for n, target in enumerate(aimed[:swings]):
            rolls.append(self._punch(target, **(attack_facts if n == 0 else {})))
        rest = aimed[swings:]
        if swings > 1 and "extra" not in self.shown:
            afters.append(("extra", sheet, min(len(aimed), swings)))
        if rest and flurry:
            topple = "topple" in events and level >= 3
            events.discard("flurry")
            events.discard("topple")
            for n, target in enumerate(rest):
                facts: dict[str, Any] = {"extra": "flurry_of_blows"}
                if topple and n == len(rest) - 1:
                    facts["open_hand_technique"] = "topple"
                    d20 = (*d20, 2)  # the foe's Dexterity save fails
                rolls.append(self._punch(target, **facts))
            said += " Then a flurry of blows."
            afters.append(("flurry", sheet, self._used(sheet, "focus_points")))
            if topple:
                afters.append(("topple", rest[-1], 0))
        elif rest:
            rolls.append(self._punch(rest[0], extra="martial_arts"))
            said += " Then a quick strike (Martial Arts)."
            if "martial_arts" in events:
                events.discard("martial_arts")
                afters.append(("martial_arts", sheet, 0))
        return rolls, said, afters, d20

    def _tova_turn(
        self,
        hero: str,
        tova: str,
        standing: list[str],
        events: set[str],
        eid: str,
    ) -> tuple[list[dict[str, Any]], str, list[tuple[str, str, int]]]:
        """Tova's Lay on Hands on the hurt hero (her Bonus Action) where the
        route plays it, then her longsword (two swings from level 5), the
        first imbued by Sacred Weapon where the route plays it."""
        me = {"actor": _ref(tova, "character")}
        act: list[dict[str, Any]] = []
        afters: list[tuple[str, str, int]] = []
        said = "Tova swings her longsword."
        hp = _stored(self.s, hero).state.hit_points
        if "lay_on_hands" in events and hp.current < hp.maximum:
            events.discard("lay_on_hands")
            act.append(
                {
                    "check_label": "Lay On Hands",
                    "subsystem_tag": "healing",
                    "visibility": "shown",
                    "operation": "lay_on_hands",
                    "subject": _ref(hero, "character"),
                    # The GameMaster's scene fact: Tova is beside Sorrel.
                    "recipient_within": True,
                }
                | me
            )
            said = f"Tova lays her hands on {HERO}, then swings."
            afters.append(("lay_on_hands", hero, hp.current))
        level = self._level(tova)
        swings = 2 if level >= 5 else 1
        aimed = self._aim(standing, swings, BOUND["longsword"])
        sacred = "sacred" in events and level >= 3
        for n, target in enumerate(aimed):
            facts = {"sacred_weapon": True} if sacred and n == 0 else {}
            act.append(self._sword(tova, target, **facts))
        if sacred:
            events.discard("sacred")
            said = "Tova raises her blade in prayer (Sacred Weapon) and strikes."
            afters.append(("sacred", tova, self._used(tova, "channel_divinity")))
        if swings > 1 and "tova_extra" not in self.shown:
            afters.append(("tova_extra", tova, len(aimed)))
        return act, said, afters

    def _kesh_turn(
        self, kesh: str, standing: list[str], events: set[str], eid: str
    ) -> tuple[list[dict[str, Any]], str, list[tuple[str, str, int]]]:
        """Kesh's attacks (two from level 5): the longbow where the route
        witnesses it (:data:`BOW_AT`, and Colossus Slayer's shot at a hurt
        foe from Hunter 3), otherwise the held scimitar."""
        level = self._level(kesh)
        swings = 2 if level >= 5 else 1
        afters: list[tuple[str, str, int]] = []
        order = standing
        bow = eid in BOW_AT and eid not in self._bowed
        if "colossus" in events and level >= 3:
            hurt = [f for f in standing if self._hp(f) < self._hp_max(f)]
            if hurt:
                events.discard("colossus")
                bow = True
                order = [hurt[0], *(f for f in standing if f != hurt[0])]
                afters.append(("colossus", hurt[0], 0))
        bow = bow and self._arrows(kesh) >= swings
        aimed = self._aim(order, swings, BOUND["longbow"])
        if bow:
            self._bowed.add(eid)
            act = [self._shot(kesh, t) for t in aimed]
            if "arrows" not in self.shown:
                afters.append(("arrows", kesh, self._arrows(kesh)))
            if level >= 2 and "archery" not in self.shown:
                afters.append(("archery", kesh, 0))
            said = "Kesh looses an arrow."
        else:
            act = [self._swing(kesh, SCIMITAR, t, 1, True) for t in aimed]
            for roll in act:  # Finesse: the GameMaster names Kesh's Dexterity
                roll["weapon_attack"]["ability"] = "dexterity"
            said = "Kesh slashes with the scimitar."
        if swings > 1 and "kesh_extra" not in self.shown:
            afters.append(("kesh_extra", kesh, len(aimed)))
        return act, said, afters

    def _arrows(self, who: str) -> int:
        """The arrows *who* holds (backend read)."""
        return sum(
            i.quantity or 0 for i in self._items(who) if i.record_key.endswith("arrows")
        )

    def _hp_max(self, creature: str) -> int:
        with self.s.session_factory() as session:
            [document] = session.execute(
                base.text(
                    "SELECT document FROM dnd5e_creatures WHERE creature_id = :c"
                ),
                {"c": creature},
            ).one()
        found = document if isinstance(document, dict) else json.loads(document)
        return int(found["hit_points"]["maximum"])

    def _audited(self, key: str, value: Any = None) -> bool:
        """Whether any resolution sequence of the story (its accepted plan
        or its resolved records) or roll-audit record holds *key* (with
        *value*, when given) at any depth, nested JSON text included
        (backend read)."""
        with self.s.session_factory() as session:
            rows = [
                raw
                for pair in session.execute(
                    base.text(
                        "SELECT plan_json, records_json"
                        " FROM action_resolution_sequences WHERE story_id = :s"
                    ),
                    {"s": self.bound or ""},
                ).all()
                for raw in pair
            ]
            # A roll's own record (its breakdown: Archery's +2) is the audit's.
            rows += session.execute(
                base.text(
                    "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
                ),
                {"s": self.bound or ""},
            ).scalars()
            found = False

            def walk(node: Any) -> None:
                nonlocal found
                if isinstance(node, str) and node[:1] in "{[":
                    with contextlib.suppress(ValueError):
                        walk(json.loads(node))
                elif isinstance(node, dict):
                    for k, v in node.items():
                        if k == key and (value is None or v == value):
                            found = True
                        walk(v)
                elif isinstance(node, list):
                    for v in node:
                        walk(v)

            for raw in rows:
                walk(json.loads(raw or "null"))
        return found

    def act(
        self, key: str, story: str, tool_input: Any, said: str, **kw: Any
    ) -> str | None:
        """The runner's ``act``, printing the precise cause the server logs
        for a refusal the party is told only generically."""
        handler = base._Seen()  # noqa: SLF001
        log = base.logging.getLogger("afterworlds.pipeline.rpg.disclosure")
        log.addHandler(handler)
        try:
            refused = super().act(key, story, tool_input, said, **kw)
        finally:
            log.removeHandler(handler)
        if refused is not None:
            for line in handler.seen[:2]:
                self.out(f"    Precise cause (server log): {line}")
        return refused

    def event(self, kind: str, who: str, before: int) -> None:
        """The stored effect of one optional event (backend reads)."""
        if kind == "lay_on_hands":
            now = self._hp_of(who)
            self.out(f"    {HERO}: {before} -> {now} HP (Tova's Lay on Hands)")
            self.check(
                "Tova's Lay on Hands healed Sorrel before the party's first rest",
                now > before and not self._first_rest_done,
            )
            tova = next(iter(self._party_ids("Tova")))
            pool = self._pool(tova)
            self.out(f"    Tova's pool (maximum, spent): {pool}")
            self.check(
                "Tova's pool paid for it (backend read)",
                pool is not None and pool[1] >= now - before > 0,
            )
        elif kind == "martial_arts":
            self.check(
                "Martial Arts: the Bonus Action Unarmed Strike (stored records)",
                self._audited("extra", "martial_arts")
                # Dexterous Attacks: Sorrel's Dexterity and the Martial Arts die.
                and self._audited(
                    "martial_arts",
                    {"ability": "dexterity", "die": "d6", "die_rolled": True},
                ),
            )
        elif kind == "flurry":
            self.check(
                "Flurry of Blows spent a Focus Point",
                self._used(who, "focus_points") >= before + 1,
            )
            self.check(
                "Flurry of Blows' strikes are recorded (stored records)",
                self._audited("extra", "flurry_of_blows"),
            )
        elif kind == "topple":
            self.check(
                "Open Hand Technique's topple was resolved (stored records)",
                self._audited("open_hand_technique"),
            )
        elif kind == "stun":
            self.check(
                "Stunning Strike spent a Focus Point",
                self._used(who, "focus_points") >= before + 1,
            )
            self.check(
                "Stunning Strike was resolved (stored records)",
                self._audited("stunning_strike"),
            )
        elif kind == "deflect":
            self.check(
                "Deflect Attacks was offered and taken (ledger read)",
                any(
                    p.get("kind") == "mechanical_decision"
                    and p.get("accepted_decision_option_id") == f"take:{DEFLECT}"
                    for p in self._ledger(self.bound or "").values()
                ),
            )
        elif kind == "sacred":
            self.check(
                "Sacred Weapon spent a Channel Divinity use",
                self._used(who, "channel_divinity") == before + 1,
            )
        elif kind == "colossus":
            self.check(
                "Colossus Slayer's die on the hurt foe (stored records)",
                "colossus" in self._stored_text(self.bound or "").lower(),
            )
        elif kind == "archery":
            self.shown.add(kind)
            self.check(
                "Archery: +2 on Kesh's longbow attack roll (stored records)",
                self._audited("archery", 2),
            )
        elif kind == "arrows":
            self.shown.add(kind)
            now = self._arrows(who)
            self.out(f"    Kesh's arrows: {before} -> {now}")
            self.check(
                "Kesh's longbow spends one of Kesh's arrows a shot (stored holdings)",
                now == before - 1,
            )
        elif kind in ("extra", "tova_extra", "kesh_extra"):
            self.shown.add(kind)
            name = {"extra": HERO, "tova_extra": "Tova", "kesh_extra": "Kesh"}[kind]
            self.out(f"    {name} aims {before} attacks (Extra Attack)")
            self.check(
                f"{name}'s Extra Attack: two attacks in one Attack action",
                before == 2,
            )
        else:
            super().event(kind, who, before)

    def _party_ids(self, name: str) -> list[str]:
        with self.s.session_factory() as session:
            found = companions.open_companions(session, UUID(self.bound or ""))
        return [str(k) for k, v in found.items() if v.label == name]

    # -- rests, exploration, levels ------------------------------------------

    def _finish(
        self,
        tag: str,
        story: str,
        finish: dict[str, Any],
        me: dict[str, Any],
        said: str,
    ) -> None:
        """A rest's finish answering its optional changes (decline) where it
        offers any; a finish that offers none is sent without them."""
        refused = self.act(tag, story, {"rolls": [finish | me]}, said)
        if refused is not None and NO_OPTION in refused and "rest_options" in finish:
            finish = {k: v for k, v in finish.items() if k != "rest_options"}
            refused = self.act(tag, story, {"rolls": [finish | me]}, said)
        self.check(f"{tag}: delivered", refused is None)
        if refused is not None:
            raise Halt(refused)

    def short_rest(self, story: str, sheet: str, party: dict[str, str]) -> None:
        self.step("SR1. Short Rest, one hour: each member its own subject")
        self._first_rest_done = True
        for name, who in {HERO: sheet, **party}.items():
            ref = _ref(who, "character")
            me = {} if who == sheet else {"actor": ref, "subject": ref}
            hp = _stored(self.s, who).state.hit_points
            spend = hp.current < hp.maximum
            self.out(f"    {name}: {hp.current}/{hp.maximum} HP")
            tag = f"sr1-{name.lower()}"
            anchors = _stored(self.s, who).state.rest_anchors
            begun = anchors.begun if anchors else 0
            self.must(
                tag,
                story,
                {"rolls": [_rest("start", rest="short") | me]},
                f"{name} rests.",
            )
            finish = _rest(
                "finish",
                f"rest-{begun + 1}.1",
                seconds=HOUR,
                hit_point_dice="spend" if spend else "decline",
                rest_activity=LIGHT,
                rest_options="decline",
            )
            self._finish(f"{tag}-end", story, finish, me, f"{name}'s hour passes.")
            self.writer()
            if spend:
                self.check(
                    f"{name}'s Hit Point Dice healed", self._hp_of(who) > hp.current
                )

    def night(self, story: str, label: str, members: dict[str, str]) -> None:
        """Each member's Long Rest as its own subject (the base night, with
        rest options answered only where offered), then what it restores."""
        self.step(f"{label}. Long Rest, eight hours, each member its own subject")
        self._first_rest_done = True
        if self.waiting is not None:
            self.block(label, f"needs {self.waiting}")
            return
        for name, who in members.items():
            anchors = _stored(self.s, who).state.rest_anchors
            begun = anchors.begun if anchors else 0
            last = anchors.last_long_rest_marker if anchors else None
            ref = _ref(who, "character")
            me = {} if name == HERO else {"actor": ref, "subject": ref}
            start = _rest("start", rest="long") | me
            if last is not None:
                start["attestation"] = {
                    "instance_id": last,
                    "elapsed_seconds": 16 * HOUR,
                }
            tag = f"{label.lower()}-{name.lower()}"
            self.must(tag, story, {"rolls": [start]}, f"{name} beds down.")
            finish = _rest(
                "finish",
                f"rest-{begun + 1}.1",
                seconds=8 * HOUR,
                rest_options="decline",
                rest_activity=SLEPT,
            )
            self._finish(f"{tag}-end", story, finish, me, f"{name} wakes.")
            self.writer()
            hp = _stored(self.s, who).state.hit_points
            self.check(f"{name}'s Hit Points restored", hp.current == hp.maximum)
            pool = self._pool(who)
            if pool is not None:
                self.check(f"{name}'s Lay on Hands pool restored", pool[1] == 0)
            if name == HERO and self._level(who) >= 2:
                self.check(
                    f"{HERO}'s Focus Points restored",
                    self._used(who, "focus_points") == 0,
                )

    def explore(self, story: str, party: dict[str, str]) -> None:
        self.step(f"X1. {HERO} vaults the fallen pine (your d20, DC 15)")
        vault = _check("Acrobatics check", "dexterity", "acrobatics")
        self.must("vault", story, {"rolls": [vault]}, "I vault the fallen pine.")
        lines = self.writer()
        self.check(
            "Dexterity (Acrobatics) vs DC 15, +4 (Dex 15, proficient)",
            any("Acrobatics" in x and "DC 15" in x and "rolled 16" in x for x in lines),
        )
        self.step("X1. The GameMaster has Kesh scout ahead unseen (backend die)")
        kesh = _ref(party["Kesh"], "character")
        sneak = _check("Stealth check", "dexterity", "stealth", actor=kesh)
        refused = self.act(
            "scout", story, {"rolls": [sneak]}, "Kesh scouts.", d20=(12,)
        )
        if refused is not None:
            self.block("X1 Kesh's Stealth", refused)
            return
        lines = self.writer()
        self.check(
            "Kesh's own check, backend d20 12 + Dex 3 + 2",
            any("Stealth" in x and "rolled 17" in x for x in lines),
        )

    def level_two(self, story: str, sheet: str, party: dict[str, str]) -> None:
        if self.waiting is not None:
            self.block("A2 (level 2)", f"needs {self.waiting}")
            return
        self.hero_level(story, sheet, 2)
        for name in self.companion_names:
            self.companion_level(story, party[name], name, 2)
        tova = _stored(self.s, party["Tova"]).state
        self.check(
            "Tova takes the Defense Fighting Style (stored feats)",
            any(f.feat_record_key == "feats.defense" for f in tova.feats or ()),
        )
        kesh = _stored(self.s, party["Kesh"]).state
        self.check(
            "Kesh takes the Archery Fighting Style (stored feats)",
            any(f.feat_record_key == "feats.archery" for f in kesh.feats or ()),
        )
        self.out(
            f"    {HERO}'s level 2: {level_features(_stored(self.s, sheet).state)}"
        )

    def reload(
        self, story: str, sheet: str, party: dict[str, str], kept: dict[str, Any]
    ) -> None:
        self.step("RS1. Restart the server over the same store; reload; continue")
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
        vault = _check("Acrobatics check", "dexterity", "acrobatics")
        self.must(
            "vault-again", story, {"rolls": [vault]}, "After the reload, I vault on."
        )
        lines = self.writer()
        self.check(
            "play continues: the same vault, the same +4",
            any("Acrobatics" in x and "rolled 16" in x for x in lines),
        )
        self.check(
            "Sorrel is level 2 after the restart, with Focus Points",
            self._level(sheet) == 2 and self._used(sheet, "focus_points") == 0,
        )


#: The extended route plays owner-route.md's ledger (the same foes and totals).
__all__ = ["LATER", "TITLE", "Vale", "run"]


def run(*args: Any, **kwargs: Any) -> Route:
    """``m2_owner_play.run`` for the alternate party's story."""
    return base.run(*args, route=Vale, **kwargs)
