-- Администратор общежития № 23 для интеграционных тестов.
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

INSERT INTO users (last_name, first_name, phone, email, password_hash)
VALUES ('Петрова', 'Анна', '+70000000001', 'admin@example.test',
        crypt('TestPassword23', gen_salt('bf')));

INSERT INTO user_roles (user_id, role_id)
SELECT u.id, r.id
FROM users u CROSS JOIN roles r
WHERE u.email = 'admin@example.test' AND r.name IN ('resident', 'admin');

INSERT INTO admin_profiles (user_id, dormitory_id)
SELECT u.id, d.id
FROM users u CROSS JOIN dormitories d
WHERE u.email = 'admin@example.test' AND d.number = 23;
COMMIT;
