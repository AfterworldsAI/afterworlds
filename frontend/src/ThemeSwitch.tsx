import { useContext } from "react";

import { ThemeContext, type ThemeChoice } from "./theme";

const CHOICES: { value: ThemeChoice; label: string }[] = [
  { value: "device", label: "Match device" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

/** Match device, Light or Dark, kept in this browser. */
export default function ThemeSwitch() {
  const { choice, setChoice } = useContext(ThemeContext);
  return (
    <label className="theme-switch">
      Look{" "}
      <select
        value={choice}
        onChange={(e) => setChoice(e.target.value as ThemeChoice)}
      >
        {CHOICES.map((c) => (
          <option key={c.value} value={c.value}>
            {c.label}
          </option>
        ))}
      </select>
    </label>
  );
}
