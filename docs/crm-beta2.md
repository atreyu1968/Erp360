# CRM Beta 2 — rendimiento y escalabilidad

Rama experimental derivada de la Beta 1, todavía pendiente de integración. Primera optimización: precarga de asignaciones vigentes por lote, una consulta para centros activos y reutilización de equipos dentro de una única transacción de lectura. Se aplica a dirección comercial, previsiones y rentabilidad; no altera los permisos ni la atribución efectiva, no hay caché entre peticiones. Se conserva la consulta individual en operaciones de escritura y controles ACL. Se añade equivalencia con consulta individual, revocación de membresía, desasignación, aislamiento multiempresa y presupuesto de consultas SQL para 25 oportunidades de un mismo equipo (máximo seis consultas en el helper). No se han medido tiempos reales todavía, no se elevan los límites de 200 cadenas ni 20.000 oportunidades. Pendiente validación de Beta 1 y CI de esta rama. Sin migración adicional.

## Banco de pruebas reproducible e índices

Se añaden índices idempotentes para objetivos por mes y cierres ganados por mes natural, de acuerdo con las consultas de previsiones y dirección. No hay cambio de versión de esquema. Ejecutar `python crm_benchmark.py --size 1000 --repeats 3` (dependencias de desarrollo instaladas) o con 5000, 10000 y 20000 oportunidades. Crea una base temporal nueva, diez equipos como máximo, una empresa y un cliente sintéticos; no abre una base empresarial existente. Compara consultas individuales y por lotes en la misma transacción; registra muestras, medianas, número de sentencias y entorno Python/SQLite. También mide cuadro de mando y previsión y verifica totales. CI ejecuta 250 oportunidades con umbral de número de consultas, no de tiempo de CPU. No mide carga HTTP simultánea, memoria, escrituras, múltiples empresas ni cadenas de facturación reales. Resultados y uso de índices pendientes de ejecución.

## Rentabilidad: límite ampliado y detalle paginado

Candidato experimental: se eleva el máximo de 200 a 2.000 cadenas actuales y se pagina exclusivamente el detalle (100 por defecto, máximo 100). Cada petición calcula todos los grupos y totales de la selección en una transacción de lectura; si excede el límite devuelve 422 sin resultados parciales. Se reutiliza el origen de oportunidades con varios presupuestos. Navegación Anterior/Siguiente; cada página es una consulta actual, no una instantánea persistente, de modo que cambios concurrentes pueden variar la selección entre páginas. El informe integrado conserva todos los grupos y totales. Ensayo de 225 cadenas válidas sin expedición: tres páginas, misma agregación y margen desconocido, sin duplicados ni acceso de otra empresa. El escenario no representa 2.000 cadenas facturadas ni acredita rendimiento de ese volumen. Se mantiene el límite histórico de movimientos de valoración. Pendiente CI y medición.

## Carga de lectura concurrente

`python crm_benchmark.py --size 5000 --repeats 3 --users 10 --requests-per-user 5` crea lectores sintéticos distintos con acceso CRM/clientes, sincroniza el inicio de las consultas HTTP mediante barrera y verifica los totales de cada respuesta. Informa mediana, p95 por rango más próximo, máximo, solicitudes/segundo y pico de memoria Python trazada durante el ensayo. La memoria no es RSS ni mide todos los recursos nativos; tracemalloc añade sobrecoste. TestClient ejecuta ASGI en el mismo proceso, no simula red ni servidor desplegado. No mide carga de escritura ni múltiples empresas. Máximo 25 sesiones y 20 consultas por sesión. CI ensaya tres lectores y seis solicitudes con 250 oportunidades; sin umbrales de tiempo. Pendiente ejecución.

## Primer resultado y carga multiempresa

