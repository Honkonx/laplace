// Cliente HTTP al backend real de Laplace (FastAPI, backend/api/). SPA pura — todo fetch()
// va directo al backend, sin proxy server-side propio (la web no tiene servidor). Los
// endpoints de solo-lectura (partidos, predicción, simulador) no llevan ningún secreto — un
// secreto en JS del navegador es público por definición, así que nunca se usa `x-kairos-key`
// acá (eso es solo para la app móvil compilada). Lo que sí requiere identidad usa el JWT de
// `/api/v1/auth/login` vía el header Authorization.

// Producción: `web.<dominio>` sirve la web/API en 9001 y `agente.<dominio>` publica el
// proceso independiente en 9100. En localhost/LAN se conservan los puertos locales. Las
// variables VITE_* permiten sustituir el descubrimiento si se usan otros hostnames.
const ES_PRODUCCION = import.meta.env.PROD && typeof window !== "undefined";
const backendOverride = import.meta.env.VITE_KAIROS_BACKEND_URL?.trim();
const agentOverride = import.meta.env.VITE_LAPLACE_AGENT_URL?.trim();

function urlBackend(): string {
  if (backendOverride) return backendOverride;
  if (typeof window === "undefined") return "http://127.0.0.1:9001";
  if (ES_PRODUCCION) return window.location.origin;
  // En Vite dev, el navegador puede abrirse desde otro dispositivo de la LAN; usar su host
  // actual para alcanzar el backend que escucha en el mismo equipo, puerto 9001.
  return `${window.location.protocol}//${window.location.hostname}:9001`;
}

const BASE_URL = urlBackend();

function urlAgente(): string {
  if (agentOverride) return agentOverride;
  if (typeof window === "undefined") return "http://127.0.0.1:9100";
  const { hostname, protocol, port } = window.location;
  if (!ES_PRODUCCION || port) return `${protocol}//${hostname}:9100`;
  const hostAgente = hostname.replace(/^(web|pwa)(?=\.|-)/i, "agente");
  return `${protocol}//${hostAgente}`;
}

export const AGENT_URL = urlAgente();

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    /** Segundos indicados por el header Retry-After (429), si el backend lo envió. */
    public retryAfter?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  return requestAt(BASE_URL, path, options);
}

export async function requestAt<T>(baseUrl: string, path: string, options: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem("laplace_web_token");
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${baseUrl}${path}`, { ...options, headers });
  if (!res.ok) {
    let mensaje = `Error ${res.status}`;
    try {
      const body = await res.json();
      mensaje = body.detail ?? mensaje;
    } catch {
      // respuesta sin JSON — nos quedamos con el mensaje genérico
    }
    const espera = Number(res.headers.get("Retry-After"));
    throw new ApiError(res.status, mensaje, Number.isFinite(espera) && espera > 0 ? espera : undefined);
  }
  return res.json() as Promise<T>;
}

/** Baja un archivo de la API con la sesión (un enlace directo no manda el JWT): lo pide con fetch y lo entrega como descarga del navegador. */
export async function descargarArchivo(path: string, nombre: string): Promise<void> {
  const token = localStorage.getItem("laplace_web_token");
  const res = await fetch(`${BASE_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) {
    let mensaje = `Error ${res.status}`;
    try {
      mensaje = (await res.json()).detail ?? mensaje;
    } catch {
      // respuesta sin JSON — nos quedamos con el mensaje genérico
    }
    throw new ApiError(res.status, mensaje);
  }
  const url = URL.createObjectURL(await res.blob());
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}
