import { useEffect, useMemo, useState } from "react";
import { obtenerAciertosPorDia, type AciertosPorDia } from "@/lib/api";
import { fechaDeIso, isoLocal, sumarDias } from "@/lib/dias";

const SEMANA = ["L", "M", "M", "J", "V", "S", "D"];

interface Celda { iso: string; numero: number; n: number; aciertos: number }

/** Lunes = 0 … domingo = 6. */
function diaSemana(iso: string): number {
  return (fechaDeIso(iso).getDay() + 6) % 7;
}

/** Calendario de aciertos por día (en vivo): cada día muestra «aciertos/total» y un símbolo (▲ la mitad o más, ▼ menos de la mitad); el color nunca es el único portador. Solo conteos agregados. */
export function CalendarioAciertos({ dias = 30 }: { dias?: number }) {
  const [datos, setDatos] = useState<AciertosPorDia | null>(null);
  const [fallo, setFallo] = useState(false);
  useEffect(() => {
    let vivo = true;
    obtenerAciertosPorDia(dias).then((r) => { if (vivo) setDatos(r); }).catch(() => { if (vivo) setFallo(true); });
    return () => { vivo = false; };
  }, [dias]);

  const { celdas, relleno, hoy, total, aciertos } = useMemo(() => {
    const fin = datos?.hasta ?? isoLocal(new Date());
    const inicio = datos?.desde ?? sumarDias(fin, -(dias - 1));
    const por = new Map((datos?.dias ?? []).map((d) => [d.fecha, d]));
    const lista: Celda[] = [];
    for (let iso = inicio; iso <= fin; iso = sumarDias(iso, 1)) {
      const d = por.get(iso);
      lista.push({ iso, numero: fechaDeIso(iso).getDate(), n: d?.n ?? 0, aciertos: d?.aciertos ?? 0 });
    }
    return { celdas: lista, relleno: diaSemana(inicio), hoy: isoLocal(new Date()), total: lista.reduce((s, c) => s + c.n, 0), aciertos: lista.reduce((s, c) => s + c.aciertos, 0) };
  }, [datos, dias]);

  if (fallo) return <p className="text-sm text-text-muted">No se pudo cargar el calendario de aciertos.</p>;
  if (datos && !datos.disponible) return <p className="text-sm text-text-muted">{datos.motivo ?? "Todavía no hay aciertos verificados que mostrar."}</p>;

  return (
    <div className="calendario-aciertos">
      <div className="cal-semana" aria-hidden="true">{SEMANA.map((d, i) => <span key={i}>{d}</span>)}</div>
      <ol className="cal-rejilla" aria-label={`Aciertos de los últimos ${dias} días`}>
        {Array.from({ length: relleno }, (_, i) => <li key={`v${i}`} className="cal-dia cal-vacio" aria-hidden="true" />)}
        {celdas.map((c, i) => {
          const ok = c.n > 0 && c.aciertos * 2 >= c.n;
          const estado = c.n === 0 ? "sin" : ok ? "ok" : "mal";
          return (
            <li
              key={c.iso} className={`cal-dia cal-${estado} ${c.iso === hoy ? "cal-hoy" : ""}`} style={{ animationDelay: `${i * 14}ms` }}
              aria-label={c.n ? `${c.numero}: ${c.aciertos} aciertos de ${c.n}` : `${c.numero}: sin pronósticos verificados`}
            >
              <span className="cal-num">{c.numero}</span>
              {c.n > 0 && <b className="num">{c.aciertos}/{c.n}</b>}
              {c.n > 0 && <i aria-hidden="true">{ok ? "▲" : "▼"}</i>}
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-xs text-text-muted">
        {total ? `${aciertos} aciertos de ${total} pronósticos verificados (${Math.round((aciertos / total) * 100)} %). ` : ""}
        Cada día muestra aciertos/total; ▲ marca la mitad o más y ▼ menos de la mitad. Con pocos partidos un día no es una tendencia.
      </p>
    </div>
  );
}
