#!/usr/bin/env bash
# Usage: ./scripts/smoke.sh BASE_URL
DIR="$(cd "$(dirname "$0")" && pwd)"; source "$DIR/smoke_lib.sh"
J='Content-Type: application/json'
check "health"  200 "$BASE/health"
check "version" 200 "$BASE/version"; contains "version has git_sha" git_sha
check "create ticket" 201 -X POST -H "$J" -d '{"category":"laptop","priority":"P2","description":"Screen flickers","requester":"emp101"}' "$BASE/tickets"
contains "ticket has slaDueAt" slaDueAt
TID=$(grep -o '"ticketId":"[^"]*"' /tmp/smoke_body | cut -d'"' -f4)
check "get ticket" 200 "$BASE/tickets/$TID"
check "missing category rejected" 422 -X POST -H "$J" -d '{"priority":"P2","description":"x"}' "$BASE/tickets"
check "start work" 200 -X PATCH -H "$J" -d '{"status":"IN_PROGRESS"}' "$BASE/tickets/$TID/status"
check "resolve"    200 -X PATCH -H "$J" -d '{"status":"RESOLVED"}' "$BASE/tickets/$TID/status"
check "invalid transition" 409 -X PATCH -H "$J" -d '{"status":"NEW"}' "$BASE/tickets/$TID/status"
check "unknown ticket" 404 "$BASE/tickets/T-99999"
finish
