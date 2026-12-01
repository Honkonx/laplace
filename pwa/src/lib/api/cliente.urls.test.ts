// Resolución de la URL del backend y del agente según desde dónde se abre la PWA: localhost, red local y túnel (`pwa.<dominio>`).
// Las URL se calculan al cargar el módulo, así que cada caso lo importa de nuevo.
import { afterEach, describe, expect, it, vi } from "vitest";

async function cargar(url: string, env: Record<string, string> = {}) {
  vi.resetModules();
  const destino = new URL(url);
  vi.stubGlobal("location", { protocol: destino.protocol, hostname: destino.hostname, port: destino.port, origin: destino.origin, href: destino.href });
  for (const [clave, valor] of Object.entries(env)) vi.stubEnv(clave, valor);
  return import("./cliente");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("URLs de la PWA", () => {
  it("en localhost usa los puertos locales del backend y del agente", async () => {
    const m = await cargar("http://localhost:9004/");
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["http://localhost:9001", "http://localhost:9100"]);
  });

  it("en la red local conserva el host y los puertos", async () => {
    const m = await cargar("http://laptop.local:9004/");
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["http://laptop.local:9001", "http://laptop.local:9100"]);
  });

  it("en pwa.<dominio> deriva web.<dominio> y agente.<dominio> por HTTPS, sin puerto", async () => {
    const m = await cargar("https://pwa.ejemplo.com/");
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["https://web.ejemplo.com", "https://agente.ejemplo.com"]);
  });

  it("acepta el prefijo seguido de guion, como en los subdominios de prueba", async () => {
    const m = await cargar("https://pwa-prueba.ejemplo.com/");
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["https://web-prueba.ejemplo.com", "https://agente-prueba.ejemplo.com"]);
  });

  it("las variables VITE_ mandan sobre el descubrimiento", async () => {
    const m = await cargar("https://pwa.ejemplo.com/", { VITE_KAIROS_BACKEND_URL: " https://api.otro.com ", VITE_LAPLACE_AGENT_URL: "https://bot.otro.com" });
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["https://api.otro.com", "https://bot.otro.com"]);
  });

  it("un dominio sin el prefijo pwa. no cambia de host: hay que fijar las variables (límite conocido)", async () => {
    const m = await cargar("https://laplace.ejemplo.com/");
    expect([m.BASE_URL, m.AGENT_URL]).toEqual(["https://laplace.ejemplo.com", "https://laplace.ejemplo.com"]);
  });
});
