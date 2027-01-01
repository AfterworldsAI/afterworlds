"""CRD Issue 15d (#231) M1 AC2: repairs that needed a second request, and a
Fighting Style feat taken through an Ability Score Improvement, on the
selected C27.

* **Identical faulty entries** (``m1-choice-repair`` R3). Two identical
  faulty class cantrips shared one repair key, so the sheet offered two
  indistinguishable choices and only one could be made per request. They are
  now one choice taking one pick per entry; a lone "Remove" removes every
  identical faulty entry. Siblings of the same shared-key family: two
  identical Fighting Style entries (one key removes each faulty one, never a
  standing one) and a Weapon Mastery kind chosen twice (removing the repeat
  keeps the kind).
* **A Weapon Mastery choice the sheet can always complete**: never asked for
  more picks than it offers.
* **The Ability Score Improvement route** (``classes.md``:288 "or another
  feat of your choice for which you qualify"; ``feats.md``:87 "Fighting
  Style Feat (Prerequisite: Fighting Style Feature)"). Setup accepted a
  Wizard 4 with Archery through its Ability Score Improvement (no Fighting
  Style feature), and judged nothing about a Fighter's. Each is judged now
  from typed authority: the source's ``feat_choice``, the feat's
  ``fighting_style_feat`` and the character's gained style features.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgHitPointEvidenceDTO
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.oracle import COMMITTED_ORACLE_DIR
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    SpellAccess,
)
from afterworlds.pipeline.rpg import fighting_style as fs
from afterworlds.pipeline.rpg import mastery_legality as ml
from afterworlds.pipeline.rpg import order_roles
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_order_cantrip_evidence import _access
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_fighting_style import (
    ARCHERY,
    BLESSED,
    DEFENSE,
    F_STYLE,
    _cantrip,
    _feat,
    cleric_cantrips,
    fighter,
    paladin,
    with_,
)
from tests.services.dnd5e_state.test_m1_feat_legality import _wizard
from tests.services.dnd5e_state.test_mastery_legality import (
    FIGHTER_WM,
    GREATAXE,
    HANDAXE,
    LONGBOW,
    _choice,
    _kinds,
    _mastery,
)
from tests.services.dnd5e_state.test_order_role_sheet import (
    GUIDANCE,
    ORDER,
    PROTECTOR,
    _cleric,
    _request,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import seeded

Seeder = Callable[..., None]
CLERIC = "classes.cleric"
FIRE_BOLT, MENDING = "spells.fire_bolt", "spells.mending"
GWF = "feats.great_weapon_fighting"


def _cls(spell: str, component: str | None = None) -> SpellAccess:
    return SpellAccess(
        pool_id=CLERIC,
        spell_record_key=spell,
        mode="cantrip_known",
        source=GrantSource(record_key=CLERIC, component_key=component),
    )


def _stem(old: str, component: str | None = None) -> str:
    return f"{order_roles.CANTRIP_PREFIX}{CLERIC}:{component or '-'}:{old}:"


def _protector(*access: SpellAccess) -> Dnd5eCharacterState:
    """A legal Cleric 1 who chose Protector, with *access* added."""
    index = selected_index()
    trained, _ = order_roles.chosen(index, _cleric(), (PROTECTOR,))
    assert order_roles.failures(index, trained) == ()
    return trained.model_copy(
        update={"spell_access": (*(trained.spell_access or ()), *access)}
    )


def _known(state: Dnd5eCharacterState, spell: str) -> int:
    return sum(
        a.spell_record_key == spell and a.mode == "cantrip_known"
        for a in state.spell_access or ()
    )


# -- identical faulty class cantrips: one choice, one request ---------------


def test_two_identical_off_list_cantrips_are_one_choice_made_in_one_request() -> None:
    index = selected_index()
    state = _protector(_cls(FIRE_BOLT), _cls(FIRE_BOLT))
    assert len(order_roles.failures(index, state)) == 1  # one fault, named once
    (choice,) = order_roles.choices(index, state)
    assert choice.remaining == 2 and "recorded 2 times" in choice.kind
    a, b = (o.key for o in choice.options[:2])
    assert all(o.key.startswith(_stem(FIRE_BOLT)) for o in choice.options)
    after, changes = order_roles.chosen(index, state, (a, b))
    assert len(changes) == 2 and _known(after, FIRE_BOLT) == 0
    assert _known(after, a.rsplit(":", 1)[-1]) == _known(after, b.rsplit(":", 1)[-1])
    assert order_roles.failures(index, after) == ()
    # A key twice, or more picks than entries, is refused with nothing done.
    for keys in ((a, a), (a, b, choice.options[2].key)):
        with pytest.raises(InvalidStateError):
            order_roles.chosen(index, state, keys)
    # One pick still repairs one entry; the other stays offered.
    partial, _ = order_roles.chosen(index, state, (a,))
    assert _known(partial, FIRE_BOLT) == 1
    (rest,) = order_roles.choices(index, partial)
    assert rest.remaining == 1


def test_identical_wrong_citations_keep_one_and_replace_the_other() -> None:
    """Mending on the Cleric list, cited twice to an unrelated component:
    "Keep" re-cites one and the other takes a different cantrip, together."""
    index = selected_index()
    state = _protector(_cls(MENDING, "spellcasting"), _cls(MENDING, "spellcasting"))
    (choice,) = order_roles.choices(index, state)
    keep = _stem(MENDING, "spellcasting") + MENDING
    other = next(o.key for o in choice.options if o.key != keep)
    assert keep in {o.key for o in choice.options} and choice.remaining == 2
    after, _ = order_roles.chosen(index, state, (keep, other))
    assert _known(after, MENDING) == 1
    assert order_roles.failures(index, after) == ()
    # Keeping both would know Mending twice.
    with pytest.raises(InvalidStateError):
        order_roles.chosen(index, state, (keep, keep))


def test_a_lone_removal_takes_every_identical_entry_and_spares_the_legal_one() -> None:
    """Guidance cited twice to the Thaumaturge role of a Divine Order a Wizard
    never gained: nothing may replace it, so "Remove" takes both; the
    Wizard's own cantrips stay."""
    index = selected_index()
    wizard = legal_character(index, "classes.wizard", 1)
    own = list(wizard.spell_access or ())
    invented = _access("thaumaturge", GUIDANCE)
    state = wizard.model_copy(update={"spell_access": (*own, invented, invented)})
    (choice,) = [c for c in order_roles.choices(index, state) if c.source == ORDER]
    (remove,) = choice.options
    assert remove.key == f"{order_roles.CANTRIP_PREFIX}{ORDER}:thaumaturge:{GUIDANCE}:"
    assert choice.remaining == 1
    after, changes = order_roles.chosen(index, state, (remove.key,))
    assert list(after.spell_access or ()) == own and len(changes) == 2
    assert not [f for f in order_roles.failures(index, after) if GUIDANCE in f.detail]


