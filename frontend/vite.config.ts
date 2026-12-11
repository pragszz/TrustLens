import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Dev: `npm run dev` on :5173 proxies /api to the API (local or Laptop 2 via VITE_API).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    proxy: { "/api": { target: process.env.VITE_API ?? "http://localhost:8080", changeOrigin: true } },
  },
});
