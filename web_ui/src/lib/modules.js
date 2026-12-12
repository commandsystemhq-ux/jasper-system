/**
 * modules.js — Registry of the 8 JASPER orbital modules.
 *
 * PATTERN: "Registry as data". The Router, the orbital ring and the sidebar all
 * read from this ONE array. To add a module you edit only this file — never
 * hand-write the same list in three places.
 *
 * `ready: true`  → a real page exists (Priority A).
 * `ready: false` → rendered by <ModulePlaceholder/> until built (Priority B).
 */
export const MODULES = [
  { id: 'workshop', path: '/workshop', label: 'Hologram Workshop', short: 'HOLO', icon: '◈', ready: true,
    blurb: '3D engine: rotate, zoom, disassemble, X-Ray, repaint.' },
  { id: 'memory', path: '/memory', label: 'Memory Vault', short: 'MEM', icon: '▤', ready: true,
    blurb: 'Timeline of successes, failures, lessons and ideas.' },
  { id: 'security', path: '/security', label: 'Security Matrix', short: 'SEC', icon: '⛨', ready: true,
    blurb: '7-layer shield, tenant isolation, threat scanner.' },
  { id: 'swarm', path: '/swarm', label: 'Swarm Control', short: 'SWM', icon: '⌬', ready: false,
    blurb: 'Multi-agent orchestration (jasper_core/swarm.py).' },
  { id: 'engineering', path: '/engineering', label: 'Engineering Lab', short: 'ENG', icon: '⚙', ready: false,
    blurb: 'CAD, FEA and crash simulations.' },
  { id: 'night-shift', path: '/night-shift', label: 'Night Shift', short: 'NGT', icon: '☾', ready: false,
    blurb: 'Autonomous overnight audits and self-upgrades.' },
  { id: 'voice', path: '/voice', label: 'Voice Engine', short: 'VOX', icon: '♫', ready: false,
    blurb: 'Voice auth and conversation interface.' },
  { id: 'skills', path: '/skills', label: 'Skill Forge', short: 'SKL', icon: '✦', ready: false,
    blurb: 'Dynamic tools and learned skills registry.' },
];

export const getModule = (id) => MODULES.find((m) => m.id === id);
