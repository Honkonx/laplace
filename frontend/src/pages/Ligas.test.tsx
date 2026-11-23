import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Ligas } from "./Ligas";

const api = vi.hoisted(() => ({ ligasSimulables: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const LIGAS = { requiere: "x", mensaje: "y", ligas: [
  { slug: "premier", nombre: "Premier League", disponible: true, temporada: "2026/2027", datos_hasta: "2026-11-08", partidos_pendientes: 280 },
  { slug: "laliga", nombre: "La Liga", disponible: true, temporada: "2026/2027", datos_hasta: "2026-11-08", partidos_pendientes: 261 },
  { slug: "scottish", nombre: "Premiership escocesa", disponible: false },
] };
const montar = () => render(<MemoryRouter><Ligas /></MemoryRouter>);

describe("Ligas", () => {
  beforeEach(() => api.ligasSimulables.mockReset());

  it("lista las ligas con su temporada y hasta cuándo llegan los datos", async () => {
    api.ligasSimulables.mockResolvedValue(LIGAS);
    montar();
    expect(await screen.findByRole("link", { name: /Premier League/ })).toHaveAttribute("href", "/liga/premier");
    expect(screen.getByText(/Datos hasta 2026-11-08 · 280 partidos por jugar/)).toBeInTheDocument();
    expect(screen.getByText("Sin datos suficientes todavía")).toBeInTheDocument();
    expect(screen.getByText("3 de 3 ligas")).toBeInTheDocument();
  });

  it("buscar sin tildes ni mayúsculas filtra", async () => {
    api.ligasSimulables.mockResolvedValue(LIGAS);
    montar();
    await screen.findByRole("link", { name: /Premier League/ });
    fireEvent.change(screen.getByPlaceholderText("Buscar liga"), { target: { value: "escocesa" } });
    expect(screen.queryByRole("link", { name: /Premier League/ })).toBeNull();
    expect(screen.getByRole("link", { name: /Premiership escocesa/ })).toBeInTheDocument();
  });

  it("una búsqueda sin resultado da un camino de vuelta", async () => {
    api.ligasSimulables.mockResolvedValue(LIGAS);
    montar();
    await screen.findByRole("link", { name: /Premier League/ });
    fireEvent.change(screen.getByPlaceholderText("Buscar liga"), { target: { value: "zzz" } });
    expect(screen.getByText("Ninguna liga coincide con tu búsqueda.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Quitar el filtro" }));
    expect(screen.getByRole("link", { name: /Premier League/ })).toBeInTheDocument();
  });

  it("si falla la carga, lo dice y deja reintentar", async () => {
    api.ligasSimulables.mockImplementationOnce(() => Promise.reject(new Error("sin red"))).mockResolvedValue(LIGAS);
    montar();
    expect(await screen.findByRole("alert")).toHaveTextContent(/No se pudo cargar/);
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(await screen.findByRole("link", { name: /Premier League/ })).toBeInTheDocument();
  });
});
