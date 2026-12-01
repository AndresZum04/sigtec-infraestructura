# Guía para grabar SIG-TEC · máximo 10 minutos

Objetivo: mostrar el proyecto integrado de Andrés, Kay y Brady en **9 minutos y
30 segundos**, dejando 30 segundos de margen. Grabar la pantalla con narración;
los tiempos de espera se pueden recortar o acelerar, indicando el corte.

## Antes de grabar

1. Abrir Docker Desktop y una terminal en la raíz del proyecto.
2. Ejecutar `bash sigtec.sh iniciar` y `bash sigtec.sh 2pc estado`.
   Deben aparecer seis nodos correctos y ninguna rama preparada pendiente.
3. Abrir QGIS LTR. SIG-TEC debe estar disponible en **Complementos → SIG-TEC**.
   En Mac se puede abrir con el complemento desde la terminal:

   ```sh
   open -a /Applications/QGIS-LTR.app --args --nologo --code "$PWD/scripts/activar_en_qgis.py"
   ```

4. Consultar la contraseña de `kay` en `.local/acceso_qgis.txt` **antes** de
   grabar. Cerrar ese archivo. No mostrar cuentas, contraseñas ni `.local/`.
5. Tener a mano este guion, el informe PDF, el diagrama del README y dos
   terminales: una para ejecutar comandos y otra para consultar datos.
6. Guardar las ediciones de QGIS. Preparar respaldos actuales:

   ```sh
   bash sigtec.sh respaldar central
   bash sigtec.sh respaldar sancarlos
   ```

7. Ensayar la grabación y comprobar que se oye el micrófono. En Mac,
   **Mayúsculas + Command + 5 → Grabar una parte de la pantalla → Opciones →
   Micrófono**. Elegir un área que incluya QGIS y la terminal. Grabar a 1080p
   si está disponible y aumentar el tamaño de la letra de la terminal.

Los objetos `DEMO VIDEO` y `DEMO 2PC` de este guion son **sintéticos**. La referencia
OSM inicial tiene 358 objetos; el total aumenta durante la demostración y vuelve
al inicial al limpiar. No ejecutar pruebas automatizadas durante la grabación:
las de 2PC detienen y reinician participantes.

## Escaleta y narración

| Tiempo | Mostrar / hacer | Narración sugerida |
|---|---|---|
| 0:00–0:40 | Diagrama del README y `bash sigtec.sh estado` | «SIG-TEC tiene un central y cinco campus. Cada campus escribe sus datos; la replicación pasa por el central y permite la consulta global». |
| 0:40–1:30 | QGIS, proyecto nuevo, SIG-TEC. Probar contraseña incorrecta y después ingresar como `kay` | «La autenticación es real contra el central. El perfil identifica San Carlos y conecta automáticamente a su nodo». |
| 1:30–2:00 | Ocho capas, EPSG:5367, mapa de San Carlos y etiquetas | «Se cargan ocho vistas globales con estilos compartidos. Los 358 objetos de referencia provienen de OpenStreetMap; no son un inventario oficial». |
| 2:00–3:10 | Crear y modificar un edificio de demostración. Mostrarlo en central y otro campus | «Los disparadores asignan id y campus, calculan el área y escriben solo en San Carlos. La replicación distribuye el cambio». |
| 3:10–4:00 | Ejecutar el lote 2PC de cinco rampas y mostrar su resultado | «Esta operación toca cinco campus: cada uno prepara su rama y el central registra una única decisión». |
| 4:00–4:45 | Consultar una rampa de Cartago desde QGIS como `kay`; intentar cambiarla | «Puedo consultar Cartago, pero la base rechaza editar objetos ajenos. Desactivar el filtro de campus no cambia los permisos». |
| 4:45–6:20 | Traslado con fallo antes de decidir, recuperación; repetir después de decidir | «Antes de una decisión durable se revierte. Después de registrar COMMIT, la recuperación completa la operación». |
| 6:20–7:50 | Reconstrucción de San Carlos, acelerando la espera; volver a ingresar en QGIS | «Se simula la pérdida del nodo y se recuperan datos, roles, vistas, permisos, estilos y 2PC». |
| 7:50–8:35 | Evidencia del PITR de Brady y resultado de las pruebas | «Esta evidencia corresponde al ensayo de PITR del 29 de noviembre: deshizo un borrado y resolvió la rama 2PC restaurada». |
| 8:35–9:30 | Estilos, limpieza, estado final e informe PDF | «Los estilos vienen del central. Los componentes están integrados y las 39 pruebas de revisión pasaron. Entregamos fuentes, documentación y este video». |

