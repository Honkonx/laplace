import { useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { SelectorTemporada } from "@/components/SelectorTemporada";
import { ApiError, obtenerTablaLiga, type TablaLiga } from "@/lib/api";

/** Una liga: su tabla actual (de los resultados propios) y sus equipos. Sin inventar: si la liga no tiene datos suficientes, lo dice y por qué. */
export function Liga() {
  const { slug = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const temporada = params.get("temporada") ?? undefined;
  const [t, setT] = useState<TablaLiga | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargar = () => {
    setError(null); setT(null);
    obtenerTablaLiga(slug, temporada).then(setT).catch((e: unknown) => setError(e instanceof ApiError && e.status === 404 ? "Esa liga o esa temporada no existe." : "No se pudo cargar. Revisa tu conexión."));
  };
  useEffect(cargar, [slug, temporada]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (error) {
    return (
      <div role="alert" className="panel space-y-3 p-8 text-center">
        <p className="text-sm text-conf-baja">{error}</p>
        <div className="flex justify-center gap-2"><button type="button" className="btn" onClick={cargar}>Reintentar</button><Link to="/ligas" className="btn">Ver todas las ligas</Link></div>
      </div>
    );
  }
  if (!t) return <p className="text-sm text-text-muted">Cargando liga…</p>;
  const poca = new Set(t.equipos_poca_historia ?? []);
  const enCurso = !t.temporadas || t.temporada === t.temporadas[0];   // la memoria del modelo es del estado de hoy: de una temporada vieja no se enlaza
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl md:text-3xl">{t.nombre}</h1>
          {t.ok && (
            <p className="text-sm text-text-muted">
              Temporada {t.temporada} · {t.partidos_jugados} partidos jugados
              {t.completa ? ", temporada terminada" : t.partidos_pendientes == null ? ", con datos parciales" : `, ${t.partidos_pendientes} por jugar`} · datos hasta {t.datos_hasta}
            </p>
          )}
        </div>
        <SelectorTemporada temporadas={t.temporadas} valor={t.temporada}
          onCambio={(x) => setParams(x === t.temporadas?.[0] ? {} : { temporada: x }, { replace: true })} />
      </header>
      {!t.ok || !t.tabla ? (
        <div className="panel space-y-2 p-6">
          <p className="font-medium">No hay tabla todavía.</p>
          <p className="text-sm text-text-muted">{t.razon ?? "La liga no tiene datos propios suficientes."}</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-[var(--t-radius)] border border-border bg-surface">
          <table className="w-full min-w-[34rem] text-left text-sm">
            <caption className="sr-only">Tabla de {t.nombre}</caption>
            <thead>
              <tr className="border-b border-border text-xs text-text-muted">
                <th className="px-3 py-3 font-medium">#</th><th className="px-3 py-3 font-medium">Equipo</th><th className="px-3 py-3 font-medium">Pts</th><th className="px-3 py-3 font-medium">PJ</th>
                <th className="px-3 py-3 font-medium">GF</th><th className="px-3 py-3 font-medium">GC</th><th className="px-3 py-3 font-medium">DG</th>
              </tr>
            </thead>
            <tbody>
              {t.tabla.map((f, i) => (
                <tr key={f.equipo} className="border-b border-border last:border-0">
                  <td className={`num px-3 py-2.5 ${i === 0 ? "font-bold text-conf-alta" : "text-text-muted"}`}>{f.posicion}</td>
                  <td className="px-3 py-2.5">
                    {enCurso ? <Link className="font-semibold" to={`/equipo/${encodeURIComponent(t.codigo ?? "")}/${encodeURIComponent(f.equipo)}`}>{f.equipo}</Link> : <span className="font-semibold">{f.equipo}</span>}
                    {poca.has(f.equipo) && <span className="chip ml-2" title="Pocos partidos en el modelo: su rating es menos fiable">poca historia</span>}
                  </td>
                  <td className="num px-3 py-2.5 font-bold">{f.pts}</td><td className="num px-3 py-2.5">{f.pj}</td><td className="num px-3 py-2.5">{f.gf}</td><td className="num px-3 py-2.5">{f.gc}</td>
                  <td className="num px-3 py-2.5">{f.dg > 0 ? `+${f.dg}` : f.dg}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <Link to="/ligas" className="btn">‹ Todas las ligas</Link>
        <Link to="/temporadas" className="btn">Simular la temporada</Link>
      </div>
    </div>
  );
}
