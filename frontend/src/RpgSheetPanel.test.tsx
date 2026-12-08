import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiRequestError } from "./api/client";
import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  repairRpgSheet: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
// Both reasons, as on a binding without C14's typed table; on C14 only the award reason remains.
const BLOCKERS = [
  "A level is gained when Experience Points reach the table's total.",
  "A player cannot award their own level.",
];

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 2,
    experience_points: 0,
    maximum_hp: 18,
    current_hp: 18,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    advancement_available: false,
    advancement_blockers: BLOCKERS,
    schema_version: 1,
    ...overrides,
  };
}

const UNEVIDENCED = view({
  maximum_hp: 7,
  current_hp: 7,
  problems: [
    {
      code: "missing_state",
      path: "hit_point_gains",
      detail: "record how each level's Hit Points were gained",
      schema_version: 1,
    },
  ],
  asks: [
    {
      level: 1,
      class_record_key: "classes.fighter",
      die: null,
      fixed_allowed: true,
      schema_version: 1,
    },
    {
      level: 2,
      class_record_key: "classes.fighter",
      die: "d10",
      fixed_allowed: true,
      schema_version: 1,
    },
  ],
});

const PROPOSAL = {
  maximum_from: 7,
  maximum_to: 19,
  current_from: 7,
  current_to: 7,
  maximum_reduction: 0,
  held: false,
  schema_version: 1 as const,
};

function renderPanel(disabled = false) {
  const onSheetChanged = vi.fn();
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={disabled}
      onSheetChanged={onSheetChanged}
    />,
  );
  return onSheetChanged;
}

function refusal(status: number, code: string, message: string, problems = "") {
  return new ApiRequestError(status, {
    error_code: code as never,
    message,
    detail: problems ? { problems } : null,
    schema_version: 1,
  });
}

