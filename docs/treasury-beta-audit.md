# ERP360 0.7 Beta 1 — Informe de estabilización de Tesorería

## Base de referencia
Alfa 10, commit 69d24e0f5a937787eb8b96400fbcf0f078da47e9: 317 pruebas de regresión superadas, Chromium e instalación Windows/Linux correctos (Actions 49043527875). Estos resultados corresponden a Alfa 10, no a Beta 1. La Beta requiere su propia ejecución de CI.

## Hallazgos y medidas
| Hallazgo | Medida aplicada | Validación prevista |
|---|---|---|
| Cambios de perfil durante reserva | Bloqueo de revisión mientras exista reserva activa | Prueba transversal |
| Desactivación o cambio de centro de banco con reserva | Bloqueo en actualización de ficha | Regresión de tesorería |
| Reversión de factura reservada | Protección adicional SQL | Integridad y regresión |
| Perfiles históricos sin revisión global | Comprobación offline de todas las revisiones, huellas e identidad | Informe de integridad |
| XLSX con dimensiones declaradas incompletas | Validación de coordenadas reales, fórmulas, relaciones externas y recálculo de dimensiones | Prueba XLSX adulterado |
| Selección visual de cuotas reservadas | Ocultación en asistentes de liquidación y bloqueo de edición de calendarios | Chromium y API |
| Ambigüedad sobre aptitud comercial | Estado de preparación por empresa; ejecución deshabilitada | API y Chromium |

## Prueba transversal automatizada
Datos ficticios: factura de cliente 92 EUR y proveedor 92 EUR; remesa SCT interna de proveedor; bloqueo del cambio de perfil y de liquidación durante reserva; cancelación; pago parcial 40 EUR; cobro completo 92 EUR; saldo contable 52 EUR; importación del extracto de dos movimientos; conciliación de ambas partidas; deuda pendiente 52 EUR; previsión de saldo final 0 EUR; integridad y aislamiento multiempresa. La prueba no transmite órdenes bancarias ni certifica fondos disponibles.

## Criterios de salida
- Regresión completa, Chromium e instalación/migración en Linux y Windows superados.
- Comprobación de integridad del ciclo transversal.
- Ninguna operación fiscal o bancaria de producción habilitada.
- Defectos pendientes y alcance documentados.

## Pendientes antes de producción
- XML SEPA operativo conforme a XSD/reglas EPC y validación de banco; mandatos, devoluciones, plazos y autorizaciones. No se debe enviar el XML interno al banco.
- Norma 43, CAMT.053, correcciones de extractos, comisiones y conciliación avanzada.
- Anticipos, descuentos, divisas y renegociaciones tras liquidación.
- Cifrado específico, controles de acceso reforzados, segregación de autorizaciones, pruebas de carga, restauración y revisión externa.
- Cumplimiento fiscal, laboral y de protección de datos, instalación comercial y soporte.

Esta Beta es una estabilización funcional, no una certificación ni un producto listo para comercialización. No utilizar datos personales o bancarios reales.
