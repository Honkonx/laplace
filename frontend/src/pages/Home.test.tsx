import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/lib/AuthContext";
import { Home } from "./Home";

const obtenerCatalogoPartidos = vi.hoisted(() => vi.fn());
const obtenerConteoPorDia = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), obtenerCatalogoPartidos, obtenerConteoPorDia }));

const liga = { id: "1", name: "Liga X", logo: null, country: "Chile" };
const fx = (id: string, pronosticable: boolean) => ({
  id, date: "2026-11-10", kickoff: "20:00", status: "NS", score: { home: null, away: null }, league: liga,
  home: { name: `Local ${id}`, logo: null }, away: { name: `Visita ${id}`, logo: null }, pronosticable,
});

function montar() {
  return render(<MemoryRouter><AuthProvider><Home /></AuthProvider></MemoryRouter>);
}

describe("Home", () => {
  beforeEach(() => {
    obtenerCatalogoPartidos.mockReset(); localStorage.clear();
    obtenerConteoPorDia.mockReset().mockResolvedValue({ dias: [] });
  });

  it("empieza en «Con pronóstico», cuenta por liga y deja ver todos", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("1", true), fx("2", false), fx("3", false)], leagues: [], total: 3 });
    montar();
    expect(screen.getByTestId("esqueleto-partidos")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Con pronóstico (1)" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/1 de 1 con pronóstico/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Entra" })).toHaveLength(1); // un solo aviso, no uno por tarjeta
    expect(screen.queryByLabelText("Local 2 contra Visita 2")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Todos (3)" }));
    await waitFor(() => expect(screen.getByLabelText("Local 2 contra Visita 2")).toBeInTheDocument());
    expect(screen.getByText(/1 de 3 con pronóstico/)).toBeInTheDocument();
    expect(localStorage.getItem("laplace_web_modo_pronostico")).toBe("todos");
  });

  it("si ninguno tiene pronóstico arranca en «Todos»", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("2", false)], leagues: [], total: 1 });
    montar();
    expect(await screen.findByRole("button", { name: "Todos (1)" })).toHaveAttribute("aria-pressed", "true");
  });

  it("con «Con pronóstico» guardado y sin ninguno, muestra el estado vacío con salida", async () => {
    localStorage.setItem("laplace_web_modo_pronostico", "con");
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("2", false)], leagues: [], total: 1 });
    montar();
    fireEvent.click(await screen.findByRole("button", { name: "Ver todos los partidos" }));
    expect(await screen.findByLabelText("Local 2 contra Visita 2")).toBeInTheDocument();
  });

  it("la tira ofrece 10 días; elegir uno pide los partidos de esa fecha", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("1", true)], leagues: [], total: 1 });
    montar();
    const tira = await screen.findByRole("group", { name: "Elegir día" });
    const botones = tira.querySelectorAll("button");
    expect(botones).toHaveLength(10);
    expect(botones[0]).toHaveAttribute("aria-pressed", "true");          // hoy
    const dia = new Date();
    dia.setDate(dia.getDate() + 3);
    const esperada = `${dia.getFullYear()}${String(dia.getMonth() + 1).padStart(2, "0")}${String(dia.getDate()).padStart(2, "0")}`;
    fireEvent.click(botones[3] as HTMLElement);
    await waitFor(() => expect(obtenerCatalogoPartidos).toHaveBeenLastCalledWith(expect.objectContaining({ date: esperada })));
    expect(botones[3]).toHaveAttribute("aria-pressed", "true");
  });

  it("muestra el conteo de partidos de cada día cuando el backend lo entrega", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [], leagues: [], total: 0 });
    const hoy = new Date();
    const iso = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}-${String(hoy.getDate()).padStart(2, "0")}`;
    obtenerConteoPorDia.mockResolvedValue({ dias: [{ fecha: iso, total: 9, relevantes: 7 }] });
    montar();
    expect(await screen.findByText("7")).toBeInTheDocument();
  });

  it("por omisión es una lista compacta; «Tarjetas» cambia la forma y se recuerda", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("1", true)], leagues: [], total: 1 });
    montar();
    expect(await screen.findByRole("button", { name: "Lista" })).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByLabelText("Local 1 contra Visita 1")).toBeInTheDocument();
    expect(document.querySelector(".fila-p")).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Tarjetas" }));
    expect(document.querySelector(".fila-p")).toBeNull();
    expect(localStorage.getItem("laplace_forma_partidos")).toBe("tarjetas");
  });

  it("la liga muestra su bandera, su país y la muestra del modelo con texto", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("1", true)], leagues: [{ id: "1", name: "Liga X", logo: null, country: "Chile", count: 1, priority: true, muestra: { n: 250, historico: 240, en_vivo: 10 } }], total: 1 });
    montar();
    const cab = await screen.findByRole("button", { name: /Liga X/ });
    expect(cab.querySelector('img[src="/banderas/cl.svg"]')).not.toBeNull();
    expect(cab).toHaveTextContent("Chile");
    expect(cab).toHaveTextContent("Muestra amplia");
    expect(cab).toHaveTextContent("n=250");
  });

  it("una liga se pliega y se despliega, y el cuerpo plegado no se puede enfocar", async () => {
    obtenerCatalogoPartidos.mockResolvedValue({ fixtures: [fx("1", true)], leagues: [], total: 1 });
    montar();
    const cab = await screen.findByRole("button", { name: /Liga X/ });
    expect(cab).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(cab);
    expect(cab).toHaveAttribute("aria-expanded", "false");
    expect(document.querySelector(".liga-acc-cuerpo")).toHaveAttribute("inert");
    fireEvent.click(cab);
    expect(document.querySelector(".liga-acc-cuerpo")).not.toHaveAttribute("inert");
  });
});
