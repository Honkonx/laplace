import { request } from "./cliente";

// Tabla de una liga y memoria de un equipo (GET /api/v1/ligas/{slug} y /api/v1/ml/equipo/{codigo}/{equipo}). Públicos y de solo lectura.

export interface FilaTabla { posicion: number; equipo: string; pj: number; pts: number; gf: number; gc: number; dg: number }
export interface TablaLiga {
  ok: boolean; slug: string; nombre: string; codigo?: string; razon?: string;
  temporada?: string; datos_hasta?: string; partidos_jugados?: number;
  tabla?: FilaTabla[]; equipos_poca_historia?: string[];
  temporadas?: string[]; completa?: boolean; partidos_pendientes?: number | null;
}
export interface MemoriaEquipo {
  liga: string; equipo: string; rating_elo: number; goles_a_favor: number; goles_en_contra: number; forma_puntos_por_partido: number;
  partidos: number; fiabilidad: "baja" | "normal"; media_liga: { goles_local: number; goles_visitante: number }; fuente: string; actualizado_en: string | null;
}

export const obtenerTablaLiga = (slug: string, temporada?: string) =>
  request<TablaLiga>(`/api/v1/ligas/${encodeURIComponent(slug)}${temporada ? `?temporada=${encodeURIComponent(temporada)}` : ""}`);
export const obtenerMemoriaEquipo = (codigo: string, equipo: string) => request<MemoriaEquipo>(`/api/v1/ml/equipo/${encodeURIComponent(codigo)}/${encodeURIComponent(equipo)}`);
