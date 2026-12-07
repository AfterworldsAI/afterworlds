import type { ReactNode } from "react";

import { ThemeContext, useThemeState } from "./theme";

/** Holds the light or dark choice for the whole app. */
export default function ThemeRoot({ children }: { children: ReactNode }) {
  const state = useThemeState();
  return (
    <ThemeContext.Provider value={state}>{children}</ThemeContext.Provider>
  );
}
