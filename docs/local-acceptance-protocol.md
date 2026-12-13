# Protocolo de aceptación — ERP360 Local

Estado inicial: pendiente de ejecutar en equipos representativos. Este documento no certifica resultados. Registrar para cada fila fecha, equipo, versión, commit del manifiesto, responsable, evidencia anonimizada, resultado (apto/no apto/no ejecutado), incidencia y corrección. Repetir las pruebas afectadas tras cada corrección. Usar datos ficticios.

| ID | Prueba | Criterio observable |
|---|---|---|
| DIST-01 | Verificar manifiesto y SHA-256 | Coinciden los tres nombres, revisión y hashes |
| DIST-02 | Offline en Windows 10/11 x64 limpio, sin Python global y desconectado de Internet | Instala, arranca, crea empresa y conserva datos al actualizar |
| DIST-03 | Online con requisitos y prueba sin requisitos | Instalación satisfactoria con requisitos; rechazo claro sin ellos |
| DIST-04 | Portable en SSD local y traslado detenido | Arranca antes y después; datos y copias conservados |
| DIST-05 | Asistente visual, escala 100/125/150 %, acceso directo e icono | Legible, sin controles cortados, navegación por teclado |
| SET-01 | Administrador y empresa IGIC | Confirmación y alta consistente; errores no dejan registros parciales |
| SET-02 | Empresa IVA y segundo centro | Permisos, régimen y centro coherentes |
| ACL-01 | Dos empresas, distintos usuarios | No hay acceso cruzado por interfaz ni API; permisos negativos |
| NET-01 | Dos o más terminales reales por HTTPS | Certificado válido, sesiones independientes, sin acceso no autorizado |
| NET-02 | Certificado erróneo o expirado | No omitir validación; mensaje y procedimiento correctos |
| SVC-01 | Servicio Windows bajo cuenta restringida | Arranque, diagnóstico, parada, reinicio y ACL comprobados; sin pérdida |
| BACK-01 | Copia automática con actividad normal | Copia íntegra, rotación, registro y recuperación independiente |
| BACK-02 | Restauración autorizada de mismo esquema | Copia preventiva, sesiones invalidadas y datos de respaldo recuperados |
| BACK-03 | Claves externas de RRHH en entorno aislado | Recuperación de datos cifrados con clave válida, rechazo sin ella |
| UPG-01 | Actualización desde versión anterior soportada | Migración comprobada, datos conservados, copia y control de error |
| UPG-02 | Instalación interrumpida o base incompatible | Rechazo seguro, sin pérdida del conjunto de datos anterior |
| FUN-01 | Compra, recepción, venta, cobro/pago y contabilidad | Trazabilidad, importes, stock y saldo conciliados |
| FUN-02 | Cierre contable, periodificación y amortización | Informes coherentes, sin modificaciones no autorizadas del periodo |
| FUN-03 | RRHH y simulación de nómina | Permisos y cálculos revisados; sin declaración de envío oficial |
| LIC-01 | Licencia vigente, caducada, futura y manipulada | Estado correcto; preservación de datos; restricciones desactivadas |
| SUP-01 | Inventario de componentes y avisos de redistribución | Licencias verificadas por versión; obligaciones cumplidas |
| SUP-02 | Firma de código y verificación de procedencia | Ejecutables firmados mediante mecanismo autorizado antes de comercializar |
| LEG-01 | Revisión fiscal, laboral y protección de datos | Alcance de uso aprobado, limitaciones explícitas y evidencia competente |
| DOC-01 | Guías y formación a administradores y usuarios | Instrucciones reproducibles, incidencias y recuperación documentadas |

## Acta de decisión

- Versión y revisión exactas:
- Equipos y configuración:
- Evidencias:
- Incidencias abiertas y severidad:
- Riesgos residuales:
- Resultado: **pendiente / candidato de ensayo / apto para piloto limitado / apto para publicación**.
- Aprobación técnica:
- Aprobación funcional:
- Aprobación legal/comercial:

No marcar apto para publicación estable mientras haya incidencias críticas, pruebas obligatorias sin ejecutar o riesgos de pérdida, acceso cruzado o incumplimiento no tratados. La decisión de piloto debe especificar alcance y exclusión de datos reales cuando corresponda.

## FUN-01 — ensayo transversal automatizado

