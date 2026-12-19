BEGIN;

ALTER TABLE tickets
    ADD COLUMN priority_state VARCHAR(20) NOT NULL DEFAULT 'classified',
    ADD COLUMN priority_attempts SMALLINT NOT NULL DEFAULT 0,
    ADD COLUMN priority_retry_at TIMESTAMPTZ,
    ADD COLUMN idempotency_key VARCHAR(64),
    ADD COLUMN request_hash CHAR(64);

ALTER TABLE tickets
    ADD CONSTRAINT tickets_priority_state_check
        CHECK (priority_state IN ('pending', 'processing', 'classified', 'unavailable', 'manual')),
    ADD CONSTRAINT tickets_priority_attempts_check CHECK (priority_attempts >= 0),
    ADD CONSTRAINT tickets_idempotency_pair_check
        CHECK ((idempotency_key IS NULL) = (request_hash IS NULL));

CREATE UNIQUE INDEX idx_tickets_author_idempotency
    ON tickets(author_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX idx_tickets_priority_work
    ON tickets(priority_retry_at, created_at)
    WHERE priority_state IN ('pending', 'unavailable', 'processing');

INSERT INTO ticket_statuses (name, is_final)
VALUES ('cancelled', TRUE);

INSERT INTO status_transitions (
    from_status_id,
    to_status_id,
    actor_role_id,
    comment_required
)
SELECT from_status.id, to_status.id, roles.id, FALSE
FROM ticket_statuses from_status
CROSS JOIN ticket_statuses to_status
CROSS JOIN roles
WHERE from_status.name = 'pending_review'
  AND to_status.name = 'cancelled'
  AND roles.name = 'resident';

INSERT INTO status_transitions (
    from_status_id,
    to_status_id,
    actor_role_id,
    comment_required
)
SELECT from_status.id, to_status.id, roles.id, TRUE
FROM ticket_statuses from_status
CROSS JOIN ticket_statuses to_status
CROSS JOIN roles
WHERE from_status.name = 'pending_review'
  AND to_status.name = 'rejected_by_executor'
  AND roles.name = 'executor';

INSERT INTO status_transitions (
    from_status_id,
    to_status_id,
    actor_role_id,
    comment_required
)
SELECT from_status.id, to_status.id, NULL, FALSE
FROM ticket_statuses from_status
CROSS JOIN ticket_statuses to_status
WHERE from_status.name = 'awaiting_confirmation'
  AND to_status.name = 'pending_review';

COMMIT;
