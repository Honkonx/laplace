import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, obtenerLecturas, type Lado, type Lectura, type LecturasDePartido } from "@/lib/api";
import { formatearInicio } from "@/lib/hora";

const ETIQUETA: Record<Lado, string> = { local: "Local", empate: "Empate", visitante: "Visitante" };
const GRUPOS: { tipo: Lectura["tipo"]; titulo: string }[] = [
  { tipo: "modelo", titulo: "Modelo" }, { tipo: "bot", titulo: "Bot" }, { tipo: "ia", titulo: "IA" }, { tipo: "referencia", titulo: "Referencias de terceros" },
];
const pct = (x: number) => `${Math.round(x * 100)} %`;

function Probabilidades({ p, real }: { p: NonNullable<Lectura["probabilidades"]>; real: Lado | null }) {
  return (
    <div className="space-y-1.5" role="group" aria-label="Probabilidades">
      {(["local", "empate", "visitante"] as Lado[]).map((k) => (
        <div key={k} className="grid grid-cols-[5.5rem_1fr_3rem] items-center gap-2 text-xs">
          <span className={real === k ? "font-bold text-conf-alta" : "text-text-muted"}>{ETIQUETA[k]}{real === k ? " ✓" : ""}</span>
          <span className="h-2 overflow-hidden rounded-full bg-surface-light"><i className={`block h-full rounded-full ${real === k ? "bg-conf-alta" : "bg-accent"}`} style={{ width: `${Math.round(p[k] * 100)}%` }} /></span>
          <b className="num text-right">{pct(p[k])}</b>
        </div>
      ))}
    </div>
  );
}

function TarjetaLectura({ l, real }: { l: Lectura; real: Lado | null }) {
  return (
    <article className="panel space-y-3 p-4" aria-label={l.nombre}>
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-semibold">{l.nombre}</h3>
        {l.motor_anterior
          ? <span className="chip text-conf-media" title="Se guardó con una versión anterior del motor, corregida después: no cuenta como evidencia">Motor anterior</span>
          : l.acerto !== null && <span className={`chip ${l.acerto ? "text-conf-alta" : "text-conf-baja"}`}>{l.acerto ? "Acertó" : "Falló"}</span>}
      </div>
      {l.probabilidades ? <Probabilidades p={l.probabilidades} real={real} /> : <p className="text-xs text-text-muted">Esta lectura no da probabilidades: es una hipótesis.</p>}
      <p className="text-xs text-text-muted">
        {l.pick ? <>Se inclina por <b className="text-text">{ETIQUETA[l.pick]}</b></> : "Sin inclinación clara"}
        {l.goles_esperados && <> · goles esperados {l.goles_esperados.local.toFixed(1)} a {l.goles_esperados.visitante.toFixed(1)}</>}
      </p>
    </article>
  );
}

/** Un partido con todo lo que se guardó de él antes de jugarse (modelo, bot, IA y referencias) y, si ya terminó, cómo le fue a cada lectura contra el resultado real. */
export function Partido() {
  const { id = "" } = useParams();
  const [d, setD] = useState<LecturasDePartido | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargar = () => {
    setError(null); setD(null);
    obtenerLecturas(id).then(setD).catch((e: unknown) => setError(e instanceof ApiError && e.status === 404 ? "Ese partido no existe." : "No se pudo cargar. Revisa tu conexión e inténtalo de nuevo."));
  };
  useEffect(cargar, [id]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (error) {
    return (
      <div role="alert" className="panel space-y-3 p-8 text-center">
        <p className="text-sm text-conf-baja">{error}</p>
        <div className="flex justify-center gap-2"><button type="button" className="btn" onClick={cargar}>Reintentar</button><Link to="/partidos" className="btn">Ver partidos</Link></div>
      </div>
    );
  }
  if (!d) return <p className="text-sm text-text-muted">Cargando partido…</p>;
  const { partido: p } = d;
  const validas = d.lecturas.filter((l) => !l.motor_anterior);   // lo del motor anterior se muestra pero no cuenta
  const aciertos = validas.filter((l) => l.acerto === true).length;
  const evaluadas = validas.filter((l) => l.acerto !== null).length;
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <p className="text-xs text-text-muted">{p.liga ?? "Liga sin nombre"} · {formatearInicio(p.inicio_utc, "hora por confirmar")}</p>
        <h1 className="text-2xl md:text-3xl">{p.local} <span className="text-text-dim">vs</span> {p.visitante}</h1>
        {p.goles && <p className="num text-lg font-bold" aria-label="Resultado">{p.goles.local} - {p.goles.visitante} <span className="text-sm font-normal text-text-muted">· ganó {d.resultado === "empate" ? "nadie (empate)" : d.resultado === "local" ? p.local : p.visitante}</span></p>}
      </header>

      {d.lecturas.length === 0 ? (
        <div className="panel space-y-2 p-6">
          {d.guardadas > 0 ? (
            <>
              <p className="font-medium">Hay {d.guardadas} {d.guardadas === 1 ? "lectura guardada" : "lecturas guardadas"} de este partido.</p>
              <p className="text-sm text-text-muted">Se muestran cuando el partido termina, para compararlas con el resultado. Para ver el pronóstico antes, pídelo desde <Link to="/partidos">Partidos</Link>.</p>
            </>
          ) : (
            <>
              <p className="font-medium">Todavía no hay lecturas guardadas de este partido.</p>
              <p className="text-sm text-text-muted">Se guardan solas antes de que se juegue. <Link to="/partidos">Volver a partidos</Link></p>
            </>
          )}
        </div>
      ) : (
        <>
          {evaluadas > 0 && <p className="text-sm text-text-muted">{aciertos} de {evaluadas} lecturas acertaron el resultado.</p>}
          {GRUPOS.map(({ tipo, titulo }) => {
            const del = d.lecturas.filter((l) => l.tipo === tipo);
            return del.length === 0 ? null : (
              <section key={tipo} aria-label={titulo} className="space-y-3">
                <h2 className="text-base">{titulo}</h2>
                <div className="grid gap-3 md:grid-cols-2">{del.map((l) => <TarjetaLectura key={l.codigo} l={l} real={d.resultado} />)}</div>
              </section>
            );
          })}
        </>
      )}
      <p className="text-xs text-text-dim">{d.nota}</p>
    </div>
  );
}
