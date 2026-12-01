import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "@/lib/AuthContext";
import { ligasSimulables, obtenerAutomatico, obtenerCatalogoPartidos, obtenerTransparencia, type Automatico, type LigaSimulable, type Transparencia, type WebFixture } from "@/lib/api";
import { TarjetaPartido } from "@/components/TarjetaPartido";
import { TiraDias } from "@/components/TiraDias";
import { diasDeLaTira } from "@/lib/dias";
import { useConteoPorDia } from "@/lib/usePortada";

const hoyYmd = () => { const d = new Date(); return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`; };
const pct = (x: number) => `${(x * 100).toFixed(1).replace(".", ",")} %`;

function Indicador({ titulo, valor, nota, a }: { titulo: string; valor: string; nota: string; a: string }) {
  return (
    <Link to={a} className="panel tarjeta flex flex-col gap-1 p-4 no-underline">
      <small className="text-xs font-medium text-text-muted">{titulo}</small>
      <b className="font-display text-3xl font-extrabold leading-none tracking-tight">{valor}</b>
      <span className="text-xs text-text-dim">{nota}</span>
    </Link>
  );
}

/** Inicio: el día de un vistazo, con las cifras reales del sistema (nada de ejemplo). */
export function Inicio() {
  const { rol } = useAuth();
  const [partidos, setPartidos] = useState<WebFixture[] | null>(null);
  const [ligas, setLigas] = useState<LigaSimulable[]>([]);
  const [tr, setTr] = useState<Transparencia | null | undefined>(undefined);   // undefined = cargando; null = no se pudo leer
  const [auto, setAuto] = useState<Automatico | null>(null);
  const navegar = useNavigate();
  const dias = useMemo(() => diasDeLaTira(10), []);
  const conteoDias = useConteoPorDia(dias[0]?.iso ?? "", dias.length);

  useEffect(() => {
    obtenerCatalogoPartidos({ date: hoyYmd(), scope: "priority" }).then((r) => setPartidos(r.fixtures)).catch(() => setPartidos([]));
    ligasSimulables().then((r) => setLigas(r.ligas)).catch(() => setLigas([]));
    obtenerTransparencia().then(setTr).catch(() => setTr(null));
    if (rol === "admin") obtenerAutomatico().then(setAuto).catch(() => setAuto(null));
  }, [rol]);

  const hoy = partidos ?? [];
  const conPron = hoy.filter((f) => f.pronosticable).length;
  const largo = new Intl.DateTimeFormat("es-CL", { weekday: "long", day: "numeric", month: "long", timeZone: "America/Santiago" }).format(new Date());
  const fecha = largo.charAt(0).toUpperCase() + largo.slice(1);
  return (
    <div className="space-y-6">
      <section className="panel grid gap-6 p-6 md:grid-cols-[1.2fr_1fr] md:items-center md:p-8" aria-label="Resumen del día">
        <div className="space-y-3">
          <p className="text-sm text-text-muted">{fecha} · hora de Chile</p>
          <h1 className="font-display text-3xl font-extrabold leading-tight tracking-tight md:text-4xl">
            {partidos === null ? "Buscando los partidos de hoy…" : `${hoy.length} ${hoy.length === 1 ? "partido" : "partidos"} hoy, todos con su incertidumbre.`}
          </h1>
          <p className="text-sm text-text-muted">Laplace pronostica, guarda, compara con el resultado y aprende. Sin consejos de apuesta.</p>
          <div className="flex flex-wrap gap-2 pt-1">
            <Link to="/partidos" className="btn btn-primary">Ver partidos de hoy</Link>
            <Link to="/agente" className="btn">Preguntar a Laplace</Link>
          </div>
        </div>
        <div className="rounded-[var(--t-radius-s)] border border-border p-4">
          <p className="text-xs font-medium text-text-muted">Cuánto ha acertado el modelo</p>
          {tr && tr.n > 0 && tr.acierto != null ? (
            <>
              <p className="mt-1 font-display text-4xl font-extrabold tracking-tight">{pct(tr.acierto)}</p>
              <p className="text-xs text-text-dim">Intervalo 95 %: {tr.ic95_acierto ? `${pct(tr.ic95_acierto[0])} a ${pct(tr.ic95_acierto[1])}` : "sin intervalo (pocos casos)"} · {tr.n} partidos</p>
              {tr.advertencia && <p className="mt-2 text-xs text-conf-media">{tr.advertencia}</p>}
            </>
          ) : tr === undefined ? (
            <p className="mt-2 text-sm text-text-muted">Calculando…</p>
          ) : tr === null ? (
            <p role="alert" className="mt-2 text-sm text-conf-baja">No se pudieron leer las métricas. Reintenta en un momento.</p>
          ) : (
            <p className="mt-2 text-sm text-text-muted">Todavía no hay pronósticos con resultado real. Cuando los haya, se muestran aquí con su margen de error.</p>
          )}
          <Link to="/estado" className="mt-3 inline-block text-xs font-semibold text-accent">Ver estadísticas completas →</Link>
        </div>
      </section>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Indicadores">
        <Indicador titulo="Partidos hoy" valor={String(hoy.length)} nota="en las ligas visibles" a="/partidos" />
        <Indicador titulo="Con pronóstico propio" valor={String(conPron)} nota="el bot tiene histórico de estos equipos" a="/partidos" />
        <Indicador titulo="Ligas con modelo" valor={String(ligas.filter((l) => l.disponible).length)} nota="simulables hoy" a="/ligas" />
        {rol === "admin" && auto ? (
          <Indicador titulo="Modo automático" valor={auto.activo ? "Activo" : "En pausa"} nota={auto.guardado ? `${auto.guardado.pronosticos_24h} pronósticos guardados en 24 h` : "trabaja solo"} a="/automatico" />
        ) : (
          <Indicador titulo="Evaluados" valor={tr === undefined ? "…" : String(tr?.n ?? 0)} nota="pronósticos con resultado real" a="/estado" />
        )}
      </section>

      <section className="space-y-3" aria-label="Próximos días">
        <h2 className="text-lg">Próximos 10 días</h2>
        <TiraDias dias={dias} activo="" conteo={conteoDias} onElegir={(iso) => navegar(`/partidos?fecha=${iso}`)} />
      </section>

      <section className="space-y-3">
        <h2 className="text-lg">Hoy en tus ligas</h2>
        {partidos === null ? <p className="text-sm text-text-muted">Cargando…</p>
          : hoy.length === 0 ? <p className="panel p-4 text-sm text-text-muted">Hoy no hay partidos en las ligas visibles. Mira «Todas» en <Link className="text-accent underline" to="/partidos">Partidos</Link>.</p>
          : <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{hoy.slice(0, 6).map((f) => <TarjetaPartido key={f.id} f={f} />)}</div>}
      </section>

      {ligas.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg">Ligas</h2>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {ligas.filter((l) => l.disponible).map((l) => (
              <Link key={l.slug} to={`/liga/${l.slug}`} className="panel tarjeta flex min-w-36 flex-col items-center gap-1 px-4 py-4 text-center no-underline">
                <b className="text-sm">{l.nombre}</b>
                <small className="text-xs text-text-muted">{l.temporada ?? ""}</small>
              </Link>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
