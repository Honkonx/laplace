import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Orquestacion } from "./Orquestacion";

const api = vi.hoisted(() => ({ obtenerAutomatico: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));
const montar = () => render(<MemoryRouter><Orquestacion /></MemoryRouter>);
const auto = (ciclo: unknown) => ({ activo: true, ciclo, etapas: [], guardado: { pronosticos_24h: 0, verificados_24h: 0, en_cola: 0 }, exentos: [], cambiado_en: null, cambiado_por: null, motivo: null });

describe("Orquestacion", () => {
  beforeEach(() => { api.obtenerAutomatico.mockReset(); });

  it("muestra cada etapa con quién trabajó y lo que produjo", async () => {
    api.obtenerAutomatico.mockResolvedValue(auto({ en: "2026-11-17T15:00:00Z", estado: "ok", problemas: [], etapas: {
      descubrir: { partidos: 11, ligas: 6 }, pronosticar: { registrados: 3 }, analizar_ia: { generadas: 2, errores: 0 }, verificar: { final: 4, atrasadas: 0 }, seguir: { omitida: true, motivo: "se reconstruyó hace poco" } } }));
    montar();
    expect(await screen.findByText("11 partidos conocidos en 6 ligas")).toBeInTheDocument();
    expect(screen.getByText("3 pronósticos nuevos guardados")).toBeInTheDocument();
    expect(screen.getByText("2 hipótesis guardadas")).toBeInTheDocument();
    expect(screen.getByText("4 resultados verificados")).toBeInTheDocument();
    expect(screen.getByText("omitida: se reconstruyó hace poco")).toBeInTheDocument();
    for (const quien of ["Bot", "Bot y modelo", "IA por API", "Bot y fuentes", "Modelo"]) expect(screen.getByText(quien)).toBeInTheDocument();
    expect(screen.getByText("Todo bien")).toBeInTheDocument();
  });

  it("una etapa que falló lo dice y los avisos del ciclo se listan", async () => {
    api.obtenerAutomatico.mockResolvedValue(auto({ en: "2026-11-17T15:00:00Z", estado: "fallo", problemas: ["verificar: falló (RuntimeError: sin red)"], etapas: { verificar: { error: "RuntimeError: sin red" } } }));
    montar();
    expect(await screen.findByText("Falló: RuntimeError: sin red")).toBeInTheDocument();
    expect(screen.getByText("Con fallos")).toBeInTheDocument();
    expect(screen.getByRole("list", { name: "Avisos del ciclo" })).toHaveTextContent("sin red");
    expect(screen.getAllByText("Sin datos en este ciclo").length).toBe(4);    // las otras etapas no traen datos: no se inventan
  });

  it("si nunca corrió un ciclo lo dice", async () => {
    api.obtenerAutomatico.mockResolvedValue(auto(null));
    montar();
    expect(await screen.findByText(/todavía no completó ningún ciclo/)).toBeInTheDocument();
  });

  it("mientras carga no dice que no hay ciclo y si falla la lectura lo avisa", async () => {
    api.obtenerAutomatico.mockImplementation(() => new Promise(() => undefined));
    const { unmount } = montar();
    expect(screen.getByText("Cargando el último ciclo…")).toBeInTheDocument();
    expect(screen.queryByText(/todavía no completó/)).toBeNull();
    unmount();
    api.obtenerAutomatico.mockImplementation(() => Promise.reject(new Error("sin red")));
    montar();
    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo leer el ciclo del agente");
  });
});
