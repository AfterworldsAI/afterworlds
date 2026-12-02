# Paste into Claude Code CLI: build a review copy of the creature Speed update

**What this is for.** Our Rules Package (the rules data ingested from SRD 5.2.1) doesn't yet record how fast each creature moves, so the GameMaster can't move monsters on the map. I've drafted an update that adds every speed printed for every creature: 606 in all, none held back. These steps have Claude Code build a review copy of that update on your computer, so you can look it over before deciding whether to accept it. They accept, publish and merge nothing.

**What changed since the last version of these steps.** You asked for the 29 special speeds to go in rather than be held. Recording them needs a small change to the Rules Package's data format, so the review copy now includes that change and a check that nothing already accepted moves.

**Why it runs on your computer.** It reuses working files from the last Rules Package update (October). Those files are on your machine and aren't in the repo.

**Terms you'll see below** (labels from the repo's own records):
- **C9:** the Rules Package version in use now: the update you accepted on 14 Oct 2026 that added creature skills.
- **C10:** this proposed next update, adding creature speeds.
- **Schema 22 / schema 23:** version numbers of the Rules Package's data format. 22 is in use now; this update needs 23, which adds five optional fields to a creature's speed record (hover, form, summon variant, minimum spell level, GameMaster's choice).
- **Lift:** the recorded step that moves accepted data from one format version to the next, with a proof that nothing accepted changes.
- **SIMULATED:** built as a trial review copy, not as a real acceptance.

Paste everything below the line into the Claude Code CLI terminal in your local Afterworlds checkout (the one that holds `../c9-native-work/`).

---

Build a native SIMULATED review preview of raw candidate C10 (creature Speeds, schema 23) for #211 M2b3c. This is a simulation for Owner review only. Do not accept, record, publish or activate anything; do not touch `SUPERSEDED_ORACLE_SHA256`, `CERTIFIED_RELEASE`, `MANIFEST.in` or `pyproject.toml`; do not push to `main` or open a PR. Read CLAUDE.md first. Rules authority is the repo's ingested SRD 5.2.1 Rules Package only.

**0. Get the candidate.** `git fetch origin` and check out `claude/mapper-m1-2h1170` (after PR #221 merges, the candidate is committed there under `.claude/review-notes/issue-211-creature-speed/candidate-c10/`). If that folder or its `creature-speed-schema-23.patch` isn't there, stop and say so. Create a local branch `review/c10-creature-speed-preview` from it.

**1. Apply the schema-23 patch.** `git apply --check` then `git apply` `candidate-c10/creature-speed-schema-23.patch`. It touches `src/afterworlds/ingestion/mechanical/{representation,validation,projection,schema_lift}.py`, `src/afterworlds/pipeline/rpg/creature_moves.py` and their tests, including a new `tests/ingestion/mechanical/test_creature_speed_facts.py`. Confirm `representation_schema_hash()` is `22c9ba0a9a01ecf8c329158eb1d0a1a31d83935e010a7fe1977e396fb5635461` and `REPRESENTATION_SCHEMA_VERSION` is `5d-representation-schema-23`. Run mypy on the touched source, then `pytest -q --no-cov` on every test file the patch touches plus `tests/ingestion/mechanical/test_schema_version_legality.py` and `tests/pipeline/rpg/test_creature_moves.py` (1,577 tests pass in the cloud check). Expected by design: tests that check the committed published release against the running format version (for example `test_accepted_release_publication`) fail with `SCHEMA_MISMATCH` because the release is still schema 22 while this branch runs 23, exactly as on the C9 preview; they pass only once the successor is recorded at schema 23. Report those but don't stop for them. If the patch doesn't apply or anything else fails, stop and report; don't edit the patch to make it fit.

**2. Re-derive and validate (must be byte-identical).**
```
python .claude/review-notes/issue-211-creature-speed/candidate-c10/derive_c10.py
python .claude/review-notes/issue-211-creature-speed/candidate-c10/validate_c10.py
```
Expect SHA-256: `c10.json` `91cb481afddeb137b145a857d275882d0b61ed174c8370d7cdfad5187f99dac1`, `correspondence.json` `5a238253a09e32849a2398bc1e23bce126e2caebbcdedf83cbcb88092d98210c`, `inventory.json` `f51cf5bb0cb4506dd644e73e214efbea8b0fc3701de84880042dcb8b050383d0`, and "22/22 checks pass". Any mismatch: stop and report.

**3. Private inputs.** Make `../c10-native-work/inputs/` and copy in, digest-checked before and after copying:
- the four rendered accepted C9 proposals (spell-descriptions `2f296a37…`, magic-items `b5412d4b…`, monsters `6445a5b1…`, animals `3c6fa542…`; rendered SHA-256 in `.claude/review-notes/issue-15b-c9-native/README.md`), from the preserved C9 preview/recording work;
- the isolated release store holding the recorded C9 successor (`rel/afterworlds.db` and `leaves.json`). Copy it only into temporary directories; never open it in place;
- `scripts/common.py` and `excise.py` from `issue-15b-c9-native/scripts/`, unchanged.
If any input can't be found or doesn't match its pin, stop and report what's missing.

**4. Builder.** Create `.claude/review-notes/issue-211-creature-speed/native/build_c10_preview.py` by cloning `issue-15b-c9-native/build_c9_preview.py`, changed only as C10 needs:
- **Schema 23 with the registered lift `5d-lift-schema-22-to-23`.** Keep C9's lift step and its proofs, moved one version on: schema 22 (`b073cd4f…`) is the frozen lift source, and `verify_lift` must prove every accepted payload, fact key and provenance coordinate byte-identical across the lift.
- Append each `c10.json` row's facts to its component in the four accepted C9 proposals: 336 components, 606 facts. That is each row's `facts` plus, for the imp, quasit, succubus and vampire, its `shape_shift.facts`. Type every one exactly as `c10.json` states it; nothing is held.
- Add one contextual provenance claim per fact, with its `ExpectedRule`: Speed-line facts on the Speed line's bound span, Shape-Shift facts on the Shape-Shift trait line's bound span (`shape_shift.source`). If a trait line isn't inside a span bound to that component, stop and report; don't widen a binding.
- Excise and re-accept in C9's anchor order under SIMULATED evidence.
- Keep `--inputs`, `--twice`, `--verify-existing` and `--finish-report`.
- Adapt `preserved()`. Each touched component gains only its `creature_speed` facts. 606 claims are added and none removed. Nothing else changes: spans, bindings, policy, references, handling and untouched rows.
- Negative controls, each refused:
  - a changed Speed figure;
  - hover on a walking Speed;
  - a speed with two conditions (a variant and a spell level);
  - the same mode twice in one form;
  - a GameMaster's choice of only one speed;
  - a speed fact on a non-creature component;
  - a schema-22 declaration carrying a hover field.
- Sequencing proofs:
  - main still selects C9 at schema 22;
  - the 14 operations still certify on C9;
  - the preview projection is not `CERTIFIED_RELEASE`.

**5. Run** (src first on `PYTHONPATH`), in this order: `--inputs ../c10-native-work/inputs --twice`, then `--verify-existing`, then `--finish-report`. It must end `PACKET PROOFS PASSED`. If it fails, fix the builder; never weaken a proof or the patch.

**6. Packet.** Write `.claude/review-notes/issue-211-creature-speed/native/README.md`, modeled on the C9 native README. Open it with a short plain-words summary for the Owner, with no unexplained labels. Include:
- every identity: schema 23 hash, lift id, preview oracle file, oracle identity, projection and payload hash, the four new proposal identities and rendered SHA-256, and the packet report digest;
- the evidence table, the count of speeds by mode and by schema-23 field (hover 18, form 21, variant 1, minimum spell level 1, GameMaster's choice 2), and the succubus Humanoid-form reading from the candidate README;
- the Owner's 1 Dec 2026 decisions: all 29 special speeds typed, none held; hover records only what the stat block prints, and whether a hovering creature falls when Paralyzed, Unconscious or killed is the GameMaster's call.

Keep `preview/` git-ignored, as for C9.

**7.** Run black, ruff, mypy and detect-secrets on the new and patched files, then commit on `review/c10-creature-speed-preview` with `docs(rules): native SIMULATED preview of C10 creature Speeds, schema 23 (#211 M2b3c)`. Push that branch only (`git push -u origin review/c10-creature-speed-preview`) so the review can read it. Report the identities and the proof result in plain words.
