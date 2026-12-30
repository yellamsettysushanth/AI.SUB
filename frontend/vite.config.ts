import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The finished page goes into the Python app, which serves it. `npm run dev` passes API calls on to it.
export default defineConfig(({ command }) => ({
  plugins: [react(), tailwindcss()],
  base: command === "build" ? "/static/web/" : "/",
  build: { outDir: "../app/static/web", emptyOutDir: true, chunkSizeWarningLimit: 700 },
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:5050", "/static": "http://127.0.0.1:5050" } },
}));
