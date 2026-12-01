# SIG-TEC · QGIS e integración distribuida

**Proyecto integrado de Andrés, Kay y Brady · contrato v1.0.0 · Campus inicial: San Carlos**

Complemento de QGIS para autenticar usuarios contra un nodo central, conectarlos
al campus autorizado y administrar ocho capas geográficas institucionales.
Integra los seis nodos PostgreSQL/PostGIS del repositorio de Andrés.

**Transacciones distribuidas y recuperación (Brady):** traslados entre campus y
lotes institucionales atómicos con 2PC coordinado desde el central, recuperación
de transacciones en duda y recuperación integral de nodos (reconstrucción y PITR).
Ver [diseño 2PC](docs/TRANSACCIONES_2PC.md) y [recuperación integral](docs/RECUPERACION_INTEGRAL.md).
Mantiene el [contrato v1](docs/CONTRATO_BRADY.md) sin cambios.

![Vista de referencia de San Carlos](docs/mapa_san_carlos.svg)

## Qué incluye

- Inicio de sesión real contra PostgreSQL central y selección automática del nodo.
- Ocho vistas globales: edificios, carreteras, aceras, parqueos, zonas verdes,
  puntos de interés, iluminación y accesibilidad.
- Edición del campus propio y consulta de los cinco campus, en EPSG:5367.
- Formularios, etiquetas y ocho estilos compartidos mediante `layer_styles`.
- Preparación repetible, validación del contrato y respaldos con roles.
- 358 objetos de referencia de OpenStreetMap, con fuente y procedencia registradas.
- Fuentes de la infraestructura original de Andrés con commit y hashes identificados.

La infraestructura de Andrés, QGIS de Kay y 2PC/recuperación de Brady están
integrados en `main`. El informe grupal está disponible en
[PDF](docs/Documentacion_SIGTEC.pdf) y [Word](docs/Documentacion_SIGTEC.docx).
El cierre pendiente es grabar el video de máximo 10 minutos, agregar su enlace
al informe y entregar los fuentes, la documentación y el video en Moodle.
La [guía de grabación](docs/GUION_DEMOSTRACION.md) incluye tiempos, clics y comandos.

## Inicio rápido

Requisitos: Docker Desktop abierto, QGIS LTR 3.44 con PyQGIS y psycopg2, Python 3
y Bash 4 o posterior para los scripts originales de infraestructura.
Se verificó QGIS 3.44.15 en Mac Apple Silicon. En Windows se usa Git Bash y el
entorno Python de QGIS; su instalación debe verificarse en ese sistema.

```sh
git clone --branch main https://github.com/AndresZum04/sigtec-infraestructura.git
cd sigtec-infraestructura
bash sigtec.sh preparar
```

La infraestructura ya está incluida; no hace falta clonar otro repositorio.
`preparar` inicia los nodos, configura la replicación y los permisos, conserva
estilos existentes, importa sin duplicar datos y copia el complemento al perfil
local. Genera cuentas de demostración en `.local/acceso_qgis.txt`.

Para una instalación ya preparada, iniciar y comprobar el sistema con:

```sh
bash sigtec.sh iniciar
bash sigtec.sh 2pc estado
```

`iniciar` conserva los datos y comprueba las vistas, los estilos y la replicación.
Después de actualizar una instalación anterior que aún no tenga el componente
2PC, ejecutar una vez `bash sigtec.sh preparar`.

En Mac se detecta QGIS LTR automáticamente. Para otra ubicación:

```sh
bash sigtec.sh preparar --qgis-python /ruta/al/python-de-QGIS
```

Si se desea preparar las bases sin copiar el complemento al perfil:

```sh
bash sigtec.sh preparar --sin-instalar
```

En un equipo sin QGIS (por ejemplo Windows solo con Docker y Python con
`psycopg2-binary`) se pueden preparar los seis nodos, los estilos desde los QML
del paquete y el coordinador 2PC; se omiten la importación OSM y las pruebas QGIS:

```sh
python -m pip install psycopg2-binary
bash sigtec.sh preparar --sin-qgis
bash sigtec.sh verificar --sin-qgis
```

El ZIP del complemento se puede instalar desde **Complementos → Administrar e
instalar complementos → Instalar a partir de ZIP**, seleccionando
`dist/SIGTEC_QGIS.zip`. Activar **SIG-TEC** después de instalarlo.

