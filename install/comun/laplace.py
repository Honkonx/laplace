"""install/comun/laplace.py — control de Laplace (backend + agente), igual en Windows y Linux.

  laplace iniciar [--lan] [--sin-agente] [--avisar] [--abrir]
                                            enciende backend/web (9001: API, bot y planificador), PWA estática si está compilada (9004) y agente (9100);
                                            --avisar revisa antes lo mínimo para tener pronósticos y ofrece configurarlo; --abrir abre la web al terminar
  laplace configurar [...]                  detecta, prueba y configura las APIs (ver install/comun/configurar.py)
  laplace detener                           los apaga
  laplace reiniciar                         detener + iniciar
  laplace estado                            qué está encendido y si responde
  laplace logs [backend|pwa|agente|cloudflared] [-n 40] últimas líneas del registro
  laplace doctor [--red]                    diagnóstico completo (backend/scripts/doctor.py)
  laplace tunnel iniciar|estado|detener|logs controla el conector Cloudflare (optativo)
  laplace abrir                             abre la web en el navegador
  laplace cuotas [fijar <tope> <N|sin-limite> [--confirmo]] [restablecer [tope]] [ayuda]
                                            ve y ajusta los topes de consumo de las fuentes (también con el backend apagado)

Los procesos quedan en segundo plano (sin ventana), con su PID en runtime/pids/ y sus registros en backend/logs/. Por defecto solo
escuchan en 127.0.0.1; `--lan` los abre a la red local (otra PC, el celular) y lo dice. Solo librería estándar.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PIDS = RAIZ / "runtime" / "pids"
LOGS = RAIZ / "backend" / "logs"
ES_WINDOWS = os.name == "nt"

# Los puertos se pueden cambiar por servicio. `frontend/` comparte API en 9001; `pwa/` y el proceso
# independiente del agente tienen sus propios orígenes en 9004 y 9100. El 9003 queda para Vite de la PWA en desarrollo.
SERVICIOS = {
    # Microservicio en Go del simulador (opcional: solo se enciende si existen `simd` y el núcleo de Rust; ver `_orden_simulador`). Va primero: el backend necesita su URL.
    "simulador": {"modulo": "", "puerto": int(os.getenv("LAPLACE_PUERTO_SIMULADOR", "9200")), "descripcion": "servicio del simulador (Go sobre el núcleo de Rust)"},
    "backend": {"modulo": "backend.api.main:app", "puerto": int(os.getenv("LAPLACE_PUERTO_BACKEND", "9001")), "descripcion": "API, bot de Telegram, planificador y web"},
    "pwa": {"modulo": "backend.api.pwa_estatica:app", "puerto": int(os.getenv("LAPLACE_PUERTO_PWA", "9004")), "descripcion": "PWA estática"},
    "agente": {"modulo": "backend.api.agent_main:app", "puerto": int(os.getenv("LAPLACE_PUERTO_AGENTE", "9100")), "descripcion": "agente de chat"},
}


def _orden_simulador() -> tuple[list[str], dict[str, str]] | None:
    """Comando y variables del microservicio `simd`, o None si faltan él o el núcleo de Rust (entonces el simulador usa el binario directo o Python)."""
    ext = ".exe" if ES_WINDOWS else ""
    simd, nucleo = RAIZ / "modelo" / "go" / "bin" / f"simd{ext}", RAIZ / "modelo" / "rust" / "bin" / f"lsim{ext}"
    if not (simd.is_file() and nucleo.is_file()) or os.environ.get("LAPLACE_MOTOR_SIM", "").lower() == "python":
        return None
    return [str(simd)], {"LAPLACE_SIMD_ADDR": f"127.0.0.1:{SERVICIOS['simulador']['puerto']}", "LAPLACE_SIMD_NUCLEO": str(nucleo)}


def _vivo(pid: int) -> bool:
    if ES_WINDOWS:
        import ctypes
        kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
        proceso = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not proceso:
            return False
        codigo = ctypes.c_ulong()
        kernel.GetExitCodeProcess(proceso, ctypes.byref(codigo))
        kernel.CloseHandle(proceso)
        return codigo.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _es_cloudflared(pid: int) -> bool:
    """Confirma que el PID guardado pertenece al conector iniciado por este control."""
    archivo_token = _archivo_token_cloudflare()
    if archivo_token is None:
        return False
    if ES_WINDOWS:
        try:
            script = (
                f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}'; "
                "if ($p) { [Console]::Write($p.CommandLine) }"
            )
            resultado = subprocess.run(
                ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=5, check=False,
            )
            linea = resultado.stdout.casefold()
            return (
                resultado.returncode == 0
                and "cloudflared.exe" in linea
                and "--token-file" in linea
                and str(archivo_token).casefold() in linea
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
    try:
        argumentos = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        return False
    ejecutable = Path(argumentos[0].decode("utf-8", errors="replace")).name.casefold() if argumentos[0] else ""
    argumentos_texto = [arg.decode("utf-8", errors="replace") for arg in argumentos]
    try:
        indice_token = argumentos_texto.index("--token-file")
    except ValueError:
        return False
    return (
        ejecutable == "cloudflared"
        and "tunnel" in argumentos_texto
        and "run" in argumentos_texto
        and indice_token + 1 < len(argumentos_texto)
        and Path(argumentos_texto[indice_token + 1]) == archivo_token
    )


def _leer_pid(nombre: str) -> int | None:
    ruta = PIDS / f"{nombre}.pid"
    try:
        return int(ruta.read_text().strip())
    except (OSError, ValueError):
        return None


def _responde(puerto: int, ruta: str = "/health") -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}{ruta}", timeout=3) as r:  # noqa: S310
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def _ip_local() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no envía nada: solo elige la interfaz de salida
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def _origenes_cors(extra: str) -> str:
    actuales = ""
    env = RAIZ / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if linea.startswith("CORS_ORIGINS="):
                actuales = linea.split("=", 1)[1].strip()
                if len(actuales) >= 2 and actuales[0] == actuales[-1] and actuales[0] in ("\"", "'"):
                    actuales = actuales[1:-1]
                break
    lista = [o.strip() for o in actuales.split(",") if o.strip()]
    return ",".join(lista + ([extra] if extra and extra not in lista else []))


def _es_interactivo() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def configurar(argumentos: list[str] | None = None) -> int:
    return subprocess.call([sys.executable, str(RAIZ / "install" / "comun" / "configurar.py"), *(argumentos or [])])  # noqa: S603


def avisar_antes_de_iniciar() -> None:
    """Sin red: dice qué falta para tener pronósticos y, si hay terminal, ofrece abrir `configurar`. Nunca bloquea el arranque."""
    for ruta in (str(RAIZ), str(Path(__file__).resolve().parent)):
        if ruta not in sys.path:
            sys.path.insert(0, ruta)
    try:
        import configurar_env as entorno
        from backend.api.core import conexiones as cx

        lineas = entorno.leer(RAIZ / ".env")
        puestas = {c.id for c in cx.CONEXIONES if cx.valor_definido(entorno.valor_de(lineas, c.variable))}
        faltan = cx.faltantes_para_pronosticar(puestas)
    except Exception:  # noqa: BLE001 — un aviso nunca debe impedir encender
        return
    if not faltan:
        return
    print("⚠  Antes de encender, ojo:")
    for texto in faltan:
        print(f"   - {texto}")
    if _es_interactivo():
        try:
            if input("¿Quieres configurarlo ahora? [S/n] ").strip().lower() not in ("n", "no"):
                configurar()
        except (EOFError, KeyboardInterrupt):
            print()
    else:
        print("   (configúralo cuando quieras con: configurar)")


def abrir_web_al_terminar(ip: str) -> None:
    if _es_interactivo() and not os.environ.get("LAPLACE_NO_ABRIR"):
        webbrowser.open(f"http://{ip}:{SERVICIOS['backend']['puerto']}/")


def iniciar(lan: bool, con_agente: bool, avisar: bool = False, abrir: bool = False) -> int:
    if avisar and (RAIZ / ".env").exists():
        avisar_antes_de_iniciar()
    PIDS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    if not (RAIZ / ".env").exists():
        print("Falta el archivo .env: corre primero el instalador (instalar.bat / instalar.sh).")
        return 1
    host = "0.0.0.0" if lan else "127.0.0.1"  # noqa: S104 — solo con --lan, y se avisa
    entorno = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    ip = _ip_local() if lan else "127.0.0.1"
    puerto_web = SERVICIOS["backend"]["puerto"]
    # El backend/agente reciben peticiones cross-origin desde Vite (9002/9003) y desde la PWA
    # estática (9004). El puerto 9003 cubre Vite durante desarrollo. Los orígenes públicos de Tunnel se mantienen en CORS_ORIGINS del .env.
    origenes = _origenes_cors(f"http://127.0.0.1:{puerto_web}")
    puertos_navegador = {int(os.getenv("LAPLACE_PUERTO_PWA", "9004")), 9002, 9003}
    necesarios = {f"http://localhost:{puerto_web}", f"http://127.0.0.1:{puerto_web}"}
    if lan:
        # La web compilada vive en el backend (9001); el navegador conecta desde ese origen al agente 9100.
        necesarios.add(f"http://{ip}:{puerto_web}")
    for puerto in puertos_navegador:
        necesarios.update((f"http://localhost:{puerto}", f"http://127.0.0.1:{puerto}"))
        if lan:
            necesarios.add(f"http://{ip}:{puerto}")
    origenes_lista = [o for o in origenes.split(",") if o]
    origenes = ",".join(origenes_lista + [o for o in necesarios if o not in origenes_lista])
    entorno["CORS_ORIGINS"] = origenes
    # Con otro puerto del backend (segunda copia), el agente y su coordinador sondean ese puerto y no el 9001 por defecto;
    # una URL ya definida en el entorno manda (día de prueba 2026-11-23: el coordinador de WSL dio «backend caído» todo el día).
    if puerto_web != 9001:
        entorno.setdefault("SPORTS_BACKEND_URL", f"http://127.0.0.1:{puerto_web}")
    codigo = 0
    for nombre, datos in SERVICIOS.items():
        if nombre == "agente" and not con_agente:
            continue
        if nombre == "pwa" and not (RAIZ / "pwa" / "dist" / "index.html").is_file():
            print("pwa: omitida (no existe pwa/dist/index.html; compílala para habilitar su puerto)")
            continue
        simulador = _orden_simulador() if nombre == "simulador" else None
        if nombre == "simulador":
            if simulador is None:
                continue  # sin los binarios no hay servicio: el simulador sigue con el núcleo directo o con Python
            entorno["LAPLACE_SIMD_URL"] = f"http://127.0.0.1:{datos['puerto']}"  # el backend y el agente lo usan si responde
        pid = _leer_pid(nombre)
        if pid and _vivo(pid) and _responde(datos["puerto"]):
            print(f"{nombre}: ya está encendido (PID {pid}, puerto {datos['puerto']})")
            continue
        if _responde(datos["puerto"]):
            print(f"{nombre}: el puerto {datos['puerto']} ya está en uso por otro proceso; no se inicia (libéralo o cambia de puerto).")
            codigo = 1
            continue
        salida = open(LOGS / f"{nombre}.out.log", "ab")  # noqa: SIM115 — lo hereda el proceso hijo
        error = open(LOGS / f"{nombre}.err.log", "ab")  # noqa: SIM115
        orden = simulador[0] if simulador else [sys.executable, "-m", "uvicorn", datos["modulo"], "--host", host, "--port", str(datos["puerto"])]
        opciones: dict = {"cwd": str(RAIZ), "env": {**entorno, **(simulador[1] if simulador else {})}, "stdout": salida, "stderr": error, "stdin": subprocess.DEVNULL, "close_fds": True}
        if ES_WINDOWS:
            opciones["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
        else:
            opciones["start_new_session"] = True
        proceso = subprocess.Popen(orden, **opciones)  # noqa: S603
        (PIDS / f"{nombre}.pid").write_text(str(proceso.pid))
        for _ in range(60):
            if _responde(datos["puerto"]):
                print(f"{nombre}: encendido (PID {proceso.pid}) — {datos['descripcion']}")
                break
            if proceso.poll() is not None:
                print(f"{nombre}: se cerró al arrancar (código {proceso.returncode}). Mira: laplace logs {nombre}")
                codigo = 1
                break
            time.sleep(0.5)
        else:
            print(f"{nombre}: no respondió en 30 s. Mira: laplace logs {nombre}")
            codigo = 1
    if codigo == 0:
        print(f"\nWeb:     http://{ip}:{SERVICIOS['backend']['puerto']}/")
        if (RAIZ / "pwa" / "dist" / "index.html").is_file():
            print(f"PWA:     http://{ip}:{SERVICIOS['pwa']['puerto']}/")
        print(f"Agente:  http://{ip}:{SERVICIOS['agente']['puerto']}/ (API)")
        if lan:
            print("(abierto a tu red local: cualquiera en ella puede entrar; el firewall del sistema puede pedirte permiso)")
        print("Para cambiar claves o proveedores en cualquier momento: configurar")
        if abrir:
            abrir_web_al_terminar(ip)
    return codigo


def _matar(pid: int) -> None:
    if ES_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)  # noqa: S603, S607
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
        for _ in range(20):
            if not _vivo(pid):
                return
            time.sleep(0.25)
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except ProcessLookupError:
        pass


def detener() -> int:
    """Apaga lo que ESTE control encendió (por su PID). Un proceso ajeno en el mismo puerto no se toca."""
    for nombre in SERVICIOS:
        pid = _leer_pid(nombre)
        if nombre == "simulador" and not pid:
            continue  # opcional: si nunca se encendió no hay nada que decir
        if pid and _vivo(pid):
            _matar(pid)
            print(f"{nombre}: detenido (PID {pid})")
        else:
            print(f"{nombre}: no estaba encendido")
        (PIDS / f"{nombre}.pid").unlink(missing_ok=True)
    return 0


def estado() -> int:
    todo_bien = True
    for nombre, datos in SERVICIOS.items():
        if nombre == "pwa" and not (RAIZ / "pwa" / "dist" / "index.html").is_file() and not _leer_pid(nombre):
            print("pwa: NO DISPONIBLE (no existe pwa/dist/index.html)")
            continue
        pid = _leer_pid(nombre)
        vivo = bool(pid and _vivo(pid))
        responde = _responde(datos["puerto"])
        if nombre == "simulador" and not (vivo or responde):
            continue  # opcional: apagado no es un problema
        if vivo and responde:
            print(f"{nombre}: ENCENDIDO (PID {pid}, puerto {datos['puerto']})")
        elif responde:
            print(f"{nombre}: responde en el puerto {datos['puerto']}, pero no lo inició este control (sin PID registrado)")
        else:
            print(f"{nombre}: APAGADO")
            todo_bien = nombre != "backend" and todo_bien
    return 0 if todo_bien else 1


def _unidad_systemd(nombre: str) -> tuple[list[str], str] | None:
    """La unidad `laplace-<nombre>.service` si existe en systemd (de usuario o del sistema); None en Windows, sin systemd o si no está instalada."""
    if ES_WINDOWS or not shutil.which("systemctl") or not shutil.which("journalctl"):
        return None
    unidad = f"laplace-{nombre}.service"
    for extra in (["--user"], []):
        try:
            if subprocess.run(["systemctl", *extra, "cat", unidad], capture_output=True, timeout=10).returncode == 0:
                return extra, unidad
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def logs(nombre: str, lineas: int) -> int:
    archivos = [LOGS / f"{nombre}.{sufijo}.log" for sufijo in ("out", "err")]
    if not any(a.exists() for a in archivos):
        systemd = _unidad_systemd(nombre)
        if systemd:  # bajo systemd los registros van a journald, no a backend/logs/
            extra, unidad = systemd
            print(f"--- journalctl {' '.join(extra)} -u {unidad} ---".replace("  ", " "), flush=True)
            return subprocess.run(["journalctl", *extra, "-u", unidad, "-n", str(lineas), "--no-pager"], timeout=30).returncode
    for sufijo in ("out", "err"):
        ruta = LOGS / f"{nombre}.{sufijo}.log"
        print(f"--- {ruta.name} ---")
        if ruta.exists():
            contenido = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
            print("\n".join(contenido[-lineas:]) or "(vacío)")
        else:
            print("(no existe todavía)")
    return 0


def _archivo_token_cloudflare() -> Path | None:
    """Lee solo la ruta configurada; el token nunca se almacena en `.env` ni se imprime."""
    ruta_env = RAIZ / ".env"
    valor = ""
    if ruta_env.is_file():
        for linea in ruta_env.read_text(encoding="utf-8").splitlines():
            if linea.startswith("CLOUDFLARE_TUNNEL_TOKEN_FILE="):
                valor = linea.split("=", 1)[1].strip().strip("\"'")
                break
    if not valor:
        return None
    ruta = Path(valor).expanduser()
    return ruta if ruta.is_absolute() else (RAIZ / ruta).resolve()


def tunel_cloudflare(accion: str) -> int:
    pid_file = PIDS / "cloudflared.pid"
    if accion == "logs":
        return logs("cloudflared", 60)
    pid = _leer_pid("cloudflared")
    if accion == "estado":
        if pid and _es_cloudflared(pid):
            print(f"cloudflared: proceso activo (PID {pid}); confirma el estado Healthy en Cloudflare Zero Trust")
            return 0
        print("cloudflared: apagado")
        return 1
    if accion == "detener":
        if pid and _es_cloudflared(pid):
            _matar(pid)
            print(f"cloudflared: detenido (PID {pid})")
        else:
            print("cloudflared: no estaba encendido")
        pid_file.unlink(missing_ok=True)
        return 0

    if accion != "iniciar":
        return 2
    if pid and _es_cloudflared(pid):
        print(f"cloudflared ya está iniciado por este control (PID {pid}); no se crea otro conector")
        return 0
    ejecutable = shutil.which("cloudflared")
    if not ejecutable:
        print("No se encontró cloudflared en PATH; instálalo con el método oficial para este sistema")
        return 1
    try:
        ayuda = subprocess.run(
            [ejecutable, "tunnel", "run", "--help"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        print("No se pudo consultar cloudflared; verifica la instalación antes de iniciar Tunnel")
        return 1
    if ayuda.returncode != 0 or "--token-file" not in f"{ayuda.stdout}\n{ayuda.stderr}":
        print("La versión de cloudflared no anuncia soporte para --token-file; actualízala antes de iniciar Tunnel")
        return 1
    archivo_token = _archivo_token_cloudflare()
    if not archivo_token or not archivo_token.is_file() or not archivo_token.read_text(encoding="utf-8").strip():
        print("Configura CLOUDFLARE_TUNNEL_TOKEN_FILE en .env con la ruta a un archivo local que contenga el token")
        return 1
    PIDS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    argumentos = [ejecutable, "tunnel", "--no-autoupdate", "run", "--token-file", str(archivo_token)]
    salida = open(LOGS / "cloudflared.out.log", "ab")
    error = open(LOGS / "cloudflared.err.log", "ab")
    opciones: dict = {"cwd": str(RAIZ), "stdout": salida, "stderr": error, "stdin": subprocess.DEVNULL, "close_fds": True}
    if ES_WINDOWS:
        opciones["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000
    else:
        opciones["start_new_session"] = True
    try:
        proceso = subprocess.Popen(argumentos, **opciones)  # noqa: S603
    finally:
        salida.close()
        error.close()
    pid_file.write_text(str(proceso.pid), encoding="ascii")
    time.sleep(1)
    if not _es_cloudflared(proceso.pid):
        pid_file.unlink(missing_ok=True)
        print("cloudflared se cerró al iniciar; revisa `laplace tunnel logs` (el token no se imprime)")
        return 1
    print(f"cloudflared iniciado (PID {proceso.pid}); revisa que el túnel aparezca Healthy en Cloudflare Zero Trust")
    return 0


AYUDA_CUOTAS = """Topes de consumo de las fuentes (los usa el sistema al pedir datos; muchos planes son mensuales y no cobran por consumo, así que puedes subirlos o quitarlos):

  laplace cuotas                                 ve cada tope, su valor, de dónde sale y lo gastado hoy
  laplace cuotas fijar bot_partidos_dia 20       el bot analiza como máximo 20 partidos al día
  laplace cuotas fijar colector_peticiones_dia 30
  laplace cuotas fijar odds_refresco_dia sin-limite --confirmo
                                                 «sin límite»: pide --confirmo (solo si tu plan no cobra por consumo); los avisos de cuota baja siguen activos
  laplace cuotas restablecer [tope]              vuelve al valor por defecto de un tope o de todos
