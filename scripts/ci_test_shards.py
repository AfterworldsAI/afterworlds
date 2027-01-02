"""Print the test files of one CI shard, so the backend suite runs in parallel.

usage: ci_test_shards.py COUNT INDEX
       ci_test_shards.py --weights outcomes-shard-*.json   # refresh WEIGHTS

The files are the tracked test modules under ``TESTPATHS`` that pytest's
default discovery names (``test_*.py``, ``*_test.py``), each assigned to exactly
one of COUNT shards; ``WEIGHTS`` only balances them. Listing them from git
instead of a full ``pytest --collect-only`` saves each shard about six minutes
(job 159355561459, shard 4 of 8: 6 min 2 s). Nothing is trusted to the listing: the
gate job still collects the whole suite itself and fails unless the shards' own
recorded collections equal it exactly, and a module that fails to import fails
its shard. Exits nonzero, printing nothing, if the shard is empty. The gate
also combines the shards' coverage before enforcing the threshold once.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

#: Observed seconds per file, from the timestamped logs of 8-shard CI run
#: 49465850845 (b6eb133a), attempt 1, except shard 6 from attempt 2, whose runner
#: was lost at 95%: each file's gaps between its pytest progress lines, including
#: continuation lines; setup, collection and the post-run summaries excluded. A
#: session fixture or process-level cache (the replacement chain) counts against
#: the file whose test first needed it in that shard, so a file's figure is what
#: its shard paid to run it there. Listed: every file observed at 30 s or more
#: (114 files, about 97% of the 51035 s observed). Unlisted files count as 5,
#: near the 4.2 s those 391 averaged; the five files shard 6 never reached are
#: unmeasured. Estimates for balance only: a stale weight unbalances the shards,
#: never drops a test.
#:
#: Each shard now also uploads outcomes-shard-N.json with every node's setup +
#: call + teardown seconds; ``ci_test_shards.py --weights FILE...`` sums them
#: per file to refresh this table from a single run.
#:
#: Entries marked "r51" are those sums from run 51475827418 (d5d346eb), whose
#: shards 0-6 left outcomes; "j159" are progress-line gaps in its sibling shard's
#: job 159248516801 (ba053b8e). Several older figures were off by 2x either way.
#: "r268" entries are #268's first 12-shard run 53051677754: outcome sums
#: (shards 1, 6-8, 10, 11) or, for the rest, progress-line gaps. Only the eight
#: largest drifts were refreshed; with them, that run's own figures predict its
#: longest shard at about 4,190 s instead of shard 11's 6,138 s.
#:
#: "r269" entries are outcome sums from #269's run 53213253004 (PR head b9ccdea4,
#: merged as 04bbc8d5; shards 2,359-5,311 s against about 3,800 predicted): the
#: drifts of 240 s and 20% or
#: more, and unlisted files of 100 s or more. A shard's first g1_store user there
#: is credited its first node at its module's median, not the build that node
#: paid (403-921 s, median 581, across that run, 52085932698 and 53051677754).
#: A replacement-chain figure there that ran after another chain user's prefix
#: is kept only if it rose (test_monsters_proposal's 1,032 and
#: test_committed_accepted_authority's 1,128 did not).
WEIGHTS: dict[str, float] = {
    # Its development check (8,429 s in #258's job 156430154614, re-running every linked
    # proof) now runs in the gate job over the shards' outcomes; the rest of
    # the module, estimated from that run's --durations (the nested-collection
    # test alone took 73 s).
    "tests/pipeline/rpg/test_srd_inventory.py": 200,
    "tests/ingestion/mechanical/test_accepted_release_publication.py": 3823,  # r269
    # Run 51918506348 (#264): the module took 5,388 s; its nine framing-to-
    # final-ten recording tests (3,784 s) moved to the two modules below.
    "tests/ingestion/mechanical/test_animals_proposal.py": 1539,  # r269
    # #265 first CI (run 52038963945, db242efc): the nine recording tests
    # took 5,157 s of calls plus 136 s first setup in one shard (90m12), so
    # they are split 5+4.
    # Measured: setup 136 + framing..equipment class eligibility 3,115.
    # r268: 1,860 (progress-line gaps).
    "tests/ingestion/mechanical/test_recording_chain_after_animals.py": 2840,  # r269
    # Measured 2,041 for its four calls, plus 136 setup and the chain prefix it
    # now rebuilds cold: at most 747 s in run 51918506348, scaled by this run's
    # 1.36x slower calls to 1,018. r268: 1,440 (outcomes).
    "tests/ingestion/mechanical/test_recording_chain_reference_routes.py": 1877,  # r269
    "tests/ingestion/mechanical/test_equipment_spell_references_candidate.py": 2564,  # r269  # noqa: E501
    "tests/ingestion/mechanical/test_magic_items_proposal.py": 2708,  # r51
    "tests/ingestion/mechanical/test_classes_proposal.py": 1136,  # r269
    "tests/ingestion/mechanical/test_monsters_proposal.py": 1511,  # r51
    # r268: one call took 1,331 s (751 in r51); it grows with each committed
    # release, so re-measure after C30.
    "tests/ingestion/mechanical/test_committed_accepted_authority.py": 1491,
    "tests/ingestion/mechanical/test_rage_on_published_release.py": 695,  # r269
    "tests/ingestion/mechanical/test_spell_descriptions_proposal.py": 816,  # j159
    "tests/ingestion/mechanical/test_crd22_rpg_export_on_published_release.py": 745,  # r268  # noqa: E501
    "tests/ingestion/mechanical/test_remote_rpg_on_published_release.py": 1235,  # r269
    "tests/ingestion/mechanical/test_final_ten_references_candidate.py": 1079,  # r269
    "tests/pipeline/rpg/test_certification.py": 966,  # j159
    "tests/ingestion/mechanical/test_bounded_d20_on_published_release.py": 387,  # r268
    "tests/ingestion/mechanical/test_rpg_actions_on_published_release.py": 661,
    "tests/ingestion/mechanical/test_creature_reward_on_published_release.py": 620,
    "tests/ingestion/mechanical/test_character_origins_feats_proposal.py": 646,  # r51
    "tests/ingestion/mechanical/test_crd21_rpg_spine.py": 595,  # j159
    "tests/ingestion/mechanical/test_reference_alternatives_candidate.py": 362,  # r51
    "tests/ingestion/mechanical/test_ooc_anomaly_questions.py": 569,  # r51
    "tests/ingestion/mechanical/test_creature_uses_on_published_release.py": 579,
    "tests/ingestion/mechanical/test_creature_rest_on_published_release.py": 565,
    "tests/ingestion/mechanical/test_action_resolution_on_published_release.py": 557,
    "tests/ingestion/mechanical/test_sunlight_at_entry_on_published_release.py": 552,
    "tests/ingestion/mechanical/test_undead_fortitude_on_published_release.py": 548,
    "tests/ingestion/mechanical/test_combat_entry_correction_on_published_release.py": 534,  # noqa: E501
    "tests/ingestion/corpus/test_source_lifecycle.py": 295,  # r51
    "tests/ingestion/mechanical/test_combat_entry_on_published_release.py": 517,
    "tests/pipeline/rpg/test_roll_source_certification.py": 811,  # r268
    "tests/ingestion/mechanical/test_sunlight_at_roll_sequences.py": 610,  # j159
    "tests/ingestion/mechanical/test_crd21_rpg_startup.py": 490,
    # "r51 >=": that run's one node over 100 s, a lower bound for the file.
    "tests/ingestion/mechanical/test_action_resolution_lifecycle.py": 562,  # r51 >=
    "tests/ingestion/corpus/test_gate.py": 697,  # r51
    "tests/ingestion/mechanical/test_relentless_persistent_rage_on_published_release.py": 481,  # noqa: E501
    "tests/ingestion/mechanical/test_rage_election_sequence.py": 476,
    "tests/ingestion/mechanical/test_route_choice_sequence.py": 528,  # r51 >=
    "tests/ingestion/mechanical/test_creature_reward_family_on_published_release.py": 545,  # noqa: E501
    "tests/ingestion/mechanical/test_ooc_diagnostic_billing.py": 449,
    "tests/ingestion/mechanical/test_finite_reference_routes_candidate.py": 441,
    "tests/ingestion/mechanical/test_xp_advancement_on_published_release.py": 529,
    "tests/ingestion/mechanical/test_srd_state_on_published_release.py": 425,
    "tests/ingestion/mechanical/test_gameplay_toolbox_proposal.py": 581,  # j159
    "tests/api/test_remote_storage_cli.py": 405,
    "tests/pipeline/rpg/test_order_check_bonus.py": 404,
    "tests/ingestion/mechanical/test_relentless_trample_on_published_release.py": 529,
    "tests/operations/test_compaction.py": 370,
    "tests/ingestion/mechanical/test_delivery_checkpoints.py": 420,  # r51 >=
    "tests/ingestion/mechanical/test_character_origins_feats_acceptance.py": 471,
    "tests/ingestion/corpus/test_source_release.py": 268,
    "tests/ingestion/mechanical/test_rules_glossary_completion_proposal.py": 261,
    "tests/ingestion/mechanical/test_oracle.py": 238,
    "tests/ingestion/corpus/test_source_units.py": 216,
    "tests/ingestion/mechanical/test_equipment_proposal.py": 207,
    "tests/ingestion/mechanical/test_publication.py": 182,
    "tests/pipeline/orchestrator/test_rage_turn.py": 176,
    "tests/ingestion/mechanical/test_packaging.py": 174,
    "tests/ingestion/corpus/test_source_baseline_reset.py": 166,
    "tests/api/test_remote_storage.py": 163,
    "tests/ingestion/mechanical/test_actions_pilot_proposal.py": 160,
    "tests/ingestion/corpus/test_retrieval_windows.py": 146,
    "tests/pipeline/orchestrator/test_reroll_turn.py": 146,
    "tests/ingestion/mechanical/test_source_release_readiness.py": 139,
    "tests/pipeline/rpg/test_rage_combat.py": 139,
    "tests/ingestion/corpus/test_reconcile_policy.py": 137,
    "tests/ingestion/mechanical/test_character_creation_foundations_proposal.py": 127,
    "tests/ingestion/corpus/test_findings.py": 117,
    "tests/services/dnd5e_state/test_base_armor_class_legality.py": 116,
    "tests/ingestion/corpus/test_release_identity.py": 112,
    "tests/persistence/test_rules_authority_migration.py": 111,
    "tests/pipeline/rpg/test_saves.py": 110,
    "tests/ingestion/mechanical/test_spellcasting_proposal.py": 108,
    "tests/ingestion/mechanical/test_character_creation_foundations_acceptance.py": 106,
    "tests/pipeline/rpg/test_rest.py": 104,
    "tests/pipeline/rpg/test_rage.py": 98,
    "tests/ingestion/source/test_community_compare.py": 81,
    "tests/services/rules_authority/test_expanded_families_overrides.py": 80,
    "tests/pipeline/rpg/test_relentless_persistent_rage.py": 79,
    "tests/ingestion/mechanical/test_oracle_succession.py": 77,
    "tests/api/test_remote_identity.py": 76,
    "tests/pipeline/rpg/test_contests.py": 76,
    "tests/pipeline/rpg/test_rerolls.py": 75,
    "tests/ingestion/mechanical/test_srd_equipment_catalogue.py": 74,
    "tests/ingestion/corpus/test_packaging.py": 72,
    "tests/pipeline/rpg/test_undead_fortitude.py": 67,
    "tests/ingestion/mechanical/test_core_play_dependencies_proposal.py": 66,
    "tests/pipeline/rpg/test_retaliation.py": 65,
    "tests/pipeline/rpg/test_regeneration.py": 63,
    "tests/api/test_remote_fencing.py": 62,
    "tests/ingestion/mechanical/test_conditions_pilot_proposal.py": 57,
    "tests/pipeline/rpg/test_gift_of_the_depths.py": 56,
    "tests/api/test_rolling_summary_production.py": 55,
    "tests/ingestion/mechanical/test_core_play_completion_proposal.py": 53,
    "tests/pipeline/rpg/test_rage_entry_guards.py": 52,
    "tests/services/dnd5e_state/test_trait_legality.py": 52,
    "tests/ingestion/source/test_community_source_structure.py": 172,  # r51 >=
    "tests/pipeline/rpg/test_sheet_legality.py": 49,
    "tests/services/dnd5e_state/test_primal_knowledge_exchange.py": 49,
    "tests/services/dnd5e_state/test_base_armor_class_choice.py": 48,
    "tests/ingestion/mechanical/test_combat_damage_breaking_proposal.py": 45,
    "tests/ingestion/mechanical/test_checks_actions_rests_proposal.py": 42,
    "tests/services/rules_authority/test_authored_prose_overlay.py": 42,
    "tests/api/test_account.py": 41,
    "tests/api/test_spine_continuity_and_failures.py": 39,
    "tests/ingestion/mechanical/test_equipment_cited_targets_candidate.py": 39,
    "tests/pipeline/rpg/test_danger_sense.py": 39,
    "tests/api/test_remote_isolation.py": 37,
    "tests/api/test_turns.py": 37,
    "tests/api/test_crd22_review_round2.py": 36,
    "tests/api/test_crd22_support.py": 35,
    "tests/api/test_crd22_review_remediation.py": 32,
    "tests/ingestion/test_ingestion.py": 32,
    "tests/pipeline/orchestrator/test_relentless_fall_turn.py": 32,
    "tests/persistence/test_alembic.py": 31,
    "tests/test_installed_remote_runtime.py": 1154,  # r269
    "tests/ingestion/mechanical/test_m1_playtest_on_published_release.py": 354,  # r51
    "tests/ingestion/mechanical/test_armor_speed_on_published_release.py": 388,  # r269
    # Provisional, not CI-observed: local Windows runs of new modules, each
    # building the published-release store (g1_store) itself, as then.
    # Cold local runs, each module alone: 2 tests in 492 s, 4 tests in 476 s.
    "tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py": 492,  # noqa: E501
    "tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py": 476,  # noqa: E501
    # 1 test (the served app over its own g1_store). #258 CI: call 487 s, setup
    # under the 47 s floor of that job's --durations=25 (cold local: 645 s).
    "tests/ingestion/mechanical/test_m1_owner_play.py": 520,
    # Each built its own g1_store when observed. Unlisted, they counted as 5 s,
    # which overloaded shard 7 (job 159248516801, 2h10m of tests before the runner was
    # lost). Figures are from that job's progress-line gaps (the first two) and
    # run 51475827418's outcomes (the other three).
    "tests/ingestion/mechanical/test_standing_invisible_on_published_release.py": 528,
    "tests/ingestion/mechanical/test_m1_reactive_sequence.py": 505,
    "tests/ingestion/mechanical/test_split_on_published_release.py": 549,
    "tests/ingestion/mechanical/test_m1_mastery_choice_on_published_release.py": 538,
    "tests/ingestion/mechanical/test_fighting_style_on_published_release.py": 355,
    "tests/ingestion/corpus/test_ledger_pipeline.py": 130,  # j159
    # Unlisted before (counted as 5 s).
    "tests/ingestion/mechanical/test_pending_roll_old_snapshot.py": 391,  # r51
    "tests/ingestion/corpus/test_source_completeness.py": 158,  # r51 >=
    "tests/ingestion/mechanical/test_accept_across_schema_succession.py": 115,
    # The created-profile app turns (680 provisional until r269).
    "tests/ingestion/mechanical/test_created_profiles_on_published_release.py": 410,  # r269  # noqa: E501
    # The M2 owner route: 79 s of its own after another module built the store.
    "tests/ingestion/mechanical/test_m2_owner_play.py": 457,  # r269
    # Provisional, not CI-observed: the alternate M2 route, the owner route's
    # own 79 s plus the 41 s its local run took beyond the owner's (281, 240).
    "tests/ingestion/mechanical/test_m2_alt_play.py": 498,
    "tests/pipeline/rpg/test_item_creature_binding.py": 277,  # r269
    "tests/ingestion/corpus/test_persistence_quarantine.py": 136,  # r269
    "tests/ingestion/mechanical/test_actions_pilot_acceptance.py": 126,  # r269
    "tests/pipeline/rpg/test_hidden_acquisition_preferences.py": 124,  # r269
    "tests/ingestion/corpus/test_vector_publication.py": 124,  # r269
    "tests/ingestion/corpus/test_vector_identity.py": 111,  # r269
    "tests/pipeline/rpg/test_inspiration_award.py": 107,  # r269
}

#: Files that run before the rest of their shard. The installed-artifact
#: provisioning subprocess twice lost its runner when it started last, after the
#: shard's session caches and temporary databases had built up; the cause is not
#: proven, so it runs first instead.
FIRST: tuple[str, ...] = ("tests/test_installed_remote_runtime.py",)


#: pyproject's ``testpaths`` (a test holds the two equal).
TESTPATHS: tuple[str, ...] = ("tests",)


def collected_files(root: Path) -> list[str]:
    """Every tracked test module under ``TESTPATHS``, in pytest's module order
    (directory entries by name, path component by component)."""
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", *TESTPATHS],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise SystemExit(f"git ls-files failed:\n{result.stderr}")
    files = [
        path
        for path in result.stdout.split("\0")
        if path.endswith(".py")
        and (path.rsplit("/", 1)[-1].startswith("test_") or path.endswith("_test.py"))
    ]
    return sorted(files, key=lambda path: path.split("/"))


#: The published-release store (``g1_seed``, tests/ingestion/mechanical/
#: conftest.py) is built once per pytest session, so a shard pays it once,
#: whichever of its files first asks for ``g1_store``. Before that, every such
#: module built its own, and ``WEIGHTS`` keeps that unit: a figure for a file
#: naming ``g1_store`` includes one build. Job 160475334839 (shard 11): three
#: such module setups took 377.0-381.6 s.
STORE_SECONDS = 378.0
STORE_MARK = "g1_store"


def store_users(root: Path, files: list[str]) -> set[str]:
    """The files that name ``g1_store`` (over-inclusion only skews balance)."""
    return {f for f in files if STORE_MARK in (root / f).read_text(encoding="utf-8")}


def shards(
    files: list[str], count: int, users: frozenset[str] | set[str] = frozenset()
) -> list[list[str]]:
    loads = [0.0] * count
    built = [False] * count
    groups: list[list[str]] = [[] for _ in range(count)]

    def own(name: str) -> float:
        """A file's cost once its shard has built the store."""
        weight = WEIGHTS.get(name, 5.0)
        return max(weight - STORE_SECONDS, 5.0) if name in users else weight

    # Heaviest first, each to the shard it would finish soonest in.
    for name in sorted(files, key=lambda name: (-own(name), name)):
        needs = name in users
        cost = [
            loads[i] + own(name) + (STORE_SECONDS if needs and not built[i] else 0.0)
            for i in range(count)
        ]
        chosen = cost.index(min(cost))
        loads[chosen] = cost[chosen]
        built[chosen] = built[chosen] or needs
        groups[chosen].append(name)
    # Each shard keeps the serial run's module order, FIRST files leading.
    order = {name: (name not in FIRST, position) for position, name in enumerate(files)}
    return [sorted(group, key=order.__getitem__) for group in groups]


