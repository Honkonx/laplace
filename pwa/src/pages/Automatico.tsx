import { RequiereAdmin } from "@/components/RequiereAdmin";
import { AdminSistema } from "@/pages/admin/AdminSistema";

/** Modo automático y estado del sistema (solo administradores): el interruptor, el recorrido del ciclo, el último ciclo del agente, las cuotas, las fuentes y los avisos abiertos. */
export function Automatico() {
  return (
    <RequiereAdmin>
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl md:text-3xl">Laplace trabaja solo. Tú lo vigilas.</h1>
          <p className="text-sm text-text-muted">Pausar detiene los trabajos programados; no borra nada y la vigilancia sigue.</p>
        </div>
        <AdminSistema />
      </div>
    </RequiereAdmin>
  );
}
