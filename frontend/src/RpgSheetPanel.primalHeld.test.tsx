import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  setRpgPrimalPreference: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

function view(correction_held: boolean): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 3,
    experience_points: 2700,
    maximum_hp: 30,
    current_hp: 25,
    problems: [],
    asks: [],
    proposal: null,
    correction_held,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: [],
    primal_strength_options: ["perception", "stealth"],
    primal_strength: ["stealth"],
    schema_version: 1,
  };
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("the hidden-check preference while a correction is held", () => {
  it.each([
    [true, true],
    [false, false],
  ])("held %s: the preference form is disabled %s", async (held, disabled) => {
    mocks.getRpgSheet.mockResolvedValue(view(held));
    render(
      <RpgSheetPanel
        storyId="11111111-1111-1111-1111-111111111111"
        refreshKey={0}
        disabled={false}
        onSheetChanged={vi.fn()}
      />,
    );
    const stealth = (await screen.findByLabelText(
      "Stealth",
    )) as HTMLInputElement;
    // The stored preference stays visible either way.
    expect(stealth.checked).toBe(true);
    expect(stealth.disabled).toBe(disabled);
    expect(mocks.setRpgPrimalPreference).not.toHaveBeenCalled();
  });
});
