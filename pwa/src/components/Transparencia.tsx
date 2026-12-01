import { useEffect, useState } from "react";
import { obtenerTransparencia, type PuntoCurva, type Transparencia as Datos } from "@/lib/api/transparencia";
import { describirError } from "@/lib/errores";

const pct = (x: number) => `${(x * 100).toFixed(1)} %`;
const rango = (ic: [number, number] | null | undefined, f: (x: number) => string = (x) => x.toFixed(4)) => (ic ? `${f(ic[0])} a ${f(ic[1])}` : "sin intervalo (pocos casos)");

/** Regla del intervalo: la franja es el intervalo del 95 % y la marca es el valor medido, dentro de un rango fijo para que dos cifras se comparen a simple vista. */
function Regla({ valor, ic, min, max }: { valor: number; ic: [number, number] | null | undefined; min: number; max: number }) {
  const q = (x: number) => Math.min(100, Math.max(0, ((x - min) / (max - min)) * 100));
  return (
    <div className="relative mt-3 h-2 rounded-full bg-surface-light" aria-hidden="true">
      {ic && <i className="absolute top-0 h-full rounded-full bg-accent/35" style={{ left: `${q(ic[0])}%`, width: `${Math.max(1, q(ic[1]) - q(ic[0]))}%` }} />}
      <u className="absolute -top-1 h-4 w-1 rounded bg-accent no-underline" style={{ left: `calc(${q(valor)}% - 2px)` }} />
    </div>
  );
}

function Medida({ etiqueta, valor, intervalo, regla }: { etiqueta: string; valor: string; intervalo: string; regla: { valor: number; ic: [number, number] | null | undefined; min: number; max: number } }) {
  return (
    <div className="panel p-4">
      <p className="text-xs text-text-muted">{etiqueta}</p>
      <p className="num mt-1 text-2xl font-medium">{valor}</p>
      <Regla {...regla} />
      <p className="mt-2 text-xs text-text-dim">Intervalo 95 %: {intervalo}</p>
    </div>
  );
}

/** Curva de abstención: qué tan seguido acierta si solo opina en los partidos de mayor confianza. La banda es el intervalo del 95 % (muy ancha con pocos casos). */
function GraficoCurva({ puntos }: { puntos: PuntoCurva[] }) {
  const W = 320, H = 150, L = 34, R = 22, T = 8, B = 24;
  const x = (c: number) => L + c * (W - L - R);
  const y = (a: number) => T + (1 - a) * (H - T - B);
  const ordenados = [...puntos].sort((m, n) => m.cobertura - n.cobertura);
  const con = ordenados.filter((pt) => pt.ic95_acierto);
  const banda = con.length > 1 ? [...con.map((pt) => `${x(pt.cobertura)},${y(pt.ic95_acierto![1])}`), ...[...con].reverse().map((pt) => `${x(pt.cobertura)},${y(pt.ic95_acierto![0])}`)].join(" ") : null;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Acierto según la fracción de partidos en que se opina, con banda del 95 %" className="w-full max-w-xl">
      {[0, 0.5, 1].map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--t-border)" strokeWidth="1" /><text x={L - 6} y={y(v) + 3} textAnchor="end" fontSize="9" fill="var(--t-text-dim)">{Math.round(v * 100)}%</text></g>)}
      {[0.25, 0.5, 0.75, 1].map((c) => <text key={c} x={x(c)} y={H - 8} textAnchor="middle" fontSize="9" fill="var(--t-text-dim)">{Math.round(c * 100)}%</text>)}
      {banda && <polygon points={banda} fill="var(--t-accent)" opacity="0.18" />}
      <polyline points={ordenados.map((pt) => `${x(pt.cobertura)},${y(pt.acierto)}`).join(" ")} fill="none" stroke="var(--t-accent)" strokeWidth="2" />
      {ordenados.map((pt) => <circle key={pt.cobertura} cx={x(pt.cobertura)} cy={y(pt.acierto)} r="3" fill="var(--t-accent)" />)}
    </svg>
  );
}

