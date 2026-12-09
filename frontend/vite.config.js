import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite is the tool that runs the app while we develop (`npm run dev`) and
// packs it into plain HTML/CSS/JS files for the web (`npm run build`).
export default defineConfig({
  plugins: [react()],
  server: { host: true, port: 5173 },
});
