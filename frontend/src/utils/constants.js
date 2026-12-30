export const MAX_UPLOAD_MB = 8;

export const STEPS = ["Upload", "Scan", "Review", "Report"];

export const PERSPECTIVES = ["Classic (TPP)", "Classic (FPP)"];
export const ULTIMATE_ROYALE = "Ultimate Royale (Ranked)";
export const GAME_MODES = ["Solo", "Duo", "Squad", ULTIMATE_ROYALE];
export const REGIONS = ["Asia", "Europe", "North America", "South America", "Middle East"];

export const DEFAULT_PERSPECTIVE = "Classic (TPP)";
export const DEFAULT_GAME_MODE = "Squad";
export const DEFAULT_REGION = "Asia";

export const RADAR_AXES = [
  { key: "headshot_rate", label: "Headshot Rate" },
  { key: "accuracy", label: "Accuracy" },
  { key: "win_rate", label: "Win rate" },
  { key: "top10_rate", label: "Top 10" },
  { key: "damage_match", label: "Damage/Match" },
];

export const HERO_IMAGE = "/hero/hero-bg.png";


export const DEMO_ANALYSIS = {
  radar: RADAR_AXES.map((axis, index) => ({
    ...axis, value: [18, 16, 12, 42, 35][index],
  })),
  probabilities: { aimbot: 8, recoil_script: 14, wallhack: 11 },
  verdict: { level: "clean", label: "NONE", title: "NO CHEAT DETECTED", confidence: 86, message: "Well played!" },
};
