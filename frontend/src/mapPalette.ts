/**
 * The map's colours in each look (dark mode, issue #211's deferred item).
 * Light is the graph-paper look exactly as it was; Dark is the blueprint
 * look the graph-paper design note foresaw: deep blue paper, pale lines and
 * ink. Only colours differ: every symbol keeps its shape, dash and size, and
 * each dark colour stands out on the blue at least as well as its light one
 * does on white.
 */
import type { Theme } from "./theme";

export interface MapPalette {
  paper: string;
  grid: string;
  ink: string;
  sketchLine: string;
  sketchText: string;
  water: string;
  rough: string;
  closedDoor: string;
  /** What is raised or overhead: its outline and its height. */
  raised: string;
  reach: string;
  reachDash: string;
  route: string;
  /** Distinct inks for the ways a route choice offers (Path A, Path B, ...). */
  choiceInks: readonly string[];
  /** Sun and shade the story established (mapper-sun-and-shade doc): a
   * light wash with a pattern, so each reads without its colour. */
  sunWash: string;
  sunDot: string;
  shadeWash: string;
  shadeHatch: string;
}

export const LIGHT: MapPalette = {
  paper: "#fbfaf5",
  grid: "#b9c8d6",
  ink: "#3a3a3a",
  sketchLine: "#8a8a8a",
  sketchText: "#5a5a5a",
  water: "#6b8aa6",
  rough: "#7a7a5a",
  closedDoor: "#c9b48a",
  raised: "#80601f",
  reach: "#9fd4a6",
  reachDash: "#e8dc9a",
  route: "#b5462f",
  choiceInks: ["#2f6db5", "#b5462f", "#3d8b4f", "#7a4fa3"],
  sunWash: "#f2c94c",
  sunDot: "#b07d12",
  shadeWash: "#6c84a3",
  shadeHatch: "#55708f",
};

export const DARK: MapPalette = {
  paper: "#12304f",
  grid: "#335a85",
  ink: "#e8eef5",
  sketchLine: "#9db4cc",
  sketchText: "#c3d2e2",
  water: "#8cc2ee",
  rough: "#d6cf9c",
  closedDoor: "#8c7448",
  raised: "#f0c987",
  reach: "#6fd08a",
  reachDash: "#e9d36a",
  route: "#ff9a76",
  choiceInks: ["#8fbaff", "#ff9a76", "#86d99a", "#d1adff"],
  sunWash: "#ffe08a",
  sunDot: "#ffd65c",
  shadeWash: "#02101f",
  shadeHatch: "#7f9fc4",
};

export function paletteFor(theme: Theme): MapPalette {
  return theme === "dark" ? DARK : LIGHT;
}
