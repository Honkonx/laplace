import { useEffect, useState } from "react";
import { obtenerCalibracion, type BloqueCalibracion, type Calibracion as Datos } from "@/lib/api/transparencia";
import { describirError } from "@/lib/errores";

const pct = (x: number) => `${(x * 100).toFixed(1)} %`;

function Bloque({ titulo, b }: { titulo: string; b: BloqueCalibracion }) {
  return (
    <div className="panel p-4">
      <h3 className="text-sm font-medium">{titulo} <span className="chip ml-1 align-middle">{b.origen}</span></h3>
      {!b.disponible || !b.tramos ? <p className="mt-2 text-sm text-text-muted">Sin datos: {b.motivo}.</p> : (
        <table className="mt-3 w-full text-left text-sm">
          <caption className="sr-only">Calibración, {b.origen}</caption>
          <thead className="text-xs text-text-muted"><tr><th scope="col" className="py-1 pr-3 font-normal">Tramo</th><th scope="col" className="pr-4 font-normal">Partidos</th><th scope="col" className="pr-4 font-normal">Dijo</th><th scope="col" className="pr-4 font-normal">Ocurrió</th><th scope="col" className="hidden whitespace-nowrap font-normal sm:table-cell">Intervalo 95 %</th></tr></thead>
          <tbody>
            {b.tramos.map((t) => (
              <tr key={t.tramo} className="border-t border-border">
                <th scope="row" className="py-1.5 pr-3 font-normal">{t.tramo}</th>
                <td className="num pr-4">{t.n}</td>
                <td className="num pr-4">{pct(t.predicho)}</td>
                <td className="num pr-4">{pct(t.real)}<span className="block text-xs text-text-dim sm:hidden">{t.ic95_real ? `${pct(t.ic95_real[0])} a ${pct(t.ic95_real[1])}` : "sin intervalo"}</span></td>
                <td className="num hidden whitespace-nowrap text-text-muted sm:table-cell">{t.ic95_real ? `${pct(t.ic95_real[0])} a ${pct(t.ic95_real[1])}` : "sin intervalo"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function CalibracionModelo() {
  const [d, setD] = useState<Datos | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { obtenerCalibracion().then(setD).catch((e: unknown) => setError(describirError(e).detalle)); }, []);
  if (error) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!d) return <p className="text-sm text-text-muted">Cargando calibración…</p>;
  return (
    <section aria-labelledby="h-calib" className="space-y-3">
      <h2 id="h-calib" className="text-lg">Calibración</h2>
      <div className="grid gap-3 md:grid-cols-2">
        <Bloque titulo="En vivo" b={d.en_vivo} />
        <Bloque titulo="Histórico" b={d.historico} />
      </div>
      <p className="text-xs text-text-dim">{d.lectura}</p>
    </section>
  );
}
