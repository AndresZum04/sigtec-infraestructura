-- SIG-TEC · Transacciones distribuidas (2PC) · registro local del participante.
-- Se instala en cada nodo de campus. El coordinador inserta el gid aquí dentro
-- de la misma transacción preparada: si la fila existe, la rama local se
-- confirmó; si no existe ni hay transacción preparada, la rama se revirtió o
-- se perdió. Así la recuperación no depende de suposiciones.
-- No pertenece a las publicaciones de Andrés: no se replica.
BEGIN;
CREATE SCHEMA IF NOT EXISTS sigtec_2pc;
REVOKE ALL ON SCHEMA sigtec_2pc FROM PUBLIC;

CREATE TABLE IF NOT EXISTS sigtec_2pc.registro_local (
    gid         text PRIMARY KEY CHECK (gid ~ '^sigtec2pc_[0-9a-f]{32}$'),
    operacion   text NOT NULL,
    resultado   jsonb NOT NULL DEFAULT '{}'::jsonb,
    aplicada_en timestamptz NOT NULL DEFAULT clock_timestamp()
);

COMMENT ON TABLE sigtec_2pc.registro_local IS
    'Ramas 2PC confirmadas en este campus. Se escribe dentro de la transacción preparada.';
COMMIT;