La ejecución [49149024677](https://github.com/atreyu1968/Erp360/actions/runs/49149024677) superó 547 pruebas. En 250 oportunidades y 10 equipos, una repetición (Python 3.12.16 / SQLite 3.46.1): asignación individual 1.000 consultas y 11,686 ms; por lote 32 consultas y 1,765 ms; cuadro de mando 38 consultas y 3,554 ms; previsión 36 consultas y 2,695 ms. Equivalencia exacta. No es un ensayo de carga de producción.

Se añade `--companies` (1 a 5; para más de una empresa se exige al menos un lector por empresa). Cada empresa tiene `--size` oportunidades y un total ponderado diferente; se valida tanto número de oportunidades como importe en cada respuesta concurrente. Se ensayan los accesos ajenos (403) antes de cronometrar. CI: 2 empresas, 500 oportunidades totales, 3 lectores, 6 solicitudes cronometradas y 3 denegaciones. Ejemplo ampliado: `python crm_benchmark.py --size 5000 --repeats 3 --companies 3 --users 15 --requests-per-user 5`. Solo datos temporales sintéticos. Pendiente CI, carga de escritura y mediciones de despliegue real.

## Escrituras concurrentes

Opción `--writes`: después del ensayo de lectura, concede CRM escritura a los usuarios sintéticos y asigna oportunidades distintas, sin superposición. Cada modificación incrementa 200 céntimos el importe y crea la revisión 2. Se registran latencias, estados HTTP, excepciones SQLite BUSY/LOCKED identificables, conflictos 409 y solicitudes correctas; sin reintentos automáticos. Comprueba el historial de cada oportunidad y el total ponderado por empresa. CI: 2 empresas, 3 sesiones, 6 modificaciones. Ejemplo ampliado: `python crm_benchmark.py --size 5000 --repeats 3 --companies 3 --users 15 --requests-per-user 5 --writes`. El ensayo mide escrituras en una fase separada de las lecturas, no una carga mixta sostenida. No mide duración interna de espera por bloqueo ni garantiza producción. SQLite sigue siendo candidato hasta ensayos en servidor real; valorar PostgreSQL si aparecen bloqueos persistentes, latencias incompatibles con el servicio, necesidades de alta disponibilidad o múltiples procesos escritores. Pendiente CI.

La prueba de paginación con 225 cadenas superó la regresión [49149223777](https://github.com/atreyu1968/Erp360/actions/runs/49149223777), 548 pruebas; todavía no valida 2.000 cadenas contabilizadas.

## Carga mixta de lectura y escritura

`--mixed` activa escrituras y entrelaza dos consultas del cuadro de mando con cada modificación (antes y después), mediante sesiones independientes sincronizadas al inicio. Verifica que cada lectura ve un estado internamente coherente: número de oportunidades, distribución por etapa, importe abierto y ponderado, y evolución no decreciente de revisiones visibles en esa sesión. Las escrituras siguen sobre oportunidades distintas. Informa latencia separada de lectura y escritura y rendimiento combinado. CI: 2 empresas, 3 sesiones, 6 escrituras y 12 lecturas en fase mixta, además del ensayo de lectura inicial. No garantiza solapamiento temporal de todas las solicitudes ni reproduce una red o carga sostenida. Ejemplo: `python crm_benchmark.py --size 5000 --companies 3 --users 15 --requests-per-user 5 --mixed`. Pendiente CI.

Base actualizada a Beta 1 integrada en main (`f10d2fab72757cbb5406f5bbc7aabf5562efc9a6`), sin cambios adicionales de versión o esquema.

## Banco de cadenas completas de rentabilidad

`python tests/crm_profitability_benchmark.py --size 2000 --repeats 3` (dependencias de desarrollo). Crea una base temporal V03 y utiliza las rutas reales de oportunidad, presupuesto, pedido, albarán, expedición, borrador, preparación, registro de documento externo sintético y contabilización. No emite ni envía facturas fiscales. Cada cadena vende una unidad por 100 EUR sin IGIC, coste 40 EUR, margen 60 EUR, FIFO y PMP iguales. Verifica cobertura total, importes, paginación, acceso ajeno e integridad offline. Registra tiempo de preparación separado de tiempos y consultas de agregación. CI ejecuta 12 cadenas completas; el escenario de 2.000 se ejecuta expresamente y no está aún certificado. No incluye cobros, rectificaciones ni diversidad de costes. La base se elimina al finalizar. Pendiente CI.

La prueba de lectura concurrente [49149799087](https://github.com/atreyu1968/Erp360/actions/runs/49149799087) superó 548 pruebas: 3 sesiones, 6 solicitudes, 0 fallos, mediana 59,064 ms, p95 141,94 ms, 30,53 solicitudes/s y 1.100.275 bytes de memoria Python trazada. No es una medición de red o de producción.

## Lecturas y escrituras multiempresa verificadas

[49149966540](https://github.com/atreyu1968/Erp360/actions/runs/49149966540): 548 pruebas; dos empresas, 500 oportunidades, tres sesiones, seis lecturas correctas y tres accesos ajenos denegados. [49150206639](https://github.com/atreyu1968/Erp360/actions/runs/49150206639): 548 pruebas; seis escrituras correctas, cero BUSY/LOCKED y cero conflictos, mediana 10,085 ms, p95 45,921 ms. Lecturas de cuadro de mando en esa ejecución: mediana 76,536 ms, p95 100,963 ms. Son muestras pequeñas y fases separadas, no comparables como operaciones equivalentes.

## Ensayos ampliados

Flujo manual/PR `CRM extended performance` con 1.000 oportunidades por empresa, dos empresas, seis usuarios, tres escrituras por usuario y 25 cadenas completas como comprobación inicial. El escenario manual ampliado permite seleccionar hasta 20.000 oportunidades por empresa y 2.000 cadenas completas. Los resultados JSON se guardan como artefactos de CI. No se convierte una prueba fallida o agotada en éxito. No hay umbrales de velocidad todavía. Véase [decisión de persistencia](crm-database-strategy.md).

## Resultados ampliados verificados y decisión Local

[49150420402](https://github.com/atreyu1968/Erp360/actions/runs/49150420402): 548 pruebas, fase mixta correcta. [49150855589](https://github.com/atreyu1968/Erp360/actions/runs/49150855589): ambos trabajos correctos. 2 empresas, 2.000 oportunidades, 6 sesiones, 18 lecturas iniciales (mediana 551,146 ms, p95 633,288 ms; instrumentación tracemalloc), 18 escrituras correctas (mediana 15,1405 ms, p95 98,285 ms), 36 lecturas mixtas correctas (mediana 208,853 ms, p95 285,317 ms); cero BUSY/LOCKED y consistencia verificada. 25 cadenas completas, preparación 5,474 s, mediana rentabilidad 7,083 ms, margen 150.000 céntimos, integridad correcta. No extrapolar a 2.000 cadenas completas ni a servidor real. Decisión 13/12/2026: finalizar SQLite Local antes de plantear Enterprise. Véase [hoja de ruta](local-release-roadmap.md).

## Candidato Beta 2

El commit `8934cafd5bc82607e14d24228f375064ab7bf97b` superó los cinco trabajos de regresión, 549 pruebas ([49151200402](https://github.com/atreyu1968/Erp360/actions/runs/49151200402)), y ambos trabajos del ensayo ampliado ([49151200448](https://github.com/atreyu1968/Erp360/actions/runs/49151200448)). Se incrementa la versión a 0.11.0-beta.2, esquema 112. Pendiente validación del incremento antes de integrar. No se ha certificado capacidad máxima ni producción. PostgreSQL aplazado por decisión de producto.
