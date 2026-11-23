import { descargarArchivo, request } from "./cliente";

// ---- Historial y estado (mismas llamadas que frontend/) ----

export interface PrecisionUsuario { picks_consultados: number; sin_pronostico: number; verificados: number; aciertos: number; pendientes: number; acierto_pct: number | null; por_confianza: Record<string, { verificados: number; aciertos: number }>; muestra_minima: number; concluyente: boolean; nota: string; }

export async function obtenerPrecisionUsuario() { return request<PrecisionUsuario>("/api/v1/web/history/accuracy"); }

export async function obtenerHistorialWeb() { return request<{ total: number; items: Array<{ id: number; match_id: string; date: string; league: string | null; home: string | null; away: string | null; pick: string | null; confidence: string | null; created_at: string }> }>("/api/v1/web/history"); }

export async function obtenerTrackRecord() { return request<{ volumen_real: { total?: number; evaluados?: number }; pick_final: { winrate?: number | null; muestra?: number }; brier_score: { valor?: number | null; muestra?: number }; rps: { rps_promedio: number | null; muestra: number; confiable: boolean; nota: string }; advertencia_general?: string }>("/api/v1/track-record"); }

export interface FuenteDeportiva { id: string; configured: boolean; role: string; healthy: boolean | null; status_http: number | null; latency_ms: number | null; quota_remaining: string | null; detail: string | null; last_verified: string | null; }

export async function obtenerFuentesDeportivas() {
  return request<{ sources: FuenteDeportiva[]; note: string }>("/api/v1/admin/sports/fuentes");
}

export interface JobScheduler { ultimo_exitoso_en: string | null; ultima_corrida_en: string | null; ultima_corrida_ok: boolean | null; estado: string; atrasado: boolean; edad_minutos: number | null; ventana_minutos: number; }

export async function obtenerEstadoScheduler() {
  return request<{ scheduler_corriendo: boolean; saludable: boolean; jobs: Record<string, JobScheduler> }>("/api/v1/scheduler/status");
}

/** PEND-7: los últimos pronósticos ya verificados en CSV (con sesión; hasta 1.000 partidos). */
export const descargarPronosticosCsv = () => descargarArchivo("/api/v1/track-record/pronosticos.csv", "laplace_pronosticos_verificados.csv");
