import { request } from "./cliente";

// ---- Partidos ----

export interface Equipo {
  Nm: string;
  Img?: string;
}

export interface EventoPartido {
  Eid: string;
  Eps: string; // "NS" = no iniciado
  T1: Equipo[];
  T2: Equipo[];
  Esd?: string | number;
}

export interface Liga {
  Snm?: string;
  CompN?: string;
  Events: EventoPartido[];
}

export async function obtenerPartidos(fechaYyyymmdd: string) {
  return request<{ ok: boolean; fuente: string; total: number; Stages: Liga[] }>(
    `/api/v1/partidos?fecha=${fechaYyyymmdd}`,
  );
}

export interface WebLeague { id: string; name: string; logo: string | null; count: number; priority: boolean; }
export interface WebFixture { pronosticable?: boolean; id: string; date: string; kickoff: string | null; status: string; league: { id: string; name: string; logo: string | null }; home: { name: string; logo: string | null }; away: { name: string; logo: string | null }; }
export async function obtenerCatalogoPartidos(params: { date: string; scope: "priority" | "all"; league?: string; q?: string }) {
  const qs = new URLSearchParams({ date: params.date, scope: params.scope });
  if (params.league) qs.set("league", params.league); if (params.q) qs.set("q", params.q);
  return request<{ date: string; scope: string; total: number; fixtures: WebFixture[]; leagues: WebLeague[] }>(`/api/v1/web/fixtures?${qs}`);
}
