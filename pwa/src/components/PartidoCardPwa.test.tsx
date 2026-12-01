import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PartidoCardPwa as PartidoCard } from "./PartidoCardPwa";

const api = vi.hoisted(() => ({ pedirPrediccion: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const EVENTO = { Eid: "1", Eps: "NS", T1: [{ Nm: "Kashima Antlers" }], T2: [{ Nm: "Shimizu S-Pulse" }], Esd: "20261120070000" };
const GOLES = {
  local: { esperados: 2.1, p0: 0.12, p1: 0.26, p2: 0.27, p3_o_mas: 0.35, marca: 0.88 },
  visitante: { esperados: 0.9, p0: 0.41, p1: 0.37, p2: 0.16, p3_o_mas: 0.06, marca: 0.59 },
  acierto_historico_marcador: 0.124,
};

// Caso real del 2026-11-19 (PEND-2): el modelo propio daba 2,1 a 0,9 goles y marcador 2-0, pero el módulo Poisson, con λ de 0,3 por falta de datos,
// decía 0-0 y la tarjeta mostraba «Marcador probable: 0-0» junto a un 63 % de victoria local.
function resultado(modeloLaplace: unknown) {
  return {
    partido_id: "1", local: "Kashima Antlers", visitante: "Shimizu S-Pulse", liga: "J1 League",
    modulos: { historico: { ok: true, prob_local: 0.63, prob_empate: 0.22, prob_visitante: 0.14 }, poisson: { ok: true, prob_local: 0.3, prob_empate: 0.4, prob_visitante: 0.3, marcador_probable: "0-0" } },
    modulos_skip: {},
    consenso: { pick_final: "Local", confianza_final: "ALTA", score_consenso: 89, total_modulos: 2, prob_ponderada: { local: 0.63, empate: 0.22, visitante: 0.14 } },
    modelo_laplace: modeloLaplace,
  };
}

describe("PartidoCard del Calendario", () => {
  beforeEach(() => api.pedirPrediccion.mockReset());

  it("muestra los goles por equipo y el marcador del modelo propio, no el del módulo Poisson", async () => {
    api.pedirPrediccion.mockResolvedValue(resultado({ degradado: false, p1x2: { local: 0.72, empate: 0.18, visitante: 0.1 }, goles_esperados: { local: 2.1, visitante: 0.9 }, marcador_mas_probable: "2-0", goles_por_equipo: GOLES }));
    const { container } = render(<PartidoCard evento={EVENTO} liga="J1 League" fecha="2026-11-20" />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByText("Goles por equipo")).toBeInTheDocument());
    expect(container.textContent).toContain("2-0");
    expect(container.textContent).not.toContain("Marcador probable: 0-0");
    expect(container.textContent).toContain("Estimación propia; donde hay cuotas, la cuota es mejor guía.");
  });

  it("sin modelo propio no inventa un marcador con el Poisson", async () => {
    api.pedirPrediccion.mockResolvedValue(resultado(null));
    const { container } = render(<PartidoCard evento={EVENTO} liga="J1 League" fecha="2026-11-20" />);
    fireEvent.click(screen.getByRole("button"));
    await waitFor(() => expect(screen.getByText(/Pick:/)).toBeInTheDocument());
    expect(screen.queryByText("Goles por equipo")).toBeNull();
    expect(container.textContent).not.toContain("Marcador probable");
  });
});
