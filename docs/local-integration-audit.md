# ERP360 Local — auditoría conjunta de integración

## Alcance y decisión

Fecha: 14/12/2026. Candidato de referencia congelado: PR 57, head c777fc542c96ab6bcb59a80c095428148518b7c8, versión 0.11.0-beta.2, esquema 112. Rama de auditoría: develop/update-center. Sin fusionar ni etiquetar ni declarar salida comercial. La auditoría automática nueva se identifica por el checkout exacto, no por el número de versión reutilizado.

## Hallazgos de revisión estática

| ID | Hallazgo | Prioridad | Disposición |
|---|---|---|---|
| INT-01 | Los tres mecanismos de copia por extensión/glob incluían los módulos update_*.py de laboratorio en paquetes convencionales o releases instaladas. | P1 para distribución desde esta rama | Se excluye el prefijo experimental en build.ps1, build-portable.ps1 y deploy.install. Se añaden aserciones de ausencia en el payload convencional y en las instalaciones nuevas/Portable. Validación CI pendiente. No eliminar archivos de instalaciones anteriores. |
| INT-02 | El acceso gráfico experimental depende de un indicador de laboratorio; no constituye autorización ni prueba de datos sintéticos. | P1 si se activase comercialmente | Mantener oculto por defecto y separar motores de los paquetes. No incluir indicador en distribución. |
| INT-03 | El instalador convencional verifica una migración aislada y publica la release; start verifica/migra la base activa al arrancar. No integra el nuevo plan firmado con la publicación y rollback. | Bloqueo para actualización comercial automática | Mantener proceso convencional de candidato no firmado; no anunciar migración comercial integrada. Requiere decisión y ensayo de una versión destino real. |
| INT-04 | El retorno 7B solo ensaya publicación de base y metadatos con marcador; no restituye runtime, gestión, servicio, configuración ni fusiona operaciones posteriores. | Bloqueo para rollback comercial | No exponer ni distribuir el motor experimental. Conservar archivo posterior y exigir reconciliación supervisada. |
| INT-05 | La comprobación Authenticode de laboratorio admite huella manual, consulta estado y presencia de certificado de sello; falta política persistente de editor, renovación y revocación verificadas. | Bloqueo de distribución automática segura | Certificado de producción y aceptación de EXE firmado pendientes. Recuperación criptográfica de emergencia pendiente. |
| INT-06 | Los recibos locales y bloqueos cooperativos no sustituyen ACL, custodia, copia externa, control de cuota o resistencia a corte eléctrico. | Bloqueo antes de datos reales | Verificación física de Windows, permisos y recuperación; no afirmar resistencia a administrador hostil. |
| INT-07 | Inventarios de dependencias y licencias preliminares, no aprobación jurídica ni firma comercial; resolución transitiva Online no fijada. | Bloqueo de comercialización | Completar expediente SBOM y revisión de redistribución, condiciones comerciales y política de licencias. |

## Regresión de una única revisión

Se añade .github/workflows/integration-audit.yml, que llama a checks.yml, update-center-lab.yml, windows-installer.yml, windows-portable.yml y licensing-gui.yml. Se ejecutan pruebas unitarias empresariales y del actualizador (algunos casos se repiten), comprobación JavaScript, navegador Chromium, instalación/recuperación convencional en Windows y Linux, auditoría pip-audit, compilación y prueba de instaladores Online/Offline, Portable y traslado, GUI de licencias, GUI del actualizador y validación de exclusión. Job audit-result exige éxito de todos, sin crear etiqueta, release ni bundle comercial. Los binarios que produzcan los jobs son artefactos de ensayo sin firma. El éxito CI no valida Windows 10/11 físico, equipo desconectado, LAN real, servicio con ACL revisadas, licencia contractual, aprobación legal ni migración comercial del nuevo actualizador.

## Criterio de aceptación

1. Registrar SHA, run, resultados y skips reales; corregir cualquier fallo de regresión antes de considerar un nuevo candidato.
2. Verificar de forma independiente los artefactos nuevos y su inventario; no confundirlos con el candidato congelado. La prueba de exclusión se refiere a distribuciones nuevas, no limpia instalaciones previamente contaminadas.
3. Separar el cierre de Local 1.0 de un futuro actualizador comercial: las funciones experimentales quedan fuera del paquete convencional y no se presentan como disponibles al cliente.
4. Gate B: aceptación física con datos sintéticos, incluyendo restauración, servicio y modalidad LAN HTTPS.
5. Gate C: firma, licencias, distribución, soporte, seguridad y aprobación contractual. No fusionar ni publicar antes de aceptación expresa.

Estado inicial: cambios y flujo CI publicados en rama aislada; pendiente resultado de la nueva ejecución conjunta. Candidato original permanece intacto. Enterprise/PostgreSQL fuera de alcance.
