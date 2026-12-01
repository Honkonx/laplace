import { describe, expect, it } from "vitest";
import { formatearHora, formatearInicio } from "./hora";

describe("formatearInicio", () => {
  it("convierte UTC a hora de Chile: en noviembre (verano) son 3 horas menos", () => {
    expect(formatearInicio("2026-11-16T18:00:00")).toContain("15:00");
    expect(formatearInicio("2026-11-16T18:00:00Z")).toContain("15:00");
  });
  it("en invierno (julio) son 4 horas menos: no usa un desfase fijo", () => {
    expect(formatearInicio("2026-07-10T18:00:00Z")).toContain("14:00");
  });
  it("respeta un desfase explícito", () => {
    expect(formatearInicio("2026-11-17T01:00:00+07:00")).toContain("15:00");   // 01:00 en UTC+7 = 18:00 UTC = 15:00 en Chile
  });
  it("sin hora o ilegible, dice qué pasó y no inventa", () => {
    expect(formatearInicio(null)).toBe("Hora por confirmar");
    expect(formatearInicio(undefined, "—")).toBe("—");
    expect(formatearInicio("mañana")).toBe("mañana");
  });
});

describe("formatearHora", () => {
  it("da solo HH:MM en hora de Chile, con su horario de verano", () => {
    expect(formatearHora("2026-11-17T21:00:00Z")).toBe("18:00");   // noviembre: UTC-3
    expect(formatearHora("2026-07-17T21:00:00Z")).toBe("17:00");   // julio: UTC-4
    expect(formatearHora("2026-11-17T21:00:00")).toBe("18:00");    // sin Z se toma como UTC
  });
  it("sin hora devuelve el vacío y un texto no fecha se deja como llegó", () => {
    expect(formatearHora(null)).toBe("—");
    expect(formatearHora(undefined, "s/h")).toBe("s/h");
    expect(formatearHora("20:00")).toBe("20:00");
  });
});
