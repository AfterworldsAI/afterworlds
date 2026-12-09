# CRD Issue 15d (#231) — Experience award and level gain: verification evidence

Branch `crd-15d/xp-advancement` (carries sheet repair PR #241, unmerged, and
recorded C14 PR #242, merged), working tree on 8 December 2026. Design and
unsupported cases: `docs/architecture/issue-15d-srd-playability.md`, "Player
sheet repair and gaining a level" and "Surfaced for the Owner". This is
focused evidence, not acceptance or full-gate evidence.

## Environment caveats

* The shared `python` imports another checkout's `afterworlds`; tests ran with
  `-o pythonpath="src . ..."` so this tree's code was imported. Child
  processes a test spawns (`sys.executable -c ...`) do not inherit that, so
  `tests/operations/test_compaction.py` (6) and two
  `tests/services/dnd5e_state/test_lease_recovery.py` tests fail here by
  importing the other checkout. Neither module is touched by this change.
* `tests/api` needs `httpx2`, which is not installed here. An out-of-repo
  shim (`%TEMP%/aw_httpx2_shim/httpx2.py`, aliasing `httpx`) was put on the
  path. Not part of the change.
* No frontend toolchain: `npm ci` was denied in this session, so `vitest`,
  `tsc`, `eslint`, `prettier` and `openapi-typescript` could not run.

## Run (final tree)

| Check | Result |
|---|---|
| `python -m black --check src/ tests/` | 841 files unchanged |
| `python -m ruff check src/ tests/` | all checks passed |
| `python -m mypy src/` | no issues |
| `pytest --no-cov` on `tests/services/dnd5e_state`, `tests/persistence`, `tests/api/test_rpg_sheet_routes.py`, `test_remote_isolation.py`, `test_remote_fencing.py`, `tests/operations/test_disposal_registry.py` | 581 passed, 3 failed: the two lease-recovery child-process tests (environment, above) and `test_every_story_or_turn_bearing_table_is_registered` on `rpg_sheet_corrections` only, which PR #241's `c273d066` registers (left to that PR) |
| Disposal negative control | with the `rpg_sheet_advancements` registry line removed, `test_terminal_disposal_removes_the_advancement_log` fails (3 rows left); restored, it passes |
| `pytest --no-cov` on `tests/pipeline/rpg`, `tests/pipeline/orchestrator`, `tests/models` | see "Wider suite" |

## Schema

`frontend/src/api/schema.ts` is **not regenerated** with
`npm run generate-api-types` (npm denied). The current app's OpenAPI was
dumped with `scripts/dump_openapi_schema.py` (which imports this tree's
`src`), and `schema.ts` was edited by hand to match: `RpgDieRequestDTO`,
`RpgLevelOfferDTO.rolled_by` (replacing `rolled_allowed`),
`RpgSheetAdvanceRequest.roll`, `RpgSheetViewDTO.die_request`. A scripted
comparison found every OpenAPI path and schema name in `schema.ts`, and the
same property names on all 121 object schemas. Types and ordering were not
compared by tool; run `npm run check-api-types-drift` before review.

## Wider suite

| Run | Result |
|---|---|
| `pytest --no-cov tests/pipeline/rpg` | 1509 passed |
| `pytest --no-cov tests/pipeline/orchestrator tests/models` | 801 passed, 1 skipped |

A first attempt running all three directories at once was stopped at the
20-minute background limit with no result, and was rerun in two parts.

## Not run

* Full `pytest` with coverage (the 80% gate), `pip-audit`, `detect-secrets`.
* Frontend `vitest`, `tsc`, `eslint`, `prettier`, schema drift check.
* Graphify refresh.

## Integration of PR #241 at `d30c8fa2` (8 December 2026)

Merge of `crd-15d/repair-review` (`d30c8fa2`, dedicated correction-only
hosted billing) into this branch at `aeb0a9dd`. Focused diagnostics only,
not acceptance or full-gate evidence. The sections above describe the tree
before this merge and are kept as they were.

**Conflicts.** `services/rpg_sheet.py` and `test_sheet_repair.py` take this
branch's XP runtime (`advancement_blockers` reads the bound C14 table and the
Experience Point total); PR #241's closed-advancement version is superseded.
Its C14 row checks (levels 1–20, levels 1 and 2 at 0 and 300 XP) are kept in
`test_a_repair_is_not_a_way_to_a_level`. The design doc keeps this branch's
"Gaining a level" and "Surfaced for the Owner" and adds PR #241's "who pays"
evidence. Both terminal-disposal entries are present
(`rpg_sheet_corrections`, migration `0056`; `rpg_sheet_advancements`, `0057`;
`0057` revises `0056`).

**Added.** `test_a_correction_only_turn_never_awards_experience`
(`test_correction_turn_cost.py`): a waiver-admitted Turn that settles or
defers writes no `rpg_sheet_advancements` row and leaves XP unchanged; an
`experience_award` smuggled into the `determine_reduction` answer is an
unusable ruling, so nothing is written or charged and the hold stays.
`settle_correction` builds its result without an award, so no orchestrator
guard was added.

**Environment.** A worktree-local `venv` was created and the project
installed into it (`pip --python venv/Scripts/python.exe install -e .[dev]`),
which supplies `httpx2`; the shim above was not used. Tests ran with the
shared interpreter and `-o pythonpath="src . venv/Lib/site-packages"`; a
run-time check confirmed `afterworlds` was imported from this tree's `src`.