def test_identical_faulty_cantrips_are_repaired_in_one_request_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(
        table, srd_content, _protector(_cls(FIRE_BOLT), _cls(FIRE_BOLT))
    )
    view = seam.read_sheet_view(table.factory, story)
    (choice,) = [
        c
        for c in view.grant_choices
        if c.options and c.options[0].key.startswith(_stem(FIRE_BOLT))
    ]
    assert choice.remaining == 2
    picks = [o.key for o in choice.options[:2]]
    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, picks))
    assert preview.sheet_revision == 1 and reloaded(table, sheet)[0] == 1
    done = seam.run_sheet_repair(table.factory, story, _request(1, True, picks))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    _, after = reloaded(table, sheet)
    assert _known(after, FIRE_BOLT) == 0
    assert sorted(
        a.spell_record_key
        for a in after.spell_access or ()
        if a.source == GrantSource(record_key=CLERIC)
        and a.spell_record_key in {p.rsplit(":", 1)[-1] for p in picks}
    ) == sorted(p.rsplit(":", 1)[-1] for p in picks)


# -- siblings: one key, identical entries ---------------------------------


def test_identical_faulty_option_cantrips_are_removed_by_their_one_key() -> None:
    index = selected_index()
    state = paladin().model_copy(
        update={
            "spell_access": (
                *(paladin().spell_access or ()),
                _cantrip(FIRE_BOLT),
                _cantrip(FIRE_BOLT),
            )
        }
    )
    (finding,) = [f for f in fs.findings(index, state) if f.key.endswith(FIRE_BOLT)]
    assert finding.entries == 2 and "recorded 2 times" in finding.label
    after, changes = fs.edited(index, state, (), (finding.key,))
    assert len(changes) == 2 and not [
        a for a in after.spell_access or () if a.source == BLESSED
    ]
    assert {f.code for f in fs.failures(index, after)} <= {FailureCode.MISSING_STATE}


