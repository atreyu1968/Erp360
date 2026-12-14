# Acta de auditoría final técnica — ERP360 Business Suite Local

**Fecha:** 14/12/2026. **Producto:** ERP360 Local, comercial, multiempresa/multiusuario/multicentro. **Versión:** 0.11.0-beta.2. **Motor:** SQLite, esquema 112. **Revisión auditada:** main 19ea826f08cc3f5fc5ba72d0fd55b803239ae572; árbol 91af260bcb9eceef33fe0bba320d82cf9e963b35. **Antecedente:** PR 57, head c777fc542c96ab6bcb59a80c095428148518b7c8, gate 49174858242. **Método:** revisión de código dirigido, inspección de definiciones de workflows, consulta de sus logs y artefactos, comparación con protocolo de aceptación. No se ha ejecutado una instalación física, una auditoría de penetración independiente ni una auditoría legal. No se han utilizado datos reales. No se modifica la revisión auditada.

## Dictamen

**APTO PARA ENSAYO CONTROLADO CON DATOS FICTICIOS. NO APTO PARA PUBLICACIÓN COMERCIAL ESTABLE 1.0 NI EXPLOTACIÓN CON DATOS REALES.** La regresión automatizada es favorable; los riesgos de implantación, seguridad, distribución y cumplimiento descritos permanecen abiertos. No se certifica conformidad tributaria, laboral o de protección de datos. No se autoriza el salto a Enterprise.

## 1. Evidencias verificadas

