# Guion de demostración de la parte QGIS

Este bloque puede ocupar unos 4 minutos del video integral de máximo 10 minutos.
Coordinar con el equipo el tiempo de arquitectura, 2PC y recuperación.

1. **Ingreso (30 s).** Abrir QGIS con un proyecto nuevo. Mostrar SIG-TEC, ingresar
   una contraseña inválida y luego las credenciales locales de `kay`. Explicar
   que PostgreSQL central autentica y devuelve el campus 3.
2. **Carga automática (30 s).** Mostrar las ocho vistas en el nodo de San Carlos,
   EPSG:5367, etiquetas y simbología común. Indicar la procedencia OSM y sus límites.
3. **Edición (60 s).** Crear un edificio claramente marcado como demostración,
   completar nombre y pisos, guardar la edición y mostrar que el id y campus se
   asignan solos. Modificarlo y mostrar su llegada al central y otro nodo.
4. **Autonomía (45 s).** Usar un objeto de otro campus que el equipo haya preparado
   en su propio nodo. Consultarlo desde San Carlos e intentar editarlo; mostrar
   el rechazo de la base. El filtro "solo mi campus" es de visualización.
5. **Estilos (30 s).** Mostrar `public.layer_styles` en el central y un campus,
   y explicar que los estilos predeterminados se distribuyen por replicación lógica.
6. **Cierre (15 s).** Eliminar el objeto de demostración, guardar y cerrar sesión.
   Mostrar que no se pierden capas independientes ni ediciones pendientes.

Para preparar objetos de demostración de otro campus se debe ingresar con su
cuenta y conectarse a su nodo; nunca escribir en sus copias desde San Carlos.
Las cuentas y contraseñas locales están en `.local/acceso_qgis.txt` y no deben
aparecer en el video ni en el ZIP de entrega.

# Guion de demostración de 2PC y recuperación (Brady)

Bloque de unos 3 minutos. Preparar antes: `bash sigtec.sh preparar`, un respaldo
de San Carlos (`bash sigtec.sh respaldar sancarlos`) y un objeto propio de San José
para trasladar (anotar su id). Tener abiertas dos terminales y la tabla de
`sigtec_2pc.resumen` del central en QGIS o psql.

1. **Por qué 2PC (20 s).** Cada campus solo escribe su esquema; un traslado entre
   campus toca dos nodos y debe ser todo o nada.
2. **Transacción correcta (40 s).**
   `bash sigtec.sh 2pc lote integracion/ejemplos/lote_accesibilidad.json`.
   Mostrar las dos fases en la salida, los cinco ids de campus distintos y las
   rampas en la capa Accesibilidad de QGIS (llegan por replicación).
3. **Caída del coordinador (60 s).**
   `bash sigtec.sh 2pc trasladar --tema parqueos --id <id> --destino cartago --fallo antes_decision`.
   Mostrar `bash sigtec.sh 2pc estado`: dos ramas preparadas y la transacción
   `iniciada`. Intentar editar ese objeto en QGIS como el usuario de San José:
   queda bloqueado. Ejecutar `bash sigtec.sh 2pc recuperar --forzar`: abort
   presunto, el objeto sigue en San José.
   Repetir con `--fallo despues_decision` y recuperar: el objeto pasa a Cartago
   con un id 1xxxxxx y desaparece de San José en todos los nodos.
4. **Atomicidad ante un error (20 s).** Mostrar en `docs/pruebas_2pc.txt` la
   prueba del lote con una geometría inválida: ningún campus cambia.
5. **Recuperación de un nodo (40 s).**
   `bash sigtec.sh recuperar reconstruir sancarlos --simular-perdida --confirmar`
   (dura un par de minutos; acelerar el video). Mostrar el final: «Recuperación
   integral correcta», contrato 6/6 e ingreso de `kay` en QGIS con sus ocho capas.
6. **PITR (20 s).** Explicar con `docs/pitr_limon_verificado.json`: el borrado
   accidental se deshizo y la rama 2PC restaurada se resolvió según la bitácora.

No mostrar `.local/` ni contraseñas. Antes de grabar, cerrar ramas pendientes con
`bash sigtec.sh 2pc recuperar --forzar`.
