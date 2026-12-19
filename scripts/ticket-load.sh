#!/usr/bin/env bash
# Creates 50 tickets; 5 are P1 tickets back-dated so they are within 1 hour of SLA breach.
# Usage: ./scripts/ticket-load.sh BASE_URL
BASE="${1:?BASE_URL}"; BASE="${BASE%/}"; J='Content-Type: application/json'
cats=(laptop access network software other); pris=(P2 P3)
for i in $(seq 1 45); do
  c=${cats[$((i % 5))]}; p=${pris[$((i % 2))]}
  curl -s -o /dev/null -w "%{http_code} " -X POST -H "$J" -d "{\"category\":\"$c\",\"priority\":\"$p\",\"description\":\"load ticket $i\"}" "$BASE/tickets"
done
for i in $(seq 1 5); do
  curl -s -o /dev/null -w "%{http_code} " -X POST -H "$J" -H "X-Backdate-Minutes: 200" -d "{\"category\":\"access\",\"priority\":\"P1\",\"description\":\"urgent $i\"}" "$BASE/tickets"
done
echo; echo "Created 50 tickets (5 near breach). sla_at_risk should read >= 5 within METRIC_INTERVAL_SECONDS."
