# M1 creature Reactions: integrated inventory refresh (CRD Issue 15d, #231)

Branch `crd-15d/m1-creature-reactions`, composed from git base `51525934`
(the #260 merge, which already holds the m1-evidence batch). This is evidence
tooling, not acceptance. It makes no git writes, closes no row, moves no
disposition, and records, publishes or activates nothing. **The inventory
was not written, and neither the no-flag proof nor `--candidate` was run**;
the reviewer and CI run them.

* `refresh.py`: the tool; its docstring gives the exact order and rules.
  It loads `../m1-evidence/refresh.py` by path and reuses its `rebind`,
  `_ac1_sentence`, `collect`, `_wanted_files` and `detect`, with its data
  module pointed at this batch's.
* `reactinv.py`: reviewed data only. The sentences it replaces come from
  `../m1-evidence/evidence.py` by import, not by copy.
* `test_refresh.py`: synthetic self-test of the new logic (8 tests): the
  carried multi-row AC1 relink, its exactly-once refusal, the
  expected-move pending item, an undisposed key, a new key's append,
  `INPUTS_GAINED`, the unmoved header, and `--candidate`'s error filter.

```
venv/Scripts/python.exe review-15d-m1/m1-reactinv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-reactinv/refresh.py --dry        # + inv.check and stale control, all IDs assumed passed; structural only
venv/Scripts/python.exe review-15d-m1/m1-reactinv/refresh.py --candidate  # UNVERIFIED candidate write, no evidence (below)
venv/Scripts/python.exe review-15d-m1/m1-reactinv/refresh.py              # local verification: every linked ID run, then write
```

## `--candidate`: an UNVERIFIED proposed inventory (CI optimization)

**A candidate is unverified until the full CI linked proof and the
accepted-base check pass on the same head.** It is not evidence and not a
gate. Not run by me.

* Same build, real collection, membership and detection as every mode. It
  refuses unless pending is 0.
* It supplies **no evidence**: nothing is run, and nothing is assumed passed.
  `srd_inventory.check` therefore reports every linked proof of a claimed
  (`guarded_refusal`) row as `absent`. `beyond_absent` sets aside exactly
  one `"<row>: proof <test> is absent"` per test that row links, and nothing
  else. A failed outcome, an unlinked test, a header or binding error, or an
  invalidated digest still refuses. The stale control must still fail
  `51525934` for a reason other than absent evidence.
* It writes the inventory and `CANDIDATE-UNVERIFIED.txt` here (the
  inventory's sha256, its base, and the unverified statement). The inventory
  JSON is generated and cannot carry a marker itself.
* **Why it credits no pass:** the inventory file stores no outcome; it holds
  only the proofs' test IDs, bindings and digests. CI computes evidence on
  the head it checks (`ci.yml`):
  * `DEV_CHECK` (`test_the_checked_in_inventory_passes_the_development_check`)
    takes `proof_tests`, which covers every linked ID, open rows included.
    It asserts each has a recorded pass in this run's shard outcomes
    (`shard_evidence` refuses a mismatched commit, run or collection), then
    that `inv.check` has no errors or invalidations. That is the same
    all-passed bar as the no-flag run.
  * `scripts/srd_inventory.py check --baseline <PR base>` adds the
    accepted-base transition checks.

  Dispositions are untouched (the build refuses any move).
* **Unexercised:** only `beyond_absent` is tested. The `--candidate` branch
  of `main` has never run, and nor has the start check's new acceptance of
  the tool's own output. The unverified marker is the sidecar and the
  console line only; the inventory JSON carries nothing.
* No-flag mode still works afterwards. It accepts a working inventory equal
  to `51525934`'s or to this refresh's own output, runs every linked ID, and
  on success rewrites the same text and deletes the stamp. `--dry` stays
  structural.

The no-flag run (3,031 linked IDs) must stay attached: run it from
the PowerShell tool, not backgrounded and not through the rtk-rewritten Bash
tool. The working inventory must equal `51525934`'s (or a written
candidate). The run refuses while
anything is pending. It then runs every linked ID once, runs
`srd_inventory.check` against `51525934`, requires the base inventory to fail
against the new header (the stale control), and writes only if the file did
not change during the run.

## What it does, from `51525934`, in memory

1. **Rebind.** The generated header may differ only by `HEADER_CHANGE`, which
   is `15b-d20-27 → -28` and `15b-manifest-19 → -20`, as observed from the
   generated membership. The only generated row move allowed is
   `INPUTS_GAINED`: the unproved `glossary.reaction/reaction` gains nine
   check, save and Initiative operation labels. Every proof is rebound. While
   the header has not moved, the tool reports that as pending and rebinds
   nothing.
2. **AC1, carried.** These keys are already linked at base:
   * the styles chain (one row each);
   * m1-evidence's `AC1_LINK` (several rows each).

   Where a key's catalogue row moved, its base sentence is replaced exactly
   once on every row that carries it, and its IDs are swapped. That covers
   the 13 attack-Reaction rows (`creature_attack_reaction`), the two oozes
   (`split`), the sphinx (`burst_of_ingenuity`, which gains its outcome node
   now that it has cases) and the three Protective Magic rows.
   `AC1_CONTROLS` adds the new comparison controls to their keys' rows:
   * `test_every_member_of_a_reaction_row_is_probed[*]` (six rows);
   * the unprobed-member control;
   * the own-hit, Protection, Reactive, Split, Burst and Reactive Heads
     bypasses;
   * the nine new `test_a_precision_refusal_rolls_no_die` parameters
     (`creature_attack_reaction` 0, 1, 9–12; `reactive` 6; `split` 0, 8).
3. **Restated.** Each old sentence must occur exactly once.
   * The **16 Reaction rows** m1-evidence linked as "Open omission" now say
     what holds:
     * Parry on 7 holders, Riposte, Whirlwind of Sand, Redirect Attack,
       Reflexive Antennae and Deflect Missile refuse before any die, naming
       the Reaction, and stay silent where the trigger or the holder's state
       rules them out;
     * Protection refuses a hit on a named wearer, unstated asks, and `[]`
       is checked;
     * Split refuses on a bounded or typed trigger;
     * Burst of Ingenuity refuses or asks across every roller.

     Each keeps the residual that the Reaction is never executed (an
     over-hold, never a wrong roll). The Marilith's Parry reads Reactive.
   * **m1-evidence's creature-Reaction residual** is replaced on its 13
     proved attack rows (the Weapon Mastery ×5, Archery, Great Weapon
     Fighting, Two-Weapon Fighting, the Paladin and Ranger styles, the
     Champion's style, Rage Damage and Sneak Attack). It said "neither offered
     nor refused … always takes the Reaction-not-used branch", which is now
     false.
   * **Orc** `relentless_endurance`: "Temporary Hit Points are not counted"
     is now false. Temporary Hit Points absorb the earlier summed bounds
     (the Brown Bear Bite and Claw cases).
4. **Appended (profile precision).**
   * The Sphinx of Wonder **profile** row: in the service, its own
     Initiative at start, on joining or as a newcomer refuses while a use is
     left, and rolls when both are spent. The adapter-level claim stands.
   * `relentless_rage`: a sphinx within 30 ft refuses the fall's save before
     the question. A Reaction regained before the answer refuses the answer
     before the save's die. Under an overridden Reaction rule
     (`test_m1_burst_overrides`), a fall that only a spent sphinx's Reaction
     lets roll refuses by certification.
   * The sphinx's Reactions row also states the house-ruled sphinx: its
     certification refuses only where it bears.
5. **Newly linked** (open rows with no proof or note):
   * the Marilith `/traits` row (Reactive): `taken_in_turn`, the Opportunity
     Attack guard, the sequence dump and the conflict test, and the
     creature-move provoker fix;
   * the Hydra `/traits` row (Reactive Heads, now guarded by m1-reactive),
     with its provoker cases;
   * on both, the hidden-reactor Turn: the player's summary names neither
     the token, the creature, its trait nor a Reaction;
   * `character_creation.multiclassing/multiclassing` (m1-more's level-order
     ask, AC2).

   Then `AC1_LINK` appends `reactive` to the Marilith row and
   `reactive_heads` to the Hydra row.
6. **Unlinked, with a reason:** `test_m1_reactcert_certification.py` is the
   cert peer's gate evidence.

## Last results (23 Dec 2026, after the last edit; diagnostics, not evidence)

* Self-test: 8 passed. Black and Ruff are clean.
* `--dry` results:
  * header `15b-d20-28 / 15b-manifest-20`. That is m1-reactcert's settled
    README, and its nine governing dependencies equal `INPUTS_GAINED`;
  * 38 rows touched;
  * 3,031 linked IDs, all collected (4,679 collected);
  * **pending 0**;
  * `inv.check` ok, nothing invalidated;
  * dispositions 88 `guarded_refusal` and 5,715 `open`, unchanged;
  * **stale control True.** It checks base with `INPUTS_GAINED` applied, so
    only the header binding fails it.
* **Pinned in `REVIEWED`, each read in full** (the AC1 comparison by its
  diff):
  * the hit-reaction, split, published-split, reactive, reactive-turn,
    provoker, Burst, Burst-turn, Burst-overrides, GM-contract,
    GM-contract-turn, level-order and AC1-comparison files;
  * the earlier six (sequence, fall turn, the three cert pins, profile
    Initiative).
  * `AC1_CATALOGUE_SHA` is `0143906e…98c1`; its diff was read against the
    notes.
* **Sentences corrected on reading the bodies:**
  * Burst: "its own check" became its own save or Initiative (no own-check
    test exists). Added: a regained Reaction, or a waking down sphinx, is
    read as able.
  * Split: Graze is Slashing, not a summed bound. The Bite is judged on its
    own bound. The delivered Handaxe/Club Turn is stated. Corrosive Form's
    mask is marked as the test's note, not witnessed.
  * `relentless_rage`: the regained-before-answer and no-encounter cases.
* The two late peer files (`test_m1_reactive_turn`, `test_m1_burst_overrides`)
  are included at the content I read. No peer confirmed them settled. If
  either changes again, detection blocks every write until its row is
  reviewed and re-pinned.
* "By certification" on the sphinx rows rests on
  `test_m1_reactcert_certification.py`'s `_incompatible` (it asserts
  `INCOMPATIBLE_CERTIFICATION`), `_house_ruled` and `_changed_reaction`,
  which I read. That file is in `UNLINKED_FILES`, not `REVIEWED`, so a
  change to those helpers would not trip detection.

## Residuals and required changes elsewhere (not edited here)

* **Dispositions.** The peers' "guarded refusal (row open)" is said in the
  notes only. Every touched row stays `open`, and `relentless_rage` stays
  `guarded_refusal`. Whether any Reaction row should move to
  `guarded_refusal` is integration's or the Owner's call.
* **Burst of Ingenuity is a story-wide contributor** to every check, save,
  contest and Initiative. It is stated on the sphinx's rows and on the
  directly witnessed `relentless_rage` row. The other proved check, save and
  Initiative rows, including the 336 profile rows, are not qualified. Their
  claims now refuse, rather than roll wrong, while an able sphinx is in the
  story.
* **Reaction residual scope** is the same search as m1-evidence's: the
  proved rows found by their weapon-attack witnesses.
* **AC2:** the level-order link to `character_creation.multiclassing/multiclassing`
  is a chosen home: the row was open, with no proof or note.
  `character_creation.create_your_character/write_level` already carries the
  `level_history` claim; integration may prefer it. The HTTP `level_order`
  validation in `tests/api/test_rpg_sheet_routes.py` is not linked; that
  file was not linked at base, so it is not audited.
* **The attack-claim residual** is now a positive claim on 13 proved rows.
  Each also gains the delivered Parry Turn (a mastery Fighter's Club at the
  Knight) as its witness.
* **Surfaced open items, in the notes:**
  * Marilith regain needs an ADR-015b 15b-42 reconciliation.
  * Hydra head count is not recorded.
  * Burst has no re-ask, and its list is not checked against the map.
  * Protection's 5 ft is approximated by 60 ft.
  * "While holding a weapon", Redirect Attack's ally and the Rust Monster's
    metal are never ruled out.
* **Required elsewhere (integration; m1-reactdoc owns the architecture
  status, already begun at `issue-15d-srd-playability.md`:3556):**
  * The M1 list (`issue-15d-srd-playability.md`, item 3) should change
    these entries from silent to guarded: the Reactions, Split and Burst,
    with Shield and Counterspell still open. Reactive and Reactive Heads
    should be added. "Relentless Endurance ignores Temporary Hit Points"
    should be dropped.
  * Item 4's "multiclass sheet view raises" is fixed.
  * Item 2's inventory step now points here.
  * Prompt v50 should be recorded.
  * m1-burst item 3's Initiative documents need updating.

## Not done

* The no-flag linked proof, `--candidate`, the inventory write,
  `test_srd_inventory.py`, the full suite, pip-audit, detect-secrets and CI
  were not run.
* No git writes were made and no subagents were used. Graphify was not
  refreshed (no global rebuild).
* `collected.txt` was not created (the redirect was denied); no scratch
  files remain besides `__pycache__`.
