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

// CRD Issue 15d (#231) M1 AC2: two identical faulty class cantrips are one
// choice taking two picks (order_roles.choices), so both are repaired in one
// request; the panel sends the choice whole, never half of it.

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

const STORY = "22222222-2222-2222-2222-222222222222";
const STEM = "class_cantrip:classes.cleric:-:spells.fire_bolt:";
const LIGHT = `${STEM}spells.light`;
const MENDING = `${STEM}spells.mending`;
const THAUMATURGY = `${STEM}spells.thaumaturgy`;

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 1,
    experience_points: 0,
    maximum_hp: 9,
    current_hp: 9,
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

type Choice = NonNullable<RpgSheetView["grant_choices"]>[number];

const TWICE: Choice = {
  source: "classes.cleric",
  kind: "cantrips in place of Fire Bolt (recorded 2 times)",
  remaining: 2,
  options: [
    { key: LIGHT, label: "Light", schema_version: 1 },
    { key: MENDING, label: "Mending", schema_version: 1 },
    { key: THAUMATURGY, label: "Thaumaturgy", schema_version: 1 },
  ],
  schema_version: 1,
};

const PREVIEW = {
  maximum_from: 9,
  maximum_to: 9,
  current_from: 9,
  current_to: 9,
  maximum_reduction: 0,
  held: false,
  grants: [
    "classes.cleric cantrip spells.fire_bolt from classes.cleric replaced by spells.light",
    "classes.cleric cantrip spells.fire_bolt from classes.cleric replaced by spells.mending",
  ],
  schema_version: 1 as const,
};

const checkbox = (label: string) =>
  screen.getByLabelText(label) as HTMLInputElement;

describe("RpgSheetPanel identical faulty cantrips (#231)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("asks for both picks in one choice and sends them together", async () => {
    const open = view({ grant_choices: [TWICE] });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...open, proposal: PREVIEW })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, grant_choices: [], proposal: PREVIEW }),
      );
    render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );

    const legend = await screen.findByText(
      "classes.cleric: choose 2 cantrips in place of Fire Bolt (recorded 2 times)",
    );
    expect(legend.tagName).toBe("LEGEND");
    const review = screen.getByRole("button", { name: "Review sheet changes" });
    fireEvent.click(checkbox("Light"));
    // Half of the choice is not sent.
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(checkbox("Mending"));
    expect(checkbox("Thaumaturgy").disabled).toBe(true);
    fireEvent.click(review);
    for (const change of PREVIEW.grants)
      expect(await screen.findByText(change)).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      choose: [LIGHT, MENDING],
      confirm: false,
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [LIGHT, MENDING],
        confirm: true,
      }),
    );
  });
});
