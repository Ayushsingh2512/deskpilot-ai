import tailwind from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwind()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: { "/api": loadEnv(mode, ".", "DESKPILOT_").DESKPILOT_API_PROXY_URL || "http://127.0.0.1:8014" },
  },
  test: { environment: "jsdom", setupFiles: ["./src/test-setup.ts"], maxWorkers: 2 },
}));
