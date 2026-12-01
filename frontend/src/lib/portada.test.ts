import { describe, expect, it } from "vitest";
import { codigoBandera, rutaBandera } from "./paises";
import { diasDeLaTira, etiquetaLarga, isoLocal, sumarDias } from "./dias";
import { nivelDeMuestra } from "./muestra";

describe("países → bandera", () => {
  it("entiende nombres en inglés y en español, con tildes y mayúsculas", () => {
    expect(codigoBandera("Chile")).toBe("cl");
    expect(codigoBandera("Perú")).toBe("pe");
    expect(codigoBandera("ENGLAND")).toBe("gb-eng");
    expect(codigoBandera("España")).toBe("es");
    expect(codigoBandera("Países Bajos")).toBe("nl");
    expect(codigoBandera("  Brazil ")).toBe("br");
    expect(codigoBandera("World")).toBe("un");
  });
  it("las competiciones que la fuente declara como país: UEFA es Europa e «International» es del mundo", () => {
    expect(codigoBandera("UEFA Nations League")).toBe("eu");
    expect(codigoBandera("International Friendlies")).toBe("un");
    expect(codigoBandera("CONCACAF Nations League")).toBeNull();   // no hay una bandera de confederación: no se inventa
  });
  it("un país desconocido, vacío o nulo no inventa una bandera", () => {
    expect(codigoBandera("Narnia")).toBeNull();
    expect(codigoBandera("")).toBeNull();
    expect(codigoBandera(null)).toBeNull();
    expect(codigoBandera(undefined)).toBeNull();
  });
  it("no confunde una clave de Object con un país", () => {
    expect(codigoBandera("constructor")).toBeNull();
    expect(codigoBandera("toString")).toBeNull();
  });
  it("la ruta apunta a public/banderas", () => expect(rutaBandera("cl")).toBe("/banderas/cl.svg"));
});

describe("fechas de la tira", () => {
  it("usa la fecha local, no la UTC (a las 23:30 de Chile sigue siendo el mismo día)", () => {
    expect(isoLocal(new Date(2026, 10, 17, 23, 30))).toBe("2026-11-17");
  });
  it("suma días cruzando fin de mes y de año", () => {
    expect(sumarDias("2026-11-30", 1)).toBe("2026-12-01");
    expect(sumarDias("2026-12-31", 1)).toBe("2027-01-01");
    expect(sumarDias("2026-03-01", -1)).toBe("2026-02-28");
  });
  it("10 días: HOY, MAÑANA y luego la sigla del día; el primero es hoy", () => {
    const d = diasDeLaTira(10, new Date(2026, 10, 17, 9));
    expect(d).toHaveLength(10);
    expect(d[0]).toMatchObject({ iso: "2026-11-17", etiqueta: "HOY", numero: 17, mes: "NOV", esHoy: true });
    expect(d[1]).toMatchObject({ iso: "2026-11-18", etiqueta: "MAÑANA" });
    expect(d[2]).toMatchObject({ etiqueta: "JUE", numero: 19 });
    expect(d[9]).toMatchObject({ iso: "2026-11-26", esHoy: false });
  });
  it("la etiqueta larga lleva el día de la semana para lectores de pantalla", () => {
    expect(etiquetaLarga("2026-11-19")).toMatch(/jueves/i);
  });
});

describe("nivel de muestra", () => {
  it("usa los umbrales del proyecto: 200 amplia, 50 moderada", () => {
    expect(nivelDeMuestra(200)).toBe("amplia");
    expect(nivelDeMuestra(199)).toBe("moderada");
    expect(nivelDeMuestra(50)).toBe("moderada");
    expect(nivelDeMuestra(49)).toBe("pequena");
    expect(nivelDeMuestra(1)).toBe("pequena");
    expect(nivelDeMuestra(0)).toBe("sin");
    expect(nivelDeMuestra(undefined)).toBe("sin");
  });
});
