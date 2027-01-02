import { useEffect, useState } from "react";

import { api, ApiRequestError } from "./api/client";
import type {
  RpgFeatPreferences,
  RpgSheetEvidence,
  RpgSheetView,
} from "./api/client";
import { BASE_AC_LABELS } from "./baseAcLabels";
import type { BaseAc } from "./baseAcLabels";
import { browserRandomSource } from "./browserRandom";
import { drawFace } from "./dice-core";
import { localStorageState } from "./localStorage";

type DieRequest = NonNullable<RpgSheetView["die_request"]>;

/**
 * The player's own character sheet in play (CRD Issue 15d, AC2): the next
 * level's threshold, gaining a level the GameMaster's awards have reached
 * (or why not), and the repair of a Hit Point maximum the bound rules do
 * not support.
 *
 * The server owns every number. This panel sends only the evidence a level
 * lacks (the fixed value, or the die result the player rolled) against the
 * revision it displayed; the server computes the maximum, previews the
 * change, and writes it only on confirmation. A new level's die is the
 * server's, or under the player's dice a request the server stores on
 * confirmation, before the player rolls; the result is sent once against it. A refusal or a sheet that
 * changed elsewhere re-reads the authoritative view and replays nothing.
 *
 * When an effect's recorded reduction would leave the corrected maximum with
 * nothing, the repair is the GameMaster's to finish (Owner ruling of 7
 * December 2026). The player can send it or go back; the request is the same
 * evidence and revision, with no outcome in it, and the panel offers none.
 */
type Draft = { method: "" | "fixed" | "rolled"; roll: string };
type Review = {
  revision: number;
  evidence: RpgSheetEvidence[] | null;
  // Picks and removals by the keys the view offered; the server refuses any
  // other. A choice is sent whole (all its remaining picks) or not at all.
  choose: string[];
  remove: string[];
  exchange: LevelPick;
  // The level order recorded with it (level_order_ask), level 1 first.
  order?: string[];
  // The hidden-roll preference a picked feat carries (feat_preference_offers).
  prefs?: RpgFeatPreferences;
  proposal: NonNullable<RpgSheetView["proposal"]>;
};
type Method = "fixed" | "rolled";
type RolledBy = "server" | "player";
// A level's subclass and Primal Knowledge picks, by the keys its offer gave.
// When Primal Knowledge offers no new skill, the Owner's exchange: an earlier
// choice's skill moved to it (relinquish), any skills moved in turn into the
// choice the one before left (chain), and a new skill for the last choice
// that changes (replacement).
// With no exchange either (Owner ruling C), one of the narrower domains
// offered (specialize: its skill, domain), or forgoing the choice.
type LevelPick = {
  subclass?: string;
  primal_knowledge?: string;
  relinquish?: string;
  chain?: string[];
  replacement?: string;
  specialize?: string;
  domain?: string;
  forgo?: boolean;
  // Primal Knowledge's standing hidden-check preference: the skills whose
  // hidden checks while raging use Strength (the rest keep their ability).
  primal_strength?: string[];
  // Heroic Warrior's Heroic Inspiration: a hidden D20 Test's natural 1 spends
  // it to reroll (absent: saved). Asked only by the level that gains it.
  heroic_reroll?: boolean;
  // Heroic Warrior's hidden turn: decline its Heroic Inspiration (absent:
  // gained). Asked only by the level that gains it.
  decline_warrior?: boolean;
  use_metabolism?: boolean;
  // Tactical Mind: a hidden failed ability check spends Second Wind (absent:
  // kept). Asked only by the level that gains it.
  spend_tactical?: boolean;
  // A Fighting Style feat taken with the level, new or replacing the
  // Fighter's (absent: kept, or asked on the sheet afterwards).
  fighting_style?: string;
  // Option keys of the offer's gain_choices (a further Weapon Mastery kind,
  // Deft Explorer's Expertise): made with the level, which needs them.
  choose?: string[];
};
// A hidden-check preference edit, bound to the sheet revision it started on.
type StrengthDraft = { revision: number; skills: string[] };
type BaseAcDraft = { revision: number; choice: BaseAc };
type GainReview = {
  revision: number;
  class_record_key: string;
  method: Method;
  rolledBy: RolledBy;
  weaponMastery: string[];
  picks: LevelPick;
  gain: NonNullable<RpgSheetView["level_gain"]>;
};

type Exchange = NonNullable<RpgSheetView["grant_exchanges"]>[number];

// Whether a chain that has changed the choices in `changed` can still end in a
// new skill through `node` (each choice changes once): the picker offers no
// step that cannot.
function completes(
  byKey: Map<string, Exchange>,
  node: Exchange,
  changed: Set<string>,
): boolean {
  if (node.replacements.length > 0) return true;
  const next = new Set([...changed, node.choice]);
  return node.then.some((k) => {
    const n = byKey.get(k);
    return n !== undefined && !next.has(n.choice) && completes(byKey, n, next);
  });
}

// The picks of the chain chosen so far, by the keys offered, first one first.
function chainPath(exchanges: Exchange[], p: LevelPick): Exchange[] {
  const byKey = new Map(exchanges.map((e) => [e.key, e]));
  const path: Exchange[] = [];
  for (const k of [p.relinquish, ...(p.chain ?? [])]) {
    const n = k === undefined ? undefined : byKey.get(k);
    const before = path[path.length - 1];
    if (
      n === undefined ||
      (before === undefined ? !n.first : !before.then.includes(n.key)) ||
      path.some((m) => m.choice === n.choice)
    )
      return [];
    path.push(n);
  }
  return path;
}

// Whether `p` names a chain the exchanges offer whole, ending in a new skill.
function offeredChain(exchanges: Exchange[], p: LevelPick): boolean {
  const path = chainPath(exchanges, p);
  const last = path[path.length - 1];
  return (
    last !== undefined && last.replacements.some((r) => r.key === p.replacement)
  );
}

// The Owner's exchange: which earlier choice's skill moves to Primal Knowledge,
// then, for the choice it leaves, a new skill or (a linked exchange) a skill
// another earlier choice gave, whose choice is then asked the same, until a
// new skill ends the chain. Each label names its source, so the player sees
// every choice that changes; the review lists every move before confirming.
function ExchangePicker({
  name,
  exchanges,
  value,
  onChange,
}: {
  name: string;
  exchanges: Exchange[];
  value: LevelPick;
  onChange: (next: LevelPick) => void;
}) {
  const byKey = new Map(exchanges.map((e) => [e.key, e]));
  const path = chainPath(exchanges, value);
  return (
    <fieldset>
      <legend>
        This character already has every skill Primal Knowledge offers. Choose a
        skill an earlier choice gave to move to Primal Knowledge
      </legend>
      {exchanges
        .filter((e) => e.first)
        .map((e) => (
          <label key={e.key}>
            <input
              type="radio"
              name={`${name}-relinquish`}
              checked={value.relinquish === e.key}
              onChange={() =>
                onChange({
                  ...value,
                  relinquish: e.key,
                  chain: undefined,
                  replacement: undefined,
                })
              }
            />
            {e.label}
          </label>
        ))}
      {path.map((node, i) => {
        const changed = new Set(path.slice(0, i + 1).map((n) => n.choice));
        const onward = node.then
          .map((k) => byKey.get(k))
          .filter(
            (n): n is Exchange =>
              n !== undefined &&
              !changed.has(n.choice) &&
              completes(byKey, n, changed),
          );
        const before = (value.chain ?? []).slice(0, i);
        const last = i === path.length - 1;
        return (
          <fieldset key={node.key}>
            <legend>Then choose a new skill in place of {node.label}</legend>
            {node.replacements.map((r) => (
              <label key={r.key}>
                <input
                  type="radio"
                  name={`${name}-step-${i}`}
                  checked={last && value.replacement === r.key}
                  onChange={() =>
                    onChange({ ...value, chain: before, replacement: r.key })
                  }
                />
                {r.label}
              </label>
            ))}
            {onward.length > 0 && (
              <p>Or move another choice&apos;s skill into {node.choice}:</p>
            )}
            {onward.map((n) => (
              <label key={n.key}>
                <input
                  type="radio"
                  name={`${name}-step-${i}`}
                  checked={value.chain?.[i] === n.key}
                  onChange={() =>
                    onChange({
                      ...value,
                      chain: [...before, n.key],
                      replacement: undefined,
                    })
                  }
                />
                Move {n.label}
              </label>
            ))}
          </fieldset>
        );
      })}
    </fieldset>
  );
}

