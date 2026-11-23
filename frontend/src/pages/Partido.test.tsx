import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Partido } from "./Partido";

const api = vi.hoisted(() => ({ obtenerLecturas: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const L = (codigo: string, nombre: string, tipo: string, extra = {}) => ({ codigo, nombre, tipo, orden: 0, motor_anterior: false, probabilidades: { local: 0.5, empate: 0.3, visitante: 0.2 }, pick: "local", pick_texto: "Local", goles_esperados: { local: 1.6, visitante: 1.0 }, guardada_en: "2026-11-17T20:00:00Z", acerto: null, log_loss: null, rps: null, ...extra });
const BASE = { partido: { id: "P1", fecha: "2026-11-20", inicio_utc: "2026-11-20T21:00:00", liga: "Primera División", local: "Colo-Colo", visitante: "Cobreloa", estado: "scheduled", goles: null }, resultado: null, nota: "Cada lectura se guardó antes del partido.", guardadas: 0, restringido: false, lecturas: [] as unknown[] };
const montar = () => render(<MemoryRouter initialEntries={["/partido/P1"]}><Routes><Route path="partido/:id" element={<Partido />} /></Routes></MemoryRouter>);

describe("Partido", () => {
  beforeEach(() => { api.obtenerLecturas.mockReset(); });

  it("agrupa las lecturas en modelo, bot e IA, con probabilidades solo donde las hay", async () => {
    api.obtenerLecturas.mockResolvedValue({ ...BASE, lecturas: [L("laplace_modelo", "Modelo propio de Laplace", "modelo"), L("python_baseline", "Bot: motor estadístico", "bot"), L("ia_simple", "IA: hipótesis", "ia", { probabilidades: null, pick: "empate" })] });
    montar();
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Colo-Colo vs Cobreloa");
    for (const g of ["Modelo", "Bot", "IA"]) expect(screen.getByRole("region", { name: g })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Referencias de terceros" })).toBeNull();
    expect(screen.getByRole("article", { name: "IA: hipótesis" })).toHaveTextContent("no da probabilidades");
    expect(screen.getByRole("article", { name: "Modelo propio de Laplace" })).toHaveTextContent("50 %");
  });

  it("con el resultado marca quién acertó y quién falló", async () => {
    api.obtenerLecturas.mockResolvedValue({ ...BASE, resultado: "local", partido: { ...BASE.partido, goles: { local: 2, visitante: 0 } }, lecturas: [L("laplace_modelo", "Modelo propio de Laplace", "modelo", { acerto: true }), L("ia_simple", "IA: hipótesis", "ia", { acerto: false, pick: "visitante", probabilidades: null })] });
    montar();
    expect(await screen.findByLabelText("Resultado")).toHaveTextContent("2 - 0");
    expect(screen.getByText("1 de 2 lecturas acertaron el resultado.")).toBeInTheDocument();
    expect(screen.getByText("Acertó")).toBeInTheDocument();
    expect(screen.getByText("Falló")).toBeInTheDocument();
  });

  it("sin lecturas lo dice sin inventar ninguna", async () => {
    api.obtenerLecturas.mockResolvedValue(BASE);
    montar();
    expect(await screen.findByText(/Todavía no hay lecturas guardadas/)).toBeInTheDocument();
    expect(screen.queryByRole("article")).toBeNull();
  });

  it("mientras carga no dice que no hay nada", () => {
    api.obtenerLecturas.mockImplementation(() => new Promise(() => undefined));
    montar();
    expect(screen.getByText("Cargando partido…")).toBeInTheDocument();
    expect(screen.queryByText(/Todavía no hay lecturas/)).toBeNull();
  });

  it("un error de red ofrece reintentar", async () => {
    api.obtenerLecturas.mockImplementation(() => Promise.reject(new Error("sin red")));
    montar();
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo cargar");
    expect(screen.getByRole("button", { name: "Reintentar" })).toBeInTheDocument();
  });

  it("lo guardado con el motor anterior se rotula, no marca acierto ni cuenta en el total", async () => {
    api.obtenerLecturas.mockResolvedValue({ ...BASE, resultado: "empate", partido: { ...BASE.partido, goles: { local: 1, visitante: 1 } }, lecturas: [L("python_baseline", "Bot: motor estadístico", "bot", { acerto: true, motor_anterior: true, goles_esperados: null }), L("laplace_modelo", "Modelo propio de Laplace", "modelo", { acerto: false })] });
    montar();
    expect(await screen.findByText("Motor anterior")).toBeInTheDocument();
    expect(screen.getByText("0 de 1 lecturas acertaron el resultado.")).toBeInTheDocument();
    expect(screen.queryByText("Acertó")).toBeNull();
  });

  it("antes del partido, si hay lecturas guardadas pero no son públicas, lo explica y no dice que no hay", async () => {
    api.obtenerLecturas.mockResolvedValue({ ...BASE, guardadas: 3, restringido: true });
    montar();
    expect(await screen.findByText("Hay 3 lecturas guardadas de este partido.")).toBeInTheDocument();
    expect(screen.getByText(/Se muestran cuando el partido termina/)).toBeInTheDocument();
    expect(screen.queryByText(/Todavía no hay lecturas guardadas/)).toBeNull();
  });
});
