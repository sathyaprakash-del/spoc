import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // The Media Studio's service (`make media-api`). Set SPOC_MEDIA_API if port 8000 is taken. Listed first: the more specific path wins over "/api"
      "/api/media": process.env.SPOC_MEDIA_API ?? "http://127.0.0.1:8000",
      // The Decision console's API (`make api`)
      "/api": process.env.SPOC_API ?? "http://127.0.0.1:8765",
    },
  },
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  build: {
    rolldownOptions: {
      output: {
        // React and the icon set change rarely: their own chunks cache across releases and keep the app chunk small
        codeSplitting: {
          groups: [
            { name: "react", test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ },
            { name: "icons", test: /node_modules[\\/]lucide[\\/]/ },
          ],
        },
      },
    },
  },
});
