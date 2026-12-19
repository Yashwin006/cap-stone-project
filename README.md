# Capstone 02 starter kit — Helix ticket service

Capstone brief: **Capstone 02 – IT Service Desk** (PDF from your trainer).

> **You do not write or change application code.** Everything under `app/` is provided. You containerise it, deploy
> it to AWS and Azure, secure it, automate it, monitor it, break it on purpose, and tear it down.

## What the application does

Employees raise IT tickets; each gets an SLA due time from its priority. The app writes structured JSON logs (with ticket_id) and every METRIC_INTERVAL_SECONDS logs the business metric sla_at_risk (open tickets within 1 hour of breach). With METRICS_FORMAT=emf it also prints CloudWatch Embedded Metric Format, which CloudWatch turns into a real metric automatically.

## What's in this kit

| Path | What it is |
|---|---|
| `app/` | Application source: `main.py`, `platform_lib.py` (shared logging/secrets/storage helpers) |
| `requirements.txt` | Python dependencies (pinned) |
| `scripts/` | Smoke tests, scenario tests and k6 load scripts |
| `README.md` | This file |

You add: `Dockerfile`, `.dockerignore`, `infra/aws`, `infra/azure`, `.github/workflows/`, and the evidence folders listed in your brief.

## Run it locally first (no Docker)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
KIT=$PWD; cd app && METRIC_INTERVAL_SECONDS=10 GIT_SHA=local uvicorn main:app --host 0.0.0.0 --port 8080
# new terminal, from the kit root:
./scripts/smoke.sh http://localhost:8080
```

## How to run it in a container (what your Dockerfile must achieve)

- Python 3.12 base image; install `requirements.txt`; copy `app/` into the working directory.
- Start command: `uvicorn main:app --host 0.0.0.0 --port <PORT>` (use the port your trainer assigned).
- Run as a non-root user; add a `HEALTHCHECK` on the health path; pass `GIT_SHA` as a build argument → environment variable.
- Logs go to stdout as JSON — don't write log files.

## Settings (environment variables)

| Variable | Purpose | Default |
|---|---|---|
| `METRICS_FORMAT` | log (KQL-friendly log line) or emf (adds CloudWatch EMF line) | log |
| `METRIC_INTERVAL_SECONDS` | How often sla_at_risk is emitted | 60 |
| `EXPORT_TARGET` | Export destination: s3://bucket/prefix · blob://account/container/prefix · file:///path | file:///tmp/helix-export |
| `KMS_KEY_ID` | CMK used for S3 exports (SSE-KMS) | bucket default |
| `SLA_P1_HOURS / SLA_P2_HOURS / SLA_P3_HOURS` | SLA per priority (your trainer may assign different values) | 4 / 8 / 72 |
| `ALLOW_BACKDATE` | Allow X-Backdate-Minutes header (used by ticket-load.sh to create near-breach tickets) | true |
| `GIT_SHA` | Short commit SHA, reported by /version | unknown |
| `IMAGE_DIGEST` | Image digest you deployed (set by your pipeline), reported by /version | unknown |
| `CLOUD / REGION` | aws or azure / region name, reported by /version and in every log line | local |
| `LOG_FORMAT` | json (one JSON object per line on stdout) or text | json |
| `SEED` | Your learner seed from the trainer; makes your synthetic data unique | 1000 |
| `FAULT_RATE` | 0.0–1.0 share of API requests that return 500 (never /health or /version) | 0 |

## Endpoints you will test (not build)

| Endpoint | Behaviour |
|---|---|
| `GET /health · GET /version` | ops |
| `POST /tickets` | create; 201 with slaDueAt; 422 on bad fields |
| `GET /tickets/{id}` | status and minutesToBreach |
| `PATCH /tickets/{id}/status` | NEW→IN_PROGRESS→RESOLVED→CLOSED; 409 on invalid moves |
| `POST /admin/export` | localhost only; writes the nightly export (call via docker exec / ECS Exec, or run the container with command: python main.py export) |

Seed data: 20 seeded tickets T-00001…T-00020; new tickets continue the numbering.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/smoke.sh BASE_URL` | 9 functional checks |
| `scripts/ticket-load.sh BASE_URL` | 50 tickets, 5 near breach (sla_at_risk ≥ 5) |
| `scripts/load.js (k6)` | steady read load for the FAULT_RATE alert drill |

All shell scripts need `bash`, `curl` and `python3`. k6 scripts need [k6](https://k6.io). Run scripts from the kit root.

## Rules

- Never commit secrets, key files or `local-secrets/`. Run `gitleaks detect` before every push.
- Synthetic data only. Deploy only in your approved sandbox, regions and budget.
