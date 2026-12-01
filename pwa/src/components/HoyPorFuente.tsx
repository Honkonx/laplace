import { useEffect, useState } from "react";
import { obtenerInformeDiario, type InformeDiario } from "@/lib/api";
import { describirError } from "@/lib/errores";

function nombre(i: InformeDiario, codigo: string): string {
  return i.fuentes[codigo]?.nombre ?? codigo;
}

/** Hoy, fuente por fuente (solo administradores): cuántos partidos pronosticó cada una, cuántos acertó del ganador y en qué se diferencian. Es la evaluación de fin de día, a la vista durante el día. */
export function HoyPorFuente() {
  const [i, setI] = useState<InformeDiario | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    void (async () => {
      try { setI((await obtenerInformeDiario()).informe); }
      catch (e) { setError(describirError(e).detalle); }
    })();
  }, []);

  if (error) return <p role="alert" className="text-sm text-conf-baja">{error}</p>;
  if (!i) return <p className="text-sm text-text-muted">Cargando la evaluación de hoy…</p>;
  const filas = Object.entries(i.fuentes);
  return (
    <section aria-labelledby="h-hoy" className="panel space-y-3 p-4">
      <div>
        <h2 id="h-hoy" className="text-lg">Hoy, fuente por fuente</h2>
        <p className="mt-1 text-sm text-text-muted">{i.partidos_con_pronostico === 0 ? "Todavía no hay pronósticos guardados hoy." : `${i.partidos_cerrados} partidos cerrados de ${i.partidos_con_pronostico} pronosticados (${i.partidos_pendientes} pendientes).`}</p>
      </div>
      {filas.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Pronósticos de hoy por fuente</caption>
            <thead className="text-xs text-text-muted"><tr><th scope="col" className="py-1 pr-3">Fuente</th><th scope="col" className="pr-3">Pronosticó</th><th scope="col" className="pr-3">Acertó el ganador</th><th scope="col">Log loss</th></tr></thead>
            <tbody>
              {filas.map(([codigo, f]) => (
                <tr key={codigo} className="border-t border-border">
                  <th scope="row" className="py-2 pr-3 font-medium">{f.nombre}</th>
                  <td className="pr-3">{f.cubiertos}{i.partidos_del_dia ? ` de ${i.partidos_del_dia}` : ""}</td>
                  <td className="pr-3">{f.cerrados ? `${f.aciertos} de ${f.cerrados}` : "sin cerrar"}</td>
                  <td>{f.log_loss ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {i.referencias.partidos_cerrados > 0 && (
        <p className="text-xs text-text-muted">Referencias del día: «siempre local» acertaría {i.referencias.siempre_local} de {i.referencias.partidos_cerrados}; la tasa base da un log loss de {i.referencias.log_loss_tasa_base}.</p>
      )}
      {i.acuerdos.filter((p) => p.difieren > 0).map((p) => (
        <p key={`${p.a}-${p.b}`} className="text-xs text-text-muted">{nombre(i, p.a)} y {nombre(i, p.b)} difieren en {p.difieren} de {p.en_comun}: acertó el primero {p.acierta_a}, el segundo {p.acierta_b}, ninguno {p.ninguno}.</p>
      ))}
      <p className="text-xs text-text-muted">{i.lectura}</p>
    </section>
  );
}
