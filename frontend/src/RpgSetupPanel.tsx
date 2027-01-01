import { useEffect, useState } from "react";

import { api, ApiRequestError } from "./api/client";
import type { RpgSetupConfiguration, RpgSetupView } from "./api/client";
import { BASE_AC_LABELS } from "./baseAcLabels";
import type { BaseAc } from "./baseAcLabels";
import { StrengthPicker } from "./RpgSheetPanel";

// The standing preferences picked on the candidate revision they were made
// for: a new candidate starts again from the defaults. The base Armor Class
// has no default: where it is offered, the player chooses it.
type Preferences = {
  revision: number;
  strength: string[];
  regain: boolean;
  heroic: boolean;
  endure: boolean;
  declineWarrior: boolean;
  sneak: boolean;
  metabolism: boolean;
  tactical: boolean;
  alertSwap: boolean;
  savage: boolean;
  baseAc: BaseAc | null;
  // Origin picks by choice source (option keys), sent before Accept.
  origin: Record<string, string>;
};

/**
 * ADR-015c: the RPG pre-play sequence. Everything shown is the server's
 * authoritative setup view; each control is one typed operation against the
 * displayed revision. The GM conversation itself is the ordinary turn
 * composer below; a pasted sheet is submitted as a setup turn.
 */
export default function RpgSetupPanel({
  storyId,
  refreshKey,
  disabled,
  onSubmitTurn,
  onSetupChanged,
}: {
  storyId: string;
  refreshKey: number;
  disabled: boolean;
  // Resolves true only on a confirmed delivery.
  onSubmitTurn: (text: string) => Promise<boolean>;
  onSetupChanged: () => void;
}) {
  const [view, setView] = useState<RpgSetupView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [packageUuid, setPackageUuid] = useState("");
  const [sheet, setSheet] = useState("");
  // The configuration form's draft keeps the saved configuration and
  // revision it was edited from: a refresh never silently rebases unsaved
  // edits onto a newer save (ADR-015c).
  const [draft, setDraft] = useState<ConfigurationDraft | null>(null);
  const config = draft?.values ?? null;
  const setConfig = (values: RpgSetupConfiguration) =>
    setDraft((d) => d && { ...d, values });
  // A committed save whose authoritative re-read failed: the displayed view
  // (and any GM summary in it) predates the save until a read succeeds.
  const [unrefreshedSave, setUnrefreshedSave] = useState<string | null>(null);
  const [picked, setPicked] = useState<Preferences | null>(null);

  function show(next: RpgSetupView) {
    setView(next);
    setUnrefreshedSave(null);
    setPackageUuid(
      next.selected_package_uuid ?? next.packages[0]?.package_uuid ?? "",
    );
    setDraft((current) =>
      next.phase === "play_configuration" &&
      current &&
      differs(current.values, current.base)
        ? current
        : {
            values: next.configuration,
            base: next.configuration,
            revision: next.configuration_revision,
          },
    );
  }

  useEffect(() => {
    api
      .getRpgSetup(storyId)
      .then((next) => {
        setError(null);
        show(next);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load setup."),
      );
  }, [storyId, refreshKey]);

  async function operate(run: () => Promise<RpgSetupView>) {
    setBusy(true);
    setError(null);
    try {
      const next = await run();
      show(next);
      onSetupChanged();
    } catch (err) {
      refused(err);
    } finally {
      setBusy(false);
    }
  }

  function refused(err: unknown) {
    const problems =
      err instanceof ApiRequestError
        ? err.apiError.detail?.problems
        : undefined;
    setError(
      (err instanceof Error ? err.message : "The setup step failed.") +
        (problems ? ` (${problems})` : ""),
    );
    // The displayed revision may be stale: re-read the authoritative view.
    api
      .getRpgSetup(storyId)
      .then(show)
      .catch(() => undefined);
  }

  function reloadAfterSave() {
    return api
      .getRpgSetup(storyId)
      .then(show)
      .catch((err) =>
        setUnrefreshedSave(
          "Your settings were saved, but the setup view could not be " +
            "reloaded" +
            (err instanceof Error ? ` (${err.message})` : "") +
            ". Reload it before asking the GM to summarize them.",
        ),
      );
  }

  async function saveConfiguration(saving: ConfigurationDraft) {
    setBusy(true);
    setError(null);
    try {
      // Every field is sent: a blank optional setting is an explicit clear
      // (null), and the base revision refuses a stale form.
      await api.submitSetup(storyId, {
        mode: "rpg",
        dice_handling: saving.values.dice_handling,
        gm_cheating: saving.values.gm_cheating,
        tone: saving.values.tone,
        session_type: saving.values.session_type,
        genre_flavor: saving.values.genre_flavor ?? null,
        house_rules: saving.values.house_rules ?? null,
        acceptable_content: saving.values.acceptable_content ?? null,
        expected_configuration_revision: saving.revision,
        schema_version: 1,
      });
    } catch (err) {
      refused(err);
      setBusy(false);
      return;
    }
    // Committed: the form keeps what was saved (no longer an unsaved edit),
    // and the next successful read adopts the authoritative configuration.
    setDraft({ ...saving, base: saving.values });
    onSetupChanged();
    await reloadAfterSave();
    setBusy(false);
  }

  if (view === null) {
    return error ? (
      <p className="form-error" role="alert">
        {error}
      </p>
    ) : (
      <p>Loading setup...</p>
    );
  }
  const locked = busy || disabled;
  const dirty = draft !== null && differs(draft.values, draft.base);
  // Unsaved edits made from an older saved configuration.
  const stale =
    dirty && draft !== null && draft.revision !== view.configuration_revision;
  const candidateRevision = view.candidate?.revision ?? -1;
  const prefs: Preferences =
    picked?.revision === candidateRevision
      ? picked
      : {
          revision: candidateRevision,
          strength: [],
          regain: false,
          heroic: false,
          endure: false,
          declineWarrior: false,
          sneak: false,
          metabolism: false,
          tactical: false,
          alertSwap: false,
          savage: false,
          baseAc: null,
          origin: {},
        };
  const baseAcOptions = view.candidate?.base_armor_class_options ?? [];
  const originChoices = view.candidate?.origin_choices ?? [];

  return (
    <section className="rpg-setup" aria-label="RPG setup">
      <h2>RPG setup</h2>
      <p data-testid="rpg-setup-phase">Step: {PHASES[view.phase]}</p>
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      {view.phase === "world_setup" &&
        (view.world_target ? (
          <div>
            <p>
              GM understanding: <q>{view.world_target.understanding}</q>
            </p>
            <button
              type="button"
              disabled={locked}
              onClick={() =>
                operate(() =>
                  api.confirmWorld(storyId, view.world_target!.world_revision),
                )
              }
            >
              Confirm world
            </button>
          </div>
        ) : (
          <p>Describe your world to the GM below; answer any questions.</p>
        ))}

      {view.phase === "character_creation" && (
        <div>
          <label>
            Rules Package
            <select
              value={packageUuid}
              onChange={(e) => setPackageUuid(e.target.value)}
              disabled={locked}
            >
              {view.packages.map((p) => (
                <option key={p.package_uuid} value={p.package_uuid}>
                  {p.name} ({p.system} {p.version})
                </option>
              ))}
            </select>
          </label>{" "}
          {view.selected_package_uuid === packageUuid && packageUuid ? (
            <span>Selected.</span>
          ) : (
            <button
              type="button"
              disabled={locked || !packageUuid}
              onClick={() =>
                operate(() => api.selectRulesPackage(storyId, packageUuid))
              }
            >
              Use this Rules Package
            </button>
          )}
          {view.packages.length === 0 && (
            <p className="form-error" role="alert">
              No supported, published Rules Package is available.
            </p>
          )}
          <p>
            Build your character with the GM below, or paste a completed sheet:
          </p>
          <label>
            Completed character sheet
            <textarea
              value={sheet}
              onChange={(e) => setSheet(e.target.value)}
              disabled={locked}
            />
          </label>
          <button
            type="button"
            disabled={locked || !sheet.trim()}
            onClick={async () => {
              // Kept for a retry unless the turn was confirmed delivered.
              if (await onSubmitTurn(sheet)) setSheet("");
            }}
          >
            Submit sheet
          </button>
          {view.candidate && (
            <div className="rpg-candidate">
              <h3>Character for review (revision {view.candidate.revision})</h3>
              <dl>
                {view.candidate.sheet.map((row) => (
                  <div key={row.label}>
                    <dt>{row.label}</dt>
                    <dd>{row.value}</dd>
                  </div>
                ))}
              </dl>
              {view.candidate.problems.length > 0 && (
                <ul aria-label="Outstanding problems">
                  {view.candidate.problems.map((problem) => (
                    <li key={problem}>{problem}</li>
                  ))}
                </ul>
              )}
              {(view.candidate.notes ?? []).length > 0 && (
                <div role="note" aria-label="Before you accept">
                  <ul>
                    {(view.candidate.notes ?? []).map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                  <p>
                    Accept to keep these choices, or ask the GM (or submit a
                    revised sheet) to choose again.
                  </p>
                </div>
              )}
              {originChoices.length > 0 && (
                <div className="rpg-setup-origin">
                  {originChoices.map((choice) => (
                    <fieldset key={choice.source}>
                      <legend>
                        Choose your {choice.kind} ({choice.source})
                        {choice.kind !== "ability score increase" &&
                          "; it decides this character's Speed or resistances"}
                      </legend>
                      {choice.options.map((option) => (
                        <label key={option.key}>
                          <input
                            type="radio"
                            name={`setup-origin-${choice.source}`}
                            value={option.key}
                            checked={prefs.origin[choice.source] === option.key}
                            disabled={locked}
                            onChange={() =>
                              setPicked({
                                ...prefs,
                                origin: {
                                  ...prefs.origin,
                                  [choice.source]: option.key,
                                },
                              })
                            }
                          />
                          {option.label}
                        </label>
                      ))}
                    </fieldset>
                  ))}
                  <button
                    type="button"
                    disabled={
                      locked ||
                      originChoices.some((c) => !prefs.origin[c.source])
                    }
                    onClick={() =>
                      operate(() =>
                        api.chooseOrigin(
                          storyId,
                          prefs.revision,
                          originChoices.flatMap(
                            (c) => prefs.origin[c.source] ?? [],
                          ),
                        ),
                      )
                    }
                  >
                    Record my choice
                  </button>
                  <p>
                    The candidate is updated with your choice for you to review
                    before you accept it.
                  </p>
                </div>
              )}
              {(view.candidate.primal_strength_options ?? []).length > 0 && (
                <StrengthPicker
                  name="setup-strength"
                  options={view.candidate.primal_strength_options ?? []}
                  value={prefs.strength}
                  onChange={(strength) => setPicked({ ...prefs, strength })}
                  disabled={locked}
                />
              )}
              {view.candidate.persistent_rage_preference_offered && (
                <fieldset className="rpg-persistent-rage">
                  <legend>
                    Persistent Rage: when Initiative is rolled hidden with uses
                    of Rage expended
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-persistent-rage"
                      checked={!prefs.regain}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, regain: false })}
                    />
                    Save for later
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-persistent-rage"
                      checked={prefs.regain}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, regain: true })}
                    />
                    Regain expended uses
                  </label>
                </fieldset>
              )}
              {view.candidate.heroic_inspiration_preference_offered && (
                <fieldset className="rpg-heroic-inspiration">
                  <legend>
                    Heroic Inspiration: when a hidden D20 Test rolls a natural 1
                    while you have it
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-heroic-inspiration"
                      checked={!prefs.heroic}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, heroic: false })}
                    />
                    Save it
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-heroic-inspiration"
                      checked={prefs.heroic}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, heroic: true })}
                    />
                    Spend it to reroll the 1
                  </label>
                </fieldset>
              )}
              {view.candidate.relentless_endurance_preference_offered && (
                <fieldset className="rpg-relentless-endurance">
                  <legend>
                    Relentless Endurance: when a hidden roll drops you to 0 Hit
                    Points
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-relentless-endurance"
                      checked={!prefs.endure}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, endure: false })}
                    />
                    Save it for later
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-relentless-endurance"
                      checked={prefs.endure}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, endure: true })}
                    />
                    Use it: drop to 1 Hit Point instead
                  </label>
                </fieldset>
              )}
              {view.candidate.heroic_warrior_preference_offered && (
                <fieldset className="rpg-heroic-warrior">
                  <legend>
                    Heroic Warrior: when a hidden turn begins without Heroic
                    Inspiration
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-heroic-warrior"
                      checked={!prefs.declineWarrior}
                      disabled={locked}
                      onChange={() =>
                        setPicked({ ...prefs, declineWarrior: false })
                      }
                    />
                    Gain Heroic Inspiration
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-heroic-warrior"
                      checked={prefs.declineWarrior}
                      disabled={locked}
                      onChange={() =>
                        setPicked({ ...prefs, declineWarrior: true })
                      }
                    />
                    Start the turn without it
                  </label>
                </fieldset>
              )}
              {view.candidate.sneak_attack_preference_offered && (
                <fieldset className="rpg-sneak-attack">
                  <legend>
                    Sneak Attack: when a hidden attack can deal it
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-sneak-attack"
                      checked={!prefs.sneak}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, sneak: false })}
                    />
                    Do not deal it
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-sneak-attack"
                      checked={prefs.sneak}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, sneak: true })}
                    />
                    Deal it on the first such hit each turn
                  </label>
                </fieldset>
              )}
              {view.candidate.uncanny_metabolism_preference_offered && (
                <fieldset className="rpg-uncanny-metabolism">
                  <legend>
                    Uncanny Metabolism: when you roll a hidden Initiative
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-uncanny-metabolism"
                      checked={!prefs.metabolism}
                      disabled={locked}
                      onChange={() =>
                        setPicked({ ...prefs, metabolism: false })
                      }
                    />
                    Save it for later
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-uncanny-metabolism"
                      checked={prefs.metabolism}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, metabolism: true })}
                    />
                    Use it whenever it regains anything
                  </label>
                </fieldset>
              )}
              {view.candidate.tactical_mind_preference_offered && (
                <fieldset className="rpg-tactical-mind">
                  <legend>
                    Tactical Mind: when a hidden ability check fails
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-tactical-mind"
                      checked={!prefs.tactical}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, tactical: false })}
                    />
                    Keep Second Wind
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-tactical-mind"
                      checked={prefs.tactical}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, tactical: true })}
                    />
                    Spend a Second Wind use to add 1d10
                  </label>
                </fieldset>
              )}
              {view.candidate.alert_preference_offered && (
                <fieldset className="rpg-alert-swap">
                  <legend>Alert: when you roll a hidden Initiative</legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-alert-swap"
                      checked={!prefs.alertSwap}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, alertSwap: false })}
                    />
                    Keep your own Initiative
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-alert-swap"
                      checked={prefs.alertSwap}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, alertSwap: true })}
                    />
                    Swap to the highest willing ally's Initiative, and agree to
                    any swap that raises yours
                  </label>
                </fieldset>
              )}
              {view.candidate.savage_attacker_preference_offered && (
                <fieldset className="rpg-savage-attacker">
                  <legend>
                    Savage Attacker: when a hidden weapon attack hits
                  </legend>
                  <label>
                    <input
                      type="radio"
                      name="setup-savage-attacker"
                      checked={!prefs.savage}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, savage: false })}
                    />
                    Do not use it
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="setup-savage-attacker"
                      checked={prefs.savage}
                      disabled={locked}
                      onChange={() => setPicked({ ...prefs, savage: true })}
                    />
                    Roll the damage dice twice and use the higher roll
                  </label>
                </fieldset>
              )}
              {baseAcOptions.length > 0 && (
                <fieldset className="rpg-setup-base-ac">
                  <legend>
                    Base Armor Class (Only One Base AC): its calculations give
                    different results, so choose the one this character uses
                  </legend>
                  {baseAcOptions.map((choice) => (
                    <label key={choice}>
                      <input
                        type="radio"
                        name="setup-base-ac"
                        value={choice}
                        checked={prefs.baseAc === choice}
                        disabled={locked}
                        onChange={() => setPicked({ ...prefs, baseAc: choice })}
                      />
                      {BASE_AC_LABELS[choice]}
                    </label>
                  ))}
                </fieldset>
              )}
              <button
                type="button"
                disabled={
                  locked ||
                  view.candidate.problems.length > 0 ||
                  (baseAcOptions.length > 0 && prefs.baseAc === null)
                }
                onClick={() =>
                  operate(() =>
                    api.acceptCharacter(storyId, prefs.revision, {
                      primal_strength: prefs.strength,
                      ...(prefs.regain
                        ? {
                            persistent_rage_hidden_initiative:
                              "regain_expended_uses",
                          }
                        : {}),
                      ...(prefs.heroic
                        ? {
                            heroic_inspiration_hidden_reroll:
                              "reroll_natural_1",
                          }
                        : {}),
                      ...(prefs.endure
                        ? { relentless_endurance_hidden_drop: "use" as const }
                        : {}),
                      ...(prefs.declineWarrior
                        ? { heroic_warrior_hidden_turn: "decline" as const }
                        : {}),
                      ...(prefs.sneak
                        ? { sneak_attack_hidden_hit: "apply" as const }
                        : {}),
                      ...(prefs.metabolism
                        ? {
                            uncanny_metabolism_hidden_initiative:
                              "use" as const,
                          }
                        : {}),
                      ...(prefs.tactical
                        ? { tactical_mind_hidden_fail: "spend" as const }
                        : {}),
                      ...(prefs.alertSwap
                        ? { alert_hidden_initiative: "take_higher" as const }
                        : {}),
                      ...(prefs.savage
                        ? { savage_attacker_hidden_hit: "use" as const }
                        : {}),
                      ...(prefs.baseAc !== null
                        ? { base_armor_class: prefs.baseAc }
                        : {}),
                    }),
                  )
                }
              >
                Accept character
              </button>
            </div>
          )}
        </div>
      )}

      {view.phase === "play_configuration" && config && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            // Save through the typed setup route; the edit invalidates any
            // earlier GM summary, so the GM is asked to summarize again.
            if (draft !== null) void saveConfiguration(draft);
          }}
        >
          <label>
            Session type
            <select
              value={config.session_type}
              onChange={(e) =>
                setConfig({
                  ...config,
                  session_type: e.target.value as typeof config.session_type,
                })
              }
            >
              <option value="short_adventure">Short adventure</option>
              <option value="campaign">Campaign</option>
              <option value="open_ended">Open-ended</option>
            </select>
          </label>
          <label>
            Tone
            <select
              value={config.tone}
              onChange={(e) =>
                setConfig({
                  ...config,
                  tone: e.target.value as typeof config.tone,
                })
              }
            >
              <option value="gritty">Gritty</option>
              <option value="balanced">Balanced</option>
              <option value="forgiving">Forgiving</option>
              <option value="danger_free">Danger-free</option>
            </select>
          </label>
          <label>
            Dice handling
            <select
              value={config.dice_handling}
              onChange={(e) =>
                setConfig({
                  ...config,
                  dice_handling: e.target.value as typeof config.dice_handling,
                })
              }
            >
              <option value="ai_rolls">AI rolls</option>
              <option value="player_rolls">Player rolls</option>
            </select>
          </label>
          <label>
            <input
              type="checkbox"
              checked={config.gm_cheating}
              onChange={(e) =>
                setConfig({ ...config, gm_cheating: e.target.checked })
              }
            />{" "}
            GM cheating (never changes recorded roll results)
          </label>
          <label>
            House rules
            <textarea
              value={config.house_rules ?? ""}
              onChange={(e) =>
                setConfig({ ...config, house_rules: e.target.value || null })
              }
            />
          </label>
          <label>
            Content boundaries
            <textarea
              value={config.acceptable_content ?? ""}
              onChange={(e) =>
                setConfig({
                  ...config,
                  acceptable_content: e.target.value || null,
                })
              }
            />
          </label>
          <button type="submit" disabled={locked || !dirty || stale}>
            Save configuration
          </button>
          {stale ? (
            <div role="alert">
              <p>
                These settings were changed elsewhere after you started editing,
                so your unsaved edits cannot be saved over them.
              </p>
              <button
                type="button"
                onClick={() =>
                  setDraft({
                    values: view.configuration,
                    base: view.configuration,
                    revision: view.configuration_revision,
                  })
                }
              >
                Discard my edits and load the saved settings
              </button>
            </div>
          ) : unrefreshedSave ? (
            <div role="status">
              <p>{unrefreshedSave}</p>
              <button
                type="button"
                disabled={locked}
                onClick={() => void reloadAfterSave()}
              >
                Reload setup
              </button>
            </div>
          ) : dirty ? (
            <p>Save your changes before confirming them.</p>
          ) : view.configuration_target ? (
            <div className="rpg-configuration-summary">
              <p>
                GM summary to confirm:{" "}
                <q>{view.configuration_target.summary}</q>
              </p>
              <button
                type="button"
                disabled={locked}
                onClick={() =>
                  operate(() =>
                    api.completeRpgSetup(
                      storyId,
                      view.configuration_target!.configuration_revision,
                    ),
                  )
                }
              >
                Complete setup
              </button>
            </div>
          ) : (
            <p>
              Ask the GM below to summarize these settings, then confirm the
              summary.
            </p>
          )}
        </form>
      )}
    </section>
  );
}

type ConfigurationDraft = {
  values: RpgSetupConfiguration;
  base: RpgSetupConfiguration;
  revision: number;
};

function differs(a: RpgSetupConfiguration, b: RpgSetupConfiguration): boolean {
  return (Object.keys(CONFIG_FIELDS) as (keyof typeof CONFIG_FIELDS)[]).some(
    (k) => (a[k] ?? null) !== (b[k] ?? null),
  );
}

const CONFIG_FIELDS = {
  dice_handling: true,
  gm_cheating: true,
  tone: true,
  session_type: true,
  genre_flavor: true,
  house_rules: true,
  acceptable_content: true,
} as const;

const PHASES: Record<RpgSetupView["phase"], string> = {
  world_setup: "1 of 3 -- world",
  character_creation: "2 of 3 -- character",
  play_configuration: "3 of 3 -- play configuration",
  complete: "complete",
};
