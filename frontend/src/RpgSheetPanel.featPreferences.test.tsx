import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RpgSheetView } from "./api/client";
import RpgSheetPanel from "./RpgSheetPanel";

// #231 M2: a level's feat picked on the sheet carries its hidden-roll
// preference (Alert's Initiative swap, Savage Attacker's reroll), chosen at
// the pick, sent with the preview and the confirm; unset keeps the default.

const mocks = vi.hoisted(() => ({
  getRpgSheet: vi.fn(),
  repairRpgSheet: vi.fn(),
  advanceRpgSheet: vi.fn(),
}));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: mocks };
});

const STORY = "11111111-1111-1111-1111-111111111111";
type Choice = NonNullable<RpgSheetView["grant_choices"]>[number];
const SLOT = "feat_legality:classes.fighter:4";
const ALERT = `${SLOT}:feats.alert`;
const SAVAGE = `${SLOT}:feats.savage_attacker`;
const TOUGH = `${SLOT}:feats.tough`;

const option = (key: string, label: string) => ({
  key,
  label,
  schema_version: 1 as const,
});

const CHOICES: Choice[] = [
  {
    source: "Fighter level 4",
    kind: "feat",
    remaining: 1,
    options: [
      option(ALERT, "Alert"),
      option(SAVAGE, "Savage Attacker"),
      option(TOUGH, "Tough"),
    ],
    schema_version: 1,
  },
];

function view(overrides: Partial<RpgSheetView> = {}): RpgSheetView {
  return {
    sheet_revision: 1,
    level: 4,
    experience_points: 2700,
    maximum_hp: 36,
    current_hp: 36,
    problems: [],
    asks: [],
    proposal: null,
    correction_held: false,
    heroic_inspiration_preference_offered: false,
    advancement_available: false,
    advancement_blockers: [],
    grant_choices: CHOICES,
    feat_preference_offers: ["feats.alert", "feats.savage_attacker"],
    schema_version: 1,
    ...overrides,
  };
}

const PROPOSAL = {
  maximum_from: 36,
  maximum_to: 36,
  current_from: 36,
  current_to: 36,
  maximum_reduction: 0,
  held: false,
  grants: ["Feat chosen"],
  schema_version: 1 as const,
};

function renderPanel() {
  render(
    <RpgSheetPanel
      storyId={STORY}
      refreshKey={0}
      disabled={false}
      onSheetChanged={vi.fn()}
    />,
  );
}

const box = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
const reviewButton = () =>
  fireEvent.click(screen.getByRole("button", { name: "Review sheet changes" }));
const sent = (choose: string, extra: object = {}) => ({
  expected_sheet_revision: 1,
  hit_point_evidence: null,
  choose: [choose],
  ...extra,
  confirm: false,
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("a feat's hidden-roll preference picked at gain (#231 M2)", () => {
  it.each([
    {
      feat: "Alert",
      key: ALERT,
      keep: "Keep your own Initiative",
      opt: "Swap to the highest willing ally's Initiative, and agree to any swap that raises yours",
      field: { alert_hidden_initiative: "take_higher" },
    },
    {
      feat: "Savage Attacker",
      key: SAVAGE,
      keep: "Do not use it",
      opt: "Roll the damage dice twice and use the higher roll",
      field: { savage_attacker_hidden_hit: "use" },
    },
  ])(
    "$feat: shown only once picked, default unset, opt-in previewed and confirmed",
    async ({ feat, key, keep, opt, field }) => {
      mocks.getRpgSheet.mockResolvedValue(view());
      mocks.repairRpgSheet.mockResolvedValue(view({ proposal: PROPOSAL }));
      renderPanel();
      await screen.findByText(/Fighter level 4: choose 1 feat/);
      expect(screen.queryByLabelText(keep)).toBeNull();
      fireEvent.click(box(feat));
      expect(box(keep).checked).toBe(true);
      // The default sends nothing: the preference is opt-in.
      reviewButton();
      await waitFor(() =>
        expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, sent(key)),
      );
      cleanup();
      vi.clearAllMocks();
      mocks.getRpgSheet.mockResolvedValue(view());
      mocks.repairRpgSheet.mockResolvedValue(view({ proposal: PROPOSAL }));
      renderPanel();
      await screen.findByText(/Fighter level 4: choose 1 feat/);
      fireEvent.click(box(feat));
      fireEvent.click(box(opt));
      reviewButton();
      await waitFor(() =>
        expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(
          STORY,
          sent(key, field),
        ),
      );
      fireEvent.click(
        await screen.findByRole("button", { name: "Confirm repair" }),
      );
      await waitFor(() =>
        expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, {
          ...sent(key, field),
          confirm: true,
        }),
      );
    },
  );

  it("asks nothing for an unpicked, other or untyped feat", async () => {
    mocks.getRpgSheet.mockResolvedValue(view({ feat_preference_offers: [] }));
    mocks.repairRpgSheet.mockResolvedValue(view());
    renderPanel();
    await screen.findByText(/Fighter level 4: choose 1 feat/);
    fireEvent.click(box("Alert"));
    expect(screen.queryByText(/hidden Initiative/)).toBeNull();
    fireEvent.click(box("Alert"));
    fireEvent.click(box("Tough"));
    expect(screen.queryByText(/hidden/)).toBeNull();
    reviewButton();
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, sent(TOUGH)),
    );
  });

  it("drops a chosen preference when its feat is unpicked", async () => {
    mocks.getRpgSheet.mockResolvedValue(view());
    mocks.repairRpgSheet.mockResolvedValue(view());
    renderPanel();
    await screen.findByText(/Fighter level 4: choose 1 feat/);
    fireEvent.click(box("Alert"));
    fireEvent.click(
      box(
        "Swap to the highest willing ally's Initiative, and agree to any swap that raises yours",
      ),
    );
    fireEvent.click(box("Alert"));
    fireEvent.click(box("Tough"));
    reviewButton();
    await waitFor(() =>
      expect(mocks.repairRpgSheet).toHaveBeenLastCalledWith(STORY, sent(TOUGH)),
    );
  });
});
