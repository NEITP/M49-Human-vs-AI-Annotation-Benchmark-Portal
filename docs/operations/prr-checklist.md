# Production Readiness Review (PRR) Checklist — AnnotaBench M49 (Playbook v1.1)

> **Go/No-Go Rules:** Criteria **#6 (OIDC)**, **#7 (Private network/TLS)**, **#14 (Secrets Vault)**, and **#22 (Tested Backup/Restore)** are blocking before any production traffic. Unmet non-blocking items require recorded risk acceptance by `@NEITP`.

| # | Area | Criterion | Owner | Evidence | Status |
| :-: | :--- | :--- | :--- | :--- | :---: |
| 1 | Architecture | NFRs, ADRs & OpenAPI 3.1 drift test | `@NEITP` | `docs/adr/0001-*.md`, `tests/test_openapi.py` | PASS |
| 2 | SCM | Branch protection on `main` + `CODEOWNERS` + PR template | `@NEITP` | GitHub API `protected=True`, `.github/CODEOWNERS` | PASS |
| 3 | IaC | Terraform KMS/VPC/FlowLogs/OIDC/Budget | `@NEITP` | `infra/terraform/` (Trivy scanned) | PASS |
| 4 | Container | Non-root `Dockerfile` pinned by `@sha256` digest + `HEALTHCHECK` | `@NEITP` | `Dockerfile` (`USER annotabench`, digest pin) | PASS |
| 5 | CI/CD | SHA-pinned Actions & least-privilege `permissions` | `@NEITP` | `.github/workflows/ci.yml`, `devsecops.yml` | PASS |
| 6 | Supply Chain | SBOM (ECMA-424 2nd ed. + ISO/IEC 5962:2026) & SLSA v1.2 Build L2 attestation | `@NEITP` | `actions/attest-build-provenance` in `devsecops.yml` | PASS |
| 7 | Security | Gitleaks + CodeQL + Trivy FS/IaC/Image + `SECURITY.md` | `@NEITP` | `.github/workflows/devsecops.yml` | PASS |
| 8 | Observability | Loopback Prometheus `/metrics` + `ErrorBudgetBurnFast` | `@NEITP` | `GET /metrics`, `observability/alerts.yml` | PASS |
| 9 | SRE | SLI/SLO + `benchmarks/` + k6 load test + Postmortem template | `@NEITP` | `docs/performance-benchmark.md`, `nfr-slo.md` | PASS |
| 10 | Compliance | Dependabot + fail-closed RBAC + 3-layer SHA-256 provenance | `@NEITP` | `.github/dependabot.yml`, `src/annotabench/api.py` | PASS |
