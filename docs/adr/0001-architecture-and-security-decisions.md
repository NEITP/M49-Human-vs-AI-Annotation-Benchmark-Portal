# ADR-0001: Fail-Closed RBAC, Immutable Reference Audits & SHA-256 Provenance

- **Status:** Accepted
- **Date:** 2026-12-26
- **Standards:** ISO/IEC/IEEE 32675:2022, OWASP ASVS v5.0.0, NIST SP 800-218

## Context
AnnotaBench evaluates Manual, AI-prelabel, and AI-assisted annotation benchmarks where silent tampering of ground truth or benchmark outputs invalidates research integrity.

## Decision
1. Enforce fail-closed RBAC (A1–A4 restricted allowlist; A5 full admin) with CSRF + CSP headers on every response.
2. Seal reference datasets and run outputs with 3-layer SHA-256 provenance verification.
3. Expose Prometheus `/metrics` strictly to direct loopback scrapers (`include_in_schema=False`) so external RBAC and OpenAPI contracts stay intact.

## Consequences
- Research artifacts are tamper-evident and auditable.
- External scraping requires routing through an authenticated proxy/collector.
