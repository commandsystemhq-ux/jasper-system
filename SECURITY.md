# JASPER Security & Trust Constitution

## 1. Immutable Security Invariants
- Tenant Isolation: Every multi-tenant DB query MUST enforce `organization_id` / `branch_id`.
- Safe Writes & Integrity: Atomic transactions only; prevent race conditions and negative stock/balances.
- Secrets Hygiene: Zero hardcoded tokens, passwords, or private keys in code or logs.
- Idempotency: All payment/webhook handlers must be idempotent.

## 2. Truth Pyramid
- Saying "I don't know / لم أتحقق بعد" is a VICTORY — never guess.
- Code claims require verified execution (`pytest` / `ruff` / `bandit`).

## 3. Iron Gates (Human CEO Approval Required)
Blocked without Youssef's explicit approval:
- Destructive commands (`rm -rf`, `DROP TABLE`, `git push --force`)
- External payments, real-user emails/messages, or modifying `tests_security/`
