# Recuperación integral de un nodo · SIG-TEC

**Componente de Brady, coordinado con la infraestructura de Andrés.**
Fuente: [`scripts/recuperacion_integral.py`](../scripts/recuperacion_integral.py).

Los scripts de Andrés recuperan los **datos geográficos** de un campus
(`recuperar_nodo.sh`, `restaurar_pitr.sh`, `resincronizar.sh`). La replicación
lógica no transporta DDL, roles, permisos ni objetos fuera de los esquemas
publicados. La recuperación integral completa todo lo demás y verifica el
resultado, sin modificar los scripts originales.

## 1. Qué se recupera y de dónde

| Elemento | Origen en la recuperación |
|---|---|
| Datos propios del campus | Copia del central (`recuperar_nodo.sh`) o WAL archivado (PITR) |
| Copias de los otros cuatro campus | Suscripción `sub_global_<esquema>` desde el central |
| Secuencia global del campus | `max(id)` de Andrés y valor del último `pg_dump` (se toma el mayor; no se reutilizan ids) |
| Vistas `sigtec_qgis` y disparadores `INSTEAD OF` | `integrar_qgis.py` (Kay), idempotente |
| Roles de QGIS y sus permisos por esquema | `integrar_qgis.py` con las cuentas de `.local/` |
| Rol, permisos y `registro_local` 2PC | `coordinador_2pc.py instalar` y último `pg_dump` del nodo |
| Procedencia OSM (`sigtec_importacion`) | Último `pg_dump` del nodo |
| Estilos institucionales | Suscripción `sub_sigtec_qgis_estilos`; se elimina el slot huérfano del nodo anterior |
| Transacciones distribuidas abiertas | Bitácora del coordinador: `COMMIT`/`ROLLBACK PREPARED` |

Los respaldos de `bash sigtec.sh respaldar <nodo>` quedan en `respaldos/<nodo>/`,
fuera del volumen de datos, y sobreviven a la pérdida del nodo.

## 2. Procedimientos

```sh
# Respaldo previo (lógico, físico y roles). Repetir periódicamente.
bash sigtec.sh respaldar sancarlos

# A. Pérdida total de un campus (disco/contenedor). --simular-perdida destruye
#    contenedor y volumen para la prueba; sin esa opción recupera un nodo vacío.
bash sigtec.sh recuperar reconstruir sancarlos --simular-perdida --confirmar

# B. Recuperación a un instante (p. ej. después de un borrado accidental).
bash sigtec.sh recuperar pitr limon base_20261129_025516 "2026-11-29 08:55:41+00" --confirmar

# C. Solo reaplicar integración y verificar (tras una restauración manual).
bash sigtec.sh recuperar reaplicar sancarlos

# Verificación global sin cambios.
bash sigtec.sh recuperar verificar
```

### A · Reconstrucción

1. Foto del central (conteo y suma de ids de las 40 tablas).
2. Con `--simular-perdida`: `docker compose stop/rm` y `docker volume rm sigtec_pg_<nodo>`.
3. `docker compose up` del nodo: `initdb` y capas de Andrés.
4. `recuperar_nodo.sh`: datos propios desde el central, publicación y suscripciones.
5. Reaplicación integral (sección 3).
6. El nodo debe coincidir con la foto previa en las 40 tablas.

### B · PITR

1. `restaurar_pitr.sh`: base física + WAL archivado hasta el instante.
2. **Resolver las ramas 2PC restauradas** antes de crear slots (ver nota).
3. `resincronizar.sh`: el central toma el estado restaurado del campus y lo
   difunde a los demás.
4. Reaplicación integral.

> **Orden obligatorio.** El PITR restaura como preparadas las ramas 2PC que
> estaban abiertas en el instante. `CREATE SUBSCRIPTION` en el central crea un
> slot en el campus y PostgreSQL espera a que terminen todas sus transacciones
> en curso, también las preparadas. Sin resolverlas antes, `resincronizar.sh`
> queda bloqueado indefinidamente. Se observó en la primera prueba y se corrigió.

## 3. Reaplicación integral

1. Esperar el servidor definitivo (TCP), no el temporal de `initdb`.
2. `integrar_qgis.py`: vistas, disparadores, roles y permisos.
3. `coordinador_2pc.py instalar`: bitácora, registro local, rol y permisos.
4. Restaurar desde el último `pg_dump` del nodo los esquemas locales no
   replicados, `registro_local` y la posición de la secuencia.
5. Asegurar la suscripción de estilos.
6. Resolver transacciones 2PC según la bitácora.
7. Verificar: convergencia nodo/central en las 40 tablas, seis nodos con 40
   tablas, ocho vistas y ocho estilos iguales, suscripciones sincronizadas,
   contrato v1 en los seis nodos y ninguna rama 2PC pendiente.

Cada ejecución guarda su evidencia en `docs/*_verificad[ao].json`.

## 4. Pruebas realizadas

Entorno: Windows 11, Docker Desktop 29.8, PostgreSQL 16 + PostGIS 3.4, Git Bash.
29 de noviembre de 2026.

| Prueba | Resultado | Evidencia |
|---|---|---|
| Pérdida total de San Carlos (contenedor y volumen destruidos) | Nodo reconstruido con los 8 objetos previos, roles, vistas, permisos, estilos y registro 2PC. Contrato v1 en 6/6 nodos | [`recuperacion_sancarlos_verificada.json`](recuperacion_sancarlos_verificada.json) |
| Reaplicación sobre un nodo sano (idempotencia) | Sin cambios de datos; secuencia conservada | [`reaplicacion_sancarlos_verificada.json`](reaplicacion_sancarlos_verificada.json) |
| PITR de Limón con un traslado 2PC preparado en el instante | Borrado accidental deshecho, cambio posterior descartado, rama restaurada confirmada según la bitácora, objeto trasladado una sola vez | [`pitr_limon_verificado.json`](pitr_limon_verificado.json) · [`pruebas/escenario_pitr_2pc.py`](../pruebas/escenario_pitr_2pc.py) |

## 5. Límites

- El central no se reconstruye con este script: es el coordinador de la
  replicación y de 2PC. Su recuperación se hace con su respaldo físico/PITR
  (`restaurar_pitr.sh central …`) y luego `bash sigtec.sh recuperar verificar`;
  mientras no esté disponible, las ramas 2PC en duda permanecen bloqueadas.
- Los cambios de un campus confirmados después de la última replicación al
  central y antes de perder su disco no están en ninguna copia; el PITR del
  propio nodo es la vía para esos casos.
- Las cuentas de QGIS se recrean con las contraseñas de `.local/`; si se perdió
  ese archivo, restaurar `roles_<fecha>.sql` del respaldo.
- Las operaciones son destructivas y requieren `--confirmar`; nunca se ejecutan
  desde el complemento.
