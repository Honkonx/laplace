import { useEffect, useState } from "react";
import { obtenerAciertoPorLiga, type AciertoPorLiga as Datos, type BloqueLigas } from "@/lib/api/transparencia";
import { describirError } from "@/lib/errores";

const pct = (x: number) => `${(x * 100).toFixed(1)} %`;
const rango = (ic: [number, number] | null) => (ic ? `${pct(ic[0])} a ${pct(ic[1])}` : "sin intervalo");
const MOSTRAR = 12;

function Bloque({ titulo, b }: { titulo: string; b: BloqueLigas }) {
  return (
    <div className="panel p-4">
      <h3 className="text-sm font-medium">{titulo} <span className="chip ml-1 align-middle">{b.origen}</span></h3>
      {!b.disponible || !b.ligas ? <p className="mt-2 text-sm text-text-muted">Sin datos: {b.motivo}.</p> : (
        <>
          <table className="mt-3 w-full text-left text-sm">
            <caption className="sr-only">Acierto por liga, {b.origen}</caption>
            <thead className="text-xs text-text-muted"><tr><th scope="col" className="py-1 pr-3 font-normal">Liga</th><th scope="col" className="pr-4 font-normal">Partidos</th><th scope="col" className="pr-4 font-normal">Acierto</th><th scope="col" className="hidden whitespace-nowrap font-normal sm:table-cell">Intervalo 95 %</th></tr></thead>
            <tbody>
              {b.ligas.slice(0, MOSTRAR).map((l) => (
                <tr key={l.liga} className="border-t border-border">
                  <th scope="row" className="py-1.5 pr-3 font-normal">{l.liga}</th>
                  <td className="num pr-4">{l.n}</td>
                  <td className="num whitespace-nowrap pr-4">{pct(l.acierto)}{!l.confiable && <span className="ml-1 text-xs text-text-dim" title={`Menos de ${b.minimo_confiable} casos: referencia, no conclusión`}>(pocos)</span>}<span className="block text-xs text-text-dim sm:hidden">{rango(l.ic95_acierto)}</span></td>
                  <td className="num hidden whitespace-nowrap text-text-muted sm:table-cell">{rango(l.ic95_acierto)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {b.ligas.length > MOSTRAR && <p className="mt-2 text-xs text-text-dim">Se muestran las {MOSTRAR} ligas con más partidos de {b.ligas.length}.</p>}
        </>
      )}
    </div>
  );
}

export function AciertoPorLiga() {
  const [d, setD] = useState<Datos | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { obtenerAciertoPorLiga().then(setD).catch((e: unknown) => setError(describirError(e).detalle)); }, []);
  if (error) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!d) return <p className="text-sm text-text-muted">Cargando acierto por liga…</p>;
  return (
    <section aria-labelledby="h-liga" className="space-y-3">
      <h2 id="h-liga" className="text-lg">Acierto por liga</h2>
      <div className="grid gap-3 md:grid-cols-2">
        <Bloque titulo="En vivo" b={d.en_vivo} />
        <Bloque titulo="Histórico" b={d.historico} />
      </div>
      <p className="text-xs text-text-dim">{d.lectura}</p>
    </section>
  );
}
