import { useEffect, useState } from "react";
import { obtenerConteoPorDia } from "@/lib/api";

/** Partidos por día (clave AAAA-MM-DD). Si falla devuelve vacío: la tira se ve igual, sin números. */
export function useConteoPorDia(desdeIso: string, dias = 10): Record<string, number> {
  const [conteo, setConteo] = useState<Record<string, number>>({});
  useEffect(() => {
    let vivo = true;
    obtenerConteoPorDia(desdeIso.replaceAll("-", ""), dias)
      .then((r) => { if (vivo) setConteo(Object.fromEntries(r.dias.map((d) => [d.fecha, d.relevantes || d.total]))); })
      .catch(() => { if (vivo) setConteo({}); });
    return () => { vivo = false; };
  }, [desdeIso, dias]);
  return conteo;
}
