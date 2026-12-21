import test from "node:test";
import assert from "node:assert/strict";
import { apiOrigin } from "../apiConfig.js";
import { fileProblem, prepareUpload } from "../src/utils/uploads.js";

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
