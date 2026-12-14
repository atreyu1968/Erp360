# SUP-01 — Inventario preliminar de redistribución, Portable beta.2

Fecha: 2026-12-14. Distribución congelada, no firmada, **sin autorización comercial**. Auditoría independiente de los bytes del ZIP Portable del candidato 500fd72b7041804b418530bbaffa40d418701ff2 (run 49400427212, artefacto 16813741463), no de una reconstrucción.

## Evidencia observada

- SHA-256 exterior: 30432cc163dfe0e3bdbf81c14f830fe946dee9abab715a6597cad5f79eed74d0. Coinciden tamaño y SHA-256 de los tres paquetes interiores. CRC Portable correcto.
- 29 distribuciones Python instaladas (10 directas, 19 restantes incluyendo pip), 28 ruedas declaradas. Todos los nombres/versiones de METADATA coinciden con el inventario instalado; todas las versiones de las ruedas declaradas coinciden con lo instalado. pip 25.0.1 es la única distribución instalada que no figura en las ruedas declaradas.
- 37 referencias a archivos de aviso/licencia presentes según inventario instalado. 2.540 entradas RECORD con hash y tamaño contrastados cuando consta tamaño, sin error; 1.487 entradas sin hash, no verificadas por RECORD. Los hashes RECORD no acreditan procedencia por sí mismos. Licencia CPython coincide con su SHA-256 declarado.
- 84 archivos .exe/.dll/.pyd en runtime, inventariados individualmente con tamaño y SHA-256. No equivale a 84 componentes distintos ni identifica todos los componentes nativos estáticos.
- Python 3.12.10 / SQLite 3.49.1 / OpenSSL 3.0.16, según inventario de distribución (Python y SQLite además ejecutados en CI privado).
- No se extrajeron los ejecutables Online/Offline; sus hashes se verificaron, no su inventario interno exhaustivo.

## Revisión prioritaria

| Componente | Evidencia | Pendiente |
|---|---|---|
| certifi 2026.11.20 | METADATA declara MPL-2.0 y contiene LICENSE | Revisión de obligaciones y disponibilidad de código fuente |
| reportlab 4.4.10 | Licencia declarada BSD; incluye fuentes y avisos diferenciados | Revisar cada fuente y condiciones de redistribución |
| DarkGarden | DarkGarden-copying.txt indica GPL v2 o posterior y excepción de incrustación documental; texto GPL y fuente .sfd presentes | Verificar alcance y cumplimiento; no extrapolar la GPL a todo ERP360 |
| Bitstream Vera | bitstream-vera-license.txt y cuatro TTF | Revisar condiciones de redistribución |
| CPython, Tcl/Tk, SQLite, OpenSSL, libffi, zlib, VC runtime | Binarios y avisos identificados | Versiones exactas adicionales, procedencia, licencias y derechos de distribución |
| cryptography, lxml, Pillow, pip | Extensiones nativas y/o componentes vendorizados | Inventario de dependencias internas y avisos por versión |
| ERP360, logo, iconos y recursos | Recursos propios o incorporados pendientes de revisión | Acreditar titularidad y autorizaciones |

La mera presencia de avisos no demuestra cumplimiento. No se asigna licencia SPDX por inferencia si la declaración es ambigua; revisar textos completos. El inventario no constituye SBOM exhaustivo, auditoría de vulnerabilidades ni dictamen legal. Las licencias de fuentes tipográficas deben revisarse separadamente. No eliminar archivos ni modificar las distribuciones congeladas durante esta inspección.

Próximos pasos: contrastar el contenido Offline y el entorno Online realmente instalado, preparar inventario de dependencias vendorizadas/nativas, consolidar avisos y fuentes correspondientes cuando proceda, verificar derechos de recursos y obtener aprobación competente. SUP-01 permanece pendiente; SUP-02 y LEG-01 también. No marcar RC ni comercial_ready.
