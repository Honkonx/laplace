import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";
import { ApiError, obtenerCatalogoPartidos, type WebFixture, type WebLeague } from "@/lib/api";
import { diasDeLaTira, isoLocal } from "@/lib/dias";
import { useConteoPorDia } from "@/lib/usePortada";
import { ControlFormaLista, guardarFormaLista, leerFormaLista, type FormaLista } from "@/components/FormaLista";
import { EstadoVacioPartidos } from "@/components/EstadoVacioPartidos";
import { EsqueletoPartidos } from "@/components/EsqueletoPartidos";
import { FilaPartido } from "@/components/FilaPartido";
import { LigaAcordeon } from "@/components/LigaAcordeon";
import { PrediccionCard } from "@/components/PrediccionCard";
import { SelectorPronostico } from "@/components/SelectorPronostico";
import { TiraDias } from "@/components/TiraDias";
import { contarPronosticables, filtrarPorModo, guardarModo, leerModoGuardado, modoPorDefecto, pronosticablesPrimero, type ModoPronostico } from "@/lib/pronosticables";

const FECHA_VALIDA = /^\d{4}-\d{2}-\d{2}$/;

function agruparPorLiga(fixtures: WebFixture[]): Array<{ liga: WebFixture["league"]; partidos: WebFixture[] }> {
  const grupos = new Map<string, { liga: WebFixture["league"]; partidos: WebFixture[] }>();
  for (const f of fixtures) {
    const clave = `${f.league.id}|${f.league.name}`;
    const grupo = grupos.get(clave) ?? { liga: f.league, partidos: [] };
    grupo.partidos.push(f);
    grupos.set(clave, grupo);
  }
  return [...grupos.values()];
}

