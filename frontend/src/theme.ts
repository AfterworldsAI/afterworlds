/**
 * Dark mode (issue #211's deferred item): a view preference only. The
 * Sojourner picks Match device, Light or Dark; the choice is kept in this
 * browser and changes nothing the server sees or any Turn.
 */
import { createContext, useEffect, useState } from "react";

import { localStorageState } from "./localStorage";

export type ThemeChoice = "device" | "light" | "dark";
export type Theme = "light" | "dark";

const DARK_QUERY = "(prefers-color-scheme: dark)";

function deviceIsDark(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia(DARK_QUERY).matches
  );
}

export function resolveTheme(choice: ThemeChoice, deviceDark: boolean): Theme {
  if (choice === "device") return deviceDark ? "dark" : "light";
  return choice;
}

export interface ThemeState {
  choice: ThemeChoice;
  theme: Theme;
  setChoice: (choice: ThemeChoice) => void;
}

/** Light until a ThemeRoot says otherwise, so a view drawn alone is light. */
export const ThemeContext = createContext<ThemeState>({
  choice: "light",
  theme: "light",
  setChoice: () => {},
});

/** The Sojourner's choice, the device's setting as it changes, and the
 * resolved look; the page's own colours follow it through `color-scheme`. */
export function useThemeState(): ThemeState {
  const [choice, setChoiceState] = useState<ThemeChoice>(() =>
    localStorageState.getTheme(),
  );
  const [deviceDark, setDeviceDark] = useState(deviceIsDark);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const query = window.matchMedia(DARK_QUERY);
    const onChange = () => setDeviceDark(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  const theme = resolveTheme(choice, deviceDark);

  useEffect(() => {
    document.documentElement.style.colorScheme = theme;
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  return {
    choice,
    theme,
    setChoice: (next) => {
      localStorageState.setTheme(next);
      setChoiceState(next);
    },
  };
}
