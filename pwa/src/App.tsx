import { BrowserRouter, Routes, Route } from "react-router-dom";
import { AuthProvider } from "@/lib/AuthContext";
import { Layout } from "@/components/Layout";
import { FondoAtardecer } from "@/components/FondoAtardecer";
import { Home } from "@/pages/Home";
import { Calendario } from "@/pages/Calendario";
import { TopPicks } from "@/pages/TopPicks";
import { Simulador } from "@/pages/Simulador";
import { NoEncontrada } from "@/pages/NoEncontrada";
import { Historial } from "@/pages/Historial";
import { Seguimientos } from "@/pages/Seguimientos";
import { EstadoBot } from "@/pages/EstadoBot";
import { Perfil } from "@/pages/Perfil";
import { Entrar } from "@/pages/Entrar";
import { Agente } from "@/pages/Agente";
import { Sistema } from "@/pages/Sistema";
import { Ligas } from "@/pages/Ligas";
import { Liga } from "@/pages/Liga";
import { Equipo } from "@/pages/Equipo";
import { Partido } from "@/pages/Partido";

export function App() {
  return (
    <AuthProvider>
      <FondoAtardecer />
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Home />} />
            <Route path="calendario" element={<Calendario />} />
            <Route path="picks" element={<TopPicks />} />
            <Route path="simulador" element={<Simulador />} />
            <Route path="perfil" element={<Perfil />} />
            <Route path="agente" element={<Agente />} />
            <Route path="entrar" element={<Entrar />} />
            <Route path="historial" element={<Historial />} />
            <Route path="seguimientos" element={<Seguimientos />} />
            <Route path="estado" element={<EstadoBot />} />
            <Route path="sistema" element={<Sistema />} />
            <Route path="ligas" element={<Ligas />} />
            <Route path="liga/:slug" element={<Liga />} />
            <Route path="equipo/:codigo/:equipo" element={<Equipo />} />
            <Route path="partido/:id" element={<Partido />} />
            <Route path="*" element={<NoEncontrada />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
