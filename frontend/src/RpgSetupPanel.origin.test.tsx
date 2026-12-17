import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RpgSetupView } from "./api/client";
import RpgSetupPanel from "./RpgSetupPanel";

// CRD Issue 15d (#231) AC2: an unmade origin choice is the Sojourner's own,
// picked on the setup screen, reviewed as a new candidate, then accepted.

const mocks = vi.hoisted(() => ({
  getRpgSetup: vi.fn(),
  confirmWorld: vi.fn(),
  selectRulesPackage: vi.fn(),
  acceptCharacter: vi.fn(),
  chooseOrigin: vi.fn(),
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
const SOURCE = "character_origins.dragonborn/draconic_ancestry";
const PROBLEM =
  "missing_state at damage_responses: character_origins.dragonborn/draconic_ancestry offers the draconic ancestor choice that decides this character's damage resistances, and the sheet records none; choose one";

function candidateView(
  revision: number,
  candidate: Partial<NonNullable<RpgSetupView["candidate"]>>,
): RpgSetupView {
  return {
    phase: "character_creation",
    play_status: "setup",
    world_revision: 1,
    world_target: null,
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
    candidate: {
      revision,
      path: "gm_led",
      sheet: [
        {
          label: "Species",
          value: '{"record_key":"character_origins.dragonborn"}',
          schema_version: 1,
        },
      ],
      unresolved: [],
      problems: [],
      persistent_rage_preference_offered: false,
      heroic_inspiration_preference_offered: false,
      relentless_endurance_preference_offered: false,
      heroic_warrior_preference_offered: false,
      schema_version: 1,
      ...candidate,
    },
    schema_version: 1,
  };
}

const UNPICKED = candidateView(3, {
  problems: [PROBLEM],
  origin_choices: [
    {
      source: SOURCE,
      kind: "draconic ancestor",
      remaining: 1,
      options: [
        {
          key: "origin_choice:draconic_ancestor:black",
          label: "Black",
          schema_version: 1,
        },
        {
          key: "origin_choice:draconic_ancestor:red",
          label: "Red",
          schema_version: 1,
        },
      ],
      schema_version: 1,
    },
  ],
});

const PICKED = candidateView(4, {
  notes: [
    `Chosen by the Sojourner: draconic ancestor red chosen at ${SOURCE}`,
    "Chosen by the Sojourner: resistance to fire damage added",
  ],
});

function renderPanel() {
  const onSetupChanged = vi.fn();
  render(
    <RpgSetupPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSubmitTurn={vi.fn().mockResolvedValue(true)}
      onSetupChanged={onSetupChanged}
    />,
  );
  return onSetupChanged;
}

describe("RpgSetupPanel origin choice (#231 AC2)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("offers the unmade choice, records only the player's pick, then shows it for review before Accept", async () => {
    mocks.getRpgSetup.mockResolvedValue(UNPICKED);
    mocks.chooseOrigin.mockResolvedValue(PICKED);
    mocks.acceptCharacter.mockResolvedValue(
      candidateView(4, {}) as RpgSetupView,
    );
    const onSetupChanged = renderPanel();
    // The problem is named, and Accept waits for it.
    expect(await screen.findByText(PROBLEM)).toBeTruthy();
    const accept = screen.getByRole("button", { name: "Accept character" });
    expect(accept).toBeDisabled();
    // Nothing is preselected or inferred: the player picks.
    const red = screen.getByRole("radio", { name: "Red" });
    expect(red).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "Black" })).not.toBeChecked();
    const record = screen.getByRole("button", { name: "Record my choice" });
    expect(record).toBeDisabled();
    fireEvent.click(red);
    expect(record).toBeEnabled();
    expect(mocks.chooseOrigin).not.toHaveBeenCalled();
    fireEvent.click(record);
    await waitFor(() =>
      expect(mocks.chooseOrigin).toHaveBeenCalledWith(STORY, 3, [
        "origin_choice:draconic_ancestor:red",
      ]),
    );
    expect(onSetupChanged).toHaveBeenCalledTimes(1);
    // The new revision lists what the pick changed; Accept is the
    // confirmation and has not been sent.
    expect(
      await screen.findByText(
        "Chosen by the Sojourner: resistance to fire damage added",
      ),
    ).toBeTruthy();
    expect(screen.getByText(/revision 4/)).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Record my choice" }),
    ).toBeNull();
    expect(mocks.acceptCharacter).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Accept character" }));
    await waitFor(() =>
      expect(mocks.acceptCharacter).toHaveBeenCalledWith(STORY, 4, {
        primal_strength: [],
      }),
    );
  });

  it("shows a refused pick and keeps the displayed candidate", async () => {
    mocks.getRpgSetup.mockResolvedValue(UNPICKED);
    mocks.chooseOrigin.mockRejectedValue(
      new Error(
        "the character candidate changed; review the latest candidate first",
      ),
    );
    renderPanel();
    fireEvent.click(await screen.findByRole("radio", { name: "Black" }));
    fireEvent.click(screen.getByRole("button", { name: "Record my choice" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(
      /candidate changed/,
    );
    // Re-read the authoritative view; nothing was accepted.
    await waitFor(() => expect(mocks.getRpgSetup).toHaveBeenCalledTimes(2));
    expect(mocks.acceptCharacter).not.toHaveBeenCalled();
  });
});
