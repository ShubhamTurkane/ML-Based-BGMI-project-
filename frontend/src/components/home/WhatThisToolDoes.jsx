import Panel from "../common/Panel.jsx";
import BehaviorRadar from "../check/charts/BehaviorRadar.jsx";
import VerdictCard from "../check/verdict/VerdictCard.jsx";
import { DEMO_ANALYSIS } from "../../utils/constants.js";

const RADAR_MAX_WIDTH = 420;
const PREVIEW_RECOIL_PERCENT = 43;
const PREVIEW_WALLHACK_PERCENT = 11;

function buildPreview() {
  const base = DEMO_ANALYSIS && typeof DEMO_ANALYSIS === "object" ? DEMO_ANALYSIS : {};
  const probabilities =
    base.probabilities && typeof base.probabilities === "object" ? base.probabilities : {};
  const aimbot = Number(probabilities.aimbot);
  const unit = aimbot > 0 && aimbot <= 1 ? 0.01 : 1;
  return {
    ...base,
    probabilities: {
      ...probabilities,
      recoil_script: PREVIEW_RECOIL_PERCENT * unit,
      wallhack: PREVIEW_WALLHACK_PERCENT * unit,
    },
  };
}

const PREVIEW = buildPreview();

function ImageIcon() {
  return (
    <svg
      viewBox="0 0 48 48"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="5" y="9" width="38" height="30" rx="3.5" />
      <circle cx="16" cy="19" r="3.2" />
      <path d="M6 35l10-9 8 7 6-5 12 10" />
    </svg>
  );
}

function ChipIcon() {
  return (
    <svg
      viewBox="0 0 48 48"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="11" y="11" width="26" height="26" rx="3.5" />
      <path d="M17 11V5M24 11V5M31 11V5M17 43v-6M24 43v-6M31 43v-6M11 17H5M11 24H5M11 31H5M43 17h-6M43 24h-6M43 31h-6" />
      <path d="M17.5 31l3.5-10 3.5 10M18.8 28h4.4" />
      <path d="M28.5 21v10" />
    </svg>
  );
}

function BarsIcon() {
  return (
    <svg
      viewBox="0 0 48 48"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M7 42V30h7v12M20 42V24h7v18M33 42V17h7v25" />
      <path d="M6 22l11-8 8 5 15-12" />
      <path d="M31 7h9v9" />
    </svg>
  );
}

const FEATURES = [
  { key: "send", Icon: ImageIcon, lines: ["Send player’s", "stats screenshot"] },
  { key: "analyze", Icon: ChipIcon, lines: ["AI analyzes", "gameplay stats"] },
  { key: "verdict", Icon: BarsIcon, lines: ["Get live chart +", "cheat verdict"] },
];

export default function WhatThisToolDoes() {
  return (
    <Panel title="What this tool does" className="what">
      <ul className="what__features">
        {FEATURES.map(({ key, Icon, lines }) => (
          <li key={key} className="what__feature">
            <span className="what__icon">
              <Icon />
            </span>
            <span className="what__text">
              {lines.map((line) => (
                <span key={line} className="what__line">
                  {line}{" "}
                </span>
              ))}
            </span>
          </li>
        ))}
      </ul>
      <hr className="what__rule" />
      <div className="what__preview" role="group" aria-label="Example analysis preview">
        <div className="what__radar">
          <BehaviorRadar data={PREVIEW.radar} size={RADAR_MAX_WIDTH} compact />
        </div>
        <div className="what__verdict">
          <VerdictCard
            verdict={PREVIEW.verdict}
            probabilities={PREVIEW.probabilities}
            compact
            tone="yellow"
          />
        </div>
      </div>
    </Panel>
  );
}