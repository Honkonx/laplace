import { Link } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";
import { Icono, type IconoId } from "@/components/Icono";
import { TelegramCard } from "@/components/TelegramCard";

const SECCIONES: { to: string; etiqueta: string; icono: IconoId; admin?: boolean }[] = [
  { to: "/temporadas", etiqueta: "Temporadas", icono: "temporadas" },
  { to: "/estado", etiqueta: "Estadísticas", icono: "estadisticas" },
  { to: "/seguimientos", etiqueta: "Seguidos", icono: "seguidos" },
  { to: "/historial", etiqueta: "Historial", icono: "historial" },
  { to: "/ajustes", etiqueta: "Ajustes", icono: "ajustes" },
  { to: "/automatico", etiqueta: "Automático", icono: "automatico", admin: true },
  { to: "/admin", etiqueta: "Administración", icono: "admin", admin: true },
  // exclusivas de la PWA
  { to: "/calendario", etiqueta: "Calendario", icono: "temporadas" },
  { to: "/picks", etiqueta: "Top Picks", icono: "seguidos" },
  { to: "/perfil", etiqueta: "Perfil e instalación", icono: "entrar" },
  { to: "/sistema", etiqueta: "Sistema", icono: "admin", admin: true },
];

/** El resto de las secciones, para el móvil (la barra inferior solo tiene cinco). */
export function Mas() {
  const { rol } = useAuth();
  return (
    <div className="space-y-4">
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
      <h1 className="sr-only">Más secciones</h1>
      {SECCIONES.filter((s) => !s.admin || rol === "admin").map((s) => (
        <Link key={s.to} to={s.to} className="panel tarjeta flex flex-col items-center gap-2 p-5 text-center font-semibold no-underline">
          <Icono id={s.icono} className="h-8 w-8 text-accent" />
          {s.etiqueta}
        </Link>
      ))}
    </div>
    <TelegramCard />
    </div>
  );
}
