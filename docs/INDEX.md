# Documentación de Laplace

## Guías
| Documento | Para qué |
|---|---|
| [primeros-pasos.md](primeros-pasos.md) | **Empieza aquí:** qué leer según lo que quieras hacer (usar, instalar, entender el modelo, probar con tus datos, contribuir) |
| [../guia.md](../guia.md) | Clonar, instalar, configurar, iniciar, usar y actualizar, paso a paso |
| [GLOSARIO.md](GLOSARIO.md) | Los términos que aparecen en la documentación y en los informes |
| [arquitectura/COMO_FUNCIONA.md](arquitectura/COMO_FUNCIONA.md) | Cómo funciona Laplace de punta a punta, con un diagrama |
| [../sandbox/README.md](../sandbox/README.md) | El sandbox: repetir el pasado y entrenar con datos propios o inventados sin tocar el sistema |
| [../requisitos.md](../requisitos.md) | Qué necesitas: equipo, programas, puertos, cuentas y claves |
| [instalacion.md](instalacion.md) | Instalar, encender, apagar y revisar Laplace en Windows, Linux, macOS y WSL |
| [configuracion.md](configuracion.md) | El archivo `.env`: qué clave habilita qué |
| [motor-de-pronostico.md](motor-de-pronostico.md) | Cómo se calcula un pronóstico, niveles de evidencia y cómo se mide |
| [terminos-del-modelo.md](terminos-del-modelo.md) | Términos de uso del modelo de pronóstico (no del código) |
| [telegram-y-agente.md](telegram-y-agente.md) | Comandos del bot y del agente |
| [web-y-pwa.md](web-y-pwa.md) | Compilar y configurar la web y la PWA |
| [seguridad-y-datos.md](seguridad-y-datos.md) | Secretos, licencias de datos de terceros y límites del producto |

## Referencia técnica
| Carpeta | Qué hay |
|---|---|
| [arquitectura/](arquitectura/INDEX.md) | Visión general (procesos, carpetas, datos, autenticación), estado del bot y el agente, mapa del proyecto y laboratorio de pronósticos |
| [backend/](backend/INDEX.md) | Proveedores de IA, laboratorio en operación y las referencias **generadas del código**: API, base de datos, scripts y trabajos programados |
| [agente/](agente/INDEX.md) | Runtime, control plane, herramientas, memoria, Telegram y flujo deportivo del agente |
| [web/](web/INDEX.md) | La web y la PWA |
| [deploy/](deploy/INDEX.md) | La instalación portable |

Las referencias de `backend/referencia/` se generan con `python backend/scripts/generar_referencia_docs.py` y una prueba falla si quedan desactualizadas. Para contribuir: [../CONTRIBUTING.md](../CONTRIBUTING.md). Seguridad: [../SECURITY.md](../SECURITY.md). Licencia: [../LICENSE](../LICENSE).
