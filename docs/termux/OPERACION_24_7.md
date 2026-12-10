# Operar Laplace de forma continua (semanas o un mes) en Termux

Para dejar el sistema encendido sin supervisión en un aparato Android. Los scripts nuevos son `vigilar.sh`, `instalar-arranque.sh`, `prevuelo.sh` y `respaldar.sh` (todos en `termux/`); el informe sale de `backend/scripts/informe_vigilante.py`. Se prueban con un Termux falso (`backend/tests/test_termux_operacion.py`); **no** se han probado en un aparato real.

## Qué resuelve cada pieza

| Pieza | Para qué |
|---|---|
| `./termux/prevuelo.sh` | lista de comprobación antes de dejarlo: arquitectura, Python, `.env` (solo dice si cada clave está definida, nunca su valor), base de datos, disco, red, hora y herramientas |
| `./termux/instalar-arranque.sh instalar` | escribe `~/.termux/boot/laplace.sh`: tras reiniciar el aparato arranca Laplace y el vigilante (requiere la app Termux:Boot abierta una vez) |
| `./termux/vigilar.sh iniciar` | supervisor: cada minuto comprueba `/health` del backend y del agente, **reinicia** tras 3 fallos seguidos (máximo 6 reinicios por hora, con 2 minutos de gracia), anota una línea de métricas y rota los registros |
| `./termux/respaldar.sh` | respaldo consistente de la base, comprimido y con huella SHA-256; conserva los 7 más recientes |
| `python backend/scripts/informe_vigilante.py` | informe del periodo: disponibilidad, huecos, latencia, deriva de memoria, batería, temperatura, espacio y reinicios, contra criterios escritos |

## Pasos

1. **Datos (en la máquina de origen):** `python backend/scripts/preparar_paquete_movil.py --destino CARPETA` genera la base respaldada y verificada, los datos del modelo que el repositorio público no trae, una plantilla de `.env` sin valores y un `LEEME.txt` con el orden de restauración.
2. **Instalar y configurar** como siempre (`instalar-termux.sh`, `configurar-termux.sh`). El aparato usa **su propio bot de Telegram**: un token no puede estar encendido en dos máquinas a la vez.
3. **Restaurar el paquete** siguiendo su `LEEME.txt`, con el sistema apagado.
4. `./termux/prevuelo.sh` hasta que no marque ningún FALLO. Conviene tener definido `OPS_LATIDO_EXTERNO_URL` (un monitor externo que reciba el latido y avise si deja de llegar).
5. `./termux/iniciar.sh`, luego `./termux/vigilar.sh iniciar` y `./termux/instalar-arranque.sh instalar`.
6. Opcional: `LAPLACE_RESPALDO_DIARIO=1` en el entorno del vigilante hace un respaldo diario a las 04:00 UTC en `~/laplace-respaldos` (apagado por omisión). Copiar los respaldos fuera del aparato queda a cargo de quien opera.

## Qué mirar durante el periodo

- `./termux/vigilar.sh estado`: si corre, reinicios de las últimas 24 h y las últimas vueltas.
- `./termux/estado.sh` y `/sistema` en la web.
- Cada semana: `python backend/scripts/informe_vigilante.py` y el informe semanal del sistema.

## Variables del vigilante

`LAPLACE_VIGILANTE_INTERVALO` (60 s), `LAPLACE_VIGILANTE_FALLOS` (3), `LAPLACE_VIGILANTE_REINICIOS_HORA` (6), `LAPLACE_VIGILANTE_GRACIA` (120 s), `LAPLACE_VIGILANTE_AGENTE` (0 para no vigilar el agente), `LAPLACE_LOG_MAX_MB` (10), `LAPLACE_REINICIO_CMD` (orden de reinicio alternativa), `LAPLACE_RESPALDO_DIARIO` y `LAPLACE_RESPALDO_DIR`. Los puertos siguen a `LAPLACE_PUERTO_BACKEND` y `LAPLACE_PUERTO_AGENTE`.

## Criterios del informe

Disponibilidad del backend de al menos 99 % (un hueco por aparato apagado cuenta como caída), deriva de la memoria de 20 % o menos entre el inicio y el final, temperatura de batería con aviso a 40 °C y parada a 45 °C, al menos 500 MB libres y los reinicios contados.

## Lo que esto no hace

- No configura el aparato: la energía, el ahorro de batería y que Android no mate procesos corren por cuenta de quien opera.
- No mide la calidad de los pronósticos (eso lo hacen el informe semanal y la verificación de resultados).
- El vigilante comprueba `/health` en el propio aparato: un corte de internet con el aparato encendido solo se ve con el latido externo.
- Un reinicio automático no arregla un defecto del código: si se repite, el informe lo muestra y hay que mirar `backend/logs/`.
