# Production Readiness Review (PRR) Checklist — AnnotaBench (M49)

| # | Area | Criterion | Status |
| :-: | :--- | :--- | :---: |
| 1 | Architecture | NFRs, ADRs & OpenAPI 3.1 drift test | PASS |
| 2 | SCM | Branch protection on `main` + `CODEOWNERS` + PR template | PASS |
| 3 | IaC | Terraform KMS/VPC/FlowLogs/OIDC/Budget (`infra/terraform/`) | PASS |
| 4 | Container | Non-root `Dockerfile` + `HEALTHCHECK` | PASS |
| 5 | CI/CD | SHA-pinned Actions, least-privilege `permissions` | PASS |
| 6 | Supply Chain | CycloneDX (ECMA-424) + SPDX (ISO 5962) SBOM on CI | PASS |
| 7 | Security | Gitleaks + CodeQL + Trivy FS/IaC/Image + `SECURITY.md` | PASS |
| 8 | Observability | Loopback Prometheus `/metrics` + `observability/` alerts | PASS |
| 9 | SRE | SLI/SLO + `benchmarks/` + k6 load test + Postmortem template | PASS |
| 10 | Compliance | Dependabot + fail-closed RBAC + 3-layer SHA-256 provenance | PASS |
