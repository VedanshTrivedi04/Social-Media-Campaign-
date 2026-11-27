import { execFileSync } from 'node:child_process';
import { existsSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');
const apiUrl = process.env.VITE_API_URL || 'http://localhost:8000';
const remoteSpecUrl = `${apiUrl.replace(/\/$/, '')}/openapi.json`;
const localSpecPath = path.join(rootDir, 'openapi.json');
const outPath = path.join(rootDir, 'src', 'api', 'schema.d.ts');

async function main() {
  let source = localSpecPath;
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2500);
    const res = await fetch(remoteSpecUrl, { signal: controller.signal });
    clearTimeout(timer);
    if (res.ok) {
      const json = await res.text();
      writeFileSync(localSpecPath, json, 'utf8');
      console.log(`Fetched OpenAPI schema from ${remoteSpecUrl}`);
    }
  } catch {
    if (!existsSync(localSpecPath)) {
      console.error(`Could not reach ${remoteSpecUrl} and ${localSpecPath} does not exist.`);
      process.exit(1);
    }
    console.log(`Backend not reachable at ${remoteSpecUrl}; using ${localSpecPath}`);
  }

  execFileSync('pnpm', ['exec', 'openapi-typescript', 'openapi.json', '-o', 'src/api/schema.d.ts'], {
    stdio: 'inherit',
    cwd: rootDir,
    shell: process.platform === 'win32',
  });
  console.log(`Generated ${outPath}`);
}

main();
