/* La hora de un partido llega en UTC (ISO, a veces sin «Z»). Se muestra en hora de Chile con su zona real (con horario de verano), nunca con un desfase fijo. */
const ZONA = "America/Santiago";
const formato = new Intl.DateTimeFormat("es-CL", { timeZone: ZONA, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

export function formatearInicio(iso: string | null | undefined, vacio = "Hora por confirmar"): string {
  if (!iso) return vacio;
  const texto = /Z$|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`;
  const ms = Date.parse(texto);
  if (Number.isNaN(ms)) return iso;
  return formato.format(ms).replace(/\./g, "");
}

const formatoHora = new Intl.DateTimeFormat("es-CL", { timeZone: ZONA, hour: "2-digit", minute: "2-digit", hour12: false });

/** Solo la hora (HH:MM) en hora de Chile, para listas del día donde la fecha ya se sabe. */
export function formatearHora(iso: string | null | undefined, vacio = "—"): string {
  if (!iso) return vacio;
  const texto = /Z$|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`;
  const ms = Date.parse(texto);
  if (Number.isNaN(ms)) return iso;
  return formatoHora.format(ms);
}