def weights(
    paths: list[str], users: frozenset[str] | set[str] = frozenset()
) -> dict[str, float]:
    """Observed seconds per test file, summed from shard outcome files, in
    ``WEIGHTS``' unit: a store user that ran after its shard's first one (so
    did not build) is credited the build it would pay alone."""
    seconds: dict[str, float] = {}
    for path in paths:
        durations = json.loads(Path(path).read_text(encoding="utf-8"))["durations"]
        first: str | None = None
        for node, spent in durations.items():  # recorded in execution order
            name = node.split("::", 1)[0]
            if name in users and first is None:
                first = name
            if name not in seconds and name in users and name != first:
                spent += STORE_SECONDS
            seconds[name] = seconds.get(name, 0.0) + spent
    return dict(sorted(seconds.items(), key=lambda item: -item[1]))


def main(argv: list[str], root: Path = ROOT) -> str:
    if argv[:1] == ["--weights"]:
        present = [f for f in weights(argv[1:]) if (root / f).is_file()]
        found = weights(argv[1:], store_users(root, present))
        return "\n".join(f'    "{n}": {s:.0f},' for n, s in found.items())
    count, index = int(argv[0]), int(argv[1])
    files = collected_files(root)
    selected = shards(files, count, store_users(root, files))[index]
    if not selected:
        raise SystemExit(f"shard {index} of {count} is empty")
    return "\n".join(selected)


if __name__ == "__main__":
    print(main(sys.argv[1:]))
