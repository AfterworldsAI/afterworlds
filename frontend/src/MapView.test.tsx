import type { MapSnapshot } from "./mapModel";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { PlayerRoute, SceneView } from "./api/client";
import scene from "./fixtures/millYardScene.json";
import cave from "./fixtures/sunkenCaveScene.json";
import MapView from "./MapView";
import { DARK, LIGHT } from "./mapPalette";
import { ThemeContext } from "./theme";

const view = scene as unknown as SceneView;

const mocks = vi.hoisted(() => ({ getScene: vi.fn() }));

vi.mock("./api/client", async () => {
  const actual =
    await vi.importActual<typeof import("./api/client")>("./api/client");
  return { ...actual, api: { getScene: mocks.getScene } };
});

function way(letter: string, label: string, squares: string[]): PlayerRoute {
  return {
    schema_version: 1,
    letter,
    summary: `by the ${label}`,
    squares,
    via_label: label,
    area_label: "the mill",
    map_revision: 1,
  };
}

const CHOICE = [
  way("A", "mill door", ["B5", "C5", "D5"]),
  way("B", "loading bay", ["B5", "C6", "D7"]),
];

function tapSquare(container: HTMLElement, square: string) {
  const el = container.querySelector(`[data-square="${square}"]`);
  if (!el) throw new Error(`no square ${square}`);
  fireEvent.click(el);
}

