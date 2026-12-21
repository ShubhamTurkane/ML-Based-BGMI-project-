import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { apiOrigin } from "./apiConfig.js";

export default defineConfig(({ mode, command }) => {
  const { VITE_API_BASE_URL } = loadEnv(mode, process.cwd(), "VITE_");
  const base = apiOrigin(VITE_API_BASE_URL, command === "build");
  const proxy = {
    "/api": {
      target: base === "http://localhost:8000" || !base ? "http://127.0.0.1:8000" : base,
      changeOrigin: true,
    },
  };
  return {
    plugins: [react()],
    define: { __API_ORIGIN__: JSON.stringify(command === "build" ? base : "") },
    server: { port: 5173, host: true, proxy },
    preview: { port: 4173, host: true, proxy },
    build: { outDir: "dist", sourcemap: false },
  };
});
