-- +goose Up
BEGIN;

-- Existing tickets have priority 0 by default. Move them to the ordinary level
-- before constraining the field to the supported range 1..4.
UPDATE tickets
SET priority = 3
WHERE priority < 1 OR priority > 4;

ALTER TABLE tickets
    ALTER COLUMN priority SET DEFAULT 3,
    ADD CONSTRAINT tickets_priority_check CHECK (priority BETWEEN 1 AND 4),
    ADD COLUMN priority_reason TEXT NOT NULL DEFAULT '';

COMMIT;

-- +goose Down
BEGIN;

ALTER TABLE tickets
    DROP CONSTRAINT tickets_priority_check,
    DROP COLUMN priority_reason,
    ALTER COLUMN priority SET DEFAULT 0;

COMMIT;