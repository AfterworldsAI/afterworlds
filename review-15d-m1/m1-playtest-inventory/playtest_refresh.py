"""Reviewed data for the M1 playtest-readiness inventory refresh (CRD Issue
15d, #231): what ``refresh.py`` changes, and why. Data only.

Still the recorded C24. The adapter moves to ``15b-d20-21`` and the manifest
to ``15b-manifest-17`` (``../m1-playtest-cert/``); one exclusion clause
changes (Slow Fall in an encounter). No operation's governing set moved, so
no generated row field moves: the fall's pins (``capability.FALL_RULES``) are
outside ``MANIFEST``, which alone feeds ``certificate_inputs``; the notes of
the fall rows state them instead.

Behaviour sources: ``../m1-playtest-falls/``, ``../m1-playtest-cert/``,
``../m1-playtest-combat/``, ``../m1-priority-defenses/``,
``../m1-origin-setup/``, ``../m1-playtest-bystanders/`` (Bound, the fall
guard, the unchosen Fiend bystander) and ``../m1-playtest/`` (the HTTP
playtest).

Three priority rows move ``open`` -> ``guarded_refusal`` (``TRANSITIONS``);
Heroic Inspiration stays open (the GameMaster's award has no route and no
refusal). Fragments are ASCII and never span the release label.
"""

from __future__ import annotations

