# NFR, SLI/SLO & Error Budget — AnnotaBench (M49)

| Category | Target | Measurement |
| :--- | :--- | :--- |
| Availability | 99.9% (~43.2 min/30d budget) | `/health`, Prometheus `up` |
| API Latency (p95) | <= 250 ms under load | `benchmarks/k6/portal-load.js` |
| Provenance Integrity | 100% SHA-256 match | `/runs/{run_id}/verify` |
| Security Headers | `nosniff`, `DENY`, `no-referrer`, CSP | `pytest` + Chrome E2E |
| RPO / RTO | RPO: immutable per run/audit / RTO: < 10 min | 3-2-1 backup of `artifacts/` |
