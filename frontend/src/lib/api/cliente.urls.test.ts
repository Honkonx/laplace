// Resolución de la URL del backend y del agente según desde dónde se abre la web: desarrollo, red local y túnel (`web.<dominio>`).
// Las URL se calculan al cargar el módulo, así que cada caso lo importa de nuevo.
import { afterEach, describe, expect, it, vi } from "vitest";

async function cargar(url: string, opciones: { produccion?: boolean; env?: Record<string, string> } = {}) {
  vi.resetModules();
  const destino = new URL(url);
  vi.stubGlobal("location", { protocol: destino.protocol, hostname: destino.hostname, port: destino.port, origin: destino.origin, href: destino.href });
  vi.stubEnv("PROD", opciones.produccion ?? false);
  for (const [clave, valor] of Object.entries(opciones.env ?? {})) vi.stubEnv(clave, valor);
  return import("./cliente");
}

// `BASE_URL` no se exporta: se observa a qué URL llama `request`.
async function backendUsado(m: { request: (ruta: string) => Promise<unknown> }): Promise<string> {
  const llamadas: string[] = [];
  vi.stubGlobal("fetch", async (url: string) => {
    llamadas.push(String(url));
    return new Response("{}", { status: 200, headers: { "content-type": "application/json" } });
  });
  await m.request("/x");
  return llamadas[0].replace(/\/x$/, "");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("URLs de la web", () => {
  it("en desarrollo apunta al host actual con los puertos locales", async () => {
    const m = await cargar("http://localhost:9002/");
    expect([await backendUsado(m), m.AGENT_URL]).toEqual(["http://localhost:9001", "http://localhost:9100"]);
  });

  it("en desarrollo desde otro equipo de la red usa el host con el que se abrió", async () => {
    const m = await cargar("http://laptop.local:9002/");
    expect([await backendUsado(m), m.AGENT_URL]).toEqual(["http://laptop.local:9001", "http://laptop.local:9100"]);
  });

  it("compilada y abierta por puerto (local o red) usa su propio origen y el agente en el 9100", async () => {
    const m = await cargar("http://laptop.local:9001/", { produccion: true });
    expect([await backendUsado(m), m.AGENT_URL]).toEqual(["http://laptop.local:9001", "http://laptop.local:9100"]);
  });

  it("detrás del túnel, web.<dominio> es su propio origen y el agente va en agente.<dominio> sin puerto", async () => {
    const m = await cargar("https://web.ejemplo.com/", { produccion: true });
    expect([await backendUsado(m), m.AGENT_URL]).toEqual(["https://web.ejemplo.com", "https://agente.ejemplo.com"]);
  });

  it("las variables VITE_ mandan sobre el descubrimiento", async () => {
    const m = await cargar("https://web.ejemplo.com/", { produccion: true, env: { VITE_KAIROS_BACKEND_URL: "https://api.otro.com", VITE_LAPLACE_AGENT_URL: " https://bot.otro.com " } });
    expect([await backendUsado(m), m.AGENT_URL]).toEqual(["https://api.otro.com", "https://bot.otro.com"]);
  });

  it("un dominio sin el prefijo web. deja el agente en el mismo host: hay que fijar VITE_LAPLACE_AGENT_URL (límite conocido)", async () => {
    const m = await cargar("https://laplace.ejemplo.com/", { produccion: true });
    expect(m.AGENT_URL).toBe("https://laplace.ejemplo.com");
  });
});
