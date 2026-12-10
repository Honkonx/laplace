import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Navigate, Routes, Route } from "react-router-dom";
import { AuthProvider } from "@/lib/AuthContext";
import { precargarPantallasPerezosas } from "@/lib/precarga";
import { Layout } from "@/components/Layout";
import { FondoAtardecer } from "@/components/FondoAtardecer";
import { Inicio } from "@/pages/Inicio";
import { Home } from "@/pages/Home";
import { Ligas } from "@/pages/Ligas";
import { Liga } from "@/pages/Liga";
import { Equipo } from "@/pages/Equipo";
import { Partido } from "@/pages/Partido";
import { Entrar } from "@/pages/Entrar";
import { Historial } from "@/pages/Historial";
import { Seguimientos } from "@/pages/Seguimientos";
import { EstadoBot } from "@/pages/EstadoBot";
import { Ajustes } from "@/pages/Ajustes";
import { Automatico } from "@/pages/Automatico";
import { Mas } from "@/pages/Mas";
import { Calendario } from "@/pages/Calendario";
import { TopPicks } from "@/pages/TopPicks";
import { Perfil } from "@/pages/Perfil";
import { Sistema } from "@/pages/Sistema";
import { NoEncontrada } from "@/pages/NoEncontrada";

// Pantallas pesadas y poco visitadas: se bajan al abrirlas (el primer arranque trae menos código). Las páginas son exportaciones con nombre, de ahí el `.then`.
const Simulador = lazy(() => import("@/pages/Simulador").then((m) => ({ default: m.Simulador })));
const Admin = lazy(() => import("@/pages/Admin").then((m) => ({ default: m.Admin })));
const Agente = lazy(() => import("@/pages/Agente").then((m) => ({ default: m.Agente })));

function Cargando() {
  return <p role="status" className="p-6 text-sm text-text-muted">Cargando…</p>;
}

export function App() {
  useEffect(precargarPantallasPerezosas, []);
  return (
    <AuthProvider>
      <FondoAtardecer />
      <BrowserRouter>
        <Suspense fallback={<Cargando />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Inicio />} />
            <Route path="partidos" element={<Home />} />
            <Route path="ligas" element={<Ligas />} />
            <Route path="liga/:slug" element={<Liga />} />
            <Route path="equipo/:codigo/:equipo" element={<Equipo />} />
            <Route path="partido/:id" element={<Partido />} />
            <Route path="temporadas" element={<Simulador />} />
            <Route path="simulador" element={<Navigate to="/temporadas" replace />} />
            <Route path="agente" element={<Agente />} />
            <Route path="estado" element={<EstadoBot />} />
            <Route path="historial" element={<Historial />} />
            <Route path="seguimientos" element={<Seguimientos />} />
            <Route path="ajustes" element={<Ajustes />} />
            <Route path="automatico" element={<Automatico />} />
            <Route path="admin" element={<Admin />} />
            <Route path="entrar" element={<Entrar />} />
            <Route path="mas" element={<Mas />} />
            {/* Pantallas exclusivas de la PWA (se llega a ellas desde «Más») */}
            <Route path="calendario" element={<Calendario />} />
            <Route path="picks" element={<TopPicks />} />
            <Route path="perfil" element={<Perfil />} />
            <Route path="sistema" element={<Sistema />} />
            <Route path="*" element={<NoEncontrada />} />
          </Route>
        </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