def test_a_repeated_standing_entry_loses_only_its_repeat() -> None:
    """Defense twice under the Fighter's style, and Blessed Warrior's
    Guidance twice beside a second legal cantrip: the repeat goes, the
    standing pick stays and is still held."""
    index = selected_index()
    twice = with_(fighter(), _feat(DEFENSE, F_STYLE), _feat(DEFENSE, F_STYLE))
    (finding,) = fs.findings(index, twice)
    assert finding.entries == 1
    after, _ = fs.edited(index, twice, (), (finding.key,))
    assert fs.failures(index, after) == ()
    assert fs.held_style_feats(index, after) == {DEFENSE}

    a, b = GUIDANCE, next(s for s in cleric_cantrips(index) if s != GUIDANCE)
    known = paladin().model_copy(
        update={
            "spell_access": (
                *(paladin().spell_access or ()),
                _cantrip(a),
                _cantrip(a),
                _cantrip(b),
            )
        }
    )
    (finding,) = fs.findings(index, known)
    assert finding.entries == 1
    after, _ = fs.edited(index, known, (), (finding.key,))
    assert fs.failures(index, after) == ()
    assert sorted(
        x.spell_record_key for x in after.spell_access or () if x.source == BLESSED
    ) == sorted([a, b])


def test_removing_a_repeated_mastery_kind_keeps_the_kind() -> None:
    index = selected_index()
    legal = fighter()
    state = _mastery(
        legal,
        _choice(
            FIGHTER_WM, GREATAXE, GREATAXE, HANDAXE, LONGBOW, cls="classes.fighter"
        ),
    )
    (failure,) = ml.failures(index, state)
    assert "chosen twice" in failure.detail
    (finding,) = ml.findings(index, state)
    after, changes = ml.edited(index, state, (), (finding.key,))
    assert _kinds(after, FIGHTER_WM) == [GREATAXE, HANDAXE, LONGBOW]
    assert ml.failures(index, after) == () and len(changes) == 1


def test_a_mastery_choice_never_asks_for_more_picks_than_it_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    index = selected_index()
    unmade = _mastery(fighter())
    (full,) = ml.choices(index, unmade)
    assert full.remaining == 3
    real = ml._options
    monkeypatch.setattr(ml, "_options", lambda *a: real(*a)[:1])
    (short,) = ml.choices(index, unmade)
    assert (short.remaining, len(short.options)) == (1, 1)


# -- a Fighting Style feat through an Ability Score Improvement -------------


def _asi(cls: str) -> GrantSource:
    return GrantSource(
        record_key=f"{cls}.ability_score_improvement",
        component_key="ability_score_improvement",
    )


def _four(
    cls: str, *feats: FeatSelection, die: DieSize = DieSize.D10
) -> Dnd5eCharacterState:
    state = legal_character(selected_index(), cls, 4, hit_die=die)
    return with_(state, *feats)


WIZ, FTR = "classes.wizard", "classes.fighter"


def _multi(
    history: tuple[str, ...] | None, *feats: FeatSelection, levels: dict[str, int]
) -> Dnd5eCharacterState:
    """A Wizard/Fighter multiclass with *levels*, its levels gained in the
    order *history* records (``None``: a legacy sheet recording no order)."""
    base = legal_character(selected_index(), WIZ, 1, hit_die=DieSize.D6)
    dice = {WIZ: DieSize.D6, FTR: DieSize.D10}
    state = base.model_copy(
        update={
            "classes": tuple(
                ClassLevel(class_record_key=k, level=n, hit_die=dice[k].value)
                for k, n in levels.items()
            ),
            "level_history": history,
            "hit_point_gains": None,
        }
    )
    return with_(state, *feats)