BASE = "6512ce5c"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE`` (#253: its
#: CI ran all 1113 linked IDs).
BASE_COUNTS = (5803, 1113, 86)
VERSION_CHANGE = {
    "adapter_version": ("15b-d20-20", "15b-d20-21"),
    "manifest_version": ("15b-manifest-16", "15b-manifest-17"),
}
_REACTIONS = (
    "Reactions other than Opportunity Attacks and the Sojourner's Ready on a "
    "GameMaster creature's move (a GameMaster creature's Ready, readied "
    "spells, movement and other responses, spell Reactions and feature "
    "Reactions other than Berserker Retaliation and Slow Fall"
)
_AFTER = "), and acting after an interrupted move in the same Turn"
#: The one exclusion entry that changes: (at BASE, now).
EXCLUSION_CHANGE = (
    _REACTIONS + " outside a tracked encounter" + _AFTER,
    _REACTIONS + "; Slow Fall where the Turn's other records take the "
    "mover's Reaction" + _AFTER,
)

TAG = "M1 playtest readiness, adapter 15b-d20-21"

DWARF = "character_origins.dwarf/dwarven_resilience"
SHADOW = "feats.boon_of_the_night_spirit/shadowy_form"
THAUM = "classes.cleric.divine_order/thaumaturge"
MAGIC = "classes.druid.primal_order/magician"
DEVOTION = "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion"
PROTECTION = "classes.paladin.aura_of_protection/aura_of_protection"
MONK_UD = "classes.monk.unarmored_defense/unarmored_defense"
TROLL = "monsters.troll.troll/traits"
RING = "magic_items.ring_of_feather_falling/ring_of_feather_falling"
SLOW = "classes.monk.slow_fall/slow_fall"
FALL = "glossary.falling/fall_damage"
STROKE = "classes.rogue.stroke_of_luck/stroke_of_luck"
INSPIRATION = "glossary.heroic_inspiration/heroic_inspiration"
GOLIATH = "character_origins.goliath/giant_ancestry"
DEFTAC = "classes.ranger.hunter.defensive_tactics/defensive_tactics"
GIFT = (
    "classes.warlock.eldritch_invocation_options.gift_of_the_protectors/"
    "gift_of_the_protectors"
)
MINDLESS = "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage"
FAST = "classes.barbarian.fast_movement/fast_movement"
UNARMORED_MOVE = "classes.monk.unarmored_movement/unarmored_movement"
GUARDIAN = "monsters.shield_guardian.shield_guardian/traits"
BLESSING = "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing"
ATHLETE = "classes.fighter.champion.remarkable_athlete/remarkable_athlete"
WARRIOR = "classes.fighter.champion.heroic_warrior/heroic_warrior"
RALLY = "classes.fighter.champion.survivor/heroic_rally"
IMPROVED = "classes.fighter.champion.improved_critical/improved_critical"
SUPCRIT = "classes.fighter.champion.superior_critical/superior_critical"
NIMBUS = "classes.paladin.oath_of_devotion.holy_nimbus/holy_ward"
DEFY = "classes.fighter.champion.survivor/defy_death"

PD = "tests/pipeline/orchestrator/test_m1_priority_defenses.py::"
CT = "tests/pipeline/orchestrator/test_m1_contributor_turns.py::"
FE = "tests/pipeline/orchestrator/test_falls_encounter_turn.py::"
FCT = "tests/pipeline/orchestrator/test_fall_certification_turn.py::"
FCE = "tests/pipeline/rpg/test_fall_certification.py::"
REG = "tests/pipeline/rpg/test_regeneration.py::"
PH = "tests/pipeline/rpg/test_prose_holds.py::"
REST = "tests/pipeline/rpg/test_rest.py::"
RAGE = "tests/ingestion/mechanical/test_rage_on_published_release.py::"
PLAY = "tests/ingestion/mechanical/test_m1_playtest_on_published_release.py::"
ARMOR = "tests/ingestion/mechanical/test_armor_speed_on_published_release.py::"
OS = "tests/services/dnd5e_state/test_origin_setup.py::"
ORS = "tests/services/dnd5e_state/test_order_role_sheet.py::"
SD = "tests/pipeline/rpg/test_shared_damage.py::"
SDF = "tests/pipeline/orchestrator/test_shared_damage_fall_turn.py::"
UF = "tests/pipeline/rpg/test_unchosen_fiend_bystander.py::"
USP = "tests/pipeline/rpg/test_unchosen_subclass_play.py::"
PICK = "tests/services/dnd5e_state/test_subclass_pick.py::"


def _p(prefix: str, name: str, *params: str) -> list[str]:
    return [f"{prefix}{name}[{p}]" for p in params] or [prefix + name]


_PARTIAL, _GUARDED = "Partial on the recorded C24", "Guarded on the recorded C24"

#: (exact text in the note at BASE, replacement, why): each must occur once.
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    DEVOTION: [
        (_PARTIAL, _GUARDED, "the row is guarded (TRANSITIONS)"),
        (
            "from Paladin 7 its own save against Charmed refuses before any "
            "die (an aura is held; Aura of Protection is found first). Open: "
            "no witness isolates Aura of Devotion, on the holder or on an ally "
            "in range.",
            "from Paladin 7 its own save against Charmed refuses before any "
            "die, naming Aura of Devotion beside Aura of Protection "
            f"(saves.refuse_contributors names every contributor; {TAG}). "
            "Its Immunity to Charmed is isolated by a hit that charms with no "
            "save (a Sprite's Enchanting Bow): on a Paladin 7 holder the "
            "delivered Turn fails closed before any die, naming it, with no "
            "sheet revision or audit row, while a Paladin 6 is charmed by the "
            "same Turn; on an ally the GameMaster names in the aura it refuses "
            "before any die, naming it, and out of range or beside a Paladin 6 "
            "nothing is asked (AC1 cases 5-7, seam probes). Before this the "
            "bow charmed both silently. Open (legal uses not executed): the "
            "Immunity itself (C24 types none; a reviewed successor must), so "
            "each applicable case is refused, not played; the ally refusal "
            "has no delivered-Turn witness; an ally's forced save is checked "
            "against every aura in range, so once Aura of Protection executes "
            "a non-Charmed save beside a Devotion Paladin would over-refuse; "
            "clause-borne Charmed save effects (Lamia Corrupting Touch and "
            "others) refuse first through their own unexecuted clause; the "
            "GameMaster's range statement is not cross-checked against the "
            "map (#211).",
            "m1-playtest-combat: every contributor named; no-save Immunity "
            "refused on holder and ally",
        ),
    ],
    PROTECTION: [
        (_PARTIAL, _GUARDED, "the row is guarded (TRANSITIONS)"),
        (
            "Open: the holder's own other saves are held by the save "
            "contributors with no linked witness here.",
            "The holder's own save refuses before any die, naming it: a "
            "Paladin 6's Wisdom save, and the Constitution save of a Ghoul's "
            "Claw on the creature-attack route, while a Paladin 5's rolls (AC1 "
            f"cases 0-1 and 7-8, seam probes; {TAG}). Open (legal uses not "
            "executed): the bonus itself (C24 types nothing for the aura; a "
            "reviewed successor must type it), so every applicable save is "
            "refused, not played; the holder's own save has no delivered-Turn "
            "node; the GameMaster's range statement is not cross-checked "
            "against the map (#211).",
            "m1-playtest-combat: the holder's own save witnessed (AC1 7-8)",
        ),
    ],
    TROLL: [
        (_PARTIAL, _GUARDED, "the row is guarded (TRANSITIONS)"),
        (
            "Open: Loathsome Limbs (4/Day severed limb, Exhaustion, regrowth) "
            "is neither executed nor refused.",
            "Loathsome Limbs (4/Day severed limb, Exhaustion, regrowth) is not "
            f"executed; since {TAG} it is guarded by a Slashing cap before any "
            "die and again on the rolled hit (prose_holds.refuse_limbs): "
            "Slashing runs only on a Troll at its maximum with a bound under "
            "15 (a Critical Hit counted), so a Turn's executed Slashing stays "
            "under 15 and the trigger cannot be reached; other damage types "
            "are never held by it, and a second damaging operation on a Troll "
            "in one Turn needs a later turn (prose_holds.state_held). Through "
            "delivered Turns a Longsword on a Bloodied or unhurt Troll fails "
            "closed before any die, naming it, while a Sickle on an unhurt "
            "Troll is rolled. Open: Loathsome Limbs itself (the limb, its "
            "Exhaustion and use count, the Troll Limb's creation), and its "
            "accepted over-holds for want of a per-turn Slashing record: a d8 "
            "or larger Slashing weapon never runs against a Troll, a d6 one "
            "only with a modifier of +2 or less, all Slashing is held after "
            "any damage until the Troll is back at its maximum, and a second "
            "damaging operation needs a later turn.",
            "m1-playtest-combat: Loathsome Limbs guarded by a Slashing cap",
        ),
    ],
    INSPIRATION: [
        (
            "Open: its other gains (the GameMaster's award, Resourceful on a "
            "Long Rest) are not witnessed here.",
            "Resourceful's gain on a finished Long Rest executes through the "
            "rest operation (its own row; linked here: test_rest.py and the "
            "published release), and a duplicate gain while already inspired "
            "is lost unasked. Open: the GameMaster's award "
            "(playing-the-game.md:423) has no route: no proposal, prompt field "
            "or operation awards it, and no refusal is witnessed, so it is an "
            "unreachable legal use (needs a prompt-contract and manifest "
            "change; orchestrator and certification owners).",
            "m1-playtest-combat: Resourceful linked; the award stays open",
        ),
    ],
    **{
        row: [
            (
                "Open: setup does not yet ask the extra cantrip to be cited as "
                "the role's, so a sheet recording it under the class refuses as "
                "missing state (order-final.md gap 3).",
                "Since the M1 protections (review-15d-m1/m1-origin-setup/) "
                "setup, the sheet review and the revision gate judge the role "
                "through one check (order_roles.py): an unchosen, doubled or "
                "off-list role, or a cantrip cited to the class instead of the "
                "role, is named before Accept, and an existing sheet is offered "
                "the role and cantrip choices through the sheet repair; a real "
                "level gain runs the same gate. Open: the AC1 probes below "
                "still record no role (their finding is unchanged).",
                "stale: m1-origin-setup closed order-final.md gap 3 (#253)",
            )
        ]
        for row in (THAUM, MAGIC)
    },
    SLOW: [
        (
            "Guarded before the fall's die (M1 protections, adapter "
            "15b-d20-20: the move's dice are guarded, "
            "orchestrator._fall_guarded): in a tracked encounter, or where no "
            "coordination reader is wired, the fall refuses; the precise "
            "refusal names Slow Fall and is logged as the cause, while the "
            "Turn's summary names nothing (the pit is hidden). Open: Slow Fall "
            "in a tracked encounter (the fall cannot read or record the "
            "mover's Reaction).",
            f"Since {TAG} it executes in a tracked encounter too: the mover's "
            "Reaction is read from the coordination the Turn commits against; "
            "used, it is spent with the delivering Turn (one reaction event "
            "until the start of the mover's next turn, atomic with the fall's "
            "damage, Prone and audit); declined, it is kept; already spent, "
            "nothing is offered and the fall lands; a failed delivery spends "
            "nothing and the retry spends once; a Reaction taken after the "
            "question, or a changed Reaction rule, refuses the answer before "
            "any effect. The Reaction rule is certified before the fall's die "
            "(capability.FALL_RULES, slow_fall_reaction). Guarded before the "
            "fall's die (orchestrator._fall_guarded): a mover outside the "
            "Initiative order, another record of the Turn taking the mover's "
            "Reaction (on a plain move this refusal comes after the die; the "
            "Turn fails closed with nothing written), a spatial reader "
            "reporting an encounter the stored coordination does not record, "
            "and no coordination reader wired; the precise refusal is logged "
            "as the cause, while the Turn's summary names nothing (the pit is "
            "hidden).",
            "m1-playtest-falls: Slow Fall executes in an encounter",
        )
    ],
    FALL: [
        (
            "Slow Fall outside a tracked encounter)",
            "Slow Fall, in or out of a tracked encounter)",
            "m1-playtest-falls",
        ),
        (
            "(Slow Fall in a tracked encounter or with no coordination reader,",
            "(Slow Fall outside the Initiative order or with no coordination "
            "reader,",
            "m1-playtest-falls",
        ),
        (
            "Open: the guard reads the sheet before adjudication, so a "
            "same-Turn record lowering Hit Points first can still refuse after "
            "the die (closed); the opportunity-trigger move has no "
            "delivered-Turn witness of the guard; a Sojourner's fall is "
            "certified by no manifest operation.",
            f"Since {TAG} (manifest 15b-manifest-17) a fall is certified before "
            "its die, as an adapter-owned consequence of the move under no "
            "manifest operation: capability.FALL_RULES pins the fall's own "
            "rule and the reroll rules on every rolled fall, and the damage, "
            "save and condition rules on a damaging fall; a binding on another "
            "release, or an override changing a pinned component, refuses "
            "before the die (incompatible certification), a removed one is "
            "missing authority, and the fall record carries the certificate. "
            "The opportunity-trigger move is witnessed through a delivered "
            "Turn: a droppable Gift of the Protectors holder's fall and an "
            "uncertified fall refuse before the die, and a fall that cannot "
            "drop the holder lands. Open: the guard reads the sheet before "
            "adjudication, so a same-Turn record lowering Hit Points first can "
            "still refuse after the die (closed); on a plain move whose other "
            "records take the mover's Reaction, Slow Fall's refusal comes "
            "after the die (closed, nothing written); the inventory's "
            "certificate_inputs list manifest operations only, so they do not "
            "show the fall pins.",
            "m1-playtest-cert: FALL_RULES; m1-playtest-falls: path 2 witnessed",
        ),
    ],
    **{
        row: [
            (
                "Open: no witness isolates it; its applicable cases are refused "
                "only through another contributor.",
                f"Since {TAG} its AC1 applicable cases refuse naming it (the "
                "sentence above); the row stays open pending the disposition "
                "review, which alone may credit it.",
                "stale: the final AC1 catalogue names it (peer reconciliation)",
            )
        ]
        for row in (SUPCRIT, NIMBUS)
    },
    DEFY: [
        (
            "Open: that refusal is reached through Indomitable first, so no "
            "witness isolates Defy Death.",
            f"Since {TAG} its AC1 applicable cases refuse naming it (the AC1 "
            "sentence below); the row stays open pending the disposition "
            "review, which alone may credit it.",
            "stale: the final AC1 catalogue names it (peer reconciliation)",
        )
    ],
    GUARDIAN: [
        (
            "Open: Bound (the call, the damage transferred from the amulet's "
            "wearer) and Spell Storing are neither executed nor refused.",
            f"Bound is guarded, not executed, since {TAG} "
            "(review-15d-m1/m1-playtest-bystanders/): weapon, creature-attack "
            "and creature save-effect damage while a living stored guardian is "
            "in the story asks the GameMaster's auras_in_range "
            "(prose_holds.check_shared_damage) and refuses before any die when "
            "the guardian is named (unsupported capability) or the field is "
            "unstated (missing state), the detail naming no holder; an empty "
            "list, damage to the guardian itself and a dead guardian roll; a "
            "guardian pushed earlier in the Turn needs a later turn, and an "
            "unreadable story creature refuses unnamed. A damaging fall "
            "refuses before its die when a living guardian's token stands "
            "within 60 feet of any square of the move's route (missing state "
            "when it is placed only coarsely or the route is not detailed), "
            "through delivered Turns on the plain and the opportunity-triggered "
            "move with nothing rolled or written, while a fall that cannot "
            "damage the mover (a Ring of Feather Falling) or a guardian with no "
            "token on the map lands. Open: Bound itself (the call, the damage "
            "transferred from the amulet's wearer; C24 types no wearer state, a "
            "reviewed successor must), so each applicable case is refused, not "
            "played; Spell Storing is neither executed nor refused; the whole "
            "route is measured, so a fall far from the guardian can be "
            "over-refused, and a guardian on another map is treated as out of "
            "range; auras_in_range is one list per operation, so an area "
            "effect naming a guardian that covers any one target refuses the "
            "whole operation; a guardian created between prepare and commit "
            "is not seen; auras_in_range is the GameMaster's statement, not "
            "cross-checked against the map.",
            "m1-playtest-bystanders: Bound refused on every damaging route",
        )
    ],
    DEFTAC: [
        (
            "Witnessed at the character Armor Class reader an attack's target "
            "resolves through; no delivered attack is linked.",
            "Witnessed at the character Armor Class reader an attack's target "
            f"resolves through, and through a delivered Turn ({TAG}): a "
            "Scimitar attack on a Ranger 7 Hunter refuses before any die, "
            "naming defensive_tactics, with nothing written, while on a "
            "Ranger 6 it rolls and the Hit Points drop.",
            "m1-priority-defenses: a delivered attack",
        )
    ],
}

