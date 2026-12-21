// Fails the build if any mock code, worker script or sample data reached dist/.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const dir = process.argv[2] ?? 'dist';
const banned = ['mockServiceWorker', 'setupWorker', '(DEMO)'];
const walk = (d) => readdirSync(d).flatMap((n) => { const p = join(d, n); return statSync(p).isDirectory() ? walk(p) : [p]; });
let failed = false;
for (const f of walk(dir)) {
  const text = readFileSync(f, 'utf8');
  for (const b of banned) if (f.includes(b) || text.includes(b)) { console.error(`Mock code found in production build: ${f} (${b})`); failed = true; }
}
if (failed) process.exit(1);
console.log('Production build contains no mock code.');