def _archery_faults(state: Dnd5eCharacterState) -> list[tuple[FailureCode, str, str]]:
    return [
        (f.code, f.path, f.detail)
        for f in fs.failures(selected_index(), state)
        if ARCHERY in f.detail or ARCHERY in f.path
    ]


W4F1 = {WIZ: 4, FTR: 1}


def test_qualification_is_judged_when_the_asi_feat_was_taken() -> None:
    """Wizard 4 then Fighter 1: the Wizard's level-4 ASI came before any
    Fighting Style feature, so Archery through it is refused and removable,
    though the sheet now holds the feature. Fighter 1 first: legal."""
    index = selected_index()
    archery = _feat(ARCHERY, _asi(WIZ))
    late = _multi((WIZ,) * 4 + (FTR,), archery, levels=W4F1)
    ((code, path, detail),) = _archery_faults(late)
    assert code is FailureCode.INCONSISTENT and path.endswith(ARCHERY)
    assert "character level 5" in detail and "0 of them after it" in detail
    assert ARCHERY not in fs.held_through_feat_choices(index, late)
    (finding,) = [f for f in fs.findings(index, late) if f.key.endswith(ARCHERY)]
    after, _ = fs.edited(index, late, (), (finding.key,))
    assert _archery_faults(after) == []

    early = _multi((FTR,) + (WIZ,) * 4, archery, levels=W4F1)
    assert _archery_faults(early) == []
    assert fs.held_through_feat_choices(index, early) == {ARCHERY}


def test_each_repeated_asi_gain_is_judged_at_its_own_level() -> None:
    """Wizard 4, Fighter 1, Wizard 5-8: the level-4 ASI precedes the
    feature, the level-8 one follows it. One style feat fits the later gain
    (beside the ASI feat itself in the earlier one); two do not."""
    index = selected_index()
    history = (WIZ,) * 4 + (FTR,) + (WIZ,) * 4
    levels = {WIZ: 8, FTR: 1}
    asi = _asi(WIZ)
    one = _multi(
        history,
        _feat("feats.ability_score_improvement", asi),
        _feat(ARCHERY, asi),
        levels=levels,
    )
    assert _archery_faults(one) == []
    assert fs.held_through_feat_choices(index, one) == {ARCHERY}
    two = _multi(history, _feat(ARCHERY, asi), _feat(DEFENSE, asi), levels=levels)
    faults = [f for f in fs.failures(index, two) if "1 of them after it" in f.detail]
    assert len(faults) == 2
    (finding,) = [f for f in fs.findings(index, two) if f.key.endswith(DEFENSE)]
    after, _ = fs.edited(index, two, (), (finding.key,))
    assert fs.held_through_feat_choices(index, after) == {ARCHERY}
    assert not [f for f in fs.failures(index, after) if ARCHERY in f.path]


def test_missing_level_order_is_asked_for_only_where_it_decides() -> None:
    index = selected_index()
    archery = _feat(ARCHERY, _asi(WIZ))
    # Order material: the Wizard's ASI and the Fighter's style, no history.
    unknown = _multi(None, archery, levels=W4F1)
    ((code, path, detail),) = _archery_faults(unknown)
    assert (code, path) == (FailureCode.MISSING_STATE, "level_history")
    assert "record the order the levels were gained" in detail
    assert ARCHERY not in fs.held_through_feat_choices(index, unknown)
    assert not [f for f in fs.findings(index, unknown) if f.key.endswith(ARCHERY)]
    # Not material: one class orders its own levels (Fighter 1 before 4).
    fighter4 = _four(FTR, _feat(DEFENSE, F_STYLE), _feat(ARCHERY, _asi(FTR)))
    alone = fighter4.model_copy(update={"level_history": None, "hit_point_gains": None})
    assert _archery_faults(alone) == []
    assert fs.held_through_feat_choices(index, alone) == {ARCHERY}
    # Not material: no style feature at all, in any order.
    wizard = _four(WIZ, archery, die=DieSize.D6).model_copy(
        update={"level_history": None, "hit_point_gains": None}
    )
    ((code, _, detail),) = _archery_faults(wizard)
    assert code is FailureCode.INCONSISTENT and "has not gained" in detail


