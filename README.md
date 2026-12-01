<p align="center">
  <img src="./art/logo.png" width="220" alt="Logo de Laplace">
</p>

<h1 align="center">Laplace</h1>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/licencia-AGPL--3.0-blue.svg" alt="Licencia AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/pron%C3%B3stico-no%20apuestas-success.svg" alt="Pronóstico, no apuestas">
  <img src="https://img.shields.io/badge/plataforma-Windows%20%7C%20Linux%20%7C%20WSL-informational.svg" alt="Plataformas: Windows, Linux y WSL">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB.svg" alt="Python 3.13">
  <a href="#cómo-se-hizo-"><img src="https://img.shields.io/badge/hecho%20con-Claude%20Code-D97757.svg" alt="Hecho con Claude Code"></a>
  <a href="#estado-del-proyecto-"><img src="https://img.shields.io/badge/estado-en%20desarrollo-orange.svg" alt="En desarrollo"></a>
</p>

<p align="center"><strong>⚽ Pronósticos de fútbol que te dicen de dónde sale cada número — con bot de Telegram, agente de chat, web y PWA.</strong></p>

Laplace junta en un solo proyecto un motor estadístico (un modelo propio de ratings Elo y tasas de gol con regresión logística jerárquica, el modelo histórico Dixon-Coles y las cuotas del mercado sin margen, más un simulador de temporadas), un bot de Telegram, un agente de chat, una web y una PWA. La idea es sencilla: que un pronóstico venga con su evidencia, y que si faltan datos el sistema lo diga en vez de inventarse una cifra bonita.

## 🚫🎰 Aquí se pronostica, no se apuesta

Laplace **no es una casa de apuestas** y nunca lo va a ser: no recibe dinero, no intermedia apuestas, no guarda fondos y no te pide nada a cambio de un resultado. Las cuotas del mercado son solo un **insumo estadístico** del análisis, no una oferta. Esto es una herramienta para **ver pronósticos y entender el análisis**, nada más. Tampoco garantiza aciertos: el fútbol sorprende, y un pronóstico es una probabilidad, no una promesa.

## Estado del proyecto 🚧

Está en desarrollo activo y se construye con calma, a ratos libres: puede tener cosas por pulir y partes que funcionan mejor que otras. Si algo falla, [abre un issue](../../issues): un reporte real ayuda mucho más que cualquier opinión.

## Cómo se hizo 🤝🤖