describe("MapView (issue #211)", () => {
  beforeEach(() => {
    localStorage.clear();
    mocks.getScene.mockReset();
    mocks.getScene.mockResolvedValue(view);
  });

  it("shows nothing for a story with no active scene", async () => {
    mocks.getScene.mockResolvedValue(null);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn()}
      />,
    );
    await waitFor(() => expect(mocks.getScene).toHaveBeenCalled());
    expect(container.querySelector("section")).toBeNull();
  });

  it("opening and closing the map only reads the view", async () => {
    const onSendMove = vi.fn();
    render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    const show = await screen.findByRole("button", { name: "Show map" });
    expect(screen.queryByRole("img")).toBeNull();
    fireEvent.click(show);
    expect(screen.getByRole("img", { name: /mill yard/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Hide map" }));
    expect(screen.queryByRole("img")).toBeNull();
    expect(mocks.getScene).toHaveBeenCalledTimes(1);
    expect(onSendMove).not.toHaveBeenCalled();
  });

  it("auto-open is a saved view preference that only opens the map", async () => {
    const first = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn()}
      />,
    );
    fireEvent.click(
      await screen.findByRole("checkbox", {
        name: /open the map automatically/i,
      }),
    );
    first.unmount();
    render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn()}
      />,
    );
    expect(await screen.findByRole("img")).toBeInTheDocument();
    expect(mocks.getScene).toHaveBeenCalledTimes(2);
  });

  it("a Branching story's sketched rooms show in words, with nothing to draw", async () => {
    // The scene a real Branching story leaves (issue #211 M4): its rooms are
    // only described, so the paper shows their outlines and the words say
    // what the story told of each.
    mocks.getScene.mockResolvedValue(cave as unknown as SceneView);
    localStorage.setItem("afterworlds:map-auto-open", "true");
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn()}
      />,
    );
    await screen.findByRole("img");
    const told = screen.getByLabelText("What the story has told of");
    expect(told).toHaveTextContent("cave floor");
    expect(told).toHaveTextContent("You are here");
    expect(told).toHaveTextContent("sinkhole: a pit 10 ft across, 20 ft deep");
    expect(told).toHaveTextContent("rope, beside high ledge");
    expect(
      container.querySelector('[data-sketch="cave-mouth"]'),
    ).not.toBeNull();
    expect(screen.queryByRole("button", { name: "Send move" })).toBeNull();
  });

  it("shades reachable squares and hides nothing it wasn't sent", async () => {
    localStorage.setItem("afterworlds:map-auto-open", "true");
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn()}
      />,
    );
    await screen.findByRole("img");
    expect(container.querySelector('[data-reach="E5"]')).not.toBeNull();
    expect(container.innerHTML).not.toMatch(/hidden-pit|lurker|secret/);
  });

  it("a far tap draws the route and Send move posts it with the view hash", async () => {
    localStorage.setItem("afterworlds:map-auto-open", "true");
    const onSendMove = vi.fn().mockResolvedValue(true);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    tapSquare(container, "H5");
    expect(screen.getByText(/Route to H5 \(30 ft\)/)).toBeInTheDocument();
    expect(screen.getByTestId("route")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Disengage" }));
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalledTimes(1));
    expect(onSendMove).toHaveBeenCalledWith({
      squares: ["B5", "C5", "D5", "E5", "F5", "G5", "H5"],
      dash: false,
      disengage: true,
      view_hash: view.view_hash,
      schema_version: 1,
    });
    await waitFor(() => expect(screen.queryByTestId("route")).toBeNull());
  });

  it("a route past the mover's speed waits for a tapped Dash", async () => {
    localStorage.setItem("afterworlds:map-auto-open", "true");
    // The whole yard is within 30 ft of Kael, so this view has the server
    // say H5 needs Dash (display logic only; the server prices every move).
    mocks.getScene.mockResolvedValue({
      ...view,
      allowance: {
        ...view.allowance!,
        speed_ft: 20,
        warnings: { H5: "uses your Dash" },
      },
    });
    const far = ["H5"];
    const onSendMove = vi.fn().mockResolvedValue(true);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    tapSquare(container, far[0] ?? "H5");
    expect(screen.getByText("This route needs a Dash.")).toBeInTheDocument();
    const send = screen.getByRole("button", { name: "Send move" });
    expect(send).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: "Dash" }));
    expect(send).toBeEnabled();
  });

  it("a Branching move is judged by the story, with no cost, Dash or Disengage", async () => {
    // ADR-015 Decision 14: nothing is priced in Branching.
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockResolvedValue({
      ...view,
      allowance: { ...view.allowance!, speed_ft: 0, dash_ft: 0, judged: true },
    });
    const onSendMove = vi.fn().mockResolvedValue(true);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    expect(
      screen.getByText(/The story judges how far you get\./),
    ).toBeInTheDocument();
    tapSquare(container, "D5");
    expect(
      screen.getByText("Route to D5. The story judges how far you get."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("checkbox", { name: "Dash" })).toBeNull();
    expect(screen.queryByRole("checkbox", { name: "Disengage" })).toBeNull();
    expect(screen.queryByText(/ ft\)/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() =>
      expect(onSendMove).toHaveBeenCalledWith(
        expect.objectContaining({ squares: ["B5", "C5", "D5"], dash: false }),
      ),
    );
  });

  it("takes the Dash requirement from the server, not the walking Speed", async () => {
    // Codex round 7: Speed 10 with Swim Speed 60 swims 30 ft without Dash,
    // so a cost past speed_ft alone doesn't need it.
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockResolvedValue({
      ...view,
      allowance: { ...view.allowance!, speed_ft: 10, warnings: {} },
    });
    const onSendMove = vi.fn().mockResolvedValue(true);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    tapSquare(container, "H5");
    expect(screen.queryByText("This route needs a Dash.")).toBeNull();
    expect(screen.getByRole("button", { name: "Send move" })).toBeEnabled();
    const shade = container.querySelector('[data-reach="H5"]');
    expect(shade?.getAttribute("fill")).toBe("#9fd4a6");
  });

  it("gives the server's figures only for the route it priced", async () => {
    // Codex round 9: cost and Dash depend on the way taken, so a hand-drawn
    // route that isn't the priced one is left for the server to price.
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockResolvedValue({
      ...view,
      allowance: { ...view.allowance!, warnings: { H5: "uses your Dash" } },
    });
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={vi.fn().mockResolvedValue(true)}
      />,
    );
    await screen.findByRole("img");
    for (const sq of ["B5", "C4", "D4", "E4", "F4", "G4", "H5"]) {
      tapSquare(container, sq);
    }
    expect(
      screen.getByText(/Route to H5\. Sojourn prices this route/),
    ).toBeInTheDocument();
    expect(screen.queryByText("This route needs a Dash.")).toBeNull();
    expect(screen.getByRole("button", { name: "Send move" })).toBeEnabled();
    // The priced route to H5 gets its cost and its Dash requirement.
    fireEvent.click(screen.getByRole("button", { name: "Clear route" }));
    tapSquare(container, "H5");
    expect(screen.getByText(/Route to H5 \(30 ft\)\./)).toBeInTheDocument();
    expect(screen.getByText("This route needs a Dash.")).toBeInTheDocument();
  });

  it("keeps the route when the server doesn't take the move", async () => {
    localStorage.setItem("afterworlds:map-auto-open", "true");
    const onSendMove = vi.fn().mockResolvedValue(false);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    tapSquare(container, "D3");
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(screen.getByTestId("route")).toBeInTheDocument();
  });

  it("pops up for a route choice, then goes back to how it was", async () => {
    const props = {
      storyId: "s",
      refreshKey: 0,
      disabled: false,
      onSendMove: vi.fn(),
    };
    const { container, rerender } = render(<MapView {...props} />);
    await screen.findByRole("button", { name: "Show map" });
    expect(screen.queryByRole("img")).toBeNull();
    rerender(<MapView {...props} routeChoice={CHOICE} />);
    expect(await screen.findByRole("img")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Which way did you mean? Path A: by the mill door; Path B: by the loading bay",
    );
    for (const letter of ["A", "B"]) {
      const drawn = container.querySelector(
        `[data-testid="route-choice-${letter}"]`,
      );
      expect(drawn).not.toBeNull();
      expect(drawn?.textContent).toBe(letter);
    }
    // Answered: the map closes again, and the saved preference is untouched.
    rerender(<MapView {...props} routeChoice={[]} />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(
      screen.getByRole("checkbox", { name: /open the map automatically/i }),
    ).not.toBeChecked();
    expect(localStorage.length).toBe(0);
  });

  it("a map the Sojourner had open stays open after the choice", async () => {
    const props = {
      storyId: "s",
      refreshKey: 0,
      disabled: false,
      onSendMove: vi.fn(),
    };
    const { container, rerender } = render(<MapView {...props} />);
    fireEvent.click(await screen.findByRole("button", { name: "Show map" }));
    rerender(<MapView {...props} routeChoice={CHOICE} />);
    rerender(<MapView {...props} routeChoice={[]} />);
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(
      container.querySelector('[data-testid^="route-choice-"]'),
    ).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
  });
});