def test_a_source_granting_no_feat_cannot_carry_a_style_feat() -> None:
    index = selected_index()
    base = fighter()
    species = base.species
    assert species is not None
    record = index.record(species.record_key)
    assert record is not None
    component = record.components[0].semantic_key
    for source in (
        GrantSource(record_key=species.record_key, component_key=component),
        GrantSource(record_key="feats.no_such_source", component_key="x"),
    ):
        state = with_(base, _feat(DEFENSE, F_STYLE), _feat(ARCHERY, source))
        ((code, _, detail),) = _archery_faults(state)
        assert code is FailureCode.INCONSISTENT and "grants no feat" in detail
        (finding,) = [f for f in fs.findings(index, state) if f.key.endswith(ARCHERY)]
        after, _ = fs.edited(index, state, (), (finding.key,))
        assert fs.failures(index, after) == ()


def test_a_duplicate_is_named_in_either_order() -> None:
    index = selected_index()
    asi = _asi(FTR)
    for feats in (
        (_feat(ARCHERY, F_STYLE), _feat(ARCHERY, asi)),
        (_feat(ARCHERY, asi), _feat(ARCHERY, F_STYLE)),
    ):
        state = _four(FTR, *feats)
        assert [f for f in fs.failures(index, state) if "already held" in f.detail]


def test_setup_judges_the_asi_style_feat_by_the_proposed_level_order(
    table: Table, srd_content: Seeder
) -> None:
    """Setup records the level order (readiness requires it), so a GM
    proposal is judged at acquisition: Wizard 4 then Fighter 1 is refused,
    Fighter 1 then Wizard 4 is not refused for Archery."""
    seeded(table, srd_content)

    def named(history: tuple[str, ...]) -> list[str]:
        state = _multi(history, _feat(ARCHERY, _asi(WIZ)), levels=W4F1)
        with table.factory() as s:
            _, problems, _ = rpg_setup._judge(
                s, table.package, state.model_dump(mode="json"), [], now=NOW
            )
        return [p for p in problems if ARCHERY in p]

    (late,) = named((WIZ,) * 4 + (FTR,))
    assert "when it is taken" in late and "0 of them after it" in late
    assert named((FTR,) + (WIZ,) * 4) == []


def test_the_prerequisite_reader_is_the_reviewed_route_list() -> None:
    """The prerequisite is read from the typed style features, not the
    reference resolution (the runtime index carries none). They agree:
    each style feat's ``alternatives-*-category`` destinations are exactly the
    class-level style features (Champion's is a Fighter subclass feature)."""
    path = COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c31.json"
    oracle = json.loads(path.read_text(encoding="utf-8"))
    index = selected_index()
    features = {f.record for f in fs._features(index)}
    for feat in (ARCHERY, DEFENSE, GWF, "feats.two_weapon_fighting"):
        (route,) = [
            r
            for r in oracle["reference_resolutions"]
            if (r["from_record_key"], r["from_component_key"]) == (feat, "category")
            and r["resolution_id"].startswith("alternatives-")
        ]
        assert {d["target_record_key"] for d in route["destinations"]} == {
            f for f in features if f.count(".") == 2
        }
        assert fs._style_feat(index, feat)


def test_a_style_feat_through_an_asi_is_legal_with_a_style_feature() -> None:
    index = selected_index()
    for state in (
        # A Fighter 4 holding Defense by its style and Archery by its ASI.
        _four(
            "classes.fighter",
            _feat(DEFENSE, F_STYLE),
            _feat(ARCHERY, _asi("classes.fighter")),
        ),
        # A Paladin 4 that took Blessed Warrior still has the feature.
        _four("classes.paladin", _feat(ARCHERY, _asi("classes.paladin"))).model_copy(
            update={"spell_access": paladin().spell_access}
        ),
    ):
        assert not [
            f
            for f in fs.failures(index, state)
            if f.code is not FailureCode.MISSING_STATE
        ], fs.failures(index, state)
        assert fs.held_through_feat_choices(index, state) == {ARCHERY}
        # Not a style feature's pick: play's style reader is unchanged.
        assert ARCHERY not in fs.held_style_feats(index, state)


