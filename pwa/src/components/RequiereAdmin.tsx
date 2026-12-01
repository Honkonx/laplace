import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";

/** Pantallas solo para administradores: quien no lo es ve por qué y cómo seguir, no una página en blanco. */
export function RequiereAdmin({ children }: { children: ReactNode }) {
  const { rol } = useAuth();
  if (rol === "admin") return <>{children}</>;
  return (
    <div className="panel mx-auto max-w-md space-y-3 p-6 text-center">
      <h2 className="text-lg">Solo administradores</h2>
      <p className="text-sm text-text-muted">Esta sección es del equipo que administra Laplace.</p>
      <Link to="/" className="btn btn-primary">Ir al inicio</Link>
    </div>
  );
}
