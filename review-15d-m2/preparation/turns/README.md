# CRD Issue 15d (#231) M2 preparation: everyday turns

**This is planning only. M1 is not accepted** (the Owner's M1 play is planned for 29 December at the earliest). Nothing here:

* delivers a family or closes an inventory row;
* changes the product, its tests, governing documents, inventory or certification.

It is written against the merged #266 at `98469ace` (C27, adapter `15b-d20-33`).

| File | What it is |
| --- | --- |
| [`vectors.json`](vectors.json) | 56 deterministic scenario vectors for future M2 acceptance. Each has a stable id, SRD line anchors with quotes, C27 components, inventory rows, explicit inputs and dice, recomputed arithmetic, expected outcomes, today's status with its cited site or test, causes and the witnesses required. |
| [`route.json`](route.json) | The Owner route as data: the hero and two GameMaster classed companions (builds-lane builds, party-lane cast), the accepted Owner anchors, the party contract anchors, today's blocker anchors, witness tests, cited authority examples, the XP ledger with SRD encounter budgets, the game-time timeline, level gains and the E1 turn and Reaction budgets. |
| [`check_vectors.py`](check_vectors.py) | A read-only offline validator (standard library only) of every reference and calculation in both files against this checkout and the builds lane. |
| [`boundaries.md`](boundaries.md) | Runtime and persistence boundaries (party and control, checkpoint, reload, retry, visibility, narration), shared causes, the OD-M2-1 ruling as it applies to turns, fixture identities, and how each former unknown was resolved. |
| [`test-design.md`](test-design.md) | The family-by-family test design and the seven production-path witnesses for one integrated M2 candidate. |
| [`owner-route.md`](owner-route.md) | One hero (the Human Fighter) and two GameMaster classed companions (the Rogue and the Barbarian), all from the builds lane, from creation to level 5. It shows XP, rests, level gains and restarts, each step marked accepted or proposed with today's status. |

## Validate

From the repository root:

```bash
python -I review-15d-m2/preparation/turns/check_vectors.py
```

**Result on `98469ace`:** `OK`.

* **Vectors.** There are 56: exact 10, guard 13, gap 32, decision 1, unknown 0.
* **Route.** It has 22 encounters, each within the SRD High budget for three characters at the party's level, and reaches 6,728 XP each. Levels are gained in order: F2 R2 B2 at 315 XP, then level 3 at 914, level 4 at 2,812 and level 5 at 6,728, with 11 Long Rests spaced at least 16 h apart.
  * Exactly one hero. Each member's role and build match the party lane's cast.
  * The hero's levels are gained by the player; the companions' by the GameMaster, with backend Hit Point dice.
* **Also printed:** the per-cause counts, HEAD, and the SHA-256 of the C27 oracle, the inventory and the builds file. The builds file is another lane's and changes while that lane works, so the route is re-checked against whatever it holds.

**Controlled negatives.** Each must exit 1, and each did on `98469ace`.

1. **Vectors.** This injects eight faults: a calculation, a quote's line range, a C27 id, an inventory id, a test node, a cause, a runtime anchor and a duplicate id. It must print eight `FAIL` lines.

```bash
python -I -c "import json,subprocess,sys;d=json.load(open('review-15d-m2/preparation/turns/vectors.json',encoding='utf-8'));v=d['vectors'];v[0]['calc'][0]['expect']=14;v[1]['srd'][0]['lines']=[1500,1500];v[2]['c27'].append('glossary.grappling/no_such');v[3]['inventory'].append('no.such.row');v[4]['today']['tests']=['tests/pipeline/rpg/test_rest.py::test_missing'];v[5]['causes'].append('CA-NOPE');v[6]['today']['runtime'].append({'path':'src/afterworlds/pipeline/rpg/rest.py','contains':'no such text'});v[7]['id']=v[6]['id'];r=subprocess.run([sys.executable,'-I','review-15d-m2/preparation/turns/check_vectors.py','-'],input=json.dumps(d),text=True,capture_output=True);print(r.stdout);print('exit',r.returncode)"
```

2. **Route.** This injects fourteen faults:
   * a companion level gained by the player;
   * a companion's rolled Hit Point die not marked as a backend roll;
   * a party member cast against the party lane (R as the hero);
   * an encounter share;
   * a rolled Hit Point face that differs from the build;
   * a Long Rest 14 hours after the last;
   * a creature XP value not printed in its stat block;
   * an unreviewed template;
   * a refused level claimed as admitted;
   * a move over Speed;
   * a second Reaction by F before F's next turn;
   * an encounter over the High budget (a second Ogre in E6);
   * a witness test that does not exist;
   * an authority example id that does not exist.

   Each must appear as a `FAIL`. Faults that change XP also cascade to later totals.

```bash
python -I -c "import json,subprocess,sys;r=json.load(open('review-15d-m2/preparation/turns/route.json',encoding='utf-8'));T={e['id']:e for e in r['timeline']};T['E3']['expect']['share']=134;T['A2R']['face']=3;T['LR2']['at']='D2 19:00';r['creatures']['ogre']['xp']=500;r['creatures']['dire_wolf']['template']='animals.dire_wolfx';T['A3F']['today']='admitted';r['e1_rounds']['rounds'][0]['turns'][1]['move_ft']=35;r['e1_rounds']['rounds'][1]['reactions'].append(dict(who='F',on_turn_of='goblin B',trigger='x',use='OA',vectors=[]));T['E6']['foes']['ogre']=2;r['witnesses'].append('tests/pipeline/rpg/test_rest.py::test_missing');r['authority_examples']['ids'].append('EX-99');T['A2B']['by']='player';T['A3B'].pop('die');r['party'][1]['role']='hero';p=subprocess.run([sys.executable,'-I','review-15d-m2/preparation/turns/check_vectors.py','--route','-'],input=json.dumps(r),text=True,capture_output=True);print(p.stdout);print('exit',p.returncode)"
```

## Findings

1. **Party: OD-M2-1 is ruled (27 December, as relayed).** "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement." The party lane's planning contract is the only record so far (`boundaries.md` §1).
   * The hero is the only player character, and there is no multiplayer. Companions are GameMaster-run NPC characters. Stat-block companions are unchanged.
   * **Today:**
     * A story has one product-created sheet, and an encounter refuses a second character (M2-PTY-01).
     * Only the hero's XP total moves (M2-CMP-01).
     * There is no companion advance (M2-CMP-02).
     * A foe leaving a companion's reach is refused (M2-CMP-03).
   * Losing the hero's duplicate Heroic Inspiration unasked is already correct.
   * A stat-block companion taking its own turn, killing a foe and being paid as a helper is witnessed (M2-NPC-01).
2. **Three causes account for most of the gaps:**
   * no operation (22 vectors);
   * no state for turn-scoped benefits, grapple links, item uses, attitude, pace and hidden objects (19). This includes the Sojourner's Dash, which spends no action today (M2-DSH-01);
   * prose-only C27 components needing one reviewed typed successor (12).

   They are planned once each, not per family (`boundaries.md` §4).
3. **Exact today (test bodies read, not run):**
   * first aid on a dying creature the GameMaster treats like a character;
   * a creature's spent Reaction refusing a second Opportunity Attack;
   * a readied attack firing despite Disengage;
   * fixed-DC climbing;
   * a Thieves' Tools check;
   * rest interruption and resumption;
   * a GameMaster companion's kill and helper share;
   * the encounter XP share, rounded down once;
   * an award that never gains a level;
   * the 16-hour Long Rest spacing.
4. **Guarded today, before any die:**
   * Grapple and Shove;
   * an Unarmed Strike outside Retaliation;
   * Extra Attack;
   * any attack by a Grappled character;
   * spending Hit Point Dice;
   * the Long Rest's Hit Point Dice, Exhaustion and temporary Hit Points;
   * a second character in an encounter.
5. **Risks:**
   * **Mislabelled checks.** Hiding, persuading and searching can run as a `difficulty_check` labelled for them. That grants no Invisible condition, recorded total, attitude or object reveal. No guard stops narration claiming one (M2-HID-08, M2-INF-03, M2-EXP-03).
   * **Influence DC.** The SRD default (`max(15, Int)`, 17 for the Mage) is not expressible in the Typical DC bands.
6. **The route's characters stop early today.**
   * The hero is the Fighter. Its levels stop at 2; Fighter 5 is admitted but unreachable.
   * **The hero cannot roll Initiative** (Alert), so today the Owner cannot start any fight as this hero.
   * From Fighter 2, the hero's checks are refused (Tactical Mind).
   * The companions would also be blocked even once companions exist:
     * the Rogue's Initiative (Alert) and all its weapons (Sneak Attack) are refused;
     * every Barbarian attack is refused (Savage Attacker);
     * the Rogue stops at level 2 and the Barbarian at level 3.

   `owner-route.md` marks each step.

## Limitations

* **Nothing in the product was run here.** No product test and no diagnostic. The only other script run was the builds lane's own read-only `check_builds.py`, which gave `RESULT PASS`. "Exact" means the cited test function's body was read and matches the vector's claim; the scope is stated in each `today.detail`.
* **Former unknowns.** All eight were resolved by reading runtime and test bodies (`boundaries.md` §5). M2-GRP-05 now rests on a code read with no test. M2-DSH-01's "no action use" is an absence found by search, not a run.
* **What the validator proves.** Anchors exist, and the arithmetic, ledger, timeline and budgets hold. It does not prove the runtime behaves as `today.detail` says.
* **Route limits.**
  * The encounter budget uses the party's prospective level. Because levels 3–5 are refused or unreachable today, the later encounters are above budget for today's real sheets.
  * **Creation (C1).** The builds lane's product probe (`builds/setup_probe.json`) finds no fault in the three level-1 sheets and accepts their mastery and Fighting Style edits. That probe was read here, not re-run. No setup conversation is witnessed.
  * The XP share and level-gain witnesses (M2-XPA-01, M2-LVL-01) use AI rolls and a fixed HP gain. The player-rolled request is witnessed separately.
* **Gates are table answers.** Route gates for each level come from `REVIEWED_LEVELS` and the builds `today.gate`. `gain_refusal` adds progression, override and choice checks. Those were not run here, but the builds lane's probe records that `gain_refusal` agrees with the table for this party's levels 2–5. Fighter 2 has a delivered witness (M2-LVL-01). Each admitted cell has a service-level one (`test_sheet_advancement.py::test_every_admitted_cell_gains_a_valid_sheet`).
* **Fixtures.**
  * The vectors' fixtures are isolated rule fixtures with their own values. They are named `fx_fighter`, `fx_fighter3`, `fx_fighter5`, `fx_rogue` and `fx_barbarian`, distinct from the party lane's cast.
  * The route alone uses the cast names `brakka`, `wren` and `oska`, with exactly the canonical builds' values, checked against `builds/vectors.json` and `party/fixtures.json`.
  * The builds' legality is the other lanes' job.
* **Companion zero HP and Heroic Inspiration** follow the party contract (§6, K-13, K-15). Zero HP is the GameMaster's choice per companion, recorded at bind; the route records "like a character" for R and B. A companion's Resourceful grant is recorded, only the hero expends Heroic Inspiration, and a companion's duplicate may go to the hero.
* **Coverage.** The families are sampled, not enumerated. The inventory, not this list, is the membership denominator.
