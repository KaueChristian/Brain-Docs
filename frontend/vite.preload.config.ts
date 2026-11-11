import { defineConfig } from "vite";
import path from "path";

export default defineConfig({
  build: {
    ssr: true,
    rollupOptions: {
      input: path.resolve(import.meta.dirname, "electron/preload.ts"),
      external: ["electron"],
      output: {
        format: "cjs",
        entryFileNames: "preload.cjs",
      },
    },
    outDir: "dist-electron",
    emptyOutDir: false,
  },
});