export const MAX_UPLOAD_MB = 8;

export const STEPS = ["Upload", "Scan", "Review", "Report"];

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


export const DEMO_ANALYSIS = {
  radar: RADAR_AXES.map((axis, index) => ({
    ...axis, value: [34, 61, 72, 42, 35][index],
  })),
  probabilities: { aimbot: 8, recoil_script: 54, wallhack: 11 },
  verdict: { level: "suspicious", label: "RECOIL SCRIPT", title: "SUSPICIOUS ACTIVITY", confidence: 54 },
};
