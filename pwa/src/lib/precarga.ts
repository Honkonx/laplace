// Las pantallas pesadas (Temporadas, Administración, Agente) se cargan al abrirlas para que el primer arranque traiga menos código. El service worker guarda cada fragmento la primera vez
// que se pide; sin esto, una pantalla que nunca se abrió con conexión no abriría sin ella. Aquí se piden en reposo, cuando la app ya está pintada, y quedan en caché sin estorbar el arranque.
const PANTALLAS = [() => import("@/pages/Simulador"), () => import("@/pages/Admin"), () => import("@/pages/Agente")];

type ConReposo = Window & { requestIdleCallback?: (cb: () => void, opciones?: { timeout: number }) => number };

export function precargarPantallasPerezosas(): void {
  if (typeof window === "undefined") return;
  const bajar = () => PANTALLAS.forEach((cargar) => void cargar().catch(() => undefined)); // sin red no pasa nada: se pedirán al abrirlas
  const ventana = window as ConReposo;
  if (ventana.requestIdleCallback) ventana.requestIdleCallback(bajar, { timeout: 5000 });
  else window.setTimeout(bajar, 3000);
}
