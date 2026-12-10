# Referencia de scripts

> Generado por `backend/scripts/generar_referencia_docs.py` a partir del código. No se edita a mano: se regenera con ese script (una prueba avisa si quedó desactualizado).

## Lanzadores de la raíz

| Script | Para qué |
|---|---|
| `instalar.bat / instalar.sh` | Instala Laplace: Python y Node propios, dependencias, `.env`, primer administrador. |
| `configurar.bat / configurar.sh` | Menú para ver, probar, poner o cambiar las claves y el orden de la IA (`install/comun/configurar.py`). |
| `iniciar.bat / iniciar.sh` | Enciende API + bot de Telegram + planificador + web, y el agente. |
| `laplace.bat / laplace.sh` | Control general: `iniciar`, `detener`, `estado`, `doctor`, `configurar`… |

## `backend/scripts/`

Se ejecutan con el Python del entorno: `python backend/scripts/<nombre>.py --help`.

| Script | Qué hace |
|---|---|
| `acuerdo_modelo_bot.py` | si se le dan los mismos datos al modelo Laplace y al bot, ¿dan un resultado parecido? Solo lectura de los CSV históricos. |
| `afinar_modelo_laplace.py` | elige hiperparámetros y características del modelo Laplace SIN mirar el periodo de prueba. |
| `auditar_integridad.py` | cuenta, en SOLO LECTURA, los registros huérfanos de las relaciones lógicas de la base de datos (no hay claves foráneas declaradas). |
| `backfill_module_results.py` | Completa `analisis_modulos.pick_correcto` desde resultados ya verificados. |
| `backfill_resultados_laboratorio.py` | Copia a `resultados_partidos` los partidos terminados de `partidos_dia` que faltan, y califica con ellos lo que estaba pendiente (comparativos, módulos, predicciones… |
| `backtest_temporadas.py` | ¿el simulador de temporadas (`ml/laplace/liga.py`) acierta lo que dice?. |
| `backup_laplace.py` | Respaldo y verificación de la base SQLite de Laplace (Windows y Linux; solo biblioteca estándar). |
| `cobertura_modulos.py` | Cuántos módulos de pronóstico votaron en los análisis guardados, por liga (solo lectura sobre `analisis_comparativo`). |
| `comparar_openfootball.py` | informe de discrepancias entre la fuente abierta (openfootball, CC0) y los resultados propios. |
| `comparar_versiones_modelo.py` | compara dos versiones del modelo Laplace con significancia (walk-forward, mismos partidos, corte fijo). |
| `comprobar_paridad_web_pwa.py` | guarda contra la divergencia entre el frontend y la PWA. |
| `construir_go.py` | compila los programas en Go: el núcleo Monte Carlo de respaldo (`modelo/go/lsim`) y el microservicio del simulador (`modelo/go/simd`) a `modelo/go/bin/`. |
| `construir_rust.py` | compila el núcleo Monte Carlo en Rust (`modelo/rust/lsim`) a `modelo/rust/bin/lsim[.exe]`. |
| `correr_e2e.py` | Construye la web y la PWA y corre los recorridos de punta a punta en un navegador real (Edge sin ventana, Playwright). |
| `correr_suite.py` | Corre TODA la verificación local a la vez: backend (pytest en paralelo con xdist), agentes, web y PWA (vitest) y los recorridos e2e en un navegador real… |
| `create_admin.py` | Crea o actualiza un administrador global local. |
| `depurar_pronosticos_duplicados.py` | Quita los pronósticos experimentales duplicados SIN resultado (mismo partido y variante): conserva el más antiguo. |
| `diagnostico_cobertura_vivo.py` | ¿qué responde HOY el bot a los partidos reales de una fecha? |
| `diagnostico_telegram.py` | comprueba contra el Telegram REAL que cada bot configurado puede recibir tus clics. |
| `doctor.py` | diagnóstico de una instalación de Laplace («laplace doctor»). |
| `ensayo_agente.py` | Ensayo del agente sin Telegram: corre una conversación típica (seguir un equipo, avisos, perfil, pronóstico, perfil de equipo, jerga y fechas) y muestra cada… |
| `evaluar_conformal.py` | Mide, fuera de muestra, si la predicción conforme (`ml/laplace/conformal.py`) cumple su cobertura con los datos y el modelo REALES de Laplace. |
| `evaluar_consenso_historico.py` | mide el CONSENSO REAL completo contra el mercado. |
| `evaluar_equipo_nuevo.py` | ¿qué probabilidad dar cuando un equipo no está en el modelo? |
| `evaluar_equipo_nuevo_laplace.py` | Mide si el modelo Laplace, con los valores por defecto de un equipo sin historia (Elo 1500, tasas medias de la liga), le gana a la tasa base de su liga. |
| `evaluar_extras_laplace.py` | mide variables EXTRA del modelo Laplace con la puerta común. |
| `evaluar_modelo_historico.py` | evaluación walk-forward con datos históricos reales. |
| `evaluar_modelo_laplace.py` | mide el modelo propio de Laplace con PARTIDOS REALES, walk-forward, contra tasa base, Dixon-Coles y mercado. |
| `evaluar_proveedores_ia.py` | Evalúa a cada proveedor de IA con lo que el agente realmente le pide, antes de activarlo o al cambiar de proveedor o de modelo y mide si un modelo pequeño elige… |
| `evaluar_regresion_temporada.py` | Mide si encoger el Elo hacia la media al cambiar de temporada (la «regresión a la media» del Elo de NHL y NFL) mejora el pronóstico 1X2 de Laplace. |
| `excepciones_mudas.py` | Cuenta los `except Exception` de backend/api cuyo cuerpo no registra ni relanza. |
| `exportar_resultados_vivos.py` | capa de resultados en vivo para reajustar los modelos. |
| `generar_conocimiento_equipos.py` | perfiles de equipo calculados del histórico real. |
| `generar_conocimiento_ligas.py` | base de conocimiento por liga, calculada. |
| `generar_esquemas_ml.py` | escribe el esquema JSON de la ENTRADA de `POST /api/v1/ml/predict` a partir del código. |
| `generar_hoja_de_datos.py` | tabla de composición del conjunto de datos del modelo, medida sobre los archivos locales. |
| `generar_referencia_docs.py` | genera las referencias técnicas de `docs/backend/referencia/` a partir del CÓDIGO (no de otros documentos). |
| `generar_superficie.py` | Superficie de rutas del backend y del agente: método, ruta y cómo se protege cada una. |
| `informe_vigilante.py` | Informe de una operación continua (días o un mes) a partir de lo que anota el vigilante de Termux (`termux/vigilar.sh`). |
| `inventario_campos_api.py` | Inventario de campos de las cargas de las APIs: qué entrega cada fuente (según lo que ya está guardado o muestreado), cuántas veces aparece cada campo y si el código… |
| `laplace_auditor.py` | Auditoría real de winrate/calibración, contra la BD real. |
| `limpiar_huerfanos.py` | retira de la base SQLite los datos de prueba y las filas corruptas conocidas, con respaldo previo y un archivo de lo retirado. |
| `limpiar_qa.py` | Limpia las carpetas temporales de pytest que se acumulan en `.qa/`. |
| `maquina_del_tiempo.py` | repite el pasado con reloj simulado para probar que el sistema se verifica solo con la cola de verificación real y una fuente de resultados simulada. |
| `medir_acierto_por_liga.py` | acierto por liga y calibración del modelo, FUERA DE MUESTRA, con intervalos. |
| `medir_aporte_ia.py` | informe del aporte de la IA (python_baseline vs python_plus_ia del laboratorio). |
| `medir_calibracion_por_liga.py` | Mide si calibrar por liga (temperatura propia de cada liga) mejora al modelo, fuera de muestra. |
| `medir_cobertura_historico.py` | mide qué fracción de los partidos reales resuelve el módulo `historico`. |
| `medir_colector.py` | cobertura de la capa en vivo, por liga con modelo (SOLO lectura). |
| `medir_discrepancia_ia.py` | ¿cuando la IA diverge del consenso, éste falla más?. |
| `medir_equipo_nuevo_elo.py` | Mide si un rating inicial propio para un equipo que el modelo no conoce (recién llegado a la liga) mejora al modelo Laplace, fuera de muestra y con la puerta común… |
| `medir_goles_con_tiros.py` | Mide si los TIROS mejoran los goles esperados de cada equipo, fuera de muestra y sin ver el futuro. |
| `medir_goles_por_equipo.py` | Mide, fuera de muestra y sin ver el futuro, si el modelo Laplace sabe decir CUÁNTOS GOLES anotará cada equipo (no solo quién gana). |
| `medir_intervalos.py` | Estudio de intervalos de credibilidad de las probabilidades: ¿un posterior bayesiano completo (pymc/MCMC) aportaría algo sobre los intervalos que el modelo ya da? |
| `medir_mercados_de_goles.py` | Mide, fuera de muestra, los mercados de goles del modelo Laplace (más de 2,5 y ambos marcan) frente a la tasa base y, donde hay cuotas, frente al mercado. |
| `medir_metamodelos.py` | dos ideas de mezcla de los módulos del consenso, medidas con la puerta común. |
| `medir_modelo_segmentos_y_cierre.py` | Mide el modelo Laplace por segmentos y frente a la línea de cierre del mercado, fuera de muestra y sin mirar el futuro. |
| `medir_motores.py` | Mide el tiempo de los tres núcleos del simulador (Python, Go y Rust) con una liga realista y comprueba que coinciden dentro del error Monte Carlo. |
| `medir_recalibracion.py` | ¿corregir la confianza del modelo mejora algo fuera de muestra?. |
| `medir_recencia.py` | Mide si dar más peso a los partidos recientes al entrenar mejora al modelo, fuera de muestra y con la puerta común del plan. |
| `modelo_laplace.py` | línea de comandos del modelo propio: simular, importar, entrenar y evaluar (el modelo PRONOSTICA; no decide publicar). |
| `muestrear_apis.py` | una petición por endpoint de cada fuente de datos, con tope por fuente; guarda la respuesta cruda en `.qa/muestras_api/`. |
| `preparar_paquete_movil.py` | Prepara el paquete de datos para llevar Laplace a otro aparato (por ejemplo un móvil con Termux): la base respaldada de forma consistente y los datos que el… |
| `previa_piezas_por_liga.py` | rendimiento histórico de cada pieza (modelo Laplace, Dixon-Coles, mercado y «bot» aproximado) POR LIGA: la previa de los pesos del agente. |
| `prueba_larga.py` | el mismo recorrido de comprobaciones en cualquier sistema. |
| `reajustar_modelos.py` | reajuste rápido de los Dixon-Coles con resultados en vivo. |
| `reclasificar_partidos_dia.py` | Pone el país y el identificador correcto a los partidos que se guardaron antes de que existiera `liga_pais` (ver `services/ligas_ident.py`). |
| `reparar_fechas_partidos_dia.py` | Diagnóstico y reparación SEGURA de claves `fecha` inválidas en `partidos_dia` (ej. |
| `reporte_laboratorio_vivo.py` | reporte honesto del laboratorio de pronósticos en vivo. |
| `validar_catalogo_apis.py` | comprueba la estructura del catálogo oficial de las APIs (`docs/backend/apis_de_datos/`). |
| `verificar_datos_reales.py` | smoke test con datos REALES (sin mocks). |
| `verificar_fuentes.py` | Verifica proveedores deportivos configurados sin revelar credenciales. |

## `install/comun/`

| Módulo | Qué hace |
|---|---|
| `configurar.py` | detecta, prueba y configura las conexiones externas de Laplace (APIs de datos, IA y Telegram). |
| `configurar_env.py` | crea y completa el `.env` de Laplace durante la instalación (Windows y Linux). |
| `configurar_pantalla.py` | presentación de `configurar.py` (salida con color, glifos y la ficha de una conexión). |
| `laplace.py` | control de Laplace (backend + agente), igual en Windows y Linux. |
