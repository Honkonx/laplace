import { useState } from "react";

interface Props {
  src?: string | null;
  nombre: string;
  /** Clases de tamaño, p. ej. "h-7 w-7" */
  tamano?: string;
}

/** Tono estable (0-359) a partir del nombre: el mismo equipo siempre tiene el mismo color de escudo. */
export function tonoDeNombre(nombre: string): number {
  let h = 0;
  for (const c of nombre) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}

/** Escudo o logo real que entrega la fuente; si falta o no carga, un escudo genérico con la inicial y un color propio del nombre (no copia ningún escudo oficial). */
export function Escudo({ src, nombre, tamano = "h-7 w-7" }: Props) {
  const [fallo, setFallo] = useState(false);
  if (src && !fallo) {
    return <img src={src} alt="" className={`${tamano} shrink-0 object-contain`} loading="lazy" onError={() => setFallo(true)} />;
  }
  const tono = tonoDeNombre(nombre);
  return (
    <svg aria-hidden="true" viewBox="0 0 24 28" className={`${tamano} shrink-0`} data-escudo="generico">
      <path d="M12 1 22 4.5v8.2c0 6.3-4.2 11.1-10 14.3C6.2 23.8 2 19 2 12.7V4.5z" fill={`hsl(${tono} 52% 34%)`} stroke={`hsl(${tono} 60% 62%)`} strokeWidth="1.4" />
      <text x="12" y="16.6" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#fff" fontFamily="system-ui, sans-serif">{nombre.trim().slice(0, 1).toUpperCase()}</text>
    </svg>
  );
}
