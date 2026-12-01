# Web y PWA

## Web (`frontend/`)
React 19 + Vite + Tailwind. **No hace falta compilarla a mano:** `instalar.bat -ConWeb` (o `./instalar.sh --con-web`) compila `frontend/dist` y `pwa/dist`, y el backend sirve la web en <http://127.0.0.1:9001/> (mismo origen, sin CORS). Pantallas: partidos con pronóstico, agente, historial, estado del bot, simulador y administración.

```
cd frontend
pnpm install --frozen-lockfile
pnpm dev        # http://localhost:9002 (apunta al backend en 9001)
pnpm test       # pruebas
pnpm exec tsc -b && pnpm build
```
La web usa JWT; nunca envía `x-kairos-key`. El service worker no cachea `index.html` ni `sw.js`; los archivos con hash en el nombre son inmutables.

## PWA (`pwa/`)
Misma pila, pensada para el móvil: inicio, calendario, Top Picks, agente, simulador y perfil. Mismos comandos (`pnpm dev` en el puerto 9003).

Las interfaces son Telegram, la web y la PWA.
