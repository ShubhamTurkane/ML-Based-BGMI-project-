/**
 * Shared formatting helpers for the CheatCheck-BGMI UI.
 *
 * Every function is defensive: it accepts null / undefined / NaN and
 * returns a readable placeholder instead of throwing, so a single bad
 * number from the API can never crash a whole panel.
 */

const DASH = "\u2014"; // em dash, used for "no value"
const BYTES_PER_KB = 1024;
const BYTES_PER_MB = 1024 * 1024;
const BYTES_PER_GB = 1024 * 1024 * 1024;

/**
 * Clamp a number into [min, max]. Non-finite input collapses to `min`.
 */
export function clamp(value, min, max) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return min;
  }
  return Math.min(Math.max(number, min), max);
}

/**
 * True when the value can be shown as a number.
 */
function isFiniteValue(value) {
  if (value === null || value === undefined || value === "") {
    return false;
  }
  const number = Number(value);
  return Number.isFinite(number);
}

/**
 * Generic number formatting with thousands separators.
 *
 * formatNumber(2573)      -> "2,573"
 * formatNumber(12.6, 2)   -> "12.6"   (trailing zeros trimmed)
 * formatNumber(null)      -> "—"
 */
export function formatNumber(value, digits = 0) {
  if (!isFiniteValue(value)) {
    return DASH;
  }
  const number = Number(value);
  const safeDigits = Math.max(0, Math.min(20, Math.round(Number(digits) || 0)));
  return number.toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: safeDigits,
  });
}

/**
 * K/D ratio formatting: up to 2 decimals, trailing zeros trimmed.
 *
 * formatKD(12.6)  -> "12.6"
 * formatKD(2)     -> "2"
 * formatKD(null)  -> "—"
 */
export function formatKD(value) {
  if (!isFiniteValue(value)) {
    return DASH;
  }
  return formatNumber(Number(value), 2);
}

/**
 * Percentage formatting. The value is on a 0-100 scale already.
 *
 * formatPercent(78.4, 1) -> "78.4%"
 * formatPercent(84, 0)   -> "84%"
 * formatPercent(null, 0) -> "—"
 */
export function formatPercent(value, digits = 0) {
  if (!isFiniteValue(value)) {
    return DASH;
  }
  const safeDigits = Math.max(0, Math.min(2, Math.round(Number(digits) || 0)));
  return `${formatNumber(Number(value), safeDigits)}%`;
}

/**
 * Millisecond formatting for the reaction-time comparison.
 *
 * formatMs(94)    -> "94 ms"
 * formatMs(94.4)  -> "94.4 ms"
 * formatMs(null)  -> "—"
 */
export function formatMs(value) {
  if (!isFiniteValue(value)) {
    return DASH;
  }
  const number = Number(value);
  const rounded = Math.round(number * 10) / 10;
  return `${formatNumber(rounded, Number.isInteger(rounded) ? 0 : 1)} ms`;
}

/**
 * Seconds formatting for the scan timer.
 *
 * formatSeconds(2.34) -> "2.3s"
 * formatSeconds(0)    -> "0.0s"
 */
export function formatSeconds(value) {
  const number = Number(value);
  if (!Number.isFinite(number) || number < 0) {
    return "0.0s";
  }
  return `${number.toFixed(1)}s`;
}

/**
 * Human-readable file size.
 *
 * humanFileSize(284000)        -> "277.3 KB"
 * humanFileSize(3 * 1024 * 1024) -> "3.0 MB"
 */
export function humanFileSize(bytes) {
  const number = Number(bytes);
  if (!Number.isFinite(number) || number < 0) {
    return "";
  }
  if (number >= BYTES_PER_GB) {
    return `${(number / BYTES_PER_GB).toFixed(1)} GB`;
  }
  if (number >= BYTES_PER_MB) {
    return `${(number / BYTES_PER_MB).toFixed(1)} MB`;
  }
  if (number >= BYTES_PER_KB) {
    return `${(number / BYTES_PER_KB).toFixed(1)} KB`;
  }
  return `${Math.round(number)} B`;
}

/**
 * Colour tone for the verdict card. Values match the CSS classes:
 * .verdict-card--red / --amber / --green.
 */
export function verdictTone(level) {
  if (level === "cheat") {
    return "red";
  }
  if (level === "suspicious") {
    return "amber";
  }
  return "green";
}

/**
 * Share text for the "Share result" button. Returns null when there is
 * no completed analysis to describe.
 */
export function buildShareText(result) {
  if (!result || typeof result !== "object" || !result.verdict) {
    return null;
  }

  const lines = [];
  lines.push("CheatCheck • Independent BGMI community analysis");
  if (result.meta?.model_source === "trained") lines.push("Model trained on simulated stats.");
  if (result.meta?.reviewed) lines.push("Stats reviewed manually.");
  if (result.meta?.model_source === "rule") lines.push("Community rule triggered. Model skipped.");

  const { verdict } = result;
  if (verdict.level === "insufficient") {
    lines.push(verdict.title, verdict.message, result.reasons?.[0]?.text || "No verdict was issued.");
    return lines.join("\n");
  }
  const headline =
    verdict.level === "clean"
      ? verdict.title
      : `${verdict.title}: ${verdict.label}`;
  const confidence = Number.isFinite(verdict.confidence)
    ? `model score ${Math.round(Number(verdict.confidence))}%`
    : "";
  lines.push(headline + (confidence ? ` (${confidence})` : ""));

  const probs = result.probabilities && typeof result.probabilities === "object" ? result.probabilities : {};
  const probLine = [
    `Aimbot ${formatPercent(probs.aimbot, 0)}`,
    `Recoil script ${formatPercent(probs.recoil_script, 0)}`,
    `Wallhack ${formatPercent(probs.wallhack, 0)}`,
  ].join(" | ");
  if (result.probabilities) lines.push(probLine);
  if (verdict.message) lines.push(verdict.message);
  for (const reason of result.reasons || []) lines.push(reason.text);

  const stats = result.stats && typeof result.stats === "object" ? result.stats : {};
  const statLine = [
    `Matches ${formatNumber(stats.matches)}`,
    `${result.meta?.ratio_label || "K/D"} ${formatKD(stats.kd_ratio)}`,
    `Headshot ${formatPercent(stats.headshot_pct, 2)}`,
  ].join(" | ");
  lines.push(statLine);
  const extra = [];
  if (isFiniteValue(stats.accuracy_pct)) extra.push("Accuracy " + formatPercent(stats.accuracy_pct, 2));
  if (isFiniteValue(stats.avg_assists)) extra.push("Avg assists " + formatNumber(stats.avg_assists, 2));
  if (isFiniteValue(stats.most_finishes)) extra.push("Most finishes " + formatNumber(stats.most_finishes));
  if (extra.length) lines.push(extra.join(" | "));

  lines.push("Screening estimate only. Screenshot statistics cannot establish cheating.");
  return lines.join("\n");
}