type Domain = NonNullable<RpgSheetView["grant_specialize"]>[number];

// Whether `p` answers the fallback with what was offered: forgone, or one of
// the offered domains.
function offeredFallback(domains: Domain[], p: LevelPick): boolean {
  return (
    !!p.forgo ||
    domains.some((d) => d.skill === p.specialize && d.domain === p.domain)
  );
}

// Primal Knowledge with no new skill and no exchange (Owner ruling C): one of
// the narrower domains offered, or forgoing the choice. The GameMaster grants
// its deeper knowledge in play; no number on the sheet changes.
function FallbackPicker({
  name,
  domains,
  value,
  onChange,
}: {
  name: string;
  domains: Domain[];
  value: LevelPick;
  onChange: (next: LevelPick) => void;
}) {
  const answer = (next: LevelPick) =>
    onChange({
      ...value,
      specialize: undefined,
      domain: undefined,
      forgo: undefined,
      ...next,
    });
  return (
    <fieldset>
      <legend>
        Primal Knowledge has no new skill to give this character. Choose a
        narrower specialty within a skill you already know, or forgo the choice.
        The GameMaster grants deeper knowledge of a specialty in play; checks
        use the usual skill modifier
      </legend>
      {domains.map((d) => (
        <label key={`${d.skill}/${d.domain}`}>
          <input
            type="radio"
            name={`${name}-specialize`}
            checked={value.specialize === d.skill && value.domain === d.domain}
            onChange={() => answer({ specialize: d.skill, domain: d.domain })}
          />
          {d.domain} ({className(d.skill)})
        </label>
      ))}
      <label>
        <input
          type="radio"
          name={`${name}-specialize`}
          checked={!!value.forgo}
          onChange={() => answer({ forgo: true })}
        />
        Forgo this choice
      </label>
    </fieldset>
  );
}

function pickFields(p: LevelPick) {
  const chain = p.chain ?? [];
  return {
    ...(p.subclass ? { subclass: p.subclass } : {}),
    ...(p.primal_knowledge ? { primal_knowledge: p.primal_knowledge } : {}),
    ...(p.relinquish && p.replacement
      ? {
          exchange: {
            relinquish: p.relinquish,
            ...(chain.length > 0 ? { chain } : {}),
            replacement: p.replacement,
          },
        }
      : {}),
    ...(p.forgo
      ? { specialization: { forgo: true } }
      : p.specialize && p.domain
        ? {
            specialization: {
              skill: p.specialize,
              domain: p.domain,
              forgo: false,
            },
          }
        : {}),
    ...(p.primal_strength?.length
      ? { primal_strength: p.primal_strength }
      : {}),
    ...(p.heroic_reroll
      ? { heroic_inspiration_hidden_reroll: "reroll_natural_1" as const }
      : {}),
    ...(p.decline_warrior
      ? { heroic_warrior_hidden_turn: "decline" as const }
      : {}),
    ...(p.use_metabolism
      ? { uncanny_metabolism_hidden_initiative: "use" as const }
      : {}),
    ...(p.spend_tactical
      ? { tactical_mind_hidden_fail: "spend" as const }
      : {}),
    ...(p.fighting_style ? { fighting_style: p.fighting_style } : {}),
    ...(p.choose?.length ? { choose: p.choose } : {}),
  };
}

function skillName(skill: string): string {
  return skill.charAt(0).toUpperCase() + skill.slice(1).replace(/_/g, " ");
}

// Primal Knowledge's standing hidden-check preference: one checkbox per skill
// the option offers. A hidden check never asks; it uses what is set here.
export function StrengthPicker({
  name,
  options,
  value,
  onChange,
  disabled,
}: {
  name: string;
  options: string[];
  value: string[];
  onChange: (next: string[]) => void;
  disabled: boolean;
}) {
  return (
    <fieldset className="rpg-primal-strength">
      <legend>
        Hidden checks while raging (Primal Knowledge): use Strength instead of
        the usual ability for
      </legend>
      {options.map((skill) => (
        <label key={skill}>
          <input
            type="checkbox"
            name={`${name}-${skill}`}
            checked={value.includes(skill)}
            disabled={disabled}
            onChange={(e) =>
              onChange(
                e.target.checked
                  ? options.filter((s) => s === skill || value.includes(s))
                  : value.filter((s) => s !== skill),
              )
            }
          />
          {skillName(skill)}
        </label>
      ))}
    </fieldset>
  );
}

function className(recordKey: string): string {
  const name = recordKey.split(".").pop() ?? recordKey;
  return name.charAt(0).toUpperCase() + name.slice(1).replace(/_/g, " ");
}

function faces(die: string): number {
  return Number(die.slice(1));
}

function change(label: string, from: number, to: number): string {
  return from === to
    ? `${label} stays ${from}.`
    : `${label}: ${from} becomes ${to}.`;
}

