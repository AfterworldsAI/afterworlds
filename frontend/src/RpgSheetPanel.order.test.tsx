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

// CRD Issue 15d (#231) AC2: a stored Cleric recording no Divine Order role
// picks one through the sheet's ordinary repair: preview, confirmation, and
// a stale confirmation that writes nothing and reloads the sheet.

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
const ORDER = "classes.cleric.divine_order";
const THAUMATURGE = `order_role:${ORDER}:thaumaturge:spells.guidance`;
const PROBLEM = `${ORDER} offers thaumaturge or protector and the sheet records neither; record the Sojourner's choice: thaumaturge as its one extra cantrip known cited to ${ORDER}/thaumaturge, or protector as its training cited to ${ORDER}/protector. A cantrip cited to the class does not choose a role`;
// As the seam answers the preview (test_order_role_sheet.py).
const CHANGES = [
  `thaumaturge chosen at ${ORDER}, with the cantrip spells.guidance`,
];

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

const UNPICKED = view({
  grant_problems: [
    {
      code: "missing_state",
      path: "spell_access",
      detail: PROBLEM,
      schema_version: 1,
    },
  ],
  grant_choices: [
    {
      source: ORDER,
      kind: "Divine Order role",
      remaining: 1,
      options: [
        {
          key: `order_role:${ORDER}:protector`,
          label: "Protector",
          schema_version: 1,
        },
        {
          key: THAUMATURGE,
          label: "Thaumaturge, with the cantrip Guidance",
          schema_version: 1,
        },
      ],
      schema_version: 1,
    },
  ],
});

const PREVIEW = {
  maximum_from: 9,
  maximum_to: 9,
  current_from: 9,
  current_to: 9,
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

async function previewThaumaturge() {
  expect(await screen.findByText(PROBLEM)).toBeTruthy();
  // Named as the role choice it is, not as a proficiency.
  expect(screen.getByText(`${ORDER}: choose 1 Divine Order role`)).toBeTruthy();
  fireEvent.click(
    screen.getByLabelText("Thaumaturge, with the cantrip Guidance"),
  );
  expect(
    (screen.getByLabelText("Protector") as HTMLInputElement).disabled,
  ).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Review sheet changes" }));
  for (const change of CHANGES)
    expect(await screen.findByText(change)).toBeTruthy();
  expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
    expected_sheet_revision: 1,
    hit_point_evidence: null,
    choose: [THAUMATURGE],
    confirm: false,
  });
}

describe("RpgSheetPanel Order role choice (#231 AC2)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
  });
  afterEach(cleanup);

  it("previews the role pick, writes it only on confirmation, and offers it no more", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNPICKED);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNPICKED, proposal: PREVIEW })
      .mockResolvedValueOnce(
        view({
          sheet_revision: 2,
          grant_problems: [],
          grant_choices: [],
          proposal: PREVIEW,
        }),
      );
    const onSheetChanged = renderPanel();
    await previewThaumaturge();
    expect(onSheetChanged).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
        expected_sheet_revision: 1,
        hit_point_evidence: null,
        choose: [THAUMATURGE],
        confirm: true,
      }),
    );
    expect((await screen.findByRole("status")).textContent).toBe(
      "Sheet repaired and saved.",
    );
    expect(onSheetChanged).toHaveBeenCalledTimes(1);
    expect(screen.queryByLabelText("Protector")).toBeNull();
    expect(screen.queryByText(PROBLEM)).toBeNull();
  });

  it("a stale confirmation writes nothing and shows the sheet again", async () => {
    mocks.getRpgSheet.mockResolvedValue(UNPICKED);
    mocks.repairRpgSheet
      .mockResolvedValueOnce({ ...UNPICKED, proposal: PREVIEW })
      .mockRejectedValueOnce(
        new ApiRequestError(409, {
          error_code: "sheet_revision_stale" as never,
          message:
            "The sheet changed since you reviewed it. Nothing was saved.",
          detail: null,
          schema_version: 1,
        }),
      );
    const onSheetChanged = renderPanel();
    await previewThaumaturge();
    fireEvent.click(screen.getByRole("button", { name: "Confirm repair" }));
    expect((await screen.findByRole("alert")).textContent).toBe(
      "The sheet changed since you reviewed it. Nothing was saved.",
    );
    // The authoritative sheet is re-read; the stale review is gone.
    await waitFor(() => expect(mocks.getRpgSheet).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole("button", { name: "Confirm repair" })).toBeNull();
    expect(onSheetChanged).not.toHaveBeenCalled();
  });
});
