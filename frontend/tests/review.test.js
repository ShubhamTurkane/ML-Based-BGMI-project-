import test from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { FIELDS, validAnalysis } from "../src/api/analysis.js";

test("review requires all nine stats and the mode menu accepts Ultimate Royale", async () => {
  const vite = await createServer({
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { default: Review } = await vite.ssrLoadModule("/src/components/check/StatsReview.jsx");
    const { default: Menu } = await vite.ssrLoadModule("/src/components/check/ModeRegionSelect.jsx");
    const form = renderToStaticMarkup(createElement(Review, {
      error: { ratioLabel: "F/D", partialStats: { wins: 0, headshot_pct: 12.6 } },
    }));
    const inputs = form.match(/<input type="number"[^>]*>/g);
    assert.equal(inputs.length, 9);
    assert.match(form, /F\/D ratio/);
    assert.doesNotMatch(form, /optional/i);
    for (const field of FIELDS) {
      const input = inputs.find(tag => tag.includes('name="' + field + '"'));
      assert.match(input, /\brequired\b/);
      assert.match(input, /placeholder="Required"/);
    }
    const mode = "Ultimate Royale (Ranked)";
    const menu = renderToStaticMarkup(createElement(Menu, { gameMode: mode, region: "Asia" }));
    assert.match(menu, /<option value="Ultimate Royale \(Ranked\)" selected="">Ultimate Royale \(Ranked\)<\/option>/);
  } finally {
    await vite.close();
  }
});

test("a scored result must include every numeric stat, including zeros", () => {
  const report = {
    analysis_id: "123456789abc", meta: { ratio_label: "F/D", model_source: "trained" },
    stats: { matches: 50, kd_ratio: 2.73, headshot_pct: 15, wins: 0, top10: 5, damage: 470,
      accuracy_pct: 13, avg_assists: 0, most_finishes: 10 },
    verdict: { level: "clean", confidence: 80, message: "Well played!", title: "NO CHEAT DETECTED", label: "NONE" },
    probabilities: { aimbot: 0, recoil_script: 20, wallhack: 2 },
    reasons: [{ text: "All readings verified." }], radar: [], comparison: [],
  };
  assert(validAnalysis(report));
  for (const key of FIELDS) {
    assert(!validAnalysis({ ...report, stats: { ...report.stats, [key]: null } }));
  }
});
