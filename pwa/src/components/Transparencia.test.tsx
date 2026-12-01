import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Transparencia } from "./Transparencia";
import { obtenerTransparencia } from "@/lib/api/transparencia";

vi.mock("@/lib/api/transparencia", () => ({ obtenerTransparencia: vi.fn() }));

const base = {
  modelo: "laplace_modelo", mercado: { disponible: false, motivo: "el pronóstico no guarda las cuotas del momento" },
  curva_riesgo_cobertura: [], rango_plausible: { disponible: false, nivel_nominal: 0.8, motivo: "faltan casos para calibrarlo (12 de 30)" },
};

describe("Transparencia", () => {
  beforeEach(() => { vi.mocked(obtenerTransparencia).mockReset(); });   // con llaves: devolver el mock lo haría correr como limpieza

  it("sin casos dice que no hay nada que medir", async () => {
    vi.mocked(obtenerTransparencia).mockResolvedValue({ ...base, n: 0, confiable: false, advertencia: "Todavía no hay pronósticos con resultado real: no hay nada que medir." });
    render(<Transparencia />);
    expect(await screen.findByText(/no hay nada que medir/)).toBeInTheDocument();
  });

  it("con pocos casos muestra el intervalo, la advertencia y que no compara con el mercado", async () => {
    vi.mocked(obtenerTransparencia).mockResolvedValue({
      ...base, n: 12, confiable: false, advertencia: "Muestra pequeña (12 de 100): los intervalos son anchos y los valores son solo referencia.",
      acierto: 0.6667, ic95_acierto: [0.3908, 0.8619], log_loss: { valor: 0.9, ic95: [0.6, 1.2] }, rps: { valor: 0.2, ic95: null },
      tasa_base: { log_loss: 1.05, mejora: 0.15, ic95_mejora: [0.01, 0.29], lectura: "x" },
      curva_riesgo_cobertura: [{ cobertura: 0.5, n: 6, confianza_minima: 0.6, acierto: 0.8333, ic95_acierto: [0.4, 0.97], rps: 0.18 }],
    });
    render(<Transparencia />);
    await waitFor(() => expect(screen.getByText(/Muestra pequeña \(12 de 100\)/)).toBeInTheDocument());
    expect(screen.getByText("66.7 %")).toBeInTheDocument();
    expect(screen.getByText(/39\.1 % a 86\.2 %/)).toBeInTheDocument();
    expect(screen.getByText(/sin intervalo \(pocos casos\)/)).toBeInTheDocument();
    expect(screen.getByText(/Mercado: no comparado/)).toBeInTheDocument();
    expect(screen.getByText(/mejora 0\.1500/)).toBeInTheDocument();
    expect(screen.getByText(/faltan casos para calibrarlo/)).toBeInTheDocument();
  });

  it("si la API falla muestra el error y no inventa cifras", async () => {
    vi.mocked(obtenerTransparencia).mockImplementation(() => Promise.reject(new Error("sin red")));
    render(<Transparencia />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("dibuja la curva de abstención como gráfico y deja los números en un desplegable", async () => {
    vi.mocked(obtenerTransparencia).mockResolvedValue({
      ...base, n: 12, confiable: false, advertencia: null, acierto: 0.6, ic95_acierto: [0.3, 0.85],
      curva_riesgo_cobertura: [
        { cobertura: 0.25, n: 3, confianza_minima: 0.7, acierto: 1, ic95_acierto: [0.44, 1], rps: 0.1 },
        { cobertura: 0.5, n: 6, confianza_minima: 0.6, acierto: 0.83, ic95_acierto: [0.4, 0.97], rps: 0.18 },
        { cobertura: 1, n: 12, confianza_minima: 0.4, acierto: 0.6, ic95_acierto: [0.3, 0.85], rps: 0.22 },
      ],
    });
    render(<Transparencia />);
    const grafico = await screen.findByRole("img", { name: /Acierto según la fracción de partidos/ });
    expect(grafico.querySelectorAll("circle")).toHaveLength(3);        // un punto por tramo de cobertura
    expect(grafico.querySelector("polygon")).not.toBeNull();            // y la banda del 95 %
    expect(screen.getByText("Ver los números")).toBeInTheDocument();
  });

  it("sin intervalos suficientes no dibuja la banda (no inventa un rango)", async () => {
    vi.mocked(obtenerTransparencia).mockResolvedValue({
      ...base, n: 2, confiable: false, advertencia: null,
      curva_riesgo_cobertura: [{ cobertura: 0.5, n: 1, confianza_minima: 0.6, acierto: 1, ic95_acierto: null, rps: 0.1 }, { cobertura: 1, n: 2, confianza_minima: 0.4, acierto: 0.5, ic95_acierto: null, rps: 0.2 }],
    });
    render(<Transparencia />);
    const grafico = await screen.findByRole("img", { name: /Acierto según la fracción/ });
    expect(grafico.querySelector("polygon")).toBeNull();
  });
});
