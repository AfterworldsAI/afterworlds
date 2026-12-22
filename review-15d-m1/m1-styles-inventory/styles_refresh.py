"""Reviewed data for the M1 combat-styles inventory migration to C26 (CRD
Issue 15d, #231): what ``refresh.py`` changes, and why. Data only.

A recording: the selected release moves from recorded C25 (schema 37) to
C26 (schema 38), and the adapter and manifest move (``15b-d20-26``,
``15b-manifest-19``; ``../m1-c26-cert/``). C26 types 15 components
(``../native-c26/reports/c26-delta.json``), so their generated fields move;
``end_turn`` now governs what Loathsome Limbs reads, so six rows gain it in
``certificate_inputs``, and three routes gain Magical Effect; one exclusion
is narrowed. Two guarded rows whose rule C26 now executes (Archery, the
Troll's traits) transition to ``open`` with partial proof and a residual
(``TRANSITIONS``); M1 closes nothing and no Owner approval is implied.

Everything the repair refresh declared stays declared: its diagnostics,
negatives and unlinked IDs are carried (``../m1-repair-inventory/``).

``PENDING`` lists what must be true before the no-flag run. Until it is
empty, ``refresh.py`` refuses to write. Fragments are ASCII and never span
the release label.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE = Path(__file__).resolve().parent
#: The repair refresh's data (carried declarations).
prev = _load(
    "repair_refresh_data", HERE.parent / "m1-repair-inventory" / "repair_refresh.py"
)

BASE = "ee8e56a7"
#: (rows, linked IDs, guarded rows) of the inventory at ``BASE`` (#258).
BASE_COUNTS = (5803, 1529, 90)
#: Read by the integrated refresh after the recording step has moved the
#: header: nothing further moves there.
VERSION_CHANGE: dict[str, tuple[str, str]] = {}

#: The recorded C26's identity, filled from the recording (owned by the
#: recording peer). Unset values refuse every mode but ``--simulate``.
UNSET = "UNSET: the recorded C26's value"
RECORDED = {
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c26.json",
    "oracle_sha256": (
        "sha256:66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440"
    ),
    "projection_uuid": "e2a302e9-ace9-542f-93cb-ba29ed6a16ca",
}
#: Header fields that move, ``(BASE's, new)``; exclusions apart.
HEADER_CHANGE: dict[str, tuple[str, str]] = {
    "oracle_file": ("srd-5-2-1-corpus-8781d4e0-a3b-c25.json", RECORDED["oracle_file"]),
    "oracle_sha256": (
        "sha256:f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c",
        RECORDED["oracle_sha256"],
    ),
    "projection_uuid": (
        "bca371d8-c6cb-56de-a846-c5a08bf1e119",
        RECORDED["projection_uuid"],
    ),
    "representation_schema": (
        "5d-representation-schema-37",
        "5d-representation-schema-38",
    ),
    "adapter_version": ("15b-d20-25", "15b-d20-26"),
    "manifest_version": ("15b-manifest-18", "15b-manifest-19"),
}

#: The C26 simulation (``--simulate``): the preview's rows on the committed
#: C25 projection, which the preview cannot move.
SIMULATION = {
    "path": "review-15d-m1/native-c26/preview/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json",
    "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c26-PREVIEW.json",
    "oracle_sha256": (
        "sha256:0256ded80d4f3b7c429f2d2b7057b136ead7000901d58133cbffa523a0f37815"
    ),
}

#: The one exclusion that moves (``capability.EXCLUSIONS``), BASE's -> new.
_CREATED = (
    "Initiative ties among characters, a character joining an encounter under "
    "way, an arrival entering mid-round, and the turn an effect prints for a "
    "creature it creates other than rolling its own Initiative, beyond Animate "
    "Objects, Find Steed, Giant Insect and Summon Dragon (Split, other summoned "
    "and conjured creatures, an item's or a creature's creation{}); rolled "
    "stat-block Hit Points"
)
EXCLUSION_CHANGE = (
    _CREATED.format(""),
    _CREATED.format(
        " other than a typed Loathsome Limbs' Troll Limb, placed after its troll "
        "by end_turn"
    ),
)

#: The 15 components C26 types: ``(BASE digest, new digest)``. The new digests
#: are simulated on the preview (styles_inv_sim, 20 Dec); the recording must
#: reproduce them, or the run refuses until they are reviewed and re-pinned.
GENERATED_MOVED: dict[str, tuple[str, str]] = {
    "classes.fighter.champion.additional_fighting_style/additional_fighting_style": (
        "sha256:69df5e5e7a7d72d9a47b4e62da0975365f47e674dff5bbe8a0bd3fd902662d73",
        "sha256:a79b2dc728a9b07378bd9271a4b913e5684517a3abc8ad15070916c8c52e9af6",
    ),
    "classes.fighter.fighting_style/fighting_style": (
        "sha256:4161dcb835ba0ed495256e010a5d6cddb9654cfe3872a36042bc232d9f3c8b64",
        "sha256:79a61bf0d8ac290375af8158833e3187d317bd0a69257a915f4bef045d9bc839",
    ),
    "classes.paladin.fighting_style/blessed_warrior": (
        "sha256:51a5679ca1189e9550ee5f3c5f645127ab864c0cea074cca7f63c68074011dac",
        "sha256:a49ab843c2d07c0be32ef0b5e7148b7c1691458b23235bcca80cf1bf904970a4",
    ),
    "classes.paladin.fighting_style/fighting_style": (
        "sha256:6aebcf65cc6ee96bdd8a9ed21e7021ae5bd83c7c6e7e6fa171bb0ceb0c923fc2",
        "sha256:d777b55cd741e45cbf405ec05eadb1e9785c3ac0cb7db9d1d18ab5ca5c1c75aa",
    ),
    "classes.ranger.fighting_style/druidic_warrior": (
        "sha256:4f64b8da6f52a7e5d9b39eaad3cdf835256ca54152f32182bbe92db05916558f",
        "sha256:acfa46bcedc3c6eeec273ca6700ec8be6d38a21dc9ccaded825a74776de25467",
    ),
    "classes.ranger.fighting_style/fighting_style": (
        "sha256:d813a4e51afb5f583cc9f6d0e3b6efdc080cd507ea196209f8ec56eb98a3e609",
        "sha256:f47d2e3d538c71a76e01306411df6523579aee4349ee360ba86b8c901a2d7e51",
    ),
    "feats.archery/archery": (
        "sha256:416e0c8b76b4a71e7f3fcc9b3aa8a52b3ab66f2ebae7cd74acbb82842469b324",
        "sha256:fd9e6ae1eab2f8edb80b1d9f0474163c81c5c8e018a36f2b2f54c7297cfd2dc2",
    ),
    "feats.archery/category": (
        "sha256:72c978b84c0015dfb8dc9d4af4a59285289f5f2d5c324048370240c35745e2c8",
        "sha256:e846d9a8895183ce0bc0a2a22cda42ff3357ec0502adba88e274dd7ea968923a",
    ),
    "feats.defense/category": (
        "sha256:73a3395bd1fb73e2cdf81f09bc511aea12827a21e36cc4f275756bd3b9f121ca",
        "sha256:0831e76159755f134db113afa11ca5619bbdcb18c3f89dd61cc46c8cc529fc5f",
    ),
    "feats.defense/defense": (
        "sha256:50d3d7dfd2057c9bae92f21069010bf529d5652e7f7cbce5a7209b26fdaf8ccd",
        "sha256:be7b484fdad1b71c0864fe5376e30afd09a2c5268859ff325bcc1f00830ce891",
    ),
    "feats.great_weapon_fighting/category": (
        "sha256:1e793a6e09f9d623ff7bdd6bfb5e670e81fdc56c69336af083d667407811ed05",
        "sha256:46152ac0af35748a3b7b030d3ef6111cefb0a78e7f536a996af9dd8fa255714b",
    ),
    "feats.great_weapon_fighting/great_weapon_fighting": (
        "sha256:da49b3ff3b8a14f30ab53604a1c290b75c3968acde2b7e6eb0809d2c90d68257",
        "sha256:6da8637e612f3fae2a6e5db721e453abf36ab38dbefafae77f735d4af005d9e7",
    ),
    "feats.two_weapon_fighting/category": (
        "sha256:ec94258989a288fea3dffe37059b38e50ef178c2b650399ad53acb53656d2185",
        "sha256:0e21c50297c770fb376ee23a8c2d719dc2c134394bd446aa52872daaa8b17349",
    ),
    "feats.two_weapon_fighting/two_weapon_fighting": (
        "sha256:99067dda45dac45532df2c8f0f7c8ecfaef03307a922c59dceb6b6996aa4f10b",
        "sha256:766c342345fa6244e3507c5bda5623e7772373bc5f2533a3309c78bf59acdfe8",
    ),
    "monsters.troll.troll/traits": (
        "sha256:cdd3dcb226581b4387a28a90d235e772f32a842c14f6d9630d00e1bbcce62d74",
        "sha256:17f2f802c5e2260a74946dc69760f946456425b5cfbf1e560e55b0ab38b8e8cd",
    ),
}
#: Rows whose ``certificate_inputs`` gain exactly these labels and nothing else
#: generated moves (``capability._governing``; ``../m1-c26-cert/``): ``end_turn``
#: now reads the Bloodied procedure, Hit Points and the order; the three routes
#: that classify a forcing effect for Magic Resistance read Magical Effect.
INPUTS_GAINED: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(
        (
            "glossary.bloodied/bloodied",
            "monsters.parts_of_a_stat_block/hit_points",
            "play.combat/initiative_order",
            "play.damage_and_healing/bloodied",
            "play.damage_and_healing/hit_points",
            "play.damage_and_healing/temporary_hit_points",
        ),
        ("end_turn",),
    ),
    "glossary.magical_effect/magical_effect": (
        "creature_attack",
        "creature_save_effect",
        "weapon_attack",
    ),
}

TAG = "M1 combat styles, adapter 15b-d20-26"

ARCHERY = "feats.archery/archery"
DEFENSE = "feats.defense/defense"
GWF = "feats.great_weapon_fighting/great_weapon_fighting"
TWF = "feats.two_weapon_fighting/two_weapon_fighting"
TROLL = "monsters.troll.troll/traits"
EXHAUSTION = "glossary.exhaustion/d20_tests_affected"

EX = "tests/pipeline/rpg/test_exhaustion_d20.py::"
CERT = "tests/pipeline/rpg/test_c26_certification.py::"
PLAY = "tests/pipeline/rpg/test_fighting_style_play.py::"
LIMBS = "tests/pipeline/rpg/test_troll_limbs.py::"
CTL = "tests/pipeline/rpg/test_fighting_style_controls.py::"
_APPLIES = "test_on_c25_an_applicable_style_refuses_naming_it_before_any_die"
_NOT_APPLIES = "test_on_c25_an_inapplicable_style_never_blocks_the_attack"
_SHAPE = "test_a_typed_style_of_another_shape_refuses_naming_it"
_NO_VALUE = "test_an_untyped_binding_reads_no_style_value"
#: Each style row's negative controls: the selected C26 with the style facts
#: removed (C25 as recorded) or rewritten to a shape C26 does not record.
STYLE_CONTROLS: dict[str, list[str]] = {
    ARCHERY: [
        CTL + t
        for t in (
            "test_the_untyped_binding_types_no_style_fact",
            f"{_NO_VALUE}[feats.archery]",
            f"{_SHAPE}[archery-melee]",
            f"{_APPLIES}[archery-longbow]",
            f"{_NOT_APPLIES}[archery-melee]",
            f"{_NOT_APPLIES}[archery-thrown-melee-weapon]",
        )
    ],
    DEFENSE: [
        CTL + t
        for t in (
            f"{_NO_VALUE}[feats.defense]",
            f"{_SHAPE}[defense-heavy-only]",
            f"{_NOT_APPLIES}[defense-attacking]",
            "test_on_c25_defense_refuses_only_an_armored_target",
        )
    ],
    GWF: [
        CTL + t
        for t in (
            f"{_NO_VALUE}[feats.great_weapon_fighting]",
            f"{_SHAPE}[gwf-faces]",
            f"{_SHAPE}[gwf-hands]",
            f"{_SHAPE}[gwf-props]",
            f"{_APPLIES}[gwf-greatsword]",
            f"{_APPLIES}[gwf-versatile-two-hands]",
            f"{_NOT_APPLIES}[gwf-versatile-one-hand]",
            f"{_NOT_APPLIES}[gwf-one-handed-weapon]",
        )
    ],
    TWF: [
        CTL + t
        for t in (
            f"{_NO_VALUE}[feats.two_weapon_fighting]",
            f"{_SHAPE}[twf-of]",
            f"{_NOT_APPLIES}[twf-ordinary-attack]",
            "test_on_c25_two_weapon_fighting_with_the_modifier_already_in_plays",
        )
    ],
}
SHEET = "tests/services/dnd5e_state/test_fighting_style.py"
F_STYLE = "classes.fighter.fighting_style/fighting_style"
CH_STYLE = (
    "classes.fighter.champion.additional_fighting_style/additional_fighting_style"
)
P_STYLE = "classes.paladin.fighting_style/fighting_style"
BLESSED = "classes.paladin.fighting_style/blessed_warrior"
R_STYLE = "classes.ranger.fighting_style/fighting_style"
DRUIDIC = "classes.ranger.fighting_style/druidic_warrior"
A1 = prev.A1

#: Guarded rows at BASE whose claim C26 changes: each now executes where its
#: rule applies, so the blanket refusal the guard recorded is no longer the
#: claim. Each reopens (never closes) with a partial proof (``ADDED``) and an
#: ``Open:`` residual (``APPENDS``). No Owner approval is recorded or implied.
TRANSITIONS: dict[str, str] = {
    ARCHERY: (
        "CRD Issue 15d (#231) M1 on the recorded C26 (adapter 15b-d20-26): "
        "Archery is typed and executed where its clause applies, so the C23 "
        "holder-wide refusal no longer describes play; reopened with partial "
        "proof and the residual in the note. Not playable: M1 closes no row."
    ),
    TROLL: (
        "CRD Issue 15d (#231) M1 on the recorded C26 (adapter 15b-d20-26): "
        "Loathsome Limbs is typed and executed, so the Slashing hold that "
        "guarded it applies only to a binding that does not type it; reopened "
        "with partial proof and the residual in the note. Not playable: M1 "
        "closes no row."
    ),
}

#: Rows proved at BASE whose generated evidence moves (pinned above): each
#: proof is rebound to the new digest only with a reviewed restatement here
#: and a new selected-binding witness in ``ADDED``.
APPENDS: dict[str, str] = {
    ARCHERY: (
        f"Since the {TAG}: C26 types Archery (weapon_attack_roll_bonus, +2 with "
        "a Ranged weapon) and play reads it only where the clause applies "
        "(grants.fighting_style): a Fighter holding it through its Fighting "
        "Style feature adds +2 to a Ranged weapon's attack roll, with "
        "Advantage and on a Critical Hit, never to a thrown Melee weapon or a "
        "melee attack; the attack certifies the feat, the style feature and "
        "the class, and an override of any of them refuses before any die "
        "only where Archery applies; a Champion's second style certifies its "
        "own feature; a binding that does not type it refuses an applicable "
        "case by name before any die and plays an inapplicable one; an "
        "invented pick never adds. Reopened from guarded_refusal: the refusal "
        "is no longer holder-wide. Open: no Paladin or Ranger attack witnesses "
        "their style features; an ASI-slot Archery still refuses by name (no "
        "typed prerequisite is read). The sheet choice and its replacement "
        "are witnessed on the style feature rows."
    ),
    TROLL: (
        f"Since the {TAG}: C26 types Loathsome Limbs (creature_limb_severance) "
        "and it executes (troll_limbs): each hit's Slashing, after responses "
        "and temporary Hit Points included, is tallied for the active turn; "
        "at any turn's end a typed Troll that took 15 or more Slashing in that "
        "turn and is Bloodied (0 Hit Points included) and alive, with a use "
        "left, spends one of its 4 a day, takes one Exhaustion level per "
        "missing limb (its own D20 Tests at -2 a level) and creates a Troll "
        "Limb placed right after it in the order; two hits in one turn add up "
        "(a second damaging operation is no longer held); its next Hit Point "
        "regain regrows the limbs and lowers that Exhaustion, and suppressed "
        "Regeneration does not; the Troll's and the limb's templates are "
        "certified before any die and recorded. The Slashing hold above now "
        "applies only to a binding that does not type the trait (C25 "
        "controls); the delivered Longsword Turns and the Slashing cases above "
        "now roll and tally on C26, each with its C25 hold kept as a control. "
        "A severance taking it to Exhaustion 6 kills no Troll: Regeneration's "
        "'dies only if' is the specific rule that supersedes Exhaustion's "
        "general death (playing-the-game.md:105), and the case is unreachable "
        "in play (only this trait gives a creature Exhaustion levels, at most "
        "4). Reopened from guarded_refusal: the trait executes. Open: the limb "
        "takes the printed 14 Hit Points, has no map "
        "token, and Troll Spawn is not executed; the delivered Turn's binding "
        "and authority index are rig stand-ins."
    ),
}
NOTE_EDITS: dict[str, list[tuple[str, str, str]]] = {
    TROLL: [
        (
            "Guarded on the recorded",
            "Reopened on the recorded",
            "the row transitions to open on C26",
        )
    ],
}

_CERTIFIES = (
    "the attack or AC certifies the feat, the style feature and the class, and "
    "an override of what it rests on refuses before any die where it applies"
)
#: Rows with no proof at BASE that this refresh proves, staying ``open``.
MINTED: dict[str, str] = {
    EXHAUSTION: (
        f"Partial on the {TAG}: Exhaustion's typed D20 Test reduction (scaling, "
        "condition level, decrease, threshold 0; amount read from the fact) "
        "is summed over every instance, held or external (level 1 -2, level 3 "
        "-6), and taken from a character's weapon attack and save, a creature's "
        "attack, save and Initiative (an exhausted Troll groups apart), a dying "
        "character's death save (its natural 1 and 20 stay the die's) and a "
        "fixed-DC check (also as an adapter-resolved record); a target's "
        "Exhaustion no longer refuses or changes an attack roll; an untyped fact "
        "refuses as missing authority. Open: no delivered Turn witnesses it; a "
        "character's Initiative and contests take it through changed code with "
        "no linked witness; a total level of 6 (death) refuses; passive scores "
        "and Grapple or Shove escapes are unaudited."
    ),
    DEFENSE: (
        f"Partial on the {TAG}: C26 types Defense (+1 AC while wearing armor) "
        "and a Fighter holding it through its style feature gains +1 AC in "
        "armor, on and off its turn (a creature's attack meets the raised AC), "
        f"never with a Shield alone or unarmored; {_CERTIFIES}; a binding that "
        "does not type it refuses only an armored target; an invented pick "
        "never adds. Open: no Paladin or Ranger AC witnesses their style "
        "features; an ASI-slot Defense refuses by name. The sheet choice and "
        "its replacement are witnessed on the style feature rows."
    ),
    GWF: (
        f"Partial on the {TAG}: C26 types Great Weapon Fighting and a Fighter "
        "holding it through its style feature counts each damage die of 1 or 2 "
        "as 3 on a Melee weapon held in two hands (Two-Handed, or Versatile "
        "gripped two-handed), critical dice included, keeping the raw faces; "
        "a reported total that hides the faces is refused and the API asks "
        "for them, a single die's total is accepted; direct and resumed "
        f"sequences agree; {_CERTIFIES}; a binding that does not type it "
        "refuses an applicable case by name and plays an inapplicable one. "
        "Open: it is applied without asking (never worse for the player); a "
        "pending roll stored before faces_counted existed does not resume "
        "(sequence integrity, unmitigated); no Paladin or Ranger witness."
    ),
    TWF: (
        f"Partial on the {TAG}: C26 types Two-Weapon Fighting and a Fighter "
        "holding it through its style feature adds a positive ability "
        "modifier to the Light property's extra attack, Nick's included, both "
        "alone and in an ordinary turn, and is not read when the modifier is "
        f"already added; {_CERTIFIES}; a binding that does not type it plays "
        "an ordinary attack. Open: no Paladin or Ranger witness; an ASI-slot "
        "pick refuses by name."
    ),
    F_STYLE: (
        f"Partial on the {TAG}: C26 types the Fighter's Fighting Style feature "
        "(fighting_style_feat_choice: one Fighting Style feat, replaceable on a "
        "Fighter level gain). Setup and the sheet judge it from the gained "
        "feature: a legal pick stands and is held in play; an unmade style is "
        "asked for with every style feat and blocks nothing; an invented, "
        "duplicate or surplus feat is named and removable; a legacy feat cited "
        "to the feature alone is held; a revision is refused only for a fault "
        "it adds; a legacy invented style is repaired in one request; a "
        "Fighter 2 or 5 gain may replace the style through a player die and "
        "reload, or keep it, or leave an unmade one pending; a Rogue entering "
        "Fighter is refused on the sheet; over the published store's player "
        "routes Defense is chosen (+1 AC on reload), refusals write nothing, "
        "and Fighter 2 replaces it with Archery. On C25 (by path) nothing is "
        "judged or offered. Open: a first Fighter level as a new class stays "
        "refused (not admitted); Champion levels 3 to 6 and the Paladin and "
        "Ranger level gains are not admitted, so no gain witnesses them."
    ),
    CH_STYLE: (
        f"Partial on the {TAG}: C26 types Additional Fighting Style (one more "
        "Fighting Style feat at Champion 7, not replaceable): the Champion's "
        "pick must differ from the Fighter's, and one cited before Champion 7 "
        "is mastery_legality's finding; in play the second style certifies its "
        "own feature. Open: Champion 7 is reached only by setup at that level "
        "(no admitted gain reaches it)."
    ),
    P_STYLE: (
        f"Partial on the {TAG}: C26 types the Paladin's Fighting Style feature "
        "(one Fighting Style feat, or the Blessed Warrior option): a legal "
        "Paladin 2 pick stands; an unmade style is asked for with the feats "
        "and the option; picks are made whole and validated; the sheet offers "
        "the style and the pick survives reload; a Paladin level does not "
        "replace it. Open: no Paladin attack or AC witnesses the style in "
        "play; no Paladin level gain is admitted."
    ),
    BLESSED: (
        f"Partial on the {TAG}: C26 types Blessed Warrior "
        "(fighting_style_cantrip_option: two Cleric cantrips instead of the "
        "feat): two distinct Cleric-list cantrips are taken, an off-list or "
        "repeated one and a single one are refused, and a legal pick leaves "
        "setup's problem list unchanged. Open: casting the cantrips (no "
        "general spellcasting family) and swapping them on a level gain (no "
        "Paladin gain admitted)."
    ),
    R_STYLE: (
        f"Partial on the {TAG}: C26 types the Ranger's Fighting Style feature "
        "(one Fighting Style feat, or the Druidic Warrior option); its option "
        "is judged on a Ranger 2 sheet. Open: no Ranger style feat pick, "
        "attack or AC is witnessed; no Ranger level gain is admitted."
    ),
    DRUIDIC: (
        f"Partial on the {TAG}: C26 types Druidic Warrior (two Druid cantrips "
        "instead of the feat): two Druid-list cantrips are taken and an "
        "off-list one is refused. Open: casting them (no general spellcasting "
        "family) and swapping them on a level gain (no Ranger gain admitted)."
    ),
    **{
        f"{feat}/category": (
            f"Partial on the {TAG}: C26 types this feat's Fighting Style "
            "category (fighting_style_feat), which every style feature reads: "
            "it is offered with the other style feats, over the published "
            "store's player routes too, and a feat without the category is "
            "named and refused as not a Fighting Style feat. Open: an ASI-slot "
            "pick of a Fighting Style feat refuses by name (no typed "
            "prerequisite is read)."
        )
        for feat in (ARCHERY.split("/")[0], DEFENSE.split("/")[0])
        + (GWF.split("/")[0], TWF.split("/")[0])
    },
}
_SHEET_IDS = {
    "c25": "test_c25_judges_nothing_and_offers_nothing",
    "legal": "test_a_legal_pick_stands_and_is_held_in_play",
    "unmade": "test_an_unmade_style_is_asked_for_with_every_style_feat",
    **{
        f"invented{i}": "test_invented_duplicate_and_extra_feats_are_named_and_"
        f"removable[feats{i}-{why}]"
        for i, why in enumerate(
            ("not a Fighting Style feat", "already held", "grants 1")
        )
    },
    "champion": "test_the_champions_additional_style_differs_from_the_fighters",
    "before7": "test_an_additional_style_before_champion_7_is_mastery_legalitys_"
    "finding",
    "blessed": "test_blessed_warrior_takes_two_list_cantrips_instead_of_the_feat",
    "whole": "test_picks_are_made_whole_and_validated",
    "legacy": "test_a_legacy_feat_cited_to_the_feature_alone_is_held",
    "druidic": "test_druidic_warrior_takes_two_druid_cantrips",
    "revision": "test_a_revision_is_refused_only_for_a_fault_it_adds",
    "replace": "test_a_fighter_level_may_replace_the_fighters_style_only",
    "pending": "test_an_unchosen_style_is_offered_with_a_level_and_may_stay_pending",
    "new_class": "test_a_first_fighter_level_as_a_new_class_stays_refused",
    "setup": "test_setup_notes_an_unmade_style_and_refuses_an_invented_one",
    "reload": "test_the_sheet_offers_the_style_and_the_pick_survives_reload",
    "repair": "test_a_legacy_invented_style_is_repaired_to_a_legal_one_in_one_"
    "request",
    "die": "test_a_fighter_level_replaces_the_style_through_a_player_die_and_reload",
    "keep": "test_a_fighter_level_keeps_the_style_when_none_is_picked",
    "rogue": "test_the_sheet_refuses_a_rogue_entering_fighter",
}
HTTP = (
    "tests/ingestion/mechanical/test_fighting_style_on_published_release.py::"
    "test_a_fighting_style_is_chosen_played_and_replaced_over_http"
)


def _sheet(*keys: str) -> list[str]:
    return [f"{SHEET}::{_SHEET_IDS[k]}" for k in keys]


#: Each Fighting Style feature, option and category row's real C26 witnesses
#: (``../m1-styles-sheet/evidence.md``: 23 and 1 passed on C26).
SHEET_ADDED: dict[str, list[str]] = {
    F_STYLE: [
        *_sheet(
            "c25",
            "legal",
            "invented0",
            "invented1",
            "invented2",
            "legacy",
            "revision",
            "replace",
            "pending",
            "new_class",
            "repair",
            "die",
            "keep",
            "rogue",
        ),
        HTTP,
    ],
    CH_STYLE: [
        *_sheet("champion", "before7"),
        PLAY + "test_a_champions_second_style_certifies_its_own_feature",
    ],
    P_STYLE: _sheet("legal", "unmade", "whole", "replace", "setup", "reload"),
    BLESSED: _sheet("blessed", "setup"),
    R_STYLE: _sheet("druidic"),
    DRUIDIC: _sheet("druidic"),
    **{
        f"{f.split('/')[0]}/category": [*_sheet("unmade", "invented0"), HTTP]
        for f in (ARCHERY, DEFENSE, GWF, TWF)
    },
}
ADDED: dict[str, list[str]] = {
    **SHEET_ADDED,
    EXHAUSTION: [
        EX + "test_unexhausted_is_zero_and_each_level_takes_two",
        EX + "test_held_and_external_levels_are_cumulative",
        EX + "test_level_six_is_death_and_refuses",
        EX + "test_an_untyped_reduction_refuses_rather_than_being_ignored",
        EX + "test_an_exhausted_troll_attacks_with_its_roll_reduced",
        EX + "test_an_exhausted_troll_saves_with_its_roll_reduced",
        EX + "test_an_exhausted_troll_rolls_initiative_apart_and_lower",
        EX + "test_an_exhausted_character_attacks_with_its_roll_reduced",
        EX + "test_a_targets_exhaustion_leaves_the_attack_roll_alone",
        EX + "test_the_natural_face_is_unchanged",
        EX + "test_a_death_save_is_reduced_but_its_naturals_stand",
        "tests/pipeline/rpg/test_bounded_checks.py::"
        "test_exhaustion_reduces_the_check_total_by_two_a_level",
        "tests/pipeline/rpg/test_saves.py::"
        "test_exhaustion_reduces_the_save_and_unrecorded_conditions_are_missing_state",
    ],
    **{
        ident: [*(PLAY + t for t in play), *STYLE_CONTROLS[ident]]
        for ident, play in (
            (
                ARCHERY,
                (
                    "test_the_selected_binding_is_the_contract",
                    "test_style_value_reads_the_contract_facts[feats.archery]",
                    "test_an_invented_style_never_adds_and_never_blocks_an_"
                    "inapplicable_attack",
                    "test_a_style_feat_through_another_feat_choice_takes_the_generic_"
                    "check",
                    "test_archery_adds_to_a_ranged_weapon_attack_roll",
                    "test_archery_with_advantage_and_on_a_critical",
                    "test_archery_never_touches_a_thrown_melee_weapon_or_a_melee_attack",
                    "test_two_styles_apply_together",
                    "test_removing_the_style_reader_is_detected",
                    "test_a_held_style_certifies_its_feat_feature_and_class",
                    "test_an_override_of_what_a_style_rests_on_refuses_it"
                    "[classes.fighter.fighting_style]",
                    "test_an_override_of_what_a_style_rests_on_refuses_it"
                    "[classes.fighter]",
                    "test_an_override_of_what_a_style_rests_on_refuses_it"
                    "[feats.archery]",
                    "test_an_overridden_style_feature_refuses_in_play_only_where_it_"
                    "applies",
                    "test_a_champions_second_style_certifies_its_own_feature",
                ),
            ),
            (
                DEFENSE,
                (
                    "test_style_value_reads_the_contract_facts[feats.defense]",
                    "test_defense_adds_to_an_armored_ac_on_and_off_turn",
                    "test_an_invented_defense_never_adds",
                    "test_two_styles_apply_together",
                    "test_an_override_of_what_a_style_rests_on_refuses_it"
                    "[feats.defense]",
                ),
            ),
            (
                GWF,
                (
                    "test_style_value_reads_the_contract_facts"
                    "[feats.great_weapon_fighting]",
                    "test_great_weapon_fighting_counts_low_damage_dice_as_three",
                    "test_great_weapon_fighting_counts_every_critical_die",
                    "test_great_weapon_fighting_needs_two_hands_on_a_versatile_weapon",
                    "test_great_weapon_fighting_refuses_a_total_that_hides_the_faces",
                    "test_great_weapon_fighting_in_a_sequence_direct_and_resumed[hit]",
                    "test_great_weapon_fighting_in_a_sequence_direct_and_resumed"
                    "[critical]",
                    "test_the_api_asks_for_faces_before_accepting_a_total[gwf-2d6]",
                    "test_the_api_asks_for_faces_before_accepting_a_total"
                    "[gwf-critical-4d6]",
                    "test_the_api_asks_for_faces_before_accepting_a_total"
                    "[gwf-single-die]",
                    "test_the_api_asks_for_faces_before_accepting_a_total"
                    "[unstyled-2d6]",
                    "test_only_a_great_weapon_fighting_damage_roll_asks_for_faces",
                ),
            ),
            (
                TWF,
                (
                    "test_style_value_reads_the_contract_facts"
                    "[feats.two_weapon_fighting]",
                    "test_two_weapon_fighting_on_the_extra_attack_alone[light]",
                    "test_two_weapon_fighting_on_the_extra_attack_alone[nick]",
                    "test_two_weapon_fighting_adds_the_modifier_to_lights_extra_"
                    "attack[light]",
                    "test_two_weapon_fighting_adds_the_modifier_to_lights_extra_"
                    "attack[nick]",
                    "test_two_weapon_fighting_is_not_asked_when_the_modifier_is_"
                    "already_in",
                ),
            ),
        )
    },
    TROLL: [
        *(
            LIMBS + t
            for t in (
                "test_c25_types_no_severance_so_the_prose_hold_stands",
                "test_the_reader_takes_the_contracts_values",
                *(
                    f"test_a_shape_not_executed_refuses_before_any_die[change{i}]"
                    for i in range(4)
                ),
                "test_a_damaged_troll_takes_slashing_with_no_hold",
                "test_slashing_accumulates_across_hits_in_one_turn_and_resets_in_another",
                "test_only_the_slashing_part_counts_and_after_its_responses",
                "test_slashing_absorbed_by_temporary_hit_points_was_still_taken",
                "test_damage_with_no_turn_active_is_during_no_turn",
                "test_an_unstamped_tally_never_lands",
                "test_a_bloodied_troll_ending_a_turn_with_15_slashing_loses_a_limb",
                "test_no_limb_is_severed_otherwise[60-hits0-5-14 Slashing]",
                "test_no_limb_is_severed_otherwise[80-hits1-5-not Bloodied (79 of 94)]",
                "test_no_limb_is_severed_otherwise"
                "[52-hits2-6-the tally is another turn's]",
                "test_bloodied_at_the_end_counts_whatever_it_was_when_hit",
                "test_healed_out_of_bloodied_before_the_end_keeps_its_limb",
                "test_a_troll_at_0_is_bloodied_and_still_loses_a_limb",
                "test_a_dead_troll_loses_no_limb",
                "test_four_a_day_then_nothing_and_exhaustion_counts_the_missing_limbs",
                "test_a_troll_with_no_recorded_counters_records_them_on_its_first_use",
                "test_two_trolls_each_judged_on_their_own_tally",
                "test_exhaustion_6_by_severance_kills_no_troll_and_regrowth_lowers_it",
                "test_regenerating_grows_the_limbs_back_and_ends_their_exhaustion",
                "test_suppressed_regeneration_regains_nothing_so_no_limb_regrows",
                "test_another_creatures_turn_ending_severs_the_trolls_limb",
                "test_an_ordinary_turn_end_creates_nothing",
                "test_the_limb_acts_immediately_after_the_troll"
                "[2-1-2-1-the troll's own turn just ended: the limb is next]",
                "test_the_limb_acts_immediately_after_the_troll"
                "[3-1-4-1-a later combatant's turn: the limb waits a round]",
                "test_the_limb_acts_immediately_after_the_troll"
                "[1-1-1-1-before the troll's turn this round: after it]",
                "test_a_last_trolls_limb_acts_before_the_round_wraps",
                "test_a_second_limb_follows_the_first",
                "test_two_trolls_limbs_each_follow_their_own_troll",
                "test_a_creator_outside_the_order_or_no_fight_places_nothing",
                "test_the_placement_replays_from_the_log",
                "test_the_severance_records_the_certified_troll_and_limb_digests",
                *(
                    "test_an_overridden_troll_or_limb_refuses_either_edge_before_"
                    f"any_die[{k}]"
                    for k in ("troll_record", "limb_record", "troll_component")
                ),
                "test_an_unrelated_override_leaves_the_lifecycle_certified",
                "test_an_untyped_troll_certifies_nothing_and_keeps_the_hold",
                "test_the_regeneration_that_regrows_records_the_same_digests",
                "test_a_limbless_troll_rolls_at_minus_2_until_its_limb_regrows",
                "test_a_tally_from_an_ended_fight_never_counts_in_the_next",
                "test_two_slashing_hits_in_one_turn_add_up_and_its_end_severs",
                "test_an_untyped_troll_keeps_its_hold_on_a_second_hit",
                "test_an_overridden_troll_this_turn_never_reached_blocks_no_ones_end",
                "test_a_severance_the_preflight_did_not_foresee_is_certified_before_"
                "effects",
            )
        ),
        "tests/pipeline/orchestrator/test_troll_limbs_turn.py::"
        "test_a_troll_loses_a_limb_when_the_fighters_turn_ends_a_turn_later",
        "tests/pipeline/rpg/test_prose_holds.py::test_two_hits_on_a_typed_troll_roll",
        "tests/pipeline/rpg/test_prose_holds.py::"
        "test_an_untyped_troll_still_needs_a_later_turn",
        *(
            "tests/pipeline/orchestrator/test_m1_contributor_turns.py::"
            f"test_a_longsword_on_a_troll_and_loathsome_limbs[untyped-{p}]"
            for p in ("longsword-bloodied", "longsword-unhurt", "sickle-unhurt")
        ),
    ],
}

#: AC1 keys new since BASE, each linked to its row (sentence appended).
AC1_NEW: dict[str, str] = {
    "exhaustion_d20": EXHAUSTION,
    "defense": DEFENSE,
    "great_weapon_fighting": GWF,
    "two_weapon_fighting": TWF,
}
#: AC1 controls new since BASE and the linked keys each proves.
AC1_CONTROLS_NEW: dict[str, tuple[str, ...]] = {
    "test_bypassing_the_exhaustion_reduction_is_reported": ("exhaustion_d20",),
    "test_bypassing_the_fighting_styles_is_reported": (
        "archery",
        "defense",
        "great_weapon_fighting",
        "two_weapon_fighting",
    ),
}
#: AC1 keys new since BASE, or whose unlinked reason the batch made untrue,
#: each stated unlinked.
AC1_OPEN_CHANGED: dict[str, str] = {
    "base_armor_class": (
        "a base Armor Class group found by the C26 AC scan (Barbarian and Monk "
        "Unarmored Defense, Draconic Resilience: three rows, C22 typed bases), "
        "not a bonus to a roll; its rows' claims are not changed by this batch, "
        "so it is linked in a later refresh"
    ),
    "rage_damage": (
        "found by the C26 damage scan, already executed on the C19 Rage route; "
        "its row (classes.barbarian.rage/rage_damage) is guarded and unchanged "
        "by this batch, so it is linked in a later refresh"
    ),
    "magic_resistance": (
        "a creature trait group (each stat block's traits row holds several "
        "traits): a save forced by an entry prose_holds.MAGICAL_EFFECTS lists "
        "takes the holder's Advantage, a nonmagical one rolls plainly, and a "
        "caller that does not say refuses by name; the Legendary Resistance "
        "holders still refuse by that name (m1-magic)"
    ),
}

#: The Troll row's BASE witness the AC1 owner removed (its assertion moved).
DROPPED: dict[str, str] = {
    "tests/pipeline/rpg/test_prose_holds.py::"
    "test_a_second_hit_on_a_held_target_needs_a_later_turn[target2]": (
        "the Troll parameter is gone: on C26 two hits on a typed Troll roll "
        "(test_two_hits_on_a_typed_troll_roll); the C25 hold lives on in "
        "test_an_untyped_troll_still_needs_a_later_turn"
    ),
}
#: Carried, plus Exhaustion's fact removed from the index (traced injected).
NEGATIVES: dict[str, str] = {
    **prev.NEGATIVES,
    EX
    + "test_an_untyped_reduction_refuses_rather_than_being_ignored": (
        "removes the typed d20_tests_affected fact: an untyped reduction "
        "refuses as missing authority"
    ),
    **{
        LIMBS
        + f"test_a_shape_not_executed_refuses_before_any_die[change{i}]": (
            "the Troll's typed severance fact rewritten to a shape C26 does not "
            "record: refused before any die"
        )
        for i in range(4)
    },
    **{
        LIMBS
        + f"test_an_overridden_troll_or_limb_refuses_either_edge_before_any_die[{k}]": (
            "an override of the Troll or its limb: either edge refuses before "
            "any die"
        )
        for k in ("troll_record", "limb_record", "troll_component")
    },
    LIMBS
    + "test_an_overridden_troll_this_turn_never_reached_blocks_no_ones_end": (
        "an overridden Troll refuses only the end that would sever it"
    ),
    LIMBS
    + "test_a_severance_the_preflight_did_not_foresee_is_certified_before_effects": (
        "bypass control: an overridden Troll the end check skipped refuses at "
        "the end before any effect"
    ),
    LIMBS
    + "test_the_regeneration_that_regrows_records_the_same_digests": (
        "the regrowing Regeneration records the lifecycle digests, and refuses "
        "once the limb record is overridden"
    ),
}
NEGATIVES.update(
    dict.fromkeys(
        (t for ts in STYLE_CONTROLS.values() for t in ts),
        "the selected C26 with the style facts removed (C25 as recorded) or "
        "rewritten: an applicable case refuses by name before any die, an "
        "inapplicable one plays",
    )
)
DIAGNOSTICS: dict[str, str] = {
    **prev.DIAGNOSTICS,
    PLAY
    + "test_removing_the_style_reader_is_detected": (
        "the attack's style reader bypassed (monkeypatched, unseen by the "
        "tracer): Archery's +2 disappears, so the comparison detects it"
    ),
}

_MAGIC = (
    "Magic Resistance on its 34 holders: AC1 magic_resistance is an unlinked "
    "creature trait group, so one member's case cannot guard a row"
)
#: Not linked, stated (the repair refresh's carried).
UNLINKED: dict[str, str] = {
    **prev.UNLINKED,
    "tests/ingestion/mechanical/test_fighting_style_and_limb_facts.py": (
        "schema 38 payload shapes: representation, no rule row's play claim"
    ),
    "tests/pipeline/rpg/test_magic_resistance.py": _MAGIC,
    A1 + "test_dropping_the_roars_magic_label_is_reported_as_an_omission": _MAGIC,
    A1 + "test_ignoring_the_classification_is_reported": _MAGIC,
    A1 + "test_labelling_the_breath_magical_grants_advantage_and_is_reported": _MAGIC,
    CERT[:-2]: (
        "certification of the governing sets on the selected C26 "
        "(../m1-c26-cert/): certificate inputs, not a rule row's play claim"
    ),
    "tests/persistence/test_migration_0061_placed_after_events.py": (
        "the placed_after edge migration: persistence, no rule row"
    ),
    EX
    + "test_speed_counts_held_and_external_levels": (
        "Exhaustion's Speed reduction, unchanged (a regression): another "
        "component, not claimed here"
    ),
}

#: What must hold before the no-flag run (``refresh.py`` refuses until empty).
#: Clear an item only by meeting it; each names its owner. Met 22 Dec: the
#: Troll suites (50 passed, ../m1-troll/), the AC1 catalogue and comparison
#: (.claude-pr/m1-styles-scratch/ac1.md), the restated Troll witnesses (11
#: passed) and the split Fighting Style files (59 passed), all focused runs
#: on the selected C26. The no-flag run itself runs every linked ID.
PENDING: list[str] = []
