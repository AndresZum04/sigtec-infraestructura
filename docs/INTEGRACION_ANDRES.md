# Integración de Andrés, Kay y Brady

La infraestructura y el complemento utilizan **las mismas seis instancias** de
PostgreSQL/PostGIS. No hay una segunda base independiente para QGIS.

## Código incluido

La infraestructura está en la raíz: `docker-compose.yml`, `init/` y los scripts
originales en `scripts/`. QGIS y 2PC usan este mismo repositorio, sin repositorios
anidados. `docs/infraestructura_origen.json` identifica el commit, los hashes y
las rutas integradas de los archivos de Andrés.

El paquete conjunto es `dist/SIGTEC_proyecto.zip`. Ya incluye el código
de infraestructura: no requiere clonarlo por separado al descomprimirlo.
Se excluyen `.git`, credenciales locales, volúmenes, WAL y respaldos.

## Un solo procedimiento

Con Docker Desktop abierto y QGIS instalado, desde la carpeta del paquete:

```sh
bash sigtec.sh preparar
```

El comando realiza, en orden:

1. Inicia el Compose de Andrés, espera las bases e identifica cada nodo.
2. Crea la replicación geográfica original si no está configurada.
3. Aplica el contrato de acceso, vistas y permisos del complemento.
4. Instala la bitácora, el rol y los participantes 2PC de Brady.
5. Asegura `layer_styles` y su replicación, conservando estilos existentes.
6. Importa la referencia OSM sin duplicar ni sobrescribir objetos ya importados.
7. Copia el complemento al perfil local y comprueba los seis nodos.

`preparar` admite `--sin-datos`, `--sin-instalar` y
`--qgis-python /ruta/al/python-de-QGIS`. En Mac detecta QGIS LTR automáticamente.
En Windows se ejecuta desde Git Bash, con Python 3 disponible; cuando haga falta,
indicar el Python de QGIS desde su entorno configurado.

Después se puede usar:

```sh
bash sigtec.sh iniciar
bash sigtec.sh estado
bash sigtec.sh verificar
bash sigtec.sh detener
```

`iniciar` y `detener` conservan los volúmenes. `estado` comprueba identidad,
tablas, vistas, suscripciones, estilos y conteos. `verificar` ejecuta además las
11 pruebas reales de QGIS y las 10 de 2PC. Estas últimas crean y eliminan
objetos temporales y detienen/reinician participantes para comprobar fallos.
No se eliminan volúmenes ni se ejecutan restauraciones durante estos comandos;
conviene ejecutar `verificar` fuera de una sesión de edición.

## Relación de componentes

| Infraestructura de Andrés | Integración de Kay |
|---|---|
| `central:5440`, base `sigtec` | Autenticación y origen de los estilos |
| `sancarlos:5443`, base `sigtec` | Conexión del usuario `kay` a sus ocho vistas |
| Cinco esquemas y ocho tablas por esquema | Vistas globales `sigtec_qgis.<tema>` |
| `public.campus_local()` | Comprobación del nodo y restricción de edición |
| Secuencias globales por campus | Generación de ids al digitalizar |
| Replicación campus → central → otros campus | Difusión de los cambios hechos desde QGIS |
| Scripts de respaldo lógico y físico | Respaldo de roles y catálogo de objetos de QGIS |

Las vistas y funciones no se replican con la replicación lógica de tablas:
el preparador las instala en cada nodo. Las geometrías siguen almacenadas en
las tablas originales; se escriben desde las vistas con los disparadores de
integración. `public.layer_styles` usa una publicación dedicada para evitar
cambiar las publicaciones geográficas originales.

## Respaldar el sistema integrado

```sh
bash sigtec.sh respaldar central
bash sigtec.sh respaldar sancarlos
```

Admite los seis nombres de nodo. Cada ejecución invoca `respaldo.sh` de Andrés
(lógico completo, esquema propio cuando corresponda y físico), y añade:

- `roles_<fecha>.sql`, generado mediante `pg_dumpall --globals-only`.
- `integrado_<fecha>.json`, con el listado y alcance de ese respaldo.

El dump lógico completo contiene los esquemas de autenticación, vistas,
funciones, permisos, estilos y, en San Carlos, la procedencia de importación.
Los roles son objetos del clúster, por eso se respaldan separadamente.
El archivo de roles tiene permisos 600 y contiene verificadores de contraseña;
permanece en `respaldos/<nodo>/` y se excluye de los ZIP.

En una restauración lógica a un clúster vacío, restaurar primero los roles y
después la base. Para PITR o reconstrucción de un campus, usar
`bash sigtec.sh recuperar` según [recuperación integral](RECUPERACION_INTEGRAL.md):
resuelve las ramas 2PC antes de resincronizar y recupera los objetos no replicados.
Los scripts de resincronización originales pueden truncar copias;
se ejecutan como una operación de recuperación explícita, nunca al iniciar QGIS.

Este trabajo verifica la creación y contenido de los respaldos añadidos. La
prueba integral de PITR y de pérdida de un nodo se realizó después con
`bash sigtec.sh recuperar`; ver [recuperación integral](RECUPERACION_INTEGRAL.md).

## Límite de esta integración

Las migraciones SQL de vistas y autenticación conservan el contrato v1. Brady
integra 2PC y recuperación sin cambiar esa interfaz ([diseño](TRANSACCIONES_2PC.md)).
La integración está operativa; los datos OSM son una referencia comunitaria.
El video y su enlace en el informe siguen pendientes.