El archivo `tests/test_business_circuit.py` añade un circuito HTTP con datos ficticios en SQLite temporal, reutilizando el escenario de dos empresas y usuarios independientes. Se compran 10 unidades a 40 EUR con IGIC simulado del 7 %, se reciben primero 4 unidades y después las 6 restantes, y se comprueba que no se permite contabilizar el documento externo vinculado antes de completar la recepción. Se vende a continuación 2 unidades a 100 EUR, con reserva, expedición y preparación de factura no fiscal. Se registran y contabilizan dos documentos externos ficticios, se admite su saldo en cartera, se cobra íntegramente la venta y se paga parcialmente la compra. No se emiten facturas fiscales ni se ejecutan operaciones bancarias.

| Magnitud esperada | Resultado de referencia |
|---|---:|
| Compra (base + IGIC) | 400,00 + 28,00 = 428,00 EUR |
| Venta (base + IGIC) | 200,00 + 14,00 = 214,00 EUR |
| Existencias finales | 8 unidades |
| Valor final FIFO / PMP | 320,00 EUR / 320,00 EUR |
| Cobro | 214,00 EUR |
| Pago parcial | 200,00 EUR |
| Saldo de cliente / proveedor pendiente | 0,00 EUR / 228,00 EUR |
| Variación de caja | +14,00 EUR |
| Asientos esperados | 4 |

Se exige además igualdad debe/haber de las facturas, ausencia de movimientos de almacén duplicados, repetición idempotente de operaciones, aislamiento de la segunda empresa e informe de integridad sin errores. Los importes son expectativas de la prueba, no resultados observados hasta que finalice CI. El ensayo no acredita normativa fiscal, inventario contable de cierre, conciliación bancaria real ni aceptación de un cliente.

Ejecución individual desde la raíz con dependencias de desarrollo instaladas: `python -m unittest discover -s tests -p test_business_circuit.py -v`. También se integra en la regresión general por descubrimiento de unittest. Estado: código publicado, ejecución pendiente.

## FUN-02 — continuidad contable entre ejercicios

Se conserva la prueba transversal existente `tests/test_accounting_cycle.py` (cierre, fiscalidad, presupuestos, analítica y exportaciones). El nuevo ensayo `tests/test_accounting_carry_forward.py` añade un activo con vida útil que continúa tras el cierre y un gasto anticipado que se imputa en enero del ejercicio siguiente. Se utilizan fechas fijas 2026/2027, SQLite temporal y cuentas de ensayo; no datos ni declaraciones reales.

| Magnitud esperada | EUR |
|---|---:|
| Capital inicial | 10.000,00 |
| Adquisición del equipo | 3.650,00 |
| Ingresos ordinarios | 2.000,00 |
| Gastos ordinarios | 600,00 |
| Seguro anticipado para enero | 120,00 |
| Amortización de diciembre (31 días de 365) | 310,00 |
| Resultado 2026 tras ajustes | 1.090,00 |
| Activo total al cierre / apertura | 11.090,00 |
| Amortización de enero | 310,00 |
| Imputación del seguro en enero | 120,00 |
| Resultado acumulado en enero de 2027 | -430,00 |
| Activo total tras ajustes de enero | 10.660,00 |

Se exige que el cierre rechace periodos abiertos indebidamente y ajustes o amortizaciones pendientes del ejercicio, pero admita obligaciones programadas del siguiente ejercicio. El cierre debe ser idempotente, rechazar una huella de previsualización incorrecta, conservar el resultado archivado, dejar saldos de cierre a cero y trasladar el patrimonio a la apertura. En enero se comprueban valor neto del activo (3.030,00 EUR), saldo del seguro (cero), equilibrio patrimonial, aislamiento entre empresas e integridad SQLite. La prueba no calcula el impuesto sobre beneficios ni valida criterios de amortización fiscal. No acredita cierre legal de una empresa.

Ejecución individual: `python -m unittest discover -s tests -p test_accounting_carry_forward.py -v`. Se incorpora también por descubrimiento a la regresión general. Valores anteriores son expectativas verificables, no resultados observados; pendiente ejecución CI.

## FUN-04 — aislamiento fiscal IVA/IGIC y conciliación interna

El ensayo `tests/test_tax_regime_isolation.py` utiliza dos empresas ficticias independientes, con idénticas bases de venta (200 EUR) y compra (100 EUR), tipos de prueba del 7 % y 21 %, y retenciones introducidas de 30 EUR y 15 EUR respectivamente. Las cifras son parámetros sintéticos, no reglas de determinación de tipos ni de retención legal. Se registran documentos externos, se contabilizan, se clasifican las líneas y se comprueba la conciliación interna por fecha contable y el libro por fecha fiscal, coincidentes en este caso.

