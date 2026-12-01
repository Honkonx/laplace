// Datos agregados para la tira de días y el calendario de aciertos. Son públicos y de solo lectura; ninguno consulta fuentes externas ni devuelve partidos sueltos.
import { request } from "./cliente";

export interface DiaConteo { fecha: string; total: number; relevantes: number }
/** Partidos por día desde `desde` (AAAAMMDD), solo de lo que ya está en la caché. */
export const obtenerConteoPorDia = (desde: string, dias = 10) => request<{ dias: DiaConteo[] }>(`/api/v1/web/fixtures/conteo?desde=${desde}&dias=${dias}`);

export interface AciertoDia { fecha: string; n: number; aciertos: number }
export interface AciertosPorDia { origen: string; disponible: boolean; motivo?: string; ventana_dias: number; desde: string; hasta: string; dias: AciertoDia[]; lectura?: string }
/** Aciertos de la opción más probable por día del partido, en vivo, de los últimos `dias`. */
export const obtenerAciertosPorDia = (dias = 30) => request<AciertosPorDia>(`/api/v1/track-record/por-dia?dias=${dias}`);
