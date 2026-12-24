#!/usr/bin/env bash
set -euo pipefail

archive="${1:?usage: smoke_test.sh <path to gym-backend.pyz>}"
port="${PORT:-8081}"
base="http://127.0.0.1:${port}"

export HOST=127.0.0.1
export PORT="$port"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://gym:gym@localhost:5432/gym}"
export ADMIN_LOGIN="${ADMIN_LOGIN:-admin}"
export ADMIN_PASSWORD="${ADMIN_PASSWORD:-smoke-test-password}"
export SHIV_ROOT="${SHIV_ROOT:-$(mktemp -d)}"
admin="$ADMIN_LOGIN:$ADMIN_PASSWORD"
log="$(mktemp)"

python3 "$archive" > "$log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT

fail() {
  echo "$1"
  echo "--- application log ---"
  cat "$log"
  exit 1
}

expect() {
  local expected="$1" label="$2"
  shift 2
  local status
  status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$@")" || true
  [[ "$status" == "$expected" ]] || fail "FAILED: $label (expected HTTP $expected, got $status)"
  echo "ok  HTTP $status  $label"
}

for _ in $(seq 1 60); do
  kill -0 "$server" 2>/dev/null || fail "The application exited during startup."
  curl -s -o /dev/null "$base/api/auth/me" && break
  sleep 1
done

expect 401 "anonymous request is rejected" "$base/api/auth/me"
expect 200 "administrator signs in" -u "$admin" "$base/api/auth/me"
expect 200 "interactive documentation is served" "$base/docs"

created="$(curl -s --max-time 10 -u "$admin" -X POST -H 'Content-Type: application/json' \
  -d '{"name":"Smoke test","max_capacity":3}' "$base/api/classes")"
class_id="$(sed -E 's/^\{"id":"([^"]+)".*/\1/' <<< "$created")"
[[ "$class_id" == c-* ]] || fail "The class was not created: $created"

expect 200 "classes are listed with details" -u "$admin" "$base/api/classes?include=details"
expect 200 "the class is deleted" -u "$admin" -X DELETE "$base/api/classes/$class_id"
echo "Smoke test passed."
