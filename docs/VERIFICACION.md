# Verificación de SIG-TEC integrado · contrato v1.0.0

## Revisión integrada en Mac — 30 de noviembre de 2026

Sobre `main`, con los componentes de Andrés, Kay y Brady integrados:

- **39 pruebas aprobadas**: 6 de fuentes, 8 de fuentes 2PC, 4 de distribución,
  11 reales de QGIS y 10 reales de 2PC.
- Contrato 1.0.0 válido en los seis nodos; ocho vistas por nodo, ids y geometrías válidos.
- Los seis nodos conservan los mismos 358 objetos OSM, 40 tablas y ocho estilos.
- Se instaló el componente 2PC en la instalación local anterior y se comprobó
  que los ensayos eliminan sus objetos temporales.
- El ZIP integrado incluye los componentes, el informe Word/PDF y la documentación;
  las credenciales locales quedan excluidas.

Salida de las pruebas reales, contrato y estado final:
[`revision_integrada_20261130.txt`](revision_integrada_20261130.txt).
Las pruebas de fuentes y paquete se vuelven a ejecutar al preparar los artefactos.

La reconstrucción y el PITR se acreditan con las evidencias de Brady del
29 de noviembre descritas abajo; no se repitieron esas pruebas destructivas en
Mac. Los registros fechados del 15 de noviembre describen la entrega inicial.
El video integral y su enlace en el informe siguen pendientes.

## 2PC y recuperación integral (Brady) — 29 de noviembre de 2026

Entorno: Windows 11, Docker Desktop 29.8, PostgreSQL 16 + PostGIS 3.4, Git Bash,
Python 3.11 con psycopg2. Sin QGIS en este equipo: se preparó con
`bash sigtec.sh preparar --sin-qgis` (estilos desde los QML del paquete, sin OSM).

- **10 pruebas reales de 2PC aprobadas** contra los seis nodos:
  [`pruebas_2pc.txt`](pruebas_2pc.txt). Incluyen procesos coordinadores que
  terminan en mitad del protocolo, el reinicio de un contenedor con una rama
  preparada y un campus detenido durante la fase 1.
- **8 pruebas sin bases** del coordinador (`pruebas/test_2pc_fuentes.py`), añadidas a CI.
- **Pérdida total de San Carlos** (contenedor y volumen destruidos) y recuperación
  integral: [`recuperacion_sancarlos_verificada.json`](recuperacion_sancarlos_verificada.json).
- **PITR de Limón con un traslado 2PC preparado en el instante**:
  [`pitr_limon_verificado.json`](pitr_limon_verificado.json).
- Contrato v1 válido en 6/6 nodos después de cada recuperación; las 6 pruebas de
  fuentes y las 4 del paquete integrado siguen aprobadas.

| Prueba 2PC | Qué acredita |
|---|---|
| Instalación y privilegios | Rol en seis nodos; el coordinador solo escribe el esquema propio de cada campus |
| Traslado completo | DELETE en origen + INSERT en destino, id del nuevo rango, mismos atributos y geometría, replicado |
| Lote con un voto NO | Una geometría inválida en un campus revierte la rama ya preparada de otro |
| Validación previa | Ids de otro campus, columnas automáticas y temas desconocidos se rechazan antes de iniciar |
| Caída antes de decidir | Ramas preparadas bloquean el objeto; la gracia protege al coordinador activo; abort presunto |
| Caída tras decidir + reinicio | La rama preparada sobrevive al reinicio del servidor; la recuperación confirma |
| Caída durante la fase 2 | Una rama confirmada y otra preparada; la recuperación completa el COMMIT |
| Campus caído en fase 1 | Voto NO, ninguna rama queda preparada, el origen conserva el objeto |
| gid sin bitácora | Rama huérfana revertida |
| COMMIT sin evidencia | La transacción pasa a `revision` y la rama a `perdido` |

Hallazgos corregidos durante la verificación: carrera de `infra.sh` con el
servidor temporal de `initdb` y conversión de rutas de Git Bash; `with conexion`
de psycopg2 2.9 abre un bloque transaccional incompatible con `COMMIT PREPARED`;
el slot lógico de `resincronizar.sh` espera a las ramas preparadas restauradas por
un PITR; hashes de procedencia alterados por CRLF al clonar en Windows.

No verificado en este equipo: pruebas de QGIS (requieren PyQGIS) e importación OSM.

## Cierre individual v1.0.0 — 15 de noviembre de 2026

El contrato v1 se validó contra las seis bases. La entrega añade seis pruebas
de fuentes, además de las 11 funcionales y las cuatro de distribución.
Las geometrías vacías se rechazan y se comprueban los rangos de ids.
La configuración evita vistas duplicadas y el cambio de filtro revierte
el conjunto si alguna capa no puede aplicarlo. Los campus sin objetos propios
muestran los datos institucionales disponibles.

El flujo de GitHub Actions comprueba fuentes y construye paquetes; las pruebas
funcionales reales se acreditan con las ejecuciones locales adjuntas.

## Integración conjunta con Andrés — 15 de noviembre de 2026

Se añadió un procedimiento único `bash sigtec.sh preparar` y un paquete que
incluye los archivos originales de Andrés y el complemento. La preparación se
ejecutó sobre el entorno existente y conservó sus datos y estilos.

