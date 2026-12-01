import { useState } from "react";
import { codigoBandera, rutaBandera } from "@/lib/paises";

/** Bandera del país de una liga (SVG local de flag-icons). Si no se conoce el país o el archivo no carga, no muestra nada en vez de una imagen rota. */
export function Bandera({ pais, className = "h-4 w-[22px]" }: { pais?: string | null; className?: string }) {
  const [fallo, setFallo] = useState(false);
  const codigo = codigoBandera(pais);
  if (!codigo || fallo) return null;
  return <img src={rutaBandera(codigo)} alt="" title={pais ?? undefined} className={`${className} shrink-0 rounded-[3px] object-cover shadow-[0_0_0_1px_rgba(0,0,0,0.25)]`} loading="lazy" onError={() => setFallo(true)} />;
}