| Magnitud esperada | IGIC (EUR) | IVA (EUR) |
|---|---:|---:|
| Cuota repercutida | 14,00 | 42,00 |
| Cuota soportada de ensayo | 7,00 | 21,00 |
| Diferencia indicativa | 7,00 | 21,00 |
| Retención en ventas | 30,00 | 30,00 |
| Retención en compras | 15,00 | 15,00 |
| Líquido factura de venta | 184,00 | 212,00 |
| Líquido factura de compra | 92,00 | 106,00 |

Se exige rechazo del régimen contrario al de la empresa y de la clasificación de tipo incoherente con la cuota, equilibrio de los asientos, idempotencia de revisión, separación de empresas y ausencia de incidencias antes de una reversión. Una reversión contable posterior en IGIC debe mantener el registro fiscal original, generar la advertencia de ausencia de rectificación fiscal y reducir la cuota repercutida contable a cero, sin alterar los informes IVA de la otra empresa. Se verifica integridad de SQLite.

Limitaciones: el libro es interno, no una autoliquidación; no incorpora rectificativas fiscales, compensaciones, prorrata, importaciones, inversión del sujeto pasivo ni comprobación jurídica de deducibilidad. El ensayo no emite facturas ni presenta modelos oficiales. Se conserva la prueba existente de revisión fiscal y rectificación de nombre. Se requiere revisión específica de las subcuentas tributarias y tratamiento de fechas fiscales diferentes de las contables. Ejecutar `python -m unittest discover -s tests -p test_tax_regime_isolation.py -v`. Estado: código publicado, resultados esperados pendientes de CI.

## FUN-03 — consolidación salarial de varios trabajadores y centros

Se conserva la regresión extensa de `tests/test_payroll.py`, que cubre cálculo, incidencias, propuestas, aprobación independiente, remesas de laboratorio e informes. El nuevo ensayo `tests/test_payroll_multi_worker.py` añade tres trabajadores ficticios, dos centros y un cierre de jornada en Atlantic/Canary. Dos simulaciones salariales se cierran con revisión independiente y la tercera permanece en borrador. Los parámetros de cotización (5 % trabajador, 10 % empresa) y retención (5 %) son exclusivamente sintéticos, no corresponden a una determinación normativa.

| Magnitud esperada | Central | Sucursal | Total cerrado |
|---|---:|---:|---:|
| Bruto (EUR) | 1.200,00 | 1.800,00 | 3.000,00 |
| Cotización trabajador (EUR) | 60,00 | 90,00 | 150,00 |
| Retención (EUR) | 60,00 | 90,00 | 150,00 |
| Líquido (EUR) | 1.080,00 | 1.620,00 | 2.700,00 |
| Cotización empresa (EUR) | 120,00 | 180,00 | 300,00 |
| Coste empresarial (EUR) | 1.320,00 | 1.980,00 | 3.300,00 |

Se exige exclusión del tercer borrador (999 EUR), conciliación de los agregados por centro, equilibrio de la propuesta contable individual, rechazo de autoaprobación, conservación de la adscripción histórica tras renombrar un centro, aislamiento de la otra empresa y ausencia de asientos reales derivados del cierre salarial. Comprobación final de integridad. No se acredita cálculo legal de nóminas, pago, cotización ni presentación de declaraciones oficiales. Ejecución: `python -m unittest discover -s tests -p test_payroll_multi_worker.py -v`. Estado: código publicado, resultados pendientes de CI.

## FUN-05 — rentabilidad de campaña con varias cadenas comerciales

Se conserva la regresión CRM existente, incluidos los ensayos de paginación y benchmark. El nuevo caso `tests/test_crm_campaign_multi_chain.py` añade dos oportunidades del mismo cliente atribuidas a una campaña, con dos cadenas comerciales completas, cada una por una base de 100 EUR. Se registran entradas de una unidad a 40 y 60 EUR, expediciones y facturas externas ficticias contabilizadas. Se declara un coste de campaña de 25 EUR, sin comunicaciones reales ni emisión fiscal.

