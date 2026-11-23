import { useState } from "react";
import { descargarPronosticosCsv } from "@/lib/api";
import { useAuth } from "@/lib/AuthContext";
import { describirError } from "@/lib/errores";

/** Descarga los pronósticos ya verificados en CSV. Pide sesión: lo público es agregado y no devuelve partidos sueltos. */
export function DescargarCsv() {
  const { username } = useAuth();
  const [bajando, setBajando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function bajar() {
    setBajando(true);
    setError(null);
    try {
      await descargarPronosticosCsv();
    } catch (e) {
      const d = describirError(e);
      setError(`${d.titulo}. ${d.detalle}`);
    } finally {
      setBajando(false);
    }
  }

  return (
    <section className="space-y-2 text-xs" aria-label="Descargar pronósticos verificados">
      <button
        type="button"
        onClick={() => void bajar()}
        disabled={!username || bajando}
        title={username ? undefined : "Entra para descargar"}
        className="min-h-11 rounded-lg bg-accent px-4 py-2 text-xs font-medium text-on-accent disabled:opacity-50"
      >
        {bajando ? "Preparando…" : "Descargar CSV"}
      </button>
      <p className="text-text-muted">Pronósticos ya verificados, hasta 1.000 partidos. {username ? "" : "Entra para descargarlos."}</p>
      {error && <p role="alert" className="text-conf-baja">{error}</p>}
    </section>
  );
}