## Trabajar en QGIS

1. Abrir QGIS con un proyecto nuevo.
2. Abrir **Complementos → SIG-TEC → SIG-TEC · Ingresar** o su icono en la barra.
3. Ingresar como `kay`, usando la contraseña local generada.
4. El central identifica el campus 3 y el complemento carga las ocho vistas.
5. Seleccionar una capa, activar la edición y guardar sus cambios en PostgreSQL.

El formulario protege id, campus, fechas y áreas automáticas. Edificios y puntos
 de interés requieren nombre. Un objeto ajeno puede consultarse, pero la base
 rechaza su modificación o eliminación. El filtro «solo mi campus» es de
 visualización y no sustituye los permisos.

Guardar el proyecto `.qgs` o `.qgz` conserva la configuración del mapa; guardar las
**ediciones de la capa** escribe los cambios en la base. El complemento protege
ediciones pendientes al recargar o cerrar sesión y conserva capas independientes.
Las contraseñas no se guardan en el proyecto ni en la configuración del plugin.

El proyecto preparado está en `qgis/SIGTEC_San_Carlos.qgs`. Para abrirlo sin una
solicitud adicional de credenciales, ingresar primero con el complemento.
El fondo OpenStreetMap es opcional y requiere Internet; los datos de la base
pueden consultarse sin ese fondo.

## Operación y pruebas

| Comando | Resultado |
|---|---|
| `bash sigtec.sh preparar` | Preparación completa y repetible |
| `bash sigtec.sh iniciar` | Iniciar los nodos y comprobar la integración |
| `bash sigtec.sh estado` | Inspeccionar nodos, vistas, estilos y conteos |
| `bash sigtec.sh contrato` | Validar el contrato v1 en las seis bases |
| `bash sigtec.sh verificar` | Validar contrato y ejecutar pruebas funcionales reales |
| `bash sigtec.sh respaldar central` | Respaldo lógico, físico y de roles del central |
| `bash sigtec.sh respaldar sancarlos` | Respaldo equivalente del nodo de San Carlos |
| `bash sigtec.sh 2pc estado` | Ramas 2PC preparadas y bitácora del coordinador |
| `bash sigtec.sh 2pc trasladar --tema T --id N --destino C` | Traslado atómico de un objeto a otro campus |
| `bash sigtec.sh 2pc lote archivo.json` | Lote institucional atómico en varios campus |
| `bash sigtec.sh 2pc recuperar` | Resolver transacciones distribuidas en duda |
| `bash sigtec.sh recuperar reconstruir <nodo> --confirmar` | Reconstrucción integral de un campus perdido |
| `bash sigtec.sh recuperar pitr <nodo> <base> "<instante>" --confirmar` | PITR integral de un campus |
| `bash sigtec.sh detener` | Detener conservando los datos |

Los nombres de nodo son `central`, `cartago`, `sanjose`, `sancarlos`, `alajuela` y
`limon`. Los respaldos permanecen fuera del repositorio.

Para comprobar fuentes y construir instalables sin QGIS ni bases activas:

```sh
python3 -m unittest discover -s pruebas -p test_fuentes.py -v
python3 -m unittest discover -s pruebas -p test_2pc_fuentes.py -v
python3 scripts/instalar_complemento.py --solo-zip
python3 scripts/empaquetar_entrega.py
python3 pruebas/test_paquete_integrado.py
```

El último comando requiere Docker Compose para inspeccionar las rutas; no inicia
contenedores. GitHub Actions ejecuta estas comprobaciones y publica los paquetes
como artefactos de cada ejecución. Las pruebas funcionales de las seis bases se
ejecutan localmente con `verificar`; no se presentan como pruebas ejecutadas en CI.

## Arquitectura

```mermaid
flowchart LR
    Q[QGIS / SIG-TEC] -->|Autenticación| C[Central · 5440]
    Q -->|Consulta global y edición local| SC[San Carlos · 5443]
    CT[Cartago · 5441] -->|Datos propios| C
    SJ[San José · 5442] -->|Datos propios| C
    SC -->|Datos propios| C
    A[Alajuela · 5444] -->|Datos propios| C
    L[Limón · 5445] -->|Datos propios| C
    C -->|Copias de otros campus y estilos| CT
    C -->|Copias de otros campus y estilos| SJ
    C -->|Copias de otros campus y estilos| SC
    C -->|Copias de otros campus y estilos| A
    C -->|Copias de otros campus y estilos| L
```

