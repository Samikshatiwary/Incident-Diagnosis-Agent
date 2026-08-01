import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies /api to the Django backend so the SPA can call the
// REST API without CORS setup during development.
export default defineConfig(({ mode }) => {
  // Load .env* files from the project dir (".") plus real env vars — Docker Compose
  // sets VITE_API_TARGET as an actual env var; local dev sets it via frontend/.env.
  // Using "." avoids needing @types/node for process.cwd() during the prod build.
  const env = loadEnv(mode, ".", "");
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
