import { useId, useState } from "react";
import { clamp, formatKD } from "../../../utils/formatters.js";

const WIDTH = 420;
const HEIGHT = 250;
const PAD = { left: 44, right: 18, top: 16, bottom: 36 };
const PLOT_WIDTH = WIDTH - PAD.left - PAD.right;
const PLOT_HEIGHT = HEIGHT - PAD.top - PAD.bottom;
const BASE_Y = PAD.top + PLOT_HEIGHT;
const POINT_INSET = 12;
const BASE_MAX = 20;
const MAX_AXIS = 800;
const MAX_TICKS = 8;
const STEP_OPTIONS = [5, 10, 20, 25, 50, 100];
const EMPTY_DAYS = ["D1", "D2", "D3", "D4", "D5", "D6", "D7"];
const EMPTY_TEXT = "No 7-day data in this screenshot.";
const TOOLTIP_HEIGHT = 24;
const TOOLTIP_CHAR_WIDTH = 7;
const TOOLTIP_PADDING = 18;
const TOOLTIP_MIN_WIDTH = 64;
const TOOLTIP_MARGIN = 4;
const TOOLTIP_OFFSET = 12;
const DOT_RADIUS = 4.5;
const HALO_RADIUS = 9;
const HIT_RADIUS = 14;

function readPoints(data) {
  if (!Array.isArray(data)) {
    return [];
  }
  const points = [];
  for (const item of data) {
    const kd = item && item.kd !== null && item.kd !== undefined ? Number(item.kd) : Number.NaN;
    if (!Number.isFinite(kd) || kd < 0) {
      return [];
    }
    points.push({ day: String(item.day || `D${points.length + 1}`), kd });
  }
  return points;
}

function buildAxis(maxValue) {
  const needed = Math.min(Math.max(BASE_MAX, maxValue), MAX_AXIS);
  const step =
    STEP_OPTIONS.find((candidate) => Math.ceil(needed / candidate) <= MAX_TICKS) ||
    STEP_OPTIONS[STEP_OPTIONS.length - 1];
  const top = Math.ceil(needed / step) * step;
  const ticks = [];
  for (let value = 0; value <= top; value += step) {
    ticks.push(value);
  }
  return { top, ticks };
}

function xAt(index, count) {
  const span = PLOT_WIDTH - POINT_INSET * 2;
  return PAD.left + POINT_INSET + (index * span) / Math.max(count - 1, 1);
}

function yAt(value, top) {
  return PAD.top + PLOT_HEIGHT - (clamp(value, 0, top) / top) * PLOT_HEIGHT;
}

function tooltipFor(text, x, y) {
  const width = Math.max(text.length * TOOLTIP_CHAR_WIDTH + TOOLTIP_PADDING, TOOLTIP_MIN_WIDTH);
  const left = Math.min(Math.max(x - width / 2, TOOLTIP_MARGIN), WIDTH - width - TOOLTIP_MARGIN);
  const above = y - TOOLTIP_HEIGHT - TOOLTIP_OFFSET;
  const top = above < TOOLTIP_MARGIN ? y + TOOLTIP_OFFSET : above;
  return { left, top, width };
}

