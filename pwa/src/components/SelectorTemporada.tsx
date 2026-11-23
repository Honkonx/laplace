/** Elige la temporada de una liga entre las que tienen partidos propios (de la más reciente a la más antigua). Con una sola no se muestra: no hay nada que elegir. */
export function SelectorTemporada({ temporadas, valor, onCambio }: { temporadas: string[] | undefined; valor: string | undefined; onCambio: (t: string) => void }) {
  if (!temporadas || temporadas.length < 2) return null;
  return (
    <label className="inline-flex items-center gap-2 text-sm">
      <span className="text-text-muted">Temporada</span>
      <select value={valor ?? temporadas[0]} onChange={(e) => onCambio(e.target.value)} aria-label="Temporada" className="field !w-auto">
        {temporadas.map((x, i) => <option key={x} value={x}>{x}{i === 0 ? " (en curso)" : ""}</option>)}
      </select>
    </label>
  );
}
