import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { aplicarEstilo, aplicarTema, ESTILOS, iniciarApariencia, leerEstilo, leerTema, modoResuelto, type Estilo } from "./tema";

const raiz = document.documentElement;
function sistemaOscuro(oscuro: boolean) {
  const oyentes: Array<() => void> = [];
  window.matchMedia = vi.fn().mockImplementation(() => ({
    matches: oscuro, addEventListener: (_: string, f: () => void) => oyentes.push(f), removeEventListener: () => undefined,
  })) as unknown as typeof window.matchMedia;
  return oyentes;
}

describe("apariencia (estilo × modo)", () => {
  beforeEach(() => {
    localStorage.clear();
    ["data-estilo", "data-modo", "data-theme", "class"].forEach((a) => raiz.removeAttribute(a));
    document.head.innerHTML = '<meta name="theme-color" content="#000000" />';
    sistemaOscuro(false);
  });
  afterEach(() => vi.useRealTimers());

  it("por omisión: estilo Esmeralda y modo oscuro, aunque el sistema esté en claro", () => {
    expect(leerEstilo()).toBe("esmeralda");
    expect(leerTema()).toBe("oscuro");
    iniciarApariencia();
    expect(raiz.dataset.estilo).toBe("esmeralda");
    expect(raiz.dataset.modo).toBe("dark");      // el sistema está en claro y aun así arranca en oscuro
    expect(raiz.getAttribute("data-theme")).toBe("dark");
  });

  it("«auto» sigue al sistema: oscuro → modo oscuro", () => {
    sistemaOscuro(true);
    aplicarTema("auto");
    expect(modoResuelto("auto")).toBe("dark");
    iniciarApariencia();
    expect(leerTema()).toBe("auto");
    expect(raiz.dataset.modo).toBe("dark");
  });

  it("cambiar de estilo lo aplica y lo guarda", () => {
    iniciarApariencia();
    aplicarEstilo("boletin");
    expect(raiz.dataset.estilo).toBe("boletin");
    expect(localStorage.getItem("laplace_web_estilo")).toBe("boletin");
    expect(leerEstilo()).toBe("boletin");
  });

  it("claro y oscuro se imponen aunque el sistema diga otra cosa; «auto» borra la preferencia", () => {
    sistemaOscuro(true);
    iniciarApariencia();
    aplicarTema("claro");
    expect(raiz.dataset.modo).toBe("light");
    expect(localStorage.getItem("laplace_web_tema")).toBe("claro");
    aplicarTema("oscuro");
    expect(raiz.dataset.modo).toBe("dark");
    aplicarTema("auto");
    expect(localStorage.getItem("laplace_web_tema")).toBe("auto");   // «auto» se recuerda: el de partida es el oscuro
    expect(raiz.dataset.modo).toBe("dark");     // el sistema está en oscuro
  });

  it("el color de la barra del navegador sigue a la paleta (Boletín oscuro = negro del logo)", () => {
    iniciarApariencia();
    aplicarEstilo("boletin");
    aplicarTema("oscuro");
    expect(document.querySelector('meta[name="theme-color"]')?.getAttribute("content")).toBe("#07080c");
    aplicarEstilo("atardecer");
    expect(document.querySelector('meta[name="theme-color"]')?.getAttribute("content")).toBe("#1b1340");
  });

  it("el cambio es suave: se marca la fusión y se quita sola", () => {
    vi.useFakeTimers();
    aplicarEstilo("boletin");
    expect(raiz.classList.contains("cambiando-tema")).toBe(true);
    vi.advanceTimersByTime(500);
    expect(raiz.classList.contains("cambiando-tema")).toBe(false);
  });

  it("si el sistema cambia mientras está en «auto», la página lo sigue", () => {
    const oyentes = sistemaOscuro(false);
    aplicarTema("auto");
    iniciarApariencia();
    expect(raiz.dataset.modo).toBe("light");
    sistemaOscuro(true);
    oyentes.forEach((f) => f());
    expect(raiz.dataset.modo).toBe("dark");
  });

  it("sin almacenamiento no se rompe y vale para la visita", () => {
    const original = Storage.prototype.setItem;
    Storage.prototype.setItem = () => { throw new Error("modo privado"); };
    try {
      expect(() => aplicarEstilo("boletin")).not.toThrow();
      expect(raiz.dataset.estilo).toBe("boletin");
    } finally { Storage.prototype.setItem = original; }
  });
  it("los cuatro estilos nuevos se aplican, se guardan y mueven el color de la barra del navegador", () => {
    iniciarApariencia();
    const barra: Record<string, [string, string]> = {
      esmeralda: ["#0b0d0c", "#eef5f1"], cancha: ["#0d1410", "#f3f6f1"], marcador: ["#0d0f12", "#f2f3f5"], laboratorio: ["#0c1116", "#f5f6f8"],
    };
    for (const [estilo, [oscuro, claro]] of Object.entries(barra)) {
      aplicarEstilo(estilo as Estilo);
      expect(raiz.dataset.estilo).toBe(estilo);
      expect(localStorage.getItem("laplace_web_estilo")).toBe(estilo);
      aplicarTema("oscuro");
      expect(document.querySelector('meta[name="theme-color"]')?.getAttribute("content")).toBe(oscuro);
      aplicarTema("claro");
      expect(document.querySelector('meta[name="theme-color"]')?.getAttribute("content")).toBe(claro);
    }
  });

  it("un estilo guardado que ya no existe vuelve al de por omisión", () => {
    localStorage.setItem("laplace_web_estilo", "inexistente");
    expect(leerEstilo()).toBe("esmeralda");
    localStorage.setItem("laplace_web_estilo", "toString");   // no es un estilo aunque sea una clave de Object
    expect(leerEstilo()).toBe("esmeralda");
    localStorage.setItem("laplace_web_tema", "otro");
    expect(leerTema()).toBe("oscuro");
  });

  it("hay seis estilos y cada uno tiene nombre y detalle", () => {
    expect(Object.keys(ESTILOS).sort()).toEqual(["atardecer", "boletin", "cancha", "esmeralda", "laboratorio", "marcador"]);
    for (const e of Object.values(ESTILOS)) { expect(e.nombre.length).toBeGreaterThan(2); expect(e.detalle.length).toBeGreaterThan(5); }
  });
});