describe("MapView in each look (dark mode)", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockReset();
    mocks.getScene.mockResolvedValue(view);
  });

  function drawIn(theme: "light" | "dark") {
    return render(
      <ThemeContext.Provider
        value={{ choice: theme, theme, setChoice: vi.fn() }}
      >
        <MapView
          storyId="s"
          refreshKey={0}
          disabled={false}
          onSendMove={vi.fn()}
          routeChoice={CHOICE}
        />
      </ThemeContext.Provider>,
    );
  }

  /** Everything drawn on the map apart from its colours. */
  function shapes(container: HTMLElement): string {
    const svg = container.querySelector("svg")!.cloneNode(true) as Element;
    svg.removeAttribute("style");
    for (const el of Array.from(svg.querySelectorAll("*"))) {
      el.removeAttribute("fill");
      el.removeAttribute("stroke");
    }
    return svg.outerHTML;
  }

  it("draws the light map in today's colours", async () => {
    const { container } = drawIn("light");
    const svg = await screen.findByRole("img");
    expect(svg).toHaveStyle({ background: LIGHT.paper });
    const reach = container.querySelector('[data-reach="H5"]');
    expect(reach?.getAttribute("fill")).toBe(LIGHT.reach);
  });

  it("draws the dark map on blueprint blue with the same symbols", async () => {
    const light = drawIn("light");
    await screen.findByRole("img");
    const lightShapes = shapes(light.container);
    light.unmount();

    const { container } = drawIn("dark");
    const svg = await screen.findByRole("img");
    expect(svg).toHaveStyle({ background: DARK.paper });
    expect(
      container.querySelector('[data-reach="H5"]')?.getAttribute("fill"),
    ).toBe(DARK.reach);
    const choice = container.querySelector('[data-testid="route-choice-A"]');
    expect(choice?.querySelector("polyline")?.getAttribute("stroke")).toBe(
      DARK.choiceInks[0],
    );
    // No colour of the light look is left on the dark map.
    const lightOnly = new Set(
      Object.values(LIGHT)
        .flat()
        .filter((c) => !Object.values(DARK).flat().includes(c)),
    );
    const html = container.querySelector("svg")!.outerHTML.toLowerCase();
    for (const colour of lightOnly) {
      expect(html).not.toContain(colour.toLowerCase());
    }
    // Only the colours differ.
    expect(shapes(container)).toBe(lightShapes);
  });
});

