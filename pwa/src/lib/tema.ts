/* Apariencia = estilo (Atardecer, Boletín, Esmeralda, Cancha, Marcador o Laboratorio) × modo (claro, oscuro o el del sistema).
   Se guarda en el navegador y se aplica en <html> con tres atributos: data-estilo, data-modo y data-theme (este último, por compatibilidad: "light" o "dark").
   Las doce paletas (6 estilos × 2 modos) viven en apariencia.css; la interfaz es la misma en todas, solo cambian colores, tipografía, formas y ambiente. */
export type PreferenciaTema = "auto" | "claro" | "oscuro";
export type Estilo = "atardecer" | "boletin" | "esmeralda" | "cancha" | "marcador" | "laboratorio";
export type Modo = "light" | "dark";

export const ESTILOS: Record<Estilo, { nombre: string; detalle: string }> = {
  atardecer: { nombre: "Atardecer", detalle: "Cristal y degradados de estadio al anochecer" },
  boletin: { nombre: "Boletín", detalle: "Editorial de datos, limpio y de mucho contraste" },
  esmeralda: { nombre: "Esmeralda", detalle: "Grafito con verde esmeralda, moderno y denso" },
  cancha: { nombre: "Cancha", detalle: "Verde césped y blanco, formas muy redondeadas" },
  marcador: { nombre: "Marcador", detalle: "Casi negro y ámbar, tipografía de tablero" },
  laboratorio: { nombre: "Laboratorio", detalle: "Técnico y sobrio, los intervalos primero" },
};

const CLAVE = "laplace_pwa_tema";
const CLAVE_ESTILO = "laplace_pwa_estilo";
const ESTILO_POR_DEFECTO: Estilo = "esmeralda";
const TEMA_POR_DEFECTO: PreferenciaTema = "oscuro";   // el oscuro es el de partida; «Auto» y «Claro» se eligen y se recuerdan

export function leerTema(): PreferenciaTema {
  try {
    const v = localStorage.getItem(CLAVE);
    return v === "claro" || v === "oscuro" || v === "auto" ? v : TEMA_POR_DEFECTO;
  } catch {
    return TEMA_POR_DEFECTO;
  }
}

export function leerEstilo(): Estilo {
  try {
    const v = localStorage.getItem(CLAVE_ESTILO);
    return v !== null && Object.hasOwn(ESTILOS, v) ? (v as Estilo) : ESTILO_POR_DEFECTO;
  } catch {
    return ESTILO_POR_DEFECTO;
  }
}

/** El modo que de verdad se ve: "auto" sigue al sistema. */
export function modoResuelto(pref: PreferenciaTema): Modo {
  if (pref === "claro") return "light";
  if (pref === "oscuro") return "dark";
  try {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  } catch {
    return "light";
  }
}

/** Cambio suave: durante unos instantes todo se funde en vez de saltar de una paleta a otra. */
function fundir(): void {
  const raiz = document.documentElement;
  raiz.classList.add("cambiando-tema");
  window.setTimeout(() => raiz.classList.remove("cambiando-tema"), 450);
}

const COLOR_BARRA: Record<string, string> = {
  "atardecer:dark": "#1b1340", "atardecer:light": "#f7f0fb", "boletin:light": "#eceff6", "boletin:dark": "#07080c",
  "esmeralda:dark": "#0b0d0c", "esmeralda:light": "#eef5f1", "cancha:light": "#f3f6f1", "cancha:dark": "#0d1410",
  "marcador:dark": "#0d0f12", "marcador:light": "#f2f3f5", "laboratorio:light": "#f5f6f8", "laboratorio:dark": "#0c1116",
};

export function aplicarApariencia(pref: PreferenciaTema, estilo: Estilo, animar = false): void {
  const raiz = document.documentElement;
  if (animar) fundir();
  const modo = modoResuelto(pref);
  raiz.setAttribute("data-estilo", estilo);
  raiz.setAttribute("data-modo", modo);
  raiz.setAttribute("data-theme", modo);
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", COLOR_BARRA[`${estilo}:${modo}`] ?? "#1b1340");
}

function guardar(clave: string, valor: string | null): void {
  try {
    if (valor === null) localStorage.removeItem(clave);
    else localStorage.setItem(clave, valor);
  } catch {
    // sin almacenamiento (modo privado): vale solo para esta visita
  }
}

export function aplicarTema(pref: PreferenciaTema): void {
  guardar(CLAVE, pref);
  aplicarApariencia(pref, leerEstilo(), true);
}

export function aplicarEstilo(estilo: Estilo): void {
  guardar(CLAVE_ESTILO, estilo);
  aplicarApariencia(leerTema(), estilo, true);
}

/** Aplica lo guardado y, si el modo es «auto», reacciona cuando el sistema pasa de claro a oscuro. Devuelve cómo dejar de escuchar. */
export function iniciarApariencia(): () => void {
  aplicarApariencia(leerTema(), leerEstilo());
  try {
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const alCambiar = () => { if (leerTema() === "auto") aplicarApariencia("auto", leerEstilo(), true); };
    mq.addEventListener("change", alCambiar);
    return () => mq.removeEventListener("change", alCambiar);
  } catch {
    return () => undefined;
  }
}
