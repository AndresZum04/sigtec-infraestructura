# Transacciones distribuidas, respaldo y recuperación

## Objetivo y alcance

Este componente garantiza la atomicidad de las operaciones que afectan a más de
un campus y la recuperación integral de un nodo ante fallos. Se construye sobre
la infraestructura de seis nodos de Andrés y respeta el contrato v1 de Kay: las
vistas, la autenticación y el complemento QGIS no cambian.

El principio de diseño es el mismo del resto del sistema: cada campus es el
único que escribe sus datos. Una operación global se divide en una rama por
campus y cada rama escribe solo en el esquema de su nodo. La coordinación decide
si todas las ramas se confirman o si todas se revierten.

## Casos que requieren una transacción distribuida

Se identificaron dos operaciones institucionales. El **traslado** de un objeto
entre campus elimina el objeto en el origen y lo crea en el destino con un id del
rango del nuevo campus; si solo ocurriera una de las dos partes, el objeto se
perdería o quedaría duplicado. El **lote institucional** registra cambios en
varios campus que deben aplicarse juntos, por ejemplo una rampa por campus dentro
de un programa de accesibilidad.

Escribir desde un nodo en las copias de otro campus no es una alternativa: rompe
la replicación lógica por conflictos de llave y viola la propiedad de los datos.

## Diseño del protocolo

Se implementó la confirmación en dos fases con los comandos nativos de PostgreSQL
`PREPARE TRANSACTION`, `COMMIT PREPARED` y `ROLLBACK PREPARED` [1][2], habilitados
en los nodos con `max_prepared_transactions = 20`. El nodo central, definido por
el enunciado como nodo de autenticación y coordinación, guarda la bitácora del
coordinador en el esquema `sigtec_2pc`, que no se replica.

En la primera fase el coordinador registra la transacción como `iniciada` y, en
cada campus participante, ejecuta la rama a través de las vistas `sigtec_qgis` y
sus disparadores `INSTEAD OF`. Así, una transacción distribuida cumple las mismas
reglas que una edición desde QGIS: identificadores de la secuencia del campus,
geometría válida en EPSG:5367, áreas calculadas en la base y rechazo de objetos
ajenos. Cada rama registra su identificador global en una tabla local y se
prepara; preparar equivale a votar a favor, y PostgreSQL garantiza que la rama
sobrevive a reinicios del servidor.

Con todos los votos a favor, el coordinador registra la decisión `confirmada` en
el central mediante una actualización condicional. Ese registro es el punto de no
retorno. En la segunda fase confirma cada rama. Un error, una restricción
incumplida o un nodo inaccesible durante la primera fase es un voto en contra y
provoca la reversión de todas las ramas preparadas.

Se adoptó la variante de **abort presunto** [5][6]: si no existe una decisión de
confirmación registrada, la transacción se considera abortada. La tabla local de
cada participante permite saber, después de un fallo, si una rama se confirmó,
sigue preparada o se perdió, sin suposiciones.

El coordinador se ejecuta con el rol `sigtec_coordinador`, que puede leer los
cinco esquemas pero escribe solamente en el esquema propio de cada nodo y en la
bitácora del central. Su contraseña se genera para cada instalación y no se
publica.

## Recuperación de transacciones

La recuperación consulta `pg_prepared_xacts` en los cinco campus [3] y aplica la
decisión registrada en la bitácora. Las transacciones sin decisión con más de un
período de gracia se abortan; la gracia impide interferir con un coordinador que
aún esté trabajando. Una rama preparada mantiene bloqueados sus objetos, por lo
que la recuperación es parte de la operación normal del sistema.

Se demostraron y probaron los fallos del coordinador antes de decidir, después de
decidir y durante la segunda fase; el error de un participante; un campus caído
en la primera fase; el reinicio de un participante con una rama preparada; una
rama huérfana sin bitácora y una rama confirmada sin evidencia, que queda para
revisión manual.

La replicación lógica del sistema transmite los cambios de una rama solo cuando
se confirma, porque las suscripciones no habilitan la opción `two_phase` [4]. Las
copias de consulta nunca muestran una operación global incompleta.

## Respaldo y recuperación integral

Los mecanismos de Andrés cubren el respaldo lógico con `pg_dump`, el físico con
`pg_basebackup`, el archivo continuo de WAL, la recuperación a un instante y la
reconstrucción de un campus desde la copia del central. La recuperación integral
añade lo que la replicación lógica no transporta: vistas, disparadores, roles,
permisos, suscripción de estilos, procedencia de datos, objetos de 2PC y la
posición de la secuencia de identificadores, que se toma del último respaldo
para no reutilizar ids.

Se realizaron dos pruebas destructivas. En la primera se destruyeron el contenedor
y el volumen de datos de San Carlos; el nodo se reconstruyó, recuperó sus objetos,
cuentas, vistas y estilos, y los seis nodos superaron la validación del contrato.
En la segunda se restauró Limón a un instante en que tenía preparada una rama de
un traslado distribuido. El borrado accidental posterior se deshizo, el cambio
posterior se descartó y la rama restaurada se confirmó según la bitácora, de modo
que el objeto trasladado existe una sola vez.

Esta prueba reveló una interacción no documentada en los scripts originales:
crear un slot de replicación lógica espera a que terminen todas las transacciones
del nodo, incluidas las preparadas. La recuperación integral resuelve las ramas
2PC antes de resincronizar la replicación.

## Límites

El protocolo 2PC es bloqueante: si el central se pierde con decisiones pendientes,
las ramas esperan hasta recuperarlo, por lo que el respaldo del central tiene
prioridad. Cada rama usa el aislamiento local `READ COMMITTED`; no existe una
instantánea global entre campus mientras la replicación converge. No se
implementó un coordinador de respaldo, 3PC ni consenso. La reconstrucción del
nodo central se realiza con su respaldo físico y no con el script de campus.

## Validación

Diez pruebas automatizadas reales se ejecutan contra los seis nodos y ocho
pruebas sin base de datos se ejecutan en GitHub Actions. Los resultados están en
`docs/pruebas_2pc.txt`, `docs/VERIFICACION.md` y las evidencias JSON de
recuperación.

## Referencias

1. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: PREPARE TRANSACTION*. https://www.postgresql.org/docs/16/sql-prepare-transaction.html
2. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: COMMIT PREPARED*. https://www.postgresql.org/docs/16/sql-commit-prepared.html
3. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: pg_prepared_xacts*. https://www.postgresql.org/docs/16/view-pg-prepared-xacts.html
4. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: CREATE SUBSCRIPTION*. https://www.postgresql.org/docs/16/sql-createsubscription.html
5. Mohan, C., Lindsay, B. y Obermarck, R. (1986). Transaction management in the R* distributed database management system. *ACM Transactions on Database Systems*, 11(4), 378–396.
6. Özsu, M. T. y Valduriez, P. (2020). *Principles of Distributed Database Systems* (4.ª ed.). Springer.
7. PostgreSQL Global Development Group. *PostgreSQL 16 Documentation: Continuous Archiving and Point-in-Time Recovery*. https://www.postgresql.org/docs/16/continuous-archiving.html

La implementación de este componente se elaboró con asistencia de Claude
(Anthropic). Las fuentes externas se identifican en las referencias.
