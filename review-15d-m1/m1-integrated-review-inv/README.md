# M1 integrated review: inventory refresh (CRD Issue 15d, #231)

Branch `crd-15d/m1-integrated-review`. **Accepted base:** `cb0f884b` (the
#264 merge, which holds the m1-reaction-coverage-inv batch). Every
comparison and every input the tool reads is that commit's; never the PR
head or the index.

This is evidence tooling, not acceptance. It makes no git writes, closes no
row, moves no disposition, and records, publishes or activates nothing.

* `refresh.py`: loads `../m1-reaction-coverage-inv/refresh.py` by path and
  runs its chain with this batch's data, unchanged:
  * the version move `record`: adapter `-31 → -32`, manifest `-23 → -24`,
    one exclusion line (the Figurine's unridden Giant Fly is placed), no
    digest and no generated field moves (checked 26 Dec);
  * AC1, `RETIRED`, `RESTATE`/`APPENDS`/`ADDED`/`LINK`, the commit-pinned
    detection, every linked ID collecting, the stale control, the modes.

  One step is added after the chain's: m1-profiles' own `plan`/`apply`
  (integration-owned) rewrites the 336 profile rows from the same
  collection, run once. This data never edits a profile row. `kept`
  refuses if the plan would drop a BASE witness or a later batch's
  "Since the …:" clause. Two BASE rows carry such clauses, the Invisible
  Stalker and the Sphinx of Wonder; m1-profiles now keeps both verbatim with
  their witnesses, and `test_refresh.py` checks `kept` passes them
  on BASE. The pins are checked before any collection.
* `intinv.py`: reviewed data only. Earlier sentences come by import
  (`covinv.py`, `styles_refresh.py`), checked held once.
* `test_refresh.py`: self-test of the pins' refusals, the bound link (every
  pinned file matches its blob at the reviewed commit), the version move,
  the data against `BASE`'s inventory, the drafts gate, the added profile
  step and the wiring.

```
venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/refresh.py --dry        # + inv.check and the stale control, all IDs assumed passed; writes nothing
venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/refresh.py --candidate  # LOCAL UNVERIFIED candidate write; no evidence
venv/Scripts/python.exe review-15d-m1/m1-integrated-review-inv/refresh.py              # local verification: every linked ID run, then write
```

## Review pins are one commit reference

**Reviewed commit:** <https://github.com/AfterworldsAI/afterworlds/commit/b0248609b2ef28e5d51238e549fbab70d9691dca>

The line above is the authority, read as in m1-reaction-coverage-inv. It
is the bold marker followed by the one canonical commit permalink in this
file, in angle brackets. Every mode checks the pins against that commit
before any collection; a missing, duplicated or malformed link fails closed.

## State (26 Dec 2026)

Bound to the Codex-reviewed software commit above. The accepted base stays
`cb0f884b`. `DRAFTS` is empty.

* **Validation and write.** One `--dry` ran, then the one authorized
  `--candidate`, from a single collection.
  * `--dry`: 3636 distinct linked IDs, 5421 collected, 0 pending. The stale
    control fails as it must: BASE's proofs give 176 errors against the new
    versions.
  * `--candidate`: wrote `inventory.json` as a **LOCAL UNVERIFIED
    candidate** and stamped `CANDIDATE-UNVERIFIED.txt` (untracked).
* **The candidate against BASE.**
  * 5803 rows: no row was added or dropped, and no disposition moved
    (88 `guarded_refusal`, 5715 open).
  * 587 rows' proofs and 364 rows' notes changed.
* **Proof tests.**
  * There are 155 new row-test associations. They cover 119 newly linked
    unique nodes, since a node may prove more than one row.
  * One retired node leaves its row: a Fly parametrization of
    `test_every_other_recorded_placement_still_refuses`, because the unridden
    Fly is now placed.
  * The distinct linked IDs therefore go from 3518 to 3636 (3518 + 119 − 1).
* **`test_srd_inventory.py`**, with the nested linked proof deselected:
  66 passed.

All of this is subject to CI. Credit waits on the full CI linked proof on
this head.
