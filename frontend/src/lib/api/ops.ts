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