#: Hand-written sentences appended to a row's note (after its AC1 sentences).
APPENDS: dict[str, str] = {
    DWARF: (
        "The M1 playtest (review-15d-m1/m1-playtest/) witnesses it over HTTP "
        "on the published C24 store: on a sheet stored without the Poison "
        "Resistance (test-only seeding) a Venomous Snake's Bite halves its "
        "Poison part, audited as resistance, while the sheet still records "
        "none."
    ),
    SHADOW: (
        f"Through delivered Turns ({TAG}): a Wizard 19 with the boon in Dim "
        "Light halves only a hit's Bludgeoning part, while its Radiant (Priest "
        "Acolyte Mace) or Psychic (Grimlock Bone Cudgel) part stays whole, and "
        "Bright Light halves nothing. Unknown light refuses: a breath (a save "
        "effect carries no light) refuses before its save die, naming "
        "shadowy_form, and a fall into a hidden pit refuses before the fall's "
        "die without naming the pit; without the boon both roll. Psychic or "
        "Radiant in Darkness is masked on every attack route (the sight "
        "refusal comes first, before any die, with nothing written); at the "
        "seam Necrotic is resisted in Darkness and Psychic and Radiant are "
        "not. Open: Psychic or Radiant in Darkness has no delivered-Turn "
        "witness."
    ),
    MONK_UD: (
        f"Through a delivered Turn ({TAG}) a Scimitar reads a Monk 2's Armor "
        "Class (Dexterity 14, Wisdom 16): 15 unarmored, 12 with a Shield (the "
        "feature inert, no Shield training), 13 in Leather. Open: from Monk 3 "
        "Deflect Attacks (untyped) refuses the attack first, so the base is "
        "not witnessed there."
    ),
    STROKE: (
        f"Through delivered Turns ({TAG}): a Rogue 20's Club or Dagger attack "
        "refuses before any die, naming stroke_of_luck (on the attack path "
        "Sneak Attack does not mask it), and a Rogue 19's Club attack rolls. "
        "Open: turning a failed D20 Test into a 20 (the replacement and its "
        "use count) is not executed."
    ),
    GOLIATH: (
        f"Through delivered Turns ({TAG}), for every ancestry and none "
        "recorded: a Scimitar hit on a Goliath refuses before any die, naming "
        "giant_ancestry, for Stone, Storm and none recorded, and lands for "
        "Cloud, Fire, Frost and Hill; the Goliath's own Club attack refuses, "
        "naming it, for Fire, Frost, Hill and none recorded, and rolls for "
        "Cloud, Stone and Storm. Open: using or declining each benefit "
        "(untyped under C24)."
    ),
    RING: (
        f"Since {TAG} every rolled fall certifies the fall's own rule and the "
        "reroll rules before its die, the Ring's included "
        "(capability.FALL_RULES, fall), while the damage rules are certified "
        "only off the Ring's path, so an override of a damage or condition "
        "rule leaves a Ring fall landing."
    ),
    GIFT: (
        f"The opportunity-trigger move is witnessed too ({TAG}): a fall that "
        "could drop the holder refuses before its die, and one that cannot "
        "lands."
    ),
    MINDLESS: (
        f"A no-save Charmed hit (a Sprite's Enchanting Bow) on a raging "
        f"Berserker 6 fails the delivered Turn closed before any die, naming "
        f"it, with nothing written ({TAG}; it was charmed before)."
    ),
    FAST: (
        "On the product app (published C24 store; M1 playtest readiness) the "
        "move pricer reads stored holdings: a Barbarian 5 in equipped Plate is "
        "priced 30 feet and 40 once the Plate is unequipped by its CAS write, "
        "a 40-foot route refused in Plate is walked after the doff, Plate "
        "below its Strength 15 holds the move, and a holdings change between "
        "pricing and commit rolls the Turn back."
    ),
    UNARMORED_MOVE: (
        "On the product app (published C24 store; M1 playtest readiness) an "
        "equipped Shield is read from stored holdings and the increase lapses "
        "until it is unequipped."
    ),
    FALL: (
        f"Bound is guarded on a damaging fall too ({TAG}; "
        "review-15d-m1/m1-playtest-bystanders/): a living Shield Guardian of "
        "the story whose token stands within 60 feet of any square of the "
        "move's route refuses the fall before its die, unnamed (its own row "
        "states the cases); a fall that cannot damage the mover asks nothing. "
        "Open: the whole route is measured, so a fall far from the guardian "
        "can be over-refused."
    ),
    BLESSING: (
        f"Since {TAG} (review-15d-m1/m1-playtest-bystanders/) a story Warlock "
        "3+ whose sheet records no subclass is read as a possible holder "
        "(fiend.may_hold): through the adjudication service a "
        "hit that could drop a creature refuses before any die when "
        "enemies_within_10_feet is unstated or names that Warlock, while "
        "stated without it, a hit that cannot drop, or a Warlock 2 rolls; a "
        "drop an earlier operation makes possible needs a later turn, and with "
        "the rules authority unresolved a Warlock 3 without a subclass "
        "refuses. Open: no delivered Turn, real-database read or "
        "multi-operation Turn naming such a Warlock is witnessed, nor a "
        "Warlock recording another class's subclass."
    ),
    DEVOTION: (
        f"Since {TAG} a bystander Paladin 7+ whose sheet records no subclass "
        "could hold the aura (grants.unchosen_subclass_features; a Paladin 6 "
        "is not read): a Charmed save it covers refuses before any die "
        "(missing state, naming it and pointing at the sheet repair)."
    ),
    ATHLETE: (
        f"Since {TAG} a Fighter 3+ whose sheet records no subclass refuses its "
        "Initiative before any die (missing state, naming remarkable_athlete "
        "and pointing at the sheet repair), and a class feature recorded as "
        "the subclass is an invalid selection, while a Fighter 1 or 2 rolls "
        "plain and a recorded Champion with Advantage (the gain levels are the "
        "C24 progressions). Through the stored sheet, the repair offers a "
        "Fighter 3 the Champion alone and, once picked, its Initiative rolls "
        "with Advantage."
    ),
    WARRIOR: (
        f"Since {TAG} a Fighter 10+ whose sheet records no subclass refuses its "
        "turn start in combat (missing state, naming heroic_warrior); out of "
        "combat or already inspired it starts. Through the stored sheet, the "
        "repair picking the Champion for a Fighter 10 offers and records the "
        "hidden-turn preference with the pick."
    ),
    RALLY: (
        f"Since {TAG} a Bloodied Fighter 18 whose sheet records no subclass "
        "refuses its turn start (missing state, naming heroic_rally); not "
        "Bloodied, it starts."
    ),
    IMPROVED: (
        f"Since {TAG} a Fighter 3+ whose sheet records no subclass is refused "
        "by the attack contributors, naming improved_critical "
        "(grants.refuse_unchosen_subclass), while its Armor Class reads; "
        "witnessed at the seam, with no delivered attack linked."
    ),
}

