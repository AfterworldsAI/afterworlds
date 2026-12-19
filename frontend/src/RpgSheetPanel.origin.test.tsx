import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// CRD Issue 15d (#231) AC2: a stored Dragonborn with no Draconic Ancestry
// picks it through the sheet's ordinary repair: preview, then confirmation.

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  repairRpgSheet: vi.fn(),
  advanceRpgSheet: vi.fn(),
  setRpgPrimalPreference: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
const DRAGONBORN = "character_origins.dragonborn";
const RED = "origin_choice:draconic_ancestor:red";
const PROBLEM = `${DRAGONBORN}/draconic_ancestry offers the draconic ancestor choice that decides this character's damage resistances, and the sheet records none; choose one`;
// As the seam answers the preview (test_trait_grant_evidence.py).
const CHANGES = [
  `draconic ancestor red chosen at ${DRAGONBORN}/draconic_ancestry`,
  `resistance to fire damage from ${DRAGONBORN}/damage_resistance added`,
];

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 1,
    experience_points: 0,
    maximum_hp: 11,
    current_hp: 11,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: [],
    schema_version: 1,
    ...overrides,
  };
}

const UNPICKED = view({
  grant_problems: [
    {
      code: "missing_state",
      path: "damage_responses",
      detail: PROBLEM,
      schema_version: 1,
    },
  ],
  grant_choices: [
    {
      source: `${DRAGONBORN}/draconic_ancestry`,
      kind: "draconic ancestor",
      remaining: 1,
      options: [
        {
          key: "origin_choice:draconic_ancestor:black",
          label: "Black",
          schema_version: 1,
        },
        { key: RED, label: "Red", schema_version: 1 },
      ],
      schema_version: 1,
    },
  ],
});

const PREVIEW = {
  maximum_from: 11,
  maximum_to: 11,
  current_from: 11,
  current_to: 11,
  maximum_reduction: 0,
  held: false,
  grants: CHANGES,
  schema_version: 1 as const,
};

function renderPanel() {
  const onSheetChanged = vi.fn();
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSheetChanged={onSheetChanged}
    />,
  );
  return onSheetChanged;
}

describe("RpgSheetPanel origin choice (#231 AC2)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("previews the player's pick, writes it only on confirmation, and offers it no more", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNPICKED);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNPICKED, proposal: PREVIEW })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, grant_problems: [], proposal: PREVIEW }),
      );
    const onSheetChanged = renderPanel();
    expect(await screen.findByText(PROBLEM)).toBeTruthy();
    // Named as the origin choice it is, not as a proficiency.
    expect(
      screen.getByText(
        `${DRAGONBORN}/draconic_ancestry: choose 1 draconic ancestor`,
      ),
    ).toBeTruthy();
    const red = screen.getByLabelText("Red") as HTMLInputElement;
    expect(red.checked).toBe(false);
    fireEvent.click(red);
    // One value for the choice: the other closes.
    expect((screen.getByLabelText("Black") as HTMLInputElement).disabled).toBe(
      true,
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    // The preview lists every change and writes nothing.
    for (const change of CHANGES)
      expect(await screen.findByText(change)).toBeTruthy();
    expect(screen.getByText("Nothing else on the sheet changes.")).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(1);
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      choose: [RED],
      confirm: false,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [RED],
        confirm: true,
      }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    expect(screen.queryByLabelText("Red")).toBeNull();
    expect(screen.queryByText(PROBLEM)).toBeNull();
  });

  it("goes back from the preview without writing", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNPICKED);
    mocks.repairRpgSheet.mockResolvedValueOnce({
      ...UNPICKED,
      proposal: PREVIEW,
    });
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Red"));
    fireEvent.click(
      screen.getByRole("button", { name: "Review sheet changes" }),
    );
    fireEvent.click(await screen.findByRole("button", { name: "Back" }));
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", { name: "Review sheet changes" }),
    ).toBeTruthy();
  });
});
