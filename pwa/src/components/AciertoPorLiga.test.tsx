import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AciertoPorLiga } from "./AciertoPorLiga";
import { obtenerAciertoPorLiga } from "@/lib/api/transparencia";

vi.mock("@/lib/api/transparencia", () => ({ obtenerAciertoPorLiga: vi.fn() }));
const llamar = vi.mocked(obtenerAciertoPorLiga);
const fila = { liga: "Chile", n: 8, acierto: 0.75, ic95_acierto: [0.4, 0.93] as [number, number], log_loss: 0.9, ic95_log_loss: null, confiable: false };

describe("AciertoPorLiga", () => {
  beforeEach(() => { llamar.mockReset(); });

  it("muestra cada origen rotulado, con n e intervalo, y marca los pocos casos", async () => {
    llamar.mockResolvedValue({
      en_vivo: { origen: "en vivo", disponible: true, n: 8, minimo_confiable: 30, ligas: [fila] },
      historico: { origen: "histórico, prueba desde 2023-07", disponible: true, n: 45707, minimo_confiable: 30, ligas: [{ ...fila, liga: "E0", n: 4000, confiable: true }] },
      lectura: "El acierto es la frecuencia.",
    });
    render(<AciertoPorLiga />);
    expect(await screen.findByText("Chile")).toBeTruthy();
    expect(screen.getByText("en vivo")).toBeTruthy();
    expect(screen.getByText("histórico, prueba desde 2023-07")).toBeTruthy();
    expect(screen.getAllByText(/75\.0 %/).length).toBeGreaterThan(0);
    expect(screen.getByText("(pocos)")).toBeTruthy();
    expect(screen.getAllByText("40.0 % a 93.0 %").length).toBeGreaterThan(0);
  });

  it("sin datos lo dice con el motivo y no inventa una cifra", async () => {
    llamar.mockResolvedValue({
      en_vivo: { origen: "en vivo", disponible: false, motivo: "Todavía no hay pronósticos con resultado" },
      historico: { origen: "histórico, prueba desde 2023-07", disponible: false, motivo: "La medición histórica no está en esta instalación" },
      lectura: "x",
    });
    render(<AciertoPorLiga />);
    expect(await screen.findByText(/Todavía no hay pronósticos con resultado/)).toBeTruthy();
    expect(screen.getByText(/no está en esta instalación/)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("si falla la carga muestra el error", async () => {
    llamar.mockImplementation(() => Promise.reject(new Error("sin red")));
    render(<AciertoPorLiga />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
