"""Print the test files of one CI shard, so the backend suite runs in parallel.

usage: ci_test_shards.py COUNT INDEX
       ci_test_shards.py --weights outcomes-shard-*.json   # refresh WEIGHTS

The files are the ones pytest itself collects under the configured discovery,
each assigned to exactly one of COUNT shards; ``WEIGHTS`` only balances them.
Exits nonzero, printing nothing, if collection fails or the shard is empty. CI
also compares every shard's collected nodes with a full collection, and combines
the shards' coverage before enforcing the configured threshold once.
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
WEIGHTS: dict[str, float] = {
    # Its development check (8,429 s in #258's job 156430154614, re-running every linked
    # proof) now runs in the gate job over the shards' outcomes; the rest of
    # the module, estimated from that run's --durations (the nested-collection
    # test alone took 73 s).
    "tests/pipeline/rpg/test_srd_inventory.py": 200,
    "tests/ingestion/mechanical/test_accepted_release_publication.py": 2098,  # r51
    # Its own shard: no other file can share one without passing it.
    "tests/ingestion/mechanical/test_animals_proposal.py": 4992,  # r51
    "tests/ingestion/mechanical/test_equipment_spell_references_candidate.py": 1850,
    "tests/ingestion/mechanical/test_magic_items_proposal.py": 2708,  # r51
    "tests/ingestion/mechanical/test_classes_proposal.py": 854,  # r51
    "tests/ingestion/mechanical/test_monsters_proposal.py": 1511,  # r51
    "tests/ingestion/mechanical/test_committed_accepted_authority.py": 751,  # r51
    "tests/ingestion/mechanical/test_rage_on_published_release.py": 1013,  # j159
    "tests/ingestion/mechanical/test_spell_descriptions_proposal.py": 816,  # j159
    "tests/ingestion/mechanical/test_crd22_rpg_export_on_published_release.py": 1121,
    "tests/ingestion/mechanical/test_remote_rpg_on_published_release.py": 991,  # r51
    "tests/ingestion/mechanical/test_final_ten_references_candidate.py": 664,  # r51
    "tests/pipeline/rpg/test_certification.py": 966,  # j159
    "tests/ingestion/mechanical/test_bounded_d20_on_published_release.py": 688,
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
    "tests/pipeline/rpg/test_roll_source_certification.py": 506,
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
    "tests/test_installed_remote_runtime.py": 670,  # r51
    "tests/ingestion/mechanical/test_m1_playtest_on_published_release.py": 354,  # r51
    "tests/ingestion/mechanical/test_armor_speed_on_published_release.py": 450,  # r51
    # Provisional, not CI-observed: local Windows runs of new modules that build
    # the module-scoped published-release store (g1_store) themselves.
    # Cold local runs, each module alone: 2 tests in 492 s, 4 tests in 476 s.
    "tests/ingestion/mechanical/test_heroic_inspiration_award_on_published_release.py": 492,  # noqa: E501
    "tests/ingestion/mechanical/test_heroic_inspiration_sheet_on_published_release.py": 476,  # noqa: E501
    # 1 test (the served app over its own g1_store). #258 CI: call 487 s, setup
    # under the 47 s floor of that job's --durations=25 (cold local: 645 s).
    "tests/ingestion/mechanical/test_m1_owner_play.py": 520,
    # Each builds its own g1_store. They were unlisted and counted as 5 s, which
    # overloaded shard 7 (job 159248516801, 2h10m of tests before the runner was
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
}

#: Files that run before the rest of their shard. The installed-artifact
#: provisioning subprocess twice lost its runner when it started last, after the
#: shard's session caches and temporary databases had built up; the cause is not
#: proven, so it runs first instead.
FIRST: tuple[str, ...] = ("tests/test_installed_remote_runtime.py",)


def collected_files(root: Path) -> list[str]:
    """Every file holding a test pytest collects from *root*, in order."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "--no-cov"]
        + ["-p", "no:cacheprovider"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise SystemExit(f"pytest collection failed:\n{result.stdout}{result.stderr}")
    nodes = [line for line in result.stdout.splitlines() if "::" in line]
    return list(dict.fromkeys(node.split("::", 1)[0] for node in nodes))


def shards(files: list[str], count: int) -> list[list[str]]:
    loads = [0.0] * count
    groups: list[list[str]] = [[] for _ in range(count)]
    # Heaviest first, each to the lightest shard so far.
    for name in sorted(files, key=lambda name: (-WEIGHTS.get(name, 5.0), name)):
        lightest = loads.index(min(loads))
        loads[lightest] += WEIGHTS.get(name, 5.0)
        groups[lightest].append(name)
    # Each shard keeps the serial run's module order, FIRST files leading.
    order = {name: (name not in FIRST, position) for position, name in enumerate(files)}
    return [sorted(group, key=order.__getitem__) for group in groups]


def weights(paths: list[str]) -> dict[str, float]:
    """Observed seconds per test file, summed from shard outcome files."""
    seconds: dict[str, float] = {}
    for path in paths:
        durations = json.loads(Path(path).read_text(encoding="utf-8"))["durations"]
        for node, spent in durations.items():
            name = node.split("::", 1)[0]
            seconds[name] = seconds.get(name, 0.0) + spent
    return dict(sorted(seconds.items(), key=lambda item: -item[1]))


def main(argv: list[str], root: Path = ROOT) -> str:
    if argv[:1] == ["--weights"]:
        return "\n".join(f'    "{n}": {s:.0f},' for n, s in weights(argv[1:]).items())
    count, index = int(argv[0]), int(argv[1])
    selected = shards(collected_files(root), count)[index]
    if not selected:
        raise SystemExit(f"shard {index} of {count} is empty")
    return "\n".join(selected)


if __name__ == "__main__":
    print(main(sys.argv[1:]))
