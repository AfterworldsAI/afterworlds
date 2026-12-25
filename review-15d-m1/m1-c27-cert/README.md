# CRD Issue 15d (#231) M1: C27 certification (Parry ×7, Burst of Ingenuity, Marilith Reactive)

This is the certification record for `crd-15d/m1-reaction-choices`, on base
`08ffd5e7` (#261's merge). That base carries `15b-manifest-20` /
`15b-d20-28` and is certified on recorded C26.

It is evidence, not acceptance. It records, publishes and activates nothing,
and it closes no inventory row.

## Release

The recording lane recorded and selected C27 after Codex approved the native
preview (`e68703b4…07f1`, schema 39). This head certifies it:

| | C26 (superseded) | C27 (selected, `CERTIFIED_RELEASE`) |
|---|---|---|
| Oracle file | `srd-5-2-1-corpus-8781d4e0-a3b-c26.json` (`66910f56…9440`) | `srd-5-2-1-corpus-8781d4e0-a3b-c27.json` (`919da727…392b`) |
| Oracle identity | `b9d65f10…3b70`, the same under schema 38 and 39 | `aff0d9f9…ab7f` |
| Projection | `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`, unchanged by the 38→39 lift | `25e1654b-2db5-5d8a-b340-f0a060407f29` |

Both oracles share the package and release version. The full identities are in
`recert/c27-recorded-delta.json`.

## What C27 changes in certification

* **The data moves no pin.** No operation, fall or award fingerprint moves from
  C26 to C27, and every pin holds on C27.
* **Nine components change:** the `reactions` component of each of the seven
  Parry holders and of the Sphinx of Wonder, plus `monsters.marilith.marilith/traits`.
* **Eight template certificates go stale:** `monsters.bandits.bandit_captain`,
  `erinyes.erinyes`, `gladiator.gladiator`, `knight.knight`,
  `marilith.marilith`, `noble.noble`, `sphinxes.sphinx_of_wonder` and
  `warriors.veteran_warrior`. No C26 digest of them is stored in `src/` or
  `tests/`.
* **Family carriers:** `creature_hit_armor_class_reaction` sits on the seven
  Parry holders, `creature_roll_bonus_reaction` on the Sphinx of Wonder, and
  `creature_reaction_allowance` on the Marilith. They equal the runtime holder
  tables (`hit_reactions.OWN` Parry rows, `burst.TEMPLATES`, `EVERY_TURN`).
* A story still bound to C26 is refused by every executable operation before
  any die, on its projection alone.

## What the code changes in certification (`capability.py`)

* **Versions:** `MANIFEST_VERSION` `15b-manifest-21` and `ADAPTER_VERSION`
  `15b-d20-29`. Both are required: Parry, Burst and the Reactive renewal now
  execute where the release types them, and governing sets and `EXCLUSIONS`
  moved.
* **Two shared rules join six operations:** `play.actions/reaction_timing` and
  `glossary.ready/readied_reaction` are governed by `weapon_attack`,
  `creature_attack`, `fixed_dc_check`, `difficulty_check`, `tool_check` and
  `creature_save_effect` (`_REACTION_ANSWER`, `_ANSWERING_OPERATIONS`). These
  are the operations that decide a creature's Reaction to a roll once it shows:
  Parry after a hit and before damage, Burst with the d20 showing.
  * The timing rule ("immediately after its trigger") is what those readings
    rest on.
  * `readied_reaction` types one Reaction per Ready, until the start of the
    holder's next turn. A take spends that Reaction, so the Ready ends. For a
    typed per-turn holder the Ready is kept unfired until it expires.
  * The other Ready components govern firing a Ready, which these routes don't
    do. `ready`, `close_door` and `creature_move` already governed them.
* **Moved pins** (no other operation, fall or award pin moved):

| Operation | `-20` | `-21` |
|---|---|---|
| `fixed_dc_check` | `7f106450` | `aee3e0fa` |
| `difficulty_check` | `ae5d7b66` | `37018989` |
| `tool_check` | `2f01c1d7` | `9096ba8e` |
| `weapon_attack` | `d62c73ee` | `2ac5f84e` |
| `creature_attack` | `4f15efae` | `c4af5e09` |
| `creature_save_effect` | `74b4748a` | `611b48c7` |

* **Not governed, with the reason:**
  * `creature_move`, `ready` and `close_door`: an Opportunity Attack and a Ready
    state their own timing.
  * `decline_reaction`: nothing executes.
  * Initiative, contest, `start_encounter`, `join_encounter` and `begin_turn`:
    Burst stays held there.
  * Falls: Burst stays held on a fall's save, and no new fall execution reads
    the timing. Slow Fall is unchanged by this batch.
  * `play.actions/{reactions,one_reaction}` and the stat-block Reactions-section
    rules: the fact's typed `section` carries their meaning.
  * `glossary.reaction/reaction` and `play.d20_tests/natural_20`: already
    governed by the affected routes.
* **`EXCLUSIONS`:** the Reactions line is reworded.
  * It now names what executes: Parry chosen by the GameMaster against a melee
    attack roll that hits, Burst of Ingenuity on a check or a creature's save
    effect only it can answer, and a Marilith's Reactive, each where the bound
    release types it.
  * It also names what stays held: Burst on Initiative, a contest or a fall's
    save, and a GameMaster creature's choice in a Turn whose move triggers a
    Reaction.

## Recertification (on recorded, selected C27)

| Script | Result |
|---|---|
| `recert/c27_preview_delta.py src --oracle src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json` | **passed.** C26 (committed file, lifted 38→39) against recorded C27, through this head's `capability.py`: no fingerprint moves, every pin holds, and the components, stale templates, carriers and runtime tables are as above (`c27-recorded-delta.json`, sha `65ffa708…1bc9`) |
| `recert/governing_components.py --release c27` | **passed.** Head against `08ffd5e7`'s `capability.py`, on the selected binding. The only governing changes are `expected-governing.json`'s (the six operations × the two rules, `exclusions_move: true`; sha `11fab64b…05`); pins differing: none; `EXCLUSIONS` moved; both versions moved (`governing-components-c27.json`, sha `11dc84a1…b7cf`) |

Supporting probes (read-only), which show why the two rules were chosen:
* `recert/probe_reaction_rules.py`: which operations govern each shared
  Reaction, Ready, Armor Class and natural-20 component
  (`probe-reaction-rules.txt`). This output was taken before the change.
* `recert/probe_components.py glossary.ready play.actions`: the typed facts of
  each Ready component (the basis for `readied_reaction`).

## Certification tests

* `tests/pipeline/rpg/test_c27_certification.py`:
  * only the six operations govern the timing rule;
  * those six plus the Ready routes govern `readied_reaction`;
  * an override of either rule refuses exactly the operations that govern it;
  * the versions and the `EXCLUSIONS` wording.
* `tests/pipeline/rpg/test_c27_release.py`:
  * the complete carrier and parameter mapping, matched to the runtime tables
    (Parry +2/+4/+3/+2/+5/+2/+2, melee, holding a weapon; Burst +2 on ability
    checks and saving throws within 30 feet; Reactive 1 per turn);
  * each response executes from its bound fact;
  * no other creature executes a response;
  * a house-ruled holder never executes, and an override of a C27 template's
    typed component or fact is refused as an incompatible certification.
* `tests/pipeline/rpg/test_certification.py`:
  * C27 is the selected release and C26 superseded (`_superseded_c26_*`);
  * the superseded-C26 refusal matrix and `test_only_the_eight_c27_records_are_stale_from_c26`;
  * the C25→C26 nine-record test reads C26 from its file;
  * the contest certificate names C27.
* Version literals: `test_bounded_checks`, `test_order_bonus_turn` and
  `test_roll_source_turn`.

**Runs** were focused diagnostics only, with coverage off, on selected C27.
They are not acceptance:

| Files | Result |
|---|---|
| `test_c27_release`, `test_c27_certification`, `test_m1_reactcert_certification`, `test_c23/c24/c26_certification`, `test_fall_certification`, `test_bounded_checks` | **269 passed** |
| `test_certification.py -k "c26 or c27 or contest"` | **45 passed** |
| `test_award_aura_certification`, `test_c22_grant_certification`, `test_m1_evidence_certification`, `test_order_bonus_turn`, `test_roll_source_turn` | **74 passed** |

mypy strict, Black and Ruff are clean on `capability.py`; Black and Ruff are
clean on the changed tests.

Those runs predate the runtime owners' later changes: the schema-39 classes in
`reaction_choices` and `reactions`, and `_per_turn_certified`. They were not
rerun on the final head.

## Remaining limits (tracked, not certification defects of this batch)

* **Holder selection by template key (R1).** `hit_reactions.OWN`,
  `EVERY_TURN` and `burst.TEMPLATES` still select holders by key, and the typed
  fact gates execution. Exact carrier controls keep them equal to the release's
  carriers: `test_c27_release` and the delta script both fail if a carrier is
  added or dropped.
* **Typed classes (R2).** `reaction_choices` and `reactions.every_turn` now
  match the schema-39 classes by `isinstance`.
* **Suppressed fact (R3).** `reaction_choices.executable` returns `None`
  before certifying when the holder's record carries no fact of the kind, for
  example when an override suppressed it. The holder's hold path still
  refuses: Parry through `hit_reactions._recorded`'s certified read, Burst
  through `burst.answers`' incompatible-certification re-raise. The suppressed
  case is not separately tested here.
* **Sojourner-move route (R4).** For the new triggers, typed Reactive renewal
  on the Sojourner-move route is certified at its consuming read
  (`reactions._per_turn_certified`, which certifies `decline_reaction`'s
  Reaction procedure). The existing plain Opportunity Attack triggers on that
  route still run under no operation certificate. That boundary predates this
  batch and stays tracked under #211/integration.
* **Slow Fall timing.** Not governed and unchanged by this batch; track it
  separately if Slow Fall's execution changes.

## Reproduce (from the repository root, on the final head)

```
venv/Scripts/python.exe -I review-15d-m1/m1-c27-cert/recert/c27_preview_delta.py src --oracle src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c27.json
venv/Scripts/python.exe -I review-15d-m1/m1-c27-cert/recert/governing_components.py --release c27
```

## Not claimed

The full suite, coverage, `pip-audit`, `detect-secrets`, CI, Codex review,
inventory and AC1 rebinding, row closures, Owner acceptance, publication and
activation.
