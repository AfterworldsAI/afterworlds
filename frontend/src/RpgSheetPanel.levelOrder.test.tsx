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

// CRD Issue 15d (#231) M1 AC2: a legacy multiclass sheet records no level
// order. The panel asks for each level's class, offering a class only while
// it has levels left to place, and sends the order through the ordinary
// repair preview and confirmation. Nothing is pre-filled or inferred.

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

const STORY = "33333333-3333-3333-3333-333333333333";
const WIZ = "classes.wizard";
const FTR = "classes.fighter";

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 0,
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

const ASK = [
  { class_record_key: WIZ, levels: 2, schema_version: 1 as const },
  { class_record_key: FTR, levels: 1, schema_version: 1 as const },
];

const RECORDED = `Level order recorded: level 1 ${FTR}, level 2 ${WIZ}, level 3 ${WIZ}`;

const PREVIEW = {
  maximum_from: 9,
  maximum_to: 9,
  current_from: 9,
  current_to: 9,
  maximum_reduction: 0,
  held: false,
  grants: [RECORDED],
  schema_version: 1 as const,
};

const level = (n: number) =>
  screen.getByLabelText(`Level ${n}`) as HTMLSelectElement;
const offered = (n: number) =>
  Array.from(level(n).options)
    .map((o) => o.value)
    .filter(Boolean);

describe("RpgSheetPanel level order of a legacy multiclass sheet (#231)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("asks each level's class within the held counts, then sends it", async () => {
    const open = view({ level_order_ask: ASK });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...open, proposal: PREVIEW })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, level: 3, proposal: PREVIEW }),
      );
    render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );

    const review = await screen.findByRole("button", {
      name: "Review level order",
    });
    // Nothing is chosen for the player.
    expect([level(1).value, level(2).value, level(3).value]).toEqual([
      "",
      "",
      "",
    ]);
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(level(1), { target: { value: FTR } });
    // The Fighter's one level is placed: later levels offer only the Wizard.
    expect(offered(2)).toEqual([WIZ]);
    fireEvent.change(level(2), { target: { value: WIZ } });
    expect((review as HTMLButtonElement).disabled).toBe(true);
    fireEvent.change(level(3), { target: { value: WIZ } });
    fireEvent.click(review);
    expect(await screen.findByText(RECORDED)).toBeTruthy();
    expect(
      screen.getByText(
        "Once saved, the recorded level order cannot be changed.",
      ),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      level_order: [FTR, WIZ, WIZ],
      confirm: false,
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        level_order: [FTR, WIZ, WIZ],
        confirm: true,
      }),
    );
    expect(await screen.findByText("Sheet repaired and saved.")).toBeTruthy();
  });

  it("fills in a single class's only order for the player to review", async () => {
    const open = view({
      level_order_ask: [
        { class_record_key: FTR, levels: 2, schema_version: 1 as const },
      ],
    });
    mocks.getRpgSheet.mockResolvedValue(open);
    mocks.repairRpgSheet.mockResolvedValueOnce({
      ...open,
      proposal: {
        ...PREVIEW,
        grants: [`Level order recorded: level 1 ${FTR}, level 2 ${FTR}`],
      },
    });
    render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    const review = await screen.findByRole("button", {
      name: "Review level order",
    });
    expect([level(1).value, level(2).value]).toEqual([FTR, FTR]);
    fireEvent.click(review);
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        level_order: [FTR, FTR],
        confirm: false,
      }),
    );
  });

  it("shows no order form on a sheet that records its order", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ level: 3 }));
    render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: "Review level order" })).toBe(
      null,
    );
  });
});
