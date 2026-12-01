import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ApiError } from "@/lib/api/cliente";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CuotasTopes } from "./CuotasTopes";

const api = vi.hoisted(() => ({ obtenerCuotas: vi.fn(), fijarCuota: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

const TOPE = { clave: "bot_partidos_dia", fuente: "bot", nombre: "Partidos que el bot analiza al día", unidad: "partidos", periodo: "dia", defecto: 40, vigente: 40, modo: "defecto", cambiado_por: null, cambiado_en: null, hoy: { gastado: 7, restante_fuente: null } };
const ODDS = { clave: "odds_refresco_dia", fuente: "the-odds-api", nombre: "Cuotas de la liga (refresco)", unidad: "peticiones", periodo: "dia", defecto: 4, vigente: 4, modo: "defecto", cambiado_por: null, cambiado_en: null, hoy: { gastado: 3, restante_fuente: "10" } };
const DATOS = { topes: [TOPE, ODDS], confirmacion_sin_limite: "¿Tu plan con esta fuente es mensual y no cobra por consumo?", ejemplos: [20, 30, 50] };

describe("CuotasTopes", () => {
  beforeEach(() => { api.obtenerCuotas.mockReset(); api.fijarCuota.mockReset(); api.obtenerCuotas.mockResolvedValue(DATOS); });

  it("muestra cada tope con su valor, si es el de por defecto y lo gastado hoy", async () => {
    render(<CuotasTopes />);
    expect(await screen.findByText(/Partidos que el bot analiza al día/)).toBeInTheDocument();
    expect(screen.getByText(/40 partidos al día \(por defecto\) · Hoy 7 de 40/)).toBeInTheDocument();
    expect(screen.getByText(/a la fuente le quedan 10/)).toBeInTheDocument();
  });

  it("un ejemplo (30) guarda ese número como límite", async () => {
    api.fijarCuota.mockResolvedValue({ ...DATOS, topes: [{ ...TOPE, vigente: 30, modo: "limite" }, ODDS] });
    render(<CuotasTopes />);
    fireEvent.click(await screen.findByRole("button", { name: "Cambiar tope: Partidos que el bot analiza al día" }));
    fireEvent.click(screen.getByRole("button", { name: "30" }));
    await waitFor(() => expect(api.fijarCuota).toHaveBeenCalledWith("bot_partidos_dia", "limite", 30, false));
    expect(await screen.findByText(/30 partidos al día · Hoy 7 de 30/)).toBeInTheDocument();
  });

  it("otro valor escrito a mano se guarda y avisa si supera lo que le queda a la fuente", async () => {
    api.fijarCuota.mockResolvedValue(DATOS);
    render(<CuotasTopes />);
    fireEvent.click(await screen.findByRole("button", { name: "Cambiar tope: Cuotas de la liga (refresco)" }));
    fireEvent.change(screen.getByLabelText("Otro valor"), { target: { value: "50" } });
    expect(screen.getByRole("status")).toHaveTextContent(/más de lo que le queda a la fuente \(10\)/);
    fireEvent.click(screen.getByRole("button", { name: "Guardar" }));
    await waitFor(() => expect(api.fijarCuota).toHaveBeenCalledWith("odds_refresco_dia", "limite", 50, false));
  });

  it("sin límite pide confirmación y solo entonces llama al backend, con la confirmación", async () => {
    api.fijarCuota.mockResolvedValue({ ...DATOS, topes: [{ ...TOPE, vigente: null, modo: "sin_limite" }, ODDS] });
    render(<CuotasTopes />);
    fireEvent.click(await screen.findByRole("button", { name: "Cambiar tope: Partidos que el bot analiza al día" }));
    fireEvent.click(screen.getByRole("button", { name: "Sin límite" }));
    expect(screen.getByRole("alertdialog")).toHaveTextContent(/mensual y no cobra por consumo/);
    expect(api.fijarCuota).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Sí, sin límite"));
    await waitFor(() => expect(api.fijarCuota).toHaveBeenCalledWith("bot_partidos_dia", "sin_limite", undefined, true));
    expect(await screen.findByText(/Sin límite · Hoy 7 de sin límite/)).toBeInTheDocument();
  });

  it("volver al valor por defecto está bloqueado si ya lo es, y un error se muestra sin romper la lista", async () => {
    api.fijarCuota.mockImplementation(() => Promise.reject(new ApiError(500, "El servidor falló")));
    render(<CuotasTopes />);
    fireEvent.click(await screen.findByRole("button", { name: "Cambiar tope: Partidos que el bot analiza al día" }));
    expect(screen.getByRole("button", { name: /Volver al valor por defecto/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "20" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText(/Partidos que el bot analiza al día/)).toBeInTheDocument();
  });
});