_SLOW_FE = [
    FE + "test_used_slow_fall_spends_the_reaction_with_the_delivering_turn",
    FE + "test_declined_slow_fall_keeps_the_reaction",
    FE + "test_a_spent_reaction_offers_nothing_and_the_fall_lands",
    FE + "test_a_failed_delivery_spends_nothing_and_the_retry_spends_once",
    FE + "test_a_reaction_taken_after_the_question_refuses_the_answer",
    FE + "test_outside_the_initiative_order_slow_fall_refuses_before_its_die",
    FE + "test_a_triggered_move_asks_slow_fall_and_spends_the_reaction_once",
    FE + "test_a_triggered_move_whose_record_takes_the_movers_reaction_refuses_first",
]
_PATH2_GIFT = [
    FE + "test_a_triggered_move_refuses_a_droppable_gift_holders_fall_before_its_die"
    "[guarded]",
    FE + "test_a_triggered_move_lands_a_fall_that_cannot_drop_the_holder",
]
_RESOURCEFUL = [
    REST + "test_human_resourceful_gives_heroic_inspiration_in_the_same_record",
    REST + "test_resourceful_fails_safe_on_its_authority_and_state",
    REST + "test_an_inspired_humans_duplicate_is_lost_unasked",
    RAGE + "test_a_house_rule_on_a_rest_authority_fails_closed_before_any_write"
    "[human-resourceful]",
]
#: Bound on a damaging fall: linked on the guardian's row and the fall's.
_SHARED_FALL = [
    SDF + "test_a_guardian_within_60_feet_of_the_route_refuses_unnamed",
    *_p(
        SDF,
        "test_an_unmeasurable_range_is_asked",
        "coarsely-placed",
        "no-detailed-route",
    ),
    SDF + "test_inapplicable_holders_let_the_fall_roll",
    SDF + "test_only_a_fall_that_can_damage_the_mover_is_asked",
    SDF + "test_the_guard_refuses_before_the_die_and_passes_its_controls",
    *_p(SDF, "test_the_turn_refuses_a_fall_beside_a_story_guardian", "falls", "ring"),
    *_p(
        SDF,
        "test_an_opportunity_triggered_move_refuses_the_fall_before_its_die",
        "beside",
        "off-map",
    ),
    SDF + "test_the_turn_lands_a_fall_with_the_guardian_off_the_map",
]
_ORDER_SHARED = [
    OS + "test_setup_names_the_unchosen_role_through_the_real_judge",
    OS + "test_the_role_reader_is_what_finds_it",
    ORS + "test_the_revision_gate_refuses_only_new_faults",
    ORS + "test_a_first_level_gaining_the_order_asks_for_the_role_afterwards",
]


