// Compile the TSX regression check with Vite's existing esbuild toolchain.
import { build } from 'esbuild';
import { spawnSync } from 'node:child_process';

const result = await build({
  entryPoints: ['tests/answer-markdown.test.tsx'], bundle: true, write: false,
  platform: 'node', format: 'cjs', jsx: 'automatic', logLevel: 'warning',
});
const test = spawnSync(process.execPath, ['--input-type=commonjs'], {
  input: result.outputFiles[0].text, encoding: 'utf8', maxBuffer: 10 * 1024 * 1024,
});
process.stdout.write(test.stdout || '');
process.stderr.write(test.stderr || '');
if (test.error) throw test.error;
process.exitCode = test.status ?? 1;
