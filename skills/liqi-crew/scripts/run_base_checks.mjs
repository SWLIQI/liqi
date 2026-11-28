import { spawn } from 'node:child_process';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const child = spawn('bash', ['scripts/run_all_checks.sh', '--full'], {
  cwd: join(root, 'base'),
  env: { ...process.env, LIQI_PACKAGE_CHECK: '1' },
  stdio: 'inherit',
});

child.on('error', error => {
  console.error(`无法启动 bash：${error.message}`);
  process.exit(2);
});
child.on('exit', code => process.exit(code ?? 1));
