import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { Sistema } from "@/pages/Sistema";

const api = vi.hoisted(() => ({ obtenerSenalesOps: vi.fn(), obtenerEventosOps: vi.fn(), obtenerCuotas: vi.fn(() => Promise.resolve({ topes: [], confirmacion_sin_limite: "", ejemplos: [] })), fijarCuota: vi.fn(), obtenerInformeDiario: vi.fn(() => Promise.resolve({ informe: { fecha: "2026-11-25", partidos_con_pronostico: 0, partidos_cerrados: 0, partidos_pendientes: 0, fuentes: {}, referencias: { partidos_cerrados: 0, siempre_local: 0, log_loss_tasa_base: null }, acuerdos: [], lectura: "" }, texto: "" })), obtenerAutomatico: vi.fn(() => Promise.resolve({ activo: true, cambiado_en: null, cambiado_por: null, motivo: null, exentos: [], etapas: [], guardado: { pronosticos_24h: 0, verificados_24h: 0, en_cola: 0 } })), fijarAutomatico: vi.fn() }));
vi.mock("@/lib/ops", () => api);

const SENALES = {
  generado_en: "2026-11-14T10:00:00Z",
  latido: { en: "2026-11-14T10:00:00Z", edad_s: 5 },
  esquema: { actual: "a", cabeza: "a", al_dia: true },
  scheduler: { corriendo: true, trabajos: [
    { nombre: "resultados", estado: "ok", atrasado: false, edad_minutos: 5, ultimo_exitoso_en: null },
    { nombre: "informe", estado: "ok", atrasado: true, edad_minutos: 900, ultimo_exitoso_en: null },
  ] },
  verificacion: { por_estado: { pendiente: 4, final: 20 }, atrasadas: 2, total: 24 },
  cuotas: { "the-odds-api": { restante: 0, limite: 500, pct_restante: 0, agotada: true, visto_en: null }, "api-football": { restante: 80, limite: 100, pct_restante: 0.8, agotada: false, visto_en: null } },
  fuentes: [{ fuente: "bsd", configurada: true, saludable: false, detalle: null, verificado_en: null, cuota_restante: null }],
  breakers: {}, ia: { fuera: {} },
  modelo: { deriva: { alarma: true, psi: 0.31 }, cadena: { ok: true, detalle: null }, revisado_en: null },
  recursos: { disco_libre_gb: 120.5, base_mb: 340 },
};
const EVENTO = { id: 1, clave: "k", nivel: "critico", estado: "abierto", titulo: "Cuota agotada", detalle: "The Odds API sin créditos", veces: 3, primera_vez: "2026-11-14T08:00:00Z", ultima_vez: null, resuelto_en: null, accion: null, pendiente: true, decision: null };
const EVENTOS = { abiertos: [EVENTO], resueltos: [{ ...EVENTO, id: 2, titulo: "Esquema corregido", estado: "resuelto", pendiente: false }] };

describe("Sistema (PWA)", () => {
  beforeEach(() => {
    api.obtenerSenalesOps.mockReset().mockResolvedValue(SENALES);
    api.obtenerEventosOps.mockReset().mockResolvedValue(EVENTOS);
  });

  it("el PSI en forma de diccionario (por variable, o vacío sin muestra) nunca se muestra como [object Object]", async () => {
    api.obtenerSenalesOps.mockResolvedValue({ ...SENALES, modelo: { ...SENALES.modelo, deriva: { alarma: false, psi: {} } } });
    const { unmount } = render(<Sistema />);
    expect(await screen.findByText(/sin alarma \(PSI sin lectura\)/)).toBeInTheDocument();
    expect(screen.queryByText(/object Object/)).not.toBeInTheDocument();
    unmount();
    api.obtenerSenalesOps.mockResolvedValue({ ...SENALES, modelo: { ...SENALES.modelo, deriva: { alarma: true, psi: { a: 0.12, b: 0.31 } } } });
    render(<Sistema />);
    expect(await screen.findByText(/alarma \(PSI máx. 0.31\)/)).toBeInTheDocument();
  });

  it("muestra semáforo, evento pendiente de Telegram, cuotas, trabajos atrasados y resueltos", async () => {
    render(<Sistema />);
    expect(await screen.findByText("1 evento abierto")).toBeInTheDocument();
    expect(screen.getByLabelText("Crítico")).toBeInTheDocument();
    expect(screen.getByText("Cuota agotada")).toBeInTheDocument();
    expect(screen.getByText(/Espera tu respuesta en Telegram/)).toBeInTheDocument();
    expect(screen.getByText("Agotada")).toBeInTheDocument();
    expect(screen.getByText("80 %")).toBeInTheDocument();
    expect(screen.getByText("No saludable")).toBeInTheDocument();
    expect(screen.getByText("informe")).toBeInTheDocument();
    expect(screen.queryByText("resultados")).not.toBeInTheDocument();
    expect(screen.getByText(/4 pendientes · 20 cerrados/)).toBeInTheDocument();
    expect(screen.getByText(/alarma \(PSI 0.31\)/)).toBeInTheDocument();
    expect(screen.getByText(/Disco libre: 120.5 GB · Base: 340 MB/)).toBeInTheDocument();
    expect(screen.getByText(/Esquema corregido/)).toBeInTheDocument();
  });

  it("sin eventos dice «Todo en orden» y semáforo verde", async () => {
    api.obtenerEventosOps.mockResolvedValue({ abiertos: [], resueltos: [] });
    api.obtenerSenalesOps.mockResolvedValue({ ...SENALES, scheduler: { corriendo: true, trabajos: [] } });
    render(<Sistema />);
    expect(await screen.findByText("Todo en orden")).toBeInTheDocument();
    expect(screen.getByLabelText("Todo bien")).toBeInTheDocument();
    expect(screen.getByText("Todos al día.")).toBeInTheDocument();
  });

  it("semáforo amarillo si solo hay avisos", async () => {
    api.obtenerEventosOps.mockResolvedValue({ abiertos: [{ ...EVENTO, nivel: "aviso", pendiente: false, accion: "Reintento hecho" }], resueltos: [] });
    render(<Sistema />);
    expect(await screen.findByLabelText("Avisos")).toBeInTheDocument();
    expect(screen.getByText(/Reintento hecho/)).toBeInTheDocument();
  });

  it("muestra «Solo administradores» ante 403", async () => {
    api.obtenerSenalesOps.mockRejectedValue(new ApiError(403, "prohibido"));
    render(<Sistema />);
    expect(await screen.findByText("Solo administradores")).toBeInTheDocument();
  });

  it("el botón Actualizar vuelve a pedir los datos", async () => {
    render(<Sistema />);
    await screen.findByText("Cuota agotada");
    fireEvent.click(screen.getByRole("button", { name: "Actualizar" }));
    await waitFor(() => expect(api.obtenerSenalesOps).toHaveBeenCalledTimes(2));
  });
});