El cambio vale en el siguiente trabajo, sin reiniciar. Con el backend apagado se guarda igual (en la base)."""


def _abrir_base():
    """Sesión de la base de esta instalación (para los comandos que funcionan con el backend apagado)."""
    sys.path.insert(0, str(RAIZ))
    os.chdir(RAIZ)
    from backend.api.db.session import SessionLocal

    return SessionLocal()


def cuotas_cmd(argumentos: list[str], abrir=None) -> int:
    """`laplace cuotas`: ver, fijar y restablecer los topes de consumo (`core/cuotas.py`)."""
    accion = argumentos[0] if argumentos else "ver"
    if accion in ("ayuda", "-h", "--help"):
        print(AYUDA_CUOTAS)
        return 0
    sys.path.insert(0, str(RAIZ))   # el lanzador corre desde install/comun: sin esto `backend` no se encuentra (ModuleNotFoundError en el ensayo del 2026-11-24)
    os.chdir(RAIZ)
    from backend.api.core import cuotas  # noqa: PLC0415 — se importa aquí para que el resto del lanzador siga siendo solo librería estándar
    from backend.api.services import cuotas_admin

    sesion = (abrir or _abrir_base)()
    try:
        if accion == "ver":
            estado = cuotas_admin.estado_completo(sesion)
            print(f"{'tope':26} {'fuente':14} {'vigente':>10}  {'defecto':>8}  {'hoy':>10}  origen")
            for t in estado["topes"]:
                vigente = "sin límite" if t["vigente"] is None else f"{t['vigente']} {t['unidad']}/{t['periodo']}"
                hoy = (t["hoy"] or {}).get("gastado")
                print(f"{t['clave']:26} {t['fuente']:14} {vigente:>10}  {t['defecto']:>8}  {'' if hoy is None else hoy:>10}  {t['modo']}")
            return 0
        if accion == "fijar":
            positivos = [a for a in argumentos[1:] if not a.startswith("--")]
            if len(positivos) != 2:
                print("Uso: laplace cuotas fijar <tope> <N|sin-limite> [--confirmo]   (laplace cuotas ayuda)")
                return 1
            clave, valor = positivos
            confirmo = "--confirmo" in argumentos
            modo = "sin_limite" if valor.lower() in ("sin-limite", "sin_limite", "sinlimite") else "limite"
            try:
                cuotas_admin.fijar(sesion, clave, modo, None if modo == "sin_limite" else valor, "terminal", confirmar_sin_limite=confirmo)
            except KeyError:
                print(f"No existe el tope {clave!r}. Los topes son: {', '.join(t.clave for t in cuotas.TOPES)}")
                return 1
            except ValueError as exc:
                texto = str(exc)
                print(texto + (": agrega --confirmo si tu plan con esa fuente no cobra por consumo." if "confirm" in texto.lower() else ""))
                return 1
            restante = ((cuotas_admin.consumo_hoy(sesion).get(clave) or {}).get("restante_fuente"))
            if modo == "limite" and restante is not None and str(restante).isdigit() and int(valor) > int(restante):
                print(f"Aviso: la fuente dice que le queda {restante}; un tope de {valor} no va a poder cumplirse.")
            print(f"{clave}: {'sin límite' if modo == 'sin_limite' else valor} (vale desde el siguiente trabajo, sin reiniciar).")
            return 0
        if accion == "restablecer":
            clave = argumentos[1] if len(argumentos) > 1 else None
            try:
                hecho = cuotas_admin.restablecer(sesion, "terminal", clave)
            except KeyError:
                print(f"No existe el tope {clave!r}.")
                return 1
            print(f"Restablecidos: {', '.join(hecho['restablecidos']) or 'ninguno (ya estaban por defecto)'}.")
            return 0
        print(f"Acción desconocida: {accion!r}.\n" + AYUDA_CUOTAS)
        return 1
    finally:
        sesion.close()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "configurar":  # argparse no deja pasar «--estado» tras un subcomando con REMAINDER
        return configurar(sys.argv[2:])
    ap = argparse.ArgumentParser(prog="laplace", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("iniciar")
    p.add_argument("--lan", action="store_true", help="escuchar en toda la red local (por defecto solo 127.0.0.1)")
    p.add_argument("--sin-agente", action="store_true")
    p.add_argument("--avisar", action="store_true", help="revisa antes lo mínimo para tener pronósticos y ofrece configurarlo")
    p.add_argument("--abrir", action="store_true", help="abre la web en el navegador al terminar (solo con terminal)")
    cf = sub.add_parser("configurar", add_help=False)
    cf.add_argument("resto", nargs=argparse.REMAINDER)
    sub.add_parser("detener")
    r = sub.add_parser("reiniciar")
    r.add_argument("--lan", action="store_true")
    r.add_argument("--sin-agente", action="store_true")
    sub.add_parser("estado")
    tunnel = sub.add_parser("tunnel", help="control explícito del conector Cloudflare")
    tunnel.add_argument("accion", choices=("iniciar", "estado", "detener", "logs"))
    lg = sub.add_parser("logs")
    lg.add_argument("servicio", nargs="?", default="backend", choices=[*SERVICIOS, "cloudflared"])
    lg.add_argument("-n", type=int, default=40)
    d = sub.add_parser("doctor")
    d.add_argument("--red", action="store_true")
    sub.add_parser("abrir")
    cu = sub.add_parser("cuotas", add_help=False)
    cu.add_argument("resto", nargs=argparse.REMAINDER)
    args = ap.parse_args(sys.argv[1:] or ["--help"])  # sin argumentos (doble clic en laplace.bat) se muestra la ayuda, no un error

    if args.orden == "iniciar":
        return iniciar(args.lan, not args.sin_agente, args.avisar, args.abrir)
    if args.orden == "configurar":
        return configurar(args.resto)
    if args.orden == "detener":
        return detener()
    if args.orden == "reiniciar":
        detener()
        time.sleep(1)
        return iniciar(args.lan, not args.sin_agente)
    if args.orden == "estado":
        return estado()
    if args.orden == "tunnel":
        return tunel_cloudflare(args.accion)
    if args.orden == "logs":
        return logs(args.servicio, args.n)
    if args.orden == "doctor":
        return subprocess.call([sys.executable, str(RAIZ / "backend" / "scripts" / "doctor.py")] + (["--red"] if args.red else []))  # noqa: S603
    if args.orden == "cuotas":
        return cuotas_cmd(args.resto)
    if args.orden == "abrir":
        webbrowser.open(f"http://127.0.0.1:{SERVICIOS['backend']['puerto']}/")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