@pytest.mark.parametrize(
    ("state", "fault"),
    [
        # No Fighting Style feature: the prerequisite is not met.
        (
            lambda: _four(
                "classes.wizard", _feat(ARCHERY, _asi("classes.wizard")), die=DieSize.D6
            ),
            "requires the Fighting Style feature",
        ),
        # Already held through the style feature: a feat is taken once.
        (
            lambda: _four(
                "classes.fighter",
                _feat(ARCHERY, F_STYLE),
                _feat(ARCHERY, _asi("classes.fighter")),
            ),
            "already held",
        ),
        # The ASI taken twice over: its feat and Archery for one gain.
        (
            lambda: _four(
                "classes.fighter",
                _feat(DEFENSE, F_STYLE),
                _feat("feats.ability_score_improvement", _asi("classes.fighter")),
                _feat(ARCHERY, _asi("classes.fighter")),
            ),
            "entitles 1 feat",
        ),
    ],
    ids=["no-feature", "held-twice", "over-count"],
)
def test_an_asi_style_feat_is_named_and_removable(
    state: Callable[[], Dnd5eCharacterState], fault: str
) -> None:
    index = selected_index()
    bad = state()
    (failure,) = [f for f in fs.failures(index, bad) if fault in f.detail]
    assert failure.code in {FailureCode.INCONSISTENT, FailureCode.BOUND_EXCEEDED}
    assert ARCHERY not in fs.held_through_feat_choices(index, bad)
    asi = _asi(bad.classes[0].class_record_key)  # type: ignore[index]
    key = f"{fs.PREFIX}{asi.record_key}:{asi.component_key}:drop:{ARCHERY}"
    (finding,) = [f for f in fs.findings(index, bad) if f.key == key]
    after, _ = fs.edited(index, bad, (), (finding.key,))
    assert not [f for f in fs.failures(index, after) if fault in f.detail]
    # The style feature's own pick, where there was one, still stands.
    assert [f.feat_record_key for f in after.feats or () if f.source == F_STYLE] == [
        f.feat_record_key for f in bad.feats or () if f.source == F_STYLE
    ]


def test_a_repeated_asi_style_feat_loses_only_its_repeat() -> None:
    """Archery twice through one ASI gain: the repeat is named alone (never
    an over-count taking both), and removing it keeps the standing pick."""
    index = selected_index()
    asi = _asi("classes.fighter")
    state = _four(
        "classes.fighter",
        _feat(DEFENSE, F_STYLE),
        _feat(ARCHERY, asi),
        _feat(ARCHERY, asi),
    )
    (failure,) = [f for f in fs.failures(index, state) if ARCHERY in f.path]
    assert "already held" in failure.detail
    (finding,) = [f for f in fs.findings(index, state) if f.key.endswith(ARCHERY)]
    assert finding.entries == 1
    after, _ = fs.edited(index, state, (), (finding.key,))
    assert [f.feat_record_key for f in after.feats or () if f.source == asi] == [
        ARCHERY
    ]
    assert fs.held_through_feat_choices(index, after) == {ARCHERY}
    assert not [f for f in fs.failures(index, after) if ARCHERY in f.path]


def test_an_asi_cited_without_its_component_is_judged_the_same() -> None:
    index = selected_index()
    bare = GrantSource(record_key="classes.wizard.ability_score_improvement")
    state = _four("classes.wizard", _feat(ARCHERY, bare), die=DieSize.D6)
    (failure,) = [f for f in fs.failures(index, state) if ARCHERY in f.path]
    assert "requires the Fighting Style feature" in failure.detail
    (finding,) = [f for f in fs.findings(index, state) if f.key.endswith(ARCHERY)]
    after, _ = fs.edited(index, state, (), (finding.key,))
    assert not [f for f in after.feats or () if f.feat_record_key == ARCHERY]


def test_an_origin_feat_choice_does_not_admit_a_style_feat() -> None:
    """Human Versatile's Origin feat (typed category, no "any feat"):
    Archery is not admitted, and is named."""
    index = selected_index()
    versatile = GrantSource(
        record_key="character_origins.human", component_key="versatile"
    )
    found = index.component(versatile.record_key, versatile.component_key or "")
    if found is None:
        pytest.skip("the binding types no Human Versatile component")
    state = with_(fighter(), _feat(DEFENSE, F_STYLE), _feat(ARCHERY, versatile))
    faults = [f for f in fs.failures(index, state) if "does not admit" in f.detail]
    assert faults, fs.failures(index, state)


