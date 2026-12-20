BEGIN;

CREATE TABLE admin_assignment_history (
    id BIGSERIAL PRIMARY KEY,
    admin_id BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    changed_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    previous_dormitory_id BIGINT REFERENCES dormitories(id) ON DELETE RESTRICT,
    new_dormitory_id BIGINT REFERENCES dormitories(id) ON DELETE RESTRICT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CHECK (previous_dormitory_id IS DISTINCT FROM new_dormitory_id)
);

CREATE INDEX idx_admin_assignment_history_time
    ON admin_assignment_history (changed_at DESC, id DESC);

COMMIT;
