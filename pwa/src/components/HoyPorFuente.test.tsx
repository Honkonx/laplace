import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HoyPorFuente } from "./HoyPorFuente";

const api = vi.hoisted(() => ({ obtenerInformeDiario: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const FUENTE = (nombre: string, cubiertos: number, cerrados: number, aciertos: number, log_loss: number | null) => ({ nombre, cubiertos, cerrados, pendientes: cubiertos - cerrados, aciertos, acierto: cerrados ? aciertos / cerrados : null, log_loss, rps: null });
const INFORME = {
  fecha: "2026-11-25", partidos_con_pronostico: 5, partidos_cerrados: 4, partidos_pendientes: 1,
  fuentes: { laplace_modelo: FUENTE("Modelo propio Laplace", 5, 4, 3, 0.7297), ia_simple: FUENTE("Pronóstico simple API (IA, referencia)", 4, 4, 2, 1.0) },
  referencias: { partidos_cerrados: 4, siempre_local: 2, log_loss_tasa_base: 1.0397 },
  acuerdos: [{ a: "laplace_modelo", b: "ia_simple", en_comun: 4, coinciden: 1, difieren: 3, acierta_a: 2, acierta_b: 1, ninguno: 0 }],
  lectura: "Con 4 partido(s) cerrado(s) no se concluye cuál fuente es mejor.",
};

describe("HoyPorFuente", () => {
  beforeEach(() => api.obtenerInformeDiario.mockReset());

  it("muestra por fuente lo pronosticado, los aciertos del ganador y el log loss, con las referencias y las diferencias", async () => {
    api.obtenerInformeDiario.mockResolvedValue({ informe: INFORME, texto: "x" });
    render(<HoyPorFuente />);
    expect(await screen.findByText(/4 partidos cerrados de 5 pronosticados \(1 pendientes\)/)).toBeInTheDocument();
    expect(screen.getByText("Modelo propio Laplace")).toBeInTheDocument();
    expect(screen.getByText("3 de 4")).toBeInTheDocument();
    expect(screen.getByText("2 de 4")).toBeInTheDocument();
    expect(screen.getByText(/«siempre local» acertaría 2 de 4/)).toBeInTheDocument();
    expect(screen.getByText(/difieren en 3 de 4: acertó el primero 2, el segundo 1, ninguno 0/)).toBeInTheDocument();
    expect(screen.getByText(/no se concluye/)).toBeInTheDocument();
  });

  it("sin pronósticos hoy lo dice y no inventa una tabla", async () => {
    api.obtenerInformeDiario.mockResolvedValue({ informe: { ...INFORME, partidos_con_pronostico: 0, partidos_cerrados: 0, partidos_pendientes: 0, fuentes: {}, acuerdos: [], referencias: { partidos_cerrados: 0, siempre_local: 0, log_loss_tasa_base: null } }, texto: "x" });
    render(<HoyPorFuente />);
    expect(await screen.findByText(/Todavía no hay pronósticos guardados hoy/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
