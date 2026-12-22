#!/usr/bin/env bash
# Gym API: curl requests for users with different permissions, including error scenarios.
#
#   docker compose up -d --wait
#   ADMIN_LOGIN=admin ADMIN_PASSWORD=admin-password uv run python main.py    (terminal 1)
#   ADMIN_LOGIN=admin ADMIN_PASSWORD=admin-password bash curl_requests.sh     (terminal 2)
#
# Each request states the HTTP status it expects. Exit status: 0 all passed, 1 some failed,
# 2 server or administrator account not available. Needs bash, curl, sed and grep.
# Test accounts get a unique suffix and everything created here is deleted at the end.

BASE_URL="${BASE_URL:-http://localhost:8080}"
ADMIN_LOGIN="${ADMIN_LOGIN:-admin}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-admin-password}"
ADMIN="$ADMIN_LOGIN:$ADMIN_PASSWORD"
RUN_ID="$(date +%s)"

passed=0
failed=0
last_status=""
last_body=""
who="anonymous"
auth=""
raw_header=""

if [[ -t 1 ]]; then
  GREEN=$'\e[32m'; RED=$'\e[31m'; CYAN=$'\e[36m'; RESET=$'\e[0m'
else
  GREEN=''; RED=''; CYAN=''; RESET=''
fi

section() {
  printf '\n%s=== %s ===%s\n' "$CYAN" "$1" "$RESET"
}

act_as() {
  who="$1"
  auth="${2:-}"
}

