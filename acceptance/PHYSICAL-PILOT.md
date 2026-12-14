# Piloto físico Local — beta.2 congelada

**Estado: no ejecutado en equipos físicos.** Usar únicamente datos ficticios y una red aislada. No instalar en equipos de producción, no utilizar datos personales reales ni desactivar las protecciones de Windows para ejecutar un paquete sin firma.

1. Obtener el [candidato exacto](https://github.com/atreyu1968/Erp360/actions/runs/49400427212/artifacts/16813741463). Verificar SHA-256 del ZIP exterior: `30432cc163dfe0e3bdbf81c14f830fe946dee9abab715a6597cad5f79eed74d0`. Revisar manifiesto y hashes internos.
2. Preparar Windows 10 y 11 x64 limpios y representativos, sin Python global para Offline; desconectar Internet antes de instalar. Registrar edición/build de Windows y condición de aislamiento, no nombres de equipo ni usuarios.
3. Probar los tres paquetes, el asistente y el administrador a distintas escalas. Conservar evidencia anonimizada y asignarle un identificador local.
4. Configurar red LAN HTTPS con CA confiable, dos terminales independientes y servidor en disco local. No compartir SQLite por SMB/NFS; no exponer a Internet.
5. Ejecutar el protocolo existente `docs/local-acceptance-protocol.md`, incluida restauración y recuperación de RRHH en entorno aislado. Usar copias y claves ficticias, nunca publicar bases de datos, claves o credenciales.
6. Copiar `physical-pilot-template.json` a un fichero nuevo. Rellenar cada fila solo después de comprobar el criterio: pass, fail o not_run. Registrar fecha ISO, entorno anonimizado, rol revisor, identificador de evidencia y notas. En caso de fallo, no eliminar la fila ni declarar aprobación.
7. Validar formato: `python acceptance/check_pilot_evidence.py informe.json` desde un equipo de revisión con Python; esto no requiere Python en el equipo sometido a prueba. Añadir `--require-complete` para un código de salida no cero si hay casos pendientes o fallidos.
8. Presentar resultados al responsable técnico, funcional y legal/comercial. La herramienta solo comprueba campos; no comprueba autenticidad de las evidencias ni aprueba RC1.

La prueba automatizada de GitHub no sustituye este piloto. La reinstalación de la misma versión no constituye actualización desde versión anterior. Los casos SUP y LEG requieren evaluación competente independiente. No comercializar el candidato sin firma y aprobación.
