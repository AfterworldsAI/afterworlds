import { useEffect, useState } from "react";

import { api, ApiRequestError } from "./api/client";
import type { RpgSheetEvidence, RpgSheetView } from "./api/client";

/**
 * The player's own character sheet in play (CRD Issue 15d, AC2): why no
 * level can be gained yet, and the repair of a Hit Point maximum the bound
 * rules do not support.
 *
 * The server owns every number. This panel sends only the evidence a level
 * lacks (the fixed value, or the die result the player rolled) against the
 * revision it displayed; the server computes the maximum, previews the
 * change, and writes it only on confirmation. A refusal or a sheet that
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
  proposal: NonNullable<RpgSheetView["proposal"]>;
};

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
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const held = view?.correction_held ?? false;
  useEffect(() => onCorrectionHeld?.(held), [held, onCorrectionHeld]);

  function show(next: RpgSheetView) {
    setView(next);
    // A review belongs to the revision it was made against.
    setReview((r) => (r && r.revision === next.sheet_revision ? r : null));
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

  function refused(err: unknown) {
    const problems =
      err instanceof ApiRequestError
        ? err.apiError.detail?.problems
        : undefined;
    setError(
      (err instanceof Error ? err.message : "The sheet was not changed.") +
        (problems ? ` (${problems})` : ""),
    );
    setReview(null);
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

  async function preview() {
    if (view === null || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await api.repairRpgSheet(storyId, {
        expected_sheet_revision: view.sheet_revision,
        hit_point_evidence: evidence,
        confirm: false,
      });
      setView(next);
      if (next.proposal) {
        setReview({
          revision: next.sheet_revision,
          evidence,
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
        confirm: true,
      });
      setReview(null);
      setDrafts({});
      setView(next);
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

  const locked = disabled || busy;
  return (
    <section className="rpg-sheet" aria-label="Character sheet">
      <h3>Sheet</h3>
      <p>
        Level {view.level}
        {view.experience_points !== null &&
          `, ${view.experience_points} Experience Points`}
      </p>

      <h4>Level up</h4>
      {view.advancement_available ? (
        <p>A level can be gained.</p>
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
            Nothing else on the sheet changes.
          </p>
          {review.evidence && (
            <p>
              Once saved, the recorded Hit Point evidence cannot be changed.
            </p>
          )}
          <button type="button" disabled={locked} onClick={confirm}>
            Confirm repair
          </button>
          <button type="button" disabled={busy} onClick={() => setReview(null)}>
            Back
          </button>
        </div>
      ) : view.asks.length > 0 ? (
        <form
          className="rpg-sheet-evidence"
          onSubmit={(e) => {
            e.preventDefault();
            void preview();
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