export default function RpgSheetPanel({
  storyId,
  refreshKey,
  disabled,
  onSheetChanged,
  onCorrectionHeld,
}: {
  storyId: string;
  // Re-read whenever play may have moved the sheet (a delivered turn).
  refreshKey: unknown;
  disabled: boolean;
  onSheetChanged: () => void;
  // Whether the shown sheet has a correction waiting for the GameMaster, so
  // the play view can make the next Turn a correction-only one.
  onCorrectionHeld?: (held: boolean) => void;
}) {
  const [view, setView] = useState<RpgSheetView | null>(null);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  // The class picked for each level of a sheet recording no order ("": none).
  const [orderDraft, setOrderDraft] = useState<string[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [removing, setRemoving] = useState<string[]>([]);
  const [review, setReview] = useState<Review | null>(null);
  const [methods, setMethods] = useState<Record<string, Method>>({});
  // The Weapon Mastery kinds picked per offer, sent with its review.
  const [masteries, setMasteries] = useState<Record<string, string[]>>({});
  const [levelPicks, setLevelPicks] = useState<Record<string, LevelPick>>({});
  // The exchange picked in the repair form (grant_exchanges), by its keys.
  const [exchange, setExchange] = useState<LevelPick>({});
  // Hidden-roll preferences for picked feats; none set keeps the default.
  const [featPrefs, setFeatPrefs] = useState<RpgFeatPreferences>({});
  const [gainReview, setGainReview] = useState<GainReview | null>(null);
  const [dieResult, setDieResult] = useState("");
  // The standing hidden-check preference being edited, with the revision it
  // was started on; null: as stored.
  const [strength, setStrength] = useState<StrengthDraft | null>(null);
  // The base Armor Class choice being edited, likewise.
  const [baseAc, setBaseAc] = useState<BaseAcDraft | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const held = view?.correction_held ?? false;
  useEffect(() => onCorrectionHeld?.(held), [held, onCorrectionHeld]);

  function show(next: RpgSheetView) {
    setView(next);
    // A review belongs to the revision it was made against.
    setReview((r) => (r && r.revision === next.sheet_revision ? r : null));
    setGainReview((r) => (r && r.revision === next.sheet_revision ? r : null));
    // So is a preference draft: another tab's change is shown, not overwritten.
    setStrength((s) => (s && s.revision === next.sheet_revision ? s : null));
    setBaseAc((b) => (b && b.revision === next.sheet_revision ? b : null));
  }

  useEffect(() => {
    api
      .getRpgSheet(storyId)
      .then((next) => {
        setError(null);
        show(next);
      })
      .catch((err) => {
        // A sheet that cannot be read is not shown as if it were current.
        setView(null);
        setReview(null);
        // No accepted character yet: there is no sheet to say anything about.
        const none =
          err instanceof ApiRequestError &&
          err.apiError.error_code === "setup_required";
        setError(
          none
            ? null
            : err instanceof Error
              ? err.message
              : "Could not load sheet.",
        );
      });
  }, [storyId, refreshKey]);

  // A held face lives only as long as its request: once a read shows the
  // request consumed or replaced, it is released.
  useEffect(() => {
    if (view) localStorageState.releaseDieFace(storyId, view.die_request);
  }, [storyId, view]);

  // keepReviews: a failed die send is not the reviews' own refusal, so a
  // repair review stays unless the re-read shows its revision has moved.
  function refused(err: unknown, keepReviews = false) {
    const problems =
      err instanceof ApiRequestError
        ? err.apiError.detail?.problems
        : undefined;
    setError(
      (err instanceof Error ? err.message : "The sheet was not changed.") +
        (problems ? ` (${problems})` : ""),
    );
    if (!keepReviews) {
      setReview(null);
      setGainReview(null);
    }
    // The displayed revision may be stale: re-read the authoritative view.
    api
      .getRpgSheet(storyId)
      .then(show)
      .catch(() => undefined);
  }

  if (view === null) {
    return error ? (
      <p className="rpg-sheet-error" role="alert">
        {error}
      </p>
    ) : null;
  }

  const dieAsks = view.asks.filter((a) => a.die !== null);
  const evidence: RpgSheetEvidence[] | null =
    view.asks.length === 0
      ? null
      : view.asks.map((ask) => {
          const draft = drafts[ask.level];
          if (ask.die === null) return { method: "level_1" };
          return draft?.method === "rolled"
            ? { method: "rolled", roll: Number(draft.roll) }
            : { method: "fixed" };
        });
  const complete = dieAsks.every((ask) => {
    const draft = drafts[ask.level];
    if (draft?.method === "fixed") return ask.fixed_allowed;
    if (draft?.method !== "rolled") return false;
    const roll = Number(draft.roll);
    return (
      Number.isInteger(roll) && roll >= 1 && roll <= faces(ask.die as string)
    );
  });

  const choices = view.grant_choices ?? [];
  const findings = view.grant_findings ?? [];
  // Each choice is taken whole or not at all (the server refuses a part).
  const picksWhole = choices.every((c) => {
    const n = c.options.filter((o) => picked.includes(o.key)).length;
    return n === 0 || n === c.remaining;
  });
  const exchanges = view.grant_exchanges ?? [];
  const specialize = view.grant_specialize ?? null;
  // Only an exchange the current view still offers, picked whole; or, when
  // it offers the fallback, an offered domain or forgoing. Never both.
  const offeredExchange: LevelPick = offeredChain(exchanges, exchange)
    ? {
        relinquish: exchange.relinquish,
        chain: exchange.chain,
        replacement: exchange.replacement,
      }
    : specialize !== null && offeredFallback(specialize, exchange)
      ? exchange.forgo
        ? { forgo: true }
        : { specialize: exchange.specialize, domain: exchange.domain }
      : {};
  const grantEdits =
    picked.length > 0 ||
    removing.length > 0 ||
    offeredExchange.relinquish !== undefined ||
    !!offeredExchange.forgo ||
    offeredExchange.domain !== undefined;
  // Feats picked in an offered choice whose pick carries a hidden-roll
  // preference; only theirs are shown and sent (unset: the default).
  const pickedOptions = choices
    .flatMap((c) => c.options.map((o) => o.key))
    .filter((k) => picked.includes(k));
  const prefFeats = (view.feat_preference_offers ?? []).filter((feat) =>
    pickedOptions.some((k) => k.endsWith(feat)),
  );
  const sentPrefs: RpgFeatPreferences = {
    ...(prefFeats.includes("feats.alert") && featPrefs.alert_hidden_initiative
      ? { alert_hidden_initiative: featPrefs.alert_hidden_initiative }
      : {}),
    ...(prefFeats.includes("feats.savage_attacker") &&
    featPrefs.savage_attacker_hidden_hit
      ? { savage_attacker_hidden_hit: featPrefs.savage_attacker_hidden_hit }
      : {}),
  };
  const grantRepair = (view.proposal?.grants ?? []).length > 0;
  const grantForm =
    choices.length > 0 ||
    findings.length > 0 ||
    exchanges.length > 0 ||
    specialize !== null ||
    grantRepair;

  function toggle(list: string[], key: string, on: boolean): string[] {
    return on ? [...list, key] : list.filter((k) => k !== key);
  }

  // The level order asked for (a multiclass sheet recording none): each
  // level's class, offered only while that class has levels left to place.
  const orderAsk = view.level_order_ask ?? [];
  // One class has one possible order: shown filled in, sent on review.
  const sole = orderAsk.length === 1 ? orderAsk[0]?.class_record_key : "";
  const order = Array.from(
    { length: orderAsk.reduce((n, a) => n + a.levels, 0) },
    (_, i) => orderDraft[i] ?? sole ?? "",
  );
  const placed = (key: string) => order.filter((k) => k === key).length;
  const orderComplete =
    orderAsk.length > 0 &&
    orderAsk.every((a) => placed(a.class_record_key) === a.levels);

  // Picks, removals, an exchange and an order are sent only when there are some.
  function edits(
    choose: string[],
    remove: string[],
    swap: LevelPick,
    levelOrder?: string[],
  ) {
    return {
      ...(choose.length > 0 ? { choose } : {}),
      ...(remove.length > 0 ? { remove } : {}),
      ...pickFields(swap),
      ...(levelOrder ? { level_order: levelOrder } : {}),
    };
  }

  async function preview(
    sent: RpgSheetEvidence[] | null,
    choose: string[] = [],
    remove: string[] = [],
    swap: LevelPick = {},
    levelOrder?: string[],
    prefs: RpgFeatPreferences = {},
  ) {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.repairRpgSheet(storyId, {
        expected_sheet_revision: view.sheet_revision,
        hit_point_evidence: sent,
        ...edits(choose, remove, swap, levelOrder),
        ...prefs,
        confirm: false,
      });
      setView(next);
      if (next.proposal) {
        setReview({
          revision: next.sheet_revision,
          evidence: sent,
          choose,
          remove,
          exchange: swap,
          order: levelOrder,
          prefs,
          proposal: next.proposal,
        });
      }
    } catch (err) {
      refused(err);
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (review === null || busy) return;
    setBusy(true);
    setError(null);
    try {
      const next = await api.repairRpgSheet(storyId, {
        expected_sheet_revision: review.revision,
        hit_point_evidence: review.evidence,
        ...edits(review.choose, review.remove, review.exchange, review.order),
        ...review.prefs,
        confirm: true,
      });
      setReview(null);
      setDrafts({});
      setOrderDraft([]);
      setPicked([]);
      setRemoving([]);
      setExchange({});
      setFeatPrefs({});
      // The response's proposal is the one just applied, not one to offer.
      setView({ ...next, proposal: null });
      if (next.correction_held) {
        // Nothing on the sheet moved: the GameMaster settles it in a turn.
        setNotice("Sent to the GameMaster. Nothing on the sheet has changed.");
      } else {
        setNotice("Sheet repaired and saved.");
        onSheetChanged();
      }
    } catch (err) {
      refused(err);
    } finally {
      setBusy(false);
    }
  }

  // A preview rolls nothing. On confirmation the server rolls, or (player's
  // dice) stores the request the player's result is then sent against.
  async function previewLevel(
    classKey: string,
    method: Method,
    rolledBy: RolledBy,
    weaponMastery: string[],
    picks: LevelPick,
  ) {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.advanceRpgSheet(storyId, {
        expected_sheet_revision: view.sheet_revision,
        class_record_key: classKey,
        method,
        confirm: false,
        ...(weaponMastery.length ? { weapon_mastery: weaponMastery } : {}),
        ...pickFields(picks),
      });
      setView(next);
      if (next.level_gain) {
        setGainReview({
          revision: next.sheet_revision,
          class_record_key: classKey,
          method,
          rolledBy,
          weaponMastery,
          picks,
          gain: next.level_gain,
        });
      }
    } catch (err) {
      refused(err);
    } finally {
      setBusy(false);
    }
  }

  async function confirmLevel() {
    if (gainReview === null || busy) return;
    setBusy(true);
    setError(null);
    try {
      const next = await api.advanceRpgSheet(storyId, {
        expected_sheet_revision: gainReview.revision,
        class_record_key: gainReview.class_record_key,
        method: gainReview.method,
        confirm: true,
        ...(gainReview.weaponMastery.length
          ? { weapon_mastery: gainReview.weaponMastery }
          : {}),
        ...pickFields(gainReview.picks),
      });
      setGainReview(null);
      setMethods({});
      setMasteries({});
      setLevelPicks({});
      setView(next);
      if (next.die_request) {
        // player_rolls: the request is stored; the level waits for the die.
        setNotice(`Roll your ${next.die_request.die} and send the result.`);
        return;
      }
      gained(next);
    } catch (err) {
      refused(err);
    } finally {
      setBusy(false);
    }
  }

  // Between checks only: while a roll or turn is in progress the server
  // refuses it with the same answer every sheet change gets.
  async function saveStrength(draft: StrengthDraft) {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.setRpgPrimalPreference(storyId, {
        expected_sheet_revision: draft.revision,
        primal_strength: draft.skills,
      });
      setStrength(null);
      show(updated);
      setNotice("Hidden-check preference saved.");
    } catch (err) {
      setStrength(null);
      refused(err, true);
    } finally {
      setBusy(false);
    }
  }

  // Heroic Inspiration's hidden-roll preference, offered once the GameMaster
  // has given it; between rolls only, like every sheet change.
  async function saveHeroicPreference(reroll: boolean) {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.setRpgHeroicInspirationPreference(storyId, {
        expected_sheet_revision: view.sheet_revision,
        heroic_inspiration_hidden_reroll: reroll ? "reroll_natural_1" : null,
      });
      show(updated);
      setNotice("Hidden-roll preference saved.");
    } catch (err) {
      refused(err, true);
    } finally {
      setBusy(false);
    }
  }

  // Between rolls only, like the preference; an attack never asks for it.
  async function saveBaseAc(draft: BaseAcDraft) {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.setRpgBaseArmorClass(storyId, {
        expected_sheet_revision: draft.revision,
        base_armor_class: draft.choice,
      });
      setBaseAc(null);
      show(updated);
      setNotice("Base Armor Class saved.");
    } catch (err) {
      setBaseAc(null);
      refused(err, true);
    } finally {
      setBusy(false);
    }
  }

  function gained(next: RpgSheetView) {
    const gain = next.level_gain;
    setNotice(
      gain
        ? `Level ${gain.level} gained.` +
            (gain.roll !== null ? ` The die rolled ${gain.roll}.` : "") +
            ` Hit Point maximum is now ${gain.maximum_to}.`
        : "Level gained.",
    );
    onSheetChanged();
  }

  // The player's own die against the stored request: sent once; the server
  // checks the face and refuses a second result for the same level.
  async function sendDie(roll: number) {
    const request = view?.die_request;
    if (view == null || request == null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.advanceRpgSheet(storyId, {
        expected_sheet_revision: view.sheet_revision,
        class_record_key: request.class_record_key,
        method: "rolled",
        confirm: true,
        roll,
      });
      setDieResult("");
      setView(next);
      gained(next);
    } catch (err) {
      refused(err, true);
    } finally {
      setBusy(false);
    }
  }

  // One digital face per request: a failed send is retried with the same
  // face, never a fresh draw, even after a reload of this tab. The face is
  // kept (session storage) against the stored request's event id, so a
  // re-read showing another request, however alike, never sends a face drawn
  // for an earlier one. A face that cannot be kept is discarded unseen and
  // the player rolls a physical die.
  function rollDigital(request: DieRequest) {
    const kept = localStorageState.getDieFace(storyId, request);
    if (kept !== null) {
      void sendDie(kept);
      return;
    }
    const source = browserRandomSource();
    if (!source) {
      setError(
        "Secure browser randomness is unavailable. Enter the face you rolled instead.",
      );
      return;
    }
    const face = drawFace(source, faces(request.die));
    if (!localStorageState.setDieFace(storyId, request, face)) {
      setError(
        "This browser cannot keep a digital roll safe to retry. Enter the face you rolled with a physical die instead.",
      );
      return;
    }
    void sendDie(face);
  }

  const locked = disabled || busy;
  const request = view.die_request ?? null;
  const heldFace = request
    ? localStorageState.getDieFace(storyId, request)
    : null;
  return (
    <section className="rpg-sheet" aria-label="Character sheet">
      <h3>Sheet</h3>
      <p>
        Level {view.level}
        {view.experience_points !== null &&
          `, ${view.experience_points} Experience Points`}
      </p>

      {view.next_level_at != null && (
        <p>
          Level {view.level + 1} at {view.next_level_at} Experience Points.
        </p>
      )}

      <h4>Level up</h4>
      {request ? (
        <div className="rpg-sheet-review">
          <p>
            Level {request.level}: {className(request.class_record_key)} level{" "}
            {request.class_level}. Your {request.die} roll is requested; the Hit
            Point maximum rises by it, plus your Constitution modifier (at least
            1).
            {request.weapon_mastery?.length
              ? ` Weapon Mastery: ${request.weapon_mastery.map(className).join(", ")}.`
              : ""}
          </p>
          {(request.grants ?? []).length > 0 && (
            <ul>
              {(request.grants ?? []).map((g) => (
                <li key={g}>{g}</li>
              ))}
            </ul>
          )}
          <button
            type="button"
            disabled={locked}
            onClick={() => rollDigital(request)}
          >
            {heldFace === null
              ? `Roll ${request.die}`
              : `Send the ${heldFace} rolled again`}
          </button>
          {heldFace === null && (
            <>
              <label>
                Or the face you rolled with a physical {request.die}
                <input
                  type="number"
                  min={1}
                  max={faces(request.die)}
                  value={dieResult}
                  disabled={locked}
                  onChange={(e) => setDieResult(e.target.value)}
                />
              </label>
              <button
                type="button"
                disabled={locked || dieResult === ""}
                onClick={() => void sendDie(Number(dieResult))}
              >
                Send result
              </button>
            </>
          )}
        </div>
      ) : gainReview ? (
        <div className="rpg-sheet-review">
          <p>
            Level {gainReview.gain.level}:{" "}
            {className(gainReview.class_record_key)} level{" "}
            {gainReview.gain.class_level}.{" "}
            {gainReview.gain.maximum_to === null
              ? `Hit Point maximum ${gainReview.gain.maximum_from} rises by ${
                  gainReview.rolledBy === "player"
                    ? "the die you roll after confirming"
                    : "the die the server rolls when you confirm"
                }, plus your Constitution modifier (at least 1).`
              : change(
                  "Hit Point maximum",
                  gainReview.gain.maximum_from,
                  gainReview.gain.maximum_to,
                )}{" "}
            Current Hit Points stay {gainReview.gain.current_hp}.
            {gainReview.weaponMastery.length > 0 &&
              ` Weapon Mastery: ${gainReview.weaponMastery.map(className).join(", ")}.`}
          </p>
          {(gainReview.gain.grants ?? []).length > 0 && (
            <ul>
              {(gainReview.gain.grants ?? []).map((g) => (
                <li key={g}>{g}</li>
              ))}
            </ul>
          )}
          <p>
            {gainReview.rolledBy === "player" && gainReview.method === "rolled"
              ? "Once confirmed, the roll is requested and the method cannot be changed."
              : "Once saved, the level cannot be undone."}
          </p>
          <button type="button" disabled={locked} onClick={confirmLevel}>
            Confirm level
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => setGainReview(null)}
          >
            Back
          </button>
        </div>
      ) : view.advancement_available ? (
        <>
          {view.reached_level != null &&
            view.reached_level > view.level + 1 && (
              <p>
                Experience Points reach level {view.reached_level}. Levels are
                gained one at a time.
              </p>
            )}
          {(view.offers ?? []).map((offer) => {
            const label = `${className(offer.class_record_key)} level ${offer.class_level}`;
            if (offer.refusal) {
              return (
                <p key={offer.class_record_key}>
                  {label}: {offer.refusal}
                </p>
              );
            }
            const method =
              methods[offer.class_record_key] ??
              (offer.fixed_allowed ? "fixed" : "rolled");
            const pick = (next: Method) =>
              setMethods((m) => ({ ...m, [offer.class_record_key]: next }));
            const wanted = offer.weapon_mastery_count ?? 0;
            const chosen = masteries[offer.class_record_key] ?? [];
            const toggle = (kind: string) =>
              setMasteries((m) => ({
                ...m,
                [offer.class_record_key]: chosen.includes(kind)
                  ? chosen.filter((k) => k !== kind)
                  : [...chosen, kind],
              }));
            const subclasses = offer.subclass_options ?? [];
            const primal = offer.primal_knowledge_options ?? [];
            const offeredExchanges = offer.primal_knowledge_exchanges ?? [];
            const fallback = !!offer.primal_knowledge_fallback;
            const domains = offer.primal_knowledge_specialize ?? [];
            const levelPick = levelPicks[offer.class_record_key] ?? {};
            const setPick = (next: LevelPick) =>
              setLevelPicks((p) => ({ ...p, [offer.class_record_key]: next }));
            const gainChoices = offer.gain_choices ?? [];
            const gainPicks = levelPick.choose ?? [];
            const madeIn = (c: (typeof gainChoices)[number]) =>
              gainPicks.filter((k) => c.options.some((o) => o.key === k));
            const toggleGain = (key: string) =>
              setPick({
                ...levelPick,
                choose: gainPicks.includes(key)
                  ? gainPicks.filter((k) => k !== key)
                  : [...gainPicks, key],
              });
            // Every choice this level asks for is made before it is reviewed.
            const picksMade =
              gainChoices.every((c) => madeIn(c).length === c.remaining) &&
              (subclasses.length === 0 || !!levelPick.subclass) &&
              (primal.length === 0 || !!levelPick.primal_knowledge) &&
              (offeredExchanges.length === 0 ||
                offeredChain(offeredExchanges, levelPick)) &&
              (!fallback || offeredFallback(domains, levelPick));
            return (
              <fieldset key={offer.class_record_key} disabled={locked}>
                <legend>{label}</legend>
                {offer.fixed_allowed && (
                  <label>
                    <input
                      type="radio"
                      name={`level-${offer.class_record_key}`}
                      checked={method === "fixed"}
                      onChange={() => pick("fixed")}
                    />
                    Fixed value
                  </label>
                )}
                <label>
                  <input
                    type="radio"
                    name={`level-${offer.class_record_key}`}
                    checked={method === "rolled"}
                    onChange={() => pick("rolled")}
                  />
                  Roll {offer.die}
                  {offer.rolled_by === "player" && " yourself"}
                </label>
                {wanted > 0 && (
                  <fieldset>
                    <legend>
                      Weapon Mastery: choose {wanted} kinds of weapon
                    </legend>
                    {(offer.weapon_mastery_options ?? []).map((kind) => (
                      <label key={kind}>
                        <input
                          type="checkbox"
                          checked={chosen.includes(kind)}
                          disabled={
                            !chosen.includes(kind) && chosen.length >= wanted
                          }
                          onChange={() => toggle(kind)}
                        />
                        {className(kind)}
                      </label>
                    ))}
                  </fieldset>
                )}
                {gainChoices.map((c) => {
                  const made = madeIn(c);
                  return (
                    <fieldset key={c.source}>
                      <legend>
                        {c.source}: choose {c.remaining} {c.kind} with this
                        level
                      </legend>
                      {c.options.map((o) => (
                        <label key={o.key}>
                          <input
                            type="checkbox"
                            checked={made.includes(o.key)}
                            disabled={
                              !made.includes(o.key) &&
                              made.length >= c.remaining
                            }
                            onChange={() => toggleGain(o.key)}
                          />
                          {o.label}
                        </label>
                      ))}
                    </fieldset>
                  );
                })}
                {subclasses.length > 0 && (
                  <fieldset>
                    <legend>Choose a subclass</legend>
                    {subclasses.map((key) => (
                      <label key={key}>
                        <input
                          type="radio"
                          name={`subclass-${offer.class_record_key}`}
                          checked={levelPick.subclass === key}
                          onChange={() =>
                            setPick({ ...levelPick, subclass: key })
                          }
                        />
                        {className(key)}
                      </label>
                    ))}
                  </fieldset>
                )}
                {primal.length > 0 && (
                  <fieldset>
                    <legend>
                      Primal Knowledge: choose a skill you are not yet
                      proficient in
                    </legend>
                    {primal.map((o) => (
                      <label key={o.key}>
                        <input
                          type="radio"
                          name={`primal-${offer.class_record_key}`}
                          checked={levelPick.primal_knowledge === o.key}
                          onChange={() =>
                            setPick({ ...levelPick, primal_knowledge: o.key })
                          }
                        />
                        {o.label}
                      </label>
                    ))}
                  </fieldset>
                )}
                {offeredExchanges.length > 0 && (
                  <ExchangePicker
                    name={`level-${offer.class_record_key}`}
                    exchanges={offeredExchanges}
                    value={levelPick}
                    onChange={setPick}
                  />
                )}
                {fallback && (
                  <FallbackPicker
                    name={`level-${offer.class_record_key}`}
                    domains={domains}
                    value={levelPick}
                    onChange={setPick}
                  />
                )}
                {(offer.primal_strength_options ?? []).length > 0 && (
                  <StrengthPicker
                    name={`level-strength-${offer.class_record_key}`}
                    options={offer.primal_strength_options ?? []}
                    value={levelPick.primal_strength ?? []}
                    onChange={(next) =>
                      setPick({ ...levelPick, primal_strength: next })
                    }
                    disabled={locked}
                  />
                )}
                {(offer.fighting_style_options ?? []).length > 0 && (
                  <fieldset className="rpg-fighting-style">
                    <legend>
                      {offer.fighting_style_replacing
                        ? `Fighting Style: keep ${className(offer.fighting_style_replacing)} or replace it`
                        : "Fighting Style: choose a feat now, or later on the sheet"}
                    </legend>
                    <label>
                      <input
                        type="radio"
                        name={`level-style-${offer.class_record_key}`}
                        checked={!levelPick.fighting_style}
                        onChange={() =>
                          setPick({ ...levelPick, fighting_style: undefined })
                        }
                      />
                      {offer.fighting_style_replacing
                        ? `Keep ${className(offer.fighting_style_replacing)}`
                        : "Choose later"}
                    </label>
                    {(offer.fighting_style_options ?? []).map((feat) => (
                      <label key={feat}>
                        <input
                          type="radio"
                          name={`level-style-${offer.class_record_key}`}
                          checked={levelPick.fighting_style === feat}
                          onChange={() =>
                            setPick({ ...levelPick, fighting_style: feat })
                          }
                        />
                        {className(feat)}
                      </label>
                    ))}
                  </fieldset>
                )}
                {offer.heroic_inspiration_preference_offered && (
                  <fieldset className="rpg-heroic-inspiration">
                    <legend>
                      Heroic Warrior: when a hidden D20 Test rolls a natural 1
                      while you have Heroic Inspiration
                    </legend>
                    <label>
                      <input
                        type="radio"
                        name={`level-heroic-${offer.class_record_key}`}
                        checked={!levelPick.heroic_reroll}
                        onChange={() =>
                          setPick({ ...levelPick, heroic_reroll: false })
                        }
                      />
                      Save it
                    </label>
                    <label>
                      <input
                        type="radio"
                        name={`level-heroic-${offer.class_record_key}`}
                        checked={!!levelPick.heroic_reroll}
                        onChange={() =>
                          setPick({ ...levelPick, heroic_reroll: true })
                        }
                      />
                      Spend it to reroll the 1
                    </label>
                  </fieldset>
                )}
                {offer.heroic_warrior_preference_offered && (
                  <fieldset className="rpg-heroic-warrior">
                    <legend>
                      Heroic Warrior: when a hidden turn begins without Heroic
                      Inspiration
                    </legend>
                    <label>
                      <input
                        type="radio"
                        name={`level-warrior-${offer.class_record_key}`}
                        checked={!levelPick.decline_warrior}
                        onChange={() =>
                          setPick({ ...levelPick, decline_warrior: false })
                        }
                      />
                      Gain Heroic Inspiration
                    </label>
                    <label>
                      <input
                        type="radio"
                        name={`level-warrior-${offer.class_record_key}`}
                        checked={!!levelPick.decline_warrior}
                        onChange={() =>
                          setPick({ ...levelPick, decline_warrior: true })
                        }
                      />
                      Start the turn without it
                    </label>
                  </fieldset>
                )}
                {offer.uncanny_metabolism_preference_offered && (
                  <fieldset className="rpg-uncanny-metabolism">
                    <legend>
                      Uncanny Metabolism: when you roll hidden Initiative
                    </legend>
                    <label>
                      <input
                        type="radio"
                        name={`level-metabolism-${offer.class_record_key}`}
                        checked={!levelPick.use_metabolism}
                        onChange={() =>
                          setPick({ ...levelPick, use_metabolism: false })
                        }
                      />
                      Save it for later
                    </label>
                    <label>
                      <input
                        type="radio"
                        name={`level-metabolism-${offer.class_record_key}`}
                        checked={!!levelPick.use_metabolism}
                        onChange={() =>
                          setPick({ ...levelPick, use_metabolism: true })
                        }
                      />
                      Use it whenever it regains anything
                    </label>
                  </fieldset>
                )}
                {offer.tactical_mind_preference_offered && (
                  <fieldset className="rpg-tactical-mind">
                    <legend>
                      Tactical Mind: when a hidden ability check fails
                    </legend>
                    <label>
                      <input
                        type="radio"
                        name={`level-tactical-${offer.class_record_key}`}
                        checked={!levelPick.spend_tactical}
                        onChange={() =>
                          setPick({ ...levelPick, spend_tactical: false })
                        }
                      />
                      Keep Second Wind
                    </label>
                    <label>
                      <input
                        type="radio"
                        name={`level-tactical-${offer.class_record_key}`}
                        checked={!!levelPick.spend_tactical}
                        onChange={() =>
                          setPick({ ...levelPick, spend_tactical: true })
                        }
                      />
                      Spend a Second Wind use to add 1d10
                    </label>
                  </fieldset>
                )}
                <button
                  type="button"
                  disabled={chosen.length !== wanted || !picksMade}
                  onClick={() =>
                    void previewLevel(
                      offer.class_record_key,
                      method,
                      offer.rolled_by,
                      chosen,
                      levelPick,
                    )
                  }
                >
                  Review {label}
                </button>
              </fieldset>
            );
          })}
        </>
      ) : (
        <>
          <p>Not available yet.</p>
          <ul>
            {view.advancement_blockers.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </>
      )}

      <h4>Hit Point maximum</h4>
      {view.problems.length === 0 ? (
        <p>
          {view.maximum_hp} matches this character&apos;s build under the
          story&apos;s rules.
        </p>
      ) : (
        <ul>
          {view.problems.map((problem) => (
            <li key={`${problem.path}:${problem.detail}`}>{problem.detail}</li>
          ))}
        </ul>
      )}

      {((view.grant_problems ?? []).length > 0 ||
        (view.grant_overlaps ?? []).length > 0) && (
        <>
          <h4>Recorded grants to check</h4>
          <ul>
            {(view.grant_problems ?? []).map((problem) => (
              <li key={`${problem.path}:${problem.detail}`}>
                {problem.detail}
              </li>
            ))}
          </ul>
          {(view.grant_overlaps ?? []).length > 0 && (
            <ul className="rpg-sheet-overlaps">
              {(view.grant_overlaps ?? []).map((o) => (
                <li key={o}>{o}</li>
              ))}
            </ul>
          )}
        </>
      )}

      {(view.grant_specializations ?? []).length > 0 && (
        <ul className="rpg-sheet-specializations">
          {(view.grant_specializations ?? []).map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      )}

      {(view.languages ?? []).length > 0 && (
        <p className="rpg-sheet-languages">
          Languages: {(view.languages ?? []).join("; ")}
        </p>
      )}

      {(view.primal_strength_options ?? []).length > 0 && (
        <form
          className="rpg-sheet-primal-strength"
          onSubmit={(e) => {
            e.preventDefault();
            if (strength !== null) void saveStrength(strength);
          }}
        >
          <StrengthPicker
            name="sheet-strength"
            options={view.primal_strength_options ?? []}
            value={strength?.skills ?? view.primal_strength ?? []}
            onChange={(skills) =>
              setStrength({
                revision: strength?.revision ?? view.sheet_revision,
                skills,
              })
            }
            // A change would write a revision, lapsing the held correction.
            disabled={locked || held}
          />
          <button type="submit" disabled={locked || held || strength === null}>
            Save hidden-check preference
          </button>
        </form>
      )}

      {view.heroic_inspiration != null && (
        <p className="rpg-sheet-heroic-inspiration">
          Heroic Inspiration: {view.heroic_inspiration ? "held" : "not held"}
        </p>
      )}

      {view.heroic_inspiration_preference_offered && (
        <fieldset className="rpg-sheet-heroic-preference">
          <legend>
            Heroic Inspiration on hidden rolls (optional; you are never asked
            during a hidden roll)
          </legend>
          <label>
            <input
              type="checkbox"
              checked={
                view.heroic_inspiration_hidden_reroll === "reroll_natural_1"
              }
              // A change would write a revision, lapsing the held correction.
              disabled={locked || held}
              onChange={(e) => void saveHeroicPreference(e.target.checked)}
            />
            Spend Heroic Inspiration to reroll a natural 1 on a hidden D20 Test
            (unchecked: save it)
          </label>
        </fieldset>
      )}

      {(view.base_armor_class_options ?? []).length > 0 && (
        <form
          className="rpg-sheet-base-ac"
          onSubmit={(e) => {
            e.preventDefault();
            if (baseAc !== null) void saveBaseAc(baseAc);
          }}
        >
          <fieldset>
            <legend>
              Base Armor Class (Only One Base AC): the calculation this
              character uses
              {view.base_armor_class ? "" : " (not chosen yet)"}
            </legend>
            {(view.base_armor_class_options ?? []).map((choice) => (
              <label key={choice}>
                <input
                  type="radio"
                  name="sheet-base-ac"
                  value={choice}
                  checked={(baseAc?.choice ?? view.base_armor_class) === choice}
                  // A change would write a revision, lapsing the held correction.
                  disabled={locked || held}
                  onChange={() =>
                    setBaseAc({
                      revision: baseAc?.revision ?? view.sheet_revision,
                      choice,
                    })
                  }
                />
                {BASE_AC_LABELS[choice]}
              </label>
            ))}
          </fieldset>
          <button type="submit" disabled={locked || held || baseAc === null}>
            Save base Armor Class
          </button>
        </form>
      )}

      {!review && grantForm && (
        <form
          className="rpg-sheet-grants"
          onSubmit={(e) => {
            e.preventDefault();
            // Only keys the current view still offers: a re-read may drop some.
            const offered = new Set([
              ...choices.flatMap((c) => c.options.map((o) => o.key)),
              ...findings.filter((f) => f.removable).map((f) => f.key),
            ]);
            void preview(
              null,
              picked.filter((k) => offered.has(k)),
              removing.filter((k) => offered.has(k)),
              offeredExchange,
              undefined,
              sentPrefs,
            );
          }}
        >
          {choices.map((choice) => {
            const chosen = choice.options.filter((o) =>
              picked.includes(o.key),
            ).length;
            // Weapon Mastery picks kinds of weapon; it grants no proficiency.
            const mastery =
              choice.options.length > 0 &&
              choice.options.every((o) => o.key.startsWith("weapon_mastery:"));
            return (
              <fieldset
                key={`${choice.source}:${choice.kind}`}
                disabled={locked}
              >
                <legend>
                  {choice.source}: choose {choice.remaining}{" "}
                  {mastery
                    ? choice.remaining === 1
                      ? "weapon"
                      : "weapons"
                    : choice.kind}
                  {/* Origin, Order role, class cantrip, subclass, subclass
                      preference, feat, feature option and language choices
                      (#231) are not proficiencies. */}
                  {mastery ||
                  choice.options.every((o) =>
                    /^(origin_choice|order_role|class_cantrip|subclass_pick|subclass_preference|fighting_style|feat_legality|feature_option|languages):/.test(
                      o.key,
                    ),
                  )
                    ? ""
                    : " proficiency"}
                </legend>
                {choice.options.map((option) => {
                  const on = picked.includes(option.key);
                  return (
                    <label key={option.key}>
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={!on && chosen >= choice.remaining}
                        onChange={(e) =>
                          setPicked((p) =>
                            toggle(p, option.key, e.target.checked),
                          )
                        }
                      />
                      {option.label}
                      {option.overlap && (
                        <span className="rpg-sheet-warning">
                          {" "}
                          (already given by another source: it counts once)
                        </span>
                      )}
                    </label>
                  );
                })}
              </fieldset>
            );
          })}
          {prefFeats.includes("feats.alert") && (
            <fieldset className="rpg-sheet-alert-swap" disabled={locked}>
              <legend>Alert: when you roll a hidden Initiative</legend>
              <label>
                <input
                  type="radio"
                  name="sheet-alert-swap"
                  checked={!featPrefs.alert_hidden_initiative}
                  onChange={() =>
                    setFeatPrefs((p) => ({
                      ...p,
                      alert_hidden_initiative: undefined,
                    }))
                  }
                />
                Keep your own Initiative
              </label>
              <label>
                <input
                  type="radio"
                  name="sheet-alert-swap"
                  checked={featPrefs.alert_hidden_initiative === "take_higher"}
                  onChange={() =>
                    setFeatPrefs((p) => ({
                      ...p,
                      alert_hidden_initiative: "take_higher",
                    }))
                  }
                />
                Swap to the highest willing ally's Initiative, and agree to any
                swap that raises yours
              </label>
            </fieldset>
          )}
          {prefFeats.includes("feats.savage_attacker") && (
            <fieldset className="rpg-sheet-savage-attacker" disabled={locked}>
              <legend>Savage Attacker: when a hidden weapon attack hits</legend>
              <label>
                <input
                  type="radio"
                  name="sheet-savage-attacker"
                  checked={!featPrefs.savage_attacker_hidden_hit}
                  onChange={() =>
                    setFeatPrefs((p) => ({
                      ...p,
                      savage_attacker_hidden_hit: undefined,
                    }))
                  }
                />
                Do not use it
              </label>
              <label>
                <input
                  type="radio"
                  name="sheet-savage-attacker"
                  checked={featPrefs.savage_attacker_hidden_hit === "use"}
                  onChange={() =>
                    setFeatPrefs((p) => ({
                      ...p,
                      savage_attacker_hidden_hit: "use",
                    }))
                  }
                />
                Roll the damage dice twice and use the higher roll
              </label>
            </fieldset>
          )}
          {findings.map((finding) => (
            <fieldset key={finding.key} disabled={locked}>
              <legend>{finding.label}</legend>
              <p>{finding.problem}</p>
              <p>Evidence needed: {finding.evidence}.</p>
              {finding.removable ? (
                <label>
                  <input
                    type="checkbox"
                    checked={removing.includes(finding.key)}
                    onChange={(e) =>
                      setRemoving((r) =>
                        toggle(r, finding.key, e.target.checked),
                      )
                    }
                  />
                  Remove this from the sheet
                </label>
              ) : (
                <p>It stays on the sheet.</p>
              )}
            </fieldset>
          ))}
          {exchanges.length > 0 && (
            <fieldset disabled={locked}>
              <ExchangePicker
                name="repair"
                exchanges={exchanges}
                value={exchange}
                onChange={setExchange}
              />
            </fieldset>
          )}
          {specialize !== null && (
            <fieldset disabled={locked}>
              <FallbackPicker
                name="repair"
                domains={specialize}
                value={exchange}
                onChange={setExchange}
              />
            </fieldset>
          )}
          {view.grant_fallback_blocked && <p>{view.grant_fallback_blocked}</p>}
          {!picksWhole && (
            <p>Make every pick a choice offers, or none of them.</p>
          )}
          {exchange.relinquish && !offeredExchange.relinquish && (
            <p>
              Finish the exchange: choose a new skill for the last choice that
              changes.
            </p>
          )}
          <button
            type="submit"
            disabled={
              locked ||
              !picksWhole ||
              (exchange.relinquish !== undefined &&
                offeredExchange.relinquish === undefined) ||
              !(grantEdits || grantRepair)
            }
          >
            Review sheet changes
          </button>
        </form>
      )}

      {view.correction_held && (
        <p className="rpg-sheet-held">
          A correction of this sheet is waiting for the GameMaster. Your next
          turn settles only that: send it with &quot;Send turn for the
          GameMaster&apos;s ruling&quot;. Nothing on the sheet changes until
          then.
        </p>
      )}

      {review?.proposal.held ? (
        <div className="rpg-sheet-review">
          <p>
            {change(
              "Hit Point maximum",
              review.proposal.maximum_from,
              review.proposal.maximum_to,
            )}{" "}
            An effect has reduced this character&apos;s maximum by{" "}
            {review.proposal.maximum_reduction}, which would leave the corrected
            maximum with nothing.
          </p>
          <p>
            That is for the GameMaster to settle, not you. On your next turn the
            GameMaster checks whether that effect has ended. If it has, it is
            cleared and the repair is finished. If it still applies, the rules
            decide what follows, and that can be the character&apos;s death. If
            the story does not settle it, nothing changes and you can ask again
            later. You cannot choose or preview the outcome.
          </p>
          {review.evidence && (
            <p>
              Once saved, the recorded Hit Point evidence cannot be changed.
            </p>
          )}
          <button type="button" disabled={locked} onClick={confirm}>
            Send to the GameMaster
          </button>
          <button type="button" disabled={busy} onClick={() => setReview(null)}>
            Back
          </button>
        </div>
      ) : review ? (
        <div className="rpg-sheet-review">
          <p>
            {change(
              "Hit Point maximum",
              review.proposal.maximum_from,
              review.proposal.maximum_to,
            )}{" "}
            {change(
              "Current Hit Points",
              review.proposal.current_from,
              review.proposal.current_to,
            )}{" "}
            {review.proposal.maximum_reduction > 0 &&
              `An effect has reduced this character's maximum by ${
                review.proposal.maximum_reduction
              }, so they can have at most ${
                review.proposal.maximum_to - review.proposal.maximum_reduction
              } Hit Points until it ends. `}
            {(review.proposal.grants ?? []).length === 0 &&
              "Nothing else on the sheet changes."}
          </p>
          {(review.proposal.grants ?? []).length > 0 && (
            <>
              <p>These are put right on the sheet:</p>
              <ul>
                {(review.proposal.grants ?? []).map((g) => (
                  <li key={g}>{g}</li>
                ))}
              </ul>
              <p>Nothing else on the sheet changes.</p>
            </>
          )}
          {(review.proposal.warnings ?? []).length > 0 && (
            <div className="rpg-sheet-warning" role="alert">
              <p>Another source already gives:</p>
              <ul>
                {(review.proposal.warnings ?? []).map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
              <p>
                Both are kept and the proficiency counts once. Confirm to keep
                this pick, or go back and pick another.
              </p>
            </div>
          )}
          {(review.proposal.unrecorded ?? []).length > 0 && (
            <div className="rpg-sheet-warning" role="alert">
              <p>The sheet cannot record these yet:</p>
              <ul>
                {(review.proposal.unrecorded ?? []).map((u) => (
                  <li key={u}>{u}</li>
                ))}
              </ul>
              <p>
                They are not applied in play until the sheet can record them.
              </p>
            </div>
          )}
          {review.evidence && (
            <p>
              Once saved, the recorded Hit Point evidence cannot be changed.
            </p>
          )}
          {review.order && (
            <p>Once saved, the recorded level order cannot be changed.</p>
          )}
          <button type="button" disabled={locked} onClick={confirm}>
            Confirm repair
          </button>
          <button type="button" disabled={busy} onClick={() => setReview(null)}>
            Back
          </button>
        </div>
      ) : orderAsk.length > 0 ? (
        <form
          className="rpg-sheet-order"
          onSubmit={(e) => {
            e.preventDefault();
            void preview(null, [], [], {}, order);
          }}
        >
          {orderAsk.length === 1 ? (
            <p>
              This sheet does not record the order its levels were gained. With
              one class there is only one order; review it to record it before
              gaining a level.
            </p>
          ) : (
            <p>
              This sheet does not record the order this character&apos;s levels
              were gained, which decides the initial class, its level 1
              proficiencies and Hit Points. Choose the class of each level as it
              was played, starting with level 1.
            </p>
          )}
          {order.map((key, i) => (
            <label key={i}>
              Level {i + 1}
              <select
                aria-label={`Level ${i + 1}`}
                value={key}
                disabled={locked}
                onChange={(e) =>
                  setOrderDraft(
                    order.map((k, j) => (j === i ? e.target.value : k)),
                  )
                }
              >
                <option value="">Choose a class</option>
                {orderAsk
                  .filter(
                    (a) =>
                      a.class_record_key === key ||
                      placed(a.class_record_key) < a.levels,
                  )
                  .map((a) => (
                    <option key={a.class_record_key} value={a.class_record_key}>
                      {className(a.class_record_key)}
                    </option>
                  ))}
              </select>
            </label>
          ))}
          <p>
            {orderAsk
              .map(
                (a) =>
                  `${className(a.class_record_key)}: ${placed(a.class_record_key)} of ${a.levels}`,
              )
              .join("; ")}
          </p>
          <button type="submit" disabled={locked || !orderComplete}>
            Review level order
          </button>
        </form>
      ) : view.asks.length > 0 ? (
        <form
          className="rpg-sheet-evidence"
          onSubmit={(e) => {
            e.preventDefault();
            void preview(evidence);
          }}
        >
          <p>Record how each level&apos;s Hit Points were gained.</p>
          {view.asks.map((ask) => {
            const label = `Level ${ask.level} (${className(ask.class_record_key)})`;
            if (ask.die === null) {
              return (
                <p key={ask.level}>
                  {label}: the class&apos;s level 1 amount, set by the rules.
                </p>
              );
            }
            const draft = drafts[ask.level] ?? { method: "", roll: "" };
            const set = (next: Draft) =>
              setDrafts((d) => ({ ...d, [ask.level]: next }));
            return (
              <fieldset key={ask.level} disabled={locked}>
                <legend>{label}</legend>
                {ask.fixed_allowed && (
                  <label>
                    <input
                      type="radio"
                      name={`gain-${ask.level}`}
                      checked={draft.method === "fixed"}
                      onChange={() => set({ method: "fixed", roll: "" })}
                    />
                    Fixed value
                  </label>
                )}
                <label>
                  <input
                    type="radio"
                    name={`gain-${ask.level}`}
                    checked={draft.method === "rolled"}
                    onChange={() => set({ ...draft, method: "rolled" })}
                  />
                  Rolled {ask.die}
                </label>
                {draft.method === "rolled" && (
                  <label>
                    {ask.die} result for level {ask.level}, before modifiers
                    <input
                      type="number"
                      min={1}
                      max={faces(ask.die)}
                      step={1}
                      value={draft.roll}
                      onChange={(e) =>
                        set({ method: "rolled", roll: e.target.value })
                      }
                    />
                  </label>
                )}
              </fieldset>
            );
          })}
          <button type="submit" disabled={locked || !complete}>
            Review repair
          </button>
        </form>
      ) : (
        view.proposal && (
          <button
            type="button"
            disabled={locked}
            onClick={() =>
              setReview({
                revision: view.sheet_revision,
                evidence: null,
                choose: [],
                remove: [],
                exchange: {},
                proposal: view.proposal as Review["proposal"],
              })
            }
          >
            Review repair
          </button>
        )
      )}

      {notice && (
        <p className="rpg-sheet-notice" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="rpg-sheet-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
