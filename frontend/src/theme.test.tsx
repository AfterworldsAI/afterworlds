import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { localStorageState } from "./localStorage";
import { resolveTheme } from "./theme";
import ThemeRoot from "./ThemeRoot";
import ThemeSwitch from "./ThemeSwitch";

/** A device whose dark setting the test can change. */
function fakeDevice(dark: boolean) {
  const listeners = new Set<() => void>();
  const query = {
    matches: dark,
    addEventListener: (_: string, fn: () => void) => listeners.add(fn),
    removeEventListener: (_: string, fn: () => void) => listeners.delete(fn),
  };
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => query),
  );
  return {
    turn(next: boolean) {
      query.matches = next;
      act(() => listeners.forEach((fn) => fn()));
    },
  };
}

function scheme(): string {
  return document.documentElement.style.colorScheme;
}

describe("dark mode", () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.style.colorScheme = "";
  });
  afterEach(() => vi.unstubAllGlobals());

  it("resolves Match device from the device, and Light or Dark as chosen", () => {
    expect(resolveTheme("device", true)).toBe("dark");
    expect(resolveTheme("device", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("matches the device by default and follows it as it changes", () => {
    const device = fakeDevice(true);
    render(
      <ThemeRoot>
        <ThemeSwitch />
      </ThemeRoot>,
    );
    expect(screen.getByRole("combobox", { name: "Look" })).toHaveValue(
      "device",
    );
    expect(scheme()).toBe("dark");
    device.turn(false);
    expect(scheme()).toBe("light");
  });

  it("keeps a chosen look in this browser, whatever the device says", () => {
    const device = fakeDevice(false);
    const first = render(
      <ThemeRoot>
        <ThemeSwitch />
      </ThemeRoot>,
    );
    fireEvent.change(screen.getByRole("combobox", { name: "Look" }), {
      target: { value: "dark" },
    });
    expect(scheme()).toBe("dark");
    expect(localStorageState.getTheme()).toBe("dark");
    device.turn(false);
    expect(scheme()).toBe("dark");
    first.unmount();

    render(
      <ThemeRoot>
        <ThemeSwitch />
      </ThemeRoot>,
    );
    expect(screen.getByRole("combobox", { name: "Look" })).toHaveValue("dark");
    expect(scheme()).toBe("dark");
  });

  it("goes back to matching the device", () => {
    fakeDevice(true);
    localStorageState.setTheme("light");
    render(
      <ThemeRoot>
        <ThemeSwitch />
      </ThemeRoot>,
    );
    expect(scheme()).toBe("light");
    fireEvent.change(screen.getByRole("combobox", { name: "Look" }), {
      target: { value: "device" },
    });
    expect(scheme()).toBe("dark");
    expect(localStorage.getItem("afterworlds:theme")).toBeNull();
  });

  it("is light on a browser that can't tell the device's setting", () => {
    vi.stubGlobal("matchMedia", undefined);
    render(
      <ThemeRoot>
        <ThemeSwitch />
      </ThemeRoot>,
    );
    expect(scheme()).toBe("light");
  });
});
