// Cliente de solo lectura de las métricas públicas con intervalo (GET /api/v1/track-record/transparencia, sin sesión).
import { descargarArchivo, request } from "./cliente";

export interface ConIntervalo { valor: number; ic95: [number, number] | null }
export interface PuntoCurva { cobertura: number; n: number; confianza_minima: number; acierto: number; ic95_acierto: [number, number] | null; rps: number }
export interface RangoPlausible { disponible: boolean; nivel_nominal: number; motivo: string; cobertura_medida?: number; tamano_medio?: number; n_prueba?: number }
export interface Transparencia {
  modelo: string; n: number; confiable: boolean; advertencia: string | null;
  mercado: { disponible: boolean; motivo: string; n_con_cuotas?: number; log_loss_modelo?: number; log_loss_mercado?: number; diferencia?: { valor: number; ic95: [number, number] | null }; lectura?: string };
  acierto?: number; ic95_acierto?: [number, number] | null;
  log_loss?: ConIntervalo; rps?: ConIntervalo; brier?: ConIntervalo;
  tasa_base?: { log_loss: number; mejora: number; ic95_mejora: [number, number] | null; lectura: string };
  curva_riesgo_cobertura: PuntoCurva[]; rango_plausible: RangoPlausible; metodologia?: string;
}

export async function obtenerTransparencia() { return request<Transparencia>("/api/v1/track-record/transparencia"); }

export interface FilaLiga { liga: string; n: number; acierto: number; ic95_acierto: [number, number] | null; log_loss: number; ic95_log_loss: [number, number] | null; confiable: boolean }
export interface BloqueLigas { origen: string; disponible: boolean; motivo?: string; n?: number; minimo_confiable?: number; ligas?: FilaLiga[] }
export interface AciertoPorLiga { en_vivo: BloqueLigas; historico: BloqueLigas; lectura: string }
export interface Tramo { tramo: string; n: number; predicho: number; real: number; ic95_real: [number, number] | null }
export interface BloqueCalibracion { origen: string; disponible: boolean; motivo?: string; n?: number; tramos?: Tramo[] }
export interface Calibracion { en_vivo: BloqueCalibracion; historico: BloqueCalibracion; lectura: string }

export async function obtenerAciertoPorLiga() { return request<AciertoPorLiga>("/api/v1/track-record/por-liga"); }
export async function obtenerCalibracion() { return request<Calibracion>("/api/v1/track-record/calibracion"); }

/** PEND-7: los últimos pronósticos ya verificados en CSV (con sesión; hasta 1.000 partidos). */
export const descargarPronosticosCsv = () => descargarArchivo("/api/v1/track-record/pronosticos.csv", "laplace_pronosticos_verificados.csv");
