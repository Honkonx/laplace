import { Link } from "react-router-dom";
import { Escudo } from "./Escudo";
import { formatearHora, formatearInicio } from "@/lib/hora";
import type { WebFixture } from "@/lib/api";

/** Una fila de la lista compacta: hora de Chile, los dos equipos y si el modelo ya tiene pronóstico. Abre el detalle del partido. */
export function FilaPartido({ f }: { f: WebFixture }) {
  return (
    <li className="fila-p">
      <Link to={`/partido/${encodeURIComponent(f.id)}`} className="fila-p-enlace" aria-label={`${f.home.name} contra ${f.away.name}`}>
        <span className="fila-p-hora num" title={formatearInicio(f.kickoff, "")}>{formatearHora(f.kickoff)}</span>
        <span className="fila-p-equipos">
          <span><Escudo src={f.home.logo} nombre={f.home.name} tamano="h-6 w-6" />{f.home.name}</span>
          <span><Escudo src={f.away.logo} nombre={f.away.name} tamano="h-6 w-6" />{f.away.name}</span>
        </span>
        <span className={`fila-p-estado ${f.pronosticable ? "con" : ""}`}>{f.pronosticable ? "✓ con pronóstico" : "sin pronóstico propio"}</span>
        <svg aria-hidden="true" viewBox="0 0 20 20" className="fila-p-flecha"><path d="m8 5 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </Link>
    </li>
  );
}
