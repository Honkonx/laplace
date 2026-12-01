/* Cuánta evidencia tiene el modelo en una liga: el tamaño de la muestra de pronósticos verificados.
   Umbrales del proyecto (evidencia-historica-antes-de-promover): menos de 50 es exploratoria y desde 200 es amplia. */
export type NivelMuestra = "amplia" | "moderada" | "pequena" | "sin";

export const UMBRAL_AMPLIA = 200;
export const UMBRAL_MODERADA = 50;

export function nivelDeMuestra(n: number | null | undefined): NivelMuestra {
  if (n == null || n <= 0) return "sin";
  if (n >= UMBRAL_AMPLIA) return "amplia";
  if (n >= UMBRAL_MODERADA) return "moderada";
  return "pequena";
}

export const TEXTO_MUESTRA: Record<NivelMuestra, string> = { amplia: "Muestra amplia", moderada: "Muestra moderada", pequena: "Muestra pequeña", sin: "Sin muestra" };
export const SIMBOLO_MUESTRA: Record<NivelMuestra, string> = { amplia: "●", moderada: "◐", pequena: "○", sin: "–" };
