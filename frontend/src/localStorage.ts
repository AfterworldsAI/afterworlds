/**
 * The permitted browser-storage allowlist (Frontend State Discipline).
 * Exhaustive: last-selected story_id, unsent draft input per story, trivial
 * view preferences. Nothing else may be persisted client-side -- all other
 * state is server-derived and re-fetched, never reconstructed.
 */

const LAST_STORY_KEY = "afterworlds:last-story-id";
const draftKey = (storyId: string) => `afterworlds:draft:${storyId}`;
const SIDEBAR_COLLAPSED_KEY = "afterworlds:sidebar-collapsed";
// Issue #211: a view preference only. Opening the map changes no Turn.
const MAP_AUTO_OPEN_KEY = "afterworlds:map-auto-open";
// A view preference only: light, dark, or the device's own setting.
const THEME_KEY = "afterworlds:theme";

export const localStorageState = {
  getLastStoryId: (): string | null => localStorage.getItem(LAST_STORY_KEY),
  setLastStoryId: (storyId: string): void =>
    localStorage.setItem(LAST_STORY_KEY, storyId),

  getDraft: (storyId: string): string =>
    localStorage.getItem(draftKey(storyId)) ?? "",
  setDraft: (storyId: string, text: string): void => {
    if (text) localStorage.setItem(draftKey(storyId), text);
    else localStorage.removeItem(draftKey(storyId));
  },

  // Prerequisite #205: on remote sign-out, forget which story and drafts the
  // previous account left, so the next account on this browser sees none.
  clearAccountState: (): void => {
    const keys = Array.from({ length: localStorage.length }, (_, i) =>
      localStorage.key(i),
    );
    for (const key of keys) {
      if (key === LAST_STORY_KEY || key?.startsWith("afterworlds:draft:")) {
        localStorage.removeItem(key);
      }
    }
  },

  getSidebarCollapsed: (): boolean =>
    localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "true",
  setSidebarCollapsed: (collapsed: boolean): void =>
    localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(collapsed)),

  getMapAutoOpen: (): boolean =>
    localStorage.getItem(MAP_AUTO_OPEN_KEY) === "true",
  setMapAutoOpen: (autoOpen: boolean): void =>
    localStorage.setItem(MAP_AUTO_OPEN_KEY, String(autoOpen)),

  getTheme: (): "device" | "light" | "dark" => {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "device";
  },
  setTheme: (theme: "device" | "light" | "dark"): void => {
    if (theme === "device") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, theme);
  },
};
