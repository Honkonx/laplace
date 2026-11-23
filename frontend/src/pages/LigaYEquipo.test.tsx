import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { Equipo } from "./Equipo";
import { Liga } from "./Liga";

const api = vi.hoisted(() => ({ obtenerTablaLiga: vi.fn(), obtenerMemoriaEquipo: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const TABLA = {
  ok: true, slug: "premier", nombre: "Premier League", codigo: "E0", temporada: "2026/2027", datos_hasta: "2026-11-08", partidos_jugados: 60, partidos_pendientes: 280,
  tabla: [{ posicion: 1, equipo: "Arsenal", pj: 12, pts: 30, gf: 28, gc: 9, dg: 19 }, { posicion: 2, equipo: "Brighton", pj: 12, pts: 20, gf: 18, gc: 20, dg: -2 }],
  equipos_poca_historia: ["Brighton"],
};
const enLiga = () => render(<MemoryRouter initialEntries={["/liga/premier"]}><Routes><Route path="/liga/:slug" element={<Liga />} /></Routes></MemoryRouter>);
const enEquipo = () => render(<MemoryRouter initialEntries={["/equipo/E0/Arsenal"]}><Routes><Route path="/equipo/:codigo/:equipo" element={<Equipo />} /></Routes></MemoryRouter>);

describe("Liga", () => {
  beforeEach(() => { api.obtenerTablaLiga.mockReset(); api.obtenerMemoriaEquipo.mockReset(); });

  it("muestra la tabla con la posición, la diferencia de goles y un enlace a cada equipo", async () => {
    api.obtenerTablaLiga.mockResolvedValue(TABLA);
    enLiga();
    expect(await screen.findByRole("heading", { level: 1, name: "Premier League" })).toBeInTheDocument();
    expect(screen.getByText(/Temporada 2026\/2027 · 60 partidos jugados, 280 por jugar/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Arsenal" })).toHaveAttribute("href", "/equipo/E0/Arsenal");
    expect(screen.getByText("+19")).toBeInTheDocument();
    expect(screen.getByText("-2")).toBeInTheDocument();
    expect(screen.getByText("poca historia")).toBeInTheDocument();
  });

  it("sin datos suficientes dice por qué y no inventa la tabla", async () => {
    api.obtenerTablaLiga.mockResolvedValue({ ok: false, slug: "laliga", nombre: "La Liga", razon: "La temporada 2026/2027 aún no tiene datos de los 20 equipos (12 vistos)." });
    enLiga();
    expect(await screen.findByText("No hay tabla todavía.")).toBeInTheDocument();
    expect(screen.getByText(/12 vistos/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("una liga inexistente da un aviso claro y un camino de vuelta", async () => {
    api.obtenerTablaLiga.mockImplementation(() => Promise.reject(new ApiError(404, "no")));
    enLiga();
    expect(await screen.findByRole("alert")).toHaveTextContent("Esa liga o esa temporada no existe.");
    expect(screen.getByRole("link", { name: "Ver todas las ligas" })).toHaveAttribute("href", "/ligas");
  });
});

describe("Liga: selector de temporada", () => {
  beforeEach(() => { api.obtenerTablaLiga.mockReset(); });
  const PASADA = { ...TABLA, temporada: "2024/2025", completa: true, partidos_pendientes: 0, partidos_jugados: 380, datos_hasta: "2025-05-25", temporadas: ["2026/2027", "2025/2026", "2024/2025"], equipos_poca_historia: [],
    tabla: [{ posicion: 1, equipo: "Liverpool", pj: 38, pts: 84, gf: 86, gc: 41, dg: 45 }] };

  it("con varias temporadas ofrece el selector y al elegir una pasada pide esa temporada", async () => {
    api.obtenerTablaLiga.mockImplementation((_slug: string, temporada?: string) => Promise.resolve(temporada ? PASADA : { ...TABLA, temporadas: ["2026/2027", "2025/2026", "2024/2025"] }));
    enLiga();
    const selector = await screen.findByRole("combobox", { name: "Temporada" });
    expect(selector).toHaveValue("2026/2027");
    await userEvent.selectOptions(selector, "2024/2025");
    expect(api.obtenerTablaLiga).toHaveBeenLastCalledWith("premier", "2024/2025");
    expect(await screen.findByText(/Temporada 2024\/2025 · 380 partidos jugados, temporada terminada/)).toBeInTheDocument();
    expect(screen.getByText("84")).toBeInTheDocument();
  });

  it("de una temporada pasada no enlaza a la memoria del equipo (es del estado de hoy)", async () => {
    api.obtenerTablaLiga.mockResolvedValue(PASADA);
    enLiga();
    expect(await screen.findByText("Liverpool")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Liverpool" })).toBeNull();
  });

  it("con una sola temporada no muestra selector: no hay nada que elegir", async () => {
    api.obtenerTablaLiga.mockResolvedValue({ ...TABLA, temporadas: ["2026/2027"] });
    enLiga();
    await screen.findByRole("heading", { level: 1, name: "Premier League" });
    expect(screen.queryByRole("combobox", { name: "Temporada" })).toBeNull();
  });
});

describe("Equipo", () => {
  beforeEach(() => { api.obtenerMemoriaEquipo.mockReset(); });

  it("muestra lo que sabe el modelo: rating, goles y forma", async () => {
    api.obtenerMemoriaEquipo.mockResolvedValue({ liga: "E0", equipo: "Arsenal", rating_elo: 1712.4, goles_a_favor: 2.31, goles_en_contra: 0.75, forma_puntos_por_partido: 2.4, partidos: 410, fiabilidad: "normal",
      media_liga: { goles_local: 1.52, goles_visitante: 1.21 }, fuente: "estado_vivo", actualizado_en: "2026-11-17T13:40:00" });
    enEquipo();
    expect(await screen.findByRole("heading", { level: 1, name: "Arsenal" })).toBeInTheDocument();
    expect(screen.getByText("1712.4")).toBeInTheDocument();
    expect(screen.getByText("2.31")).toBeInTheDocument();
    expect(screen.queryByText(/solo referencia/)).toBeNull();
    expect(screen.getByText(/Fuente: estado_vivo · actualizado 2026-11-17 13:40/)).toBeInTheDocument();
  });

  it("con pocos partidos advierte que las cifras son solo referencia", async () => {
    api.obtenerMemoriaEquipo.mockResolvedValue({ liga: "E0", equipo: "Arsenal", rating_elo: 1500, goles_a_favor: 1, goles_en_contra: 1, forma_puntos_por_partido: 1, partidos: 4, fiabilidad: "baja",
      media_liga: { goles_local: 1.5, goles_visitante: 1.2 }, fuente: "artefacto", actualizado_en: null });
    enEquipo();
    expect(await screen.findByText(/solo referencia/)).toBeInTheDocument();
  });

  it("un equipo que el modelo no conoce lo dice", async () => {
    api.obtenerMemoriaEquipo.mockImplementation(() => Promise.reject(new ApiError(404, "no")));
    enEquipo();
    expect(await screen.findByRole("alert")).toHaveTextContent("El modelo no conoce a ese equipo todavía.");
  });
});
