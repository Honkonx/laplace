import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, ligasSimulables, type LigaSimulable } from "@/lib/api";

const sinTildes = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Ligas con modelo propio, con la temporada en curso y hasta cuándo llegan los datos. Cada una abre su tabla y sus equipos. */
export function Ligas() {
  const [ligas, setLigas] = useState<LigaSimulable[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");

  const cargar = () => {
    setError(null);
    ligasSimulables().then((r) => setLigas(r.ligas)).catch((e: unknown) => setError(e instanceof ApiError ? e.message : "No se pudo cargar. Revisa tu conexión."));
  };
  useEffect(cargar, []);

  const lista = (ligas ?? []).filter((l) => !q || sinTildes(l.nombre).includes(sinTildes(q)));
  return (
    <div className="space-y-5">
      <h1 className="sr-only">Ligas</h1>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-56 flex-1 flex-col gap-1 text-xs font-medium text-text-muted">
          <span className="sr-only">Buscar liga</span>
          <input className="field" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar liga" />
        </label>
        <p className="text-sm text-text-muted">{ligas ? `${lista.length} de ${ligas.length} ligas` : ""}</p>
      </div>
      {error ? (
        <div role="alert" className="panel space-y-3 p-6 text-center">
          <p className="text-sm text-conf-baja">{error}</p>
          <button type="button" className="btn" onClick={cargar}>Reintentar</button>
        </div>
      ) : ligas === null ? (
        <p className="text-sm text-text-muted">Cargando ligas…</p>
      ) : lista.length === 0 ? (
        <div className="panel space-y-3 p-8 text-center">
          <p className="text-text-muted">Ninguna liga coincide con tu búsqueda.</p>
          <button type="button" className="btn" onClick={() => setQ("")}>Quitar el filtro</button>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {lista.map((l) => (
            <Link key={l.slug} to={`/liga/${l.slug}`} className="panel tarjeta flex flex-col gap-2 p-5 no-underline">
              <h2 className="text-lg">{l.nombre}</h2>
              <p className="text-sm text-text-muted">{l.disponible ? `Temporada ${l.temporada ?? "en curso"}` : "Sin datos suficientes todavía"}</p>
              {l.disponible && (
                <p className="text-xs text-text-dim">
                  Datos hasta {l.datos_hasta ?? "—"} · {l.partidos_pendientes ?? 0} partidos por jugar
                </p>
              )}
              <span className="mt-1 text-xs font-semibold text-accent">Ver tabla y equipos →</span>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
