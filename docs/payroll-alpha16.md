# ERP360 0.9.0-alpha.16 — Intercambio laboral y fiscal interno
Esquema 88. Solo datos sintéticos. No genera modelos oficiales, certificados firmados, XML RED/SILTRA o Contrat@, ni comunica datos a terceros.

En Nóminas > Consultar mes > Intercambio de ensayo, seleccionar tipo e intervalo de devengo (hasta doce meses y 1000 nóminas cerradas). Previsualizar, confirmar uso de ensayo y asignar código. Se recalculan los orígenes y se exige coincidencia SHA-256 de la previsualización. El expediente se guarda inmutable; descarga JSON no oficial con auditoría y huella. Permisos separados de Nóminas e Intercambio laboral. No se incluyen NIF, NUSS, CCC, IBAN ni nombres personales; códigos internos no equivalen a anonimización.

Tipos: retenciones por mes previsto de pago, retenciones por ejercicio simulado y trabajador, cotizaciones por regla simulada, referencias contractuales de nóminas cerradas, resumen salarial individual (agrupado por trabajador y año). Los importes de retención son manuales simulados y se restringen a los devengos seleccionados. No cubren todas las rentas ni pagos reales. Los contratos no representan una cola de comunicaciones de altas, bajas o variaciones. No se requiere ni se afirma homologación en esta fase.

Referencias de partida consultadas 13/12/2026:
- AEAT modelo 111: https://sede.agenciatributaria.gob.es/Sede/procedimientos/GH01.shtml
- AEAT modelo 190: https://sede.agenciatributaria.gob.es/Sede/procedimientoini/GI10.shtml
- Diseños de registro AEAT: https://sede.agenciatributaria.gob.es/Sede/ayuda/disenos-registro/modelos-100-199.html
- Seguridad Social, especificaciones técnicas SLD: https://www.seg-social.es/wps/portal/wss/internet/InformacionUtil/5300/2837/2838/2841/187199?changeLanguage=es
- SEPE Contrat@, información general sobre ficheros XML: https://www.sepe.es/HomeSepe/gl/preguntas-frecuentes/preguntas-frecuentes-contrata.html

Pendiente: clasificación fiscal y laboral completa, pagos efectivos, identificación protegida, tramos de cotización, formatos y versiones oficiales por ejercicio, validadores, firma y canal autorizado, respuestas y rectificaciones. No se han implementado ni verificado los diseños oficiales. No presentar estos expedientes a organismos públicos.

Pruebas API, integridad y recorrido Chromium incorporadas; ejecución CI pendiente. Próxima fase: auditoría integral y cierre del laboratorio de nóminas, no habilitación comercial automática.
