# C27 Reaction choices: inventory refresh (CRD Issue 15d, #231)

> **UNVERIFIED CANDIDATE - LOCAL.** The inventory this tool wrote is a
> candidate. It was made with no linked test run and none assumed passed, so it
> credits no test.
>
> * `CANDIDATE-UNVERIFIED.txt` is a local, untracked marker. It stays until the
>   full CI linked proof and the accepted-base check both pass on the same
>   head.
> * Codex then reconciles every credited test independently against that CI
>   run.

PR #262, branch `crd-15d/m1-reaction-choices`.

* **Accepted base:** `08ffd5e7` (the #261 merge, which holds the m1-reactinv
  batch). Every comparison and every input the tool reads is that commit's.
  It is never the PR head and never the index.
* **The PR head `1cd65101`** carries this tool's first candidate (inventory
  `de301af8…`). The second refresh verified that file unchanged, then
  regenerated from `08ffd5e7`'s accepted bytes.

This is evidence tooling, not acceptance. It makes no git writes, closes no
row, moves no disposition, and records, publishes or activates nothing.

* `refresh.py`: the tool; its docstring gives the order and the rules.
  * It loads `../m1-reactinv/refresh.py` by path and reuses its `ac1`, `own`,
    `link_ac1`, `detect` and `beyond_absent`, pointed at this batch's data.
  * New here:
    * `record`: the C26 → C27 recording, on the m1-styles-inventory pattern;
    * `retire`: base-linked IDs that no longer collect;
    * `moved_unrebound`: the moved rows' stale check;
    * staged-new test detection.
* `choiceinv.py`: reviewed data only. The m1-reactinv sentences it replaces
  come from `../m1-reactinv/reactinv.py` by import, not by copy.
* `test_refresh.py`: a synthetic self-test of the new logic (15 tests).

```
venv/Scripts/python.exe review-15d-m1/m1-choice-inv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-choice-inv/refresh.py --dry        # + inv.check and the stale checks, all IDs assumed passed; writes nothing
venv/Scripts/python.exe review-15d-m1/m1-choice-inv/refresh.py --candidate  # LOCAL UNVERIFIED candidate write; no evidence
venv/Scripts/python.exe review-15d-m1/m1-choice-inv/refresh.py              # local verification: every linked ID run, then write; removes the stamp
```

Each mode refuses while anything is pending, except `--dry` and `--collect`,
which report. The tool writes only when the working inventory is either
`08ffd5e7`'s or exactly this refresh's.

## What it does, from `08ffd5e7`, in memory

1. **Recording.**
   * Header: exactly `HEADER_CHANGE`, observed from the regenerated
     membership:
     * adapter `-28 → -29`;
     * manifest `-20 → -21`;
     * oracle file and sha (`c26 → c27`, `919da727…`);
     * projection `e2a302e9 → 25e1654b`;
     * schema `38 → 39`.
   * Exclusions: one line, the Reactions exclusion (`EXCLUSION_CHANGE`).
   * Nine rows move digest, each pinned in `GENERATED_MOVED`: Parry ×7, the
     sphinx's Reactions and the Marilith's traits. Each one is restated and
     gains a witness.
   * Two unproved rows gain the six answering operations as certificate
     inputs: `play.actions/reaction_timing` and
     `glossary.ready/readied_reaction`.
   * Every proof is rebound, and C26's release label becomes C27's in every
     proved note.
2. **AC1.** m1-reactinv's step, carrying m1-evidence's and m1-reactinv's
   linked keys. Controls: base's set out, `AC1_CONTROLS` in.
   * Dropped: `precision[creature_attack_reaction-0/-1]` and `[reactive-6]`.
   * Added: `[creature_attack_reaction-8]`, `[reactive-7]` and the two
     `untyping_*` controls.
   * `AC1_EXPECT_MOVED`: `creature_attack_reaction`, `reactive` and
     `burst_of_ingenuity`.
   * The catalogue is pinned at `ea8033f8…`. That is the #262 head's
     catalogue with only the `reactive` and `burst_of_ingenuity` findings
     restated. Their text is copied into the Marilith traits and sphinx rows.
