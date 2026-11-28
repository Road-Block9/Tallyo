import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Vite development configuration
// Configures dev server proxy to forward /api requests to the Flask backend (port 5000)
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5000",
        changeOrigin: true,
      },
    },
  },
});
