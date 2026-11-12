import { useState } from "react";
import { RADAR_AXES } from "../../../utils/constants.js";
import { clamp } from "../../../utils/formatters.js";

const FULL_LAYOUT = {
  width: 400,
  height: 290,
  cx: 200,
  cy: 160,
  radius: 100,
  labelGap: 18,
  fontSize: 14,
  lineHeight: 16,
  stacked: true,
};

const COMPACT_LAYOUT = {
  width: 480,
  height: 290,
  cx: 240,
  cy: 158,
  radius: 96,
  labelGap: 16,
  fontSize: 13,
  lineHeight: 15,
  stacked: false,
};

const RING_LEVELS = [0.25, 0.5, 0.75, 1];
const START_ANGLE = -90;
const TOOLTIP_HEIGHT = 24;
const TOOLTIP_CHAR_WIDTH = 7;
const TOOLTIP_PADDING = 18;
const TOOLTIP_MIN_WIDTH = 64;
const TOOLTIP_MARGIN = 4;
const TOOLTIP_OFFSET = 12;
const DOT_RADIUS = 4.5;
const HALO_RADIUS = 9;
const HIT_RADIUS = 14;

const STACKED_LABELS = {
  headshot_rate: ["Headshot Rate"],
  reaction_time: ["Reaction", "Time"],
  recoil_control: ["Recoil", "Control"],
  kd_spike: ["K/D Spike"],
  damage_match: ["Damage/", "Match"],
};

function polar(layout, radius, index) {
  const angle = ((START_ANGLE + (360 / RADAR_AXES.length) * index) * Math.PI) / 180;
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  return { x: layout.cx + radius * cos, y: layout.cy + radius * sin, cos, sin };
}

function pointsAttribute(points) {
  return points.map((point) => `${point.x.toFixed(2)},${point.y.toFixed(2)}`).join(" ");
}

function valueFor(data, key) {
  if (!Array.isArray(data)) {
    return 0;
  }
  const entry = data.find((item) => item && item.key === key);
  return entry ? clamp(entry.value, 0, 100) : 0;
}

function labelPlacement(axis, index, layout) {
  const lines = layout.stacked ? STACKED_LABELS[axis.key] || [axis.label] : [axis.label];
  const anchorPoint = polar(layout, layout.radius + layout.labelGap, index);
  let anchor = "middle";
  if (anchorPoint.cos > 0.3) {
    anchor = "start";
  } else if (anchorPoint.cos < -0.3) {
    anchor = "end";
  }
  const spread = (lines.length - 1) * layout.lineHeight;
  const firstY =
    anchorPoint.sin < -0.9
      ? anchorPoint.y - spread
      : anchorPoint.y - spread / 2 + layout.fontSize * 0.35;
  return { lines, anchor, x: anchorPoint.x, y: firstY };
}

function tooltipFor(text, x, y, layout) {
  const width = Math.max(text.length * TOOLTIP_CHAR_WIDTH + TOOLTIP_PADDING, TOOLTIP_MIN_WIDTH);
  const left = Math.min(
    Math.max(x - width / 2, TOOLTIP_MARGIN),
    layout.width - width - TOOLTIP_MARGIN
  );
  const above = y - TOOLTIP_HEIGHT - TOOLTIP_OFFSET;
  const top = above < TOOLTIP_MARGIN ? y + TOOLTIP_OFFSET : above;
  return { left, top, width };
}

export default function BehaviorRadar({ data, size, compact = false }) {
  const [active, setActive] = useState(null);
  const layout = compact ? COMPACT_LAYOUT : FULL_LAYOUT;
  const maxWidth = Number.isFinite(size) && size > 0 ? size : layout.width;

  const vertices = RADAR_AXES.map((axis, index) => {
    const value = Math.round(valueFor(data, axis.key));
    const point = polar(layout, (layout.radius * value) / 100, index);
    return { key: axis.key, label: axis.label, value, x: point.x, y: point.y };
  });
  const rings = RING_LEVELS.map((level) =>
    RADAR_AXES.map((axis, index) => polar(layout, layout.radius * level, index))
  );
  const rim = rings[rings.length - 1];
  const labels = RADAR_AXES.map((axis, index) => labelPlacement(axis, index, layout));
  const summary = `Player behavior radar. ${vertices
    .map((vertex) => `${vertex.label} ${vertex.value}`)
    .join(", ")}.`;

  const hovered = active !== null && vertices[active] ? vertices[active] : null;
  const tooltipText = hovered ? `${hovered.label}: ${hovered.value}` : "";
  const tip = hovered ? tooltipFor(tooltipText, hovered.x, hovered.y, layout) : null;

  const handleKeyDown = (event) => {
    if (event.key === "Escape") {
      setActive(null);
    }
  };

  return (
    <figure className={compact ? "radar radar--compact" : "radar"} style={{ maxWidth }}>
      <svg
        className="radar__svg"
        viewBox={`0 0 ${layout.width} ${layout.height}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label={summary}
      >
        {rings.map((ring, index) => (
          <polygon
            key={RING_LEVELS[index]}
            className={index === rings.length - 1 ? "radar__ring radar__ring--outer" : "radar__ring"}
            points={pointsAttribute(ring)}
          />
        ))}

        {rim.map((point, index) => (
          <line
            key={RADAR_AXES[index].key}
            className="radar__axis"
            x1={layout.cx}
            y1={layout.cy}
            x2={point.x}
            y2={point.y}
          />
        ))}

        {labels.map((label, index) => (
          <text
            key={RADAR_AXES[index].key}
            className="radar__label"
            x={label.x}
            y={label.y}
            textAnchor={label.anchor}
            fontSize={layout.fontSize}
          >
            {label.lines.map((line, lineIndex) => (
              <tspan key={line} x={label.x} dy={lineIndex === 0 ? 0 : layout.lineHeight}>
                {line}
              </tspan>
            ))}
          </text>
        ))}

        <g className="radar__data" style={{ transformOrigin: `${layout.cx}px ${layout.cy}px` }}>
          <polygon className="radar__area" points={pointsAttribute(vertices)} />
          {vertices.map((vertex, index) => (
            <g
              key={vertex.key}
              className="radar__point"
              tabIndex={0}
              role="img"
              aria-label={`${vertex.label}: ${vertex.value}`}
              onMouseEnter={() => setActive(index)}
              onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              onKeyDown={handleKeyDown}
            >
              <circle className="chart__halo" cx={vertex.x} cy={vertex.y} r={HALO_RADIUS} />
              <circle className="radar__dot" cx={vertex.x} cy={vertex.y} r={DOT_RADIUS} />
              <circle className="chart__hit" cx={vertex.x} cy={vertex.y} r={HIT_RADIUS} />
            </g>
          ))}
        </g>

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