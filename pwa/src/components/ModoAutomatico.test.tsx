import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ModoAutomatico } from "./ModoAutomatico";

const api = vi.hoisted(() => ({ obtenerAutomatico: vi.fn(), fijarAutomatico: vi.fn() }));
vi.mock("@/lib/ops", async (original) => ({ ...(await original<typeof import("@/lib/ops")>()), ...api }));

const ACTIVO = {
  activo: true, cambiado_en: null, cambiado_por: null, motivo: null, exentos: ["ops_latido"],
  etapas: [
    { codigo: "descubrir", titulo: "Ver ligas y partidos", atrasada: false, trabajos: [{ nombre: "colector_resultados", estado: "ok", atrasado: false, edad_minutos: 30 }] },
    { codigo: "verificar", titulo: "Verificar y comparar con el resultado", atrasada: true, trabajos: [{ nombre: "verificar_partidos", estado: "ok", atrasado: true, edad_minutos: 900 }] },
  ],
  guardado: { pronosticos_24h: 12, verificados_24h: 5, en_cola: 3 },
};
const PAUSA = { ...ACTIVO, activo: false, cambiado_en: "2026-11-17T12:00:00", cambiado_por: "carla" };

describe("ModoAutomatico", () => {
  beforeEach(() => { api.obtenerAutomatico.mockReset(); api.fijarAutomatico.mockReset(); });

  it("activo: dice que trabaja solo, muestra las etapas y lo guardado", async () => {
    api.obtenerAutomatico.mockResolvedValue(ACTIVO);
    render(<ModoAutomatico />);
    expect(await screen.findByText(/Activo: ve ligas y partidos/)).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Modo automático" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByText(/Ver ligas y partidos/)).toBeInTheDocument();
    expect(screen.getByText(/atrasada/)).toBeInTheDocument();
    expect(screen.getByText(/12 pronósticos guardados · 5 verificados · 3 en cola/)).toBeInTheDocument();
  });

  it("pausar pide confirmación y solo entonces llama al backend", async () => {
    api.obtenerAutomatico.mockResolvedValue(ACTIVO);
    api.fijarAutomatico.mockResolvedValue(PAUSA);
    render(<ModoAutomatico />);
    fireEvent.click(await screen.findByRole("switch", { name: "Modo automático" }));
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(api.fijarAutomatico).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Sí, pausar"));
    await waitFor(() => expect(api.fijarAutomatico).toHaveBeenCalledWith(false));
    expect(await screen.findByText(/En pausa desde .* por carla/)).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Modo automático" })).toHaveAttribute("aria-checked", "false");
    expect(screen.getAllByText(/detenida/).length).toBe(2);
  });

  it("muestra cómo salió el último ciclo del agente y lo que vio", async () => {
    api.obtenerAutomatico.mockResolvedValue({ ...ACTIVO, ciclo: { en: "2026-11-17T15:00:00", estado: "parcial", problemas: ["no hay partidos conocidos para mañana"] } });
    render(<ModoAutomatico />);
    expect(await screen.findByLabelText("Último ciclo del agente")).toHaveTextContent(/Último ciclo del agente/);
    expect(screen.getByText("vio problemas")).toBeInTheDocument();
    expect(screen.getByText(/no hay partidos conocidos para mañana/)).toBeInTheDocument();
  });

  it("sin ciclos todavía no inventa nada", async () => {
    api.obtenerAutomatico.mockResolvedValue({ ...ACTIVO, ciclo: null });
    render(<ModoAutomatico />);
    await screen.findByText(/Activo: ve ligas y partidos/);
    expect(screen.queryByLabelText("Último ciclo del agente")).toBeNull();
  });

  it("cancelar no cambia nada", async () => {
    api.obtenerAutomatico.mockResolvedValue(ACTIVO);
    render(<ModoAutomatico />);
    fireEvent.click(await screen.findByRole("switch", { name: "Modo automático" }));
    fireEvent.click(screen.getByText("Cancelar"));
    expect(screen.queryByRole("alertdialog")).toBeNull();
    expect(api.fijarAutomatico).not.toHaveBeenCalled();
  });

  it("reanudar es inmediato, sin confirmación", async () => {
    api.obtenerAutomatico.mockResolvedValue(PAUSA);
    api.fijarAutomatico.mockResolvedValue(ACTIVO);
    render(<ModoAutomatico />);
    fireEvent.click(await screen.findByRole("switch", { name: "Modo automático" }));
    await waitFor(() => expect(api.fijarAutomatico).toHaveBeenCalledWith(true));
    expect(await screen.findByText(/Activo: ve ligas y partidos/)).toBeInTheDocument();
  });

  it("si el backend falla al cambiar, muestra el error y deja el estado anterior", async () => {
    api.obtenerAutomatico.mockResolvedValue(ACTIVO);
    api.fijarAutomatico.mockImplementation(() => Promise.reject(new Error("sin red")));
    render(<ModoAutomatico />);
    fireEvent.click(await screen.findByRole("switch", { name: "Modo automático" }));
    fireEvent.click(screen.getByText("Sí, pausar"));
    expect(await screen.findByRole("alert")).toHaveTextContent("sin red");
    expect(screen.getByRole("switch", { name: "Modo automático" })).toHaveAttribute("aria-checked", "true");
  });

  it("si no puede cargar, no inventa un estado", async () => {
    api.obtenerAutomatico.mockImplementation(() => Promise.reject(new Error("sin red")));
    render(<ModoAutomatico />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByRole("switch")).toBeNull();
  });
});