describe("MapView sun and shade", () => {
  // Columns A-D of rows 1-2 sunlit, E-F shade; the rest unmarked.
  const SUN = [
    "sssshh      ",
    "sssshh      ",
    ...Array<string>(8).fill(" ".repeat(12)),
  ];
  const sunny = {
    ...view,
    snapshot: { ...view.snapshot, sun: SUN },
  } as unknown as SceneView;

  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockReset();
  });

  function drawIn(theme: "light" | "dark", scene: SceneView) {
    mocks.getScene.mockResolvedValue(scene);
    return render(
      <ThemeContext.Provider
        value={{ choice: theme, theme, setChoice: vi.fn() }}
      >
        <MapView
          storyId="s"
          refreshKey={0}
          disabled={false}
          onSendMove={vi.fn()}
        />
      </ThemeContext.Provider>,
    );
  }

  it("draws nothing and shows no key when the story marked none", async () => {
    const { container } = drawIn("light", view);
    await screen.findByRole("img");
    expect(container.querySelector("[data-sun]")).toBeNull();
    expect(screen.queryByRole("list", { name: "Key" })).toBeNull();
  });

  it("washes sunlit and shaded squares under everything else", async () => {
    const { container } = drawIn("light", sunny);
    const svg = await screen.findByRole("img");
    const patches = Array.from(
      container.querySelectorAll("svg[role=img] [data-sun]"),
    );
    // One patch per run along a row: two rows, each a sunlit and a shade run.
    expect(patches.map((p) => p.getAttribute("data-sun"))).toEqual([
      "sunlit",
      "shade",
      "sunlit",
      "shade",
    ]);
    const [sunWash, sunPattern] = Array.from(
      patches[0]!.querySelectorAll("rect"),
    );
    expect(sunWash!.getAttribute("fill")).toBe(LIGHT.sunWash);
    expect(sunWash!.getAttribute("width")).toBe(String(4 * 28));
    expect(sunPattern!.getAttribute("fill")).toMatch(/^url\(#.*-sun\)$/);
    // Drawn first, so the grid, walls, symbols and tokens sit on top.
    expect(svg.firstElementChild?.querySelector("[data-sun]")).not.toBeNull();
    const key = screen.getByRole("list", { name: "Key" });
    expect(key).toHaveTextContent("Sun");
    expect(key).toHaveTextContent("Shade");
  });

  it("keys only what the map shows", async () => {
    const shadeOnly = {
      ...view,
      snapshot: {
        ...view.snapshot,
        sun: ["hh          ", ...Array<string>(9).fill(" ".repeat(12))],
      },
    } as unknown as SceneView;
    drawIn("light", shadeOnly);
    const key = await screen.findByRole("list", { name: "Key" });
    expect(key).toHaveTextContent("Shade");
    expect(key).not.toHaveTextContent("Sun");
  });

  it("has a blueprint form with the same patterns in its own colours", async () => {
    const light = drawIn("light", sunny);
    await screen.findByRole("img");
    const strip = (container: HTMLElement) => {
      const svg = container.querySelector("svg")!.cloneNode(true) as Element;
      svg.removeAttribute("style");
      for (const el of Array.from(svg.querySelectorAll("*"))) {
        el.removeAttribute("fill");
        el.removeAttribute("stroke");
      }
      return svg.outerHTML;
    };
    const lightShapes = strip(light.container);
    light.unmount();

    const { container } = drawIn("dark", sunny);
    await screen.findByRole("img");
    const shade = container.querySelector(
      'svg[role=img] [data-sun="shade"] rect',
    );
    expect(shade?.getAttribute("fill")).toBe(DARK.shadeWash);
    const html = container.querySelector("svg")!.outerHTML.toLowerCase();
    for (const colour of [
      LIGHT.sunWash,
      LIGHT.sunDot,
      LIGHT.shadeWash,
      LIGHT.shadeHatch,
    ]) {
      expect(html).not.toContain(colour.toLowerCase());
    }
    expect(strip(container)).toBe(lightShapes);
  });
});

