import { useEffect, useRef } from "react";

/** Fondo del estilo Atardecer oscuro: sol bajo, cuatro focos de estadio que respiran y estrellas que titilan.
 *  Solo dibuja con ese estilo y modo; se detiene con la pestaña oculta y, con «reducir movimiento», pinta un solo cuadro. */
export function FondoAtardecer() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    const x = canvas?.getContext?.("2d");
    if (!canvas || !x) return;
    const raiz = document.documentElement;
    const quieto = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let raf = 0, t = 0, W = 0, H = 0;
    let estrellas: { x: number; y: number; r: number; o: number }[] = [];
    const activo = () => raiz.dataset.estilo === "atardecer" && raiz.dataset.modo === "dark";

    function medir() {
      const k = window.devicePixelRatio || 1;
      W = window.innerWidth; H = window.innerHeight;
      canvas!.width = W * k; canvas!.height = H * k;
      x!.setTransform(k, 0, 0, k, 0, 0);
      let s = 20261117;   // generador propio: las mismas estrellas en cada visita y sin rayas en pantallas angostas
      const azar = () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
      estrellas = Array.from({ length: 64 }, (_, i) => ({ x: azar() * W, y: azar() * H * 0.5, r: 0.5 + azar() * 1.1, o: i * 11 }));
    }
    function dibujar() {
      x!.clearRect(0, 0, W, H);
      estrellas.forEach((e) => { x!.globalAlpha = 0.3 + 0.5 * Math.abs(Math.sin((t + e.o * 40) / 70)); x!.fillStyle = "#fff"; x!.beginPath(); x!.arc(e.x, e.y, e.r, 0, 7); x!.fill(); });
      x!.globalAlpha = 1;
      const sol = x!.createRadialGradient(W * 0.5, H * 0.9, 8, W * 0.5, H * 0.9, Math.max(W, H) * 0.55);
      sol.addColorStop(0, "rgba(255,209,102,.38)"); sol.addColorStop(1, "rgba(255,209,102,0)");
      x!.fillStyle = sol; x!.fillRect(0, 0, W, H);
      [[0.1, 0.96], [0.36, 0.97], [0.64, 0.97], [0.9, 0.96]].forEach(([fx, fy], i) => {
        const px = W * fx, py = H * fy, pulso = 0.55 + 0.25 * Math.sin(t / 55 + i * 1.7), dir = i % 2 ? 1 : -1, largo = H * 0.6;
        const cono = x!.createLinearGradient(px, py, px, py - largo);
        cono.addColorStop(0, `rgba(255,244,214,${0.22 * pulso})`); cono.addColorStop(1, "rgba(255,244,214,0)");
        x!.fillStyle = cono; x!.beginPath(); x!.moveTo(px - 4, py); x!.lineTo(px + 4, py); x!.lineTo(px + dir * W * 0.1 + 56, py - largo); x!.lineTo(px + dir * W * 0.1 - 56, py - largo); x!.closePath(); x!.fill();
        x!.fillStyle = `rgba(255,250,230,${0.6 + 0.3 * pulso})`;
        for (let j = -1; j <= 1; j++) { x!.beginPath(); x!.arc(px + j * 9, py - 2.5, 2.2, 0, 7); x!.fill(); }
      });
    }
    function cuadro() {
      raf = 0;
      if (!activo() || document.hidden) return;
      t += 1; dibujar();
      if (!quieto()) raf = window.requestAnimationFrame(() => { raf = window.requestAnimationFrame(cuadro); });   // ~30 cuadros por segundo: cuida la batería
    }
    function arrancar() {
      canvas!.style.display = activo() ? "block" : "none";
      if (!raf && activo()) { medir(); cuadro(); }
    }
    arrancar();
    const obs = new MutationObserver(arrancar);
    obs.observe(raiz, { attributes: true, attributeFilter: ["data-estilo", "data-modo"] });
    const alRedimensionar = () => { if (activo()) { medir(); if (quieto()) dibujar(); } };
    const alVer = () => { if (!document.hidden) arrancar(); };
    window.addEventListener("resize", alRedimensionar);
    document.addEventListener("visibilitychange", alVer);
    return () => { obs.disconnect(); window.removeEventListener("resize", alRedimensionar); document.removeEventListener("visibilitychange", alVer); if (raf) window.cancelAnimationFrame(raf); };
  }, []);
  return <canvas ref={ref} id="fondo-atardecer" aria-hidden="true" style={{ display: "none" }} />;
}
