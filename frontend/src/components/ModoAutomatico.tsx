import { useCallback, useEffect, useState } from "react";
import { fijarAutomatico, obtenerAutomatico, type Automatico } from "@/lib/api";
import { describirError } from "@/lib/errores";

function cuando(iso: string | null): string {
  if (!iso) return "—";
  const t = Date.parse(iso.includes("T") || iso.endsWith("Z") ? iso : `${iso.replace(" ", "T")}Z`);
  return Number.isNaN(t) ? iso : new Date(t).toLocaleString("es-CL", { dateStyle: "short", timeStyle: "short" });
}

function edad(min: number | null): string {
  if (min == null) return "sin registro";
  if (min < 60) return `hace ${min} min`;
  if (min < 2880) return `hace ${Math.round(min / 60)} h`;
  return `hace ${Math.round(min / 1440)} días`;
}

const ESTADO_CICLO: Record<string, string> = { ok: "salió bien", parcial: "vio problemas", fallo: "falló" };

/** Interruptor maestro del sistema automático (solo administradores): activo = Laplace ve partidos, pronostica, verifica y aprende solo; en pausa = se detienen los trabajos programados y la vigilancia sigue. */
export function ModoAutomatico() {
  const [d, setD] = useState<Automatico | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmando, setConfirmando] = useState(false);
  const [ocupado, setOcupado] = useState(false);

  const cargar = useCallback(() => {
    obtenerAutomatico().then((r) => { setD(r); setError(null); }).catch((e: unknown) => setError(describirError(e).detalle));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const cambiar = async (activo: boolean) => {
    setOcupado(true);
    try { setD(await fijarAutomatico(activo)); setError(null); }
    catch (e) { setError(describirError(e).detalle); }
    finally { setOcupado(false); setConfirmando(false); }
  };

  if (error && !d) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!d) return <p className="text-sm text-text-muted">Cargando modo automático…</p>;
  return (
    <section aria-labelledby="h-auto" className="panel space-y-4 p-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 id="h-auto" className="text-lg">Modo automático</h2>
          <p className={`mt-1 text-sm ${d.activo ? "text-text-muted" : "text-conf-media"}`}>
            {d.activo ? "Activo: ve ligas y partidos, pronostica, guarda, verifica y aprende solo." : `En pausa desde ${cuando(d.cambiado_en)} por ${d.cambiado_por ?? "un administrador"}.`}
          </p>
        </div>
        <button
          type="button" role="switch" aria-checked={d.activo} aria-label="Modo automático" data-en-vivo={d.activo} disabled={ocupado}
          onClick={() => (d.activo ? setConfirmando(true) : void cambiar(true))}
          className={`relative h-8 w-14 shrink-0 rounded-full border border-border transition-colors ${d.activo ? "bg-conf-alta" : "bg-surface"}`}
        >
          <span className={`absolute top-1 h-6 w-6 rounded-full bg-white transition-all ${d.activo ? "left-7" : "left-1"}`} />
        </button>
      </div>
      {confirmando && (
        <div role="alertdialog" aria-label="Confirmar pausa" className="rounded-lg border border-border p-3 text-sm">
          <p>¿Pausar? Se detienen los trabajos programados; no se borra nada y la vigilancia sigue.</p>
          <div className="mt-2 flex gap-2">
            <button type="button" onClick={() => void cambiar(false)} disabled={ocupado} className="min-h-11 rounded-lg border border-border px-3">Sí, pausar</button>
            <button type="button" onClick={() => setConfirmando(false)} className="min-h-11 rounded-lg px-3 text-text-muted">Cancelar</button>
          </div>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-conf-baja">{error}</p>}
      <ol className="grid gap-2 sm:grid-cols-2">
        {d.etapas.map((e) => (
          <li key={e.codigo} className="rounded-lg border border-border p-3 text-sm">
            <p className="font-medium">{e.titulo} <span className={e.atrasada ? "text-conf-media" : "text-conf-alta"}>· {d.activo ? (e.atrasada ? "atrasada" : "al día") : "detenida"}</span></p>
            <ul className="mt-1 space-y-0.5 text-xs text-text-muted">
              {e.trabajos.map((t) => <li key={t.nombre}>{t.nombre.replaceAll("_", " ")}: {t.estado === "nunca" ? "nunca corrió" : edad(t.edad_minutos)}</li>)}
            </ul>
          </li>
        ))}
      </ol>
      {d.ciclo && (
        <div className="rounded-lg border border-border p-3 text-sm" aria-label="Último ciclo del agente">
          <p className="font-medium">Último ciclo del agente: {cuando(d.ciclo.en)} · <span className={d.ciclo.estado === "ok" ? "text-conf-alta" : d.ciclo.estado === "fallo" ? "text-conf-baja" : "text-conf-media"}>{ESTADO_CICLO[d.ciclo.estado] ?? d.ciclo.estado}</span></p>
          {d.ciclo.problemas.length > 0 && <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-text-muted">{d.ciclo.problemas.map((x) => <li key={x}>{x}</li>)}</ul>}
        </div>
      )}
      <p className="text-sm text-text-muted">Últimas 24 h: {d.guardado.pronosticos_24h} pronósticos guardados · {d.guardado.verificados_24h} verificados · {d.guardado.en_cola} en cola.</p>
    </section>
  );
}
