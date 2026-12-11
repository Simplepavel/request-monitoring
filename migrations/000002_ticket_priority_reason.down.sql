BEGIN;

ALTER TABLE tickets
    DROP CONSTRAINT tickets_priority_check,
    DROP COLUMN priority_reason,
    ALTER COLUMN priority SET DEFAULT 0;

COMMIT;
