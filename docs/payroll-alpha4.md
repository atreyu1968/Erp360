# ERP360 0.9.0-alpha.4 — Parámetros de cotización
Esquema 77. Laboratorio exclusivamente sintético. No implementa las reglas legales españolas, ni genera liquidaciones oficiales.

## Configuración
Nóminas → Parámetros de cotización. Cada regla tiene perfil interno, código, descripción, vigencia (primer día del mes), código de base compartida, límites inferior y superior de base en céntimos, tipos independientes del trabajador y de la empresa, estado y fuente textual. Una nueva versión debe ser posterior a las anteriores del mismo perfil y código. Los tipos se introducen como porcentajes con hasta cuatro decimales y se almacenan en partes por millón de la unidad (5,25 % = 52500 ppm). No se incluyen tablas legales preconfiguradas ni se verifica la fuente. Utilizar solo fuentes e importes ficticios.

## Simulación
Crear un borrador con cierre vigente y guardar al menos un concepto retributivo. Abrir Simular cotizaciones, elegir perfil e introducir una base manual por cada código requerido. Las reglas activas del perfil se seleccionan al primer día del mes. Se rechazan bases que incumplan cualquiera de sus límites, sin ajustar automáticamente. El servidor calcula cada cuota en céntimos enteros con redondeo de mitad hacia arriba: (base_cents * rate_ppm + 500000) // 1000000. Se suman las cuotas redondeadas por componente y por sujeto. No se asigna automáticamente un perfil o base a un contrato. Las bases son manuales y no se derivan de los devengos.

Cada simulación conserva reglas, bases, resultados, revisión y huella de las entradas salariales, responsable, fecha y huella propia. Se impiden cambios concurrentes de entradas y parámetros mediante comprobación de revisión e identificadores. Cambios posteriores de las reglas vigentes, entradas o cierre marcan el origen como desactualizado. Las revisiones previas siguen consultables. No se incorporan las cuotas a las deducciones ni se generan pagos, asientos o nóminas definitivas.

## Validación
Pruebas de API de vigencia, límites, céntimos, redondeo, aislamiento, concurrencia, inmutabilidad y desactualización; prueba Chromium del catálogo; informe de integridad recalcula cuotas históricas. Pendiente ejecución CI.

## Pendientes
Contrastar normativa vigente y fuentes oficiales de Seguridad Social, bases mínimas y máximas por grupo y período, regímenes, contingencias, desempleo, formación, FOGASA, MEI, solidaridad, horas extraordinarias, primas de accidentes y enfermedades profesionales, bonificaciones, reglas de incapacidad y tiempo parcial, prorrateo, tipos por vigencia exacta y validación de liquidaciones. No se afirma que la fórmula técnica de simulación sea la regla de redondeo legal. Próxima fase: IRPF, con separación de datos personales, reglas verificadas y pruebas oficiales antes de producción.
