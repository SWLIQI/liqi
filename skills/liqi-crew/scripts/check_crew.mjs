import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const errors = [];
const expectedAgents = [
  'liqi-crew-team-lead',
  'liqi-narrative',
  'liqi-asset',
  'liqi-storyboard',
  'liqi-feed',
  'liqi-audio',
  'liqi-qc',
];

function read(rel) {
  return readFileSync(join(root, rel), 'utf8');
}

function frontmatter(text) {
  const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  return m ? m[1] : '';
}

const crew = read('SKILL.md');
const crewFm = frontmatter(crew);
const base = read('base/SKILL.md');
const baseFm = frontmatter(base);
const crewVersion = crewFm.match(/^version:\s*["']?([^"'\r\n]+)/m)?.[1];
const baseVersion = crewFm.match(/^base_version:\s*["']?([^"'\r\n]+)/m)?.[1];
const bundledVersion = baseFm.match(/^version:\s*["']?([^"'\r\n]+)/m)?.[1];
const crewName = crewFm.match(/^name:\s*["']?([^"'\r\n]+)/m)?.[1];
const baseName = baseFm.match(/^name:\s*["']?([^"'\r\n]+)/m)?.[1];

if (crewName !== 'liqi-crew') errors.push(`crew name = ${crewName}`);
if (crewVersion !== '1.6.1') errors.push(`crew version = ${crewVersion}`);
if (baseName !== 'liqi-video-forge') errors.push(`base name = ${baseName}`);
if (!baseVersion || bundledVersion !== baseVersion) errors.push(`base_version ${baseVersion} != bundled ${bundledVersion}`);

for (const dir of ['base/references', 'base/scripts', 'base/examples', 'base/fixtures', 'base/release']) {
  if (!existsSync(join(root, dir))) errors.push(`missing ${dir}`);
}
for (const rel of ['agents', 'avatars', 'scripts/check_crew.mjs', 'scripts/run_base_checks.mjs', 'README.md', 'LICENSE']) {
  if (!existsSync(join(root, rel))) errors.push(`missing ${rel}`);
}
for (const rel of ['crew', 'references', '.codebuddy-plugin']) {
  if (existsSync(join(root, rel))) errors.push(`standalone crew must not contain ${rel}`);
}

const agentFiles = readdirSync(join(root, 'agents')).filter(f => f.endsWith('.md'));
if (agentFiles.length !== expectedAgents.length) errors.push(`agent count ${agentFiles.length} != 7`);
for (const name of expectedAgents) {
  const rel = `agents/${name}.md`;
  if (!existsSync(join(root, rel))) {
    errors.push(`missing ${rel}`);
    continue;
  }
  const text = read(rel);
  const fm = frontmatter(text);
  const declared = fm.match(/^name:\s*["']?([^"'\r\n]+)/m)?.[1];
  if (declared !== name) errors.push(`${rel} name = ${declared}`);
  if (!text.includes('base/')) errors.push(`${rel} does not point to base/`);
  if (text.includes('skills/liqi-crew-orchestrator')) errors.push(`${rel} keeps obsolete nested path`);
  if (!crew.includes(`\`${name}\``)) errors.push(`crew SKILL does not register ${name}`);
  const avatar = join(root, 'avatars', `${name}.png`);
  if (!existsSync(avatar)) errors.push(`missing avatar for ${name}`);
}

if (errors.length) {
  console.error(`liqi-crew package check: ${errors.length} ERROR`);
  for (const error of errors) console.error(`  ❌ ${error}`);
  process.exit(1);
}

console.log(`liqi-crew ${crewVersion} / base ${bundledVersion}: 7 agents, paths and package boundary OK`);