Los bloques se pueden grabar por separado y unirlos conservando este orden.
La narración del PITR debe identificarlo como **evidencia del ensayo previo**.
Si se desea mostrar una ejecución nueva, grabarla aparte con un respaldo y un
instante válidos de esa instalación; ver [recuperación integral](RECUPERACION_INTEGRAL.md).

## 1. Edición y replicación desde QGIS

1. Seleccionar **Edificios**, activar el lápiz y usar **Añadir polígono**.
2. Dibujar un polígono pequeño y válido cerca del campus; clic derecho para
   terminar. Usar nombre `DEMO VIDEO · Edificio San Carlos`, pisos `2` y
   código `DEMO-VIDEO`. Dejar id, campus y área automáticos.
3. Guardar **las ediciones de la capa**. Abrir su tabla y mostrar `campus_id=3`,
   el id `3xxxxxx` y el área calculada. Cambiar pisos a `3`, guardar y salir
   del modo de edición.
4. Consultar el mismo objeto desde el central y Limón:

   ```sh
   docker exec sigtec-central psql -U postgres -d sigtec -c "SELECT id,campus_id,nombre,pisos FROM sigtec_qgis.edificios WHERE codigo='DEMO-VIDEO';"
   docker exec sigtec-limon psql -U postgres -d sigtec -c "SELECT id,campus_id,nombre,pisos FROM sigtec_qgis.edificios WHERE codigo='DEMO-VIDEO';"
   ```

Si aún no aparece en la segunda consulta, esperar unos segundos y repetir: la
replicación es asíncrona. Guardar el proyecto QGIS y guardar sus ediciones son
operaciones diferentes.

## 2. Lote institucional y consulta ajena

Ejecutar **una vez por ensayo**:

```sh
bash sigtec.sh 2pc lote integracion/ejemplos/lote_accesibilidad.json
```

Esperar a que termine correctamente. En SIG-TEC, pulsar **Actualizar capas**;
hacerlo con las ediciones guardadas. Abrir la tabla de **Accesibilidad**,
desmarcar **Mostrar solo los objetos de mi campus** y localizar una fila
`campus_id=1`. Es una rampa sintética creada por Cartago en su propio nodo.

Activar edición, cambiar su descripción e intentar guardar. Mostrar el rechazo,
descartar esa edición fallida y desactivar el lápiz. No dejar cambios pendientes
antes de continuar.

## 3. 2PC ante la caída del coordinador

En la misma terminal, obtener el id de la rampa creada en San José. La variable
solo contiene un identificador, no una contraseña:

```sh
SIGTEC_VIDEO_ID=$(docker exec sigtec-sanjose psql -U postgres -d sigtec -At -c "SELECT id FROM san_jose.accesibilidad WHERE descripcion='DEMO 2PC · rampa del programa institucional' ORDER BY id DESC LIMIT 1;")
printf 'Objeto de San José: %s\n' "$SIGTEC_VIDEO_ID"
```

Debe imprimir un número `2xxxxxx`. Si está vacío, detenerse y revisar el lote
anterior. Ejecutar **cada comando por separado**, sin encadenarlo con `&&`:
los fallos simulados terminan deliberadamente con código 97.

**Caída antes de registrar la decisión:**

```sh
bash sigtec.sh 2pc trasladar --tema accesibilidad --id "$SIGTEC_VIDEO_ID" --destino cartago --fallo antes_decision
bash sigtec.sh 2pc estado
bash sigtec.sh 2pc recuperar --forzar
docker exec sigtec-sanjose psql -U postgres -d sigtec -c "SELECT id,campus_id,descripcion FROM san_jose.accesibilidad WHERE id=$SIGTEC_VIDEO_ID;"
```

Mostrar ramas preparadas y estado `iniciada` antes de recuperar. Después, la
transacción queda `abortada` y el objeto sigue en San José. `--forzar` se usa
cuando el proceso simulado ya terminó y no hay otro coordinador activo.

**Caída después de registrar COMMIT:**

