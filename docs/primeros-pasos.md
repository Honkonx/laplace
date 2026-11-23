# Primeros pasos

Elige lo que quieres hacer.

## Quiero usar Laplace
1. Instala y enciende siguiendo la [guía paso a paso](../guia.md) (resumen: `instalar`, `configurar`, `iniciar`; en Windows `.bat`, en Linux, macOS y WSL `.sh`).
2. Abre <http://127.0.0.1:9001/> (el puerto sale en el mensaje de `iniciar`), regístrate y pide un pronóstico de un partido.
3. Si quieres el bot de Telegram, pon el token en el `.env` con `configurar` y mira los [comandos](telegram-y-agente.md).
4. Comprueba que todo está bien con `laplace.bat doctor` (Windows) o `./laplace.sh doctor` (Linux, macOS, WSL): avisa qué falta (claves, datos, modelo).

Sin datos históricos ni modelo entrenado, Laplace trabaja con las cuotas del mercado y lo dice en cada pronóstico.

## Quiero instalarlo en otra máquina
- Requisitos y puertos: [requisitos](../requisitos.md).
- Windows, Linux, macOS y WSL: [instalación](instalacion.md).
- Dejarlo encendido: [Windows siempre encendido](deploy/WINDOWS_SIEMPRE_ENCENDIDO.md) y [Debian](deploy/DEBIAN.md).
- Qué clave habilita qué: [configuración](configuracion.md).

## Quiero entender el modelo
1. [Cómo funciona, de punta a punta](arquitectura/COMO_FUNCIONA.md).
2. [Motor de pronóstico](motor-de-pronostico.md): niveles de evidencia, confianza y cómo se mide.
3. [Modelo Laplace](backend/MODELO_LAPLACE.md): el modelo propio, sus contratos y su medición de referencia.
4. [Glosario](GLOSARIO.md) si algún término no te suena.
5. [Términos del modelo](terminos-del-modelo.md): qué puedes hacer con él.

## Quiero probar el modelo con mis datos
El [sandbox](../sandbox/README.md) repite el pasado a ciegas, inventa ligas con verdad conocida y entrena con datos propios sin tocar nada del sistema. Un primer experimento tarda cinco minutos.

## Quiero contribuir
Lee [CONTRIBUTING](../CONTRIBUTING.md): el flujo, qué correr antes de enviar (`pytest` en el backend, `pnpm test` en `frontend/` y `pwa/`) y las reglas del proyecto. Para Node se usa **pnpm**, no npm. Las referencias técnicas están en [docs/backend](backend/INDEX.md), [docs/agente](agente/INDEX.md) y [docs/web](web/INDEX.md).

## Una advertencia
Laplace pronostica; no es una casa de apuestas y sus números son estimaciones con incertidumbre, no certezas ni consejos de apuesta.
