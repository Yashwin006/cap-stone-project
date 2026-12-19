"""Helix ticket service (Capstone 02). Learners do not modify this file.

Run modes:
  uvicorn main:app --host 0.0.0.0 --port 8080      # API
  python main.py export                              # one-off export job (for schedulers)
"""
import json
import os
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import Header, Request
from fastapi.responses import JSONResponse

from platform_lib import Storage, StorageError, create_app, log, now_iso, seeded_random

SLA_HOURS = {"P1": int(os.getenv("SLA_P1_HOURS", "4")), "P2": int(os.getenv("SLA_P2_HOURS", "8")),
             "P3": int(os.getenv("SLA_P3_HOURS", "72"))}
CATEGORIES = {"laptop", "access", "network", "software", "other"}
TRANSITIONS = {"NEW": {"IN_PROGRESS"}, "IN_PROGRESS": {"RESOLVED", "NEW"}, "RESOLVED": {"CLOSED", "IN_PROGRESS"}, "CLOSED": set()}
TICKETS: dict[str, dict] = {}
LOCK = threading.Lock()


def _utc():
    return datetime.now(timezone.utc)


def _seed():
    r = seeded_random()
    for i in range(20):
        pri = r.choice(["P1", "P2", "P3"])
        created = _utc() - timedelta(hours=r.randint(1, 48))
        _store(f"T-{i + 1:05d}", f"emp{r.randint(100, 999)}", r.choice(sorted(CATEGORIES)), pri, "Seeded ticket", created,
               r.choice(["NEW", "IN_PROGRESS", "RESOLVED"]))


def _store(tid, requester, category, priority, description, created, status="NEW"):
    TICKETS[tid] = {"ticketId": tid, "requester": requester, "category": category, "priority": priority,
                    "description": description, "status": status, "assigneeGroup": f"desk-{category}",
                    "createdAt": created.isoformat(), "slaDueAt": (created + timedelta(hours=SLA_HOURS[priority])).isoformat(),
                    "history": [{"from": None, "to": status, "at": created.isoformat()}]}


def sla_at_risk():
    soon = _utc() + timedelta(hours=1)
    return sum(1 for t in TICKETS.values() if t["status"] in ("NEW", "IN_PROGRESS")
               and datetime.fromisoformat(t["slaDueAt"]) <= soon)


def _metrics_loop():
    while True:
        time.sleep(int(os.getenv("METRIC_INTERVAL_SECONDS", "60")))
        val = sla_at_risk()
        if os.getenv("METRICS_FORMAT", "log") == "emf":
            # CloudWatch Embedded Metric Format: becomes a real metric when shipped via awslogs
            print(json.dumps({"_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{
                "Namespace": "ServiceDesk", "Dimensions": [["Service"]], "Metrics": [{"Name": "sla_at_risk", "Unit": "Count"}]}]},
                "Service": "helix-tickets", "sla_at_risk": val}), flush=True)
        log(event="metric", metric="sla_at_risk", sla_at_risk=val, open_tickets=len(TICKETS))


def export_tickets():
    target = os.getenv("EXPORT_TARGET", "file:///tmp/helix-export")
    st = Storage(target, os.getenv("KMS_KEY_ID"))
    rows = [{k: v for k, v in t.items() if k not in ("description", "history")} for t in TICKETS.values()]
    key = f"exports/{_utc():%Y-%m-%d}.json"
    st.put(key, json.dumps(rows, indent=1).encode(), "application/json")
    log(event="export_written", target=target, key=key, rows=len(rows))
    return key, len(rows)


_seed()
app = create_app("helix-tickets")
threading.Thread(target=_metrics_loop, daemon=True).start()


@app.post("/tickets")
async def create_ticket(request: Request, x_backdate_minutes: int | None = Header(default=None)):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"code": "INVALID_JSON"}, status_code=400)
    if len(json.dumps(body)) > 16_384:
        return JSONResponse({"code": "PAYLOAD_TOO_LARGE"}, status_code=413)
    errors = {}
    if body.get("category") not in CATEGORIES:
        errors["category"] = f"one of {sorted(CATEGORIES)}"
    if body.get("priority") not in SLA_HOURS:
        errors["priority"] = "P1, P2 or P3"
    if not body.get("description"):
        errors["description"] = "required"
    if errors:
        return JSONResponse({"code": "VALIDATION_FAILED", "fields": errors}, status_code=422)
    created = _utc()
    if x_backdate_minutes and os.getenv("ALLOW_BACKDATE", "true") == "true":
        created -= timedelta(minutes=min(x_backdate_minutes, 60 * 24 * 7))
    with LOCK:
        tid = f"T-{len(TICKETS) + 1:05d}"
        _store(tid, body.get("requester", "anonymous"), body["category"], body["priority"], body["description"][:2000], created)
    request.state.log_extra = {"ticket_id": tid, "priority": body["priority"]}
    t = TICKETS[tid]
    return JSONResponse({k: v for k, v in t.items() if k != "history"}, status_code=201)


@app.get("/tickets/{tid}")
def get_ticket(tid: str, request: Request):
    t = TICKETS.get(tid)
    request.state.log_extra = {"ticket_id": tid}
    if not t:
        return JSONResponse({"code": "NOT_FOUND"}, status_code=404)
    mins = int((datetime.fromisoformat(t["slaDueAt"]) - _utc()).total_seconds() // 60)
    return {**t, "minutesToBreach": mins}


@app.patch("/tickets/{tid}/status")
async def transition(tid: str, request: Request):
    request.state.log_extra = {"ticket_id": tid}
    t = TICKETS.get(tid)
    if not t:
        return JSONResponse({"code": "NOT_FOUND"}, status_code=404)
    body = await request.json()
    new = body.get("status")
    if new not in TRANSITIONS.get(t["status"], set()):
        return JSONResponse({"code": "INVALID_TRANSITION", "from": t["status"], "to": new}, status_code=409)
    t["history"].append({"from": t["status"], "to": new, "at": now_iso()})
    t["status"] = new
    return {k: v for k, v in t.items() if k != "history"}


@app.post("/admin/export")
def run_export(request: Request):
    if request.client and request.client.host not in ("127.0.0.1", "::1"):
        return JSONResponse({"code": "LOCAL_ONLY"}, status_code=403)
    try:
        key, n = export_tickets()
        return {"key": key, "rows": n}
    except StorageError as ex:
        log("ERROR", event="export_failed", detail=str(ex))
        return JSONResponse({"code": "EXPORT_FAILED"}, status_code=503)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "export":
    export_tickets()
