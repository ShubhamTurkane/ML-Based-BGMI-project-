import { formatPercent } from "../../../utils/formatters.js";

const ITEMS = [
  { key: "aimbot", label: "Aimbot" },
  { key: "recoil_script", label: "Recoil Script" },
  { key: "wallhack", label: "Wallhack" },
];

export default function CheatProbabilities({ probabilities, tone = "red" }) {
  const safeTone = tone === "yellow" ? "yellow" : "red";
  const source = probabilities && typeof probabilities === "object" ? probabilities : {};

  return (
    <ul className="probs" aria-label="Model scores by category">
      {ITEMS.map((item) => (
        <li key={item.key} className="probs__item">
          <span className="probs__label">{item.label}</span>
          <span className={`probs__value probs__value--${safeTone}`}>
            {formatPercent(source[item.key], 0)}
          </span>
        </li>
      ))}
    </ul>
  );
}