// Cliente de solo lectura del coordinador operativo (GET /api/v1/ops/*, JWT de administrador).
import { request } from "./cliente";

export interface TrabajoOps { nombre: string; estado: string; atrasado: boolean; edad_minutos: number | null; ultimo_exitoso_en: string | null }
export interface CuotaOps { restante: number | null; limite: number | null; pct_restante: number | null; agotada: boolean; visto_en: string | null }
export interface FuenteOps { fuente: string; configurada: boolean; saludable: boolean | null; detalle: string | null; verificado_en: string | null; cuota_restante: number | null }

export interface SenalesOps {
  generado_en: string;
  latido: { en: string | null; edad_s: number | null };
  esquema: { actual: string | null; cabeza: string | null; al_dia: boolean };
  scheduler: { corriendo: boolean; trabajos: TrabajoOps[] };
  verificacion: { por_estado: Record<string, number>; atrasadas: number; total: number };
  cuotas: Record<string, CuotaOps>;
  fuentes: FuenteOps[];
  breakers: Record<string, string>;
  ia: { fuera: Record<string, number> };
  modelo: {
    deriva: { alarma: boolean; psi: number | Record<string, number> | null } | null;
    cadena: { ok: boolean; detalle: string | null } | null;
    revisado_en: string | null;
  };
  recursos: { disco_libre_gb: number | null; base_mb: number | null };
}

export interface EventoOps {
  id: number;
  clave: string;
  nivel: "critico" | "aviso" | "info";
  estado: string;
  titulo: string;
  detalle: string | null;
  veces: number;
  primera_vez: string | null;
  ultima_vez: string | null;
  resuelto_en: string | null;
  accion: string | null;
  pendiente: boolean;
  decision: string | null;
}

export interface EventosOps { abiertos: EventoOps[]; resueltos: EventoOps[] }

export const obtenerSenalesOps = () => request<SenalesOps>("/api/v1/ops/senales");
export const obtenerEventosOps = () => request<EventosOps>("/api/v1/ops/eventos");

export interface EtapaAutomatica { codigo: string; titulo: string; atrasada: boolean; trabajos: Array<{ nombre: string; estado: string; atrasado: boolean; edad_minutos: number | null }> }
export interface CicloAgente { en: string; estado: "ok" | "parcial" | "fallo"; problemas: string[]; etapas?: Record<string, Record<string, unknown>> }
export interface Automatico {
  activo: boolean; cambiado_en: string | null; cambiado_por: string | null; motivo: string | null;
  etapas: EtapaAutomatica[]; guardado: { pronosticos_24h: number; verificados_24h: number; en_cola: number }; exentos: string[]; ciclo?: CicloAgente | null;
}
export const obtenerAutomatico = () => request<Automatico>("/api/v1/ops/automatico");
export const fijarAutomatico = (activo: boolean, motivo?: string) => request<Automatico>("/api/v1/ops/automatico", { method: "POST", body: JSON.stringify({ activo, motivo: motivo ?? null }) });

/** El backend entrega el PSI como un número o como un diccionario por variable (vacío si no hay muestra): se muestra el mayor, nunca «[object Object]». */
export function textoPsi(psi: unknown): string {
  if (typeof psi === "number") return psi.toFixed(2);
  if (psi && typeof psi === "object") {
    const valores = Object.values(psi as Record<string, unknown>).filter((x): x is number => typeof x === "number");
    return valores.length ? `máx. ${Math.max(...valores).toFixed(2)}` : "sin lectura";
  }
  return "—";
}

export interface TopeCuota {
  clave: string; fuente: string; nombre: string; unidad: string; periodo: string; defecto: number; vigente: number | null; modo: "defecto" | "limite" | "sin_limite";
  cambiado_por: string | null; cambiado_en: string | null; hoy: { gastado: number; restante_fuente: string | number | null } | null;
}
export interface Cuotas { topes: TopeCuota[]; confirmacion_sin_limite: string; ejemplos: number[] }
export const obtenerCuotas = () => request<Cuotas>("/api/v1/ops/cuotas");
export const fijarCuota = (clave: string, modo: "limite" | "sin_limite" | "defecto", valor?: number, confirmarSinLimite = false) =>
  request<Cuotas>("/api/v1/ops/cuotas", { method: "POST", body: JSON.stringify({ clave, modo, valor: valor ?? null, confirmar_sin_limite: confirmarSinLimite }) });

export interface FuenteInforme { nombre: string; cubiertos: number; cobertura?: number | null; cerrados: number; pendientes: number; aciertos: number; acierto: number | null; log_loss: number | null; rps: number | null }
export interface AcuerdoInforme { a: string; b: string; en_comun: number; coinciden: number; difieren: number; acierta_a: number; acierta_b: number; ninguno: number }
export interface InformeDiario {
  fecha: string; partidos_del_dia?: number; partidos_con_pronostico: number; partidos_cerrados: number; partidos_pendientes: number; fuentes: Record<string, FuenteInforme>;
  referencias: { partidos_cerrados: number; siempre_local: number; log_loss_tasa_base: number | null }; acuerdos: AcuerdoInforme[]; lectura: string;
}
export const obtenerInformeDiario = (fecha?: string) => request<{ informe: InformeDiario; texto: string }>(`/api/v1/ops/informe-diario${fecha ? `?fecha=${encodeURIComponent(fecha)}` : ""}`);
