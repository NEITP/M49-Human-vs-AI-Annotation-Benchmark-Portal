# Security Policy

## Supported Versions

| Branch | Supported |
| :--- | :---: |
| `main` (latest) | Yes |
| Older snapshots | No |

## Reporting a Vulnerability

Please report vulnerabilities privately via **GitHub Security Advisories** (Repository → Security → *Report a vulnerability*) or directly to `@NEITP`.

Do **not** disclose credentials, session cookies, or unpatched vulnerabilities in public issues.

## Remediation SLA (Target)

| Severity (CVSS v3.1) | Acknowledgement | Target Fix |
| :--- | :--- | :--- |
| Critical (9.0–10.0) | 24 hours | 72 hours |
| High (7.0–8.9) | 48 hours | 7 days |
| Medium (4.0–6.9) | 5 business days | 30 days |
| Low (0.1–3.9) | Next cycle | Maintenance release |

## Reference Standards

Aligned with **NIST SP 800-218 (SSDF v1.1)**, **OWASP ASVS v5.0.0**, **OWASP Top 10 CI/CD Security Risks**, **SLSA v1.2** (Build L2 attestation via `actions/attest-build-provenance`), **ISO/IEC 5962:2026 (SPDX 3.0.1)**, and **ECMA-424 2nd edition (12/2025, CycloneDX)**.
