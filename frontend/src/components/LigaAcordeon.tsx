import { useId, useState, type ReactNode } from "react";
import { LigaMarca } from "./LigaMarca";
import { InsigniaMuestra } from "./InsigniaMuestra";

interface Props {
  nombre: string;
  pais?: string | null;
  logo?: string | null;
  /** Partidos de la liga en la pantalla. */
  cantidad: number;
  /** Subtítulo corto (por ejemplo «2 de 3 con pronóstico»). */
  detalle?: string;
  /** Pronósticos verificados de la liga; undefined = no se sabe. */
  muestra?: number;
  abiertaPorDefecto?: boolean;
  children: ReactNode;
}

/** Liga con su bandera, su logo y la muestra del modelo; se pliega para recorrer muchas ligas sin perderse. */
export function LigaAcordeon({ nombre, pais, logo, cantidad, detalle, muestra, abiertaPorDefecto = true, children }: Props) {
  const [abierta, setAbierta] = useState(abiertaPorDefecto);
  const id = useId();
  return (
    <section className="liga-acc panel" data-abierta={abierta} aria-label={nombre}>
      <h2 className="liga-acc-h">
        <button type="button" className="liga-acc-b" aria-expanded={abierta} aria-controls={`${id}-cuerpo`} onClick={() => setAbierta((v) => !v)}>
          <LigaMarca nombre={nombre} pais={pais} logo={logo} />
          <span className="liga-acc-n"><b>{nombre}</b><small>{[pais, detalle].filter(Boolean).join(" · ")}</small></span>
          <InsigniaMuestra n={muestra} />
          <span className="liga-acc-cuenta num" aria-label={`${cantidad} partidos`}>{cantidad}</span>
          <svg aria-hidden="true" viewBox="0 0 20 20" className="liga-acc-flecha"><path d="m5 8 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
        </button>
      </h2>
      <div id={`${id}-cuerpo`} className="liga-acc-cuerpo" data-abierta={abierta} inert={!abierta}>
        <div className="liga-acc-int">{children}</div>
      </div>
    </section>
  );
}
