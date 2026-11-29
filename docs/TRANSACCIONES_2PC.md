# Transacciones distribuidas (2PC) · SIG-TEC

**Componente de Brady** sobre la infraestructura de Andrés y el contrato v1 de Kay.
Fuentes: [`scripts/coordinador_2pc.py`](../scripts/coordinador_2pc.py),
[`integracion/03_2pc_central.sql`](../integracion/03_2pc_central.sql),
[`integracion/04_2pc_participante.sql`](../integracion/04_2pc_participante.sql).
Pruebas: [`pruebas/test_2pc.py`](../pruebas/test_2pc.py) (reales, 10 casos) y
[`pruebas/test_2pc_fuentes.py`](../pruebas/test_2pc_fuentes.py) (sin bases, CI).

## 1. Problema

Cada campus es dueño de su esquema y es el único que lo escribe; los demás
nodos reciben copias de consulta por replicación lógica. Una edición normal en
QGIS toca un solo campus y se resuelve con una transacción local de PostgreSQL.

Hay operaciones institucionales que necesitan **cambiar datos de varios campus
a la vez, todo o nada**, sin violar la propiedad de los datos:

| Operación | Ejemplo | Por qué necesita atomicidad global |
|---|---|---|
| **Traslado** de un objeto entre campus | Un parqueo de San José pasa a administración de Cartago | Borrar en el origen e insertar en el destino. Si solo ocurre una parte, el objeto se pierde o queda duplicado |
| **Lote institucional** | Programa de accesibilidad: una rampa por campus | Se registra en los cinco campus o en ninguno |

No se puede resolver escribiendo desde un nodo en las copias de otro: eso rompe
la replicación de Andrés (conflicto de llave) y la regla de propiedad. Por eso
cada campus escribe **su propia rama** y un coordinador garantiza que todas se
confirmen o todas se reviertan, con el protocolo de confirmación en dos fases
(*two-phase commit*, 2PC) que PostgreSQL ofrece mediante `PREPARE TRANSACTION`.

## 2. Arquitectura

| Papel | Nodo | Responsabilidad |
|---|---|---|
| Coordinador | Central `:5440` (autenticación y coordinación) | Bitácora durable `sigtec_2pc` con la decisión global. No escribe datos geográficos |
| Participantes | Los cinco campus `:5441–5445` | Cada uno ejecuta su rama solo en su esquema, a través de `sigtec_qgis.<capa>` y los disparadores `INSTEAD OF` de Kay |
| Proceso coordinador | `scripts/coordinador_2pc.py` | Ejecuta el protocolo y la recuperación; puede caerse en cualquier punto |

Las ramas pasan por las mismas vistas y disparadores que usa QGIS. Por eso una
transacción distribuida respeta las mismas reglas que una edición local: id de
la secuencia del campus, `campus_id` del nodo, geometría válida en EPSG:5367,
áreas calculadas en PostgreSQL y rechazo de objetos ajenos. El complemento QGIS
no cambia: sigue siendo edición local y no actúa como coordinador.

El rol `sigtec_coordinador` tiene **privilegio mínimo**: en cada campus lee los
cinco esquemas y escribe únicamente en el propio (como un usuario de campus);
en el central solo puede insertar y actualizar la bitácora. Su contraseña se
genera por instalación en `.local/coordinador_2pc.json` (modo 600, no se publica).

```mermaid
sequenceDiagram
    participant C as Coordinador (central)
    participant O as Campus origen
    participant D as Campus destino
    C->>C: INSERT transacción 'iniciada' + participantes
    Note over C,D: Fase 1 · votación
    C->>O: BEGIN · SELECT … FOR UPDATE · DELETE en la vista · registro_local
    C->>O: PREPARE TRANSACTION 'gid'
    O-->>C: voto SÍ (rama durable en disco)
    C->>D: BEGIN · INSERT en la vista · registro_local
    C->>D: PREPARE TRANSACTION 'gid'
    D-->>C: voto SÍ
    C->>C: UPDATE estado='confirmada' (punto de no retorno)
    Note over C,D: Fase 2 · decisión
    C->>O: COMMIT PREPARED 'gid'
    C->>D: COMMIT PREPARED 'gid'
    C->>C: estado='completada'
    O-->>D: la replicación de Andrés difunde ambos cambios vía central
```

## 3. Protocolo

Se implementa la variante de **abort presunto**: si no hay una decisión COMMIT
registrada, la transacción se considera abortada.

1. **Registro.** Se genera `gid = sigtec2pc_<uuid>` y se inserta la transacción
   `iniciada` con sus participantes `pendiente` en el central.
2. **Fase 1.** En cada participante, en orden: `BEGIN`, trabajo de la rama,
   inserción del gid en `sigtec_2pc.registro_local` y `PREPARE TRANSACTION`.
   Un error, un rechazo del disparador o un nodo inaccesible es un **voto NO**.
   Las sesiones usan `lock_timeout=5s` y `statement_timeout=20s` para no esperar
   indefinidamente.
