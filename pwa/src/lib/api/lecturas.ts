import { request } from "./cliente";

// Lecturas guardadas de un partido (GET /api/v1/web/partidos/{id}/lecturas). Público y de solo lectura.

export type Lado = "local" | "empate" | "visitante";
export interface Lectura {
  codigo: string; nombre: string; tipo: "modelo" | "bot" | "ia" | "referencia"; orden: number; motor_anterior: boolean;
  probabilidades: Record<Lado, number> | null; pick: Lado | null; pick_texto: string | null;
  goles_esperados: { local: number; visitante: number } | null; guardada_en: string | null;
  acerto: boolean | null; log_loss: number | null; rps: number | null;
}
export interface LecturasDePartido {
  partido: { id: string; fecha: string | null; inicio_utc: string | null; liga: string | null; local: string; visitante: string; estado: string | null; goles: { local: number; visitante: number } | null };
  resultado: Lado | null; lecturas: Lectura[]; nota: string; guardadas: number; restringido: boolean;
}

export const obtenerLecturas = (id: string) => request<LecturasDePartido>(`/api/v1/web/partidos/${encodeURIComponent(id)}/lecturas`);
