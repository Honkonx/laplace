import { nivelDeMuestra, SIMBOLO_MUESTRA, TEXTO_MUESTRA } from "@/lib/muestra";

/** Cuánta evidencia tiene el modelo en esta liga. El nivel va siempre en texto y símbolo, nunca solo en color. */
export function InsigniaMuestra({ n, mostrarN = true }: { n?: number | null; mostrarN?: boolean }) {
  const nivel = nivelDeMuestra(n);
  return (
    <span className="insignia-muestra" data-nivel={nivel} title={n ? `${n} pronósticos verificados` : "Todavía no hay pronósticos verificados de esta liga"}>
      <i aria-hidden="true">{SIMBOLO_MUESTRA[nivel]}</i>
      {TEXTO_MUESTRA[nivel]}
      {mostrarN && n ? <small className="num"> n={n}</small> : null}
    </span>
  );
}