| Magnitud esperada | FIFO (EUR) | PMP (EUR) |
|---|---:|---:|
| Base conjunta | 200,00 | 200,00 |
| Coste logístico | 100,00 | 100,00 |
| Margen bruto | 100,00 | 100,00 |
| Coste de campaña (una sola vez) | 25,00 | 25,00 |
| Contribución indicativa | 75,00 | 75,00 |
| Margen parcial tras devolver media unidad de la primera venta | 40,00 | 50,00 |

Se exige igualdad de totales en todas las agrupaciones y páginas, rechazo de vínculo duplicado, cobertura completa antes de la devolución, y cobertura del 50 % después de la devolución sin rectificación conciliada. En ese caso la contribución total de campaña debe permanecer indeterminada, no cero ni una extrapolación; los subtotales solo representan la cadena cubierta. Se comprueba aislamiento entre empresas e integridad SQLite. No equivale a beneficio contable, ROI real ni validación fiscal. Ejecución: `python -m unittest discover -s tests -p test_crm_campaign_multi_chain.py -v`. Estado: código publicado, resultados pendientes de CI.

## FUN-06 — conciliación presupuestaria y dimensiones analíticas

El ensayo `tests/test_management_reconciliation.py` añade un presupuesto aprobado por un usuario independiente, con dos centros de trabajo y dos dimensiones analíticas (centros de coste y proyectos). Los importes son ficticios. El gasto compartido de 200 EUR no tiene centro contable y, por tanto, permanece como partida sin presupuesto, aunque se distribuya analíticamente en 120 EUR y 80 EUR. La imputación analítica no modifica el diario ni el centro contable.

| Magnitud | Presupuesto (EUR) | Real esperado (EUR) | Desviación favorable (EUR) |
|---|---:|---:|---:|
| Ingresos Comercial | 2.500 | 2.700 | +200 |
| Gastos Comercial | 800 | 750 | +50 |
| Gastos Operaciones | 700 | 900 | -200 |
| Gastos sin centro contable | 0 | 200 | -200 |
| Margen de gestión | 1.000 | 850 | -150 |

Se exige que los dos informes analíticos concilien por separado con los 850 EUR de margen contable, sin sumar dimensiones. En la dimensión coste, el margen Comercial es 1.830 EUR y el de Operaciones -980 EUR. Una revisión de la imputación deja 10 EUR sin imputar, conserva el total y permite reproducir las agrupaciones anteriores por corte de asignación. Un asiento posterior de 100 EUR de ingresos eleva el margen real a 950 EUR; el corte contable anterior conserva 850 EUR. Se comprueba exclusión de borradores, independencia de aprobación, aislamiento multiempresa e integridad SQLite. No equivale a cuentas anuales ni certificación comercial.

Ejecución individual: `python -m unittest discover -s tests -p test_management_reconciliation.py -v`. Estado: código publicado, resultados esperados pendientes de CI.

## SEC-01 — seguridad multiempresa, permisos vigentes y sesiones

El nuevo ensayo `tests/test_security_boundaries.py` utiliza exclusivamente identidades y datos sintéticos en una base temporal. Una misma identidad pertenece a dos empresas, con permisos independientes. Se comprueba que las consultas y escrituras se autorizan según la pertenencia y el permiso vigente del módulo, que no se concede acceso operativo por ser administrador de plataforma sin pertenencia, y que una exportación contable queda inaccesible tras revocar el permiso aunque la sesión siga abierta. La retirada de una pertenencia no elimina el acceso legítimo a la otra empresa. Se verifica almacenamiento de la huella de sesión, rechazo de reutilización de una sesión cerrada y rechazo de sesiones caducadas. La consulta de contactos sin permisos devuelve una lista vacía, conforme al contrato actual.

El segundo caso utiliza el laboratorio de expediente privado RRHH con clave temporal independiente. Requiere simultáneamente permisos RRHH y RRHH privado, comprueba acceso de solo lectura y revocación inmediata, aislamiento de empresas, ausencia del identificador ficticio en el campo cifrado y trazabilidad de lecturas y escritura sin guardar contenido privado en el detalle del evento. Las respuestas HTTP de acceso autorizado, denegado y modificación sin cabecera de solicitud válida deben incluir no-store, DENY y nosniff. Se ha corregido el retorno temprano del middleware para aplicar esas cabeceras también a la denegación de modificación. Comprobación final de integridad SQLite.