3. **Restated, by what ships.** Every row stays `open`; ADR-015b 15b-52 is a
   proposed amendment awaiting Owner acceptance.
   * **Parry ×7: executed** as the GameMaster's post-hit choice.
     * Take, decline and inapplicable are witnessed at the adapter for each
       holder.
     * The Knight adds a delivered Turn, the creature route, Graze, a Ready
       and a Retaliation Parry after a player pause.
     * The Marilith adds the Reactive renewal.
     * A replay across two GameMaster questions serves each step once.
     * A take stays spent across a durable replay that does not re-run its
       operation (#262).
       * Witness: a Heroic Inspiration Fighter's two Daggers at the Knight in
         one Turn.
       * The second hit, after the Inspiration pause, is not asked again and
         lands.
       * Witnessed for one Knight and two attacks.
     * Kept guards: no decision path; a move-interrupted Turn; a renewing
       turn start in the same delivery.
   * **Burst: executed** for the GameMaster's sphinx and the Sojourner's
     familiar, on a check or a creature save effect, including the
     resume-Turn ask.
     * Several savers: range is stated per roller (`reaction_coverage`). The
       one able holder is asked about each covered save in turn, its own
       included. A decline asks the next; the first take spends its Reaction
       and a use, and ends the questions. A saver out of range is never asked.
     * Refused before any die: a range named once for several savers
       (ambiguous) and a malformed coverage. A second able holder whose range
       is unstated is asked for that range before any die.
     * Questions are bounded by the rolls drawn, not the five-proposal limit
       (#262). Six covered savers are each asked, and the pass resolves
       after the sixth answer. A repeated question, or more questions than
       rolls, fails closed before the provider is called.
       * Witnessed in the direct adjudication.
       * The resume Turn's loop shares the guard, but no several-saver
         resume is witnessed.
     * Kept holds:
       * Initiative, contests and the fall save;
       * two responders on one roll, or two holders covering one save
         effect;
       * unrecorded counters;
       * a paused move.
     * Dependency blocker: no production route gives a Sojourner a familiar
       (M3 spell execution). That route is witnessed from stored state only.
   * **Marilith Reactive: executed** renewal and kept Ready, from the typed
     allowance only.
     * Under an overridden Reaction rule, both refuse by certification.
     * Kept guards: a no-turn record and untyped C26.
     * Still open:
       * 15b-52 awaits Owner acceptance;
       * the Sojourner's move runs under no operation certificate (#211).
   * **The 13 proved attack rows:** m1-reactinv's residual is restated. Parry
     is now answered; the other attack Reactions still refuse.
   * **Retaliation** (guarded row): gains the Retaliation-against-Parry Turn
     and a sentence.
4. **Retired** (`RETIRED`): the Reactive C26-hold IDs, the renamed
   unseen-reactor parameters and the renamed GM-contract IDs. Each is
   replaced on its row.
5. **Stale checks.**
   * `08ffd5e7`'s inventory on C27's membership fails the binding check.
   * Each moved row's `08ffd5e7` proof pins its old digest, and the refresh's
     proof pins the new one. This is checked directly, because
     `srd_inventory.check` binds only proven rows and these nine stay open.

## Second refresh for #262, 25 December 2026 (local; not evidence)

* **Input:**
  * The working inventory equalled the `1cd65101` first candidate
    (`de301af8…`).
  * `08ffd5e7`'s accepted bytes (`e69353cf…`) were restored as input, and
    the old stamp was removed.
* **New witnesses**, both new untracked files, read in full and pinned in
  `REVIEWED`:
  * The Knight row gains
    `test_reaction_spend_replay_turn::test_a_reaction_taken_before_a_durable_replay_stays_spent`.
  * The sphinx row gains the five `test_reaction_question_budget` nodes.
* **`--dry`, then `--candidate` once:**
  * pending 0;
  * 3,305 linked IDs, all collected (5,046 collected), no `RETIRED` ID still
    collecting;
  * no `inv.check` error; stale checks hold;
  * dispositions 88 `guarded_refusal`, 5,715 `open` (5,803 rows), no move.
* **Written:** inventory `27ba6ec6…` and the local stamp naming it.
  * A third `--dry` reproduced it byte for byte.
  * Collecting the Knight and sphinx witness files twice gave the same 246
    IDs.
  * No linked ID carries a uuid, address or timestamp part.
* **Against the first candidate (`1cd65101`), exactly three rows changed**,
  with no header or disposition move:
  * Knight Reactions: note and proof;
  * sphinx Reactions: note and proof;
  * Marilith traits: note only, the restated AC1 finding.
* **Against `08ffd5e7`:**
  * the seven header keys moved;
  * 579 proofs rebound;
  * 9 digests and 2 input sets moved;
  * 35 rows touched.
* **Focused checks:**
  * `tests/pipeline/rpg/test_srd_inventory.py`, except
    `test_the_checked_in_inventory_passes_the_development_check`: 66 passed.
    This is focused only.
  * Self-test: 15 passed. Black and Ruff are clean on this folder.

### Final pinned hashes (sha256)

| File | sha256 |
|---|---|
| `docs/architecture/issue-15d-srd-inventory/inventory.json` | `27ba6ec6289017d1a4dfba1defcea2b18fced760e8a65e4dece36f279b096090` |
| `tests/pipeline/rpg/ac1_contributors.json` | `ea8033f8aaeb9a6b5f0f96bbb5ac25bb5087688abbd1c5d3a4ca979a765c08ea` |
| `tests/pipeline/orchestrator/test_reaction_spend_replay_turn.py` | `5153fc412fbd2d1bb003e96f7783989b20ad59792397e8d2ed5e0699754d4005` |
| `tests/pipeline/rpg/test_reaction_question_budget.py` | `53bd260671d14dc55e192085bf744e090e881389653bd90538d211c4e4508516` |
| `tests/pipeline/rpg/test_burst_of_ingenuity.py` | `0e714da71841e511963ad344ae3de3455b9e563eb10512301ca172beb043a512` |
| `tests/pipeline/rpg/test_gamemaster_resume.py` | `e67bd5c47f77d7cbe4b64a1c396a4030d1effd390d3ed8369f7997c5d6221e1a` |
| `tests/pipeline/rpg/test_reaction_choices.py` | `5b8dd24993dd31874cef32a38668bea43211fc77904603a290b8ffd9bfd3a2f4` |

Every other linked changed file is pinned in `REVIEWED` and was unchanged.

## Pending, for Codex's reconciliation against CI

* **Every credited test is unverified** until CI is green on the head that
  carries this inventory. Not run locally:
  * the full linked proof (`DEV_CHECK`);
  * `scripts/srd_inventory.py check --baseline 08ffd5e7`;
  * the full suite.
* **Not yet in a commit:** the two new test files, the AC1 catalogue change
  and the source fixes these tests witness. The inventory credits nodes in
  untracked files, so it holds only on a head that includes them.
* **Credited from names and docstrings, not bodies.** Check these first.
  Their row sentences rest on names, docstrings and parameters, not on read
  assertions:
  * `test_reaction_response_facts` and `test_certification`;
  * `test_m1_hit_reactions` (the held Reactions only; the C27 Parry tests,
    780-1335, were read in full);
  * `test_reaction_choice_turns` (module and rig read);
  * `test_gamemaster_resume_turn`, `test_decide_reaction`, `test_m1_reactive`,
    `test_m1_reactive_turn`, `test_coordination` (the three renewal tests),
    `test_roll_evidence` and `test_ooc_outcomes`;
  * `test_gamemaster_resume` (the two-question replay read in full) and
    `test_reaction_choices` (the range test read in full).
* **Read in full or as whole diffs:**
  * in full: `test_parry_turns`, `test_retaliation_parry_turn`,
    `test_reaction_spend_replay_turn` and `test_reaction_question_budget`;
  * whole diffs: `test_burst_of_ingenuity`, `test_m1_gm_contract` and the
    files that only change a pin.
* **Limits stated on the rows:**
  * The durable-replay spend is witnessed for one Knight and two attacks in
    one Turn.
  * The question budget is witnessed in the direct adjudication. The resume
    Turn's loop is covered only by the shared guard's unit test and the
    existing resume suites.
  * No failure of the six-saver test before its fix was executed. For the
    replay test, this tool has no evidence either way.
* A test file or catalogue that changes again blocks every write until it is
  re-read and re-pinned.
* Not linked or audited: `test_coordination.py`'s other functions (that file
  was unlinked at base) and the frontend tests.
