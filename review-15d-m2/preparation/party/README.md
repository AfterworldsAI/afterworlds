# M2 preparation: classed companions (OD-M2-1), CRD Issue 15d (#231)

**Planning only. M1 is not accepted** (the Owner's M1 play is planned for 29 December at the earliest). Nothing here:

* delivers a family, closes a row or earns acceptance credit;
* changes the product, its tests, governing documents, inventory or certification.

**Ruling** (Owner, 27 December 2026): "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."

* **Checkout.** Merged #266, `98469ace`.
* **Versions.** C27, adapter `15b-d20-33`, manifest `15b-manifest-24`.
* **Tools not used.** Graphify was not run, as this task excluded the graph. No subagents and no network.

| File | What it is |
| --- | --- |
| [contract.md](contract.md) | The proposed contract: SRD classification, identities, clauses K-01 to K-15, file changes, anchored amendments and order, the planning-review resolutions, four unknowns |
| [assumptions.json](assumptions.json) | 49 one-character assumptions, each a verbatim code or ADR anchor with a disposition: keep, keep-guard or change. Also `authority`: verbatim anchors for amendments M-1 to M-6 and the U-1, U-3 and U-4 evidence. |
| [fixtures.json](fixtures.json) | 24 future acceptance fixtures. The cast reuses `m2b.*` build ids and the brakka/wren/oska names; the cast block states which build each name is. tamsin is a second sheet of the Human fighter build. |
| [check_party.py](check_party.py) | An offline, read-only checker (standard library only; never imports `afterworlds`) |

## Validate

From the repository root:

```bash
python -I review-15d-m2/preparation/party/check_party.py
```

**Result on `98469ace`:** `OK`.
* 49 assumptions and 24 fixtures.
* Fixture statuses: exact 1, gap 19, guard 3, unknown 1.
* The oracle's SHA-256 matches the pin (`919da727…`).

What the checker verifies against this checkout:
* every anchor's verbatim text, including the `authority` anchors;
* that every contract amendment row and U-1, U-3 and U-4 have an authority anchor, and every authority id is defined in the contract;
* every SRD quote at its stated lines;
* that a `guard` cites a `src/` anchor and an `exact` cites a `tests/` anchor;
* the build numbers (HP max, AC, and Initiative including Alert) against [../builds/vectors.json](../builds/vectors.json);
* turn vector ids against [../turns/vectors.json](../turns/vectors.json);
* XP pools from the C27 oracle's `creature_experience_points` facts and `REVIEWED_TEMPLATES`, with the divide-once share and remainder;
* `REVIEWED_LEVELS` claims (parsed with `ast`);
* this folder's links, cited ids and machine paths.

**Controlled negative.** This injects eight faults:
* an anchor;
* an SRD line;
* a build HP;
* an Initiative total;
* an XP share;
* a level claim;
* a wrong authority quote (M-2);
* a dropped U-4 evidence set.

It must print eight `FAIL` lines and exit 1.

```bash
python -I -c "import json,subprocess,sys;p='review-15d-m2/preparation/party/';a=json.load(open(p+'assumptions.json',encoding='utf-8'));f=json.load(open(p+'fixtures.json',encoding='utf-8'));a['assumptions'][0]['contains']='no such text';x={g['id']:g for g in f['fixtures']};x['P-BIND-01']['srd'][0]['lines']=[700,700];x['P-BIND-02']['build_checks'][0]['value']=11;x['P-ENC-01']['initiative'][0]['total']=13;x['P-XP-01']['xp']['share']=34;x['P-ADV-02']['levels'][0]['admitted']=True;m=[g for g in a['authority'] if g['id']=='M-2'][0];m['contains']='a companion reaction is offered to the Sojourner';a['authority']=[g for g in a['authority'] if g['id']!='U-4'];r=subprocess.run([sys.executable,'-I',p+'check_party.py','-'],input=json.dumps({'assumptions':a,'fixtures':f}),text=True,capture_output=True);print(r.stdout);print('exit',r.returncode)"
```

## Findings

1. **The ruling fits the account model.** ADR-021 D8's single owning account is unchanged, and companions are child ids of the Story (A-40). Each amendment is now anchored in the authority text (contract §5):
   * ADR-015b 15b-39 already sends a non-controlled subject's choice to the GameMaster, so M-2 is mostly conformance (A-41) plus extending 15b-44 to character reactors.
   * 2b already allows many sheets per story, but it lists the bind as a new production caller (M-3).
   * #211 enters through the preparation packet's [#211 boundary](../README.md), taken from [#231](https://github.com/AfterworldsAI/afterworlds/issues/231)'s *Mapper dependency* (M-4).
2. **The SRD settles both former decisions; no Owner decision is open** (contract §6).
   * **Zero Hit Points** is GameMaster latitude per individual. The bind records the treatment explicitly, and "like a character" is recommended (K-13).
   * **Heroic Inspiration.** The grant is recorded and never blocks the rest. Expenditure is the hero's only (`rules-glossary.md`:867). A companion's duplicate may go to the hero by the GameMaster's choice; the hero's is lost unasked (K-15). Letting companions spend it is a separate house rule, outside the baseline.
   * **Unchanged.** GameMaster tie ordering and the hero's lost-unasked duplicate.
3. **New one-character defects found by the sibling check** (read, not run):
   * A-48: `rerolls.holder_of` would offer any character holding Heroic Inspiration a reroll, which silently extends expenditure to an NPC.
   * A-21: a companion's duplicate would be lost unasked, although the hero may lack it.
   * U-1: a companion's operation that changes a falling hero's Hit Points in the same Turn is refused, as the wolf's Bite is.
4. **One-character assumptions that would give wrong answers if the encounter fence lifted alone** (read, not run):
   * A-24, A-25, A-28: a companion helper would get a share row and no XP.
   * A-26: two `awarded` events in one Turn violate a unique constraint.
   * A-41: `steps.decide` ignores `decider`, so a companion's Rage, knockout or Relentless Endurance choice would become the Sojourner's pending decision.
   * A-17: the Sojourner would be asked about a companion's Opportunity Attack.
   * A-43: a companion's `advanced` event would hide the hero's open Hit Point Die request.
   * A-14: Persistent Rage would apply to the hero for another roller.
   * A-33: every companion would get death saves, whatever the GameMaster recorded.
5. **Pauses key on the decision subject, not the operation actor** (U-3 corrected; K-04, K-06; P-PAUSE-01).
   * A companion's own choices never pause.
   * The hero's eligible Opportunity Attack or Ready, and the hero's own shown die, may pause a Turn that reads or carries companion operations. The companion's work before the pause commits at the checkpoint and is not re-run on resume.
   * The resume rechecks every read subject and its holdings (`sequence._read`, `_recheck`), so P-RES-01 is now a gap with a known mechanism, not an unknown.
   * No path was found by which a companion's own operation gives the hero a Reaction or a die at M2 levels.
6. **Retry is split into two evidenced cases** (U-4, K-12).
   * After a recorded checkpoint or answer, the retry reuses the record and draws no die (the door tests; ADR-015b).
   * Before the commit, nothing is recorded and nothing is reused. A redraw is witnessed only for a refused fall ("draws a fresh fall die"), not for a Writer failure or a stale commit.
   * ADR-015b 15b-33's "does not authorize rerolling" was not reconciled with no-sequence Turns.
   * Neither case is witnessed for a companion yet.
7. **Holds to accept or close in M2:**
   * A-44: every foe move out of a companion's reach is refused until a companion Opportunity Attack is executed.
   * A-45: no production path creates holdings for any sheet, so a bound companion has no weapons until starting equipment is planned. This is shared with the hero.
8. **Fences that already hold** and must be kept:
   * player sheet routes are hero-only (A-04, A-05);
   * a foreign character is refused (A-09);
   * a companion cannot be a priced defeat (A-31);
   * a character rest subject (A-20), a character joining mid-fight (A-13) and a companion's summon (A-18) are refused by name;
   * the hero's "you" views and disclosure stay keyed to the session sheet (A-34 to A-36);
   * a die is the player's only when its roller is the hero (A-42).
   * The A-11, A-12, A-13 and A-20 refusals have no test node located (recorded on each row).

## Inconsistencies (reported, not edited)

* **The inspiration shortcut's citation is loose.** `inspiration.py` and `rest.py` cite ADR-015c for "the story's one player character". ADR-015c accepts one setup character but says nothing about the group or player characters. The behaviour is still correct, under OD-M2-1 and the SRD.
* **Stale one-character wording.** "At most one character" appears in `docs/prompts/rpg_adjudication.md`:320, `capability.py`:1245 and `encounters.py`:31 and :762. All of it will be stale once S3 lands (M-6). An earlier draft of this packet named `caller.py`, which was wrong.
* **The SRD's two Heroic Inspiration texts differ.** `playing-the-game.md`:419 omits the glossary's "(a player character)" (`rules-glossary.md`:867). The baseline follows the glossary's specific limit (contract §1).

## Limitations

* **Nothing was run** beyond this checker: no product test and no diagnostic. "Exact" and "guard" statuses come from reading code and test bodies.
* **The 49 assumptions are sampled, not enumerated.** They come from targeted greps. Hits seen but not traced:
  * `ooc_outcomes.py` (around 510–566), which reads the hero's sheet for out-of-character answers;
  * `rpg_roll_audit.character_id`, which records the Turn's hero for every roll;
  * Champion's Heroic Warrior grant (`champion.py`:187), which is above M2's levels.

  The first two look correct under K-04.
* **Read for this revision:**
  * ADR-015b 15b-35, 15b-39 and 15b-44, plus its retry text;
  * the 2b traceability document;
  * the preparation packet's #211 boundary;
  * the fall and Bite tests and the door tests (bodies read, not run);
  * for U-3: `sequence._read`, `_reads_now` and `_recheck`; the Ready triggers (`reactions.py`, `spatial_turn.py`, `adapter.py`); and the Reaction tests `test_character_reaction_turn.py` (docstring), `test_reaction_spend_replay_turn.py`, `test_falls_encounter_turn.py`:309 and `test_reroll_turn.py`:518 (bodies read, not run).
* **Not read:** #211's own issue text, which was reached only through the #211 boundary; `coordination.py`; and `route_choice.py`'s decider.
* **Fresh checkout.** Every anchor is inside the repository and this preparation packet; the checker needs no local scratch file.
* **What the checker proves.** It proves that anchors, quotes, cross-references and arithmetic hold. It does not prove that runtime behaviour matches each `today.detail`.
* **The fixtures have no test harness.** Names such as `bind_companion`, `companion_advance`, `actor` and `rpg_companion_events` are proposals.
* **P-ENC-01 depends on an M2 change.** It needs Alert's Initiative contributor, which is listed as a guard today.
* **Not audited** (U-2): routes to the Sojourner other than `steps.decide`. The credit cost of GameMaster-run companion turns was not assessed.
* **Not in the controlled negative:** the Markdown link and cited-id checks, and the guard/exact evidence rule. They ran in the passing check only.
