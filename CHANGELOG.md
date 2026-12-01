# Historial de versiones

## Cierre de documentación integrada — 2026-11-30

- README y guías actualizados para `main`, proyecto único y 2PC ya integrado.
- Rutas de respaldos y paquete corregidas; informe grupal Word/PDF enlazado.
- Guía integral del video con tiempos, pasos QGIS, 2PC y recuperación.
- Revisión integrada en Mac: 39 pruebas aprobadas y contrato válido en seis nodos.
- Video y enlace en el informe pendientes; los registros siguientes conservan su fecha histórica.

## 2PC y recuperación integral (Brady) — 2026-11-29

Compatible con el contrato v1.0.0: no cambia vistas, columnas, autenticación ni
el complemento.

- Coordinador 2PC en el central con bitácora durable `sigtec_2pc` y abort presunto.
- Traslado atómico de objetos entre campus y lotes institucionales multi-campus,
  escritos por cada campus en su esquema a través de las vistas y disparadores v1.
- Registro local por participante, rol `sigtec_coordinador` de privilegio mínimo
  y recuperación de transacciones en duda; simulación de fallos con `--fallo`.
- Recuperación integral de un campus (reconstrucción y PITR) sobre los scripts de
  Andrés: roles, vistas, permisos, estilos, procedencia, 2PC y secuencia.
- Se resuelven las ramas 2PC antes de resincronizar tras un PITR (un slot lógico
  espera a las transacciones preparadas).
- `preparar --sin-qgis`, estilos desde QML sin PyQGIS y espera del servidor
  definitivo en `infra.sh` (carrera con `initdb` y rutas de Git Bash en Windows).
- 10 pruebas reales de 2PC, 8 pruebas sin bases en CI y escenario PITR + 2PC.

## 1.0.0 — 2026-11-15

Primera entrega individual de Kay, integrada con la infraestructura de Andrés.

- Complemento PyQGIS con autenticación central real y selección automática del campus.
- Ocho vistas globales editables mediante permisos y disparadores por campus.
- Estilos institucionales replicados, formularios y etiquetas comunes.
- Importación reproducible de 358 objetos OSM de San Carlos con procedencia.
- Arranque conjunto, comprobación de contrato y respaldos con roles.
- Contrato de integración v1, manual operativo y guía de continuidad para Brady.
- Pruebas funcionales y de distribución ejecutadas sobre el entorno local.

El video no forma parte de esta versión. La implementación de 2PC y la
demostración integral del equipo se incorporan en una etapa posterior.
