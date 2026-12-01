# Entrega individual de Kay · versión 1.0.0

Entrega inicial: 15 de noviembre de 2026. Estado integrado: 30 de noviembre de 2026.
Campus inicial: San Carlos.

## Alcance entregado

| Elemento | Estado | Evidencia |
|---|---|---|
| Complemento y acceso central | Implementado | Código y pruebas de interfaz y autenticación |
| Selección del campus | Implementado para cinco campus | Cuenta real y validación del nodo |
| Ocho capas globales | Implementado | Contrato v1 y geometrías EPSG:5367 |
| Edición local y consulta global | Implementado | Disparadores y pruebas de escrituras permitidas/ajenas |
| Estilos, etiquetas y formularios | Implementado | Ocho estilos distribuidos y QML de respaldo |
| Integración de infraestructura | Implementado | Arranque único y procedencia de los archivos de Andrés |
| Datos de referencia | Importación reproducible terminada | 358 objetos OSM con procedencia y auditoría geométrica |
| Manual y contrato para Brady | Entregados | README, contrato JSON, contrato técnico y guía de continuidad |
| Paquetes de distribución | Generables desde los fuentes | Scripts y SHA-256 |
| Video grupal | Pendiente de grabación | Guía de máximo 10 minutos en `docs/GUION_DEMOSTRACION.md` |

## Aceptación técnica

```sh
bash sigtec.sh estado
bash sigtec.sh contrato
bash sigtec.sh verificar
```

Los resultados y los límites se registran en `docs/VERIFICACION.md`. El contrato
es verificable por código; Brady puede sustituir la implementación conservando
la interfaz, sin tener que rehacer el complemento.

## Calidad y límites de los datos

La carga OSM constituye una referencia comunitaria, no un inventario oficial.
Se comprueban identificadores, campus, SRID, validez y geometrías no vacías.
No se inventan nombres, potencias, condiciones ni atributos desconocidos.
Iluminación y accesibilidad quedan vacías y editables; sus operaciones están
probadas. La captura de un inventario institucional requiere fuentes adicionales.

El enunciado no fija un número mínimo de objetos por capa. Esta entrega cubre
la interfaz y la administración de las ocho capas con datos de referencia
documentados; no certifica un levantamiento de campo.

## Estado integrado del equipo

La infraestructura de Andrés, el complemento y el contrato de Kay, y las
transacciones distribuidas/recuperación de Brady están integrados en `main`.
Las vistas y los disparadores mantienen la interfaz v1; el informe grupal está
en `docs/Documentacion_SIGTEC.docx` y `docs/Documentacion_SIGTEC.pdf`.

El 30 de noviembre se aprobaron las 11 pruebas reales de QGIS y las 10 de 2PC
sobre la instalación integrada de Mac, además de 18 comprobaciones de fuentes
y distribución. La reconstrucción y el PITR tienen evidencias de Brady del
29 de noviembre; no se repitieron esas pruebas destructivas en Mac.

El componente de Kay queda integrado y verificado. Para la entrega grupal falta
grabar el video, incorporar su enlace al informe y entregar los archivos en
Moodle. Ver [guía de grabación](GUION_DEMOSTRACION.md).