def _order(role: str) -> list[str]:
    return [
        OS + f"{name}[{role}]"
        for name in (
            "test_a_class_cited_cantrip_does_not_choose_the_role",
            "test_each_recorded_role_is_accepted",
            "test_an_off_list_or_doubled_role_is_named",
        )
    ] + _ORDER_SHARED


#: IDs added to each refreshed row's proof.
ADDED: dict[str, list[str]] = {
    DWARF: [PLAY + "test_the_m1_playtest_runs_through_the_product_on_the_selected_c24"],
    SHADOW: [
        *_p(
            PD,
            "test_shadowy_form_halves_by_light_but_never_psychic_or_radiant",
            "mace-dim",
            "mace-bright",
            "cudgel-dim",
            "cudgel-bright",
        ),
        PD + "test_an_attack_in_darkness_is_refused_by_sight_before_shadowy_form",
        *_p(
            PD,
            "test_shadowy_form_in_darkness_or_unstated_light_at_the_seam",
            "darkness",
            "magical_darkness",
            "None",
        ),
        PD + "test_a_breath_with_no_light_refuses_on_a_night_spirit_before_any_die",
        *_p(PD, "test_a_pit_fall_with_no_light_on_a_night_spirit", "True", "False"),
    ],
    THAUM: [
        *_order("thaumaturge"),
        ORS + "test_a_cleric_without_a_role_picks_thaumaturge_through_the_sheet",
        ORS + "test_protector_records_its_typed_training_and_replaces_an_invalid_role",
        ORS + "test_a_cleric_level_gain_is_refused_before_the_order_gate",
        ORS + "test_an_actual_level_gain_runs_the_order_gate",
    ],
    MAGIC: [
        *_order("magician"),
        ORS + "test_a_druid_without_a_role_picks_warden_through_the_sheet",
    ],
    DEVOTION: [
        CT + "test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die"
        "[aura-of-devotion]",
        CT + "test_a_paladin_6_is_charmed_by_the_same_turn",
    ],
    MINDLESS: [
        CT + "test_a_no_save_charm_on_an_immune_holder_fails_closed_before_any_die"
        "[mindless-rage]",
    ],
    MONK_UD: _p(
        PD,
        "test_a_scimitar_reads_a_monks_armor_class",
        "unarmored",
        "shield",
        "leather",
        "monk-3-deflect-attacks-masks",
    ),
    TROLL: [
        *_p(
            CT,
            "test_a_longsword_on_a_troll_and_loathsome_limbs",
            "longsword-bloodied",
            "longsword-unhurt",
            "sickle-unhurt",
        ),
        REG + "test_loathsome_limbs_caps_slashing_and_never_holds_other_damage",
        *_p(REG, "test_slashing_that_can_set_up_loathsome_limbs_is_held", "0", "5"),
        *_p(
            PH,
            "test_a_second_hit_on_a_held_target_needs_a_later_turn",
            "target0",
            "target1",
            "target2",
        ),
    ],
    RING: [FCE + "test_the_ring_reads_no_damage_rule_so_its_override_lands"],
    SLOW: [
        *_SLOW_FE,
        FCT
        + "test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die",
        FCT + "test_authority_changed_after_the_question_refuses_the_answer[reaction]",
        FCE
        + "test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die",
        *_p(
            FCE,
            "test_a_changed_reaction_is_not_read_outside_an_encounter_or_without_"
            "slow_fall",
            "unspent",
            "spent",
        ),
    ],
    FALL: [
        *_PATH2_GIFT,
        FE + "test_another_paused_fall_in_an_encounter_rests_on_its_coordination",
        *_p(
            FE,
            "test_an_uncertified_fall_refuses_before_the_die_on_the_plain_move",
            "override",
            "other-release",
        ),
        *_p(
            FE,
            "test_the_fall_record_backstop_refuses_it_too",
            "override",
            "other-release",
        ),
        *_p(
            FE,
            "test_a_triggered_move_refuses_an_uncertified_fall_before_its_die",
            "override",
            "other-release",
        ),
        FCT + "test_a_changed_damage_rule_refuses_the_plain_move_before_its_die",
        FCT + "test_authority_changed_after_the_question_refuses_the_answer[damage]",
        FCE + "test_every_fall_set_certifies_on_the_certified_release",
        FCE + "test_the_sets_govern_what_the_fall_reads",
        *_p(
            FCE,
            "test_an_override_of_a_governing_component_refuses_its_set",
            "fall",
            "fall_damage",
        ),
        FCE + "test_a_removed_governing_component_is_missing_authority",
        FCE + "test_another_release_refuses_every_set",
        *_p(
            FCE,
            "test_a_changed_damaging_fall_refuses_before_its_die_and_any_question",
            "fall",
            "fall_damage",
            "condition",
        ),
        FCE + "test_bypassing_the_fall_certification_lets_a_changed_rule_through"
        "[guarded]",
        FCE + "test_an_unrelated_override_leaves_the_fall_landing",
        FCE + "test_the_record_carries_the_certificate_of_every_set_it_read",
        FCE + "test_a_replayed_fall_records_the_same_provenance",
        FCE + "test_a_historical_fall_record_without_a_certificate_still_reads",
        FCE + "test_a_short_fall_rolls_nothing_and_certifies_nothing",
    ],
    GIFT: list(_PATH2_GIFT),
    STROKE: _p(
        PD,
        "test_a_rogues_attack_and_stroke_of_luck",
        "rogue-20-club",
        "rogue-20-dagger",
        "rogue-19-club",
    ),
    INSPIRATION: list(_RESOURCEFUL),
    GOLIATH: [
        *_p(
            PD,
            "test_a_scimitar_against_a_goliath_by_ancestry",
            "stone-endurance",
            "storm-thunder",
            "unrecorded",
            "cloud-jaunt",
            "fire-burn",
            "frost-chill",
            "hill-tumble",
        ),
        *_p(
            PD,
            "test_a_goliaths_club_attack_by_ancestry",
            "fire-burn",
            "frost-chill",
            "hill-tumble",
            "unrecorded",
            "cloud-jaunt",
            "stone-endurance",
            "storm-thunder",
        ),
    ],
    DEFTAC: _p(
        PD,
        "test_a_scimitar_against_a_hunter_and_defensive_tactics",
        "7-True",
        "6-False",
    ),
    FAST: [
        ARMOR + "test_equipped_armor_prices_the_view_and_a_doff_reprices_it"
        "[barbarian-plate]",
        ARMOR + "test_plate_below_its_strength_holds_the_move",
        ARMOR + "test_a_doff_between_moves_changes_the_actual_walk",
        ARMOR + "test_a_holdings_change_during_the_move_turn_rolls_it_back",
    ],
    UNARMORED_MOVE: [
        ARMOR + "test_equipped_armor_prices_the_view_and_a_doff_reprices_it"
        "[monk-shield]",
    ],
    GUARDIAN: [
        SD + "test_the_held_templates_exist_in_the_bound_index",
        *_p(
            SD,
            "test_a_creatures_hit_on_a_possible_wearer_beside_a_stored_guardian",
            "False-False-missing_state",
            "True-True-unsupported_capability",
            "True-False-None",
        ),
        SD + "test_the_characters_own_attack_on_a_wearer_is_held_too",
        SD + "test_the_guardians_own_fist_is_asked_unless_stated",
        SD + "test_damage_to_the_guardian_itself_asks_nothing",
        SD + "test_a_save_effect_on_a_possible_wearer_is_asked_and_held",
        *_p(
            SD,
            "test_one_list_names_save_auras_and_damage_covers_without_collision",
            "guardian-unsupported_capability",
            "paladin-unsupported_capability",
            "both-unsupported_capability",
            "none-None",
        ),
        SD + "test_a_dead_guardian_asks_nothing",
        SD + "test_a_roster_guardian_is_found_without_the_story_reader",
        SD + "test_an_unreadable_story_creature_fails_closed_unnamed",
        SD + "test_a_pushed_guardians_range_needs_a_later_turn",
        SD + "test_the_holder_read_is_part_of_the_prepared_turn",
        SD + "test_the_gamemaster_scene_marks_each_holder",
        "tests/services/dnd5e_state/test_shared_damage_loader.py::"
        "test_the_reader_finds_a_stored_holder_of_the_story_only",
        "tests/api/test_shared_damage_wiring.py::"
        "test_build_orchestrator_wires_the_template_reader_and_the_fall_check",
        *_SHARED_FALL,
        SDF + "test_an_unreadable_story_creature_refuses_the_fall_unnamed",
    ],
    BLESSING: [
        UF + "test_the_fixture_is_an_unchosen_warlock_that_could_hold_it",
        UF + "test_an_unstated_story_bystander_refuses_a_possible_drop",
        UF + "test_named_beside_the_drop_it_refuses",
        UF + "test_stated_out_of_range_the_drop_rolls",
        UF + "test_a_hit_that_cannot_drop_rolls",
        UF + "test_below_the_subclass_level_it_is_no_question",
        UF + "test_an_unresolved_warlock_without_a_subclass_refuses_rather_than_omit",
        UF + "test_a_drop_an_earlier_operation_makes_possible_needs_a_later_turn",
        USP + "test_an_aura_and_a_drop_gain_are_unsettled_from_their_levels",
    ],
    ATHLETE: [
        USP + "test_the_gain_levels_are_the_progressions",
        USP
        + "test_a_fighter_3_without_a_subclass_refuses_initiative_pointing_to_repair",
        *_p(USP, "test_below_the_gain_level_initiative_plays", "1", "2"),
        USP + "test_the_champion_recorded_plays_with_its_advantage",
        USP + "test_a_class_feature_recorded_as_the_subclass_refuses",
        PICK + "test_a_fighter_3_picks_the_champion_through_the_sheet",
    ],
    WARRIOR: [
        USP + "test_a_fighter_10_turn_start_in_combat_refuses_and_otherwise_plays",
        PICK + "test_a_fighter_10_sets_heroic_warriors_preferences_with_the_pick",
    ],
    RALLY: [USP + "test_a_bloodied_fighter_18_turn_start_refuses_on_heroic_rally"],
    IMPROVED: [USP + "test_an_attack_refuses_and_armor_class_does_not"],
}
ADDED[FALL] += _SHARED_FALL
ADDED[DEVOTION] += [
    USP + "test_a_paladin_7_in_range_without_a_subclass_refuses_a_charmed_save",
    USP + "test_an_aura_and_a_drop_gain_are_unsettled_from_their_levels",
]

