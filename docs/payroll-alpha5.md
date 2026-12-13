# ERP360 0.9.0-alpha.5 — Retenciones de IRPF
Esquema 78. Laboratorio exclusivamente sintético. No implementa el algoritmo fiscal oficial ni genera declaraciones.

## Operativa
En un borrador activo con cierre vigente y entradas salariales guardadas, abrir Simular IRPF. Introducir fecha prevista de pago (no anterior al primer día del mes de origen), base manual, tipo manual de hasta dos decimales porcentuales y referencia ficticia. El ejercicio de simulación se obtiene del año de esa fecha; no es una determinación de imputación fiscal legal. No introducir datos personales, familiares ni sanitarios en la referencia. Se admiten importes cero y porcentajes entre 0 y 100 como límites técnicos, no legales.
Se almacena base en céntimos y tipo en puntos básicos (5,25 % = 525). Cálculo de ensayo: (base_cents * rate_bp + 5000) // 10000. No se afirma que este redondeo sea el fiscal aplicable. La base no se deriva de los devengos; el tipo no se determina automáticamente. No se aplican las retenciones a la nómina ni se acredita pago.

Cada revisión conserva entradas, huella de origen, fecha, base, porcentaje, importe, método, referencia, actor y fecha de creación. No se sobrescriben revisiones. Si se modifican las entradas, se cancela el borrador o se reabre el cierre, el origen se marca desactualizado. No se almacenan datos del modelo 145 ni se envían datos a servicios externos.

## Referencias oficiales consultadas (13/12/2026)
- https://sede.agenciatributaria.gob.es/Sede/Retenciones.shtml
- https://sede.agenciatributaria.gob.es/Sede/ayuda/descarga-programas-ayuda/retenciones/ejercicio-2026.html
- https://sede.agenciatributaria.gob.es/Sede/ayuda/descarga-programas-ayuda/retenciones/ejercicio-2026/ejercicio-2026__.html
- https://sede.agenciatributaria.gob.es/Sede/ayuda/consultas-informaticas/presentacion-declaraciones-ayuda-tecnica/modelo-111/servicio-calculo-retenciones.html

La AEAT distingue versiones del algoritmo dentro de un ejercicio: en 2026, hasta el 9 de septiembre y desde el 10 de septiembre. La futura implementación deberá identificar vigencias exactas y preservar versión del algoritmo, entradas, regularizaciones y resultados reproducibles, contrastados con casos oficiales. Los enlaces no son prueba de que el algoritmo haya sido implementado.

## Validación
Pruebas API de precisión, cero, fechas, cambio de ejercicio, aislamiento, concurrencia, histórico, permisos y obsolescencia; Chromium de preparación de borrador, entradas y simulación. Informe de integridad recalcula importes. Pendiente ejecución CI.

## Pendientes
Modelo 145 y protección específica de datos fiscales, estimación anual, regularizaciones, reglas especiales, cálculo oficial, verificación independiente, modelos 111 y 190, contabilidad y nómina definitiva. No utilizar datos reales.
