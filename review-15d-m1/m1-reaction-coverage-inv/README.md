# C27 Reaction coverage: inventory refresh (CRD Issue 15d, #231)

Branch `crd-15d/m1-reaction-coverage`. **Accepted base:** `fa3aab04` (the
#263 merge, which holds the m1-reaction-resolution-inv batch). Every
comparison and every input the tool reads is that commit's; never the PR
head or the index.

This is evidence tooling, not acceptance. It makes no git writes, closes no
row, moves no disposition, and records, publishes or activates nothing.

* `refresh.py`: loads `../m1-reaction-resolution-inv/refresh.py` by path and
  runs the chain with this batch's data. Its version move `record` is reused
  unchanged:
  * the header moves by `HEADER_CHANGE` exactly (adapter `-30 → -31`,
    manifest `-22 → -23`);
  * the exclusions move by `EXCLUSION_CHANGE` exactly;
  * the release label and every digest stay put;
  * `play.actions/reaction_timing` and `glossary.ready/readied_reaction`
    (unproved) gain `begin_turn`, `death_saving_throw`, `initiative` and
    `stabilize` as certificate inputs;
  * every proof is rebound to the header.
* `covinv.py`: reviewed data only. `BASE`'s sentences and controls come by
  import from `../m1-reaction-resolution-inv/resinv.py`.
* `test_refresh.py`: a self-test of the commit pins (each pin checked path by
  path with `rev-parse`; non-canonical links refused; this commit's own short
  and upper-case forms, moving, unknown, tree and absent-file refusals, all
  derived from the permalink, none retyped; a changed file and catalogue
  rejected through the chain's real detection against `fa3aab04` and
  accepted against the reviewed commit), the
  version move, the drafts gate, the bound check and the wiring.

```
venv/Scripts/python.exe review-15d-m1/m1-reaction-coverage-inv/refresh.py --collect    # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-reaction-coverage-inv/refresh.py --dry        # + inv.check and the stale control, all IDs assumed passed; writes nothing
venv/Scripts/python.exe review-15d-m1/m1-reaction-coverage-inv/refresh.py --candidate  # LOCAL UNVERIFIED candidate write; no evidence
venv/Scripts/python.exe review-15d-m1/m1-reaction-coverage-inv/refresh.py              # local verification: every linked ID run, then write
```

## Review pins are one commit reference

**Reviewed commit:** <https://github.com/AfterworldsAI/afterworlds/commit/503c8323dbbca11e6b60d69532220e1eb45ededc>

That is Codex's commit of the reviewed software, tests and AC1 catalogue.
**The line above is the authority.** The tool reads it from this file and
holds no copy. `refresh.reviewed_commit` requires exactly one line carrying
the bold "Reviewed commit:" marker, in exactly that form, and exactly one
commit link in the whole file; anything else fails closed. `refresh.reviewed_at` then takes
the exact id from the link locally, with no network, and requires the
canonical prefix `https://github.com/AfterworldsAI/afterworlds/commit/`.
To change the reviewed commit, edit that one line. The data keeps each
path's review description (`REVIEWED_FILES`, `AC1_CATALOGUE_REVIEWED`) but
no hash: each pin is read from that commit by `git ls-tree`, never from the
working tree or a moving HEAD.

`refresh.reviewed_at` and `refresh.pins` refuse, visibly (`SystemExit`):

* a link that is not the canonical permalink (another scheme, repository
  or path form, or a bare id);
* a short, symbolic (`HEAD`, a branch) or upper-case id;
* an id that is not a commit in this repository (unknown, or a tree);
* a reviewed path the commit does not hold.

A file whose working blob (`git hash-object`, no object written) equals its
pin is handed to the chain's detection as reviewed at its current bytes;
any other is handed on as unreviewed. So the existing gates still block
every write: a changed linked file not reviewed at its content, and an
unsettled or different AC1 catalogue. Messages name the working blob and,
for the catalogue, the commit.

`git hash-object` applies git's clean filters, so a pin covers the content
git would commit, not raw bytes: a change only in line endings does not
trip it.

No governing document or CI step reads these pins. The proof obligations
are CI's linked-test evidence and `srd_inventory.py check --baseline`
(`issue-15d-srd-playability.md`, "The source-to-play inventory"), both
unchanged.

## State (25 Dec 2026)

* **Detection.** `DRAFTS` is empty; `--dry` reports 0 pending, 3515 linked.
  Before the switch, all 19 earlier blob pins equalled `git ls-tree` at
  the reviewed commit; only the catalogue differed (the correction below).
* **Second candidate** (authorized for the corrected catalogue only). The
  first candidate (sha256 `52609a50…f3e973`) was confirmed against the
  marker, reset to `fa3aab04`'s bytes (the chain's guard accepts only those
  or its own output), and `--candidate` re-run: `inventory.json` sha256
  `6761452d…586b2c`, as in `CANDIDATE-UNVERIFIED.txt`. Against the first
  candidate exactly 13 row notes changed, each by the catalogue's one
  edited finding (`creature_attack_reaction`: the withdrawn "refuse can lift
  it beyond 5 ft" now says a named guardian stays held wherever a map
  places it). It credits no test; keep the marker until CI's full linked
  proof and `check --baseline` pass on the same head.
* **Third candidate** (authorized for the party-projection fix). The
  reviewed commit moved to the link above. Since the previous one, only
  `test_m1_aura_map_turn.py`, `test_m1_protection_reach.py` and the new
  `test_m1_aura_projection_turn.py` changed among the evidence (their diffs
  read; `aura_reach.Placement.hidden` now reads the party's projection).
  The second candidate (`6761452d…`) was confirmed against the marker and
  reset to `fa3aab04`'s bytes, then `--candidate` re-run:
  `inventory.json` sha256 `e89f1647…765756`, as in the marker.
  * **What changed against the second:** one row,
    `monsters.sphinxes.sphinx_of_wonder/reactions`. Its note now says a
    contradiction is generic wherever a token is outside the party's
    projection, flagged or behind a wall, and that the 50 ft naming refuses
    generically. Three tests were added: the two in
    `test_m1_aura_projection_turn.py` and
    `test_an_unflagged_sphinx_or_roller_out_of_sight_is_not_disclosed`.
  * **Unlinked:** the roster twin
    (`test_an_unflagged_combatant_the_party_cannot_see_is_not_disclosed`)
    stays unlinked under the roster reason.
  * **Unchanged:** the header, the row ids and everything else.
* **The bound check.** `test_refresh.py` fails if any working file stops
  matching its blob at the reviewed commit.