#: Linked IDs removed (id -> why). None: no linked ID stopped collecting.
DROPPED: dict[str, str] = {}

_REASON = (
    "CRD Issue 15d (#231) M1 playtest readiness on the recorded C24 (adapter "
    "15b-d20-21, manifest 15b-manifest-17): {what}; no applicable case is "
    "silent (see note). Not playable: {missing}."
)
#: ``open`` -> ``guarded_refusal``, each with its recorded reason.
TRANSITIONS: dict[str, str] = {
    DEVOTION: _REASON.format(
        what="a Paladin 3-6 saves; from Paladin 7 every applicable save and "
        "no-save Charmed hit, on the holder or a named ally, is refused before "
        "any die naming Aura of Devotion",
        missing="the Immunity is not executed",
    ),
    PROTECTION: _REASON.format(
        what="out of range or below Paladin 6 the save rolls; every save the "
        "aura could change, the holder's own included, is refused before any "
        "die naming it",
        missing="the bonus is not executed",
    ),
    TROLL: _REASON.format(
        what="Regeneration executes; Slashing that could complete Loathsome "
        "Limbs is refused before any die naming it, with accepted over-holds",
        missing="Loathsome Limbs is not executed",
    ),
}

#: AC1 keys new since BASE, each linked to its row (sentence appended).
AC1_NEW: dict[str, str] = {"loathsome_limbs": TROLL}
#: AC1 controls new since BASE and the keys each proves.
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {
    "test_dropping_aura_of_devotion_is_reported": ("aura_of_devotion",),
    "test_bypassing_loathsome_limbs_is_reported": ("loathsome_limbs",),
    "test_dropping_studied_attacks_is_reported": ("studied_attacks",),
    "test_the_encounter_slow_fall_turns_on_the_read": ("slow_fall",),
}
#: AC1 controls new since BASE whose key is unlinked: not linked (stated).
AC1_CONTROLS_UNLINKED: dict[str, str] = {
    "test_bypassing_shared_damage_is_reported": "damage_side_effects",
    "test_bypassing_superior_defense_is_reported": "superior_defense",
}
#: Unlinked AC1 keys whose C24 reason no longer fits the catalogue.
AC1_OPEN_CHANGED: dict[str, str] = {
    "damage_side_effects": (
        "a creature traits row holds several traits: Bound and Confer Fire "
        "Resistance are refused, not executed (cases 4-14); the Shield "
        "Guardian's row links their witnesses, the Nightmare's row carries no "
        "proof to link (its finding's 'Falls do not call the check' is stale: "
        "prose_holds.fall_shared guards a damaging fall; catalogue owner)"
    ),
    "superior_defense": (
        "its row carries no proof, and this refresh mints none: applicable "
        "cases now refuse before any die naming it, so it is a guarded "
        "candidate for a refresh that mints a proof"
    ),
}

