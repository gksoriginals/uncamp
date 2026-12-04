// Compile source, then remove emitted JavaScript whose owning TypeScript source
// was removed. This only edits generated code in dist/, so obsolete test/module
// outputs cannot survive a source rewrite and enter the next test run or package.
import { execFileSync } from 'node:child_process';
import { readdir, access, unlink, chmod } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
execFileSync(process.execPath, [path.join(root, 'node_modules/typescript/bin/tsc'), '-p', path.join(root, 'tsconfig.json')], {stdio: 'inherit'});
async function prune(directory, relative = '') {
  for (const entry of await readdir(directory, {withFileTypes: true})) {
    const name = path.join(relative, entry.name), file = path.join(directory, entry.name);
    if (entry.isDirectory()) await prune(file, name);
    else if (entry.isFile() && name.endsWith('.js')) {
      try { await access(path.join(root, 'src', name.replace(/\.js$/, '.ts'))); }
      catch (error) { if (error.code !== 'ENOENT') throw error; await unlink(file); }
    }
  }
}
await prune(path.join(root, 'dist'));
await chmod(path.join(root, 'dist/cli.js'), 0o755);
