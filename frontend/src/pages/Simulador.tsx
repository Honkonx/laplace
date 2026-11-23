import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ligasSimulables, obtenerTablaLiga, simularLiga, type LigaSimulable, type ResultadoSimulador, type TablaLiga, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import { SelectorTemporada } from "@/components/SelectorTemporada";

// El simulador es de los planes pro y max y de los administradores (el servidor lo exige: esta pantalla solo lo anticipa).
const PLANES_CON_SIMULADOR = ["pro", "max"];

/** La tabla de la liga elegida como barras de puntos (los resultados propios de la temporada en curso): lo que el simulador toma como punto de partida. */
function PuntosDeLaLiga({ slug }: { slug: string }) {
  const [t, setT] = useState<TablaLiga | null | undefined>(undefined);
  const [temporada, setTemporada] = useState<string | undefined>(undefined);   // undefined = la actual; el padre reinicia este componente al cambiar de liga (key)
  const [temporadas, setTemporadas] = useState<string[] | undefined>(undefined);
  useEffect(() => {
    let vivo = true;
    setT(undefined);
    obtenerTablaLiga(slug, temporada).then((r) => { if (vivo) { setT(r); if (r.temporadas) setTemporadas(r.temporadas); } }).catch(() => { if (vivo) setT(null); });
    return () => { vivo = false; };
  }, [slug, temporada]);
  if (t === undefined && temporadas === undefined) return <p className="text-sm text-text-muted">Cargando la tabla…</p>;
  if (t === undefined) return <section aria-label="Tabla actual" className="panel space-y-3 p-5"><SelectorTemporada temporadas={temporadas} valor={temporada} onCambio={setTemporada} /><p className="text-sm text-text-muted">Cargando la tabla…</p></section>;
  if (t === null || !t.ok || !Array.isArray(t.tabla)) return <p className="text-sm text-text-muted">{t?.razon ?? "No hay tabla propia de esta liga todavía."}</p>;
  const filas = t.tabla.slice(0, 8);
  const maximo = Math.max(1, ...filas.map((f) => f.pts));
  return (
    <section aria-label="Tabla actual" className="panel space-y-3 p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-base">{t.completa ? "Así terminó" : "Así va"} la temporada {t.temporada}</h2>
        <Link to={`/liga/${slug}${temporada ? `?temporada=${encodeURIComponent(temporada)}` : ""}`} className="text-xs font-semibold text-accent">Ver la tabla completa →</Link>
      </div>
      <SelectorTemporada temporadas={temporadas} valor={temporada ?? t.temporada} onCambio={(x) => setTemporada(x === temporadas?.[0] ? undefined : x)} />
      <ul className="space-y-2">
        {filas.map((f) => (
          <li key={f.equipo} className="grid grid-cols-[1.5rem_minmax(7rem,12rem)_1fr_2.5rem] items-center gap-3 text-sm">
            <span className="num text-text-muted">{f.posicion}</span>
            <span className="truncate font-medium">{f.equipo}</span>
            <span className="h-2.5 overflow-hidden rounded-full bg-surface-light"><i className="block h-full rounded-full bg-accent transition-[width] duration-700" style={{ width: `${(f.pts / maximo) * 100}%` }} /></span>
            <b className="num text-right">{f.pts}</b>
          </li>
        ))}
      </ul>
      <p className="text-xs text-text-dim">{t.partidos_jugados} partidos jugados{t.completa ? ", temporada terminada" : t.partidos_pendientes == null ? ", con datos parciales" : `, ${t.partidos_pendientes} por jugar`} · datos hasta {t.datos_hasta}. Resultados propios, no de una tabla oficial.</p>
    </section>
  );
}

