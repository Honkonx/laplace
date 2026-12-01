import { Link } from "react-router-dom";
import { Bandera } from "@/components/Bandera";
import { Escudo } from "@/components/Escudo";
import { formatearInicio } from "@/lib/hora";
import type { WebFixture } from "@/lib/api";

/** Tarjeta compacta de un partido del catálogo: liga, hora de Chile, equipos y si el bot tiene pronóstico. Lleva al detalle del partido con todo lo guardado. */
export function TarjetaPartido({ f }: { f: WebFixture }) {
  return (
    <Link to={`/partido/${encodeURIComponent(f.id)}`} className="panel tarjeta flex flex-col gap-3 p-4 no-underline">
      <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
        <span className="flex min-w-0 items-center gap-2"><Bandera pais={f.league.country} /><Escudo src={f.league.logo} nombre={f.league.name} tamano="h-5 w-5" /><span className="truncate">{f.league.name}</span></span>
        <span className="num whitespace-nowrap font-semibold">{formatearInicio(f.kickoff, "—")}</span>
      </div>
      <div className="space-y-1.5 text-sm font-semibold">
        <p className="flex items-center gap-2"><Escudo src={f.home.logo} nombre={f.home.name} />{f.home.name}</p>
        <p className="flex items-center gap-2"><Escudo src={f.away.logo} nombre={f.away.name} />{f.away.name}</p>
      </div>
      <p className={`text-xs font-medium ${f.pronosticable ? "text-conf-alta" : "text-text-dim"}`}>{f.pronosticable ? "✓ con pronóstico" : "Sin pronóstico propio todavía"}</p>
    </Link>
  );
}
