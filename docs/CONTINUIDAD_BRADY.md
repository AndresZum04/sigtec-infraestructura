# Estado de integración y continuidad del equipo

Actualizado el 30 de noviembre de 2026. Los componentes de Andrés, Kay y Brady
están integrados en `main` y mantienen el contrato v1.0.0.

## Preparar o iniciar

```sh
git clone --branch main https://github.com/AndresZum04/sigtec-infraestructura.git
cd sigtec-infraestructura
bash sigtec.sh preparar
```

En una instalación ya preparada, usar `bash sigtec.sh iniciar`. El preparador
genera cuentas locales; no hace falta copiar las de otro integrante. Consultar
el README para QGIS, Windows y `--sin-qgis`.

## Componentes integrados

| Componente | Ubicación |
|---|---|
| Infraestructura de Andrés | `docker-compose.yml`, `init/`, scripts originales |
| Autenticación y vistas/disparadores de Kay | `integracion/01_central.sql`, `02_vistas.sql` |
| Contrato de acceso v1 | `integracion/contrato_v1.json`, `docs/CONTRATO_BRADY.md` |
| Complemento, formularios y estilos | `complemento/sigtec/`, `scripts/publicar_estilos.py` |
| Coordinador y participantes de Brady | `scripts/coordinador_2pc.py`, `integracion/03_2pc_central.sql`, `04_2pc_participante.sql` |
| Recuperación integral | `scripts/recuperacion_integral.py`, `docs/RECUPERACION_INTEGRAL.md` |
| Pruebas | `pruebas/test_integracion.py`, `test_2pc.py`, `test_2pc_fuentes.py` |
| Informe grupal | `docs/Documentacion_SIGTEC.docx`, `Documentacion_SIGTEC.pdf` |

Las operaciones 2PC escriben en el nodo propietario de cada rama. Una edición
normal de QGIS es local y no necesita convertirse en una transacción distribuida.

## Criterio de compatibilidad

Después de una migración:

```sh
bash sigtec.sh contrato
bash sigtec.sh verificar
```

`verificar` ejecuta 11 pruebas de QGIS y 10 de 2PC; crea objetos temporales y
reinicia/detiene participantes. Ejecutarlo fuera de una sesión de edición.
Mantener autenticación, ocho vistas EPSG:5367, ids globales, edición local,
rechazo de escrituras ajenas, replicación y estilos comunes.

La replicación lógica no replica DDL: aplicar las migraciones en cada nodo.
Un cambio de interfaz requiere compatibilidad o una versión mayor del contrato.

## Cierre pendiente

Grabar el video integral de máximo 10 minutos, agregar su enlace al informe,
regenerar PDF y paquete, y entregar en Moodle. La guía está en
[GUION_DEMOSTRACION.md](GUION_DEMOSTRACION.md).

Los datos OSM son una referencia comunitaria; las capas vacías siguen editables.
Las evidencias históricas y la revisión integrada se registran en
[VERIFICACION.md](VERIFICACION.md).
