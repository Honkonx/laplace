import { Bandera } from "./Bandera";
import { Escudo } from "./Escudo";

/** Bandera del país y logo de la liga, juntos. */
export function LigaMarca({ nombre, pais, logo, tamano = "h-6 w-6" }: { nombre: string; pais?: string | null; logo?: string | null; tamano?: string }) {
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5">
      <Bandera pais={pais} />
      <Escudo src={logo} nombre={nombre} tamano={tamano} />
    </span>
  );
}