describe("RpgSheetPanel (CRD Issue 15d, AC2)", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(cleanup);

  it("says why no level can be gained and offers no way to gain one", async () => {
    mocks.getRpgSheet.mockResolvedValue(view());
    renderPanel();
    expect(await screen.findByText("Not available yet.")).toBeTruthy();
    for (const reason of BLOCKERS)
      expect(screen.getByText(reason)).toBeTruthy();
    expect(screen.getByText(/18 matches this character/)).toBeTruthy();
    // A legal sheet has nothing to repair, and there is no level-up control.
    expect(screen.queryAllByRole("button")).toEqual([]);
    expect(mocks.repairRpgSheet).not.toHaveBeenCalled();
  });

  it("previews the evidence, then saves exactly what was reviewed", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNEVIDENCED, proposal: PROPOSAL })
      .mockResolvedValueOnce(
        view({ sheet_revision: 2, maximum_hp: 19, current_hp: 7 }),
      );
    const onSheetChanged = renderPanel();
    const reviewButton = (await screen.findByRole("button", {
      name: "Review repair",
    })) as HTMLButtonElement;
    // The player chooses for every rolled level before anything is sent.
    expect(reviewButton.disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Rolled d10"));
    const result = screen.getByLabelText(
      "d10 result for level 2, before modifiers",
    );
    fireEvent.change(result, { target: { value: "11" } });
    expect(reviewButton.disabled).toBe(true); // not a d10 result
    fireEvent.change(result, { target: { value: "7" } });
    fireEvent.click(reviewButton);

    const evidence = [{ method: "level_1" }, { method: "rolled", roll: 7 }];
    await screen.findByText(/Hit Point maximum: 7 becomes 19\./);
    expect(screen.getByText(/Current Hit Points stays 7\./)).toBeTruthy();
    expect(screen.queryByText(/reduced this character's maximum/)).toBeNull();
    expect(
      screen.getByText(/Nothing else on the sheet changes\./),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(1);
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: evidence,
      confirm: false,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: evidence,
      confirm: true,
    });
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/19 matches this character/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
  });

  it("offers the fixed value and corrects a maximum from recorded evidence", async () => {
    const wrong = view({
      maximum_hp: 30,
      current_hp: 25,
      problems: [
        {
          code: "inconsistent",
          path: "hit_points.maximum",
          detail: "maximum 30 is not the 18 this build states",
          schema_version: 1,
        },
      ],
      proposal: {
        ...PROPOSAL,
        maximum_from: 30,
        maximum_to: 18,
        current_from: 25,
        // A recorded reduction of 10 keeps: 18 - 10 = 8, not 18.
        current_to: 8,
        maximum_reduction: 10,
      },
    });
    mocks.getRpgSheet.mockResolvedValue(wrong);
    mocks.repairRpgSheet.mockResolvedValue(view({ sheet_revision: 2 }));
    renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review repair" }),
    );
    // Reviewing recorded evidence needs no request; nothing is written yet.
    expect(screen.getByText(/Hit Point maximum: 30 becomes 18\./)).toBeTruthy();
    expect(screen.getByText(/Current Hit Points: 25 becomes 8\./)).toBeTruthy();
    expect(
      screen.getByText(
        /reduced this character's maximum by 10, so they can have at most 8 Hit Points until it ends\./,
      ),
    ).toBeTruthy();
    expect(mocks.repairRpgSheet).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await screen.findByRole("status");
    expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      confirm: true,
    });
  });

  it("sends a correction the reduction would empty to the GameMaster, with no outcome to choose", async () => {
    const wrong = view({
      maximum_hp: 30,
      current_hp: 25,
      proposal: {
        ...PROPOSAL,
        maximum_from: 30,
        maximum_to: 8,
        current_from: 25,
        current_to: 25,
        maximum_reduction: 10,
        held: true,
      },
    });
    mocks.getRpgSheet.mockResolvedValue(wrong);
    mocks.repairRpgSheet.mockResolvedValue({
      ...wrong,
      proposal: null,
      correction_held: true,
    });
    const onSheetChanged = renderPanel();
    fireEvent.click(
      await screen.findByRole("button", { name: "Review repair" }),
    );
    expect(
      screen.getByText(/for the GameMaster to settle, not you/),
    ).toBeTruthy();
    // The only choices are to send it or go back: no outcome, no confirm.
    expect(
      screen.getAllByRole("button").map((button) => button.textContent),
    ).toEqual(["Send to the GameMaster", "Back"]);
    fireEvent.click(
      screen.getByRole("button", { name: "Send to the GameMaster" }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sent to the GameMaster. Nothing on the sheet has changed.",
    );
    expect(mocks.repairRpgSheet).toHaveBeenCalledWith(STORY, {
      expected_sheet_revision: 1,
      hit_point_evidence: null,
      confirm: true,
    });
    expect(onSheetChanged).not.toHaveBeenCalled();
    expect(screen.getByText(/waiting for the GameMaster/)).toBeTruthy();
    expect(screen.queryAllByRole("button")).toEqual([]);
  });

  it("re-reads a sheet that changed elsewhere and replays nothing", async () => {
    mocks.getRpgSheet
      .mockResolvedValueOnce(UNEVIDENCED)
      .mockResolvedValue(view({ sheet_revision: 2, maximum_hp: 19 }));
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNEVIDENCED, proposal: PROPOSAL })
      .mockRejectedValueOnce(
        refusal(
          409,
          "sheet_revision_stale",
          "The sheet changed since you reviewed it. Nothing was saved.",
        ),
      );
    const onSheetChanged = renderPanel();
    fireEvent.click(await screen.findByLabelText("Fixed value"));
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm repair" }),
    );
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The sheet changed since you reviewed it. Nothing was saved.",
    );
    // The authoritative sheet is shown; the stale review is gone.
    await screen.findByText(/19 matches this character/);
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
    expect(mocks.repairRpgSheet).toHaveBeenCalledTimes(2);
    expect(onSheetChanged).not.toHaveBeenCalled();
  });

  it("shows why a repair was refused and keeps the form", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    mocks.repairRpgSheet.mockRejectedValue(
      refusal(
        422,
        "validation_failed",
        "The sheet was not changed.",
        "the Constitution modifier is not established",
      ),
    );
    renderPanel();
    fireEvent.click(await screen.findByLabelText("Fixed value"));
    fireEvent.click(screen.getByRole("button", { name: "Review repair" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The sheet was not changed. (the Constitution modifier is not established)",
    );
    expect(screen.getByRole("button", { name: "Review repair" })).toBeTruthy();
  });

  it("waits while a turn or roll is in progress", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNEVIDENCED);
    renderPanel(true);
    const fixed = (await screen.findByLabelText(
      "Fixed value",
    )) as HTMLInputElement;
    expect(fixed.closest("fieldset")?.disabled).toBe(true);
    const button = screen.getByRole("button", {
      name: "Review repair",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
  });

  it("says nothing for a story with no accepted character", async () => {
    mocks.getRpgSheet.mockRejectedValue(
      refusal(409, "setup_required", "This story has no accepted sheet yet."),
    );
    const { container } = render(
      <RpgSheetPanel
        storyId={STORY}
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalled());
    await Promise.resolve();
    expect(container.textContent).toBe("");
  });

  it("shows a sheet that cannot be read", async () => {
    mocks.getRpgSheet.mockRejectedValue(
      refusal(
        409,
        "sheet_authority_unavailable",
        "This character's Rules Package binding is not current.",
      ),
    );
    renderPanel();
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toBe(
        "This character's Rules Package binding is not current.",
      ),
    );
  });
});
