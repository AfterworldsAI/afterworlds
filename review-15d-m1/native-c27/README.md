# CRD Issue 15d (#231): C27 native SIMULATED preview (review packet)

**Status (24 Dec 2026 Pacific): native build run and passed; preview approved by Codex; recorded from in `../recording-c27/`.**
- The user ran `--dry`, then the full build, then `delta_check.py` in this checkout; all passed. Report `reports/c27-preview.json` SHA-256 `915e265401e1846a3f8005ca0adcd095cd11c35ffa72c43c9da2e276428dc4ae`; preview `e68703b4…07f1`; oracle identity `aff0d9f9…ab7f`; projection `25e1654b-2db5-5d8a-b340-f0a060407f29`; delta report "all checks passed".
- Codex approved this preview and its source readings on 2026-12-24 Pacific under the Owner's standing delegation (not personal Owner approval). Receipt: `../recording-c27/codex-approval-2026-12-24.md`.
- This packet is unchanged by the recording and stays review material: its preview and acceptance evidence are labelled SIMULATION ONLY, as C26's were. The recording, selection and schema-39 landing are documented in `../recording-c27/README.md`. Nothing is published or activated.

C27 types, exactly as `monsters-A-Z.md` prints them:
- the seven pure **Parry** Reactions (Bandit Captain, Erinyes, Gladiator, Knight, Marilith, Noble, Veteran Warrior);
- the Sphinx of Wonder's **Burst of Ingenuity**;
- the Marilith's **Reactive** trait.

Burst's 2/Day stays its accepted `creature_entry_usage` (C20/C21) and is not restated. No other Reaction is typed. The API peers build on is `../../.claude-pr/m1-styles-scratch/native27.md`.

## Facts (9, on 9 components, all in `monsters`)

| Component | Fact | Line |
| --- | --- | --- |
| `monsters.bandits.bandit_captain/reactions` | `creature_hit_armor_class_reaction {Parry, reaction, melee, holding weapon, +2}` | 1091 |
| `monsters.erinyes.erinyes/reactions` | `… +4` | 5882 |
| `monsters.gladiator.gladiator/reactions` | `… +3` | 7171 |
| `monsters.knight.knight/reactions` | `… +2` | 10280 |
| `monsters.marilith.marilith/reactions` | `… +5` | 11165 |
| `monsters.noble.noble/reactions` | `… +2` | 12409 |
| `monsters.warriors.veteran_warrior/reactions` | `… +2` | 17976 |
| `monsters.sphinxes.sphinx_of_wonder/reactions` | `creature_roll_bonus_reaction {Burst of Ingenuity, reaction, [ability_check, saving_throw], also_others_within_ft 30, +2}` | 15976 |
| `monsters.marilith.marilith/traits` | `creature_reaction_allowance {Reactive, trait, reactions_per_turn 1}` | 11143 |

**Handling:** the 7 Parry components move from `prose_bound` to `mixed`. The Sphinx's reactions (its usage) and the Marilith's traits (Magic Resistance) were already `mixed`.

**Expected provenance:** 9 `CONTEXTUAL` claims, one span per fact (`SPANS` in the builder; confirmed by its span search in the `--dry` run), and 9 expected rules.

**Not typed:** the general Reaction rule (`rules-glossary.md`:1197), Reaction timing (`playing-the-game.md`:697), Hydra Reactive Heads (:9765) and every other creature Reaction. See `candidate/c27.json` `not_in_this_candidate` and its 10 `readings_to_check`.

## Schema 39 (sandbox only)

