import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies /api to the Django backend so the SPA can call the
// REST API without CORS setup during development.
export default defineConfig(({ mode }) => {
  // Load .env* files AND real process env (Docker Compose sets VITE_API_TARGET
  // as an actual env var; local dev sets it via frontend/.env).
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_API_TARGET || "http://localhost:8000";

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target,
          changeOrigin: true,
        },
      },
    },
  };
});
