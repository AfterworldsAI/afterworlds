# #231 M1: integration documentation for the creature-Reactions batch (`crd-15d/m1-creature-reactions`)

The base is `51525934`. This is documentation only:
* no gate was rerun here;
* no row closes, and no Reaction executes;
* nothing is recorded, published or activated.

The inventory proof, full gates, CI and Codex outcomes are in the PR.
Graphify was not run, because the assignment allows no global rebuild.

## What I edited

* **`docs/architecture/issue-15d-srd-playability.md`** gets a new section,
  "M1 current status (creature Reactions, 23 December 2026)". It sits before
  "Surfaced for the Owner" and supersedes the 22 December list. Earlier
  sections are unedited and keep their historical evidence.
* **`src/afterworlds/pipeline/rpg/service.py`, Turn preflight comment (now
  :2829–2841).** This is a comment-only change, made in the first pass.
  * The old claim, "refusal paths only grow with a subject's conditions",
    was false. A projected Incapacitated on a Reaction's holder would
    silence a hold that the dice may never lift. m1-hit reproduced this:
    the Cloud Giant's Thundercloud, then its Mace, against a Knight.
  * The comment now says which reads strip projected instances
    (`hit_reactions`, `split`).
  * It says `_burst` judges unprojected subjects. That was checked: it is
    called at :2795 with `subjects`, before the loop at :2861.
  * It says Protective Magic still counts projected instances, with no
    reachable case known.
  * It says the other Reaction reads were not audited for this.
  * `black --check` passes. The edit adds 7 lines, so peer cites below :2832
    shift by +7 (for example m1-contract's :2932–2940 and m1-reactive's
    :3345).

## Inputs relied on for the final section

Read from the lane READMEs and the tree, or relayed by the reviewer on
23 December:

* **Certification** (`m1-reactcert/`). `15b-manifest-20` / `15b-d20-28`
  are verified, with exactly nine fingerprints moved. The reviewer relayed
  the same.
* **Overridden authority** (`m1-burst/`). The fall-save certification
  (reactcert residual 1) is fixed, and so is the house-ruled sphinx's
  certificate refusal (residual 2).
  * Reactcert residual 2b is not a defect. `adapter.py`:902 refuses a
    standalone death save, and the dying save runs through `begin_turn`,
    which is covered.
* **Unseen reactors** (`m1-reactive/` round 4). A Sojourner move's Reactive
  or Reactive Heads refusal is generic when the party cannot see the
  reactor. Pre-existing token-naming refusals on that path stay a residual.
* **Code-held Reaction tables.** The reviewer verified them against SRD
  5.2.1 for guarding purposes, saying "no Owner ruling needed for guards or
  confirmed level evidence". The tables license holds, not execution.
* **Frontend** (relayed). Strict `tsc`, formatting and the three component
  tests were rerun green. The regenerated OpenAPI TypeScript matches
  `schema.ts`.
* **#260**, as relayed: merged as `51525934`, with 12 checks green and 95%
  coverage in 2 h 52 m 49 s on `aab78fbe`.

## Superseded claims in this batch's lane READMEs

The lane files are kept as written, and this table signposts them.

| README | Stale claim | Now |
| --- | --- | --- |
| `m1-hit` | :41–44 and :82–83: a spent Marilith's Parry is always held | Ruled out when it was spent in the active turn (m1-reactive) |
| `m1-hit` | Residual 5: the Marilith dependency, and `reactions.py`'s silent skip | `taken_in_turn` and the guards landed (m1-reactive) |
| `m1-hit` | "the manifest stays" | `15b-manifest-20` (m1-reactcert) |
| `m1-hit` | Failures and required changes 1–3 | Done in AC1 (m1-reactac) |
| `m1-split` | The three AC1 failures; "integration relabels" | Resolved (m1-reactac) |
| `m1-burst` | "no operation or `ADAPTER_VERSION` change" | Nine operations now govern the Reaction rule; versions `-28` and `-20` |
| `m1-burst` | The proposed `roll_reaction` marker; "prompt not edited" | The marker is `check_save_reaction`, and the prompt is v50 (m1-contract) |
| `m1-burst` | The three AC1 failures, and AC1 integration item 1 | Resolved (m1-reactac) |
| `m1-contract` | "no certification change" | The governing set moved for Burst's operations (m1-reactcert) |
| `m1-contract` | Residual 4: "the Marilith Reactive dependency remains" | Guarded. Its duration stays open (15b-42/48) |
| `m1-reactive` | "sequenced after `-28`" | One bump for the batch: `-28` |
| `m1-reactive` | Dependency 2, `creature_moves` | Resolved in round 3 |
| `m1-reactinv` | "`creature_moves` silently passes over a Marilith …" | Guarded (m1-reactive round 3) |
| `m1-reactac` | Item 3: m1-reactive "names no trait", and the open AC6 question | m1-reactive names the trait to a party that sees the reactor, and is generic otherwise (round 4) |
| `m1-reactcert` | Residuals 1, 2 and 2b | 1 and 2 are fixed (m1-burst); 2b is not a defect (`adapter.py`:902) |
| `m1-reactcert` | Its in-progress header (`-19` unchanged) | Settled at `-20` / `-28` |
| `m1-more` | Strict `tsc` not rerun after the type fixes | Rerun green, as relayed |
| `m1-legality/README.md`:203 and the 22 December doc item 4 | The multiclass sheet view raises without `level_history` | Fixed (m1-more) |

## For integration

* **Inventory** (`m1-reactinv/`):
  * rebind the proofs to `-28` / `-20` and link this batch's evidence;
  * decide each Reaction row's disposition (`open` or `guarded_refusal`);
  * update the three sphinx Initiative documents (`m1-burst/` item 3).

  The final proof and the write are in the PR.
* **Gaps kept open, with no ruling recorded:**
  * the GameMaster's Reaction decision route;
  * Reactive's duration (15b-42/48);
  * the Hydra's head count;
  * redaction of the pre-existing move-path refusals.

## Dependencies

* The doc section relies on the lane READMEs as listed above. If a lane
  changes again before the commit, re-verify it.
* The service comment names `.hit_reactions`, `.split`, `_burst` and
  `.prose_holds.refuse_hit_reaction`. A rename should update it.
