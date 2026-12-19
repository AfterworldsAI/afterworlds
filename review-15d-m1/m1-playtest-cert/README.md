# CRD Issue 15d (#231) M1 playtest readiness: certification integration

Branch `crd-15d/m1-playtest-readiness`, base `6512ce5c` (#253 merged). No git
writes, publication or activation. This is evidence, not acceptance, and it
closes no inventory row.

## Decision: how a fall is certified

A fall (with Slow Fall and the Ring) is an adapter-owned consequence of the
mapper's move (#211). It is not a manifest `Operation`, since a GameMaster could
name one, and it is not a mapper operation. The simplest adequate certification
that fits the existing authority model is:

* **Shared rules:** a pinned component-level set, hashed exactly as an
  operation's governing set is (`capability._fingerprint`). The precedent for a
  pin outside `MANIFEST` is `GRANT_BASELINE`.
* **Per-subject records:** these stay under `certify_template`, as before.

A whole-record `certify_template("play.damage_and_healing")` was rejected,
because an override of any unrelated component would refuse every fall.

`capability.FALL_RULES` / `FALL_FINGERPRINTS` / `certify_fall` pin three sets.
Each is certified where its branch first reads it.

| Set | Components | When certified | Where |
|---|---|---|---|
| `fall` | 5: every component of `glossary.falling` (`fall_damage`, `prone_on_landing`, `falling_into_liquid`) and the reroll rules (`play.d20_tests/heroic_inspiration`, `/rerolls`) | every rolled fall | `falls._certified`, from `fall_preflight` (before the move's die) and `fall_record` (backstop) |
| `fall_damage` | 85: the check procedure (rerolls included), the save procedure (Relentless Rage's save), `damage_rolls`, `damage.DAMAGE_PROCEDURE`, `receiving_healing` (Relentless Rage's ceiling), every condition record | a fall that deals damage (not under the Ring) | same |
| `slow_fall_reaction` | 1: `glossary.reaction/reaction` | Slow Fall judged in a tracked encounter | `falls.reaction_spent_in` (from `slow_fall_ready` before the die, and from `_slow_fall_answer` before the question) |

**Why the sets are split.**
* A read trace was run first, before any certification existed. It covered
  `.claude-pr/m1-end-scratch/cert/trace_reads.py` (console, transcribed). It
  showed:
  * the Ring path reads only `glossary.falling` and the Ring;
  * every damaging fall reads `glossary.falling` and `play.damage_and_healing`.
* The remaining members follow from the code, not the trace:
  * resistance, vulnerability and immunity (`damage._modified`);
  * the conditions (`damage_responses`, `cannot_act`, Prone, Unconscious);
  * Relentless Rage's save (`rage.relentless_save` → `saves.prepare`/`roll`)
    and its ceiling.
* **The reroll rules are in `fall`, not only in `fall_damage`.** Heroic
  Inspiration may reroll any of the holder's dice except excluded purposes
  (`rerolls.Source.applies`, `announce`). The fall's die is the holder's
  `DAMAGE` roll (`movement.fall_request`), so it can be rerolled even under the
  Ring.
* `trace/trace_reads.py` re-runs the trace on this head, with output in
  `trace/trace_reads.out.txt`. That output includes certification's own reads,
  so it shows only which sets each branch certifies; it is not independent
  evidence. The Ring branch shows `glossary.falling`, the Ring and the reroll
  rules only.

**Reaction timing.** The `falls` README said the timing was "code-owned, as for
OA and Retaliation". `capability.py` contradicts that: `_REACTION_PROCEDURE`,
`_RETALIATION_PROCEDURE` and `creature_save_effect` all govern
`glossary.reaction/reaction`. Slow Fall now does the same.

**Refusals.** Each set refuses with `INCOMPATIBLE_CERTIFICATION` for another
release or for an override-changed component (`component_schema_id` includes
the supplying override), and with `MISSING_AUTHORITY` for a removed component.
The release check is now one helper (`capability._require_release`) shared with
`certify`; the messages are unchanged.

**Stale binding.**
* A paused fall's stored reads (`service.PreparedTurn.reads`) hold every
  subject's revision, exact binding (with its override set), holdings and the
  coordination. A changed binding or coordination therefore refuses the answer
  before any effect.
* The re-resolved fall also re-certifies.
* Witnesses:
  * `test_fall_certification_turn.py::test_authority_changed_after_the_question_refuses_the_answer[reaction/damage]`
    raises `ActionResolutionError`, spends no Reaction, leaves HP at 30, writes
    no audit and draws no die again;
  * `test_falls_encounter_turn::test_a_reaction_taken_after_the_question_refuses_the_answer`
    covers the coordination.

**Provenance and replay.**
* The fall record's `modifiers_json` gains `certificate`: the versions, the
  exact binding with its override set, and `fingerprints` for each set read.
* Slow Fall's `authorities` gains `rule:glossary.reaction` in an encounter.
* Both values are deterministic, so a replay or retry records them identically.
* Earlier records carry neither key. `writer_view` and `is_fall` never read them.
* No `src` reader parses a record's `certificate` (grep).

## Capability changes (`src/afterworlds/pipeline/rpg/capability.py`)

* `MANIFEST_VERSION` `15b-manifest-16` → `-17`: the fall pins are added and the
  exclusion text changes. `-16` is on `main`.
* `ADAPTER_VERSION` `15b-d20-20` → `-21`: runtime behaviour changed.
  * It covers Slow Fall in an encounter and the fall certification.
  * It also covers the combat refusals: the Aura of Devotion/Courage condition
    hit, a held feature's condition Immunity, Loathsome Limbs, and naming every
    save contributor.
* `CERTIFIED_RELEASE` is unchanged (C24).
* Stale exclusion corrected. "…feature Reactions other than Berserker
  Retaliation and Slow Fall outside a tracked encounter" now reads "…other than
  Berserker Retaliation and Slow Fall; Slow Fall where the Turn's other records
  take the mover's Reaction".
* Manifest prose: a grep found no stale mention of the combat changes.
* The history comment is appended; none is rewritten.

`falls.py` changes (certification only):
* `_certified` now calls `certify_fall` and returns the certificate. It
  replaces the local release check.
* `fall_preflight` and `fall_record` certify `fall_damage` only off the Ring
  path.
* `reaction_spent_in` certifies the Reaction.
* The record carries `certificate`.

## Recertification (`recert/`)

`recert/governing_components.py` compares every executable operation's
`_governing` at `6512ce5c` and at head, on the same selected C24 index
(`contest` with S1, in memory). It then lists each fall set's components and
fingerprint. Its evidence file is `recert/governing-components.json`, sha256
`d8134a48…12b77cf6`. The final run (console, transcribed):

```
binding: package 1299484e-…, release 5.2.1-corpus.8781d4e0-a3b, projection 6f4cce5b-…, override set 521a6242-…
versions: base -16/-20, head -17/-21
executable operations: 25
operation fingerprints moved from base: none
fall fall: 5 components, 5c7d8431…bc39355
fall fall_damage: 85 components, 61cc0a2c…abe37f1
fall slow_fall_reaction: 1 components, 91edbd55…a74247b
pins differing from evidence: none
recertification passed
```

The combat working changes therefore move no governing set: they add refusals
and read nothing new as authority.
* The first run refused, naming the three unset pins.
* After the reroll rules joined `fall`, a run refused naming only `fall:fall`.
* It was then re-pinned.

## Sibling audit

**Defect family.** A route executes a shared rule that its certified set omits.
This is the third round on this hotspot (C24 `weapon_attack`, then the M1
protections, now the fall).

| Sibling | Disposition |
|---|---|
| Fall's own rule (`glossary.falling`) | **patched**: `fall` set. It was record-level only before (`certify_template`, which checks the `overridden` flag); a component override is now caught by `component_schema_id` |
| Reroll rules on the fall's own die | **patched**: in `fall`, on every rolled fall, including under the Ring |
| Fall damage's shared reads (`take_damage`, `preflight`: `lost_first`, `hit_points`, `massive_damage`, `damage_at_0_hit_points`, `stable`, the whole-record `ZeroHitPointOutcomeFact` scan, resistance, vulnerability, immunity, conditions) | **patched**: `fall_damage`. The M1 protections note listed this as "owner decision needed"; the task now decides it as adapter-owned, under no new operation |
| Relentless Rage's save inside a fall (`saves.prepare`/`roll`) | **patched**: the check and save procedures are in `fall_damage`. The feature is per subject (`rage._relentless_fact` → `certify_template`) |
| Relentless Rage's Hit Point ceiling | **patched** for falls: `receiving_healing` is in `fall_damage`. The whole-record `shortcut:` at `rage.py:1343` remains; out of scope (`rage.py` not editable here) |
| Slow Fall's Reaction in an encounter | **patched**: `slow_fall_reaction` |
| Slow Fall, Monk source, Ring, Relentless Endurance | already safe: each is certified per read by `certify_template` (`falls._slow_fall`, `_typed`, `orc.terms`); its admission check is the record's `overridden` flag plus each component's and fact's `supplied_by_override_id` |
| Every manifest operation | already safe: the recert compares every governing set with the base, and none moved. The combat refusals read held keys only and refuse; they apply no authority |
| Whole-record `ZeroHitPointOutcomeFact` scan (`damage.py:882`, `:963`) | **out of scope**, shared with `weapon_attack` and the creature routes: an override adding such a fact to an ungoverned component of `play.damage_and_healing` would not be caught. It is the same on every damage route |

## Tests (focused diagnostics only; coverage off; not acceptance)

New files:

**`tests/pipeline/rpg/test_fall_certification.py`** (21 tests) covers:
* pins and binding provenance for each set;
* the governed membership, including `damage.DAMAGE_PROCEDURE`, the save
  procedure, conditions, the reroll rules and the Reaction (recurrence
  protection);
* for each set: override → `INCOMPATIBLE_CERTIFICATION`, with the other sets
  still standing;
* removal → `MISSING_AUTHORITY`;
* another release → `INCOMPATIBLE_CERTIFICATION`;
* preflight and backstop refusals before any question (`dice.asked == []`);
* the **guarded/bypassed** controlled negative (AC1): bypassing `certify_fall`
  lets the changed rule through;
* over-refusal controls:
  * under the Ring, damage and condition overrides land, while the fall's own
    rule and the reroll rule still refuse;
  * an unrelated override lands;
  * a Reaction override is not read outside an encounter, or for a mover
    without Slow Fall;
* the record certificate and Slow Fall's Reaction provenance, used and spent;
* deterministic replay;
* a historical record without a certificate still reads;
* a short fall certifies nothing.

**`tests/pipeline/orchestrator/test_fall_certification_turn.py`** (4 tests),
through the delivered Turn, path 1:
* a changed damage rule refuses before the move's die;
* a changed Reaction in a stored encounter refuses before the move's die;
* authority changed after the Slow Fall question refuses the answer, for both
  the Reaction and the damage rule.

Version pins moved in `test_bounded_checks.py`, `test_order_bonus_turn.py` and
`test_roll_source_turn.py`.

Runs on the final `capability.py`/`falls.py` (`venv/Scripts/python.exe
scripts/run_focused_tests.py`, `afterworlds` from this worktree's `src`):

| Run | Result |
|---|---|
| The two new certification files | **25 passed** |
| `test_falls`, `test_falls_c24`, `test_relentless_fall_turn`, `test_falls_c24_turn`, `test_falls_encounter_turn`, `test_relentless_endurance_c24_turn`, `test_c24_certification`, `test_c23_certification`, `test_order_bonus_turn`, `test_roll_source_turn`, and the two `test_bounded_checks` certificate/override nodes | **161 passed** |
| `test_spatial_turn`, `test_encounter_movement`, `test_m1_contributor_turns`, `test_sequence_engine`, `test_opportunity_attack_turn`, `test_retaliation_turn`, `test_character_reaction_turn`, `test_readied_action_turn`, `test_route_choice_turn`, `test_c22_grant_runtime` | **203 passed** |
| `test_certification.py` C24 nodes: an unrelated override leaves the others certified, every executable operation certifies on C24, the grant baseline, only the nine C24 records are stale, and contest with or without a changed S1 | **6 passed** |
| `test_ac1_contributor_comparison.py` (with the fall files; before the reroll re-pin, on which it does not depend) | 1 failed (below) |
| `test_srd_inventory.py`: the development check, byte regeneration and certificate-input nodes | **not completed**: stopped at the 20-minute background limit with no result |

Static checks:
* Black and Ruff are clean on the changed source, tests and evidence scripts.
* `mypy` (strict) is clean on `capability.py` and `falls.py`.

## Unresolved

* **`test_ac1_contributor_comparison.py::test_the_code_matches_the_reviewed_outcome[loathsome_limbs]`
  fails.** A Troll `creature_damage` case observed a silent 40 damage where the
  row expects a refusal.
  * The rule under test is the combat worker's in-progress
    `prose_holds.refuse_limbs` / `damage` change. No fall code and none of this
    certification change is on that path: every operation fingerprint is
    unchanged.
  * The row's case list in `ac1_contributors.json` does not match the failure's
    indexing, so that file is still being edited.
  * The failing set changed from the falls README's four rows to this one.
  * It was **not compared against the base**: no git writes, and no stash. Its
    attribution is unverified.
* **Path 1 can still refuse after the die in one case** (unchanged from the falls
  README). That case is a plain move whose later Turn records take the mover's
  Reaction. The Turn fails closed and nothing is written, but the die was drawn.
  Certification itself always runs before the die.
* **`fall_damage` is broad.** It certifies the full check and save procedure on
  every damaging fall, though only a raging Relentless Rage holder rolls that
  save. An override of one of those components refuses every damaging fall.
  This is accepted as consistent: every manifest operation already governs the
  check procedure whether or not it reads it, so such an override already
  refuses nearly all play. Upgrade path: a separate `relentless_save` set
  certified where `relentless_asked` holds.
* `_commit_turn_edges` certifies nothing itself. It replays the Reaction the
  certified fall record carries.

## Required integration (owned elsewhere; not edited here)

1. **Inventory owner.**
   * Rebind the header and proofs to `15b-d20-21` / `15b-manifest-17`.
   * `EXCLUSIONS` text changed, and it feeds `srd_inventory` membership.
   * `srd_inventory._certificate_inputs` reads `MANIFEST` only; it does not see
     `FALL_RULES`.
   * Regenerate, then link the new test IDs to the Slow Fall row, the
     `glossary.falling/fall_damage` row and the Ring row.
   * Until then, `test_srd_inventory` is expected to report version and
     exclusion drift. This is unverified: the run did not complete.
2. **`ci_test_shards.py`:** weights for the two new test files are unset.
3. **AC1 owner:** the `loathsome_limbs` row above, and the `slow_fall` row's
   text (see `../m1-playtest-falls/README.md`).
4. **Falls worker:** `test_fall_certification_turn.py` imports helpers from
   `test_falls_c24_turn.py` and `test_falls_encounter_turn.py` (`_rig`, `_ask`,
   `_answer`, `_seed`, `_reactions`, …), which are still changing.
5. **detect-secrets:** `recert/governing-components.json` holds sha256 values.
   The M1 protections equivalent has no baseline entry, but the hook was not run
   here. Stage only this file's entries if it adds any.
6. **Shared docs** (`issue-15d-srd-playability.md`,
   `issue-15d-ac1-contributor-comparison.md`): they should cite the fall
   certification.

## Not claimed

* the full suite, coverage, the full `test_certification.py`, `test_srd_inventory`,
  `pip-audit`, `detect-secrets` and CI;
* Codex review;
* row closures and M1 completion;
* publication, activation and Owner acceptance;
* the Graphify refresh, which was not attempted in this session.
