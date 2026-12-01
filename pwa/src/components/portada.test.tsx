import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Bandera } from "./Bandera";
import { CalendarioAciertos } from "./CalendarioAciertos";
import { Escudo, tonoDeNombre } from "./Escudo";
import { InsigniaMuestra } from "./InsigniaMuestra";
import { TiraDias } from "./TiraDias";
import { diasDeLaTira } from "@/lib/dias";

const obtenerAciertosPorDia = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api", async (original) => ({ ...(await original<typeof import("@/lib/api")>()), obtenerAciertosPorDia }));

describe("Escudo", () => {
  it("con logo real muestra la imagen", () => {
    const { container } = render(<Escudo src="https://logos.test/a.png" nombre="Colo-Colo" />);
    expect(container.querySelector("img")).toHaveAttribute("src", "https://logos.test/a.png");
  });
  it("sin logo muestra un escudo genérico con la inicial, no una imagen rota", () => {
    const { container } = render(<Escudo nombre="Colo-Colo" />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector('[data-escudo="generico"]')).not.toBeNull();
    expect(container.textContent).toBe("C");
  });
  it("si el logo no carga, cae al genérico", () => {
    const { container } = render(<Escudo src="https://logos.test/roto.png" nombre="Arsenal" />);
    fireEvent.error(container.querySelector("img") as HTMLImageElement);
    expect(container.querySelector('[data-escudo="generico"]')).not.toBeNull();
  });
  it("el color es estable por nombre y distinto entre nombres", () => {
    expect(tonoDeNombre("Inter")).toBe(tonoDeNombre("Inter"));
    expect(tonoDeNombre("Inter")).not.toBe(tonoDeNombre("Milan"));
    expect(tonoDeNombre("Inter")).toBeLessThan(360);
  });
});

describe("Bandera", () => {
  it("muestra la bandera del país conocido y no inventa una para uno desconocido", () => {
    const { container, rerender } = render(<Bandera pais="Chile" />);
    expect(container.querySelector("img")).toHaveAttribute("src", "/banderas/cl.svg");
    rerender(<Bandera pais="Narnia" />);
    expect(container.querySelector("img")).toBeNull();
  });
  it("si el archivo no carga desaparece en vez de mostrarse rota", () => {
    const { container } = render(<Bandera pais="Peru" />);
    fireEvent.error(container.querySelector("img") as HTMLImageElement);
    expect(container.querySelector("img")).toBeNull();
  });
});

describe("InsigniaMuestra", () => {
  it("el nivel va en texto y símbolo, con el n cuando se sabe", () => {
    const { rerender } = render(<InsigniaMuestra n={320} />);
    expect(screen.getByText(/Muestra amplia/)).toBeInTheDocument();
    expect(screen.getByText(/n=320/)).toBeInTheDocument();
    rerender(<InsigniaMuestra n={undefined} />);
    expect(screen.getByText(/Sin muestra/)).toBeInTheDocument();
  });
});

describe("TiraDias", () => {
  const dias = diasDeLaTira(10, new Date(2026, 10, 17, 9));
  it("cada día es un botón con su fecha larga y su conteo para lectores de pantalla", () => {
    render(<TiraDias dias={dias} activo="2026-11-17" onElegir={() => undefined} conteo={{ "2026-11-18": 6, "2026-11-19": 1 }} />);
    expect(screen.getByRole("button", { name: /miércoles,? 18 de noviembre, 6 partidos/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /jueves,? 19 de noviembre, 1 partido$/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /martes,? 17 de noviembre$/i })).toHaveAttribute("aria-pressed", "true");
  });
  it("elegir un día lo avisa con su fecha", () => {
    const elegir = vi.fn();
    render(<TiraDias dias={dias} activo="" onElegir={elegir} />);
    fireEvent.click(screen.getAllByRole("button")[4] as HTMLElement);
    expect(elegir).toHaveBeenCalledWith("2026-11-21");
  });
});

describe("CalendarioAciertos", () => {
  beforeEach(() => { obtenerAciertosPorDia.mockReset(); });
  it("cada día lleva aciertos/total y un símbolo, y el resumen suma bien", async () => {
    obtenerAciertosPorDia.mockResolvedValue({
      origen: "en vivo", disponible: true, ventana_dias: 7, desde: "2026-11-10", hasta: "2026-11-16",
      dias: [{ fecha: "2026-11-10", n: 4, aciertos: 3 }, { fecha: "2026-11-11", n: 5, aciertos: 1 }],
    });
    render(<CalendarioAciertos dias={7} />);
    expect(await screen.findByLabelText("10: 3 aciertos de 4")).toHaveTextContent("▲");
    expect(screen.getByLabelText("11: 1 aciertos de 5")).toHaveTextContent("▼");
    expect(screen.getByLabelText("12: sin pronósticos verificados")).toBeInTheDocument();
    expect(screen.getByText(/4 aciertos de 9 pronósticos verificados \(44 %\)/)).toBeInTheDocument();
  });
  it("sin datos dice el motivo en lugar de inventar", async () => {
    obtenerAciertosPorDia.mockResolvedValue({ origen: "en vivo", disponible: false, motivo: "Todavía no hay nada", ventana_dias: 30, desde: "2026-10-18", hasta: "2026-11-16", dias: [] });
    render(<CalendarioAciertos />);
    expect(await screen.findByText("Todavía no hay nada")).toBeInTheDocument();
  });
  it("si el servicio falla avisa sin romper la pantalla", async () => {
    obtenerAciertosPorDia.mockRejectedValue(new Error("caído"));
    render(<CalendarioAciertos />);
    await waitFor(() => expect(screen.getByText(/No se pudo cargar el calendario/)).toBeInTheDocument());
  });
});
