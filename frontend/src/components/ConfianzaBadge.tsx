import { CONFIANZA_DEFINICION, type NivelConfianza } from "@/lib/prediccion";

const ESTILOS: Record<NivelConfianza, { clase: string; etiqueta: string }> = {
  ALTA: { clase: "text-conf-alta", etiqueta: "Confianza alta" },
  MEDIA: { clase: "text-conf-media", etiqueta: "Confianza media" },
  BAJA: { clase: "text-conf-baja", etiqueta: "Confianza baja" },
};

/** Etiqueta con la definición exacta de la banda al pasar el cursor o enfocar; con `score`, también el puntaje (0 a 100). */
export function ConfianzaBadge({ nivel, score }: { nivel: string; score?: number }) {
  const clave: NivelConfianza = nivel === "ALTA" || nivel === "MEDIA" ? nivel : "BAJA";
  const estilo = ESTILOS[clave];
  return (
    <span className={`chip font-medium ${estilo.clase}`} title={CONFIANZA_DEFINICION[clave]}>
      {estilo.etiqueta}
      {score !== undefined && <span className="num text-text-dim">{score}/100</span>}
    </span>
  );
}
