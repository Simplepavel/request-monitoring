BEGIN;

DELETE FROM status_transitions
WHERE from_status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
  AND to_status_id = (SELECT id FROM ticket_statuses WHERE name = 'cancelled');

DELETE FROM status_transitions
WHERE from_status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
  AND to_status_id = (SELECT id FROM ticket_statuses WHERE name = 'rejected_by_executor')
  AND actor_role_id = (SELECT id FROM roles WHERE name = 'executor');

DELETE FROM status_transitions
WHERE from_status_id = (SELECT id FROM ticket_statuses WHERE name = 'awaiting_confirmation')
  AND to_status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
  AND actor_role_id IS NULL;

-- Rolling this feature back makes previously cancelled tickets available again.
UPDATE tickets
SET status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
WHERE status_id = (SELECT id FROM ticket_statuses WHERE name = 'cancelled');

UPDATE ticket_status_history
SET to_status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
WHERE to_status_id = (SELECT id FROM ticket_statuses WHERE name = 'cancelled');

UPDATE ticket_status_history
SET from_status_id = (SELECT id FROM ticket_statuses WHERE name = 'pending_review')
WHERE from_status_id = (SELECT id FROM ticket_statuses WHERE name = 'cancelled');

DELETE FROM ticket_statuses WHERE name = 'cancelled';

DROP INDEX IF EXISTS idx_tickets_priority_work;
DROP INDEX IF EXISTS idx_tickets_author_idempotency;

ALTER TABLE tickets
    DROP CONSTRAINT IF EXISTS tickets_idempotency_pair_check,
    DROP CONSTRAINT IF EXISTS tickets_priority_attempts_check,
    DROP CONSTRAINT IF EXISTS tickets_priority_state_check,
    DROP COLUMN IF EXISTS request_hash,
    DROP COLUMN IF EXISTS idempotency_key,
    DROP COLUMN IF EXISTS priority_retry_at,
    DROP COLUMN IF EXISTS priority_attempts,
    DROP COLUMN IF EXISTS priority_state;

COMMIT;
