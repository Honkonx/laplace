/* Fechas de la tira de días. Se trabaja con la fecha LOCAL (no UTC): de noche en Chile toISOString() ya devuelve el día siguiente. */
const DIAS_CORTOS = ["DOM", "LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB"];
const MESES_CORTOS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"];

export function isoLocal(fecha: Date): string {
  return `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, "0")}-${String(fecha.getDate()).padStart(2, "0")}`;
}

/** AAAA-MM-DD → Date a mediodía local (evita saltos de día por el horario de verano). */
export function fechaDeIso(iso: string): Date {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(a, (m ?? 1) - 1, d ?? 1, 12);
}

export function sumarDias(iso: string, n: number): string {
  const f = fechaDeIso(iso);
  f.setDate(f.getDate() + n);
  return isoLocal(f);
}

export interface DiaTira { iso: string; etiqueta: string; numero: number; mes: string; esHoy: boolean }

/** Los `cantidad` días desde `desde` (por omisión hoy): «HOY», «MAÑANA» y después la sigla del día de la semana. */
export function diasDeLaTira(cantidad = 10, desde: Date = new Date()): DiaTira[] {
  const base = isoLocal(desde);
  return Array.from({ length: cantidad }, (_, i) => {
    const iso = sumarDias(base, i);
    const f = fechaDeIso(iso);
    return { iso, etiqueta: i === 0 ? "HOY" : i === 1 ? "MAÑANA" : (DIAS_CORTOS[f.getDay()] as string), numero: f.getDate(), mes: MESES_CORTOS[f.getMonth()] as string, esHoy: i === 0 };
  });
}

/** Etiqueta completa para lectores de pantalla: «jueves 19 de noviembre». */
export function etiquetaLarga(iso: string): string {
  return new Intl.DateTimeFormat("es", { weekday: "long", day: "numeric", month: "long" }).format(fechaDeIso(iso));
}
