import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CalibracionModelo } from "./CalibracionModelo";
import { obtenerCalibracion } from "@/lib/api/transparencia";

vi.mock("@/lib/api/transparencia", () => ({ obtenerCalibracion: vi.fn() }));
const llamar = vi.mocked(obtenerCalibracion);
const tramo = { tramo: "60-70 %", n: 5627, predicho: 0.6426, real: 0.6344, ic95_real: [0.6218, 0.6469] as [number, number] };

describe("CalibracionModelo", () => {
  beforeEach(() => { llamar.mockReset(); });

  it("muestra lo que el modelo dijo frente a lo que ocurrió, con n, intervalo y el origen rotulado", async () => {
    llamar.mockResolvedValue({
      en_vivo: { origen: "en vivo", disponible: false, motivo: "Hay 12 pronósticos con resultado; hacen falta al menos 30" },
      historico: { origen: "histórico, prueba desde 2023-07", disponible: true, n: 45707, tramos: [tramo] },
      lectura: "Calibrado = parecido.",
    });
    render(<CalibracionModelo />);
    expect(await screen.findByText("60-70 %")).toBeTruthy();
    expect(screen.getByText("64.3 %")).toBeTruthy();
    expect(screen.getByText("63.4 %")).toBeTruthy();
    expect(screen.getAllByText("62.2 % a 64.7 %").length).toBeGreaterThan(0);
    expect(screen.getByText(/hacen falta al menos 30/)).toBeTruthy();
  });
});
