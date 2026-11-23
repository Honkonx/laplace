import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Inicio } from "./Inicio";

const auth = vi.hoisted(() => ({ rol: null as string | null }));
vi.mock("@/lib/AuthContext", () => ({ useAuth: () => ({ rol: auth.rol }) }));
const api = vi.hoisted(() => ({ ligasSimulables: vi.fn(), obtenerAutomatico: vi.fn(), obtenerCatalogoPartidos: vi.fn(), obtenerTransparencia: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const FIX = (id: string, pron: boolean) => ({ id, date: "2026-11-17", kickoff: "2026-11-17T18:00:00", status: "NS", score: { home: null, away: null }, league: { id: "1", name: "Liga 1", logo: null }, home: { name: `L${id}`, logo: null }, away: { name: `V${id}`, logo: null }, pronosticable: pron });
const montar = () => render(<MemoryRouter><Inicio /></MemoryRouter>);

describe("Inicio", () => {
  beforeEach(() => {
    auth.rol = null;
    Object.values(api).forEach((f) => f.mockReset());
    api.obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [FIX("1", true), FIX("2", false), FIX("3", true)], leagues: [], total: 3 });
    api.ligasSimulables.mockResolvedValue({ requiere: "", mensaje: "", ligas: [{ slug: "premier", nombre: "Premier League", disponible: true, temporada: "2026/2027" }, { slug: "x", nombre: "X", disponible: false }] });
    api.obtenerTransparencia.mockResolvedValue({ modelo: "m", n: 9, confiable: false, advertencia: "Muestra pequeña (9 de 100).", mercado: { disponible: false, motivo: "" }, acierto: 0.4444, ic95_acierto: [0.1888, 0.7334], curva_riesgo_cobertura: [], rango_plausible: { disponible: false, nivel_nominal: 0.8, motivo: "" } });
  });

  it("cuenta los partidos de hoy y cuántos tienen pronóstico propio", async () => {
    montar();
    expect(await screen.findByRole("heading", { level: 1, name: /3 partidos hoy/ })).toBeInTheDocument();
    expect(screen.getByText("Con pronóstico propio").closest("a")).toHaveTextContent("2");
    expect(screen.getByText("Ligas con modelo").closest("a")).toHaveTextContent("1");
    expect(await screen.findAllByText(/con pronóstico/)).not.toHaveLength(0);
  });

  it("muestra el acierto real con su intervalo y la advertencia de muestra pequeña", async () => {
    montar();
    expect(await screen.findByText("44,4 %")).toBeInTheDocument();
    expect(screen.getByText(/Intervalo 95 %: 18,9 % a 73,3 % · 9 partidos/)).toBeInTheDocument();
    expect(screen.getByText("Muestra pequeña (9 de 100).")).toBeInTheDocument();
  });

  it("mientras calcula no dice que no hay datos", () => {
    api.obtenerTransparencia.mockImplementation(() => new Promise(() => undefined));
    montar();
    expect(screen.getByText("Calculando…")).toBeInTheDocument();
    expect(screen.queryByText(/Todavía no hay pronósticos/)).toBeNull();
  });

  it("si las métricas no se pueden leer lo avisa, distinto de «no hay datos»", async () => {
    api.obtenerTransparencia.mockImplementation(() => Promise.reject(new Error("sin red")));
    montar();
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudieron leer las métricas");
  });

  it("sin pronósticos con resultado, lo dice con claridad", async () => {
    api.obtenerTransparencia.mockResolvedValue({ modelo: "m", n: 0, confiable: false, advertencia: "x", mercado: { disponible: false, motivo: "" }, curva_riesgo_cobertura: [], rango_plausible: { disponible: false, nivel_nominal: 0.8, motivo: "" } });
    montar();
    expect(await screen.findByText(/Todavía no hay pronósticos con resultado real/)).toBeInTheDocument();
  });

  it("sin partidos hoy, lo dice y manda a Partidos", async () => {
    api.obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [], leagues: [], total: 0 });
    montar();
    expect(await screen.findByText(/Hoy no hay partidos en las ligas visibles/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("0 partidos hoy");
  });

  it("solo el administrador ve y pide el modo automático", async () => {
    montar();
    await screen.findByRole("heading", { level: 1, name: /partidos hoy/ });
    expect(api.obtenerAutomatico).not.toHaveBeenCalled();
    expect(screen.queryByText("Modo automático")).toBeNull();
  });

  it("administrador: el indicador muestra si está activo y lo guardado en 24 h", async () => {
    auth.rol = "admin";
    api.obtenerAutomatico.mockResolvedValue({ activo: true, guardado: { pronosticos_24h: 12, verificados_24h: 5, en_cola: 3 }, etapas: [], exentos: [], cambiado_en: null, cambiado_por: null, motivo: null });
    montar();
    const tarjeta = (await screen.findByText("Modo automático")).closest("a");
    expect(tarjeta).toHaveTextContent("Activo");
    expect(tarjeta).toHaveTextContent("12 pronósticos guardados en 24 h");
  });
});
