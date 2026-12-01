export type FormaLista = "lista" | "tarjetas";
const CLAVE = "laplace_forma_partidos";

export function leerFormaLista(): FormaLista {
  try { return localStorage.getItem(CLAVE) === "tarjetas" ? "tarjetas" : "lista"; } catch { return "lista"; }
}
export function guardarFormaLista(forma: FormaLista): void {
  try { localStorage.setItem(CLAVE, forma); } catch { /* sin almacenamiento: vale para esta visita */ }
}

/** Alterna entre la lista compacta y las tarjetas. */
export function ControlFormaLista({ forma, onCambiar }: { forma: FormaLista; onCambiar: (f: FormaLista) => void }) {
  return (
    <div role="group" aria-label="Forma de mostrar los partidos" className="forma-lista">
      {(["lista", "tarjetas"] as const).map((f) => (
        <button key={f} type="button" aria-pressed={forma === f} onClick={() => onCambiar(f)} className="btn btn-sm">{f === "lista" ? "Lista" : "Tarjetas"}</button>
      ))}
    </div>
  );
}
