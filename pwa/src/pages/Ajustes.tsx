import { Link } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";
import { Apariencia } from "@/components/Apariencia";

function Bloque({ titulo, ayuda, children }: { titulo: string; ayuda?: string; children: React.ReactNode }) {
  return (
    <section className="panel space-y-3 p-5" aria-label={titulo}>
      <div>
        <h2 className="text-base">{titulo}</h2>
        {ayuda && <p className="text-xs text-text-muted">{ayuda}</p>}
      </div>
      {children}
    </section>
  );
}

/** Ajustes de quien usa Laplace: apariencia, cuenta y plan. Todo se guarda en este navegador o en la cuenta; nada se simula. */
export function Ajustes() {
  const { username, plan, rol, cerrarSesion } = useAuth();
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <h1 className="sr-only">Ajustes</h1>
      <Bloque titulo="Apariencia" ayuda="Elige el estilo y el modo. Se recuerda en este navegador.">
        <Apariencia enLinea />
      </Bloque>
      <Bloque titulo="Cuenta y plan" ayuda="El simulador de temporada es de los planes Pro y Max y de administradores.">
        {username ? (
          <div className="space-y-3 text-sm">
            <p><b>{username}</b> · plan <b className="text-accent">{(plan ?? "free").toUpperCase()}</b>{rol === "admin" ? " · administrador" : ""}</p>
            <div className="flex flex-wrap gap-2">
              <Link to="/entrar" className="btn">Activar un código</Link>
              <button type="button" className="btn" onClick={() => void cerrarSesion()}>Cerrar sesión</button>
            </div>
          </div>
        ) : (
          <div className="space-y-3 text-sm">
            <p className="text-text-muted">No has entrado. Con una cuenta guardas tu historial y lo que sigues.</p>
            <Link to="/entrar" className="btn btn-primary">Entrar o crear cuenta</Link>
          </div>
        )}
      </Bloque>
      <Bloque titulo="Lo que sigues y tu historial">
        <div className="flex flex-wrap gap-2">
          <Link to="/seguimientos" className="btn">Mis seguimientos y avisos</Link>
          <Link to="/historial" className="btn">Mi historial</Link>
        </div>
      </Bloque>
    </div>
  );
}
