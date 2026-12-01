import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { Apariencia } from "./Apariencia";
import { iniciarApariencia } from "@/lib/tema";

const raiz = document.documentElement;

describe("Apariencia", () => {
  beforeEach(() => {
    localStorage.clear();
    window.matchMedia = (() => ({ matches: false, addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia;
    iniciarApariencia();
  });

  it("en línea: elegir Boletín y Oscuro aplica la paleta y marca el botón", () => {
    render(<Apariencia enLinea />);
    expect(screen.getByRole("button", { name: /Esmeralda/ })).toHaveAttribute("aria-pressed", "true");   // el de partida
    expect(screen.getByRole("button", { name: "Oscuro" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /Boletín/ }));
    fireEvent.click(screen.getByRole("button", { name: "Oscuro" }));
    expect(raiz.dataset.estilo).toBe("boletin");
    expect(raiz.dataset.modo).toBe("dark");
    expect(screen.getByRole("button", { name: /Boletín/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Oscuro" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /Esmeralda/ })).toHaveAttribute("aria-pressed", "false");
  });

  it("como menú: se abre, se cierra con Escape y al hacer clic fuera", () => {
    render(<div><Apariencia /><p>fuera</p></div>);
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Apariencia" }));
    expect(screen.getByRole("dialog", { name: "Apariencia" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Apariencia" })).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Apariencia" }));
    fireEvent.mouseDown(screen.getByText("fuera"));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("el menú permite cambiar el estilo sin cerrarse y la elección persiste", () => {
    render(<Apariencia />);
    fireEvent.click(screen.getByRole("button", { name: "Apariencia" }));
    fireEvent.click(screen.getByRole("button", { name: /Boletín/ }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(localStorage.getItem("laplace_pwa_estilo")).toBe("boletin");
  });
  it("ofrece los seis estilos y elegir uno nuevo lo aplica y lo marca", () => {
    render(<Apariencia enLinea />);
    for (const n of ["Atardecer", "Boletín", "Esmeralda", "Cancha", "Marcador", "Laboratorio"]) {
      expect(screen.getByRole("button", { name: new RegExp(n) })).toBeInTheDocument();
    }
    fireEvent.click(screen.getByRole("button", { name: /Esmeralda/ }));
    expect(raiz.dataset.estilo).toBe("esmeralda");
    expect(screen.getByRole("button", { name: /Esmeralda/ })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /Laboratorio/ }));
    expect(raiz.dataset.estilo).toBe("laboratorio");
    expect(screen.getByRole("button", { name: /Esmeralda/ })).toHaveAttribute("aria-pressed", "false");
  });
});
