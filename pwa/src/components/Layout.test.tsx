import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Layout } from "./Layout";

const auth = vi.hoisted(() => ({ valor: { username: null as string | null, plan: null as string | null, rol: null as string | null, cerrarSesion: vi.fn() } }));
vi.mock("@/lib/AuthContext", () => ({ useAuth: () => auth.valor }));
const api = vi.hoisted(() => ({ obtenerAutomatico: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));

function montar(ruta = "/") {
  return render(
    <MemoryRouter initialEntries={[ruta]}>
      <Routes><Route element={<Layout />}><Route path="*" element={<p>contenido</p>} /></Route></Routes>
    </MemoryRouter>,
  );
}

describe("Layout (barra lateral, encabezado y barra inferior)", () => {
  beforeEach(() => {
    auth.valor = { username: null, plan: null, rol: null, cerrarSesion: vi.fn() };
    api.obtenerAutomatico.mockReset().mockResolvedValue({ activo: true });
  });

  it("invitado: la barra lateral lista las secciones, sin el grupo de administración", () => {
    montar();
    const lateral = within(screen.getByRole("complementary", { name: "Navegación" }));
    ["Inicio", "Partidos", "Ligas", "Laplace", "Temporadas", "Estadísticas", "Seguidos", "Historial", "Ajustes"].forEach((t) => expect(lateral.getByRole("link", { name: t })).toBeInTheDocument());
    expect(lateral.queryByText("Administración")).toBeNull();
    expect(lateral.getByRole("link", { name: "Entrar" })).toBeInTheDocument();
    expect(screen.getByText("contenido")).toBeInTheDocument();
  });

  it("marca la sección actual y pone su título en el encabezado", () => {
    montar("/ligas");
    const lateral = within(screen.getByRole("complementary", { name: "Navegación" }));
    expect(lateral.getByRole("link", { name: "Ligas" })).toHaveAttribute("aria-current", "page");
    expect(lateral.getByRole("link", { name: "Inicio" })).not.toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Ligas", { selector: "header p" })).toBeInTheDocument();
  });

  it("la barra inferior del móvil tiene cinco secciones y «Más»", () => {
    montar();
    const inferior = within(screen.getAllByRole("navigation", { name: "Secciones" }).at(-1) as HTMLElement);
    expect(inferior.getAllByRole("link").map((a) => a.textContent)).toEqual(["Inicio", "Partidos", "Ligas", "Laplace", "Más"]);
  });

  it("administrador: aparece el grupo de administración y el chip del modo automático", async () => {
    auth.valor = { username: "carla", plan: "max", rol: "admin", cerrarSesion: vi.fn() };
    montar();
    const lateral = within(screen.getByRole("complementary", { name: "Navegación" }));
    expect(lateral.getByRole("link", { name: "Automático" })).toBeInTheDocument();
    expect(lateral.getByRole("link", { name: "Administración" })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Modo automático: activo" })).toBeInTheDocument();
    expect(lateral.getByText("MAX")).toBeInTheDocument();
  });

  it("si el modo automático está en pausa, el chip lo dice", async () => {
    auth.valor = { username: "carla", plan: "max", rol: "admin", cerrarSesion: vi.fn() };
    api.obtenerAutomatico.mockResolvedValue({ activo: false });
    montar();
    expect(await screen.findByRole("link", { name: "Modo automático: en pausa" })).toBeInTheDocument();
  });

  it("una persona sin permisos nunca pide el estado del modo automático", () => {
    auth.valor = { username: "ana", plan: "free", rol: "user", cerrarSesion: vi.fn() };
    montar();
    expect(api.obtenerAutomatico).not.toHaveBeenCalled();
  });
});
