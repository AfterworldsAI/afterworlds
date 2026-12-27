# M1 owner play and legality: inventory refresh (CRD Issue 15d, #231)

Branch `crd-15d/m1-owner-play-and-legality`. **Accepted base:** `08caa06a`
(the #265 merge, which holds the m1-integrated-review-inv batch). Every
comparison and every input the tool reads is that commit's; never the PR
head or the index.

This is evidence tooling, not acceptance. It makes no git writes, closes no
row, moves no disposition, and records, publishes or activates nothing.

* `refresh.py`: loads `../m1-integrated-review-inv/refresh.py` by path and
  runs its chain, and its added m1-profiles step, with this batch's data,
  unchanged. This data edits no profile row.
* `legalinv.py`: reviewed data only. Earlier sentences come by import from
  `intinv.py`, each checked held once.
* `test_refresh.py`: self-test of the placeholder, the pin refusals, the
  drafts gate, the data against `BASE`'s inventory and the wiring. No
  collection and no write.

```
venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider review-15d-m1/m1-owner-play-legality-inv/test_refresh.py
venv/Scripts/python.exe review-15d-m1/m1-owner-play-legality-inv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-owner-play-legality-inv/refresh.py --dry        # + inv.check and the stale control; writes nothing
venv/Scripts/python.exe review-15d-m1/m1-owner-play-legality-inv/refresh.py --candidate  # LOCAL UNVERIFIED candidate write; no evidence
```

## Review pins are one commit reference

**Reviewed commit:** <https://github.com/AfterworldsAI/afterworlds/commit/7993af6b6dc2d1523d3bf5964088b5e4d2efffce>

The line above is the authority, read as in m1-reaction-coverage-inv: the
bold marker followed by the one canonical commit permalink in this file, in
angle brackets. Every file this data reviews, and the AC1 catalogue, is
pinned to its blob there; a later change refuses at the pins.

## State (26 December 2026)

At the reviewed commit, on the accepted base (focused diagnostics,
`--no-cov`; not CI):

* `--dry`: pending 0. Of 5,529 collected tests, 3,742 are linked; 365 rows
  are touched. The stale control holds: BASE's proofs fail on the new
  binding (88 errors, `adapter_version`). No row has a generated move.
  Dispositions are unchanged: 5,715 open and 88 guarded_refusal, 5,803 rows.
* One `--candidate` write of `inventory.json`. Every proof is bound to
  `15b-d20-33`, with the manifest at `-24` and dispositions unchanged.
  `CANDIDATE-UNVERIFIED.txt` marks it: no linked test was run, pending
  the full CI linked proof.
* `tests/pipeline/rpg/test_srd_inventory.py`, without the CI-only
  `test_the_checked_in_inventory_passes_the_development_check`: 66 passed,
  1 deselected. The self-test: 13 passed.

**This batch's data (bound at the reviewed commit; no `DRAFTS`).**

* Two open rows gain a proof and a note (`LINK`):
  * `feats.feat_descriptions/prerequisite`: a feat's minimum must be met when
    the feat is taken (`feats.md`:13). Grappler is witnessed at setup, on the
    sheet and on delivered checks.
  * `feats.feat_descriptions/repeatable`: a feat is taken once unless it has a
    Repeatable subsection (`feats.md`:17). A duplicate Origin feat blocks
    the level until the offered removal
    (`test_m1_duplicate_origin_feat_advance.py`).
* `character_creation.level_advancement/ability_modifiers` appends the
  open-maximum guard (`character-creation.md`:810). It is witnessed at the
  seam, on the sheet and on delivered Turns
  (`test_m1_open_maximum_turn.py`); the Bloodied, missing-Hit-Points and
  Long Rest refusals are seam only. The same row gains the typed caps an
  open increase is read below (`feats.md`:65, :117): the shared projection,
  the rise, and a delivered Constitution check at 20. A Resistant target's
  bound is judged whole, conservatively. One repair may remove an over-taken
  feat selection and pick a kept one's increase
  (`test_m1_feat_combined_repair.py`). `create_your_character/adjust_scores`
  restates its "a stored maximum reads low" clause to point there.
* `glossary.falling/fall_damage` appends the fall beside damage to the mover,
  now refused before that damage's dice
  (`test_m1_fall_beside_damage_turn.py`).
* `glossary.ready/readied_reaction` and
  `character_origins.orc/relentless_endurance` gain their delivered-Turn
  witnesses (`test_m1_delivered_gap_turns.py`). The door row's "no delivered
  Turn" clause is restated.
* The contradicted charge's tests are AC6 disclosure (`UNLINKED_NODES`).

**The version move** (integration-owned `capability.py`, at the reviewed commit):
adapter `15b-d20-32 → 15b-d20-33`. The manifest, the exclusions and every
digest stay. `HEADER_CHANGE` names exactly that move, and the self-test
fails if the code moves again. m1-profiles' tag reads the code's adapter, so
its plan restates the 336 profile notes' tag only. On `BASE` the self-test
shows every other word and every witness kept.

**AC1.** The catalogue change is reviewed: only the Night Spirit row gains
the open-maximum control.

Every linked test body was read at the reviewed commit.
