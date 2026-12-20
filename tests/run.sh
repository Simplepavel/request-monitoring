#!/bin/sh
set -eu
cd "$(dirname "$0")"

compose() {
    docker compose -p "tickets-test-$$" -f compose.yml "$@"
}

trap 'compose down' EXIT
compose build --quiet go-tests go-api tests
compose run --rm --no-deps go-tests
compose up -d go-api
compose exec -T postgres psql -v ON_ERROR_STOP=1 -U postgres -d tickets_test < data.sql
compose run --rm --no-deps tests
compose down
trap - EXIT
echo "Все тесты прошли"
