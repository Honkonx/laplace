import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, obtenerMemoriaEquipo, type MemoriaEquipo } from "@/lib/api";

function Dato({ titulo, valor, nota }: { titulo: string; valor: string; nota: string }) {
  return (
    <div className="panel flex flex-col gap-1 p-4">
      <small className="text-xs font-medium text-text-muted">{titulo}</small>
      <b className="num text-2xl font-bold leading-none">{valor}</b>
      <span className="text-xs text-text-dim">{nota}</span>
    </div>
  );
}

/** Lo que el modelo sabe de un equipo (su memoria): rating, goles a favor y en contra, forma y cuántos partidos respaldan la cifra. */
export function Equipo() {
  const { codigo = "", equipo = "" } = useParams();
  const [m, setM] = useState<MemoriaEquipo | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cargar = () => {
    setError(null); setM(null);
    obtenerMemoriaEquipo(codigo, equipo).then(setM).catch((e: unknown) => setError(e instanceof ApiError && e.status === 404 ? "El modelo no conoce a ese equipo todavía." : "No se pudo cargar. Revisa tu conexión."));
  };
  useEffect(cargar, [codigo, equipo]);   // eslint-disable-line react-hooks/exhaustive-deps

  if (error) {
    return (
      <div role="alert" className="panel space-y-3 p-8 text-center">
        <p className="text-sm text-conf-baja">{error}</p>
        <div className="flex justify-center gap-2"><button type="button" className="btn" onClick={cargar}>Reintentar</button><Link to="/ligas" className="btn">Ver ligas</Link></div>
      </div>
    );
  }
  if (!m) return <p className="text-sm text-text-muted">Cargando equipo…</p>;
  return (
    <div className="space-y-5">
      <header>
        <h1 className="text-2xl md:text-3xl">{m.equipo}</h1>
        <p className="text-sm text-text-muted">Memoria del modelo · {m.partidos} partidos{m.fiabilidad === "baja" ? " · fiabilidad baja (pocos partidos)" : ""}</p>
      </header>
      {m.fiabilidad === "baja" && <p className="rounded-[var(--t-radius-s)] border border-conf-media/50 bg-conf-media/10 p-3 text-sm">Con tan pocos partidos, estas cifras son solo referencia.</p>}
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Lo que sabe el modelo">
        <Dato titulo="Rating (Elo)" valor={String(m.rating_elo)} nota="más alto = más fuerte" />
        <Dato titulo="Goles a favor" valor={m.goles_a_favor.toFixed(2)} nota={`media de la liga ${m.media_liga.goles_local.toFixed(2)} (local)`} />
        <Dato titulo="Goles en contra" valor={m.goles_en_contra.toFixed(2)} nota={`media de la liga ${m.media_liga.goles_visitante.toFixed(2)} (visita)`} />
        <Dato titulo="Forma" valor={m.forma_puntos_por_partido.toFixed(2)} nota="puntos por partido recientes" />
      </section>
      <p className="text-xs text-text-dim">Fuente: {m.fuente}{m.actualizado_en ? ` · actualizado ${m.actualizado_en.slice(0, 16).replace("T", " ")}` : ""}</p>
      <Link to="/ligas" className="btn">‹ Ligas</Link>
    </div>
  );
}