export default function KDTrendChart({ data = null }) {
  const gradientId = `kd-fill-${useId().replace(/:/g, "")}`;
  const [active, setActive] = useState(null);

  const points = readPoints(data);
  const hasData = points.length >= 2;
  const axis = buildAxis(hasData ? Math.max(...points.map((point) => point.kd)) : 0);

  const plotted = points.map((point, index) => ({
    ...point,
    x: xAt(index, points.length),
    y: yAt(point.kd, axis.top),
  }));

  const linePath = plotted
    .map((point, index) => `${index === 0 ? "M" : "L"}${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
    .join(" ");
  const first = plotted[0];
  const last = plotted[plotted.length - 1];
  const areaPath = hasData
    ? `${linePath} L${last.x.toFixed(2)} ${BASE_Y} L${first.x.toFixed(2)} ${BASE_Y} Z`
    : "";

  const dayLabels = hasData
    ? plotted.map((point) => ({ text: point.day, x: point.x }))
    : EMPTY_DAYS.map((text, index) => ({ text, x: xAt(index, EMPTY_DAYS.length) }));

  const summary = hasData
    ? `K/D over the last ${points.length} days. ${points
        .map((point) => `${point.day} ${formatKD(point.kd)}`)
        .join(", ")}.`
    : `K/D last 7 days. ${EMPTY_TEXT}`;

  const hovered = active !== null && plotted[active] ? plotted[active] : null;
  const tooltipText = hovered ? `${hovered.day}: K/D ${formatKD(hovered.kd)}` : "";
  const tip = hovered ? tooltipFor(tooltipText, hovered.x, hovered.y) : null;

  const handleKeyDown = (event) => {
    if (event.key === "Escape") {
      setActive(null);
    }
  };

  return (
    <figure className="kd">
      <svg
        className="kd__svg"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={summary}
      >
        {hasData ? (
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop className="kd__stop" offset="0" stopOpacity="0.55" />
              <stop className="kd__stop" offset="1" stopOpacity="0" />
            </linearGradient>
          </defs>
        ) : null}

        {axis.ticks.map((tick) => {
          const y = yAt(tick, axis.top);
          let lineClass = "kd__grid";
          if (tick === 0) {
            lineClass = hasData ? "kd__axis" : "kd__baseline";
          }
          return (
            <g key={tick}>
              <line className={lineClass} x1={PAD.left} y1={y} x2={PAD.left + PLOT_WIDTH} y2={y} />
              <text
                className="kd__tick"
                x={PAD.left - 8}
                y={y}
                dy="0.35em"
                textAnchor="end"
                fontSize="13"
              >
                {tick}
              </text>
            </g>
          );
        })}

        <line className="kd__axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={BASE_Y} />

        {dayLabels.map((label) => (
          <text
            key={`${label.text}-${label.x}`}
            className={hasData ? "kd__day" : "kd__day kd__day--muted"}
            x={label.x}
            y={BASE_Y + 20}
            textAnchor="middle"
            fontSize="13"
          >
            {label.text}
          </text>
        ))}

        {hasData ? (
          <>
            <path className="kd__area" d={areaPath} fill={`url(#${gradientId})`} />
            <path className="kd__line" d={linePath} pathLength={1} />
            <g className="kd__points">
              {plotted.map((point, index) => (
                <g
                  key={`${point.day}-${index}`}
                  className="kd__point"
                  tabIndex={0}
                  role="img"
                  aria-label={`${point.day}: K/D ${formatKD(point.kd)}`}
                  onMouseEnter={() => setActive(index)}
                  onMouseLeave={() => setActive(null)}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  onKeyDown={handleKeyDown}
                >
                  <circle className="chart__halo" cx={point.x} cy={point.y} r={HALO_RADIUS} />
                  <circle className="kd__dot" cx={point.x} cy={point.y} r={DOT_RADIUS} />
                  <circle className="chart__hit" cx={point.x} cy={point.y} r={HIT_RADIUS} />
                </g>
              ))}
            </g>
          </>
        ) : (
          <text
            className="kd__empty-text"
            x={PAD.left + PLOT_WIDTH / 2}
            y={PAD.top + PLOT_HEIGHT / 2}
            dy="0.35em"
            textAnchor="middle"
            fontSize="15"
          >
            {EMPTY_TEXT}
          </text>
        )}

        {tip ? (
          <g className="chart__tooltip" pointerEvents="none">
            <rect
              className="chart__tooltip-box"
              x={tip.left}
              y={tip.top}
              width={tip.width}
              height={TOOLTIP_HEIGHT}
              rx="4"
            />
            <text
              className="chart__tooltip-text"
              x={tip.left + tip.width / 2}
              y={tip.top + TOOLTIP_HEIGHT / 2}
              dy="0.35em"
              textAnchor="middle"
              fontSize="13"
            >
              {tooltipText}
            </text>
          </g>
        ) : null}
      </svg>
    </figure>
  );
}