QGIS usa los puertos del host. La replicación interna usa nombres de servicio y
puerto 5432. El nodo central de autenticación es distinto del campus de Cartago.

## Documentación

| Documento | Contenido |
|---|---|
| [Informe grupal PDF](docs/Documentacion_SIGTEC.pdf) / [Word](docs/Documentacion_SIGTEC.docx) | Documento integrado con referencias; falta incorporar el enlace del video |
| [Entrega de Kay](docs/ENTREGA_KAY.md) | Alcance del componente QGIS y límites |
| [Contrato v1 para Brady](docs/CONTRATO_BRADY.md) | Autenticación, columnas, operaciones, errores y estilos |
| [Contrato JSON](integracion/contrato_v1.json) | Interfaz verificable por código |
| [Continuidad para Brady](docs/CONTINUIDAD_BRADY.md) | Estado integrado y criterios de compatibilidad |
| [Integración con Andrés](docs/INTEGRACION_ANDRES.md) | Infraestructura, preparación y respaldos |
| [Verificación](docs/VERIFICACION.md) | Evidencias reales y límites de las pruebas |
| [Datos y procedencia](datos/README.md) | Clasificación, atribución y límites del inventario |
| [Sección del informe](docs/SECCION_DOCUMENTO_KAY.md) | Texto técnico listo para integrar al documento grupal |
| [Transacciones 2PC](docs/TRANSACCIONES_2PC.md) | Diseño, protocolo, fallos, recuperación y límites (Brady) |
| [Recuperación integral](docs/RECUPERACION_INTEGRAL.md) | Reconstrucción y PITR de un nodo con todo lo no replicado (Brady) |
| [Sección del informe · Brady](docs/SECCION_DOCUMENTO_BRADY.md) | Texto técnico de 2PC y recuperación para el documento grupal |
| [Guion de demostración](docs/GUION_DEMOSTRACION.md) | Bloques de QGIS y de 2PC/recuperación para el video |
| [Contribución](CONTRIBUTING.md) | Reglas de desarrollo e integración |
| [Avisos de terceros](THIRD_PARTY_NOTICES.md) | Autoría y fuentes |

## Datos y límites de la entrega

La referencia OSM contiene 61 edificios, 29 carreteras, 231 recorridos peatonales,
22 parqueos, una zona verde y 14 puntos de interés. Iluminación y accesibilidad
están vacías y editables; sus operaciones se prueban con objetos temporales.
No se inventan atributos desconocidos ni se declara un inventario oficial.

Las cuentas se generan para cada instalación. La contraseña administrativa
`sigtec2026` pertenece al entorno local de desarrollo del repositorio original;
no es una cuenta institucional. `.local/`, WAL y respaldos no se publican.

La compatibilidad del contrato y la integración funcional están probadas. 2PC
cuenta con 10 pruebas reales y la recuperación integral con pruebas destructivas
de reconstrucción y PITR (ver [verificación](docs/VERIFICACION.md)). No se acredita
un despliegue institucional.

## Distribución

Los scripts generan en `dist/` el complemento `SIGTEC_QGIS.zip`, la entrega
integrada `SIGTEC_proyecto.zip` y `SHA256SUMS.txt`. El paquete conjunto incorpora
los fuentes de los tres integrantes, el informe Word/PDF y la guía del video;
los accesos y datos de ejecución quedan excluidos. Para generarlo:

```sh
python3 scripts/instalar_complemento.py --solo-zip
python3 scripts/empaquetar_entrega.py
python3 pruebas/test_paquete_integrado.py
```

Después de agregar el enlace del video al informe, regenerar el PDF y este ZIP.
Los archivos de `dist/` se generan localmente y no se versionan en Git.

La infraestructura original se conserva en `docker-compose.yml`, `init/` y los scripts originales; su procedencia
está en `docs/infraestructura_origen.json`. La implementación de Kay se elaboró
con asistencia de Codex y conserva las referencias bibliográficas y de datos.
