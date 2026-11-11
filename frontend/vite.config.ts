import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// `vite --mode sandbox` (or sandbox2) proxies to an isolated sandbox API (backend/scripts/sandbox.py) instead of the real one.
// `--mode wt` proxies to a git worktree's own API on :8010; its node_modules is a junction, so symlinks are kept as is.
// `--mode vercel` builds into frontend/dist for the Vercel frontend service.
export default defineConfig(({ mode }) => {
  const api = { sandbox: "http://127.0.0.1:8002", sandbox2: "http://127.0.0.1:8003", wt: "http://127.0.0.1:8010" }[mode]
    ?? "http://127.0.0.1:8000";
  return {
    plugins: [react(), tailwindcss()],
    resolve: { preserveSymlinks: mode === "wt" },
    // `--mode vercel` (vercel.json's build command): Vercel serves the UI as its own service from frontend/dist.
    // Every other build goes to backend/static, which FastAPI serves.
    build: { outDir: mode === "vercel" ? "dist" : "../backend/static", emptyOutDir: true, chunkSizeWarningLimit: 1200 },
    server: {
      port: 5173,
      proxy: { "/api": api, "/files": api },
    },
  };
});