def test_setup_refuses_the_invented_route_and_accepts_the_legal_one(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)

    def problems(state: Dnd5eCharacterState) -> list[str]:
        with table.factory() as s:
            _, found, _ = rpg_setup._judge(
                s, table.package, state.model_dump(mode="json"), [], now=NOW
            )
        return [p for p in found if ARCHERY in p]

    wizard = _four("classes.wizard", die=DieSize.D6)
    assert problems(wizard) == []
    invented = with_(wizard, _feat(ARCHERY, _asi("classes.wizard")))
    (named,) = problems(invented)
    assert "requires the Fighting Style feature" in named
    legal = _four(
        "classes.fighter",
        _feat(DEFENSE, F_STYLE),
        _feat(ARCHERY, _asi("classes.fighter")),
    )
    assert problems(legal) == []


def test_the_sheet_removes_an_invented_asi_style_feat_and_reloads(
    table: Table, srd_content: Seeder
) -> None:
    # With Hit Point evidence: the recorded Sage increase makes the feats an
    # input of the maximum, which a sheet recording no evidence cannot
    # establish (``sheet_legality._inputs``).
    state = with_(_wizard(4), _feat(ARCHERY, _asi("classes.wizard")))
    story, sheet = in_story(table, srd_content, state)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = [f for f in view.grant_findings if f.key.endswith(f":drop:{ARCHERY}")]
    assert finding.removable and "Fighting Style feature" in finding.problem
    body = _request(1, True, []).model_copy(update={"remove": [finding.key]})
    done = seam.run_sheet_repair(table.factory, story, body)
    assert done.sheet_revision == 2
    _, after = reloaded(table, sheet)
    assert [f.feat_record_key for f in after.feats or ()] == [
        f.feat_record_key for f in state.feats or () if f.feat_record_key != ARCHERY
    ]
    assert not [f for f in fs.failures(selected_index(), after) if ARCHERY in f.detail]


def test_a_feat_removal_on_a_sheet_without_evidence_needs_its_evidence(
    table: Table, srd_content: Seeder
) -> None:
    """Surfaced limit (``sheet_legality._inputs``, unchanged): with an
    increase recorded, feats are an input of the maximum, so a sheet that
    records no Hit Point evidence cannot drop one alone (nothing written);
    the same removal with the evidence is made in one request."""
    state = _four(
        "classes.wizard", _feat(ARCHERY, _asi("classes.wizard")), die=DieSize.D6
    )
    assert state.ability_adjustments and state.hit_point_gains is None
    story, sheet = in_story(table, srd_content, state)
    view = seam.read_sheet_view(table.factory, story)
    (finding,) = [f for f in view.grant_findings if f.key.endswith(f":drop:{ARCHERY}")]
    alone = _request(1, True, []).model_copy(update={"remove": [finding.key]})
    with pytest.raises(ApiErrorResponse):
        seam.run_sheet_repair(table.factory, story, alone)
    assert reloaded(table, sheet) == (1, state)
    evidence = [
        RpgHitPointEvidenceDTO(method="level_1"),
        *(RpgHitPointEvidenceDTO(method="fixed") for _ in range(3)),
    ]
    done = seam.run_sheet_repair(
        table.factory,
        story,
        alone.model_copy(update={"hit_point_evidence": evidence}),
    )
    assert done.sheet_revision == 2
    _, after = reloaded(table, sheet)
    assert ARCHERY not in {f.feat_record_key for f in after.feats or ()}
    assert after.hit_point_gains is not None and len(after.hit_point_gains) == 4


def test_a_feat_choice_never_gained_stays_mastery_legalitys_finding() -> None:
    """A Wizard 3 citing its level-4 ASI: named once, by mastery_legality."""
    index = selected_index()
    state = with_(
        legal_character(index, "classes.wizard", 3, hit_die=DieSize.D6),
        _feat(ARCHERY, _asi("classes.wizard")),
    )
    assert not [f for f in fs.failures(index, state) if ARCHERY in f.path]
    assert [f for f in ml.failures(index, state) if ARCHERY in f.path]