describe("heights on the map (issue #211, flight)", () => {
  /** An open yard, a gallery over C1 and D1, and You at A1. */
  function yard(over: Record<string, unknown> = {}, allowance = {}): SceneView {
    const size = 6;
    return {
      ...view,
      map_id: "yard",
      label: "the yard",
      snapshot: {
        width: size,
        height: size,
        terrain: Array.from({ length: size }, () => ".".repeat(size)),
        hwalls: [],
        vwalls: [],
        areas: [],
        features: [],
        pits: [],
        levels: [
          {
            level_id: "gallery",
            kind: "balcony",
            label: "gallery",
            squares: [
              [2, 0],
              [3, 0],
            ],
            height_ft: 10,
            underside_ft: 9,
          },
        ],
        tokens: [
          {
            token_id: "you",
            glyph: "Y",
            side: "party",
            label: "You",
            square: [0, 0],
          },
        ],
        ...over,
      },
      allowance: {
        token_id: "you",
        speed_ft: 0,
        dash_ft: 0,
        costs: {},
        warnings: {},
        routes: {},
        judged: true,
        flying: true,
        schema_version: 1,
        ...allowance,
      },
    } as unknown as SceneView;
  }

  async function show(scene: SceneView, onSendMove = vi.fn()) {
    localStorage.clear();
    localStorage.setItem("afterworlds:map-auto-open", "true");
    mocks.getScene.mockReset();
    mocks.getScene.mockResolvedValue(scene);
    onSendMove.mockResolvedValue(true);
    const { container } = render(
      <MapView
        storyId="s"
        refreshKey={0}
        disabled={false}
        onSendMove={onSendMove}
      />,
    );
    await screen.findByRole("img");
    return { container, onSendMove };
  }

  const bat = {
    token_id: "bat",
    glyph: "b",
    side: "hostile",
    label: "bat",
    square: [1, 1],
    z_ft: 15,
  };
  const goblin = {
    token_id: "goblin",
    glyph: "g",
    side: "hostile",
    label: "goblin",
    square: [1, 1],
  };

  it("shows both creatures over one square, with the flier's height", async () => {
    const { container } = await show(yard({ tokens: [bat, goblin] }));
    const token = (id: string) =>
      container.querySelector(`[data-token="${id}"]`);
    expect(token("bat")?.getAttribute("aria-label")).toBe(
      "bat, 15 ft up in the air",
    );
    expect(token("goblin")?.getAttribute("aria-label")).toBe("goblin");
    expect(token("bat")?.querySelector("[data-height]")?.textContent).toBe(
      "15 ft",
    );
    expect(token("goblin")?.querySelector("[data-height]")).toBeNull();
    const at = (id: string) => token(id)?.querySelector("circle");
    expect(at("bat")?.getAttribute("cx")).not.toBe(
      at("goblin")?.getAttribute("cx"),
    );
  });

  it("draws what is raised or overhead, and says how high", async () => {
    const beam = {
      feature_id: "beam",
      kind: "beam",
      label: "roof beam",
      squares: [[4, 4]],
      edge: null,
      bottom_ft: 12,
    };
    const { container } = await show(yard({ features: [beam] }));
    expect(
      container
        .querySelector('[data-level="gallery"] path')
        ?.getAttribute("stroke-dasharray"),
    ).toBe("4 3");
    expect(container.querySelector('[data-overhead="beam"]')?.textContent).toBe(
      "12 ft",
    );
    expect(screen.getByLabelText("Heights").textContent).toContain(
      "gallery: 10 ft up, 9 ft of space beneath",
    );
  });

  it("draws a flight that climbs, and sends each height", async () => {
    const { container, onSendMove } = await show(yard());
    fireEvent.click(screen.getByRole("checkbox", { name: "Fly" }));
    fireEvent.click(screen.getByRole("button", { name: "Fly higher" }));
    tapSquare(container, "A4");
    expect(
      screen.getByText(/Route to A4, 15 ft up in the air\./),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "A2", "A3", "A4"],
      z_ft: [0, 5, 10, 15],
    });
  });

  it("changes height partway, and lands", async () => {
    const { container, onSendMove } = await show(yard());
    fireEvent.click(screen.getByRole("checkbox", { name: "Fly" }));
    tapSquare(container, "A3");
    fireEvent.click(
      screen.getByRole("button", { name: "Change height from here" }),
    );
    tapSquare(container, "A4");
    fireEvent.click(screen.getByRole("button", { name: "Land here" }));
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "A2", "A3", "A4", "A4", "A4"],
      z_ft: [0, 5, 10, 10, 5, 0],
    });
  });

  /** Sends the move drawn, and gives back what was sent. */
  async function sent(onSendMove: ReturnType<typeof vi.fn>) {
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    return onSendMove.mock.calls[0]?.[0] as unknown;
  }

  it("lands at the end of a flight, and leaves the flight as drawn", async () => {
    const { container, onSendMove } = await show(yard());
    const fly = screen.getByRole("checkbox", { name: "Fly" });
    fireEvent.click(fly);
    tapSquare(container, "A4");
    expect(fly).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Land here" }));
    // Down on the ground they may walk on.
    expect(fly).toBeEnabled();
    fireEvent.click(fly);
    tapSquare(container, "B4");
    expect(await sent(onSendMove)).toMatchObject({
      squares: ["A1", "A2", "A3", "A4", "A4", "A4", "B4"],
      z_ft: [0, 5, 10, 10, 5, 0, 0],
    });
  });

  it("walks first, then takes off where Fly is ticked", async () => {
    const { container, onSendMove } = await show(yard());
    for (const at of ["B1", "C1"]) tapSquare(container, at);
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Fly" }));
    tapSquare(container, "C2");
    expect(await sent(onSendMove)).toMatchObject({
      squares: ["A1", "B1", "C1", "C2", "C2"],
      z_ft: [0, 0, 10, 15, 20],
    });
  });

  it("lets Fly be unticked again before anything is drawn", async () => {
    const { container, onSendMove } = await show(yard());
    const fly = screen.getByRole("checkbox", { name: "Fly" });
    fireEvent.click(fly);
    fireEvent.click(fly);
    expect(fly).not.toBeChecked();
    tapSquare(container, "B1");
    expect(await sent(onSendMove)).not.toHaveProperty("z_ft");
  });

  it("takes off no higher than the ceiling lets anyone", async () => {
    const { container, onSendMove } = await show(
      yard({
        areas: [
          {
            area_id: "tavern",
            label: "tavern",
            level: "gridded",
            indoors: true,
            bounds: [0, 0, 6, 6],
            ceiling_ft: 8,
          },
        ],
        levels: [],
      }),
    );
    fireEvent.click(screen.getByRole("checkbox", { name: "Fly" }));
    expect(screen.getByRole("button", { name: "Fly higher" })).toBeDisabled();
    tapSquare(container, "A2");
    expect(await sent(onSendMove)).toMatchObject({
      squares: ["A1", "A2"],
      z_ft: [0, 3],
    });
  });

  it("offers no flight where there is no height to rise", async () => {
    await show(
      yard({
        areas: [
          {
            area_id: "tavern",
            label: "tavern",
            level: "gridded",
            indoors: true,
            bounds: [0, 0, 6, 6],
            ceiling_ft: 5,
          },
        ],
        levels: [],
      }),
    );
    expect(screen.getByRole("checkbox", { name: "Fly" })).toBeDisabled();
  });

  it("lets someone in the air land where they are", async () => {
    const you = {
      token_id: "you",
      glyph: "Y",
      side: "party",
      label: "You",
      square: [0, 0],
      z_ft: 10,
    };
    const { onSendMove } = await show(yard({ tokens: [you] }));
    // Whoever is in the air can't walk until they have landed.
    expect(screen.getByRole("checkbox", { name: "Fly" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Land here" }));
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "A1", "A1"],
      z_ft: [10, 5, 0],
    });
  });

  it("knows beneath from on top where the floor there is raised", async () => {
    const scene = yard();
    const [gallery] = (scene.snapshot as unknown as MapSnapshot).levels;
    const { underside_ft, ...solid } = gallery!;
    expect(underside_ft).toBeDefined();
    const step = { ...solid, level_id: "step", label: "step", height_ft: 4 };
    const { container } = await show(yard({ levels: [step, gallery!] }));
    tapSquare(container, "B1");
    tapSquare(container, "C1");
    expect(screen.getByRole("radio", { name: "Beneath it" })).toBeChecked();
    expect(
      screen.getByText(/Route to C1, beneath gallery\./),
    ).toBeInTheDocument();
  });

  it("asks a wide creature too, whichever of its squares is under one", async () => {
    // Codex review of PR 267: its north-west square, B1, has only the floor.
    const wide = {
      token_id: "you",
      glyph: "Y",
      side: "party",
      label: "You",
      square: [0, 0],
      footprint: 2,
    };
    const high = {
      level_id: "gallery",
      kind: "balcony",
      label: "gallery",
      squares: [
        [2, 0],
        [2, 1],
      ],
      height_ft: 15,
      underside_ft: 14,
    };
    const { container, onSendMove } = await show(
      yard({ tokens: [wide], levels: [high] }),
    );
    tapSquare(container, "B1");
    expect(screen.getByRole("radio", { name: "Beneath it" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "B1"],
      z_ft: [0, 15],
    });
  });

  it("draws on along a bridge over a low wall", async () => {
    // Codex review of PR 267: a 3 ft wall between C1 and D1, under the gallery.
    const walls = {
      vwalls: ["   |   "],
      wall_tops: [{ edge: { orient: "v", col: 3, row: 0 }, top_ft: 3 }],
    };
    const { container, onSendMove } = await show(yard(walls));
    for (const at of ["B1", "C1", "D1"]) tapSquare(container, at);
    // Beneath the gallery the wall stops the line.
    expect(screen.getByText(/Route to C1, beneath/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    tapSquare(container, "D1");
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "B1", "C1", "D1"],
      z_ft: [0, 0, 10, 10],
    });
  });

  it("asks which side of a balcony a walk goes, and sends no heights beneath", async () => {
    const { container, onSendMove } = await show(yard());
    tapSquare(container, "B1");
    tapSquare(container, "C1");
    expect(screen.getByRole("radio", { name: "Beneath it" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    expect(
      screen.getByText(/Route to C1, on top of gallery\./),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Beneath it" }));
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).not.toHaveProperty("z_ft");
  });

  it("keeps the squares already drawn on top when a later one goes beneath", async () => {
    // Codex review of PR 267: the backend accepts 0, 0, 10, 10, 0.
    const long = {
      level_id: "gallery",
      kind: "balcony",
      label: "gallery",
      squares: [
        [2, 0],
        [3, 0],
        [4, 0],
      ],
      height_ft: 10,
      underside_ft: 9,
    };
    const { container, onSendMove } = await show(
      yard({ levels: [long] }, { judged: false, flying: false }),
    );
    for (const at of ["B1", "C1"]) tapSquare(container, at);
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    for (const at of ["D1", "E1"]) tapSquare(container, at);
    const sends = async (z_ft: number[]) => {
      onSendMove.mockClear();
      onSendMove.mockResolvedValueOnce(false);
      fireEvent.click(screen.getByRole("button", { name: "Send move" }));
      await waitFor(() => expect(onSendMove).toHaveBeenCalled());
      expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({ z_ft });
    };
    fireEvent.click(screen.getByRole("radio", { name: "Beneath it" }));
    await sends([0, 0, 10, 10, 0]);
    // And back again.
    fireEvent.click(screen.getByRole("radio", { name: "On top of gallery" }));
    await sends([0, 0, 10, 10, 10]);
  });

  it("takes off on the spot, then flies on over a low wall", async () => {
    // Codex review of PR 267: a 3 ft wall between A1 and B1.
    const walls = {
      vwalls: [" |     "],
      wall_tops: [{ edge: { orient: "v", col: 1, row: 0 }, top_ft: 3 }],
    };
    const { container, onSendMove } = await show(yard(walls));
    const split = () =>
      screen.getByRole("button", { name: "Change height from here" });
    fireEvent.click(screen.getByRole("checkbox", { name: "Fly" }));
    fireEvent.click(split());
    // Nothing drawn at the new height yet, and no one walks on from the air.
    expect(split()).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: "Fly" })).toBeDisabled();
    tapSquare(container, "B1");
    fireEvent.click(screen.getByRole("button", { name: "Send move" }));
    await waitFor(() => expect(onSendMove).toHaveBeenCalled());
    expect(onSendMove.mock.calls[0]?.[0]).toMatchObject({
      squares: ["A1", "A1", "A1", "B1"],
      z_ft: [0, 5, 10, 10],
    });
  });

  it("offers no flight where no rule plays it (RPG Mode)", async () => {
    await show(yard({}, { judged: false, flying: false }));
    expect(screen.queryByRole("checkbox", { name: "Fly" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Land here" })).toBeNull();
  });

  it("draws the heights in both looks", async () => {
    mocks.getScene.mockResolvedValue(yard({ tokens: [bat, goblin] }));
    localStorage.setItem("afterworlds:map-auto-open", "true");
    for (const [theme, palette] of [
      ["light", LIGHT],
      ["dark", DARK],
    ] as const) {
      const { container, unmount } = render(
        <ThemeContext.Provider
          value={{ look: theme, theme, setLook: vi.fn() } as never}
        >
          <MapView
            storyId="s"
            refreshKey={0}
            disabled={false}
            onSendMove={vi.fn()}
          />
        </ThemeContext.Provider>,
      );
      await screen.findByRole("img");
      expect(
        container
          .querySelector('[data-level="gallery"] path')
          ?.getAttribute("stroke"),
      ).toBe(palette.raised);
      unmount();
    }
  });
});
