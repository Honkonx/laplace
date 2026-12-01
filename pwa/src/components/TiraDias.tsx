import { etiquetaLarga, type DiaTira } from "@/lib/dias";

interface Props {
  dias: DiaTira[];
  /** Día elegido (AAAA-MM-DD). */
  activo: string;
  onElegir: (iso: string) => void;
  /** Partidos por día (clave AAAA-MM-DD); si falta, se muestra sin número. */
  conteo?: Record<string, number>;
}

/** Los próximos días en una tira que se desplaza: se elige uno y la pantalla muestra sus partidos. */
export function TiraDias({ dias, activo, onElegir, conteo = {} }: Props) {
  return (
    <div role="group" aria-label="Elegir día" className="tira-dias">
      {dias.map((d) => {
        const n = conteo[d.iso];
        return (
          <button
            key={d.iso} type="button" className="dia-chip" aria-pressed={activo === d.iso}
            aria-label={`${etiquetaLarga(d.iso)}${n ? `, ${n} ${n === 1 ? "partido" : "partidos"}` : ""}`}
            onClick={() => onElegir(d.iso)}
          >
            <span className="dia-sigla">{d.etiqueta}</span>
            <b className="dia-num">{d.numero}</b>
            <span className="dia-mes">{d.mes}</span>
            {n ? <i className="dia-cuenta" aria-hidden="true">{n}</i> : null}
          </button>
        );
      })}
    </div>
  );
}
