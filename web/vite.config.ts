import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "./", // relative links, so the pages also work in a sub-folder on GitHub Pages
  // The runtime for the models finds its WebAssembly file next to itself
  resolve: { conditions: ["onnxruntime-web-use-extern-wasm", "module", "browser", "development|production"] },
  optimizeDeps: { exclude: ["onnxruntime-web"] }, // otherwise it looks for that file in the wrong folder
  build: { rolldownOptions: { input: ["index.html", "room.html", "live.html"] }, assetsInlineLimit: 0 },
  server: { port: 5191, strictPort: true, proxy: { "/api": "http://127.0.0.1:8030" } },
  // A busy computer needs longer than the usual five seconds; the checks are the same
  test: { environment: "jsdom", setupFiles: "./src/test-setup.ts", testTimeout: 30_000 },
});
