import { defineConfig } from "vite";
import { compression } from "vite-plugin-compression2";
import { haRepoMetaPlugin } from "@faserf/ha-ui/vite-repo-meta";

export default defineConfig({
  base: "./",
  build: {
    outDir: "../custom_components/whatsapp/static/panel",
    emptyOutDir: true,
    target: "es2021",
    lib: {
      entry: "panel/src/index.ts",
      formats: ["es"],
      fileName: () => "whatsapp-panel.js",
    },
    rollupOptions: {
      output: {
        chunkFileNames: "chunks/[name]-[hash].js",
      },
    },
  },
  plugins: [
    haRepoMetaPlugin(),
    compression({ algorithm: "gzip", exclude: [/\.(br|gz)$/] }),
    compression({ algorithm: "brotliCompress", exclude: [/\.(br|gz)$/] }),
  ],
});