El código de Laplace lo escribió **[Claude Code](https://claude.com/claude-code)** (de Anthropic) trabajando en pareja con el creador del proyecto, que hizo de **arquitecto**: decide qué se construye y cómo, y revisa y prueba lo que se entrega. Es un proyecto de código abierto asistido por IA, y lo decimos tal cual.

## Qué puede hacer 🔥

🎯 **Pronósticos con evidencia.** Cada resultado trae su *nivel de evidencia* (de N4, histórico + cuotas, hasta N0, sin pronóstico propio) y los módulos que lo sostienen. Si un partido no tiene con qué pronosticarse, te explica por qué en lugar de rellenar ([cómo funciona](docs/motor-de-pronostico.md)).

📊 **Se mide contra referencias reales.** La tasa base de la liga y las cuotas sin margen son el listón; las métricas son RPS y log-loss, y la evaluación no mira el futuro (walk-forward). Si un modelo no mejora al mercado, no entra.

🤖 **Bot de Telegram.** `/juegos` para elegir día, liga y partido, `/hoy` con lo que sí tiene pronóstico, `/top` con los Top Picks del día y `/stats` con el rendimiento real del bot ([comandos](docs/telegram-y-agente.md)).

🧠 **IA que explica, no que inventa probabilidades.** Gemini primero para los análisis y Ollama Cloud primero para el agente, con respaldo en Groq, OpenRouter y Claude (el orden se configura). La IA redacta y contrasta; las probabilidades salen del motor.

💬 **Un agente de chat.** Consulta las herramientas deportivas del backend, recuerda tu contexto y deja trazadas sus acciones. Funciona por la web, la PWA y su propio bot de Telegram.

🌐📱 **Web y PWA.** La web se sirve sola desde el backend y la PWA está pensada para el móvil ([detalles](docs/web-y-pwa.md)). Desde Estadísticas se pueden descargar en CSV los últimos pronósticos ya verificados (con sesión).

🧰 **Instalación que se encarga de todo.** Un `instalar.bat` (o `instalar.sh`) descarga su propio Python —y Node, si hace falta—, verifica cada descarga con SHA-256 y lo deja todo dentro de la carpeta, sin tocar tu sistema y sin permisos de administrador.

🔑 **Configurar tus APIs sin sufrir.** `configurar` detecta qué claves tienes, prueba cada API con una llamada gratuita (✓ / ✗ / ⚠), te da el enlace para conseguir cada clave y la guarda por ti, sin mostrarla. Lo puedes abrir cuando quieras para cambiar claves o proveedores; el panel web trae la misma pantalla.

🔐 **Tus secretos son tuyos.** Las claves viven en un `.env` que nunca se sube a git ni se muestra en pantalla; el instalador las pide sin eco.

## El modelo de Laplace 🧠

Laplace tiene un **modelo propio de pronóstico de fútbol** que se puede usar solo, sin Telegram ni la web:

- **Qué es.** Un modelo estadístico (ratings Elo y tasas de gol con memoria, con una regresión logística jerárquica por liga). **No es un modelo de lenguaje:** calcula probabilidades, no las inventa. Se combina con las cuotas del mercado sin margen cuando existen y con el modelo histórico Dixon-Coles.
- **Entrada.** `local` y `visitante` (obligatorios) y, opcionales, `liga`, `pais` (distingue la Serie B de Brasil de la de Italia), `liga_id` y `cuotas`.
- **Salida.** Probabilidades 1X2 que suman 1, goles esperados, marcadores, ambos marcan y más o menos goles (solo los mercados que superaron a la tasa base fuera de muestra), una confianza y la fuente del pronóstico (`modelo_laplace`, `dixon_coles_historico` o `referencia_de_liga`). Si no hay base para opinar, dice por qué.
- **Cómo usarlo.** Por HTTP (`POST /api/v1/ml/predict`), por línea de comandos (`python backend/scripts/modelo_laplace.py predecir --entrada partidos.csv --salida pronosticos.csv`) o como biblioteca (`servicio.pronosticar_partido`). El simulador de temporadas (campeón, copa, descenso) usa un núcleo en Rust con respaldo en Go y Python.
- **Qué tan bueno es, sin adornos.** En 44.289 partidos de prueba de 49 ligas mejora claramente a la tasa base (log loss 1,0214 frente a 1,0712), empata con el Dixon-Coles y **no supera al mercado** donde hay cuotas: su valor es la independencia, la cobertura donde no hay cuotas y la calibración. Cada cambio se mide contra la tasa base y el mercado antes de usarse.
- **Qué no trae.** Los datos y los modelos entrenados no están en este repositorio (ver más abajo).

Detalle: [cómo funciona de punta a punta](docs/arquitectura/COMO_FUNCIONA.md) y [modelo Laplace](docs/backend/MODELO_LAPLACE.md). Para probarlo con datos propios o inventados sin tocar nada está el [sandbox](sandbox/README.md). El modelo tiene sus propios [términos de uso](docs/terminos-del-modelo.md) (solo regulan el modelo, no el código).

## Empezar rápido ⚡

Laplace vive en **una carpeta llamada `laplace`** dentro de tu carpeta personal: `C:\Users\<tu usuario>\laplace` en Windows, `~/laplace` en Linux, macOS y WSL, y `$HOME/Laplace` en Termux. Ahí quedan también tu `.env`, tu base de datos y el entorno de Python, así que no la borres. Evita Documentos u otras carpetas que se sincronizan con OneDrive, y en WSL clónala **en el disco de Linux** (`~/laplace`), no en `/mnt/c`: es unas 40 veces más lento al crear archivos.

Un comando clona el repositorio y ejecuta el instalador (Python propio, dependencias, `.env` y base de datos; unos 20 segundos más tu conexión):

**Windows (PowerShell)**
```powershell
git clone https://github.com/Honkonx/laplace.git "$HOME\laplace"; if ($?) { & "$HOME\laplace\instalar.bat" }
```
**Windows (cmd)**
```bat
git clone https://github.com/Honkonx/laplace.git "%USERPROFILE%\laplace" && "%USERPROFILE%\laplace\instalar.bat"
```
**Git Bash (Windows)**
```bash
git clone https://github.com/Honkonx/laplace.git ~/laplace && ~/laplace/instalar.bat
```
**Linux, macOS y WSL**
```bash
git clone https://github.com/Honkonx/laplace.git ~/laplace && bash ~/laplace/instalar.sh
```
**Termux (Android ARM64)**
```bash
pkg install -y git && git clone https://github.com/Honkonx/laplace.git "$HOME/Laplace" && bash "$HOME/Laplace/instalar-termux.sh"
```
El instalador de Termux prepara el entorno y el proyecto; con `--con-web` compila también la web y la PWA. Elige solo si quieres forzar un modo: `--modo nativo`, `--modo proot` o `--modo udocker`; en un Termux sin el repositorio glibc usa `proot` o agrega `--glibc`. Detalle: [Laplace en Termux](docs/termux/INDEX.md) · [Cloudflare en Termux](docs/termux/CLOUDFLARE_TERMUX.md).

¿Windows sin git? Instálalo con `winget install --id Git.Git` o descarga el `.zip` del botón **Code** y descomprímelo en `C:\Users\<tu usuario>\laplace`.

Después, **desde esa carpeta** (`cd ~/laplace`, o `cd $HOME\laplace` en PowerShell):

| | Windows | Linux / macOS / WSL |
|---|---|---|
| 2. Configurar tus APIs | `.\configurar.bat` | `./configurar.sh` |
| 3. Iniciar | `.\iniciar.bat` | `./iniciar.sh` |
| 4. Abrir | <http://127.0.0.1:9001/> | <http://127.0.0.1:9001/> |

En **Termux**, desde `$HOME/Laplace`: `./configurar-termux.sh` y `./iniciar-termux.sh` (web en 9001; PWA en 9004 si compilaste con `--con-web`). `./termux/cloudflare.sh` controla el túnel.

La instalación **no compila la web ni la PWA**: el backend, el bot de Telegram y el agente funcionan igual y `http://127.0.0.1:9001/` explica cómo agregarlas. Para tenerlas (descarga Node y compila, unos 2 minutos más): `instalar.bat -ConWeb` en Windows o `./instalar.sh --con-web` en Linux. La web (`http://127.0.0.1:9001/`) y la PWA (`http://127.0.0.1:9004/`) se abren en `localhost` sin configurar nada. Para publicarlas con tu propio dominio por Cloudflare Tunnel hay una guía aparte: [Windows](docs/deploy/CLOUDFLARE_WINDOWS.md) · [Linux](docs/deploy/CLOUDFLARE_LINUX.md).

`iniciar` te avisa si falta algo clave y abre el navegador. Para apagar, ver el estado o revisar la instalación está `laplace.bat` (`detener`, `estado`, `doctor`). La receta completa —configurar tus claves, primer uso, actualizar— está en **[guia.md](guia.md)**, y lo que necesitas antes de empezar, en **[requisitos.md](requisitos.md)**.

## Qué no trae este repositorio 🧩

Para que no te sorprenda: **no incluye datos históricos ni modelos entrenados**. Salen de fuentes con licencias propias y cada quien debe usar las suyas. Sin modelo propio, el motor trabaja con las **cuotas** (necesitas una clave de The Odds API, hay plan gratis); sin cuotas tampoco, el partido queda como «sin pronóstico propio» y el bot te lo dice con sus motivos. Si quieres entrenar tu propio modelo, está explicado en [docs/motor-de-pronostico.md](docs/motor-de-pronostico.md).

## Qué hay en la carpeta 🗂️

| Carpeta | Qué encuentras |
|---|---|
| [`instalar`](instalar.bat) · [`configurar`](configurar.bat) · [`iniciar`](iniciar.bat) (`.bat` / `.sh`) · [`laplace`](laplace.bat) | Instalar, poner tus claves, encender y controlar Laplace |
| [`install/`](install/) | Instalador, asistente de claves, versiones y huellas de los runtimes |
| [`backend/`](backend/) | API (FastAPI), bot de Telegram, motor de pronóstico, base de datos, agente, guías y pruebas |
| [`frontend/`](frontend/) | La web (React + Vite) |
| [`pwa/`](pwa/) | La PWA (React + Vite) |
| [`docs/`](docs/INDEX.md) | Documentación (arquitectura, backend, agente, web y despliegue) |
| [`sandbox/`](sandbox/README.md) | Entorno simulado: repetir el pasado a ciegas, inventar ligas con verdad conocida y entrenar con datos propios sin tocar el sistema |
| [`.claude/`](.claude/) | Una selección técnica de reglas, un agente y skills de uso general con las que se trabajó con Claude Code |

## Pruebas 🧪

Más de cuatro mil pruebas automáticas: `pytest` para `backend/tests` y `backend/agents/tests`, y `pnpm test` en `frontend/` y `pwa/`. Para Node se usa **pnpm**, no npm.

## Documentación 📚

[Primeros pasos](docs/primeros-pasos.md) · [Guía paso a paso](guia.md) · [Requisitos](requisitos.md) · [Configuración del `.env`](docs/configuracion.md) · [Arquitectura](docs/arquitectura/VISION_GENERAL.md) · [Motor de pronóstico](docs/motor-de-pronostico.md) · [Telegram y agente](docs/telegram-y-agente.md) · [Web y PWA](docs/web-y-pwa.md) · [Cloudflare en Windows](docs/deploy/CLOUDFLARE_WINDOWS.md) · [Cloudflare en Linux](docs/deploy/CLOUDFLARE_LINUX.md) · [Laplace en Termux](docs/termux/INDEX.md) · [Cloudflare en Termux](docs/termux/CLOUDFLARE_TERMUX.md) · [Seguridad y datos](docs/seguridad-y-datos.md) · [Glosario](docs/GLOSARIO.md) · [Sandbox](sandbox/README.md)

## Contribuir 🙌

¿Quieres aportar? Lee [CONTRIBUTING.md](CONTRIBUTING.md): ahí está el flujo, qué correr antes de enviar y las reglas del proyecto.

## Créditos 🙏

Laplace se apoya en un montón de software libre: [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy](https://www.sqlalchemy.org/), [Alembic](https://alembic.sqlalchemy.org/), [python-telegram-bot](https://python-telegram-bot.org/), [APScheduler](https://apscheduler.readthedocs.io/), [React](https://react.dev/), [Vite](https://vitejs.dev/), [Tailwind CSS](https://tailwindcss.com/), [uv](https://docs.astral.sh/uv/) y [pnpm](https://pnpm.io/). Gracias a todas esas comunidades.

## Licencia 📄

[GNU AGPL-3.0](./LICENSE).