export function Home() {
  const [params] = useSearchParams();
  const pedida = params.get("fecha") ?? "";
  const [fechaIso, setFechaIso] = useState(() => (FECHA_VALIDA.test(pedida) ? pedida : isoLocal(new Date())));
  const [scope, setScope] = useState<"priority" | "all">("priority");
  const [q, setQ] = useState("");
  const [liga, setLiga] = useState("");
  const [fixtures, setFixtures] = useState<WebFixture[]>([]);
  const [ligas, setLigas] = useState<WebLeague[]>([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modoElegido, setModoElegido] = useState<ModoPronostico | null>(() => leerModoGuardado());
  const [forma, setForma] = useState<FormaLista>(() => leerFormaLista());

  const dias = useMemo(() => diasDeLaTira(10), []);
  const conteo = useConteoPorDia(dias[0]?.iso ?? fechaIso, dias.length);
  const fecha = fechaIso.replaceAll("-", "");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setCargando(true);
      setError(null);
      obtenerCatalogoPartidos({ date: fecha, scope, league: liga || undefined, q: q || undefined })
        .then((r) => { setFixtures(r.fixtures); setLigas(r.leagues); })
        .catch((e: unknown) => setError(e instanceof ApiError ? e.message : "No se pudo cargar el catálogo. Revisa tu conexión."))
        .finally(() => setCargando(false));
    }, 180);
    return () => window.clearTimeout(timer);
  }, [fecha, scope, liga, q]);

  const { username } = useAuth();
  const ligasVisibles = useMemo(() => ligas.filter((l) => scope === "all" || l.priority), [ligas, scope]);
  const proximos = useMemo(() => fixtures.filter((f) => f.status !== "FT"), [fixtures]);
  const conteoPron = useMemo(() => contarPronosticables(proximos), [proximos]);
  const modo = modoPorDefecto(conteoPron, modoElegido);
  const visibles = useMemo(() => filtrarPorModo(proximos, modo), [proximos, modo]);
  const grupos = useMemo(() => agruparPorLiga(visibles), [visibles]);
  const muestraDe = useMemo(() => Object.fromEntries(ligas.map((l) => [l.id, l.muestra?.n])), [ligas]);   // la muestra la calcula el backend por liga

  function elegirModo(nuevo: ModoPronostico) {
    setModoElegido(nuevo);
    guardarModo(nuevo);
  }
  function elegirForma(nueva: FormaLista) {
    setForma(nueva);
    guardarFormaLista(nueva);
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl">Partidos</h1>
          <p className="mt-1 text-sm text-text-muted">
            {cargando ? "Buscando partidos…" : `${visibles.length} ${visibles.length === 1 ? "partido" : "partidos"} en ${grupos.length} ${grupos.length === 1 ? "liga" : "ligas"} · hora de Chile`}
          </p>
        </div>
        <ControlFormaLista forma={forma} onCambiar={elegirForma} />
      </div>

      <TiraDias dias={dias} activo={fechaIso} onElegir={setFechaIso} conteo={conteo} />

      <SelectorPronostico modo={modo} conteo={conteoPron} onCambiar={elegirModo} />

      {!username && !cargando && visibles.length > 0 && (
        <p className="text-sm text-text-muted"><Link to="/entrar" className="font-medium text-accent underline underline-offset-2">Entra</Link> para pedir el pronóstico de cualquier partido.</p>
      )}

      <section aria-label="Filtros" className="panel space-y-3 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="fecha-partidos">Elegir fecha</label>
          <input id="fecha-partidos" type="date" value={fechaIso} onChange={(e) => e.target.value && setFechaIso(e.target.value)} className="field min-w-0 !w-auto" />
          <div className="flex gap-1 sm:ml-auto" role="group" aria-label="Alcance de ligas">
            <button type="button" aria-pressed={scope === "priority"} onClick={() => { setScope("priority"); setLiga(""); }} className={`btn ${scope === "priority" ? "btn-primary" : ""}`}>Relevantes</button>
            <button type="button" aria-pressed={scope === "all"} onClick={() => { setScope("all"); setLiga(""); }} className={`btn ${scope === "all" ? "btn-primary" : ""}`}>Todas</button>
          </div>
        </div>
        <div className="grid gap-2 sm:grid-cols-[1fr_16rem]">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar liga, equipo o partido" aria-label="Buscar partido" className="field" />
          <select value={liga} onChange={(e) => setLiga(e.target.value)} aria-label="Filtrar por liga" className="field">
            <option value="">Todas las ligas visibles</option>
            {ligasVisibles.map((l) => <option key={`${l.id}-${l.name}`} value={l.id}>{l.name} ({l.count})</option>)}
          </select>
        </div>
      </section>

      {error && <p role="alert" className="rounded-lg border border-conf-baja/50 p-3 text-sm text-conf-baja">{error}</p>}

      <div aria-busy={cargando} className="space-y-4">
      {cargando && <EsqueletoPartidos />}

      {!cargando && !error && visibles.length === 0 && (
        <EstadoVacioPartidos porFiltroPronostico={modo === "con" && proximos.length > 0} onVerTodos={() => elegirModo("todos")} />
      )}

      {!cargando && grupos.map(({ liga: l, partidos }) => (
        <LigaAcordeon
          key={`${l.id}-${l.name}`} nombre={l.name} pais={l.country} logo={l.logo} cantidad={partidos.length}
          detalle={`${contarPronosticables(partidos).con} de ${partidos.length} con pronóstico`} muestra={muestraDe[l.id]}
        >
          {forma === "tarjetas" ? (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {pronosticablesPrimero(partidos).map((f) => (
                <PrediccionCard key={f.id} mostrarLiga={false} partido={{
                  matchId: f.id, liga: f.league.name, local: f.home.name, visitante: f.away.name, fecha: f.date.replaceAll("-", ""),
                  hora: f.kickoff, pronosticable: f.pronosticable, ligaLogo: null, localLogo: f.home.logo, visitanteLogo: f.away.logo,
                }} />
              ))}
            </div>
          ) : (
            <ul className="fila-p-lista">{pronosticablesPrimero(partidos).map((f) => <FilaPartido key={f.id} f={f} />)}</ul>
          )}
        </LigaAcordeon>
      ))}
      </div>
    </div>
  );
}