- Seis nodos con 40 tablas, ocho vistas y ocho estilos cada uno.
- Los seis nodos coinciden en los 358 objetos de referencia.
- Las 11 pruebas funcionales pasan desde `bash sigtec.sh verificar`:
  [`pruebas_sistema_integrado.txt`](pruebas_sistema_integrado.txt).
- Cuatro pruebas del ZIP pasan, incluida la resolución de rutas Compose al
  extraerlo en otra carpeta: [`pruebas_paquete_integrado.txt`](pruebas_paquete_integrado.txt).
- Se generaron respaldos integrados del central y San Carlos, usando el script
  original de Andrés y agregando roles. Sus dumps contienen los objetos del
  complemento y sus respaldos físicos pasan `pg_verifybackup`.
- Evidencia de configuración: [`integracion_andres_estado.json`](integracion_andres_estado.json).
- Procedencia del código: [`infraestructura_origen.json`](infraestructura_origen.json).

No se ejecutó una restauración destructiva ni una prueba nueva de PITR o caída
de nodo. Ver [procedimiento conjunto](INTEGRACION_ANDRES.md).

Entorno: Mac Apple Silicon, Docker Desktop, QGIS LTR 3.44.15, PostgreSQL 16 y
PostGIS 3.4. Pruebas realizadas durante esta sesión de trabajo en noviembre de 2026.

## Resultado automatizado

**11 pruebas de integración aprobadas**. Salida real en
[`pruebas_integracion.txt`](pruebas_integracion.txt).

| Prueba | Qué acredita |
|---|---|
| Autenticación y campus | Los cinco usuarios reciben su campus real y las ocho capas; contraseña inválida y campos vacíos se rechazan |
| Configuración y vistas | Se informa cuando faltan vistas, el nodo configurado es incorrecto o el servidor no responde; se validan identificadores |
| Capas y proyecto | Ocho vistas válidas en EPSG:5367, estilos desde la base, campos protegidos y proyecto sin contraseña |
| CRUD de ocho capas | Inserción, modificación y eliminación con PyQGIS, ids del campus y propagación a los otros campus a través del central |
| Escritura ajena | Se rechazan UPDATE/DELETE ajenos, INSERT en otro campus, cambio de id/campus y escritura directa en una copia de otro campus |
| Geometría | Se rechaza un polígono autointersectado |
| Ediciones y capas propias | Recarga/cierre no descartan ediciones pendientes y se conservan capas ajenas, incluso dentro de un grupo de SIG-TEC |
| Interfaz y tareas | Inicio asíncrono, recuperación de un error de contraseña, filtro, actualización sin duplicados y cierre de sesión |
| Estilos | El contenido predeterminado es idéntico en los cinco campus; la cuenta de campus no puede borrarlo |
| Catálogo central | La cuenta de usuario no puede consultar el catálogo completo de asignaciones |
| Usuario inactivo | Una cuenta real de PostgreSQL sin asignación activa no ingresa |

Los mensajes de Qt sobre `propagateSizeHints` o `raise` corresponden al entorno
sin pantalla de las pruebas. Se comprobó adicionalmente la interfaz nativa.

## Comprobaciones adicionales

- Los seis nodos presentan los mismos conteos por capa: ver
  [`conteos_verificados.json`](conteos_verificados.json).
- Hay 358 objetos de referencia de San Carlos, con ids y procedencia OSM.
- Los ocho estilos están almacenados en el central y copiados por replicación.
- Repetir la instalación SQL conserva roles y datos existentes.
- Repetir la importación agregó cero objetos; reconoció los 358 ya importados.
- El repositorio original de Andrés permanece sin modificaciones de archivos.
- El complemento se instaló y activó en el perfil real de QGIS; se observó el
  ingreso de `kay` y su sesión de San Carlos con ocho vistas.
- La ventana se revisó con el tema oscuro de Mac y se ajustó su contraste.
- El paquete se inspecciona, incluidos ZIP y QGZ anidados, para excluir las
  contraseñas locales generadas.

## Reproducir

Con la infraestructura, el contrato y los estilos instalados:

```sh
QT_QPA_PLATFORM=offscreen /Applications/QGIS-LTR.app/Contents/MacOS/python pruebas/test_integracion.py
```

El script utiliza cuentas locales y elimina sus objetos temporales. Consume
identificadores de secuencia. No trunca tablas ni reemplaza objetos geográficos
reales del campus. Para preparar este entorno desde cero, seguir el README.

## Límites

- La validación de escritorio se realizó en Mac; Windows/Linux requieren su
  propia comprobación de instalación y rutas de QGIS.
- Los datos son comunitarios, con atributos desconocidos y capas vacías de
  iluminación y accesibilidad. Requieren validación y captura del campus.
- Las pruebas de esta sección (Kay) no acreditan 2PC ni recuperación; esas se
  acreditan arriba. No se probaron particiones de red, alta concurrencia ni un
  despliegue institucional.
- La integración de Brady conserva el contrato v1 e incluye recuperación de
  roles, vistas, permisos, procedencia y estilos; ver la evidencia fechada.
- El guion del video está preparado; el video integral del equipo no se grabó.
