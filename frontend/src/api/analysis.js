const CORE = ["matches", "kd_ratio", "headshot_pct"];
const FIELDS = [...CORE, "wins", "top10", "damage", "accuracy_pct", "avg_assists", "most_finishes"];


// Keep unknown or malformed values out of React text nodes and numeric inputs.
export function reviewFields(detail) {
  const partialStats = {};
  for (const key of FIELDS) {
    const value = detail.partial_stats?.[key];
    if (Number.isFinite(value)) partialStats[key] = value;
  }
  return { partialStats, ratioLabel: detail.ratio_label === "F/D" ? "F/D" : "K/D" };
}

export function validAnalysis(data) {
  const verdict = data?.verdict;
  const source = data?.meta?.model_source;
  const unscored = (source === "none" && verdict?.level === "insufficient") ||
    (source === "rule" && verdict?.level === "cheat");
  const validScores = unscored
    ? verdict.confidence === null && data.probabilities === null
    : source === "trained" && ["clean", "cheat"].includes(verdict?.level) &&
      Number.isFinite(verdict.confidence) && CORE.every(key => Number.isFinite(data.stats?.[key])) &&
      ["aimbot", "recoil_script", "wallhack"].every(key => Number.isFinite(data.probabilities?.[key]));
  return Boolean(
    typeof data?.analysis_id === "string" && data.analysis_id && ["F/D", "K/D"].includes(data.meta?.ratio_label) &&
    (data.meta.imputed_fields == null || (Array.isArray(data.meta.imputed_fields) &&
      data.meta.imputed_fields.every(field => FIELDS.includes(field)))) &&
    Number.isInteger(data.stats?.matches) && data.stats.matches >= 0 && validScores &&
    FIELDS.every(key => data.stats[key] == null || Number.isFinite(data.stats[key])) &&
    typeof verdict.message === "string" && verdict.message.trim() &&
    typeof verdict.title === "string" && typeof verdict.label === "string" &&
    Array.isArray(data.reasons) && data.reasons.length > 0 && data.reasons.every(item => typeof item?.text === "string") &&
    Array.isArray(data.comparison) && data.comparison.every(item => typeof item?.label === "string") &&
    Array.isArray(data.radar) && data.radar.every(item => typeof item?.key === "string") &&
    (data.kd_trend == null || (Array.isArray(data.kd_trend) &&
      data.kd_trend.every(item => typeof item?.day === "string" && Number.isFinite(item.kd))))
  );
}