| Evidencia | Resultado | Fuente |
|---|---|---|
| Regresión unittest | 639 pruebas, 0 fallos, 297,967 s, OK | [49323040049](https://github.com/atreyu1968/Erp360/actions/runs/49323040049), job 151771289564 |
| Sintaxis Python y JS | Superada | mismo job |
| Auditoría de dependencias | No known vulnerabilities found | job 151771288950 |
| Navegador | Chromium, smoke superado | job 151771289797 |
| Instalación Windows / Linux | Ambas superadas | jobs 151771289539 / 151771289566 |
| EXE online y offline | Instalación silenciosa, actualización/reinstalación y desinstalación preservando base y copias; inventario | [49323040267](https://github.com/atreyu1968/Erp360/actions/runs/49323040267) |
| Portable | Arranque, dato, copia, parada, traslado, nuevo arranque | [49323040064](https://github.com/atreyu1968/Erp360/actions/runs/49323040064) |
| Licensing Center | Renderizado Linux Xvfb y lectura de cliente, licencia y eventos | [49323040071](https://github.com/atreyu1968/Erp360/actions/runs/49323040071) |
| Gate consolidado anterior | Diez trabajos superados, ensamblado y SHA-256; revisión de integración previa del mismo árbol | [49174858242](https://github.com/atreyu1968/Erp360/actions/runs/49174858242) |

Los nueve jobs de cuatro workflows de main han concluido satisfactoriamente. El gate consolidado citado se ejecutó en la revisión anterior de integración, no es un gate independiente ejecutado en main. No se ha descargado ni ejecutado el binario físicamente durante esta auditoría. Los logs de Windows muestran Python global instalado en CI; la variante offline emplea un intérprete privado y pip sin índice, pero no se desconectó el runner ni se eliminó Python global. La actualización EXE reinstala el mismo candidato, no prueba todas las migraciones históricas. El renderizado del emisor no es una comprobación visual en Windows. El resultado de pip-audit no demuestra ausencia universal de vulnerabilidades ni cobertura de todos los binarios nativos.

### Paquetes verificados en Actions

- [Online main, artefacto 16774361939](https://github.com/atreyu1968/Erp360/actions/runs/49323040267/artifacts/16774361939).
- [Offline main, artefacto 16772227442](https://github.com/atreyu1968/Erp360/actions/runs/49323040267/artifacts/16772227442).
- [Portable main, artefacto 16773012575](https://github.com/atreyu1968/Erp360/actions/runs/49323040064/artifacts/16773012575).
- [Consolidado del gate anterior, artefacto 16701273878](https://github.com/atreyu1968/Erp360/actions/runs/49174858242/artifacts/16701273878). Verificar manifiesto, revisión y hash antes de ejecutar. Sin firma. No es release comercial.

## 2. Integridad funcional y económica

Los siguientes tests aparecen como OK en el job 151771289564. Las magnitudes son aserciones del código ejecutado, no observaciones de una empresa real.

| Circuito | Aserciones verificadas |
|---|---|
| Compra-venta-tesorería | Compra 428,00 EUR; venta 214,00 EUR; 8 unidades restantes; FIFO/PMP 320,00 EUR; cobro 214,00; pago 200,00; proveedor pendiente 228,00; cliente 0; caja +14,00; 4 asientos; aislamiento |
| Cierre contable | Resultado 2026 1.090 EUR; apertura 11.090 EUR; enero 2027 resultado -430 EUR y activo 10.660 EUR; continuidad amortización/seguro |
| IVA/IGIC | Empresas aisladas, cuotas repercutidas 14/42 EUR, soportadas 7/21 EUR, diferencia 7/21 EUR; revisión y rechazo de régimen incorrecto |
| Nóminas simuladas | 3 trabajadores ficticios, 2 centros; 2 cierres y 1 borrador excluido; bruto 3.000, líquido 2.700, coste 3.300 EUR; no contabilización salarial real |
| CRM | Dos cadenas; margen 100 EUR; coste campaña 25 EUR una sola vez; contribución 75 EUR; devolución sin conciliación deja contribución total indeterminada |
| Gestión | Margen presupuestado 1.000, real 850, desviación -150 EUR; dimensiones analíticas concilian separadamente y se preservan cortes anteriores |
| Seguridad | Pertenencias por empresa, permiso vigente, revocación, sesiones caducadas, expediente privado RRHH cifrado, cabeceras |
| Recuperación | Escritura no confirmada excluida del respaldo, copia independiente, destino sin sobrescritura, invalidación de sesiones en restauración y traslado |

Fuentes: tests/test_business_circuit.py, test_accounting_carry_forward.py, test_tax_regime_isolation.py, test_payroll_multi_worker.py, test_crm_campaign_multi_chain.py, test_management_reconciliation.py, test_security_boundaries.py, test_recovery_acceptance.py, test_transfer_recovery.py, test_recovery_destination.py; protocolo docs/local-acceptance-protocol.md. No se acredita emisión fiscal real, legalidad de cálculo salarial ni aceptación de un cliente.

## 3. Rendimiento y recuperación

PERF-01 (test_mixed_concurrent_workload.py, TestClient en proceso): 8 sesiones independientes, 2 empresas, 88 solicitudes, 26 asientos únicos, 13 por empresa, 220 EUR Debe por empresa, numeración independiente e integridad final. Log: 0,838 s, p50 14,05 ms, p95 197,86 ms, máximo 750,96 ms. Se verifica respuesta 503 y Retry-After por bloqueo real SQLite y recuperación posterior sin inserción parcial. No extrapolar a puestos LAN comerciales ni a SLA.

HR_CAPACITY: 100 trabajadores ficticios, 2 empresas, 4 centros, 8.000 eventos, 16 peticiones de informes, 8 lectores, lote de informes 1,041 s; escenario 1,416 s; restauración verificada. CRM benchmark de 250 oportunidades: equivalencia de asignación, 8,762 ms individual frente a 1,044 ms por lote (una repetición, medición sintética). No establecer capacidad máxima comercial.

Revisión deploy.py: WAL, bloqueo, preparación de copia y publicación exclusiva, verificación previa de migración, guardia de publicación interrumpida, recuperación independiente, restauración activa con respaldo preventivo, recuperación en raíz nueva. Pruebas contra enlaces simbólicos, colisiones y pérdida de sesiones. No prueba daño físico del disco ni corte eléctrico; la restauración activa requiere base inicial existente y compatible. La clave externa RRHH debe conservarse aparte. No es alta disponibilidad.

## 4. Hallazgos y acciones de cierre

| ID | Prioridad | Estado y evidencia | Criterio de cierre |
|---|---|---|---|
| A01 | Alta | app.py login empresarial sin limitación explícita de intentos en el controlador; no se acredita mitigación externa | Política de intentos y retardos, límites por cuenta/origen sin bloqueo abusivo; pruebas y registro de eventos |
| A02 | Alta | Seguridad positiva: scrypt, huella de sesión, HttpOnly/SameSite, HTTPS obligatorio por rutas de arranque administradas LAN, permisos. Falta revisión independiente de todas las rutas, amenazas, MFA administrador y ACL | Prueba de seguridad independiente, endurecimiento, MFA según riesgo, sin hallazgos críticos abiertos |
| A03 | Alta | Offline CI usa host con Python global y conexión; instalador silencioso | VM Windows 10/11 x64 limpia sin Python, red desconectada; arranque y actualización, documentación visual y escalado |
| A04 | Alta | Servicio SCM compilado y canal de parada ensayado; no registro real, ACL ni reinicio del host | Ensayo real bajo LocalService, acceso a archivos y claves, reinicio/parada, comprobar salud HTTPS |
| A05 | Alta | Datos y backup SQLite no tienen acreditado cifrado integral; RRHH privado tiene protección específica; recuperación física no probada | ACL, cifrado de disco/copias según riesgo, copia externa y ensayo servidor sustituto con claves, RPO/RTO medidos |
| A06 | Alta | Los paquetes están sin firma, aunque SHA-256 y manifiesto existen; versión interna se mantiene beta | Firma Authenticode autorizada, verificación de editor, revisión exacta y publicación controlada |
| A07 | Alta | Inventario de componentes existe; commercial_clearance=false, metadata no es dictamen. No se ha identificado en el árbol una licencia de distribución raíz ni verificación completa de activos/nativos | Titularidad/licencia comercial propia y de terceros, avisos, inventario completo, revisión de redistribución, firma |
| A08 | Alta | Facturación no fiscal y nóminas de laboratorio, production_ready=false; pruebas sintéticas no acreditan normativa | Revisión fiscal IVA/IGIC y obligaciones aplicables, laboral y protección de datos; mantener deshabilitados usos no validados o delimitar contractualmente el producto |
| A09 | Alta comercial | Activación informativa, confianza configurable, sin ancla de producción, revocación, límites o contrato | Definir modalidades/precios/derechos; custodia y ancla de producción; renovación, preservación de consulta/exportación/copia; probar antes de aplicar |
| A10 | Media-alta | Dependencias directas fijadas, transitivas resueltas en instalación/compilación; pip-audit sin hallazgos conocidos en esa resolución | Lock reproducible por plataforma, hashes, auditoría de entorno final y componentes nativos, proceso de parches |
| A11 | Media-alta | Ocho sesiones y pruebas de laboratorio positivas; falta carga HTTPS en LAN y copias simultáneas prolongadas | Medir equipos y discos representativos, concurrencia, errores, latencias p95, RPO/RTO; fijar capacidad comercial con evidencia |
| A12 | Media | Versión 0.11.0-beta.2 compartida por múltiples commits; PR 60 manual usuario abierta; guías requieren sincronización con Portable solo loopback y recuperación nueva | Identificador de build único y manifiesto, revisión documental y prueba de enlaces, manuales en distribución, control de cambios |

Las prioridades son juicio técnico del auditor, no una valoración CVSS ni confirmación de explotación. No se han realizado pruebas de fuerza bruta o penetración contra sistemas externos. No se declara que una incidencia no listada no exista.

## 5. Acta de decisión y próximos pasos

**Regresión automatizada:** favorable. **Seguridad:** parcial, no certificada. **Implantación real:** no ejecutada. **Cumplimiento fiscal/laboral/privacidad:** no acreditado. **Firma/redistribución:** pendientes. **Comercial:** no autorizado. **Enterprise:** no iniciado.

Orden de cierre: (1) endurecimiento de autenticación y seguridad; (2) congelación del candidato e identificación inequívoca; (3) aceptación Windows limpio, LAN, SCM y recuperación en segundo equipo; (4) revisión de componentes, firma y alcance fiscal/laboral; (5) revisión de manuales y política de licencias; (6) nuevo gate del commit exacto y acta de aceptación aprobada por responsables. Cualquier corrección funcional exige nueva revisión y regresión. Conservar main auditado y trabajar en rama separada. No cambiar 0.11.0-beta.2 a 1.0 ni afirmar cumplimiento por porcentaje de pruebas. No utilizar datos reales hasta cerrar riesgos y autorizar explícitamente el alcance.

**Aprobación técnica definitiva:** pendiente. **Aprobación funcional en entorno real:** pendiente. **Aprobación legal/comercial:** pendiente.