_OVERRIDE = "override of a pinned fall component (index edited): "
#: Injected controls among the added IDs, named by C21's tracer on the
#: structural dry run: each edits the index (an override or removal of a
#: governing component) and checks the refusal, or that an unread override
#: is not refused. Linked beside the positives; no row rests on them alone.
NEGATIVES: dict[str, str] = {
    **{
        FCE
        + f"test_an_override_of_a_governing_component_refuses_its_set[{s}]": (
            _OVERRIDE + f"the {s} set refuses (incompatible), the others stand"
        )
        for s in ("fall", "fall_damage")
    },
    FCE
    + "test_a_removed_governing_component_is_missing_authority": (
        "removal of a fall_damage component: MISSING_AUTHORITY"
    ),
    **{
        FCE + "test_a_changed_damaging_fall_refuses_before_its_die_and_any_question"
        f"[{s}]": _OVERRIDE + "refused before the die and before any question"
        for s in ("fall", "fall_damage", "condition")
    },
    FCE + "test_bypassing_the_fall_certification_lets_a_changed_rule_through"
    "[guarded]": _OVERRIDE + "the guarded half of the AC1 bypass control",
    FCE
    + "test_the_ring_reads_no_damage_rule_so_its_override_lands": (
        _OVERRIDE + "over-refusal control: a damage or condition override "
        "lands under the Ring; the fall and reroll rules still refuse"
    ),
    FCE
    + "test_an_unrelated_override_leaves_the_fall_landing": (
        "override of an unrelated component: over-refusal control, the fall lands"
    ),
    FCE
    + "test_a_short_fall_rolls_nothing_and_certifies_nothing": (
        _OVERRIDE + "a fall that rolls nothing reads no pin and records none"
    ),
    FCE
    + "test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die": (
        "override of glossary.reaction: Slow Fall in an encounter refuses "
        "before the die and at the record"
    ),
    **{
        FCE + "test_a_changed_reaction_is_not_read_outside_an_encounter_or_without_"
        f"slow_fall[{s}]": "override of glossary.reaction: over-refusal control, "
        "not read outside an encounter or without Slow Fall"
        for s in ("unspent", "spent")
    },
    FCT
    + "test_a_changed_damage_rule_refuses_the_plain_move_before_its_die": (
        "override of a fall_damage component: the delivered plain move "
        "refuses before its die"
    ),
    FCT
    + "test_a_changed_reaction_refuses_slow_fall_in_an_encounter_before_its_die": (
        "override of glossary.reaction: the delivered move in a stored "
        "encounter refuses before its die"
    ),
    **{
        FCT
        + f"test_authority_changed_after_the_question_refuses_the_answer[{s}]": (
            f"the {s} rule overridden after the Slow Fall question: the answer "
            "is refused, nothing spent or written"
        )
        for s in ("reaction", "damage")
    },
    "tests/pipeline/rpg/test_ac1_contributor_comparison.py::"
    "test_dropping_aura_of_devotion_is_reported": (
        "AC1 controlled negative: Aura of Devotion dropped from the save "
        "contributors and its Immunity, the comparison reports the omissions"
    ),
}

