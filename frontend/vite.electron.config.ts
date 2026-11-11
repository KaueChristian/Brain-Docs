import { defineConfig } from "vite";
import path from "path";

export default defineConfig({
  build: {
    ssr: true,
    rollupOptions: {
      input: path.resolve(import.meta.dirname, "electron/main.ts"),
      external: ["electron"],
      output: {
        format: "es",
        entryFileNames: "main.js",
      },
    },
    outDir: "dist-electron",
    emptyOutDir: true,
  },
});