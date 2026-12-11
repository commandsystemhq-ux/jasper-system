# JASPER Swarm — Health Check Tool (Spec)

## Goal
Build `swarm_monitor/health_check.py` + `swarm_monitor/test_health.py`: a professional
Python tool that audits the JASPER environment and emits a structured JSON report
with an overall status of `PASS` or `WARN`.

## Checks (each returns `{name, status, value, threshold, detail}`)
1. **disk** — free space on workspace volume. PASS if free > 10 GB, else WARN.
2. **memory** — RSS of current process (psutil). PASS if < 512 MB, else WARN.
3. **facts** — count of entries in `facts/` (JSON/MD files). PASS if >= 1, else WARN.
4. **lessons** — count of entries in `lessons/`. PASS if >= 1, else WARN.
5. **skills** — count of entries in `skills/`. PASS if >= 1, else WARN.
6. **workspace** — total file count in workspace root. PASS if 1..10000, else WARN.
7. **ollama** — HTTP `POST /api/generate` (model `llama3`, prompt "ping") to
   `http://localhost:11434`. PASS if 200 and latency < 3000 ms, else WARN.
   Graceful: if service down, status=WARN, detail="unreachable".

## Report Schema (JSON)
```json
{
  "timestamp": "ISO-8601",
  "overall": "PASS" | "WARN",
  "checks": [ { "name": "...", "status": "PASS|WARN", "value": ..., "threshold": ..., "detail": "..." } ]
}
```
`overall` = `WARN` if ANY check is WARN, else `PASS`.

## API
- `run_checks() -> dict` — executes all checks, returns report dict.
- `main()` — prints JSON to stdout; exit code 0 (PASS) or 1 (WARN).
- CLI: `python -m swarm_monitor.health_check [--json] [--pretty]`.

## Constraints
- Stdlib only + `psutil` (optional, fallback to `resource`/`os`).
- No network calls except the Ollama ping.
- Each check isolated: one failing check must not abort the run.
- Deterministic, idempotent, no side effects.

## Tests (`test_health.py`, pytest)
- `test_report_schema` — keys present, overall in {PASS, WARN}.
- `test_each_check_status` — every check has valid status.
- `test_ollama_unreachable_warn` — mock HTTP error → WARN, no exception.
- `test_overall_warn_on_any_warn` — inject a WARN → overall WARN.
- `test_disk_check` — value is numeric, threshold present.

## Files
```
swarm_monitor/
  __init__.py
  health_check.py
  test_health.py
```
