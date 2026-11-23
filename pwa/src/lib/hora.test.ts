import { describe, expect, it } from "vitest";
import { formatearInicio } from "./hora";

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