Ejecutar `python -m unittest discover -s tests -p test_security_boundaries.py -v`. Estado: código publicado, ejecución pendiente. No es una auditoría de penetración ni certificación RGPD; quedan pendientes pruebas independientes de TLS, ACL Windows y clave externa, amenazas de red, fuerza bruta, cobertura exhaustiva de rutas y concurrencia. No se afirma revocación retroactiva de operaciones ya iniciadas, ni que quitar una pertenencia invalide todas las sesiones de la identidad.

## PERF-01 — carga concurrente de ocho sesiones independientes

El ensayo `tests/test_mixed_concurrent_workload.py` simula ocho sesiones HTTP autenticadas, cuatro por empresa, con permisos contables de escritura. Cada sesión solicita una operación compartida con clave de idempotencia idéntica dentro de su empresa y tres asientos propios; consulta el diario entre escrituras. Se esperan 88 solicitudes HTTP (sin contar preparación), 26 asientos únicos, 13 por empresa, numeración consecutiva independiente y 220 EUR de suma del Debe por empresa. Se registran duración de la carga y latencias p50, p95 y máxima sin establecer un umbral de rendimiento dependiente de hardware. Se exige integridad final. Las solicitudes se ejecutan mediante TestClient en proceso, no equivalen a ocho terminales físicos ni a una certificación de capacidad LAN.

Un segundo ensayo mantiene un bloqueo de escritura real en SQLite hasta que expire el tiempo de espera del servidor (10 segundos). Se espera respuesta HTTP 503 con Retry-After de un segundo, sin filtrar rutas, sin inserción parcial, y recuperación de la operación tras liberar el bloqueo. Se traduce únicamente SQLITE_BUSY y SQLITE_LOCKED (incluidos códigos extendidos) en el contexto de transacción; otros errores conservan su tratamiento anterior. No hay reintento automático: el usuario debe verificar el resultado antes de repetir, especialmente si la operación carece de clave de idempotencia. No se altera el esquema ni la política de escritura WAL.

Ejecución individual: `python -m unittest discover -s tests -p test_mixed_concurrent_workload.py -v`. Estado: código publicado, resultados pendientes de CI. Para aceptación final se requieren mediciones sobre Windows real, red HTTPS, almacenamiento local, cargas mixtas, copias simultáneas y sesiones prolongadas. No se establece un número máximo comercial de usuarios a partir de este ensayo.

## REC-01 — interrupción de escritura y publicación de copias verificadas

El ensayo `tests/test_recovery_acceptance.py` utiliza la base SQLite temporal de dos empresas ficticias. Un proceso hijo abre una transacción de escritura, modifica un artículo sin confirmar y señaliza que la transacción permanece abierta. Mientras tanto se obtiene una copia mediante la API SQLite de backup. Se exige que la copia conserve únicamente el estado confirmado y supere el informe de integridad. Se termina exclusivamente el proceso hijo de ensayo, se comprueba la recuperación del estado confirmado en la base original y se consulta la copia de forma independiente, incluyendo aislamiento entre empresas y conservación de modificaciones posteriores en la base original. No se simula el corte de corriente físico ni el fallo de disco.

Las copias manuales del instalador y la utilidad independiente se preparan en un directorio temporal con extensión .pending; solo tras verificar integridad SQLite y referencias (y esquema en deploy.py) se sincroniza el archivo y se publica el nombre definitivo. Las copias automáticas mantienen adicionalmente la comprobación funcional existente. En Windows se utiliza rename sin sobrescritura; en POSIX enlace duro exclusivo en el mismo sistema de archivos local. Si el sistema de archivos no permite esa operación, la copia falla sin sustituir la existente. Se comprueba fallo de copia, conservación de copia anterior y colisión de destino. Una interrupción abrupta puede dejar un directorio temporal o fichero .pending; no se considera copia válida ni se elimina automáticamente. Verificar con el servidor detenido antes de retirar esos restos. El procedimiento no garantiza persistencia de metadatos de directorio ante pérdida física de alimentación ni protección ante destrucción del soporte. Conservar copias externas, claves de RRHH por separado y ensayar restauración.

Ejecución: `python -m unittest discover -s tests -p test_recovery_acceptance.py -v`. Estado: código publicado, CI pendiente. La restauración real sigue requiriendo detener ERP360, verificar la copia y confirmar expresamente la sustitución; el procedimiento no restaura automáticamente ni recupera cambios posteriores al punto de copia.
