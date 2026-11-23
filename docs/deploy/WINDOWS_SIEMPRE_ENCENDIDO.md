# Windows siempre encendido

Describe el código de hoy. Si Laplace corre en un equipo con Windows (en vez de un servidor Debian, `DEBIAN.md`), el equipo no debe suspenderse ni reiniciarse solo: sin el backend encendido no se recogen resultados, no se verifican los pronósticos y no se reajusta el modelo (se midió un hueco de 12 días en la capa en vivo cuando el equipo estuvo apagado). **Estos comandos cambian la configuración del equipo: los corre quien administra la máquina, una vez; ningún script de Laplace los ejecuta.**

## 1. Que no se suspenda ni hiberne con corriente
En una consola **como administrador**:
```
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 0      # opcional: apaga la pantalla, no el equipo (se puede dejar en 15)
powercfg /hibernate off
```
`0` significa «nunca». Si el equipo es un portátil, que cerrar la tapa no haga nada con corriente:
```
powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
powercfg /setactive SCHEME_CURRENT
```
Comprobar: `powercfg /q SCHEME_CURRENT SUB_SLEEP STANDBYIDLE` debe mostrar `0x00000000` en «Current AC Power Setting Index» (o su equivalente en el idioma del sistema).

## 2. Que Windows Update no reinicie solo
Un reinicio por actualización apaga el backend. Dos pasos:
- En **Configuración > Windows Update > Opciones avanzadas**, fijar las **horas activas** más amplias posibles.
- No reiniciar con una sesión abierta (en Windows Pro): como administrador,
  ```
  reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate\\AU" /v NoAutoRebootWithLoggedOnUsers /t REG_DWORD /d 1 /f
  ```
  Las actualizaciones se instalan cuando quien administra decide reiniciar.

## 3. Que Laplace se encienda al iniciar sesión
```
powershell -ExecutionPolicy Bypass -File scripts/registrar-inicio-automatico.ps1
```
Registra la tarea `Laplace-Backend`, que enciende el backend (y el agente) al iniciar sesión y, si el equipo estaba apagado a la hora, al encender. Quitarla: el mismo comando con `-Quitar`. Para que el equipo inicie sesión solo tras un reinicio, activar el inicio de sesión automático de Windows (`netplwiz`) o usar una cuenta dedicada.

## 4. Comprobar
```
laplace.bat estado          # qué está encendido y si responde
laplace.bat doctor          # diagnóstico completo
```
En la web, la sección **Automático** (administradores) muestra el último ciclo del agente: si dice que pasaron horas sin ciclo, el equipo estuvo apagado o suspendido. `powercfg /lastwake` dice qué despertó al equipo por última vez.

## Mejor: un monitor externo
Aunque todo esto esté bien, una caída de luz o un cuelgue pasan. Poner la dirección de un monitor externo (por ejemplo Healthchecks) en `OPS_LATIDO_EXTERNO_URL`: Laplace le manda un latido y, si deja de llegar, el monitor avisa aunque el equipo entero esté caído.