3. **Decisión.** Con todos los votos SÍ, una sola sentencia condicional
   `UPDATE … SET estado='confirmada' WHERE estado='iniciada'` registra la
   decisión. Ese commit en el central es el **punto de no retorno**. Si el
   `UPDATE` no afecta filas es porque una recuperación ya abortó la transacción.
   Si falla la conexión al central, el coordinador relee la bitácora y, si no
   puede saber el resultado, **no decide**: deja las ramas preparadas para la
   recuperación (estado incierto, código de salida 4).
4. **Fase 2.** `COMMIT PREPARED` en cada rama y `completada` al terminar. Si una
   rama no responde, queda `confirmada` con la rama pendiente y la recuperación
   la completa más tarde: la decisión ya es irrevocable.
5. **Aborto.** Con cualquier voto NO: `ROLLBACK PREPARED` en las ramas preparadas,
   `ROLLBACK` en la rama en curso y `abortada` en la bitácora.

### Estados

| Transacción | Significado |
|---|---|
| `iniciada` | Ramas en trabajo o preparadas; sin decisión |
| `confirmada` | Decisión COMMIT registrada; faltan ramas por confirmar |
| `completada` | Todas las ramas confirmadas |
| `abortada` | Decisión ROLLBACK (explícita o presunta) |
| `revision` | Decisión COMMIT, pero una rama no tiene evidencia: requiere revisión manual |

Las ramas pasan por `pendiente → preparado → confirmado | revertido`, o
`error` (voto NO) y `perdido` (sin transacción preparada ni registro local).
`sigtec_2pc.eventos` guarda la línea de tiempo y `sigtec_2pc.resumen` la vista
consolidada.

### Registro local del participante

La rama inserta su gid en `sigtec_2pc.registro_local` **dentro de la misma
transacción preparada**. Después de un fallo, la recuperación puede distinguir
sin suposiciones:

| En el participante | Conclusión |
|---|---|
| El gid está en `pg_prepared_xacts` | La rama está preparada: aplicar la decisión |
| El gid está en `registro_local` | La rama se confirmó |
| Ninguno de los dos | La rama se revirtió, o se perdió si la decisión era COMMIT |

Ni `sigtec_2pc` ni `registro_local` forman parte de las publicaciones: no se
replican y no interfieren con los esquemas de Andrés.

## 4. Fallos y recuperación

`bash sigtec.sh 2pc recuperar` (o `Coordinador.recuperar()`):

1. **Abort presunto.** Las transacciones `iniciada` con más de `--gracia`
   segundos (30 por defecto) pasan a `abortada` con un `UPDATE` condicional. La
   gracia evita abortar la transacción de un coordinador que siga activo.
2. **Resolución.** Para cada gid `sigtec2pc_*` de `pg_prepared_xacts` en los
   cinco campus: `COMMIT PREPARED` si la bitácora dice `confirmada`/`completada`,
   `ROLLBACK PREPARED` si dice `abortada` o si el gid no tiene bitácora.
3. **Cierre.** Cada transacción decidida se cierra (`completada`/`abortada`)
   cuando ninguna rama sigue preparada; una rama sin evidencia pasa a `revision`.

| Fallo (demostrable con `--fallo`) | Qué queda | Resolución verificada |
|---|---|---|
| `participante:<nodo>` · error de un participante antes de votar | Ramas previas preparadas | Aborto inmediato: `ROLLBACK PREPARED` |
| Restricción o geometría inválida en una rama | Igual | Aborto inmediato; ningún campus cambia |
| Campus caído en fase 1 | Conexión rechazada | Voto NO y aborto |
| `antes_decision` · cae el coordinador tras preparar todo | Ramas preparadas que **bloquean** los objetos | Abort presunto y `ROLLBACK PREPARED` |
| `despues_decision` · cae tras registrar COMMIT | Ramas preparadas | `COMMIT PREPARED` en todas |
| `durante_confirmacion` · cae tras la primera confirmación | Una rama confirmada, otra preparada | `COMMIT PREPARED` de la restante |
| Reinicio de un participante con la rama preparada | La rama sobrevive al reinicio | `COMMIT PREPARED` según la bitácora |
| gid preparado sin registro en la bitácora | Rama huérfana | `ROLLBACK PREPARED` (abort presunto) |
| Decisión COMMIT y rama perdida (nodo reconstruido) | Sin evidencia | `revision` para revisión manual |
| PITR de un campus a un instante con una rama abierta | El PITR restaura la rama como preparada | Se resuelve **antes** de resincronizar (ver §5) |

## 5. Interacción con replicación, respaldos y PITR

- **Replicación lógica.** Las suscripciones de Andrés usan `two_phase = false`
  (valor predeterminado), así que el central recibe los cambios de una rama
  solamente en su `COMMIT PREPARED`. Las copias de consulta nunca muestran una
  transacción a medias ni una que después se revierte.
