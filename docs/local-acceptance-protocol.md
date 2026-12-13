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