export function Simulador() {
  const { username, plan, rol } = useAuth();
  const conAcceso = rol === "admin" || (plan !== null && PLANES_CON_SIMULADOR.includes(plan));
  const [ligas, setLigas] = useState<LigaSimulable[]>([]);
  const [ligaSlug, setLigaSlug] = useState("premier");
  const [resultado, setResultado] = useState<ResultadoSimulador | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    ligasSimulables()
      .then((r) => {
        const disponibles = r.ligas.filter((l) => l.disponible);
        setLigas(disponibles);
        if (disponibles.length > 0 && !disponibles.some((l) => l.slug === "premier")) setLigaSlug(disponibles[0].slug);
      })
      .catch(() => setLigas([]));
  }, []);

  async function simular() {
    setCargando(true);
    setError(null);
    setResultado(null);
    try {
      const r = await simularLiga(ligaSlug);
      if (!r.ok) {
        setError(r.razon ?? "No se pudo simular esta liga ahora mismo.");
        return;
      }
      setResultado(r);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "No se pudo correr la simulación.");
    } finally {
      setCargando(false);
    }
  }

  const equipos = resultado?.tabla
    ? Object.entries(resultado.tabla).sort((a, b) => b[1].prob_campeon - a[1].prob_campeon)
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl">Temporadas</h1>
        <p className="mt-2 max-w-xl text-sm text-text-muted">
          Simula el resto de la temporada con los resultados hasta hoy y el modelo propio: opciones de campeón,
          de copa continental y de descenso. Son estimaciones, no certezas.
        </p>
      </div>

      {!conAcceso && (
        <div role="note" className="rounded-xl border border-border p-4 text-sm">
          <p className="font-medium">El simulador es de los planes pro y max</p>
          <p className="mt-1 text-text-muted">
            {username ? `Tu plan es ${(plan ?? "free").toUpperCase()}.` : "Inicia sesión con una cuenta de plan pro o max."}
          </p>
          {!username && <Link to="/entrar" className="btn btn-primary mt-3 inline-flex">Entrar</Link>}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={ligaSlug}
          onChange={(e) => setLigaSlug(e.target.value)}
          aria-label="Liga a simular"
          className="field !w-auto"
        >
          {(ligas.length > 0 ? ligas : [{ slug: "premier", nombre: "Premier League", disponible: true }]).map((l) => (
            <option key={l.slug} value={l.slug}>{l.nombre}</option>
          ))}
        </select>
        <button
          onClick={() => void simular()}
          disabled={cargando || !conAcceso}
          title={conAcceso ? undefined : "Solo planes pro y max"}
          className="btn btn-primary"
        >
          {cargando ? "Simulando…" : "Simular temporada"}
        </button>
      </div>

      <PuntosDeLaLiga key={ligaSlug} slug={ligaSlug} />

      {error && <p role="alert" className="rounded-lg border border-conf-baja/50 p-3 text-sm text-conf-baja">{error}</p>}

      {resultado?.datos_hasta && (
        <p className="text-xs text-text-muted">
          {resultado.n_simulaciones?.toLocaleString("es-CL")} simulaciones · {resultado.partidos_jugados} partidos jugados · {resultado.partidos_pendientes} por jugar · datos hasta {resultado.datos_hasta}
        </p>
      )}

      {equipos.length > 0 && (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-text-muted">
                <th className="px-4 py-3 font-medium">Equipo</th>
                <th className="px-4 py-3 font-medium">Pos. promedio</th>
                <th className="px-4 py-3 font-medium">Puntos (90 %)</th>
                <th className="px-4 py-3 font-medium">% Campeón</th>
                <th className="px-4 py-3 font-medium">% Copa</th>
                <th className="px-4 py-3 font-medium">% Descenso</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {equipos.map(([equipo, datos]) => (
                <tr key={equipo} className="border-b border-border last:border-0 hover:bg-surface">
                  <td className="px-4 py-2.5 font-sans font-medium">{equipo}</td>
                  <td className="px-4 py-2.5 text-text-muted">{datos.posicion_promedio}</td>
                  <td className="px-4 py-2.5 text-text-muted">{datos.puntos ? `${Math.round(datos.puntos.p05)}–${Math.round(datos.puntos.p95)}` : "—"}</td>
                  <td className="px-4 py-2.5 text-conf-alta">{Math.round(datos.prob_campeon * 100)}%</td>
                  <td className="px-4 py-2.5 text-accent">{Math.round(datos.prob_copa * 100)}%</td>
                  <td className="px-4 py-2.5 text-conf-baja">{Math.round(datos.prob_descenso * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {resultado?.aviso && <p className="text-xs text-text-dim">{resultado.aviso}</p>}
    </div>
  );
}
