-- SIG-TEC · Transacciones distribuidas (2PC) · bitácora del coordinador.
-- Se instala solo en el nodo central (autenticación y coordinación).
-- La bitácora es la única fuente de verdad de la decisión global:
--   iniciada   -> participantes trabajando o preparados; aún sin decisión
--   confirmada -> decisión COMMIT registrada (punto de no retorno)
--   completada -> COMMIT PREPARED aplicado en todos los participantes
--   abortada   -> decisión ROLLBACK (explícita o por aborto presunto)
--   revision   -> decisión COMMIT, pero un participante perdió su estado
-- Este esquema no forma parte de ninguna publicación: no se replica.
BEGIN;
CREATE SCHEMA IF NOT EXISTS sigtec_2pc;
REVOKE ALL ON SCHEMA sigtec_2pc FROM PUBLIC;

CREATE TABLE IF NOT EXISTS sigtec_2pc.transacciones (
    gid           text PRIMARY KEY CHECK (gid ~ '^sigtec2pc_[0-9a-f]{32}$'),
    operacion     text NOT NULL CHECK (operacion IN ('traslado', 'lote')),
    estado        text NOT NULL DEFAULT 'iniciada'
                  CHECK (estado IN ('iniciada', 'confirmada', 'completada', 'abortada', 'revision')),
    solicitante   text NOT NULL,
    detalle       jsonb NOT NULL DEFAULT '{}'::jsonb,
    motivo        text,
    creada_en     timestamptz NOT NULL DEFAULT clock_timestamp(),
    decidida_en   timestamptz,
    finalizada_en timestamptz,
    CHECK ((estado = 'iniciada') = (decidida_en IS NULL))
);

CREATE TABLE IF NOT EXISTS sigtec_2pc.participantes (
    gid            text NOT NULL REFERENCES sigtec_2pc.transacciones ON DELETE CASCADE,
    nodo           text NOT NULL CHECK (nodo IN ('cartago', 'sanjose', 'sancarlos', 'alajuela', 'limon')),
    orden          smallint NOT NULL,
    estado         text NOT NULL DEFAULT 'pendiente'
                   CHECK (estado IN ('pendiente', 'preparado', 'confirmado', 'revertido', 'error', 'perdido')),
    error          text,
    actualizado_en timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (gid, nodo)
);

CREATE TABLE IF NOT EXISTS sigtec_2pc.eventos (
    id     bigserial PRIMARY KEY,
    gid    text NOT NULL,
    nodo   text,
    evento text NOT NULL,
    en     timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS eventos_gid_idx ON sigtec_2pc.eventos (gid, id);
CREATE INDEX IF NOT EXISTS transacciones_estado_idx ON sigtec_2pc.transacciones (estado)
    WHERE estado IN ('iniciada', 'confirmada', 'revision');

CREATE OR REPLACE VIEW sigtec_2pc.resumen AS
SELECT t.gid, t.operacion, t.estado, t.solicitante, t.creada_en, t.decidida_en, t.finalizada_en,
       t.motivo, t.detalle,
       (SELECT string_agg(p.nodo || ':' || p.estado, ', ' ORDER BY p.orden)
        FROM sigtec_2pc.participantes p WHERE p.gid = t.gid) AS participantes
FROM sigtec_2pc.transacciones t;

COMMENT ON SCHEMA sigtec_2pc IS
    'Bitácora del coordinador 2PC de SIG-TEC; no se replica. Ver docs/TRANSACCIONES_2PC.md.';
COMMENT ON TABLE sigtec_2pc.transacciones IS
    'Una fila por transacción global. La decisión COMMIT se registra aquí antes de COMMIT PREPARED.';
COMMIT;
