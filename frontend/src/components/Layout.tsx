import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";
import { obtenerAutomatico } from "@/lib/api";
import { Apariencia } from "./Apariencia";
import { Icono, type IconoId } from "./Icono";

interface Seccion { to: string; etiqueta: string; icono: IconoId; end?: boolean }

const PRINCIPAL: Seccion[] = [
  { to: "/", etiqueta: "Inicio", icono: "inicio", end: true },
  { to: "/partidos", etiqueta: "Partidos", icono: "partidos" },
  { to: "/ligas", etiqueta: "Ligas", icono: "ligas" },
  { to: "/agente", etiqueta: "Laplace", icono: "laplace" },
  { to: "/temporadas", etiqueta: "Temporadas", icono: "temporadas" },
  { to: "/estado", etiqueta: "Estadísticas", icono: "estadisticas" },
];
const CUENTA: Seccion[] = [
  { to: "/seguimientos", etiqueta: "Seguidos", icono: "seguidos" },
  { to: "/historial", etiqueta: "Historial", icono: "historial" },
  { to: "/ajustes", etiqueta: "Ajustes", icono: "ajustes" },
];
const ADMIN: Seccion[] = [
  { to: "/automatico", etiqueta: "Automático", icono: "automatico" },
  { to: "/admin", etiqueta: "Administración", icono: "admin" },
];
const BARRA: Seccion[] = [
  { to: "/", etiqueta: "Inicio", icono: "inicio", end: true },
  { to: "/partidos", etiqueta: "Partidos", icono: "partidos" },
  { to: "/ligas", etiqueta: "Ligas", icono: "ligas" },
  { to: "/agente", etiqueta: "Laplace", icono: "laplace" },
  { to: "/mas", etiqueta: "Más", icono: "mas" },
];
const TITULOS: Record<string, string> = {
  "/": "Inicio", "/partidos": "Partidos", "/ligas": "Ligas", "/liga": "Liga", "/equipo": "Equipo", "/partido": "Partido", "/agente": "Laplace", "/temporadas": "Temporadas", "/simulador": "Temporadas",
  "/estado": "Estadísticas", "/seguimientos": "Seguidos", "/historial": "Historial", "/ajustes": "Ajustes", "/automatico": "Automático", "/admin": "Administración", "/entrar": "Cuenta", "/mas": "Más",
};

const enlaceLateral = ({ isActive }: { isActive: boolean }) =>
  `flex min-h-11 items-center gap-3 rounded-full px-3 text-sm font-semibold transition-colors ${isActive ? "bg-accent text-on-accent shadow-sm" : "text-text-muted hover:bg-surface-light hover:text-text"}`;
const enlaceBarra = ({ isActive }: { isActive: boolean }) =>
  `flex flex-1 flex-col items-center justify-center gap-0.5 rounded-xl py-1.5 text-[11px] font-semibold transition-colors ${isActive ? "bg-accent text-on-accent" : "text-text-muted"}`;

/** Chip del modo automático (solo administradores): punto verde si trabaja solo, rojo si está en pausa. */
function ChipAutomatico() {
  const { rol } = useAuth();
  const { pathname } = useLocation();
  const [activo, setActivo] = useState<boolean | null>(null);
  useEffect(() => {
    if (rol !== "admin") return;
    let vivo = true;
    obtenerAutomatico().then((d) => { if (vivo) setActivo(d.activo); }).catch(() => { if (vivo) setActivo(null); });
    return () => { vivo = false; };
  }, [rol, pathname]);
  if (rol !== "admin" || activo === null) return null;
  return (
    <Link to="/automatico" aria-label={`Modo automático: ${activo ? "activo" : "en pausa"}`} className="inline-flex min-h-9 items-center gap-2 rounded-full border border-border bg-surface-light px-3 text-xs font-bold">
      <i className={`h-2.5 w-2.5 rounded-full ${activo ? "bg-conf-alta" : "bg-conf-baja"}`} />
      {activo ? "Automático" : "En pausa"}
    </Link>
  );
}

