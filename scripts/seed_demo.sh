#!/usr/bin/env bash
# Demo data through the API: 3 users, 5 trainers, 12 members, 40 classes and 36 bookings.
#   ADMIN_LOGIN=admin ADMIN_PASSWORD=admin-password bash scripts/seed_demo.sh
# The demo users sign in as demo1, demo2 and demo3 with the password "demo-password".
set -euo pipefail

API="${API:-http://localhost:8080}"
ADMIN="${ADMIN_LOGIN:-admin}:${ADMIN_PASSWORD:-admin-password}"
JSON="Content-Type: application/json"

send() {
  curl -sf -u "$ADMIN" -X "$1" "$API$2" -H "$JSON" ${3:+-d "$3"}
}

for number in 1 2 3; do
  curl -s -o /dev/null -X POST "$API/api/auth/register" -H "$JSON" \
    -d "{\"login\":\"demo$number\",\"password\":\"demo-password\"}"
done

users="$(send GET /api/users)"
owners=()
for number in 1 2 3; do
  owners+=("$(jq -r --arg login "demo$number" '.[] | select(.login == $login) | .id' <<< "$users")")
done

trainers=()
for number in 1 2 3 4 5; do
  trainers+=("$(send POST /api/trainers "{\"name\":\"Trainer $number\"}" | jq -r .id)")
done

members=()
for number in $(seq 0 11); do
  owner="${owners[$((number % 3))]}"
  members+=("$(send POST /api/members "{\"name\":\"Member $((number + 1))\",\"type\":\"PREMIUM\",\"owner_id\":\"$owner\"}" | jq -r .id)")
done

classes=()
for number in $(seq 0 39); do
  trainer="${trainers[$((number % 5))]}"
  classes+=("$(send POST /api/classes "{\"name\":\"Class $((number + 1))\",\"max_capacity\":10,\"trainer_id\":\"$trainer\"}" | jq -r .id)")
done

for member in $(seq 0 11); do
  for round in 0 1 2; do
    send POST "/api/classes/${classes[$((member + 12 * round))]}/bookings" "{\"member_id\":\"${members[$member]}\"}" > /dev/null
  done
done

echo "Created 3 users, ${#trainers[@]} trainers, ${#members[@]} members, ${#classes[@]} classes and 36 bookings."
