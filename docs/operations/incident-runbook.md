# Incident Response Runbook — AnnotaBench (M49)

**References:** NIST SP 800-61 Rev. 3, NIST CSF 2.0, ISO 22301:2019.

- **SEV1:** Confirmed unauthorized access to ground truth/session cookies or mass artifact corruption.
- **SEV2:** Portal down or SHA-256 provenance mismatch (`TAMPERED`) detected on Final run.
- **SEV3:** ClickHouse telemetry sync delay or degraded performance.
- **SEV4:** Minor UI/documentation issue.

## Quick Verification & Rollback
```bash
python -m pytest -q
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/metrics
```
Rollback by reverting the PR on `main` or redeploying the previous immutable Docker image digest. Maintain 3-2-1 encrypted backups of `artifacts/` (runs, references, audits).