# call <name> <method> <path> <expected status> [json body] [must contain] [must not contain]
call() {
  local name="$1" method="$2" path="$3" expected="$4" body="${5:-}" contains="${6:-}" absent="${7:-}"
  local -a args=(-s -w $'\n%{http_code}' -X "$method" "$BASE_URL$path")
  [[ -n "$auth" ]] && args+=(-u "$auth")
  [[ -n "$raw_header" ]] && args+=(-H "$raw_header")
  [[ -n "$body" ]] && args+=(-H "Content-Type: application/json" -d "$body")

  local response
  response="$(curl "${args[@]}")"
  last_status="${response##*$'\n'}"
  last_body="${response%$'\n'*}"

  local ok=1
  [[ "$last_status" == "$expected" ]] || ok=0
  [[ -z "$contains" || "$last_body" == *"$contains"* ]] || ok=0
  [[ -z "$absent" || "$last_body" != *"$absent"* ]] || ok=0

  if (( ok )); then
    passed=$((passed + 1))
    printf '%s[PASS]%s (%s) %s\n' "$GREEN" "$RESET" "$who" "$name"
  else
    failed=$((failed + 1))
    printf '%s[FAIL]%s (%s) %s\n' "$RED" "$RESET" "$who" "$name"
  fi
  printf '       %s %s -> HTTP %s (expected %s)\n' "$method" "$path" "$last_status" "$expected"
  [[ -n "$contains" ]] && printf '       body must contain: %s\n' "$contains"
  [[ -n "$absent" ]] && printf '       body must not contain: %s\n' "$absent"
  if (( ${#last_body} > 200 )); then
    printf '       %s...\n' "${last_body:0:200}"
  else
    printf '       %s\n' "$last_body"
  fi
}

id_of_last() { sed -E 's/^\{"id":"([^"]+)".*/\1/' <<< "$last_body"; }
upper() { tr 'a-z' 'A-Z' <<< "$1"; }

register_body() { printf '{"login":"%s","password":"%s"}' "$1" "$2"; }
member_body() { printf '{"name":"%s","type":"%s"}' "$1" "$2"; }
member_for_body() { printf '{"name":"%s","type":"%s","owner_id":"%s"}' "$1" "$2" "$3"; }
owner_body() { printf '{"owner_id":"%s"}' "$1"; }
booking_body() { printf '{"member_id":"%s"}' "$1"; }
trainer_body() { printf '{"trainer_id":"%s"}' "$1"; }
class_body() { printf '{"name":"%s","max_capacity":%s,"trainer_id":"%s"}' "$1" "$2" "$3"; }
transfer_body() { printf '{"member_id":"%s","from_class_id":"%s","to_class_id":"%s"}' "$1" "$2" "$3"; }
reassign_body() { printf '{"to_user_id":"%s"}' "$1"; }

status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$BASE_URL/api/auth/me")"
if [[ "$status" != "401" ]]; then
  echo "The API at $BASE_URL is not ready (HTTP $status)." >&2
  echo "Start PostgreSQL ('docker compose up -d --wait') and the API with ADMIN_LOGIN and ADMIN_PASSWORD set." >&2
  exit 2
fi
status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -u "$ADMIN" "$BASE_URL/api/auth/me")"
if [[ "$status" != "200" ]]; then
  echo "The administrator $ADMIN_LOGIN cannot sign in (HTTP $status). Set ADMIN_LOGIN and ADMIN_PASSWORD" >&2
  echo "to the values the API was started with." >&2
  exit 2
fi

ALICE_LOGIN="alice$RUN_ID"; ALICE_PASS="alice-password-1"
BOB_LOGIN="bob$RUN_ID"; BOB_PASS="bob-password-1"
ALICE="$ALICE_LOGIN:$ALICE_PASS"
BOB="$BOB_LOGIN:$BOB_PASS"

# =====================================================================
section "ACCOUNTS - registration and sign-in"
# =====================================================================
act_as anonymous
call "Register alice" POST /api/auth/register 201 "$(register_body "$ALICE_LOGIN" "$ALICE_PASS")" '"role":"USER"' scrypt
ALICE_ID="$(id_of_last)"
call "Register bob" POST /api/auth/register 201 "$(register_body "$BOB_LOGIN" "$BOB_PASS")" '"role":"USER"'
BOB_ID="$(id_of_last)"
call "Same login again -> 409" POST /api/auth/register 409 "$(register_body "$ALICE_LOGIN" "$ALICE_PASS")" 'already taken'
call "Same login in capitals -> 409" POST /api/auth/register 409 "$(register_body "$(upper "$ALICE_LOGIN")" "$ALICE_PASS")" 'already taken'
call "Login too short -> 400" POST /api/auth/register 400 "$(register_body ab long-enough-password)" '"error"'
call "Login with a space -> 400" POST /api/auth/register 400 "$(register_body "has space" long-enough-password)" '"error"'
call "Login too long -> 400" POST /api/auth/register 400 "$(register_body "$(printf 'a%.0s' {1..40})" long-enough-password)" '"error"'
call "Password too short -> 400" POST /api/auth/register 400 "$(register_body "new$RUN_ID" short)" '"error"'
call "Missing password -> 400" POST /api/auth/register 400 '{"login":"someone"}' '"error"'

call "Sign in without credentials -> 401" GET /api/auth/me 401 '' 'Authentication is required'
act_as "alice, wrong password" "$ALICE_LOGIN:wrong-password-1"
call "Wrong password -> 401" GET /api/auth/me 401 '' 'Invalid login or password'
act_as "unknown login" "nobody$RUN_ID:whatever-password"
call "Unknown login gives the same answer -> 401" GET /api/auth/me 401 '' 'Invalid login or password'
act_as anonymous
raw_header="Authorization: Bearer abc"
call "Unsupported scheme -> 401" GET /api/auth/me 401 '' '"error"'
raw_header="Authorization: Basic !!!not-base64!!!"
call "Malformed Basic header -> 401" GET /api/auth/me 401 '' '"error"'
raw_header=""
act_as alice "$ALICE"
call "Who am I (alice)" GET /api/auth/me 200 '' "\"id\":\"$ALICE_ID\"" scrypt
act_as admin "$ADMIN"
call "Who am I (administrator)" GET /api/auth/me 200 '' '"role":"ADMIN"'
ADMIN_ID="$(id_of_last)"

# =====================================================================
section "ANONYMOUS ACCESS - every protected endpoint needs credentials"
# =====================================================================
act_as anonymous
for endpoint in "GET /api/members" "POST /api/members" "GET /api/classes" "POST /api/classes" \
  "GET /api/trainers" "POST /api/trainers" "POST /api/bookings/transfer" "GET /api/users" "DELETE /api/members/m-1"; do
  call "$endpoint -> 401" "${endpoint% *}" "${endpoint#* }" 401 '' 'Authentication is required'
done

# =====================================================================
section "CATALOG - administrators manage it"
# =====================================================================
act_as admin "$ADMIN"
call "Create trainer Anna" POST /api/trainers 201 '{"name":"Anna"}' '"name":"Anna"'
ANNA="$(id_of_last)"
call "Create trainer Boris" POST /api/trainers 201 '{"name":"Boris"}'
BORIS="$(id_of_last)"
call "Blank trainer name -> 400" POST /api/trainers 400 '{"name":"   "}' '"error"'
call "Rename trainer" PUT "/api/trainers/$BORIS" 200 '{"name":"Boris B."}' '"name":"Boris B."'
call "Empty trainer update -> 400" PUT "/api/trainers/$BORIS" 400 '{}' 'At least one field'
call "Update unknown trainer -> 404" PUT /api/trainers/t-doesnotexist 404 '{"name":"X"}' '"error"'
call "Create class Yoga with a trainer" POST /api/classes 201 "$(class_body Yoga 5 "$ANNA")" "\"trainer_id\":\"$ANNA\""
YOGA="$(id_of_last)"
call "Create class Boxing without a trainer (capacity 1)" POST /api/classes 201 '{"name":"Boxing","max_capacity":1}' '"trainer_id":null'
BOXING="$(id_of_last)"
call "Create class Pilates" POST /api/classes 201 '{"name":"Pilates","max_capacity":5}'
PILATES="$(id_of_last)"
call "Capacity 0 -> 400" POST /api/classes 400 '{"name":"Bad","max_capacity":0}' '"error"'
call "Capacity as a string -> 400" POST /api/classes 400 '{"name":"Bad","max_capacity":"5"}' '"error"'
call "Capacity above the database limit -> 400" POST /api/classes 400 '{"name":"Bad","max_capacity":99999999999}' '"error"'
call "Class with an unknown trainer -> 404" POST /api/classes 404 "$(class_body Ghost 5 t-doesnotexist)" '"error"'
call "Update only the name" PUT "/api/classes/$PILATES" 200 '{"name":"Pilates Plus"}' '"max_capacity":5'
call "Update only the capacity" PUT "/api/classes/$PILATES" 200 '{"max_capacity":8}' '"name":"Pilates Plus"'
call "Empty class update -> 400" PUT "/api/classes/$PILATES" 400 '{}' 'At least one field'
call "Update unknown class -> 404" PUT /api/classes/c-doesnotexist 404 '{"name":"X"}' '"error"'
call "Filter classes by min_capacity" GET "/api/classes?min_capacity=8" 200 '' "$PILATES" "$YOGA"
call "Filter classes by trainer" GET "/api/classes?trainer_id=$ANNA" 200 '' "$YOGA" "$BOXING"
call "Non-numeric min_capacity -> 400" GET "/api/classes?min_capacity=abc" 400 '' '"error"'
call "Invalid include value -> 400" GET "/api/classes?include=nope" 400 '' '"error"'
call "Get unknown class -> 404" GET /api/classes/c-doesnotexist 404 '' '"error"'

section "CATALOG - users can read it but not change it"
act_as alice "$ALICE"
call "List classes" GET /api/classes 200 '' "$YOGA"
call "Get a class" GET "/api/classes/$YOGA" 200 '' '"name":"Yoga"'
call "List trainers" GET /api/trainers 200 '' "$ANNA"
call "Get a trainer" GET "/api/trainers/$ANNA" 200 '' '"name":"Anna"'
call "Create a class -> 403" POST /api/classes 403 '{"name":"Hacked","max_capacity":5}' 'ADMIN role'
call "Update a class -> 403" PUT "/api/classes/$YOGA" 403 '{"name":"Hacked"}' 'ADMIN role'
call "Delete a class -> 403" DELETE "/api/classes/$YOGA" 403 '' 'ADMIN role'
call "Create a trainer -> 403" POST /api/trainers 403 '{"name":"Hacked"}' 'ADMIN role'
call "Update a trainer -> 403" PUT "/api/trainers/$ANNA" 403 '{"name":"Hacked"}' 'ADMIN role'
call "Delete a trainer -> 403" DELETE "/api/trainers/$ANNA" 403 '' 'ADMIN role'
call "Assign a trainer -> 403" PUT "/api/classes/$YOGA/trainer" 403 "$(trainer_body "$BORIS")" 'ADMIN role'
call "Remove a trainer -> 403" DELETE "/api/classes/$YOGA/trainer" 403 '' 'ADMIN role'
act_as admin "$ADMIN"
call "The denied requests changed nothing" GET "/api/classes/$YOGA" 200 '' "\"trainer_id\":\"$ANNA\""

# =====================================================================
section "MEMBERS - everyone works with their own"
# =====================================================================
act_as alice "$ALICE"
call "Alice creates member Vera" POST /api/members 201 "$(member_body Vera BASIC)" "\"owner_id\":\"$ALICE_ID\""
VERA="$(id_of_last)"
call "Invalid member type -> 400" POST /api/members 400 "$(member_body Bob GOLD)" '"error"'
call "Blank member name -> 400" POST /api/members 400 "$(member_body '   ' BASIC)" '"error"'
call "Member for another user -> 403" POST /api/members 403 "$(member_for_body Eve BASIC "$BOB_ID")" 'Only an administrator'
act_as bob "$BOB"
call "Bob creates member Sam" POST /api/members 201 "$(member_body Sam BASIC)" "\"owner_id\":\"$BOB_ID\""
SAM="$(id_of_last)"
call "Bob creates member Olga (PREMIUM)" POST /api/members 201 "$(member_body Olga premium)" '"type":"PREMIUM"'
OLGA="$(id_of_last)"

act_as alice "$ALICE"
call "Alice sees only her members" GET /api/members 200 '' "$VERA" "$SAM"
call "Filter by type" GET "/api/members?type=basic" 200 '' "$VERA" "$SAM"
call "Invalid type filter -> 400" GET "/api/members?type=gold" 400 '' '"error"'
call "Another user's members -> 403" GET "/api/members?owner_id=$BOB_ID" 403 '' '"error"'
call "Get own member" GET "/api/members/$VERA" 200 '' '"name":"Vera"'
call "Get another user's member -> 403" GET "/api/members/$SAM" 403 '' 'belongs to another user'
call "Get unknown member -> 404" GET /api/members/m-doesnotexist 404 '' '"error"'
call "Update only the name" PUT "/api/members/$VERA" 200 '{"name":"Vera S."}' '"type":"BASIC"'
call "Empty member update -> 400" PUT "/api/members/$VERA" 400 '{}' 'At least one field'
call "Invalid type in an update -> 400" PUT "/api/members/$VERA" 400 '{"type":"GOLD"}' '"error"'
call "Give a member away -> 403" PUT "/api/members/$VERA" 403 "$(owner_body "$BOB_ID")" 'Only an administrator'

act_as bob "$BOB"
call "Rename another user's member -> 403" PUT "/api/members/$VERA" 403 '{"name":"Hacked"}' 'belongs to another user'
call "Change its type -> 403" PUT "/api/members/$VERA" 403 '{"type":"PREMIUM"}' 'belongs to another user'
call "Take it over -> 403" PUT "/api/members/$VERA" 403 "$(owner_body "$BOB_ID")" 'belongs to another user'
call "Delete it -> 403" DELETE "/api/members/$VERA" 403 '' 'belongs to another user'
act_as alice "$ALICE"
call "The denied requests changed nothing" GET "/api/members/$VERA" 200 '' '"name":"Vera S."'

act_as admin "$ADMIN"
call "Administrator sees every member" GET /api/members 200 '' "$SAM"
call "Administrator filters by owner" GET "/api/members?owner_id=$BOB_ID" 200 '' "$SAM" "$VERA"
call "Administrator reads any member" GET "/api/members/$VERA" 200 '' "$VERA"
call "Administrator creates a member for bob" POST /api/members 201 "$(member_for_body Carol BASIC "$BOB_ID")" "\"owner_id\":\"$BOB_ID\""
CAROL="$(id_of_last)"
call "Unknown owner -> 404" POST /api/members 404 "$(member_for_body Dan BASIC u-doesnotexist)" '"error"'
call "Administrator gives a member to another user" PUT "/api/members/$CAROL" 200 "$(owner_body "$ALICE_ID")" "\"owner_id\":\"$ALICE_ID\""
call "Administrator deletes any member" DELETE "/api/members/$CAROL" 200 '' 'deleted'

# =====================================================================
section "BOOKINGS - rules and ownership"
# =====================================================================
act_as alice "$ALICE"
call "Book Vera into Yoga" POST "/api/classes/$YOGA/bookings" 201 "$(booking_body "$VERA")" '"enrolled":1'
call "Double booking -> 409" POST "/api/classes/$YOGA/bookings" 409 "$(booking_body "$VERA")" 'already booked'
call "BASIC member over the limit -> 409" POST "/api/classes/$BOXING/bookings" 409 "$(booking_body "$VERA")" 'booking limit'
act_as bob "$BOB"
call "Booking another user's member -> 403" POST "/api/classes/$BOXING/bookings" 403 "$(booking_body "$VERA")" 'belongs to another user'
call "Book Olga into Boxing" POST "/api/classes/$BOXING/bookings" 201 "$(booking_body "$OLGA")" '"enrolled":1'
call "Book into a full class -> 409" POST "/api/classes/$BOXING/bookings" 409 "$(booking_body "$SAM")" 'is full'
call "Book Sam into Yoga" POST "/api/classes/$YOGA/bookings" 201 "$(booking_body "$SAM")" '"enrolled":2'
call "Book Olga into Yoga" POST "/api/classes/$YOGA/bookings" 201 "$(booking_body "$OLGA")" '"enrolled":3'
call "Unknown member -> 404" POST "/api/classes/$YOGA/bookings" 404 '{"member_id":"m-doesnotexist"}' '"error"'
call "Unknown class -> 404" POST /api/classes/c-doesnotexist/bookings 404 "$(booking_body "$SAM")" '"error"'
call "Missing member_id -> 400" POST "/api/classes/$YOGA/bookings" 400 '{}' '"error"'
call "Downgrade over the new limit -> 409" PUT "/api/members/$OLGA" 409 '{"type":"BASIC"}' 'exceeds the new limit'
call "Transfer to a class the member already attends -> 409" POST /api/bookings/transfer 409 "$(transfer_body "$OLGA" "$BOXING" "$YOGA")" 'already booked'
act_as admin "$ADMIN"
call "Lower capacity below enrollment -> 409" PUT "/api/classes/$YOGA" 409 '{"max_capacity":1}' 'Cannot lower capacity'
act_as bob "$BOB"
call "Cancel Olga's Yoga booking" DELETE "/api/classes/$YOGA/bookings/$OLGA" 200 '' '"enrolled":2'
call "Downgrade at exactly the new limit" PUT "/api/members/$OLGA" 200 '{"type":"BASIC"}' '"type":"BASIC"'
call "Cancel again (not enrolled) -> 409" DELETE "/api/classes/$YOGA/bookings/$OLGA" 409 '' 'not enrolled'
call "Cancel for an unknown member -> 404" DELETE "/api/classes/$YOGA/bookings/m-doesnotexist" 404 '' '"error"'
call "Cancel in an unknown class -> 404" DELETE "/api/classes/c-doesnotexist/bookings/$OLGA" 404 '' '"error"'

section "BOOKINGS - class list with trainer and members"
act_as alice "$ALICE"
call "Alice sees her members only" GET "/api/classes?include=details" 200 '' "\"trainer\":{\"id\":\"$ANNA\"" "$SAM"
call "...including her own member" GET "/api/classes?include=details" 200 '' "$VERA" "$OLGA"
act_as admin "$ADMIN"
call "Administrator sees every member" GET "/api/classes?include=details" 200 '' "$OLGA"
call "...and the enrolled count is the same for everyone" GET "/api/classes/$YOGA" 200 '' '"enrolled":2'

# =====================================================================
section "TRANSFER - changes two classes in one transaction"
# =====================================================================
act_as alice "$ALICE"
call "Transfer Vera from Yoga to Pilates" POST /api/bookings/transfer 200 "$(transfer_body "$VERA" "$YOGA" "$PILATES")" '"to_class"'
call "Into a full class -> 409" POST /api/bookings/transfer 409 "$(transfer_body "$VERA" "$PILATES" "$BOXING")" 'is full'
call "...and nothing changed" GET "/api/classes/$PILATES" 200 '' '"enrolled":1'
call "From a class the member is not in -> 409" POST /api/bookings/transfer 409 "$(transfer_body "$VERA" "$YOGA" "$PILATES")" 'not enrolled'
call "To the same class -> 400" POST /api/bookings/transfer 400 "$(transfer_body "$VERA" "$PILATES" "$PILATES")" 'different classes'
call "To an unknown class -> 404" POST /api/bookings/transfer 404 "$(transfer_body "$VERA" "$PILATES" c-doesnotexist)" '"error"'
call "With a missing field -> 400" POST /api/bookings/transfer 400 "{\"member_id\":\"$VERA\",\"from_class_id\":\"$PILATES\"}" '"error"'
act_as bob "$BOB"
call "Transfer of another user's member -> 403" POST /api/bookings/transfer 403 "$(transfer_body "$VERA" "$PILATES" "$YOGA")" 'belongs to another user'
act_as admin "$ADMIN"
call "...nothing changed" GET "/api/classes/$PILATES" 200 '' '"enrolled":1'
call "Administrator transfers any member" POST /api/bookings/transfer 200 "$(transfer_body "$VERA" "$PILATES" "$YOGA")" '"to_class"'

# =====================================================================
section "TRAINER OF A CLASS"
# =====================================================================
call "Assign a trainer" PUT "/api/classes/$PILATES/trainer" 200 "$(trainer_body "$BORIS")" "\"trainer_id\":\"$BORIS\""
call "Assign an unknown trainer -> 404" PUT "/api/classes/$PILATES/trainer" 404 "$(trainer_body t-doesnotexist)" '"error"'
call "Assign to an unknown class -> 404" PUT /api/classes/c-doesnotexist/trainer 404 "$(trainer_body "$BORIS")" '"error"'
call "Assign without trainer_id -> 400" PUT "/api/classes/$PILATES/trainer" 400 '{}' '"error"'
call "Delete a trainer who still has classes -> 409" DELETE "/api/trainers/$ANNA" 409 '' 'Cannot delete trainer'
call "Remove the trainer" DELETE "/api/classes/$PILATES/trainer" 200 '' '"trainer_id":null'
call "Remove again (none assigned) -> 409" DELETE "/api/classes/$PILATES/trainer" 409 '' 'no trainer'
call "Delete a trainer without classes" DELETE "/api/trainers/$BORIS" 200 '' 'deleted'
call "Deleted trainer is gone -> 404" GET "/api/trainers/$BORIS" 404 '' '"error"'
call "Delete unknown trainer -> 404" DELETE /api/trainers/t-doesnotexist 404 '' '"error"'

section "BOOKINGS - cancelling"
act_as bob "$BOB"
call "Cancel another user's booking -> 403" DELETE "/api/classes/$YOGA/bookings/$VERA" 403 '' 'belongs to another user'
act_as alice "$ALICE"
call "Cancel own booking" DELETE "/api/classes/$YOGA/bookings/$VERA" 200 '' '"enrolled":1'

# =====================================================================
section "USERS - administration"
# =====================================================================
act_as alice "$ALICE"
call "List users -> 403" GET /api/users 403 '' 'ADMIN role'
call "Get a user -> 403" GET "/api/users/$BOB_ID" 403 '' 'ADMIN role'
call "Change a role -> 403" PUT "/api/users/$ALICE_ID/role" 403 '{"role":"ADMIN"}' 'ADMIN role'
call "Delete a user -> 403" DELETE "/api/users/$BOB_ID" 403 '' 'ADMIN role'
call "Reassign members -> 403" POST "/api/users/$BOB_ID/reassign-members" 403 "$(reassign_body "$ALICE_ID")" 'ADMIN role'

act_as admin "$ADMIN"
call "List users without secrets" GET /api/users 200 '' "$ALICE_LOGIN" scrypt
admin_count="$(grep -o '"role":"ADMIN"' <<< "$last_body" | wc -l)"
if (( admin_count == 1 )); then
  call "The last administrator cannot be demoted -> 409" PUT "/api/users/$ADMIN_ID/role" 409 '{"role":"USER"}' 'last administrator'
  call "The last administrator cannot be deleted -> 409" DELETE "/api/users/$ADMIN_ID" 409 '' 'last administrator'
else
  printf 'skipped: this database has %s administrators, the last-administrator checks need exactly one\n' "$admin_count"
fi
call "Get a user" GET "/api/users/$ALICE_ID" 200 '' "\"login\":\"$ALICE_LOGIN\""
call "Get an unknown user -> 404" GET /api/users/u-doesnotexist 404 '' '"error"'
call "Unknown role -> 400" PUT "/api/users/$ALICE_ID/role" 400 '{"role":"SUPERUSER"}' '"error"'
call "Promote alice" PUT "/api/users/$ALICE_ID/role" 200 '{"role":"admin"}' '"role":"ADMIN"'
act_as alice "$ALICE"
call "The new rights work at once" POST /api/classes 201 '{"name":"Temporary","max_capacity":3}' '"name":"Temporary"'
TEMPORARY="$(id_of_last)"
act_as admin "$ADMIN"
call "Demote alice" PUT "/api/users/$ALICE_ID/role" 200 '{"role":"USER"}' '"role":"USER"'
act_as alice "$ALICE"
call "...and the rights are gone at once -> 403" POST /api/classes 403 '{"name":"Again","max_capacity":3}' 'ADMIN role'
act_as admin "$ADMIN"
call "Delete the temporary class" DELETE "/api/classes/$TEMPORARY" 200 '' 'deleted'
call "A user who owns members cannot be deleted -> 409" DELETE "/api/users/$ALICE_ID" 409 '' 'owns 1 member'
call "Reassign to the same user -> 400" POST "/api/users/$ALICE_ID/reassign-members" 400 "$(reassign_body "$ALICE_ID")" 'different'
call "Reassign to an unknown user -> 404" POST "/api/users/$ALICE_ID/reassign-members" 404 "$(reassign_body u-doesnotexist)" '"error"'
call "Reassign alice's members to bob" POST "/api/users/$ALICE_ID/reassign-members" 200 "$(reassign_body "$BOB_ID")" '"moved":1'
call "Delete alice" DELETE "/api/users/$ALICE_ID" 200 '' 'deleted'
call "Delete an unknown user -> 404" DELETE /api/users/u-doesnotexist 404 '' '"error"'
act_as "alice (deleted)" "$ALICE"
call "A deleted account cannot sign in -> 401" GET /api/auth/me 401 '' 'Invalid login or password'
act_as bob "$BOB"
call "Bob now owns Vera" GET /api/members 200 '' "$VERA"

# =====================================================================
section "ROUTING errors"
# =====================================================================
act_as admin "$ADMIN"
call "Unknown URL -> 404" GET /api/nope 404 '' '"error"'
call "Wrong HTTP method -> 405" DELETE /api/members 405 '' '"error"'

# =====================================================================
section "CLEANUP"
# =====================================================================
call "Delete Vera" DELETE "/api/members/$VERA" 200
call "Delete Sam" DELETE "/api/members/$SAM" 200
call "Delete Olga" DELETE "/api/members/$OLGA" 200
call "Delete class Yoga" DELETE "/api/classes/$YOGA" 200
call "Delete class Boxing" DELETE "/api/classes/$BOXING" 200
call "Delete class Pilates" DELETE "/api/classes/$PILATES" 200
call "Delete trainer Anna" DELETE "/api/trainers/$ANNA" 200
call "Delete bob" DELETE "/api/users/$BOB_ID" 200

echo
if (( failed == 0 )); then
  printf '%sResult: %d passed, 0 failed%s\n' "$GREEN" "$passed" "$RESET"
  exit 0
fi
printf '%sResult: %d passed, %d failed%s\n' "$RED" "$passed" "$failed" "$RESET"
exit 1