function Grupo({ titulo, secciones }: { titulo?: string; secciones: Seccion[] }) {
  return (
    <div className="space-y-0.5">
      {titulo && <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wider text-text-dim">{titulo}</p>}
      {secciones.map((s) => (
        <NavLink key={s.to} to={s.to} end={s.end} className={enlaceLateral}>
          <Icono id={s.icono} />
          <span>{s.etiqueta}</span>
        </NavLink>
      ))}
    </div>
  );
}

export function Layout() {
  const { username, plan, rol, cerrarSesion } = useAuth();
  const { pathname } = useLocation();
  const navegar = useNavigate();
  const planUpper = (plan ?? "free").toUpperCase();
  const raiz = "/" + (pathname.split("/")[1] ?? "");
  const titulo = TITULOS[raiz] ?? "Laplace";
  const profundo = pathname.split("/").filter(Boolean).length > 1;

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[256px_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh flex-col gap-1 overflow-y-auto border-r border-border bg-[var(--t-bar-bg)] p-4 backdrop-blur md:flex" aria-label="Navegación">
        <Link to="/" className="mb-3 flex items-center gap-3 px-2 py-1 text-text" aria-label="Laplace, ir al inicio">
          <img src="/icons/icon-192.png" alt="" width={36} height={36} className="marca-destello h-9 w-9 rounded-xl" />
          <span className="font-display text-xl font-extrabold tracking-tight">Laplace</span>
        </Link>
        <nav className="flex flex-1 flex-col gap-1" aria-label="Secciones">
          <Grupo secciones={PRINCIPAL} />
          <Grupo titulo="Mi cuenta" secciones={CUENTA} />
          {rol === "admin" && <Grupo titulo="Administración" secciones={ADMIN} />}
        </nav>
        <div className="mt-2 space-y-2 border-t border-border pt-3">
          {username ? (
            <div className="flex items-center justify-between gap-2 px-1 text-sm">
              <Link to="/entrar" className="flex min-w-0 items-center gap-2" title="Ver cuenta y activar código">
                <span className="max-w-28 truncate font-semibold">{username}</span>
                <span className="rounded bg-surface-light px-1.5 py-0.5 text-[10px] font-bold text-accent">{planUpper}</span>
              </Link>
              <button type="button" onClick={() => void cerrarSesion()} className="btn btn-ghost btn-sm text-text-dim">Salir</button>
            </div>
          ) : (
            <Link to="/entrar" className="btn btn-primary w-full">Entrar</Link>
          )}
          <p className="px-1 text-[11px] leading-snug text-text-dim">Estimaciones estadísticas de fútbol: no son certezas ni consejos de apuestas.</p>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-border bg-[var(--t-bar-bg)] px-4 py-3 backdrop-blur md:px-8">
          {profundo ? (
            <button type="button" onClick={() => navegar(-1)} className="btn btn-sm btn-icon" aria-label="Volver">‹</button>
          ) : (
            <Link to="/" className="flex items-center md:hidden" aria-label="Laplace, ir al inicio">
              <img src="/icons/icon-192.png" alt="" width={30} height={30} className="marca-destello h-[30px] w-[30px] rounded-lg" />
            </Link>
          )}
          <p className="flex-1 font-display text-lg font-extrabold tracking-tight md:text-xl">{titulo}</p>
          <div className="flex items-center gap-2">
            <ChipAutomatico />
            <Apariencia />
            {!username && <Link to="/entrar" className="btn btn-primary btn-sm md:hidden">Entrar</Link>}
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 pb-28 pt-6 md:px-8 md:pb-12 md:pt-8">
          <div key={pathname} className="pagina-entra">
            <Outlet />
          </div>
        </main>
      </div>

      <nav className="fixed inset-x-2 bottom-2 z-20 flex rounded-2xl border border-border bg-[var(--t-bar-bg)] p-1.5 shadow-lg backdrop-blur md:hidden" aria-label="Secciones">
        {BARRA.map((s) => (
          <NavLink key={s.to} to={s.to} end={s.end} className={enlaceBarra}>
            <Icono id={s.icono} className="h-[22px] w-[22px]" />
            {s.etiqueta}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