```sh
bash sigtec.sh 2pc trasladar --tema accesibilidad --id "$SIGTEC_VIDEO_ID" --destino cartago --fallo despues_decision
bash sigtec.sh 2pc estado
bash sigtec.sh 2pc recuperar --forzar
docker exec sigtec-central psql -U postgres -d sigtec -c "SELECT id,campus_id FROM sigtec_qgis.accesibilidad WHERE descripcion='DEMO 2PC · rampa del programa institucional' ORDER BY campus_id,id;"
```

Antes de recuperar, la decisión es `confirmada`; al terminar queda `completada`.
Tras converger la replicación, hay cinco rampas: dos en Cartago y ninguna en
San José. El traslado genera un nuevo id del rango de Cartago. En esta etapa la
rampa de San Carlos sigue en su campus y no se modifica ningún objeto OSM.

## 4. Recuperación del nodo

Este bloque **elimina deliberadamente el contenedor y el volumen de San Carlos**.
Hacerlo únicamente en el entorno local de demostración, con los respaldos previos
terminados, la replicación convergente y todas las ediciones guardadas.
Cerrar la sesión de SIG-TEC antes de ejecutarlo.

```sh
bash sigtec.sh estado
bash sigtec.sh 2pc estado
bash sigtec.sh recuperar reconstruir sancarlos --simular-perdida --confirmar
```

Mostrar el principio y el resultado; acelerar el tiempo de espera con un rótulo.
El resultado debe indicar recuperación correcta y coincidencia de los datos.
Reingresar como `kay` y comprobar las ocho capas y el edificio de demostración.
No lanzar una segunda recuperación si la primera sigue ejecutándose.

Para PITR, mostrar `docs/pitr_limon_verificado.json`: `cluster=true`,
`contrato=true`, `ramas_preparadas=0` y `escenario_2pc.correcto=true`.
No copiar el nombre de la base física ni el instante de Windows para ejecutar
PITR en Mac: cada instalación tiene sus propios respaldos y WAL.

## 5. Estilos y evidencia final

```sh
docker exec sigtec-central psql -U postgres -d sigtec -c 'SELECT f_table_name,stylename,useasdefault FROM public.layer_styles ORDER BY f_table_name;'
docker exec sigtec-sancarlos psql -U postgres -d sigtec -c 'SELECT f_table_name,stylename,useasdefault FROM public.layer_styles ORDER BY f_table_name;'
```

Mostrar los ocho estilos y la misma apariencia en QGIS. La revisión integrada
está en `docs/revision_integrada_20261130.txt`; mostrar el resultado aprobado de
las pruebas QGIS y 2PC, sin ejecutar de nuevo toda la suite durante el video.

## Después del ensayo o de la grabación

En QGIS, eliminar el edificio `DEMO-VIDEO` desde San Carlos y guardar la capa.
Descartar cualquier intento fallido de edición ajena. Con todas las operaciones
2PC terminadas, eliminar solo las rampas sintéticas en sus nodos propietarios:

```sh
for par in cartago:cartago sanjose:san_jose sancarlos:san_carlos alajuela:alajuela limon:limon; do
  nodo=${par%:*}
  esquema=${par#*:}
  docker exec "sigtec-$nodo" psql -U postgres -d sigtec -v ON_ERROR_STOP=1 -c "DELETE FROM $esquema.accesibilidad WHERE descripcion='DEMO 2PC · rampa del programa institucional';"
done
bash sigtec.sh estado
bash sigtec.sh 2pc estado
```

Si los únicos datos añadidos fueron los de este guion, al converger deben volver
los 358 objetos de referencia. La bitácora 2PC conserva el historial del ensayo.

## Checklist de entrega

- [ ] Video reproducible, narración audible y duración máxima de 10 minutos.
- [ ] Se ven arquitectura, acceso, ocho capas, edición, replicación y rechazo ajeno.
- [ ] Se muestran 2PC correcto, aborto y recuperación tras decisión COMMIT.
- [ ] Se muestra recuperación del nodo y se identifica la evidencia previa de PITR.
- [ ] No aparecen contraseñas ni archivos privados.
- [ ] Subir el video y comprobar que el profesor puede abrirlo.
- [ ] Reemplazar `[pendiente de agregar]` por el enlace en el Word y regenerar su PDF.
- [ ] Regenerar el ZIP y las sumas SHA-256 con los comandos del README.
- [ ] Kay realiza el commit/push y entrega fuentes, documentación y video en Moodle.
