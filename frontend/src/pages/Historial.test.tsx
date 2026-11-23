import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Historial } from "@/pages/Historial";

const sesion = { username: "ana" as string | null, plan: "pro", rol: "usuario" };
vi.mock("@/lib/AuthContext", () => ({ useAuth: () => sesion }));

const json = (c: unknown, status = 200) => new Response(JSON.stringify(c), { status, headers: { "Content-Type": "application/json" } });

beforeEach(() => {
  sesion.username = "ana";
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    const ruta = new URL(String(url)).pathname;
    if (ruta === "/api/v1/web/history") {
      return Promise.resolve(json({ total: 1, items: [{ id: 7, match_id: "P 1/2", date: "2026-11-18", league: "Chile", home: "Colo-Colo", away: "Huachipato", pick: "local", confidence: "MEDIA", created_at: "2026-11-18T12:00:00" }] }));
    }
    return Promise.resolve(json({ detail: "sin ruta" }, 404));
  }));
});
afterEach(() => vi.unstubAllGlobals());

describe("Historial", () => {
  it("cada pronóstico enlaza a la ficha de su partido con el id codificado", async () => {
    render(<MemoryRouter><Historial /></MemoryRouter>);
    const enlace = await screen.findByRole("link", { name: /Colo-Colo/ });
    expect(enlace.getAttribute("href")).toBe("/partido/P%201%2F2");
  });
});
