import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  base: "/static/",
  plugins: [vue()],
  build: {
    outDir: "../app/static/dist",
    emptyOutDir: true,
  },
});
