import path from "path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"
import { viteStaticCopy } from "vite-plugin-static-copy"

// Arquivos que o pdf.js busca em tempo de execução para desenhar o PDF no leitor
// (Etapa 4): mapas de caracteres, as 14 fontes-padrão que um PDF pode usar sem
// embutir, os decodificadores de imagem em WebAssembly e os perfis de cor. Vão
// para dentro do build (`pdfjs/`), nunca de CDN: a execução é 100% local e o
// leitor precisa abrir sem rede.
const RECURSOS_PDFJS = ["cmaps", "standard_fonts", "wasm", "iccs"]

// https://vite.dev/config/
export default defineConfig({
  base: "./",
  plugins: [
    react(),
    tailwindcss(),
    viteStaticCopy({
      targets: RECURSOS_PDFJS.map((pasta) => ({
        src: `node_modules/pdfjs-dist/${pasta}/*`,
        dest: "pdfjs",
        // Tira `node_modules/pdfjs-dist` do destino: fica `pdfjs/<pasta>/<arquivo>`.
        rename: { stripBase: 2 },
      })),
    }),
  ],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
})
