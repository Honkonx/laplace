import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { obtenerAutomatico, type CicloAgente } from "@/lib/api";
import { formatearInicio } from "@/lib/hora";

type Resultado = Record<string, unknown>;
interface Etapa { codigo: string; titulo: string; quien: string; resumen: (r: Resultado) => string }

const num = (r: Resultado, k: string) => (typeof r[k] === "number" ? (r[k] as number) : 0);
const ETAPAS: Etapa[] = [
  { codigo: "descubrir", titulo: "Descubrir partidos", quien: "Bot", resumen: (r) => `${num(r, "partidos")} partidos conocidos en ${num(r, "ligas")} ligas${r.sin_partidos_manana ? " · faltan los de mañana" : ""}` },
  { codigo: "pronosticar", titulo: "Pronosticar y guardar", quien: "Bot y modelo", resumen: (r) => `${num(r, "registrados")} pronósticos nuevos guardados` },
  { codigo: "analizar_ia", titulo: "Contrastar con la IA", quien: "IA por API", resumen: (r) => `${num(r, "generadas")} hipótesis guardadas${num(r, "errores") ? ` · ${num(r, "errores")} sin respuesta` : ""}` },
  { codigo: "verificar", titulo: "Comparar con el resultado", quien: "Bot y fuentes", resumen: (r) => `${num(r, "final")} resultados verificados${num(r, "atrasadas") ? ` · ${num(r, "atrasadas")} atrasados` : ""}` },
  { codigo: "seguir", titulo: "Seguir equipos y ligas", quien: "Modelo", resumen: (r) => (r.reconstruido ? "estado por equipo reconstruido" : typeof r.motivo === "string" ? `omitida: ${r.motivo}` : "sin cambios") },
];
const ESTADO: Record<CicloAgente["estado"], { texto: string; clase: string }> = {
  ok: { texto: "Todo bien", clase: "text-conf-alta" }, parcial: { texto: "Con avisos", clase: "text-conf-media" }, fallo: { texto: "Con fallos", clase: "text-conf-baja" },
};

/** Qué delegó el agente en el último ciclo y a quién, etapa por etapa, con lo que produjo cada una (solo administradores). */
export function Orquestacion() {
  const [ciclo, setCiclo] = useState<CicloAgente | null | undefined>(undefined);   // undefined = cargando; null = nunca corrió o no se pudo leer
  const [fallo, setFallo] = useState(false);

  useEffect(() => {
    obtenerAutomatico().then((a) => setCiclo(a.ciclo ?? null)).catch(() => { setFallo(true); setCiclo(null); });
  }, []);

  return (
    <section className="panel space-y-4 p-5" aria-label="Orquestación del agente">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base">Qué delegó el agente en el último ciclo</h2>
        <Link to="/automatico" className="text-xs font-semibold text-accent">Ver el modo automático →</Link>
      </div>
      {ciclo === undefined ? (
        <p className="text-sm text-text-muted">Cargando el último ciclo…</p>
      ) : fallo ? (
        <p role="alert" className="text-sm text-conf-baja">No se pudo leer el ciclo del agente. Reintenta en un momento.</p>
      ) : ciclo === null ? (
        <p className="text-sm text-text-muted">El agente todavía no completó ningún ciclo. Corre solo cada 30 minutos mientras el modo automático esté activo.</p>
      ) : (
        <>
          <p className="text-xs text-text-muted"><b className={ESTADO[ciclo.estado].clase}>{ESTADO[ciclo.estado].texto}</b> · ciclo de {formatearInicio(ciclo.en, "hora desconocida")}</p>
          <ol className="space-y-2">
            {ETAPAS.map((e) => {
              const r = ciclo.etapas?.[e.codigo];
              const error = r && typeof r.error === "string" ? r.error : null;
              return (
                <li key={e.codigo} className="grid gap-1 rounded-[var(--t-radius)] border border-border p-3 text-sm sm:grid-cols-[11rem_7rem_1fr] sm:items-center sm:gap-3">
                  <span className="font-medium">{e.titulo}</span>
                  <span className="chip w-fit">{e.quien}</span>
                  <span className={error ? "text-conf-baja" : "text-text-muted"}>{!r ? "Sin datos en este ciclo" : error ? `Falló: ${error}` : e.resumen(r)}</span>
                </li>
              );
            })}
          </ol>
          {ciclo.problemas.length > 0 && (
            <ul className="space-y-1 text-xs text-conf-media" aria-label="Avisos del ciclo">{ciclo.problemas.map((p) => <li key={p}>• {p}</li>)}</ul>
          )}
        </>
      )}
      <p className="text-xs text-text-dim">La IA contrasta y explica; nunca produce las probabilidades. Cada etapa se guarda como tarea y se compara luego con el resultado real.</p>
    </section>
  );
}
