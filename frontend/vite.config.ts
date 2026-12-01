/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

// SPA pura, sin SSR — el backend real (FastAPI, backend/api/) es el único que tiene lógica
// de negocio. Puerto 9002 (cambiado 2026-09-10 de 5173 — el usuario pidió puertos arriba de
// 9000 para no chocar con otros proyectos locales, ver scritp/iniciar-web.bat) ya está
// agregado a CORS_ORIGINS en el .env real.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 9002,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
    // 5 s (por omisión) no alcanza para el primer render en frío si la máquina está ocupada (por ejemplo, corriendo el backend en paralelo con `backend/scripts/correr_suite.py`):
    // el 2026-12-01 fallaron 3 pruebas web y 1 de la PWA solo por eso. El tiempo extra es un tope, no una espera: una prueba sana sigue terminando en milisegundos.
    testTimeout: 30000,
  },
});