export function Transparencia() {
  const [d, setD] = useState<Datos | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { obtenerTransparencia().then(setD).catch((e: unknown) => setError(describirError(e).detalle)); }, []);

  if (error) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!d) return <p className="text-sm text-text-muted">Cargando métricas con intervalo…</p>;
  if (d.n === 0) return <p className="text-sm text-text-muted">{d.advertencia}</p>;
  const mejora = d.tasa_base;
  return (
    <section aria-labelledby="h-transp" className="space-y-3">
      <h2 id="h-transp" className="text-lg">Modelo propio: métricas con intervalo <span className="chip ml-1 align-middle">{d.n} partidos</span></h2>
      {d.advertencia && <p className="text-sm text-conf-media">{d.advertencia}</p>}
      <div className="grid gap-3 sm:grid-cols-3">
        {d.acierto != null && <Medida etiqueta="Acierto del pick" valor={pct(d.acierto)} intervalo={rango(d.ic95_acierto, pct)} regla={{ valor: d.acierto, ic: d.ic95_acierto, min: 0, max: 1 }} />}
        {d.log_loss && <Medida etiqueta="Log loss (menor es mejor)" valor={d.log_loss.valor.toFixed(4)} intervalo={rango(d.log_loss.ic95)} regla={{ valor: d.log_loss.valor, ic: d.log_loss.ic95, min: 0.5, max: 1.6 }} />}
        {d.rps && <Medida etiqueta="RPS (menor es mejor)" valor={d.rps.valor.toFixed(4)} intervalo={rango(d.rps.ic95)} regla={{ valor: d.rps.valor, ic: d.rps.ic95, min: 0.1, max: 0.35 }} />}
      </div>
      {mejora && (
        <p className="text-sm text-text-muted">
          Frente a la frecuencia histórica de la liga ({mejora.log_loss.toFixed(4)} de log loss): {mejora.mejora >= 0 ? "mejora" : "empeora"} {Math.abs(mejora.mejora).toFixed(4)} ({rango(mejora.ic95_mejora)}).
        </p>
      )}
      {!d.mercado.disponible && <p className="text-xs text-text-dim">Mercado: no comparado. {d.mercado.motivo}.</p>}
      {d.mercado.disponible && d.mercado.diferencia && (
        <p className="text-xs text-text-dim">
          Frente a las cuotas sin margen ({d.mercado.n_con_cuotas} partidos): {d.mercado.diferencia.valor <= 0 ? "el modelo tiene menos error" : "el modelo tiene más error"} (diferencia de log loss {d.mercado.diferencia.valor.toFixed(4)}; intervalo 95 %: {rango(d.mercado.diferencia.ic95)}).
        </p>
      )}
      {d.curva_riesgo_cobertura.length > 0 && (
        <section aria-label="Curva de abstención" className="panel space-y-2 p-4">
          <h3 className="text-base">Si solo opinara en los partidos de mayor confianza</h3>
          <GraficoCurva puntos={d.curva_riesgo_cobertura} />
          <p className="text-xs text-text-dim">Línea: acierto observado. Banda: intervalo del 95 %; con pocos casos es muy ancha.</p>
          <details>
            <summary className="cursor-pointer text-xs font-semibold text-accent">Ver los números</summary>
        <div className="mt-2 overflow-x-auto rounded-lg border border-border">
              <table className="w-full min-w-[26rem] text-left text-sm">
                <caption className="px-3 pt-2 text-left text-xs text-text-muted">Si solo opinara en los partidos de mayor confianza</caption>
                <thead><tr className="border-b border-border text-text-muted"><th className="px-3 py-2 font-medium">Partidos</th><th className="px-3 py-2 font-medium">Confianza desde</th><th className="px-3 py-2 font-medium">Acierto</th><th className="px-3 py-2 font-medium">Intervalo</th></tr></thead>
                <tbody>
                  {d.curva_riesgo_cobertura.map((p) => (
                    <tr key={p.cobertura} className="border-b border-border last:border-0">
                      <td className="num px-3 py-2">{Math.round(p.cobertura * 100)} % ({p.n})</td>
                      <td className="num px-3 py-2 text-text-muted">{pct(p.confianza_minima)}</td>
                      <td className="num px-3 py-2">{pct(p.acierto)}</td>
                      <td className="num px-3 py-2 text-text-muted">{rango(p.ic95_acierto, pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      )}
      <p className="text-sm text-text-muted">
        Rango plausible del {Math.round(d.rango_plausible.nivel_nominal * 100)} %: {d.rango_plausible.disponible && d.rango_plausible.cobertura_medida != null
          ? `en ${d.rango_plausible.n_prueba} partidos cubrió ${pct(d.rango_plausible.cobertura_medida)} con ${d.rango_plausible.tamano_medio?.toFixed(2)} resultados posibles de media (lectura en sombra).`
          : d.rango_plausible.motivo + "."}
      </p>
    </section>
  );
}
