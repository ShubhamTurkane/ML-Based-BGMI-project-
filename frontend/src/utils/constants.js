const rawBase = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const API_BASE_URL = String(rawBase).trim().replace(/\/+$/, "");

export const MAX_UPLOAD_MB = 8;
export const ACCEPTED_TYPES = ["image/png", "image/jpeg"];

export const STEPS = ["Upload", "Scan", "Analyze", "Verdict"];

export const PERSPECTIVES = ["Classic (TPP)", "Classic (FPP)"];
export const GAME_MODES = ["Solo", "Duo", "Squad"];
export const REGIONS = ["Asia", "Europe", "North America", "South America", "Middle East"];

export const DEFAULT_PERSPECTIVE = "Classic (TPP)";
export const DEFAULT_GAME_MODE = "Squad";
export const DEFAULT_REGION = "Asia";

export const RADAR_AXES = [
  { key: "headshot_rate", label: "Headshot Rate" },
  { key: "reaction_time", label: "Reaction Time" },
  { key: "recoil_control", label: "Recoil Control" },
  { key: "kd_spike", label: "K/D Spike" },
  { key: "damage_match", label: "Damage/Match" },
];

export const HERO_IMAGE = "/hero/hero-bg.png";
export const AVATAR_IMAGE = "/avatar.png";

const DEMO_KD = [2.5, 4, 5, 4.8, 6.5, 9, 17];
const DEMO_RADAR = [96, 80, 88, 84, 80];

export const DEMO_ANALYSIS = {
  analysis_id: "demo00000000",
  created_at: "2026-01-01T00:00:00Z",
  scan_time_seconds: 2.3,
  filename: "player_stats.png",
  meta: {
    game_mode: "Squad",
    region: "Asia",
    perspective: "Classic (TPP)",
    model_source: "heuristic",
    low_sample: false,
    imputed_fields: [],
    ocr_mean_confidence: 0.91,
  },
  stats: {
    matches: 284,
    kd_ratio: 12.6,
    headshot_pct: 78.4,
    wins: 112,
    top10: 215,
    damage: 2573,
  },
  radar: RADAR_AXES.map((axis, index) => ({
    key: axis.key,
    label: axis.label,
    value: DEMO_RADAR[index],
  })),
  comparison: [
    {
      key: "headshot_rate",
      label: "Headshot Rate",
      value: 76.8,
      unit: "%",
      normal: 25,
      fill: 0.768,
      estimated: false,
    },
    {
      key: "reaction_time",
      label: "Reaction Time",
      value: 94,
      unit: "ms",
      normal: 210,
      fill: 0.313,
      estimated: true,
    },
    {
      key: "recoil_control",
      label: "Recoil Control",
      value: 95,
      unit: "%",
      normal: 60,
      fill: 0.95,
      estimated: true,
    },
  ],
  kd_trend: DEMO_KD.map((kd, index) => ({ day: `D${index + 1}`, kd })),
  probabilities: { aimbot: 84, recoil_script: 38, wallhack: 9 },
  verdict: {
    level: "cheat",
    label: "AIMBOT",
    title: "SUSPECTED CHEAT",
    confidence: 84,
  },
  reasons: [
    { key: "headshot", icon: "crosshair", text: "Headshot rate far above normal." },
    { key: "reaction", icon: "bolt", text: "Inhuman reaction time." },
    { key: "kd_jump", icon: "trend", text: "Sudden K/D jump in 2 days." },
  ],
};