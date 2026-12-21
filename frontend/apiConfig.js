export function apiOrigin(value, production) {
  const base = (value || "").trim().replace(/\/+$/, "");
  if (!base || base === "/api") return "";
  const url = new URL(base);
  if (production && ["localhost", "127.0.0.1", "[::1]", "0.0.0.0"].includes(url.hostname)) {
    // An existing local .env must never redirect a public build to the visitor's PC.
    return "";
  }
  if (!["http:", "https:"].includes(url.protocol) || (production && url.protocol !== "https:")) {
    throw new Error("VITE_API_BASE_URL must be an HTTPS origin in production.");
  }
  if (!["/", "/api"].includes(url.pathname) || url.search || url.hash || url.username || url.password) {
    throw new Error("Set VITE_API_BASE_URL to the API origin without a path, query or credentials.");
  }
  return url.origin;
}
