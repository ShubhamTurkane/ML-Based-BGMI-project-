import { useId } from "react";
import { GAME_MODES, REGIONS, ULTIMATE_ROYALE } from "../../utils/constants.js";

function ChevronIcon() {
  return (
    <svg
      className="select__chevron"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M5 9l7 7 7-7" />
    </svg>
  );
}

export function SelectField({
  label,
  value,
  options,
  formatOption = (option) => option,
  onChange,
  disabled = false,
  compact = false,
  hideLabel = false,
}) {
  const id = useId();

  const handleChange = (event) => {
    if (typeof onChange === "function") {
      onChange(event.target.value);
    }
  };

  return (
    <div className={compact ? "select select--compact" : "select"}>
      <label htmlFor={id} className={hideLabel ? "sr-only" : "select__label"}>
        {label}
      </label>
      <span className="select__control">
        <select id={id} className="select__input" value={value} disabled={disabled} onChange={handleChange}>
          {options.map((option) => (
            <option key={option} value={option}>
              {formatOption(option)}
            </option>
          ))}
        </select>
        <ChevronIcon />
      </span>
    </div>
  );
}

export default function ModeRegionSelect({ gameMode, region, onChange, disabled = false }) {
  const emit = (field) => (value) => {
    if (typeof onChange === "function") {
      onChange(field, value);
    }
  };

  return (
    <div className={gameMode === ULTIMATE_ROYALE ? "mode-region mode-region--stacked" : "mode-region"}>
      <SelectField
        label="Game Mode"
        value={gameMode}
        options={GAME_MODES}
        onChange={emit("gameMode")}
        disabled={disabled}
      />
      <SelectField label="Region" value={region} options={REGIONS} onChange={emit("region")} disabled={disabled} />
    </div>
  );
}
