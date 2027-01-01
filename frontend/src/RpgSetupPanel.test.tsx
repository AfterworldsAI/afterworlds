import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "./api/client";
import type { RpgSetupView } from "./api/client";
import RpgSetupPanel from "./RpgSetupPanel";

const mocks = vi.hoisted(() => ({
  getRpgSetup: vi.fn(),
  confirmWorld: vi.fn(),
  selectRulesPackage: vi.fn(),
  acceptCharacter: vi.fn(),
  completeRpgSetup: vi.fn(),
  submitSetup: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
const PKG = "1299484e-c72d-509b-bd8d-d0169ee1f8d2";

function view(overrides: Partial<RpgSetupView>): RpgSetupView {
  return {
    phase: "world_setup",
    play_status: "setup",
    world_revision: 0,
    world_target: null,
    packages: [],
    selected_package_uuid: null,
    candidate: null,
    character_accepted: false,
    configuration_revision: 0,
    configuration_target: null,
    configuration: {
      dice_handling: "ai_rolls",
      gm_cheating: true,
      tone: "balanced",
      session_type: "open_ended",
      genre_flavor: null,
      house_rules: null,
      acceptable_content: null,
      schema_version: 1,
    },
    schema_version: 1,
    ...overrides,
  };
}

function renderPanel(
  onSubmitTurn = vi.fn().mockResolvedValue(true),
  onSetupChanged = vi.fn(),
) {
  render(
    <RpgSetupPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSubmitTurn={onSubmitTurn}
      onSetupChanged={onSetupChanged}
    />,
  );
  return { onSubmitTurn, onSetupChanged };
}

describe("RpgSetupPanel (ADR-015c)", () => {
  beforeEach(() => vi.clearAllMocks());

  it("confirms the world against the displayed revision only", async () => {
    mocks.getRpgSetup.mockResolvedValue(
      view({
        world_revision: 3,
        world_target: {
          turn_id: "22222222-2222-2222-2222-222222222222",
          world_revision: 3,
          understanding: "An archipelago of lighthouses.",
          schema_version: 1,
        },
      }),
    );
    mocks.confirmWorld.mockResolvedValue(view({ phase: "character_creation" }));
    const { onSetupChanged } = renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm world" }),
    );
    await waitFor(() =>
      expect(mocks.confirmWorld).toHaveBeenCalledWith(STORY, 3),
    );
    expect(onSetupChanged).toHaveBeenCalled();
  });

  it("selects a package, submits a pasted sheet as a turn and accepts only a problem-free candidate", async () => {
    const candidate = {
      revision: 4,
      path: "completed_sheet" as const,
      sheet: [
        { label: "Classes", value: "wizard 1", schema_version: 1 as const },
      ],
      unresolved: [],
      problems: ["missing_state at ability_scores: not recorded"],
      persistent_rage_preference_offered: false,
      heroic_inspiration_preference_offered: false,
      relentless_endurance_preference_offered: false,
      heroic_warrior_preference_offered: false,
      uncanny_metabolism_preference_offered: false,
      tactical_mind_preference_offered: false,
      alert_preference_offered: false,
      savage_attacker_preference_offered: false,
      sneak_attack_preference_offered: false,
      schema_version: 1 as const,
    };
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "character_creation",
        packages: [
          {
            package_uuid: PKG,
            name: "SRD",
            system: "d20",
            version: "5.2.1",
            schema_version: 1,
          },
        ],
        candidate,
      }),
    );
    mocks.selectRulesPackage.mockResolvedValue(
      view({
        phase: "character_creation",
        packages: [
          {
            package_uuid: PKG,
            name: "SRD",
            system: "d20",
            version: "5.2.1",
            schema_version: 1,
          },
        ],
        selected_package_uuid: PKG,
        candidate: { ...candidate, revision: 5, problems: [] },
      }),
    );
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    const { onSubmitTurn } = renderPanel();

    expect(
      await screen.findByRole("button", { name: "Accept character" }),
    ).toBeDisabled();
    expect(screen.getByText(/ability_scores/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Completed character sheet"), {
      target: { value: "Wizard 1, Elf, Sage" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Submit sheet" }));
    expect(onSubmitTurn).toHaveBeenCalledWith("Wizard 1, Elf, Sage");

    fireEvent.click(
      screen.getByRole("button", { name: "Use this Rules Package" }),
    );
    await waitFor(() =>
      expect(mocks.selectRulesPackage).toHaveBeenCalledWith(STORY, PKG),
    );
    const accept = await screen.findByRole("button", {
      name: "Accept character",
    });
    await waitFor(() => expect(accept).toBeEnabled());
    // A Wizard gains no feature with a standing preference.
    expect(screen.queryByRole("checkbox")).toBeNull();
    expect(screen.queryByRole("radio")).toBeNull();
    fireEvent.click(accept);
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 5, {
        primal_strength: [],
      }),
    );
  });

  it("shows a repeated proficiency before Accept without blocking it", async () => {
    const note =
      "Sage already gives History. Choosing History for Fighter spends that " +
      "choice and adds no second Proficiency Bonus. Keep it, or choose " +
      "another option for Fighter.";
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "character_creation",
        selected_package_uuid: PKG,
        candidate: {
          revision: 2,
          path: "gm_led",
          sheet: [],
          unresolved: [],
          problems: [],
          notes: [note],
          persistent_rage_preference_offered: false,
          heroic_inspiration_preference_offered: false,
          relentless_endurance_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          alert_preference_offered: false,
          savage_attacker_preference_offered: false,
          sneak_attack_preference_offered: false,
          schema_version: 1,
        },
      }),
    );
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const accept = await screen.findByRole("button", {
      name: "Accept character",
    });
    expect(
      screen.getByRole("note", { name: "Before you accept" }),
    ).toHaveTextContent(note);
    expect(accept).toBeEnabled();
    fireEvent.click(accept);
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 2, {
        primal_strength: [],
      }),
    );
  });

  function barbarian15(revision: number): RpgSetupView {
    return view({
      phase: "character_creation",
      selected_package_uuid: PKG,
      candidate: {
        revision,
        path: "gm_led",
        sheet: [],
        unresolved: [],
        problems: [],
        primal_strength_options: ["perception", "stealth", "survival"],
        persistent_rage_preference_offered: true,
        heroic_inspiration_preference_offered: false,
        relentless_endurance_preference_offered: false,
        heroic_warrior_preference_offered: false,
        uncanny_metabolism_preference_offered: false,
        tactical_mind_preference_offered: false,
        alert_preference_offered: false,
        savage_attacker_preference_offered: false,
        sneak_attack_preference_offered: false,
        schema_version: 1,
      },
    });
  }

  it("sets the Heroic Inspiration hidden-roll preference when Resourceful is gained, saving it by default", async () => {
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "character_creation",
        selected_package_uuid: PKG,
        candidate: {
          revision: 3,
          path: "gm_led",
          sheet: [],
          unresolved: [],
          problems: [],
          persistent_rage_preference_offered: false,
          heroic_inspiration_preference_offered: true,
          relentless_endurance_preference_offered: false,
          heroic_warrior_preference_offered: false,
          uncanny_metabolism_preference_offered: false,
          tactical_mind_preference_offered: false,
          alert_preference_offered: false,
          savage_attacker_preference_offered: false,
          sneak_attack_preference_offered: false,
          schema_version: 1,
        },
      }),
    );
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const save = await screen.findByRole("radio", { name: "Save it" });
    const spend = screen.getByRole("radio", {
      name: "Spend it to reroll the 1",
    });
    expect(save).toBeChecked();
    fireEvent.click(spend);
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 3, {
        primal_strength: [],
        heroic_inspiration_hidden_reroll: "reroll_natural_1",
      }),
    );
  });

  function hidden(endurance: boolean, warrior: boolean): RpgSetupView {
    return view({
      phase: "character_creation",
      selected_package_uuid: PKG,
      candidate: {
        revision: 4,
        path: "gm_led",
        sheet: [],
        unresolved: [],
        problems: [],
        persistent_rage_preference_offered: false,
        heroic_inspiration_preference_offered: false,
        relentless_endurance_preference_offered: endurance,
        heroic_warrior_preference_offered: warrior,
        uncanny_metabolism_preference_offered: false,
        tactical_mind_preference_offered: false,
        alert_preference_offered: false,
        savage_attacker_preference_offered: false,
        sneak_attack_preference_offered: false,
        schema_version: 1,
      },
    });
  }

  it("sets the hidden-drop and hidden-turn preferences, conserving and gaining by default", async () => {
    mocks.getRpgSetup.mockResolvedValue(hidden(true, true));
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const conserve = await screen.findByRole("radio", {
      name: "Save it for later",
    });
    const gain = screen.getByRole("radio", { name: "Gain Heroic Inspiration" });
    expect(conserve).toBeChecked();
    expect(gain).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenLastCalledWith(STORY, 4, {
        primal_strength: [],
      }),
    );
  });

  it("sends use and decline when the player chooses them", async () => {
    mocks.getRpgSetup.mockResolvedValue(hidden(true, true));
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    fireEvent.click(
      await screen.findByRole("radio", {
        name: "Use it: drop to 1 Hit Point instead",
      }),
    );
    fireEvent.click(
      screen.getByRole("radio", { name: "Start the turn without it" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
        primal_strength: [],
        relentless_endurance_hidden_drop: "use",
        heroic_warrior_hidden_turn: "decline",
      }),
    );
  });

  it("asks neither where neither feature is gained", async () => {
    mocks.getRpgSetup.mockResolvedValue(hidden(false, false));
    renderPanel();
    await screen.findByRole("button", { name: "Accept character" });
    expect(screen.queryByText(/Relentless Endurance/)).toBeNull();
    expect(screen.queryByText(/Heroic Warrior/)).toBeNull();
    expect(screen.queryByText(/Sneak Attack/)).toBeNull();
  });

  it("sends the Sneak Attack hidden-hit preference only when chosen", async () => {
    const offered = hidden(false, false);
    mocks.getRpgSetup.mockResolvedValue({
      ...offered,
      candidate: offered.candidate && {
        ...offered.candidate,
        sneak_attack_preference_offered: true,
      },
    });
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    expect(
      await screen.findByRole("radio", { name: "Do not deal it" }),
    ).toBeChecked();
    fireEvent.click(
      screen.getByRole("radio", {
        name: "Deal it on the first such hit each turn",
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
        primal_strength: [],
        sneak_attack_hidden_hit: "apply",
      }),
    );
  });

  it.each([
    ["saves it for later by default", false, {}],
    [
      "uses it when chosen",
      true,
      { uncanny_metabolism_hidden_initiative: "use" },
    ],
  ])(
    "sets a Monk hero's Uncanny Metabolism hidden-Initiative preference: %s",
    async (_case, use, field) => {
      const offered = hidden(false, false);
      mocks.getRpgSetup.mockResolvedValue({
        ...offered,
        candidate: offered.candidate && {
          ...offered.candidate,
          uncanny_metabolism_preference_offered: true,
          alert_preference_offered: false,
          savage_attacker_preference_offered: false,
        },
      });
      mocks.acceptCharacter.mockResolvedValue(
        view({ phase: "play_configuration" }),
      );
      renderPanel();
      expect(
        await screen.findByText(
          "Uncanny Metabolism: when you roll a hidden Initiative",
        ),
      ).toBeTruthy();
      expect(
        screen.getByRole("radio", { name: "Save it for later" }),
      ).toBeChecked();
      if (use)
        fireEvent.click(
          screen.getByRole("radio", {
            name: "Use it whenever it regains anything",
          }),
        );
      fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
      await waitFor(() =>
        expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
          primal_strength: [],
          ...field,
        }),
      );
    },
  );

  it.each([
    ["keeps Second Wind by default", false, {}],
    ["spends it when chosen", true, { tactical_mind_hidden_fail: "spend" }],
  ])(
    "sets a Fighter hero's Tactical Mind hidden failed-check preference: %s",
    async (_case, spend, field) => {
      const offered = hidden(false, false);
      mocks.getRpgSetup.mockResolvedValue({
        ...offered,
        candidate: offered.candidate && {
          ...offered.candidate,
          tactical_mind_preference_offered: true,
          alert_preference_offered: false,
          savage_attacker_preference_offered: false,
        },
      });
      mocks.acceptCharacter.mockResolvedValue(
        view({ phase: "play_configuration" }),
      );
      renderPanel();
      expect(
        await screen.findByText(
          "Tactical Mind: when a hidden ability check fails",
        ),
      ).toBeTruthy();
      expect(
        screen.getByRole("radio", { name: "Keep Second Wind" }),
      ).toBeChecked();
      if (spend)
        fireEvent.click(
          screen.getByRole("radio", {
            name: "Spend a Second Wind use to add 1d10",
          }),
        );
      fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
      await waitFor(() =>
        expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
          primal_strength: [],
          ...field,
        }),
      );
    },
  );

  it.each([
    ["keeps the hero's own Initiative by default", false, {}],
    [
      "takes the higher Initiative when chosen",
      true,
      { alert_hidden_initiative: "take_higher" },
    ],
  ])(
    "sets an Alert hero's hidden-Initiative swap preference: %s",
    async (_case, take, field) => {
      const offered = hidden(false, false);
      mocks.getRpgSetup.mockResolvedValue({
        ...offered,
        candidate: offered.candidate && {
          ...offered.candidate,
          alert_preference_offered: true,
        },
      });
      mocks.acceptCharacter.mockResolvedValue(
        view({ phase: "play_configuration" }),
      );
      renderPanel();
      expect(
        await screen.findByText("Alert: when you roll a hidden Initiative"),
      ).toBeTruthy();
      expect(
        screen.getByRole("radio", { name: "Keep your own Initiative" }),
      ).toBeChecked();
      if (take)
        fireEvent.click(
          screen.getByRole("radio", {
            name: /Swap to the highest willing ally's Initiative/,
          }),
        );
      fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
      await waitFor(() =>
        expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
          primal_strength: [],
          ...field,
        }),
      );
    },
  );

  it.each([
    ["does not use it by default", false, {}],
    ["rolls twice when chosen", true, { savage_attacker_hidden_hit: "use" }],
  ])(
    "sets a Savage Attacker hero's hidden-hit preference: %s",
    async (_case, use, field) => {
      const offered = hidden(false, false);
      mocks.getRpgSetup.mockResolvedValue({
        ...offered,
        candidate: offered.candidate && {
          ...offered.candidate,
          savage_attacker_preference_offered: true,
        },
      });
      mocks.acceptCharacter.mockResolvedValue(
        view({ phase: "play_configuration" }),
      );
      renderPanel();
      expect(
        await screen.findByText(
          "Savage Attacker: when a hidden weapon attack hits",
        ),
      ).toBeTruthy();
      expect(
        screen.getByRole("radio", { name: "Do not use it" }),
      ).toBeChecked();
      if (use)
        fireEvent.click(
          screen.getByRole("radio", {
            name: "Roll the damage dice twice and use the higher roll",
          }),
        );
      fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
      await waitFor(() =>
        expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
          primal_strength: [],
          ...field,
        }),
      );
    },
  );

  it("sets Primal Knowledge and Persistent Rage preferences as the features are gained, saving for later by default", async () => {
    mocks.getRpgSetup.mockResolvedValue(barbarian15(7));
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const save = await screen.findByRole("radio", { name: "Save for later" });
    const regain = screen.getByRole("radio", { name: "Regain expended uses" });
    expect(save).toBeChecked();
    expect(regain).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Stealth" })).not.toBeChecked();

    fireEvent.click(screen.getByRole("checkbox", { name: "Stealth" }));
    fireEvent.click(regain);
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 7, {
        primal_strength: ["stealth"],
        persistent_rage_hidden_initiative: "regain_expended_uses",
      }),
    );
  });

  it("drops picks made on a candidate that changed, and sends the defaults for the new one", async () => {
    mocks.getRpgSetup
      .mockResolvedValueOnce(barbarian15(7))
      .mockResolvedValue(barbarian15(8));
    mocks.acceptCharacter.mockRejectedValueOnce(
      new ApiRequestError(409, {
        error_code: "setup_state_conflict",
        message: "the character candidate changed",
        detail: null,
        schema_version: 1,
      }),
    );
    renderPanel();
    fireEvent.click(
      await screen.findByRole("radio", { name: "Regain expended uses" }),
    );
    fireEvent.click(screen.getByRole("checkbox", { name: "Survival" }));
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 7, {
        primal_strength: ["survival"],
        persistent_rage_hidden_initiative: "regain_expended_uses",
      }),
    );
    // The refusal re-read the view: revision 8 starts from the defaults.
    expect(
      await screen.findByText("Character for review (revision 8)"),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Save for later" })).toBeChecked();
    expect(
      screen.getByRole("checkbox", { name: "Survival" }),
    ).not.toBeChecked();
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenLastCalledWith(STORY, 8, {
        primal_strength: [],
      }),
    );
  });

  it("asks the player for the base Armor Class where the candidate's calculations differ", async () => {
    const offered = barbarian15(9);
    mocks.getRpgSetup.mockResolvedValue({
      ...offered,
      candidate: {
        ...offered.candidate!,
        base_armor_class_options: ["default", "unarmored_defense"],
      },
    });
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const unarmored = await screen.findByRole("radio", {
      name: /^Barbarian Unarmored Defense/,
    });
    // No default: Accept waits for the player's choice.
    expect(unarmored).not.toBeChecked();
    expect(screen.getByRole("radio", { name: /^Default/ })).not.toBeChecked();
    const accept = screen.getByRole("button", { name: "Accept character" });
    expect(accept).toBeDisabled();
    fireEvent.click(unarmored);
    expect(accept).toBeEnabled();
    fireEvent.click(accept);
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 9, {
        primal_strength: [],
        base_armor_class: "unarmored_defense",
      }),
    );
  });

  it("names each alternative base by its feature and sends the one chosen", async () => {
    const offered = barbarian15(9);
    mocks.getRpgSetup.mockResolvedValue({
      ...offered,
      candidate: {
        ...offered.candidate!,
        base_armor_class_options: ["default", "monk_unarmored_defense"],
      },
    });
    mocks.acceptCharacter.mockResolvedValue(
      view({ phase: "play_configuration" }),
    );
    renderPanel();
    const monk = await screen.findByRole("radio", {
      name: /^Monk Unarmored Defense/,
    });
    expect(
      screen.queryByRole("radio", { name: /^Barbarian Unarmored Defense/ }),
    ).toBeNull();
    fireEvent.click(monk);
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 9, {
        primal_strength: [],
        base_armor_class: "monk_unarmored_defense",
      }),
    );
  });

  it("saves an edited configuration, then confirms only the GM's summary at its revision", async () => {
    const summarized = view({
      phase: "play_configuration",
      configuration_revision: 2,
      configuration_target: {
        turn_id: "33333333-3333-3333-3333-333333333333",
        configuration_revision: 2,
        configuration: { ...view({}).configuration, tone: "gritty" },
        summary: "Gritty, open-ended, AI rolls, GM cheating on.",
        schema_version: 1,
      },
      configuration: { ...view({}).configuration, tone: "gritty" },
    });
    mocks.getRpgSetup.mockResolvedValue(view({ phase: "play_configuration" }));
    mocks.submitSetup.mockResolvedValue({});
    mocks.completeRpgSetup.mockResolvedValue(
      view({ phase: "complete", play_status: "in_play" }),
    );
    renderPanel();

    // No GM summary yet: nothing can be completed.
    expect(
      await screen.findByText(/Ask the GM below to summarize/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Complete setup" })).toBeNull();

    // An unsaved edit must be saved first (it invalidates any summary).
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "play_configuration",
        configuration_revision: 1,
        configuration: { ...view({}).configuration, tone: "gritty" },
      }),
    );
    fireEvent.change(screen.getByLabelText("Tone"), {
      target: { value: "gritty" },
    });
    expect(screen.getByText(/Save your changes/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    await waitFor(() =>
      expect(mocks.submitSetup).toHaveBeenCalledWith(
        STORY,
        expect.objectContaining({
          mode: "rpg",
          tone: "gritty",
          expected_configuration_revision: 0,
        }),
      ),
    );
    expect(mocks.completeRpgSetup).not.toHaveBeenCalled();

    // The GM's delivered summary is what Complete setup confirms.
    mocks.getRpgSetup.mockResolvedValue(summarized);
    cleanup();
    renderPanel();
    expect(await screen.findByText(/Gritty, open-ended/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Complete setup" }));
    await waitFor(() =>
      expect(mocks.completeRpgSetup).toHaveBeenCalledWith(STORY, 2),
    );
  });

  it("refuses an unrefreshed stale form and lets the Sojourner reload the saved settings", async () => {
    // Codex R1 re-review P1: another tab saved after this form loaded.
    mocks.getRpgSetup.mockResolvedValue(view({ phase: "play_configuration" }));
    renderPanel();
    fireEvent.change(await screen.findByLabelText("Tone"), {
      target: { value: "gritty" },
    });
    mocks.submitSetup.mockRejectedValue(
      new ApiRequestError(409, {
        error_code: "setup_state_conflict",
        message: "the configuration changed",
        detail: null,
        schema_version: 1,
      }),
    );
    const newer = view({
      phase: "play_configuration",
      configuration_revision: 1,
      configuration: {
        ...view({}).configuration,
        dice_handling: "player_rolls",
      },
    });
    mocks.getRpgSetup.mockResolvedValue(newer);
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    await waitFor(() =>
      expect(mocks.submitSetup).toHaveBeenCalledWith(
        STORY,
        expect.objectContaining({
          tone: "gritty",
          expected_configuration_revision: 0,
        }),
      ),
    );
    // The edit is kept, but not rebased onto revision 1 and not re-sendable.
    expect(await screen.findByText(/changed elsewhere/)).toBeInTheDocument();
    expect(screen.getByLabelText("Tone")).toHaveValue("gritty");
    expect(
      screen.getByRole("button", { name: "Save configuration" }),
    ).toBeDisabled();
    fireEvent.click(
      screen.getByRole("button", {
        name: "Discard my edits and load the saved settings",
      }),
    );
    expect(screen.getByLabelText("Tone")).toHaveValue("balanced");
    expect(screen.getByLabelText("Dice handling")).toHaveValue("player_rolls");
    expect(screen.queryByText(/changed elsewhere/)).toBeNull();
    expect(mocks.submitSetup).toHaveBeenCalledTimes(1);
  });

  it("does not rebase unsaved edits when a refresh brings a newer configuration", async () => {
    mocks.getRpgSetup.mockResolvedValue(view({ phase: "play_configuration" }));
    const props = {
      storyId: STORY,
      disabled: false,
      onSubmitTurn: vi.fn().mockResolvedValue(true),
      onSetupChanged: vi.fn(),
    };
    const { rerender } = render(<RpgSetupPanel {...props} refreshKey={0} />);
    fireEvent.change(await screen.findByLabelText("Tone"), {
      target: { value: "gritty" },
    });
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "play_configuration",
        configuration_revision: 1,
        configuration: {
          ...view({}).configuration,
          dice_handling: "player_rolls",
        },
      }),
    );
    rerender(<RpgSetupPanel {...props} refreshKey={1} />);
    expect(await screen.findByText(/changed elsewhere/)).toBeInTheDocument();
    expect(screen.getByLabelText("Tone")).toHaveValue("gritty");
    expect(screen.getByLabelText("Dice handling")).toHaveValue("ai_rolls");
    expect(
      screen.getByRole("button", { name: "Save configuration" }),
    ).toBeDisabled();
    expect(mocks.submitSetup).not.toHaveBeenCalled();
  });

  it("adopts a refreshed configuration when nothing is being edited", async () => {
    mocks.getRpgSetup.mockResolvedValue(view({ phase: "play_configuration" }));
    const props = {
      storyId: STORY,
      disabled: false,
      onSubmitTurn: vi.fn().mockResolvedValue(true),
      onSetupChanged: vi.fn(),
    };
    const { rerender } = render(<RpgSetupPanel {...props} refreshKey={0} />);
    await screen.findByLabelText("Tone");
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "play_configuration",
        configuration_revision: 1,
        configuration: { ...view({}).configuration, tone: "forgiving" },
      }),
    );
    rerender(<RpgSetupPanel {...props} refreshKey={1} />);
    await waitFor(() =>
      expect(screen.getByLabelText("Tone")).toHaveValue("forgiving"),
    );
    expect(screen.queryByText(/changed elsewhere/)).toBeNull();
  });

  it("sends a cleared optional setting as an explicit null", async () => {
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "play_configuration",
        configuration_revision: 3,
        configuration: { ...view({}).configuration, house_rules: "No crits" },
      }),
    );
    mocks.submitSetup.mockResolvedValue({});
    renderPanel();
    fireEvent.change(await screen.findByLabelText("House rules"), {
      target: { value: "" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));
    await waitFor(() =>
      expect(mocks.submitSetup).toHaveBeenCalledWith(
        STORY,
        expect.objectContaining({
          house_rules: null,
          expected_configuration_revision: 3,
        }),
      ),
    );
  });

  it("keeps a committed save usable and truthful when the follow-up read fails", async () => {
    // Codex R2: the save committed; only the authoritative re-read failed.
    const summarized = view({
      phase: "play_configuration",
      configuration_target: {
        turn_id: "33333333-3333-3333-3333-333333333333",
        configuration_revision: 0,
        configuration: view({}).configuration,
        summary: "Balanced, open-ended.",
        schema_version: 1,
      },
    });
    mocks.getRpgSetup.mockResolvedValueOnce(summarized);
    mocks.submitSetup.mockResolvedValue({});
    renderPanel();
    fireEvent.change(await screen.findByLabelText("Tone"), {
      target: { value: "gritty" },
    });
    mocks.getRpgSetup.mockRejectedValue(new Error("network down"));
    fireEvent.click(screen.getByRole("button", { name: "Save configuration" }));

    expect(
      await screen.findByText(/were saved, but the setup view could not be/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull(); // not reported as refused
    expect(screen.getByLabelText("Tone")).toHaveValue("gritty");
    expect(
      screen.getByRole("button", { name: "Save configuration" }),
    ).toBeDisabled();
    // The pre-save summary in the displayed view is void: no Complete.
    expect(screen.queryByRole("button", { name: "Complete setup" })).toBeNull();

    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "play_configuration",
        configuration_revision: 1,
        configuration: { ...view({}).configuration, tone: "gritty" },
      }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Reload setup" }));
    expect(
      await screen.findByText(/Ask the GM below to summarize/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/were saved, but/)).toBeNull();
    expect(screen.getByLabelText("Tone")).toHaveValue("gritty");
    expect(mocks.submitSetup).toHaveBeenCalledTimes(1);
  });

  it("keeps a pasted sheet when its turn was not delivered", async () => {
    mocks.getRpgSetup.mockResolvedValue(
      view({
        phase: "character_creation",
        packages: [
          {
            package_uuid: PKG,
            name: "SRD",
            system: "d20",
            version: "5.2.1",
            schema_version: 1,
          },
        ],
      }),
    );
    const onSubmitTurn = vi.fn().mockResolvedValueOnce(false);
    renderPanel(onSubmitTurn);
    const box = await screen.findByLabelText("Completed character sheet");
    fireEvent.change(box, { target: { value: "Wizard 1, Elf, Sage" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit sheet" }));
    await waitFor(() => expect(onSubmitTurn).toHaveBeenCalledTimes(1));
    expect(box).toHaveValue("Wizard 1, Elf, Sage"); // kept for a retry
    onSubmitTurn.mockResolvedValueOnce(true);
    fireEvent.click(screen.getByRole("button", { name: "Submit sheet" }));
    await waitFor(() => expect(box).toHaveValue(""));
  });

  it("shows a stale or refused step and re-reads the authoritative view", async () => {
    mocks.getRpgSetup.mockResolvedValue(
      view({
        world_revision: 1,
        world_target: {
          turn_id: "22222222-2222-2222-2222-222222222222",
          world_revision: 1,
          understanding: "A desert.",
          schema_version: 1,
        },
      }),
    );
    mocks.confirmWorld.mockRejectedValue(
      new Error("the world understanding changed"),
    );
    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm world" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "the world understanding changed",
    );
    await waitFor(() => expect(mocks.getRpgSetup).toHaveBeenCalledTimes(2));
  });
});