- Version `5d-representation-schema-39`, hash `439ea11180c3d63339a87cb67236e763e1d623749315a20883a1aa5854e70171`; lift `5d-lift-schema-38-to-39`.
- Three families, no new vocabulary member, value object or field on an accepted family. They reuse `EntrySection`, `RangeClass` and `RollContext`.
- `schema39.patch` is the four-file diff against `08ffd5e7` (#261's merge):
  - `representation.py`: the families, minimums (bonus >= 1, feet >= 1, reactions >= 1), section rules (Parry and Burst under Reactions; Reactive under Traits), Burst's rolls once each and in order, and the schema-39 introductions;
  - `projection.py`: `SCHEMA_39_VERSION` and its sets;
  - `schema_lift.py`: `SCHEMA_39_HASH` and the 38→39 lift;
  - `validation.py`: creature-only placement, at most once per component, and Burst beside its own entry's `creature_entry_usage`.

## Checks already run (no private inputs)

| Check | Result |
| --- | --- |
| `candidate/validate_c27.py` (stdlib, own regexes) | 24 checks pass; 42 seeded mutations each refused (`validation.json`) |
| `tests/test_schema39.py` against the sandbox | 20 passed |
| Sandbox: recorded C26 lifts 38→39 (`verify_lift`), legal under 38 and 39 | pass |
| `make_patch.py --check` (export + patch == sandbox, 478 files) | pass |
| Black, Ruff, mypy strict on the 4 sandbox files | clean |
| Builder import-time pins, sandbox proof, sweep, case rows and the 16 component-local malformed variants | pass |
| `delta_check.printed()` re-parse equals the candidate's facts | pass |

Also run, by the user, on 24 Dec: the builder's span search (`--dry`), the full native chain (oracle, gate, reconstruction, selection, certification), the corpus-wide malformed variants, and `delta_check.py`. All passed; see `reports/`.

## Commands (as run)

From the checkout root, with the repository venv. `PRIVATE_DIR` is the directory holding the private release store:

```
venv\Scripts\python.exe review-15d-m1/native-c27/candidate/derive_c27.py
venv\Scripts\python.exe review-15d-m1/native-c27/candidate/validate_c27.py
venv\Scripts\python.exe -I -m pytest -c review-15d-m1/native-c27/tests/pytest.ini review-15d-m1/native-c27/tests/test_schema39.py
venv\Scripts\python.exe review-15d-m1/native-c27/build_c27_preview.py --inputs PRIVATE_DIR --sandbox review-15d-m1/native-c27/sandbox-src --monsters review-15d-m1/native-c26/preview/monsters-C26-PROPOSAL.json --dry
venv\Scripts\python.exe review-15d-m1/native-c27/build_c27_preview.py --inputs PRIVATE_DIR --sandbox review-15d-m1/native-c27/sandbox-src --monsters review-15d-m1/native-c26/preview/monsters-C26-PROPOSAL.json
venv\Scripts\python.exe review-15d-m1/native-c27/delta_check.py
```

- `--inputs PRIVATE_DIR` is the directory holding `rel/afterworlds.db` and `rel/leaves.json`; its location is private and is not recorded here. The builder pins both: store `9b427fff…c6f9` and leaves `700b502b…42f7`, the same as C26's.
- Run `--dry` first: it stops after the pins, the sandbox proof, the sweep, the round trip, the span search and the anchors (minutes). If the span search disagrees with `SPANS`, stop and send the output back; do not edit the pins by hand.
- The full run took 5,161 s for C26. Keep it attached; outputs are write-once.
- To rebuild the sandbox instead of using the existing one: `export_sandbox.py SANDBOX_SRC`, then `apply_patch.py SANDBOX_SRC`.

## Known consequence if schema 39 enters the shared tree before recording

Under a schema-39 build, recorded C26 (schema 38) no longer publishes: the gate reports `schema_mismatch` and store-backed suites fail setup. `schema39.patch` and the C27 recording must land together, after Codex review and Owner authorization.

## Packet files

| File | SHA-256 |
| --- | --- |
| `build_c27_preview.py` | `3fc89785ff351ec0e460bcfb260bfce4b9f9574526d856507668413ac26d0097` |
| `delta_check.py` | `dd943c7bf05cd325c2a4a2308de7151c27176f39bd35160999c1069c9fbb68bb` |
| `schema39.patch` | `e14b0f4aecde9de0b0946c9e8da48ffd39347aeaa963eb442e0b23ca241fe6ec` |
| `apply_patch.py` | `72ef7076b9822651028bba5e53a1a5696a66d6acabc3ab0fafa80755987cd10b` |
| `export_sandbox.py` | `4394c13e91013588c8da972726cfb3893052826b08e1aec0d98ff3e4b07b4c33` |
| `make_patch.py` | `293cac394098e751293f1db350d5d5efd7323f76a428cf9ff82b3d67586be107` |
| `.gitignore` | `e6c694eefeee350302646b926884ae8080be52b75de61f28f5264c35992348bf` |
| `candidate/c27.json` | `f5f9b52fd1239b14dced86fb5742165c93b87cf9a4df35f889b880568a9b9d25` |
| `candidate/derive_c27.py` | `116be477e50ddef60c00efb9b402e5b06574a79e028a04fcf63537a4b88347ae` |
| `candidate/reviewed.json` | `f3026e308a416fab718ca49ad3499de434f9df1a9cdfe7374ebd6b03ef545574` |
| `candidate/validate_c27.py` | `71d67d1f1b200e6bcc7aef161e946549c53ffcf823b4a03c23dba4ca69a8eba3` |
| `candidate/validation.json` | `cb7ea4b3615f0e10d84bb2b71f4c39aad6a24a08bcdc3846b9c0878f211b750f` |
| `tests/test_schema39.py` | `7b359c2d03fc15e3324e37bbdf2088831aaa495fb7f83ac3ae4e376a293164c8` |
| `tests/pytest.ini` | `a567c5786e844db0ee02edb5297a4e618cab1a270c85b68bf584c944293d12e5` |