- **Bloqueos.** Una rama preparada mantiene sus bloqueos de fila: mientras esté
  en duda, QGIS no puede editar ese objeto (falla por `lock_timeout`, `55P03`).
  Por eso la recuperación forma parte de la operación y no es opcional.
- **Slots de replicación.** Crear un slot lógico (`CREATE SUBSCRIPTION` en el
  central hacia un campus) espera a que terminen todas las transacciones en
  curso del campus, **incluidas las preparadas**. Se comprobó en el PITR:
  `resincronizar.sh` quedaba bloqueado. La recuperación integral resuelve las
  ramas 2PC antes de resincronizar.
- **VACUUM.** Una rama preparada retiene el horizonte de limpieza del nodo; no
  debe quedar abierta por tiempo prolongado.
- **Respaldos.** `pg_dump` del central contiene la bitácora; el de cada campus
  contiene `registro_local`. `pg_basebackup` y PITR conservan las ramas
  preparadas (archivos de estado de dos fases en el directorio de datos).
- **PITR.** Si un campus vuelve a un instante con una rama preparada, la
  bitácora indica la decisión final y la recuperación la aplica: la operación
  global sigue siendo atómica aunque un participante haya retrocedido.

## 6. Operación

```sh
bash sigtec.sh preparar                     # incluye la instalación 2PC
bash sigtec.sh 2pc instalar                 # o solo 2PC (idempotente)
bash sigtec.sh 2pc estado                   # ramas preparadas y bitácora
bash sigtec.sh 2pc trasladar --tema parqueos --id 2000004 --destino cartago
bash sigtec.sh 2pc lote integracion/ejemplos/lote_accesibilidad.json
bash sigtec.sh 2pc recuperar                # --gracia 30 | --forzar
# Demostración de fallos:
bash sigtec.sh 2pc trasladar --tema parqueos --id 2000004 --destino cartago --fallo antes_decision
```

Formato del lote: `{"descripcion": "...", "operaciones": [{"campus", "tema",
"accion": "insertar|actualizar|eliminar", "id"?, "atributos"?, "geom_wkt"?}]}`.
El coordinador rechaza antes de empezar un id de otro campus, atributos
automáticos (`id`, `campus_id`, fechas, `geom`) o temas desconocidos.

Códigos de salida: `0` completada, `1` abortada, `2` solicitud inválida,
`3` confirmada con ramas pendientes, `4` estado incierto, `97` fallo simulado.

En consultas: `SELECT * FROM sigtec_2pc.resumen ORDER BY creada_en DESC;` en el
central y `SELECT * FROM pg_prepared_xacts;` en un campus.

## 7. Garantías y límites

- Atomicidad entre campus para traslados y lotes, también ante la caída del
  coordinador o de un participante, reinicios y PITR de un participante.
- La propiedad por campus se conserva: ningún nodo escribe en copias ajenas.
- Aislamiento: cada rama usa `READ COMMITTED` local; no hay un *snapshot* global
  entre campus. Una consulta puede ver un campus antes y otro después del commit
  mientras la replicación converge.
- 2PC es bloqueante: si el central se pierde con decisiones pendientes, las
  ramas esperan hasta recuperarlo. El central debe respaldarse (`bash sigtec.sh
  respaldar central`) y su recuperación tiene prioridad.
- La pérdida del disco de un participante con una rama confirmada pero no
  replicada no es recuperable por 2PC: se marca `revision` y se resuelve con
  el respaldo del nodo.
- Un solo coordinador activo por transacción; no hay coordinador de respaldo
  (no se implementa 3PC ni consenso).

## 8. Referencias

1. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: PREPARE TRANSACTION*. https://www.postgresql.org/docs/16/sql-prepare-transaction.html
2. PostgreSQL Global Development Group. *COMMIT PREPARED* y *ROLLBACK PREPARED*. https://www.postgresql.org/docs/16/sql-commit-prepared.html · https://www.postgresql.org/docs/16/sql-rollback-prepared.html
3. PostgreSQL Global Development Group. *pg_prepared_xacts*. https://www.postgresql.org/docs/16/view-pg-prepared-xacts.html
4. PostgreSQL Global Development Group. *Logical Replication: Subscription (two_phase)*. https://www.postgresql.org/docs/16/sql-createsubscription.html
5. Özsu, M. T. y Valduriez, P. (2020). *Principles of Distributed Database Systems* (4.ª ed.), cap. 5. Springer.
6. Bernstein, P. A., Hadzilacos, V. y Goodman, N. (1987). *Concurrency Control and Recovery in Database Systems*, cap. 7. Addison-Wesley.
7. Mohan, C., Lindsay, B. y Obermarck, R. (1986). Transaction management in the R* distributed database management system. *ACM TODS*, 11(4), 378–396 (protocolo de abort presunto).
