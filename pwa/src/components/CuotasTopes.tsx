import { useCallback, useEffect, useState } from "react";
import { fijarCuota, obtenerCuotas, type Cuotas, type TopeCuota } from "@/lib/api";
import { describirError } from "@/lib/errores";

const UNIDAD: Record<string, string> = { peticiones: "peticiones", partidos: "partidos", hipotesis: "hipótesis", fechas: "fechas" };
const PERIODO: Record<string, string> = { dia: "al día", corrida: "por corrida", ciclo: "por ciclo" };

function vigente(t: TopeCuota): string {
  return t.vigente == null ? "Sin límite" : `${t.vigente} ${UNIDAD[t.unidad] ?? t.unidad} ${PERIODO[t.periodo] ?? t.periodo}`;
}

function gastado(t: TopeCuota): string {
  if (!t.hoy) return "—";
  const tope = t.vigente == null ? "sin límite" : String(t.vigente);
  const resto = t.hoy.restante_fuente != null ? ` · a la fuente le quedan ${t.hoy.restante_fuente}` : "";
  return `Hoy ${t.hoy.gastado} de ${tope}${resto}`;
}

/** Pasa de lo que la fuente dice que le queda: un tope mayor no se va a poder cumplir. */
function superaLoQueQueda(t: TopeCuota, valor: number): boolean {
  const restante = Number(t.hoy?.restante_fuente);
  return Number.isFinite(restante) && t.hoy?.restante_fuente != null && valor > restante;
}

/** Cuotas y topes (solo administradores): cuánto puede gastar el sistema de cada fuente. Muchos planes son mensuales y no cobran por consumo, así que se puede subir el tope o dejarlo sin límite. */
export function CuotasTopes() {
  const [datos, setDatos] = useState<Cuotas | null>(null);
  const [error, aviso] = useState<string | null>(null);
  const [editando, setEditando] = useState<string | null>(null);
  const [otro, setOtro] = useState("");
  const [confirmando, setConfirmando] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const cargar = useCallback(() => {
    obtenerCuotas().then((r) => { setDatos(r); aviso(null); }).catch((e: unknown) => aviso(describirError(e).detalle));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const guardar = async (clave: string, modo: "limite" | "sin_limite" | "defecto", valor?: number, confirmar = false) => {
    setOcupado(true);
    try { setDatos(await fijarCuota(clave, modo, valor, confirmar)); aviso(null); setEditando(null); setConfirmando(null); setOtro(""); }
    catch (e) { aviso(describirError(e).detalle); }
    finally { setOcupado(false); }
  };

  if (error && !datos) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!datos) return <p className="text-sm text-text-muted">Cargando cuotas y topes…</p>;
  const pideConfirmar = datos.topes.find((t) => t.clave === confirmando);
  return (
    <section aria-labelledby="h-cuotas" className="panel space-y-3 p-4">
      <div>
        <h2 id="h-cuotas" className="text-lg">Cuotas y topes</h2>
        <p className="mt-1 text-sm text-text-muted">Cuánto puede gastar el sistema de cada fuente. Cámbialo si tu plan es mensual y no cobra por consumo.</p>
      </div>
      {error && <p role="alert" className="text-sm text-conf-baja">{error}</p>}
      <ul className="space-y-2">
        {datos.topes.map((t) => (
          <li key={t.clave} className="rounded-lg border border-border p-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-medium">{t.nombre} <span className="text-xs font-normal text-text-muted">· {t.fuente}</span></p>
                <p className="text-xs text-text-muted">{vigente(t)}{t.modo === "defecto" ? " (por defecto)" : ""} · {gastado(t)}</p>
              </div>
              <button type="button" aria-label={`Cambiar tope: ${t.nombre}`} onClick={() => { setEditando(editando === t.clave ? null : t.clave); setOtro(""); }} className="min-h-11 rounded-lg border border-border px-3">Cambiar</button>
            </div>
            {editando === t.clave && (
              <div className="mt-3 space-y-2" role="group" aria-label={`Nuevo tope: ${t.nombre}`}>
                <div className="flex flex-wrap gap-2">
                  {datos.ejemplos.map((n) => (
                    <button key={n} type="button" disabled={ocupado} onClick={() => void guardar(t.clave, "limite", n)} className="min-h-11 min-w-11 rounded-lg border border-border px-3">{n}</button>
                  ))}
                  <input type="number" min={0} inputMode="numeric" aria-label="Otro valor" value={otro} onChange={(e) => setOtro(e.target.value)} className="min-h-11 w-24 rounded-lg border border-border bg-transparent px-2" />
                  <button type="button" disabled={ocupado || otro === "" || Number(otro) < 0} onClick={() => void guardar(t.clave, "limite", Number(otro))} className="min-h-11 rounded-lg border border-border px-3">Guardar</button>
                </div>
                {otro !== "" && superaLoQueQueda(t, Number(otro)) && <p role="status" className="text-xs text-conf-media">Es más de lo que le queda a la fuente ({t.hoy?.restante_fuente}): no se va a poder cumplir.</p>}
                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={ocupado} onClick={() => setConfirmando(t.clave)} className="min-h-11 rounded-lg border border-border px-3">Sin límite</button>
                  <button type="button" disabled={ocupado || t.modo === "defecto"} onClick={() => void guardar(t.clave, "defecto")} className="min-h-11 rounded-lg px-3 text-text-muted">Volver al valor por defecto ({t.defecto})</button>
                  <button type="button" onClick={() => setEditando(null)} className="min-h-11 rounded-lg px-3 text-text-muted">Cancelar</button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
      {pideConfirmar && (
        <div role="alertdialog" aria-label="Confirmar sin límite" className="rounded-lg border border-border p-3 text-sm">
          <p>{datos.confirmacion_sin_limite}</p>
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={ocupado} onClick={() => void guardar(pideConfirmar.clave, "sin_limite", undefined, true)} className="min-h-11 rounded-lg border border-border px-3">Sí, sin límite</button>
            <button type="button" onClick={() => setConfirmando(null)} className="min-h-11 rounded-lg px-3 text-text-muted">Cancelar</button>
          </div>
        </div>
      )}
    </section>
  );
}
