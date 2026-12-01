import { useCallback, useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import { textoPsi } from "@/lib/psi";
import { obtenerEventosOps, obtenerSenalesOps, type EventoOps, type EventosOps, type SenalesOps } from "@/lib/ops";
import { CuotasTopes } from "@/components/CuotasTopes";
import { HoyPorFuente } from "@/components/HoyPorFuente";
import { ModoAutomatico } from "@/components/ModoAutomatico";

const REFRESCO_MS = 30_000;

function desde(iso: string | null): string {
  if (!iso) return "—";
  const t = Date.parse(iso.includes("T") || iso.endsWith("Z") ? iso : `${iso.replace(" ", "T")}Z`);
  if (Number.isNaN(t)) return iso;
  const min = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (min < 60) return `hace ${min} min`;
  if (min < 2880) return `hace ${Math.round(min / 60)} h`;
  return `hace ${Math.round(min / 1440)} días`;
}

function Bloque({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section className="space-y-2" aria-label={titulo}>
      <h2 className="text-base">{titulo}</h2>
      {children}
    </section>
  );
}

function Semaforo({ abiertos }: { abiertos: EventoOps[] }) {
  const criticos = abiertos.some((e) => e.nivel === "critico");
  const color = criticos ? "bg-conf-baja" : abiertos.length ? "bg-conf-media" : "bg-conf-alta";
  const nivel = criticos ? "Crítico" : abiertos.length ? "Avisos" : "Todo bien";
  const frase = abiertos.length === 0 ? "Todo en orden" : `${abiertos.length} ${abiertos.length === 1 ? "evento abierto" : "eventos abiertos"}`;
  return (
    <div className="flex items-center gap-3 rounded-xl border border-border bg-surface px-4 py-3" role="status">
      <span className={`h-4 w-4 shrink-0 rounded-full ${color}`} aria-label={nivel} />
      <p className="font-medium">{frase}</p>
    </div>
  );
}

function FilaEvento({ e }: { e: EventoOps }) {
  const color = e.nivel === "critico" ? "text-conf-baja" : e.nivel === "aviso" ? "text-conf-media" : "text-text-muted";
  const respuesta = e.pendiente ? "Espera tu respuesta en Telegram" : (e.accion ?? e.decision ?? "Sin acción");
  return (
    <li className="rounded-lg border border-border px-3 py-2 text-sm">
      <p className={`font-medium ${color}`}>{e.titulo}</p>
      {e.detalle && <p className="truncate text-text-muted">{e.detalle}</p>}
      <p className="text-xs text-text-dim">
        Desde {desde(e.primera_vez)} · {e.veces} {e.veces === 1 ? "vez" : "veces"} · {respuesta}
      </p>
    </li>
  );
}

function Cuotas({ cuotas }: { cuotas: SenalesOps["cuotas"] }) {
  const filas = Object.entries(cuotas);
  if (filas.length === 0) return <p className="text-sm text-text-muted">Sin lecturas todavía.</p>;
  return (
    <ul className="space-y-2">
      {filas.map(([fuente, c]) => {
        const pct = c.pct_restante == null ? null : Math.round(c.pct_restante * 100);
        const rojo = c.agotada || (pct != null && pct <= 10);
        return (
          <li key={fuente} className="text-sm">
            <div className="flex justify-between">
              <span>{fuente}</span>
              <span className={rojo ? "text-conf-baja" : "text-text-muted"}>
                {c.agotada ? "Agotada" : pct == null ? "—" : `${pct} %`}
              </span>
            </div>
            <div
              className="mt-1 h-1.5 overflow-hidden rounded bg-surface-light"
              role="progressbar"
              aria-label={`Cuota de ${fuente}`}
              aria-valuenow={pct ?? 0}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div className={`h-full ${rojo ? "bg-conf-baja" : "bg-conf-alta"}`} style={{ width: `${pct ?? 0}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function ResumenModelo({ m }: { m: SenalesOps["modelo"] }) {
  const deriva = m.deriva == null ? "sin lectura" : m.deriva.alarma ? `alarma (PSI ${textoPsi(m.deriva.psi)})` : `sin alarma (PSI ${textoPsi(m.deriva.psi)})`;
  const cadena = m.cadena == null ? "sin lectura" : m.cadena.ok ? "íntegra" : `rota${m.cadena.detalle ? ` — ${m.cadena.detalle}` : ""}`;
  return (
    <ul className="space-y-1 text-sm">
      <li className={m.deriva?.alarma ? "text-conf-baja" : "text-text-muted"}>Deriva: {deriva}</li>
      <li className={m.cadena && !m.cadena.ok ? "text-conf-baja" : "text-text-muted"}>Cadena: {cadena}</li>
    </ul>
  );
}

function estadoFuente(f: SenalesOps["fuentes"][number]): string {
  if (!f.configurada) return "Sin configurar";
  if (f.saludable === false) return "No saludable";
  return f.saludable ? "Saludable" : "Sin verificar";
}

function Contenido({ s, ev }: { s: SenalesOps; ev: EventosOps }) {
  const atrasados = s.scheduler.trabajos.filter((t) => t.atrasado);
  const ver = s.verificacion;
  return (
    <div className="space-y-6">
      <ModoAutomatico />
      <HoyPorFuente />
      <CuotasTopes />

      <Semaforo abiertos={ev.abiertos} />

      <Bloque titulo="Eventos abiertos">
        {ev.abiertos.length === 0 ? (
          <p className="text-sm text-text-muted">Ninguno.</p>
        ) : (
          <ul className="space-y-2">{ev.abiertos.map((e) => <FilaEvento key={e.id} e={e} />)}</ul>
        )}
      </Bloque>

      <Bloque titulo="Cuotas"><Cuotas cuotas={s.cuotas} /></Bloque>

      <Bloque titulo="Fuentes">
        <ul className="space-y-1 text-sm">
          {s.fuentes.map((f) => (
            <li key={f.fuente} className="flex justify-between">
              <span>{f.fuente}</span>
              <span className={f.configurada && f.saludable === false ? "text-conf-baja" : "text-text-muted"}>{estadoFuente(f)}</span>
            </li>
          ))}
          {s.fuentes.length === 0 && <li className="text-text-muted">Sin fuentes.</li>}
        </ul>
      </Bloque>

      <Bloque titulo="Trabajos">
        {atrasados.length === 0 ? (
          <p className="text-sm text-text-muted">Todos al día.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {atrasados.map((t) => (
              <li key={t.nombre} className="flex justify-between text-conf-media">
                <span>{t.nombre}</span>
                <span>último ok {desde(t.ultimo_exitoso_en)}</span>
              </li>
            ))}
          </ul>
        )}
      </Bloque>

      <Bloque titulo="Verificación">
        <p className="text-sm text-text-muted">
          {ver.por_estado.pendiente ?? 0} pendientes · {ver.por_estado.final ?? 0} cerrados ·{" "}
          <span className={ver.atrasadas > 0 ? "text-conf-media" : ""}>{ver.atrasadas} atrasadas</span>
        </p>
      </Bloque>

      <Bloque titulo="Modelo"><ResumenModelo m={s.modelo} /></Bloque>

      <Bloque titulo="Recursos">
        <p className="text-sm text-text-muted">
          Disco libre: {s.recursos.disco_libre_gb ?? "—"} GB · Base: {s.recursos.base_mb ?? "—"} MB
        </p>
      </Bloque>

      <Bloque titulo="Resueltos recientes">
        {ev.resueltos.length === 0 ? (
          <p className="text-sm text-text-muted">Ninguno.</p>
        ) : (
          <ul className="space-y-1 text-sm text-text-muted">
            {ev.resueltos.slice(0, 10).map((e) => (
              <li key={e.id}>{e.titulo} · resuelto {desde(e.resuelto_en)}</li>
            ))}
          </ul>
        )}
      </Bloque>
    </div>
  );
}

// Solo lectura: las aprobaciones se responden por Telegram.
export function Sistema() {
  const [datos, setDatos] = useState<{ senales: SenalesOps; eventos: EventosOps } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [prohibido, setProhibido] = useState(false);

  const cargar = useCallback(async () => {
    try {
      const [senales, eventos] = await Promise.all([obtenerSenalesOps(), obtenerEventosOps()]);
      setDatos({ senales, eventos });
      setError(null);
      setProhibido(false);
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) setProhibido(true);
      else setError(e instanceof ApiError ? e.message : "No se pudo cargar la información.");
    }
  }, []);

  useEffect(() => {
    void cargar();
    const id = setInterval(() => void cargar(), REFRESCO_MS);
    return () => clearInterval(id);
  }, [cargar]);

  if (prohibido) return <p className="text-text-muted">Solo administradores</p>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl">Sistema</h1>
      <div className="flex items-center justify-between">
        <p className="text-xs text-text-dim">Se actualiza cada 30 s.</p>
        <button onClick={() => void cargar()} className="min-h-11 rounded-lg border border-border px-3 text-sm hover:bg-surface">
          Actualizar
        </button>
      </div>
      {error && <p role="alert" className="text-conf-baja">{error}</p>}
      {!datos && !error && <p className="text-text-muted">Cargando…</p>}
      {datos && <Contenido s={datos.senales} ev={datos.eventos} />}
    </div>
  );
}
