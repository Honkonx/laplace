import { request } from "./cliente";

// ---- Simulador de liga ----

export interface PuntosSimulados {
  p05: number;
  p50: number;
  p95: number;
  media: number;
}

export interface LigaSimulable {
  slug: string;
  nombre: string;
  disponible: boolean;
  temporada?: string;
  datos_hasta?: string;
  partidos_pendientes?: number;
  motivo?: string;
}

export interface ResultadoSimulador {
  ok: boolean;
  razon?: string;
  liga_slug?: string;
  liga_nombre?: string;
  temporada?: string;
  n_simulaciones?: number;
  partidos_pendientes?: number;
  partidos_jugados?: number;
  datos_hasta?: string;
  aviso?: string;
  tabla?: Record<
    string,
    { prob_campeon: number; prob_copa: number; prob_descenso: number; posicion_promedio: number; puntos?: PuntosSimulados }
  >;
}

export async function ligasSimulables() {
  return request<{ ligas: LigaSimulable[]; requiere: string; mensaje: string }>("/api/v1/simulador");
}

export async function simularLiga(ligaSlug: string) {
  return request<ResultadoSimulador>(`/api/v1/simulador/${ligaSlug}`);
}