#: Not linked, stated: bypass controls draw the die or let the changed rule
#: through by construction (they show what the guard prevents); the Order
#: cases on a binding that does not type the bonus run on C23-shaped
#: authority (the C24 refresh's precedent for untyped cases).
UNLINKED = {
    OS + "test_an_untyped_bonus_is_not_judged_at_setup": "untyped (C23) binding",
    ORS + "test_older_bindings_keep_the_role_unjudged": "older (C23) binding",
    FE + "test_a_triggered_move_refuses_a_droppable_gift_holders_fall_before_its_die"
    "[bypassed]": "a bypass control",
    FCE + "test_bypassing_the_fall_certification_lets_a_changed_rule_through"
    "[bypassed]": "a bypass control",
    SD
    + "test_dropping_the_table_entry_lets_covered_damage_run_silently": (
        "a bypass control (the SHARED_DAMAGE entry removed, covered damage rolls)"
    ),
    UF
    + "test_unloaded_it_would_be_silently_omitted": (
        "a bypass control (fiend.may_hold off, the unstated drop rolls)"
    ),
    USP
    + "test_a_binding_stating_no_subclass_plays_as_before": (
        "a binding with no Fighter subclass member (not C24's shape)"
    ),
    USP
    + "test_only_a_check_the_feature_reaches_refuses": (
        "a seam probe with Tactical Mind's hold removed: no Fighter 2+ check "
        "reaches it in play"
    ),
}
