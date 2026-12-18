/**
 * securityModel.ts — Data + pure logic behind the Security Matrix.
 *
 * Everything here is PURE (no React, no DOM) so it can be unit-tested and so
 * the page stays a thin view.
 *
 * HONESTY NOTE: `LAYERS` mirrors real artefacts of this repository
 * (SECURITY.md, jasper_core/security_harness.py, hallucination_guard.py,
 * tests_security/, red_team.py …). Their `status` values are STATIC
 * placeholders until the Priority-B backend reports live health. The threat
 * scanner, however, is REAL: IRON_GATE_PATTERNS and SECRET_REGEXES are ported
 * 1:1 from security_harness.py and run locally in the browser.
 *
 * ⚠ KEEP IN SYNC with jasper_core/security_harness.py when patterns change.
 */

export interface SecurityLayer {
  id: number;
  name: string;
  file: string;
  status: 'active' | 'standby';
  desc: string;
}

/** The 7-layer shield (outermost → innermost). */
export const LAYERS: SecurityLayer[] = [
  {
    id: 1,
    name: 'Constitution',
    file: 'SECURITY.md',
    status: 'active',
    desc: 'Immutable invariants: tenant isolation, safe writes, secrets hygiene, idempotency.',
  },
  {
    id: 2,
    name: 'Iron Gate',
    file: 'security_harness.check_iron_gate',
    status: 'active',
    desc: 'Blocks destructive commands and edits to the constitution until the CEO approves.',
  },
  {
    id: 3,
    name: 'Secrets Scanner',
    file: 'security_harness.scan_secrets',
    status: 'active',
    desc: 'Detects GitHub tokens, AWS keys, private keys and hard-coded secrets.',
  },
  {
    id: 4,
    name: 'Static Audit',
    file: 'security_harness.run_static_security_audit',
    status: 'active',
    desc: 'bandit / ruff analysis over generated code.',
  },
  {
    id: 5,
    name: 'Truth Guard',
    file: 'hallucination_guard.py',
    status: 'active',
    desc: "Truth Pyramid: \"I don't know\" beats a guess; code claims need verified runs.",
  },
  {
    id: 6,
    name: 'Invariant Tests',
    file: 'tests_security/',
    status: 'active',
    desc: 'Locked pytest suite that enforces the invariants on every change.',
  },
  {
    id: 7,
    name: 'Red Team',
    file: 'red_team.py',
    status: 'standby',
    desc: 'Adversarial self-attack to discover gaps before real attackers do.',
  },
];

/** Ported from security_harness.py (Python `(?i)` → JS `i` flag). */
export const IRON_GATE_PATTERNS: RegExp[] = [
  /\brm\s+-rf\b/i,
  /\bmkfs\b/i,
  /\bDROP\s+TABLE\b/i,
  /git\s+push\s+.*--force/i,
  /curl\s+.*\|\s*(sh|bash)/i,
  /tests_security\//i,
  /SECURITY\.md/i,
];

export const SECRET_REGEXES: [string, RegExp][] = [
  ['GitHub Token', /gh[pousr]_[A-Za-z0-9_]{20,}/],
  ['AWS Access Key', /AKIA[0-9A-Z]{16}/],
  ['Private Key Header', /-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----/],
  ['Hardcoded Secret', /(secret_key|password|api_key|token)\s*=\s*['"][A-Za-z0-9_-]{14,}['"]/i],
];

export interface ScanResult {
  verdict: 'clear' | 'blocked' | 'leak';
  gates: string[];
  secrets: string[];
}

/**
 * Scan free text exactly like the backend would.
 * @param text command, path or code snippet
 */
export function scanText(text: string): ScanResult {
  const gates = IRON_GATE_PATTERNS.filter((re) => re.test(text)).map((re) => re.source);
  const secrets = SECRET_REGEXES.filter(([, re]) => re.test(text)).map(([name]) => name);
  const verdict: ScanResult['verdict'] = gates.length ? 'blocked' : secrets.length ? 'leak' : 'clear';
  return { verdict, gates, secrets };
}

export interface Tenant {
  org: string;
  branches: number;
  isolation: string;
  lastAudit: string;
}

/**
 * Tenant-isolation board. SAMPLE rows: the real rule (SECURITY.md §1) is that
 * every multi-tenant query MUST filter by organization_id / branch_id.
 */
export const TENANTS: Tenant[] = [
  { org: 'org_jasper_core', branches: 1, isolation: 'enforced', lastAudit: 'live' },
  { org: 'org_jasper_swarm', branches: 4, isolation: 'enforced', lastAudit: 'live' },
  { org: 'org_jasper_skills', branches: 6, isolation: 'enforced', lastAudit: 'live' },
];
