import { clamp, formatMs, formatNumber } from "../../../utils/formatters.js";

const DASH = formatNumber(null);
const ESTIMATE_TITLE = "Estimated from stats, not read from the screenshot.";
const ESTIMATE_SR_TEXT = " (estimated from stats, not read from the screenshot)";

function trimmed(value) {
  if (value === null || value === undefined || value === "") {
    return DASH;
  }
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return DASH;
  }
  const rounded = Math.round(number * 10) / 10;
  return formatNumber(rounded, Number.isInteger(rounded) ? 0 : 1);
}

function formatWithUnit(value, unit) {
  if (unit === "ms") {
    return formatMs(value);
  }
  const text = trimmed(value);
  return text === DASH ? text : `${text}${unit || ""}`;
}

export default function PlayerVsNormal({ items }) {
  const list = Array.isArray(items) ? items.filter(Boolean) : [];

  if (list.length === 0) {
    return <p className="vs__empty">No comparison data available.</p>;
  }

  return (
    <ul className="vs" aria-label="Player versus model baseline">
      {list.map((item, index) => {
        const percent = Math.round(clamp(item.fill, 0, 1) * 1000) / 10;
        return (
          <li key={item.key || index} className="vs__item">
            <div className="vs__head">
              <span className="vs__label">{item.label}</span>
              <span className="vs__normal">
                Baseline <span className="vs__normal-value">{formatWithUnit(item.normal, item.unit)}</span>
              </span>
            </div>
            <div className="vs__row">
              <span className="vs__value">
                {formatWithUnit(item.value, item.unit)}
                {item.estimated ? (
                  <>
                    <sup className="vs__est" title={ESTIMATE_TITLE} aria-hidden="true">
                      est.
                    </sup>
                    <span className="sr-only">{ESTIMATE_SR_TEXT}</span>
                  </>
                ) : null}
              </span>
              <span className="vs__bar" aria-hidden="true">
                <span
                  key={`${item.key || index}-${percent}`}
                  className="vs__fill"
                  style={{ width: `${percent}%` }}
                />
              </span>
            </div>
          </li>
        );
      })}
    </ul>
  );
}