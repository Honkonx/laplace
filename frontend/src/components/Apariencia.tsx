import { useEffect, useRef, useState } from "react";
import { aplicarEstilo, aplicarTema, ESTILOS, leerEstilo, leerTema, type Estilo, type PreferenciaTema } from "@/lib/tema";

const MODOS: { id: PreferenciaTema; etiqueta: string }[] = [
  { id: "auto", etiqueta: "Auto" },
  { id: "claro", etiqueta: "Claro" },
  { id: "oscuro", etiqueta: "Oscuro" },
];
// Dos puntos de color por estilo, solo como muestra; el significado va siempre en el texto.
const MUESTRAS: Record<Estilo, [string, string]> = {
  atardecer: ["#ffd166", "#ff7a59"], boletin: ["#1f3dff", "#ff5a1f"], esmeralda: ["#10b77f", "#38bdf8"],
  cancha: ["#1b7f47", "#f2a900"], marcador: ["#ffb000", "#4dd0e1"], laboratorio: ["#0a6f87", "#b4440b"],
};

function Selector() {
  const [estilo, setEstilo] = useState<Estilo>(leerEstilo);
  const [modo, setModo] = useState<PreferenciaTema>(leerTema);
  return (
    <div className="space-y-3">
      <fieldset>
        <legend className="mb-1.5 text-xs font-medium text-text-muted">Estilo</legend>
        <div className="grid gap-2">
          {(Object.keys(ESTILOS) as Estilo[]).map((e) => (
            <button
              key={e} type="button" aria-pressed={estilo === e}
              onClick={() => { aplicarEstilo(e); setEstilo(e); }}
              className={`flex min-h-11 items-center gap-3 rounded-[var(--t-radius-s)] border px-3 py-2 text-left ${estilo === e ? "border-accent bg-surface-light" : "border-border hover:bg-surface-light"}`}
            >
              <span className="flex gap-1" aria-hidden="true">
                {MUESTRAS[e].map((c) => <i key={c} className="h-4 w-4 rounded-full border border-border" style={{ background: c }} />)}
              </span>
              <span className="flex flex-col"><b className="text-sm">{ESTILOS[e].nombre}</b><small className="text-xs text-text-muted">{ESTILOS[e].detalle}</small></span>
            </button>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="mb-1.5 text-xs font-medium text-text-muted">Modo</legend>
        <div className="grid grid-cols-3 gap-2">
          {MODOS.map((m) => (
            <button
              key={m.id} type="button" aria-pressed={modo === m.id}
              onClick={() => { aplicarTema(m.id); setModo(m.id); }}
              className={`min-h-11 rounded-[var(--t-radius-s)] border px-2 text-sm font-medium ${modo === m.id ? "border-accent bg-accent text-on-accent" : "border-border hover:bg-surface-light"}`}
            >
              {m.etiqueta}
            </button>
          ))}
        </div>
      </fieldset>
    </div>
  );
}

/** Estilo (seis paletas) y modo (auto, claro u oscuro). En línea (para Perfil) o como menú del encabezado. */
export function Apariencia({ enLinea = false }: { enLinea?: boolean }) {
  const [abierto, setAbierto] = useState(false);
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: MouseEvent) => { if (caja.current && !caja.current.contains(e.target as Node)) setAbierto(false); };
    const tecla = (e: KeyboardEvent) => { if (e.key === "Escape") setAbierto(false); };
    document.addEventListener("mousedown", fuera);
    document.addEventListener("keydown", tecla);
    return () => { document.removeEventListener("mousedown", fuera); document.removeEventListener("keydown", tecla); };
  }, [abierto]);

  if (enLinea) return <Selector />;
  return (
    <div className="relative" ref={caja}>
      <button type="button" className="btn btn-ghost btn-sm" aria-expanded={abierto} aria-haspopup="dialog" onClick={() => setAbierto((v) => !v)}>
        Apariencia
      </button>
      {abierto && (
        <div role="dialog" aria-label="Apariencia" className="panel absolute right-0 z-30 mt-2 w-72 p-3">
          <Selector />
        </div>
      )}
    </div>
  );
}
