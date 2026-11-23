import { request } from "./cliente";

// ---- Predicción ----

export interface ModuloResultado {
  ok: boolean;
  pick: string;
  prob_local: number;
  prob_empate: number;
  prob_visitante: number;
  confianza_score: number;
  confianza: string;
  score_para_claude?: string;
  marcador_probable?: string;
  over25_prob?: number;
  btts_prob?: number;
}

export interface ConsensoResultado {
  pick_final: string;
  nivel: string;
  score_consenso: number;
  confianza_final: string;
  detalle: string;
  total_modulos: number;
  coinciden: number;
  prob_ponderada?: { local: number; empate: number; visitante: number };
  peso_efectivo?: Record<string, number>;
  modulos_en_consenso?: string[];
  modulos_disidentes?: string[];
}

export interface TasaBaseLiga {
  /** "liga": frecuencias de esa liga; "general": promedio de todas las ligas con histórico. */
  nivel?: "liga" | "general";
  pct_local?: number | null;
  pct_empate?: number | null;
  pct_visitante?: number | null;
  partidos?: number | null;
}

export interface GolesEquipo {
  esperados: number;
  p0: number;
  p1: number;
  p2: number;
  p3_o_mas: number;
  marca: number;
}

export interface GolesPorEquipoResumen {
  local: GolesEquipo;
  visitante: GolesEquipo;
  acierto_historico_marcador?: number | null;
}

/** Lectura del modelo propio; los goles por equipo solo llegan si el modelo los validó. */
export interface ModeloLaplaceResumen {
  marcador_mas_probable?: string | null;
  goles_por_equipo?: GolesPorEquipoResumen | null;
}

export interface ResultadoPrediccion {
  partido_id: string;
  local: string;
  visitante: string;
  liga: string;
  modulos: Record<string, ModuloResultado | null>;
  modulos_skip: Record<string, string>;
  consenso: ConsensoResultado;
  standings_info?: string;
  odds_info?: string;
  h2h_resumen?: string;
  calidad_datos?: { eligible: boolean; tier?: string; sources?: string[]; source_count?: number; reason?: string | null };
  motivos_sin_pronostico?: string[];
  referencia_tasa_base?: TasaBaseLiga | null;
  modelo_laplace?: ModeloLaplaceResumen | null;
}

export async function pedirPrediccion(partido: {
  match_id: string;
  local: string;
  visitante: string;
  liga: string;
  fecha: string;
}) {
  return request<ResultadoPrediccion>("/api/v1/prediccion-web", {
    method: "POST",
    body: JSON.stringify(partido),
  });
}
