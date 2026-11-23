import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { aplicarEstilo, aplicarTema, iniciarApariencia, leerEstilo, leerTema, modoResuelto } from "./tema";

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

  it("por omisión: estilo Atardecer y modo del sistema", () => {
    expect(leerEstilo()).toBe("atardecer");
    expect(leerTema()).toBe("auto");
    iniciarApariencia();
    expect(raiz.dataset.estilo).toBe("atardecer");
    expect(raiz.dataset.modo).toBe("light");     // el sistema está en claro → «amanecer»
    expect(raiz.getAttribute("data-theme")).toBe("light");
  });

  it("«auto» sigue al sistema: oscuro → modo oscuro", () => {
    sistemaOscuro(true);
    expect(modoResuelto("auto")).toBe("dark");
    iniciarApariencia();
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
    expect(localStorage.getItem("laplace_web_tema")).toBeNull();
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
});