| Check | Result |
|---|---|
| `python -m black --check src/ tests/` | 842 files unchanged |
| `python -m ruff check src/ tests/` | all checks passed |
| `python -m mypy src/` | no issues |
| `pytest --no-cov tests/pipeline/orchestrator` | 641 passed, 1 skipped |
| `pytest --no-cov` on `test_sheet_repair`, `test_sheet_correction_turn`, `test_correction_turn_cost`, `test_sheet_advancement`, `test_experience_award_turn`, both migration tests (`0056`, `0057`), `tests/api/test_rpg_sheet_routes.py`, `test_turns.py`, `test_access_path.py`, `test_remote_isolation.py` | 171 passed |
| `pytest --no-cov` on `tests/operations/test_disposal_registry.py` and `test_correction_turn_cost.py` (rerun after an import reorder) | 28 passed; the earlier `rpg_sheet_corrections` registry failure is resolved |
| `schema.ts` regenerated (OpenAPI dumped by `scripts/dump_openapi_schema.py` against this tree's `src`, then `openapi-typescript` 7.13.0) | identical to the merged file |
| `tsc --noEmit` | **fails**: `RpgSheetPanel.tsx` lines 378 and 396, in an unstaged, unfinished `digitalFace` edit (one digital face kept per die request) that is not part of the merge |
| `vitest run` (excluding `RpgSheetPanel.test.tsx`) | 88 passed; 5 files (`App`, `AccountPanel`, `SignIn`, `StoryView`, `RpgPendingInteraction`) fail to load because they import the panel |
| `eslint . --max-warnings=0`, excluding `RpgSheetPanel.tsx` | passed |

Reported, not observed in this session: before the merge, the 12
`RpgSheetPanel` tests and TypeScript passed independently.

Not run after the merge, or not loaded: `RpgSheetPanel.test.tsx`,
`StoryView.test.tsx`, `App.test.tsx`, `AccountPanel.test.tsx`,
`SignIn.test.tsx`, `RpgPendingInteraction.test.tsx` (the merge touched the
first two, so player drafts, the held-correction play view and the level-up
panel have **no post-merge frontend test evidence**); `prettier`;
`tests/pipeline/rpg` and `tests/models`; the full Python suite with
coverage; `pip-audit`; `detect-secrets`. The merged `StoryView.tsx`,
`RpgSheetPanel.tsx` and `api/client.ts` were read, not tested: the
correction-held controls, the kept draft and the `sheet_correction` flag sit
beside the level-up UI without overlap, and the backend refuses a level while
a correction is held.

## Digital Hit Point die retry (`RpgSheetPanel`, on `21b29cdd`)

Completes the unstaged `digitalFace` edit named above (uncommitted).

* The unclosed `{digitalFace === null && (` is closed: the physical-die input
  and "Send result" are one fragment, hidden while a digital face is held.
* The face is held as `{ level, face }` and used only while the shown die
  request has that level; a failed send is retried with it ("Send the N
  rolled again"), never redrawn, and it clears on a successful send.
* A failed die send no longer clears an open repair review
  (`refused(err, true)`); the re-read still drops one whose revision moved.
  Drafts were already untouched by that path.
* Tests added in `RpgSheetPanel.test.tsx`: a failed digital send then retry
  sends `roll: 6` twice with one draw, keeps the repair draft and the held
  notice, and hides the physical entry; a failed physical send keeps an open
  held-correction review.

**Integration verification.** After the merge with PR #241, the frontend type check, ESLint and the full Prettier check passed. All 202 Vitest tests across 19 files passed, including the two browser-roll retry cases. Tests used the locked dependencies from `npm ci`.

## In-play HTTP proof of AC2 (on `8337a643`)

`tests/ingestion/mechanical/test_xp_advancement_on_published_release.py`:
`create_app` on a private copy of the published-release store (the recorded
C14 successor; the stored character's own binding is asserted on projection
`0c04114b-…`), fake provider, entitled
Sojourner (the 15c `client` fixture). Only the GameMaster's adjudication
output is scripted (the `gm` fixture now also takes a whole proposal dict;
lists still mean rolls). A level 1 Fighter at 299 XP reads as not eligible
(`next_level_at` 300); `POST /turns` delivers a 1 XP award (one `awarded`
event on that Turn); `GET /rpg/sheet` shows 300 XP, level 2 reached and the
Fighter offer; the advance preview writes nothing; the confirmed fixed gain
gives level 2 and maximum 18; the reread shows no problems or asks and the
stored `hit_point_gains` are `(level_1, fixed)`. Repeating the request is
`409 sheet_revision_stale`; repeating at the new revision is
`422 validation_failed` whose detail equals the sheet's own
`advancement_blockers` (300 does not reach level 3), with the sheet and
events (`awarded`, `advanced`) unchanged. No production code changed;
correction-only billing (PR #241) is not touched.

| Check | Result |
|---|---|
| `pytest --no-cov` on the new test (final version, binding and blocker assertions included) | 1 passed |
| `pytest --no-cov` on `test_bounded_d20_on_published_release.py` (its `gm` fixture changed) | 24 passed |
| `black`, `ruff` on both test files | clean |

Not run: the other modules importing `gm` (`test_rpg_actions_…`,
`test_sunlight_at_entry_…` and siblings; list scripts are unchanged), the
full suite with coverage, `mypy src/` (no `src` change), `pip-audit`,
`detect-secrets`, frontend checks. Both pytest counts are rtk-summarised
(Bash tool; the PowerShell tool and `RTK_DISABLED` were denied in this
session), run with `-o pythonpath="src . venv/Lib/site-packages"`, not
through `scripts/run_focused_tests.py`. The `bounded_d20` run predates the
final assertion edits, which touched only the new file.

## Admitted cells and gained features in play (on `1f9eb87d`, 8 December 2026)

`origin/main` is `78b6bf5e` (the PR #241 merge); its tree equals
`d30c8fa2`, already merged here, so `git diff d30c8fa2 78b6bf5e` is empty.
A `git merge origin/main` was not permitted in this session.

Added to `test_sheet_advancement.py`, no production change:
`test_every_admitted_cell_gains_a_valid_sheet` (Barbarian 2, Fighter 2 and
5, Rogue 2 and 5 on the bound package) and
`test_a_gained_level_brings_its_features_guards_into_play` (a Fighter's
check and a Barbarian's Dexterity save work at level 1 and are refused,
typed, after the gain, by Tactical Mind and Danger Sense). The other
features' effect is read from code and recorded in the design doc, "What
the gained features do in play".

| Check | Result |
|---|---|
| `pytest --no-cov tests/services/dnd5e_state/test_sheet_advancement.py` | 35 passed |
| `black --check`, `ruff check` on that file | clean |

Same environment caveats (rtk-summarised Bash runs, `-o pythonpath`). Not
run: the full suite with coverage, `pip-audit`, `detect-secrets`, frontend.

## XP award review correction (on `fb31a0e4`, 8 December 2026)

Repairs `fb31a0e4`'s creature-reward handling to the settled boundary. A
challenge award is the GameMaster's discretion (`rules-glossary.md:788`). A
creature's XP is the printed stat-block value (`monsters.md:203-207`,
`rules-glossary.md:1364`), which the selected package does not type. So a
`basis: "creatures"` award is refused by the adjudication pass as a typed
`unsupported_capability`, whatever amount it carries, in fixed text that names
no creature. The Turn fails, and no sheet field or event is written.

Removed:

* the story-wide guard that refused a challenge award while any stored
  creature was dead and unclaimed (it listed creature ids in
  `pipeline_error_summary` and blocked unrelated awards);
* the `held` advancement event, from migration `0057`, the ORM and its test;
* `creature_ids` and the creature lookups in `rpg_sheet`;
* the held Writer view;
* the unfinished debug HTTP test;
* the doc's invented Owner-choice lists.

A Turn retried after a failed delivery still awards a challenge once, which
the existing award-turn and advancement tests cover.

| Check | Result |
|---|---|
| Baseline at `fb31a0e4` (award turn, XP HTTP, migration 0057) | 15 passed, 1 failed (the debug HTTP test) |
| `pytest --no-cov` on every test file this branch touches: remote fencing and isolation, sheet routes, bounded d20 and XP on the published release, migrations 0056 and 0057, action-resolution migration, correction turn cost, experience award turn, sheet advancement, sheet repair, sheet correction turn | 217 passed |
| `pytest --no-cov tests/pipeline/rpg tests/models` | 1669 passed |
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` | clean, clean, no issues |

New HTTP proofs (`test_xp_advancement_on_published_release.py`):

* A challenge award delivers beside a hidden dead creature and a living one,
  and the response names neither.
* A creature reward, with and without an amount, is refused typed. It pays
  nothing and names neither creature nor the reason, and the next challenge
  award then delivers.

The new assertion on the refusal's exact text passed against this tree's
code, which shows the tree's `src` was imported.

What still stops a creature's defeat being paid as a challenge amount is the
prompt alone.

Not run:

* the full suite with coverage;
* `pip-audit` and `detect-secrets`;
* frontend checks;
* `tests/pipeline/orchestrator`;
* a negative control of the new HTTP test against the old guard;
* Graphify (this continues PR #244).

## On C15 (`crd-15d/advancement-on-c15`, merge `e47590b5` of PR #244's head with C15 PR #243 at `7b431e10`, 8 December 2026)

Local only: no PR, no push, no merge. Focused diagnostics, not acceptance or
full-gate evidence. The sections above are kept as they were; the C14
projection they name (`0c04114b-…`) is that run's binding.

**The HTTP witness on C15.** At the merge,
`test_an_award_to_300_is_gained_as_level_2_once_over_http` failed only on its
binding assertion: the stored character was bound to
`82d3eacc-a0b8-5110-98eb-d747789e942b`, the C15 projection pinned in
`tests/pipeline/rpg/test_certification.py`. The assertion now expects that
projection, before the award and again after the confirmed gain; the rest of
the witness passed unchanged.

**A first level in a new class.** See the design doc, "Gaining a level" >
"A first level in a new class". Admitted: Monk 1, the one class whose
`as_a_multiclass_character` record grants nothing and whose level 1 features
need no choice or recorded field. Every other class is refused by name for its
entry grants and level 1 features. New tests:

* `test_sheet_advancement.py`:
  `test_a_new_class_needs_the_bound_prerequisite_for_every_class` (Monk
  "and", Fighter "or" by Dexterity alone, a short current Barbarian, both
  named, no prerequisite for a further held level, the least score and the
  connective restated in the binding change the answer, an unstated
  prerequisite refuses);
  `test_each_other_class_is_refused_for_its_own_reason` (all scores 13: only
  Monk admitted; Rogue, Barbarian and Wizard reasons; Barbarian to Monk is
  the Armor Class choice; an override on the entry record; a non-class key;
  the Elf's character level 3);
  `test_a_fighter_enters_monk_through_the_sheet_offer` (offer, preview,
  confirm: Fighter 1 / Monk 1, maximum 11 + 5 + 1 = 17, d10 and d8 pools,
  validator and readiness clean, nothing else on the sheet moved, one
  `advanced` event at class level 1; Armor Class then refused in play for
  `unarmored_defense`);
  `test_an_ineligible_new_class_leaves_the_sheet_intact` (Wisdom 12: fixed
  and rolled under both dice modes refused with the offer's sentence, no die,
  no event, sheet unchanged).
* `test_xp_advancement_on_published_release.py` (over HTTP on the published
  C15 release): Monk 1 offered beside Fighter 2 and gained (maximum 17,
  still bound to C15); Wisdom 12 refused `422` with the offer's sentence, a
  non-class key `422`, nothing written.
* Existing tests that took the single offer now select the held class's.

| Check | Result |
|---|---|
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` | 844 unchanged, clean, no issues |
| `pytest --no-cov tests/services/dnd5e_state`, sheet routes, remote isolation and fencing, migration 0057, XP and bounded d20 on the published release | 432 passed, 2 failed: the two `test_lease_recovery` child-process tests (environment, above) |
| `pytest --no-cov` on `test_certification`, `test_sheet_effects`, `tests/pipeline/orchestrator/test_service.py`, migration 0056, disposal registry | 474 passed |

Environment: the shared interpreter with
`-o pythonpath="src . <15d-xp-advancement venv site-packages>"` (this
worktree has no venv; that one supplies `httpx2`). Exact refusal-text
assertions passed against this tree's code. Runs were rtk-summarised.

**Follow-up (review).** Added `test_monks_entry_record_states_only_the_two_reviewed_facts`
(the entry component holds exactly the empty grant and the count-0 skill
choice, no option) and `test_a_rolled_first_level_uses_the_new_classs_die`
(`ai_rolls`: the server rolls `1d8` on confirmation, maximum 11 + 7 + 1;
`player_rolls`: the request is stored for Monk class level 1 at character
level 2 before any result, a 9 is refused "1 to 8", the 7 is used once and
then stale). An empty primary-ability row now refuses rather than passing.
The `RpgLevelOfferDTO` description from `model_json_schema()` was compared
with `schema.ts` by script and matches.

| Check | Result |
|---|---|
| `pytest --no-cov` on `test_sheet_advancement.py`, the published-release XP file, `test_rpg_sheet_routes.py` (final code) | 71 passed |
| `pytest --no-cov tests/pipeline/rpg` (final code) | 1535 passed |
| `black --check`, `ruff check` (`src/`, `tests/`), `mypy src/` | clean |

Not run: the full suite with coverage, `pip-audit`, `detect-secrets`,
frontend checks (no `node_modules` here; the only frontend change is the
`RpgLevelOfferDTO` description in `schema.ts`), Graphify. The level-up
panel now lists one refused line per other class; no frontend test covers
that view.

## C16 successor compatibility check (#231 follow-on, 8 December 2026)

Branch `crd-15d/c16-advancement-check`: the recorded C16 data (`44b61de6`)
merged with PR #244 `d4cf9f0d` (`5dc8d1a4`). PR #244 is unchanged. The C15
results above stay as historical evidence. This section records the re-run
on C16 (projection `ef142713-f553-5673-8cc7-8317c0947081`).

On the merge, before any edit, the advancement, award-turn and
published-release XP files gave 76 passed and 3 failed. All three failures
were the published-release test's C15 projection pin (`82d3eacc-…`). The
store now binds C16. Those three HTTP tests stopped at the pin, so their
bodies did not run before the edit:

* the Fighter 2 gain;
* the Monk entry;
* the ineligible entry.

Only the final run below witnesses them on C16. The service-level tests in
`test_sheet_advancement.py` passed on C16 before any edit. They cover the
Fighter 2 gain, the Monk entry with fixed and rolled dice, the unmet
prerequisite, the refused grants, and no mutation on refusal.

Changed:

* The projection pin is now `C16_PROJECTION`, and the comment keeps the C14
  and C15 history.
* The creature-reward refusal text was "…fixed by its stat block, which
  these rules do not yet state, so none are paid". That is false on C16,
  which types each creature's printed XP. It now reads "…fixed by its stat
  block, which the engine does not yet pay, so none are paid". The new text
  is also true of a story still bound to C15. The kind
  (`unsupported_capability`), the timing (before schema validation) and the
  fixed, creature-free text are unchanged. No payout was implemented.
* The same stale reason appeared in two more places, which now say the
  engine does not yet pay the value:
  * the `experience_award` tool description in `caller.py`, which the model
    reads;
  * the `AdjudicationExperienceAward` docstring in `models/rpg.py`.
* The prompt's matching clause is now v26. Only the wording changed, and
  every refusal instruction is kept verbatim.
* The architecture doc's three statements that the package does not type
  creature XP now point to the C16 section.

The refusal-text assertion was run against the new code before the test was
updated. It failed on the old text (2 failed), which proves this checkout's
`src` was imported. It was then updated.

| Check | Result |
|---|---|
| Merge, before edits: the published-release XP file, `test_experience_award_turn.py`, `test_sheet_advancement.py` | 76 passed, 3 failed (the C15 pin) |
| Negative control: the `creatures` cases against the new text, old assertion | 2 failed, as expected |
| Final: those three files with `test_adjudication_service.py`, `test_sunlight_determination.py`, `test_rpg_sheet_routes.py` and `test_correction_turn_cost.py` | 156 passed |
| `black --check`, `ruff check` (the changed Python files), `mypy src/` | clean, clean, no issues |
| After the `caller.py` and `models/rpg.py` wording: the published-release XP file, `test_experience_award_turn.py`, `test_sheet_advancement.py`, `test_rpg_sheet_routes.py`, `test_correction_turn_cost.py` | 110 passed |
| After the same wording: `tests/pipeline/rpg` (includes adjudication service and sunlight determination) | 1559 passed |
| `black --check`, `ruff check` on `caller.py` and `models/rpg.py`; `mypy src/` | clean, clean, no issues |

Environment: the shared interpreter, with `-o pythonpath` set to this
checkout's absolute `src`, its root and the 15d-xp-advancement venv's
site-packages. Env-var prefixes (`PYTHONPATH=…`) were denied in this
session. No subprocess fixture is on these test paths. Runs were
rtk-summarised.

Not run:

* the full suite with coverage;
* `pip-audit` and `detect-secrets`;
* frontend checks;
* Graphify;
* the other #244 test files on C16: remote fencing and isolation, bounded d20
  on the published release, migrations 0056 and 0057, action-resolution
  migration, `tests/pipeline/orchestrator`.

A combined run of all of the above was killed at its time limit. It was then
re-run as the two runs listed.

The "does not yet pay" wording above was true of
`crd-15d/c16-advancement-check` when written. It is superseded by the
solo creature reward below, which pays; the merge into
`crd-15d/solo-creature-xp` keeps the paying text in `caller.py` and
`models/rpg.py` (prompt v27).

## Solo creature reward on C16 (`crd-15d/solo-creature-xp`, 8 December 2026)

The code is in checkpoint `76967be2`, on top of `f48b5f32`. The docs and the
tests added after review follow it.

What was built is in the architecture doc, under "The award" and "Unsupported
legal cases". In brief, the GameMaster's `creatures` award names one creature
and carries no amount. It pays the Wolf's bound printed 50 once. This happens
only when the lone character's own delivered, visible weapon attack set that
creature dead. That attack is a direct audit row, or a record in a completed
sequence, on a roll or a decision. The award is recorded in
`rpg_creature_rewards` (migration `0058`), in the same transaction as the
award. Everything else is refused in one fixed text, and the reason is logged.

| Check | Result |
|---|---|
| `test_creature_reward_on_published_release.py` (production orchestrator, published C16 release) | 13 passed, then 4 added after review (by node id): 4 passed |
| Award turn, published-release XP, sheet advancement, correction cost, migrations 0057/0058, action-resolution head, disposal registry, remote isolation | 139 passed |
| `tests/api/test_pipeline_wiring.py`, `test_rpg_sheet_routes.py` | 10 passed |
| `tests/services/dnd5e_state` | 360 passed, 2 failed (`test_lease_recovery.py`, see below) |
| `tests/operations`, `tests/pipeline/rpg`, `tests/persistence` and others | 1883 passed, 6 failed (`test_compaction.py`, see below) |
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` | clean, clean, no issues |

The 8 failures all start a child Python process, and the ini `pythonpath`
setting is not passed to it. Both files were re-run through a launcher that
sets an absolute `PYTHONPATH`, which the child inherits: this checkout's
`src`, its root, and the XP venv's site-packages. All 18 passed
(`test_compaction.py`, `test_lease_recovery.py`).

The four tests added after review:

* A hidden melee attack is refused before any die, so the wolf lives and
  the claim is refused as "not dead". The sequence path therefore has no
  hidden kill. Its required `visibility` is unit-checked instead.
* A `player_rolls` thrown Dagger pays 50. The evidence is on a roll event,
  not the decision.
* A changed template digest is refused. At delivery, a re-proof that differs
  from the priced proof, or a different amount, is stale. Nothing is
  written.
* Attribution: a `creature_attack` record never counts as a kill, and a
  `weapon_attack` is always the Turn's character's own (`attacks.prepare`).

Environment: the shared Python 3.12, with
`-o pythonpath="src . <15d-xp-advancement venv site-packages>"`. Before
that path was added, `tests/api` could not import `httpx2`.

Not exercised:

* a creature that prints 0 XP;
* a kill in a sequence that is checkpointed but not completed (held);
* a true two-character story (only a sheet that is not the story's only
  character was refused, at the reader);
* an HTTP-route witness of the payment (the product path ran through
  `build_orchestrator`).

Not run: the full suite with coverage, `pip-audit`, `detect-secrets`,
frontend checks, Graphify (refresh denied in this session).

## Merge of `crd-15d/c16-advancement-check` and the reviewed family (8 December 2026)

**Merge.** Merge `e5f08f6` has two parents: `1d3b8e90` and `789ca9bb`. The
only commit unique to the incoming branch was `06d2179f`, which said "does
not yet pay". The paying text was kept in three places: the `caller.py`
tool description, the `models/rpg.py` docstring, and prompt v27 (already
merged). This file keeps both evidence sets. Before any further edit, the
focused set ran on `e5f08f6`: the published-release reward and XP files,
the award turn, sheet advancement, migrations 0057/0058 and the
adjudication service gave **116 passed**. `afterworlds.__file__` was this
checkout's `src`, and the Alembic chain is single to `0058`.

**Family.** `creature_rewards.REVIEWED_TEMPLATES` widens from the Wolf to
259 of the 336 C16 profiles. The other 77 are held. The first commit,
`60eb7764`, admitted 260. A follow-up screen of always-on defensive traits
then held the Invisible Stalker: the attack path reads only recorded
conditions. The same commit moved the end-to-end additions into their own
file. The source review, the
classes and the borderline names are in
`review-15d-m1/creature-xp-family/FAMILY.md`. `printed_experience_points`
was extracted from the reader so the family test can call it. The
visibility predicate (`_killed`, `_defeats`) is unchanged.

| Check | Result |
|---|---|
| `test_creature_reward_family.py`, final: pin, held reasons, 259 admitted blocks, each paying on the bound index, sub-heading pin, negative control, missing fact | 267 passed (earlier runs caught two test-side faults, both fixed: a "Lesser Restoration" false positive and the caplog level) |
| `test_creature_reward_on_published_release.py` (the Wolf tests, Zombie as the held example) plus `test_creature_reward_family_on_published_release.py` (Rat 10, Giant Rat 25, Ogre 450, T-rex 3,900; one real kill per held trait class refused, Invisible Stalker included; the Fighter 1 threshold path) | in the run below |
| Final: those three files with the published-release XP file, award turn, sheet advancement, migrations 0057/0058, the initiative and creature rosters, `tests/api/test_pipeline_wiring.py` | 391 passed |
| `tests/pipeline/rpg` as a whole, on `60eb7764` (260 admitted; before the Stalker hold) | 1826 passed. Not re-run on the final head: the final head changes only the family file (re-run above) and one module entry |
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` (final) | clean, clean, no issues |

The threshold path ran on the production orchestrator with the published
C16 store:

1. A Fighter 1 already has a delivered challenge award of 100.
2. A shown thrown Dagger kills a Death Dog (CR 1). The view then shows 100
   XP and no advancement.
3. The creature award's Writer fails once. Nothing is written: no sheet
   change and no reward row.
4. The retry pays 200 once, for a total of exactly 300.
5. A fresh engine on the same store refuses a repeat claim in the fixed
   text. The sheet view
   shows level 1, 300 XP, `reached_level` 2 and `advancement_available`.
6. `api.rpg_sheet.run_sheet_advance` gains Fighter 2.
7. The log reads `challenge`, `creatures`, `advanced`, and there is one
   reward row.

Environment: as above, with `-o pythonpath`; rtk-summarised.

Not exercised:

* A creature on a real pre-C16 binding. The test store publishes C16 only.
  Missing authority is witnessed at the reader with the authority read
  stubbed to return no fact.
* A party or a true two-character story. Division is held; the competing
  policies are under "Surfaced for the Owner".
* Melee kills of non-Wolf templates (the CR spread used thrown Daggers),
  and `player_rolls` for non-Wolf templates.
* An HTTP-route witness of the award. The advance ran through the API seam
  function, not over HTTP.

Not run: the full suite with coverage, `pip-audit`, `detect-secrets`,
frontend checks, Graphify (refresh denied in this session).

## Encounter settlement, #231 policy B (`crd-15d/encounter-xp-pool`, 8 December 2026)

**Authority.** This slice's assignment of 8 December 2026 states that #231
policy B is approved and gives it as: "GM identifies party members who
materially helped, including nondamaging support; pool encounter XP, divide
it equally among identified helpers and round down once. Two Wolves worth 50
each shared by three give 33 apiece. Include NPC companions where the GM
identifies them." The approving statement is not on #231 or PR #244 when
this was written. This quotes the assignment, not the Owner; record the
ruling on #231 before relying on it as an Owner Decision. SRD 5.2.1 states
no division rule, so this is Afterworlds' policy, not a source reading.

**What changed.** It is on top of `e5f08f62` (the solo reward above), and
the solo payment is replaced. The `creatures` award now names `helpers` and
neither a creature nor an amount. It settles the story's latest **ended**
encounter once, read from `rpg_turn_edges`. The pool is every dead,
unpaid combatant creature that is not a helper, each proved by the
unchanged `creature_rewards.creature_reward`. One unprovable dead combatant
refuses the whole settlement. The share is the pool divided by the helpers,
rounded down once. Delivery writes the following all or nothing: the
settlement, each creature (keyed, so it pays once), one share per helper by
identity, and the character's sheet with its `awarded` event when the
character is named. A companion's share is recorded and moves nothing on
its stat block. What XP then does for it is surfaced for the Owner in the
architecture doc and not decided in code. Migration `0059`, prompt v28.

**Seams.** No sibling roster or attack-observation branch was found, judged
from `git worktree list` and the 25 most recently committed local and remote
refs. The roster is read from the logged encounter edges
(`encounter_rewards.last_ended_encounter`). `REVIEWED_TEMPLATES`,
`_killed` and `_defeats` in `creature_rewards` are untouched, and settlement
only calls them, so widening attack observation widens what can be pooled
without touching settlement. The only edit to `creature_rewards` is its
paid check, which now also reads `rpg_xp_settlement_creatures`.

**Review follow-ups (after `205f15b9`).** A creature the character is
recorded as killing is refused as a helper (it is a foe). An unreachable
"character helper is not the story's" branch was removed; the roster check
already refuses it. A test was added for a defeat the earlier solo reward
paid, which is left out of the pool. Prompt v28 now says that a dead
companion not named is counted as a foe, so it holds the settlement.
After `end_encounter` the GameMaster's scene lists every story subject by
id and name, but not the ended roster. A wrong helper is refused without
saying which. This is not exercised with a live model.

Re-run on the final tree: the settlement file (21 tests), migrations
0059/0058, the action-resolution head, the disposal registry, sheet
advancement, correction cost, the award Turn, published-release XP and
`tests/api/test_pipeline_wiring.py` gave 148 passed. `black --check`,
`ruff check src/ tests/` and `mypy src/` were clean. `tests/pipeline/rpg`
was not re-run after the follow-ups, which touch only `encounter_rewards.py`,
the prompt text and the settlement tests.

| Check | Result |
|---|---|
| `test_creature_reward_on_published_release.py` (rewritten: production orchestrator, published C16 release) | 18 passed, then a roster unit test added: 1 passed |
| Migrations 0059/0058, action-resolution head, disposal registry | 15 passed |
| Sheet advancement, correction cost, award turn, published-release XP | 108 passed |
| Bounded checks, sunlight at entry, migration 0057, mapper store | 200 passed |
| `tests/services/dnd5e_state`, `tests/persistence`, `tests/operations`, API wiring, sheet routes, remote isolation | 656 passed, 8 failed (the child-process cases below) |
| `tests/pipeline/rpg` (on `205f15b9`, kept attached to completion) | 1559 passed |
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` | clean, clean, no issues |

The 8 failures (`test_lease_recovery.py` 2, `test_compaction.py` 6) start a
child Python process, which does not inherit the ini `pythonpath` and so
imports the other checkout. Re-running them with an inherited `PYTHONPATH`,
as was done above, was not possible here: environment-variable prefixes are
denied in this session. They are not verified on this branch.

Environment: the shared Python 3.12 with `-o pythonpath="src ."` (plus the
`15d-xp-advancement` venv's site-packages for `tests/api`). A migration test
asserting head `0059`, which exists only in this checkout, passed, so the
worktree's code was the one imported.

Not exercised: a companion that joins mid-fight being named a helper end to
end (the roster's `join` handling is unit-tested on a synthetic edge log);
a creature that prints 0 XP; a share that rounds to 0 for the character
through the orchestrator (the 0-share row is covered at the schema only);
an HTTP-route witness. Not checked in code: that a pooled kill happened
between its encounter's start and end.

Not run: the full suite with coverage, `pip-audit`, `detect-secrets`,
frontend checks, Graphify (refresh denied in this session), CI, Codex
review. Local commits only: no push, PR or merge.

## Integration: the reviewed family and the Owner's settlement decisions (`crd-15d/encounter-xp-pool`, 8 December 2026)

**Authority.** The integration assignment of 8 December 2026 relays the
Owner's decisions on #231 policy B (quoted in the architecture doc,
"Encounter settlement"). It is not on #231 or PR #244 at the time of
writing as far as known (#231 was not re-read this session: `gh` needed approval); record it there before relying on it as an Owner Decision. The
visibility-stamp branch (`crd-15d/visible-creature-reward`) is obsolete
under it and is not merged.

**Family.** `crd-15d/solo-creature-xp` at `4dc13601` (259 admitted, 77
held) was taken file by file from `4dc13601` (one blob hash checked; `git diff --stat 4dc13601 HEAD` over the family directory and its unit test shows only the intended FAMILY.md and `Unproved` edits), because
`git merge` was not available in this session. Overlaps were resolved by
hand: see `review-15d-m1/creature-xp-family/FAMILY.md`, "Integration".

**What changed in behaviour.**

* The claim names every defeated creature (`killed` or `neutralized`, with
  a rationale) and every helper (with a contribution). Prompt v29.
* A kill is any delivered record that set the creature dead, by any actor
  and at any visibility, delivered within the encounter's Turns. The
  character-only and not-hidden conditions are gone.
* A `neutralized` creature must be alive; the GameMaster determines the
  rest.
* A companion (an open association) is refused as a defeated creature. A
  dead creature helper must have died within the encounter, and not to the
  character's own weapon.
* Any ended, unsettled encounter can be settled, newest first, so an older
  one is not stranded.
* The Writer is told only the character's own amount and total; nothing
  when the share is 0. The `awarded` event no longer carries the
  encounter, pool or helper count; it carries `settlement_id`.
* The private record is the settlement row's `payload` (below). No
  migration.

### Private settlement record (for the out-of-character reviewer)

A separate worker can verify each settlement after the fact. Nothing here
reaches the player: the only player-facing trace is the character's own
amount and total (the Writer's one sentence, and the sheet).

**Durable references.** `rpg_xp_settlements.settlement_id` is the
reference. It is reachable three ways:

* from the delivered Turn: `rpg_xp_settlements.turn_id` (unique);
* from the character's sheet event: the `awarded` row in
  `rpg_sheet_advancements` carries `settlement_id` in its payload, and the
  character's `rpg_xp_shares` row names that event's `event_id`;
* from a creature: `rpg_xp_settlement_creatures.creature_id` (primary key)
  names its `settlement_id`.

The rows are written once, in the Turn's transaction, and only ever
inserted by `services/rpg_sheet._settle`. That is a convention: migration
`0059` adds no update or delete trigger (unlike the roll audit). Its
downgrade refuses while a settlement exists; terminal disposal removes
them with the story.

**`rpg_xp_settlements` columns.** `story_id`, `encounter_id`, `turn_id`,
`pool`, `helpers` (the count), `share`, `recorded_at` and `payload`.

**`payload` (schema 1).** Every field is deterministic, which is what lets
delivery compare it to the priced settlement.

| Field | Meaning | Checked by code? |
|---|---|---|
| `schema` | `1` | — |
| `decided` | `"gamemaster"` | — |
| `reason` | the GameMaster's reason for the award | no (GameMaster's words) |
| `character_sheet_id` | the story's character | yes |
| `encounter.encounter_id` | the settled encounter | yes: ended, unsettled, newest in which the claim proves |
| `encounter.start_turn_id`, `end_turn_id` | the Turns that logged its `start_encounter` and `end_encounter` | yes |
| `encounter.start_edge_sequence`, `end_edge_sequence` | those edges' per-story `rpg_turn_edges.sequence` | yes |
| `encounter.roster` | every combatant in its start and join orders, leavers included | yes |
| `defeated[]` | `kind`, `subject_id`, `outcome` (`killed` / `neutralized`), `rationale` (the GameMaster's), `template`, `experience_points` (printed), `evidence` | see below |
| `defeated[].evidence.records[]` | each delivered record that set it dead: `source` (`rpg_roll_audit` with `audit_sequence`, or `action_resolution_events` with `sequence_id` and `event_id`), `turn_ids` (the delivering Turns), `operation`, `actor` (the acting subject when the record names one, such as a creature attack's attacker; otherwise null, and a `weapon_attack` is always the character's), `target`, `visibility`, `digest` | yes: dead now, at least one record, every record within the window, digest unchanged. Empty for `neutralized` |
| `defeated[].evidence.template_digest`, `projection_uuid`, `override_set_uuid` | the binding the printed value was read under | yes |
| `helpers[]` | `kind`, `subject_id`, `contribution` (the GameMaster's), `companion` (an open association with the story's character or party), `dead` | partly: on the roster, named once, not a defeated creature; a dead creature helper died within the window and not to the character's `weapon_attack` |
| `unnamed[]` | combatants on the roster the GameMaster named neither defeated nor helper | — (for completeness review) |
| `pool`, `divisor`, `share`, `remainder` | sum of printed values; number of helpers; `pool // divisor`; what rounding dropped | yes |

**What the reviewer is there to judge (code does not).** Whether each
helper materially helped (`contribution`). Whether each `neutralized`
creature's threat was genuinely ended under the SRD (`rationale`; code
checks only that it is alive). Whether each `killed` creature was a foe:
code refuses only an associated companion. Whether the lists are complete:
`unnamed` shows who was left out, and an unnamed defeat can never be paid
later. Whether the `reason` matches the story.

**Per-creature and per-recipient rows.** `rpg_xp_settlement_creatures`
holds `experience_points` and `evidence`: the `defeated[].evidence` above
plus `template` and `outcome`. `rpg_xp_shares` has one row per helper, with
exactly one of `sheet_id` / `creature_id`, its `experience_points`, and
`event_id` for the character's `awarded` event (null for a creature, and
for a character share of 0). A companion's share is durable there by its
identity; nothing reads it to change its stat block.

### Runs (this integration, final tree)

| Check | Result |
|---|---|
| `test_creature_reward_on_published_release.py` (rewritten: settlement, hidden and companion kills, neutralization, older encounter, companion target, dead roster entries, private record, Writer leak checks) | 22 passed, 1 failed (a roster fixture lacking `recorded_at`); after the fix that test passed alone |
| `test_creature_reward_family_on_published_release.py` (ported to encounters; thrown-Dagger kills, since the club misses the Shield Guardian and the Invisible Stalker) | 10 passed (an earlier club-kill run gave the same 8 and 2 misses) |
| Award turn, published-release XP, migration 0059, sunlight at entry, bounded checks (with the earlier family run) | 227 passed, 2 failed (club misses, fixed by the Dagger kill) |
| `test_creature_reward_family.py` | 267 passed |
| Added after review: a dead Wolf carried onto a newer roster settles in the older encounter it died in (the newest-first fall-through), with `test_sheet_advancement.py` and migration 0059 | 61 passed |
| `tests/pipeline/rpg`, the award turn, migration 0059, `tests/operations` | 1867 passed, 6 failed (`test_compaction.py`: a child Python process imports the other checkout; not verified here) |
| `black --check src/ tests/`, `ruff check src/ tests/`, `mypy src/` | clean, clean, no issues |

Environment: the shared Python 3.12 with `-o pythonpath="src ."`. The family
unit test uses `creature_rewards.Unproved`, which exists only in this
checkout, so the worktree's code was imported.

Not exercised: a live model filling the v29 claim; a companion that joins
mid-fight named end to end (the `join` roster is unit-tested on an edge
log); a creature killed by a spell or another path that writes no death
record (refused by construction); an HTTP-route witness of the settlement.

Not run: the full suite with coverage, `pip-audit`, `detect-secrets`,
frontend checks, `tests/services/dnd5e_state` and `tests/persistence` as a
whole, Graphify (refresh needed approval this session), CI, Codex review.
Local commit only: no push, PR or merge.

## Combined #231 candidate (`crd-15d/c16-encounter-awards`, 8 December 2026)

Merge `65a1e829` brings `crd-15d/ooc-billing` (`b92d6c39`, hosted OOC
diagnostic billing) into the encounter-reward and OOC-verification
integration (`9ef1d5a2`). It also takes the documentation and fixture
corrections of `crd-15d/encounter-xp-pool` at `4a1b2469` by content, not
as a parent. In `pipeline/rpg/ooc_outcomes.py` the settlement-agreement and
character-knowledge checks are kept (`known`, `hidden` and `unknown`
disclosure, `_XP_LIMIT`, settlement looked up by id), returning the typed
`Answer`/`OocVerdict` that billing reads. The billing side's stale
`public` disclosure value is dropped. `5dc1e07` corrects the round-trip
head assertion to `0060`, the single migration head.

### Runs (on `5dc1e07`, shared Python 3.12, `-o pythonpath="src ."`, `--no-cov`)

| Check | Result |
|---|---|
| `black --check` (resolved files), `ruff check src/ tests/`, `mypy src/` | clean, clean, no issues |
| `test_action_resolution_migration.py::test_the_empty_schema_round_trips` before `5dc1e07` | failed: head `0060`, asserted `0059` |
| `test_ooc_outcomes.py`, `test_action_resolution_migration.py`, `test_migration_0060_recurring_defeats.py` | 30 passed |
| `test_ooc_diagnostic_billing.py`, `test_ooc_anomaly_questions.py` | 24 passed |
| `test_creature_reward_family.py -k "unexecuted_hit_point_change or unapplied_defense or held or negative"` | 3 passed |

Not run here: `tests/api` (including `test_access_path.py`), because the
shared interpreter lacks `httpx2`. A combined run of the files above, with
the whole family test, was stopped at its time limit before it reported, so
that run has no result. Also not run: the full suite with coverage,
`pip-audit`, `detect-secrets`, CI and Codex review. The later commits on
this branch (`8d4f0195` to `eee8664b`, by other workers) are not covered by
these runs.
