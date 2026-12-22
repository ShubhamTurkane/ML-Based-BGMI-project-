import test from "node:test";
import assert from "node:assert/strict";
import { apiOrigin } from "../apiConfig.js";
import { fileProblem, prepareUpload } from "../src/utils/uploads.js";
import { buildShareText } from "../src/utils/formatters.js";
import { reviewFields, validAnalysis } from "../src/api/analysis.js";

test("review keeps zero and fractional stats and discards malformed fields", () => {
  assert.deepEqual(reviewFields({
    ratio_label: "F/D",
    partial_stats: { matches: null, kd_ratio: {}, headshot_pct: 15.8, wins: 0, damage: 1331.8, unknown: 3 },
  }), { ratioLabel: "F/D", partialStats: { headshot_pct: 15.8, wins: 0, damage: 1331.8 } });
});

test("incomplete responses never reach the verdict card", () => {
  const report = {
    analysis_id: "123456789abc", meta: { ratio_label: "F/D", model_source: "none" },
    stats: { matches: 12, kd_ratio: 7.29, headshot_pct: 15.8 },
    verdict: { level: "insufficient", confidence: null, message: "Play 20 matches.", title: "NEED MORE DATA", label: "NONE" },
    probabilities: null,
    reasons: [{ text: "12 matches." }], radar: [], comparison: [], kd_trend: null,
  };
  assert(validAnalysis(report));
  for (const bad of [null, "<html>", { ...report, verdict: {} }, { ...report, stats: null },
                     { ...report, reasons: [null] }, { ...report, meta: undefined }]) {
    assert.equal(validAnalysis(bad), false);
  }
});

test("shared stats identify the ratio on the screen and manual review", () => {
  const result = {
    verdict: { level: "clean", title: "NO CHEAT DETECTED" },
    stats: { matches: 75, kd_ratio: 3.75, headshot_pct: 14.5 },
    meta: { ratio_label: "F/D", reviewed: true },
  };
  const text = buildShareText(result);
  assert.match(text, /F\/D 3\.75/);
  assert.match(text, /reviewed manually/);
  assert.doesNotMatch(text, /estimate for K\/D/);
  assert.match(buildShareText({ ...result, meta: {} }), /K\/D 3\.75/);
});

test("production uploads never go to a visitor's loopback address", () => {
  for (const base of [undefined, "", "/api", "http://localhost:8000", "http://127.0.0.1:8000/api"]) {
    assert.equal(apiOrigin(base, true), "");
  }
  assert.equal(apiOrigin("https://api.example.org/api/", true), "https://api.example.org");
  assert.throws(() => apiOrigin("http://insecure.example.org", true));
  assert.equal(apiOrigin("http://localhost:8000", false), "http://localhost:8000");
});

test("both upload views accept image types and missing MIME metadata", async () => {
  for (const type of ["image/webp", "image/heic", "image/gif", "image/bmp", "image/tiff",
                      "image/avif", "image/jpeg", "image/png", "application/octet-stream", ""]) {
    const file = { name: "screenshot", type, size: 1024 };
    assert.equal(fileProblem(file), null);
    assert.equal(await prepareUpload(file, true), file);
  }
  assert.equal(fileProblem({ type: "application/pdf", size: 125 }).code, "invalid_file_type");
  assert.equal(fileProblem({ size: 0 }).code, "invalid_image");
  assert.equal(fileProblem({ size: 8 * 1024 * 1024 + 1 }).code, "file_too_large");
});

test("hard rules display all reasons and never create scores", () => {
  const report = {
    analysis_id: "abcdef123456", meta: { model_source: "rule", ratio_label: "F/D" },
    stats: { matches: 25, accuracy_pct: 30, most_finishes: 80 },
    verdict: { level: "cheat", confidence: null, title: "CHEATER", label: "HARD RULE", message: "Please stop." },
    probabilities: null, radar: [], comparison: [],
    reasons: [{ text: "30% accuracy." }, { text: "80 finishes." }],
  };
  assert(validAnalysis(report));
  assert(!validAnalysis({ ...report, probabilities: { aimbot: 0 } }));
  assert(!validAnalysis({ ...report, meta: { ...report.meta, model_source: "trained" } }));
  const text = buildShareText(report);
  assert.match(text, /Please stop\.\n30% accuracy\.\n80 finishes\./);
  assert.doesNotMatch(text, /model score|aimbot|wallhack|recoil script/i);
});

test("sharing a near miss preserves threshold precision and zero assists", () => {
  const text = buildShareText({
    verdict: { level: "clean", title: "NO CHEAT DETECTED" },
    stats: { matches: 80, kd_ratio: 34.99, headshot_pct: 39.99, accuracy_pct: 29.99, avg_assists: 0, most_finishes: 79 },
    meta: { ratio_label: "F/D" },
  });
  assert.match(text, /34\.99.*39\.99%/);
  assert.match(text, /29\.99%.*Avg assists 0.*Most finishes 79/);
});
