// Cliente HTTP al backend real de Laplace (FastAPI, backend/api/) — MISMO contrato que
// frontend/src/lib/api/ (web de escritorio). La PWA es una superficie nueva y separada, pero
// consume el mismo backend/API — nunca se inventó un endpoint nuevo acá. SPA pura, sin proxy
// server-side propio. Los endpoints de solo-lectura (partidos, predicción, simulador) no llevan
// ningún secreto — un secreto en JS del navegador es público por definición, así que nunca se
// usa `x-kairos-key` acá (eso es solo para la app móvil nativa compilada, hoy archivada). Lo que
// sí requiere identidad usa el JWT de `/api/v1/auth/login` vía el header Authorization.
//
// Nombre de la env var (VITE_KAIROS_BACKEND_URL, no VITE_LAPLACE_...): el backend real todavía
// usa nombres "Kairos" en su auth interna (header `x-kairos-key`, `KAIROS_AUTH_SECRET` en
// backend/api/core/config.py) — excepción protegida real, no una migración pendiente. Se
// mantiene el mismo nombre de variable que frontend/ para no crear una segunda convención.

const backendOverride = import.meta.env.VITE_KAIROS_BACKEND_URL?.trim();
const agentOverride = import.meta.env.VITE_LAPLACE_AGENT_URL?.trim();

function urlBackend(): string {
  if (backendOverride) return backendOverride;
  if (typeof window === "undefined") return "http://127.0.0.1:9001";
  const { hostname, protocol, port } = window.location;
  if (port || hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1") {
    return `${protocol}//${hostname}:9001`;
  }
  const hostWeb = hostname.replace(/^(pwa)(?=\.|-)/i, "web");
  return `${protocol}//${hostWeb}`;
}

export const BASE_URL = urlBackend();

function urlAgente(): string {
  if (agentOverride) return agentOverride;
  if (typeof window === "undefined") return "http://127.0.0.1:9100";
  const { hostname, protocol, port } = window.location;
  if (port || hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1") {
    return `${protocol}//${hostname}:9100`;
  }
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

function obtenerToken(): string | null {
  return localStorage.getItem("laplace_web_token") ?? localStorage.getItem("laplace_token");   // la sesión usa las mismas claves que la web (otro origen: no se mezclan); «laplace_token» es la anterior
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = obtenerToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });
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

export async function requestAt<T>(baseUrl: string, path: string, options: RequestInit = {}): Promise<T> {
  const token = obtenerToken();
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
      // respuesta sin JSON
    }
    throw new ApiError(res.status, mensaje);
  }
  return res.json() as Promise<T>;
}

/** Baja un archivo de la API con la sesión (un enlace directo no manda el JWT): lo pide con fetch y lo entrega como descarga del navegador. */
export async function descargarArchivo(path: string, nombre: string): Promise<void> {
  const token = obtenerToken();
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
