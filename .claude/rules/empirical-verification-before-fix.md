# Verificación empírica real, no solo documentada — antes de dar un fix por bueno

> El principio es genérico; los ejemplos son los de este proyecto.

## Regla

Cuando una solución a un bug depende de una práctica "conocida" (documentada en Stack Overflow,
en el README de una librería, o en experiencia previa) en vez de una causa raíz confirmada con
evidencia real de ESTE entorno específico (Windows/WSL, SQLite/Postgres real),
**no darla por buena solo porque está documentada en otro lado** — confirmarla empíricamente
antes: correr el script real, probar la query real, o descartar alternativas una por una hasta
encontrar la causa raíz real.

De la misma forma, cuando un script/endpoint termina una operación, **no confiar solo en el
exit code o en que no lanzó excepción** para declarar éxito — verificar la post-condición real
(¿el registro quedó en la BD con los campos esperados? ¿el job pasó a `status: listo`?) antes de
reportar un fix como resuelto.

## Ejemplo aplicable a este proyecto

Si en algún momento se reporta "el script ya no tira error", eso no confirma que la lógica sea
correcta — hay que confirmar la post-condición real: leer el registro en `bot_deportivo.db` (o
la tabla equivalente en Postgres tras la Fase 2), no solo el `{"ok": true}` que devuelve el
script.

## Cómo aplicarla en la práctica

- Antes de dar un fix de backend por bueno: ejecutar el script/endpoint real con datos reales (o
  de prueba) y leer la salida completa, no solo el código de salida.
- Antes de dar un fix de la web por bueno: correr la prueba o abrir la pantalla real, no asumir que "compila en la cabeza" es suficiente para cambios no triviales.

## Cinco ideas adicionales
- **Entradas de persona, no de máquina:** probar con lo que de verdad escribe la gente (cuotas `1,85` y `1.85`, fechas `14/11`, nombres con tilde o apodos, doble clic). Lo que importa es qué quedó guardado.
- **No dar por causa raíz el primer hallazgo:** se busca qué más lo explicaría y se descarta con evidencia.
- **Una tanda grande de arreglos sobre el mismo subsistema** necesita su propia pasada de verificación completa.
- **Un nombre de paquete, función o campo que «suena correcto» se comprueba contra el repositorio real** antes de usarlo.
- **Un respaldo se prueba restaurándolo.**
