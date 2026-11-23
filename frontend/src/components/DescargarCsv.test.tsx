import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/cliente";
import { DescargarCsv } from "./DescargarCsv";

const api = vi.hoisted(() => ({ descargarPronosticosCsv: vi.fn() }));
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), ...api }));
const sesion = { username: "ana" as string | null };
vi.mock("@/lib/AuthContext", () => ({ useAuth: () => sesion }));

describe("DescargarCsv", () => {
  beforeEach(() => {
    api.descargarPronosticosCsv.mockReset();
    sesion.username = "ana";
  });

  it("con sesión descarga el CSV al apretar el botón", async () => {
    api.descargarPronosticosCsv.mockResolvedValue(undefined);
    render(<DescargarCsv />);
    fireEvent.click(screen.getByRole("button", { name: "Descargar CSV" }));
    await waitFor(() => expect(api.descargarPronosticosCsv).toHaveBeenCalledTimes(1));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("sin sesión el botón está deshabilitado y dice que hay que entrar", () => {
    sesion.username = null;
    const { container } = render(<DescargarCsv />);
    expect(screen.getByRole("button", { name: "Descargar CSV" })).toBeDisabled();
    expect(container.textContent).toContain("Entra para descargarlos.");
    expect(api.descargarPronosticosCsv).not.toHaveBeenCalled();
  });

  it("si la sesión venció lo dice en vez de quedarse mudo", async () => {
    api.descargarPronosticosCsv.mockRejectedValue(new ApiError(401, "Token inválido"));
    render(<DescargarCsv />);
    fireEvent.click(screen.getByRole("button", { name: "Descargar CSV" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Tu sesión venció");
  });
});
