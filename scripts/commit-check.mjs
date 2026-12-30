#!/usr/bin/env node
// Commit kontrolü. Kaydedilecek sürümün geçici kopyasında çalışır, çalışma klasörüne dokunmaz.
//   node scripts/commit-check.mjs --install   bu kopyada commit kontrolünü açar
//   node scripts/commit-check.mjs --staged    kaydedilecek değişikliği denetler (hook bunu çalıştırır)
//   node scripts/commit-check.mjs --message <dosya>   commit mesajını denetler (hook bunu çalıştırır)
// Ayarlar: scripts/commit-check.json. Node.js 20+, ek paket gerekmez.

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const CONFIG = 'scripts/commit-check.json';
const MARK = 'ayhan-harness commit-check';
const ROOT_DOCS = /^(readme|agents|claude|changelog|design|product|contributing|security|code_of_conduct|license|licence|notice)(\.[a-z-]+)?\.md$/i;
const DOC_SLOTS = [/^docs\/architecture\.md$/, /^docs\/(product|operations)\/[^/]+\.md$/, /^docs\/work\/(current|roadmap)\.md$/];
const ANY_DEPTH = /(^|\/)(readme|agents|claude|skill|license|licence|notice)\.md$/i;
const TOOL_DIR = /^\.[^/]+\//;
const REPORT_NAME = /(summary|report|plan|notes?|review|handoff|status|progress|findings|ozet|özet|rapor|devir|durum)[^/]*\.mdx?$/i;
const CODE = /\.(c|cc|cpp|cs|css|dart|go|h|hpp|html|java|js|jsx|kt|kts|m|mjs|cjs|mm|php|py|rb|rs|scss|sh|sql|svelte|swift|ts|tsx|mts|cts|vue)$/i;

function git(args, opts = {}) {
  const r = spawnSync('git', args, { encoding: 'utf8', maxBuffer: 1 << 29, ...opts });
  if (r.error) throw r.error;
  if (r.status !== 0 && !opts.allowFail) throw new Error(`git ${args[0]}: ${r.stderr.trim()}`);
  return r;
}
const listZ = (args) => git(args).stdout.split('\0').filter(Boolean);

function globToRegExp(glob) {
  const body = glob.replace(/[.+^${}()|[\]\\]/g, '\\$&')
    .replace(/\*\*\//g, '\u0001').replace(/\*\*/g, '\u0002').replace(/\*/g, '[^/]*').replace(/\?/g, '[^/]')
    .replace(/\u0001/g, '(?:.*/)?').replace(/\u0002/g, '.*');
  return new RegExp(`^${body}$`);
}
const matcher = (globs = []) => {
  const list = globs.map(globToRegExp);
  return (p) => list.some((re) => re.test(p));
};

function readConfig() {
  const staged = git(['show', `:${CONFIG}`], { allowFail: true });
  if (staged.status !== 0) return {};
  try {
    return JSON.parse(staged.stdout);
  } catch (e) {
    throw new Error(`${CONFIG} okunamadı: ${e.message}`);
  }
}

// ---------- tek tek kontroller ----------

function checkSecrets() {
  const r = spawnSync('gitleaks', ['git', '--pre-commit', '--staged', '--redact', '--no-banner', '--verbose', '.'], { encoding: 'utf8' });
  if (r.error?.code === 'ENOENT') return ['Şifre taraması yapılamadı: gitleaks kurulu değil. Kurmak için: brew install gitleaks'];
  if (r.error) return [`Şifre taraması yapılamadı: ${r.error.message}`];
  if (r.status === 0) return [];
  const found = r.stdout.split('\n').filter((l) => /^(File|Line|RuleID):/.test(l)).join('  ');
  return [`Şifre veya gizli anahtar bulundu. ${found || r.stderr.trim()}`];
}

export function misplacedDocs(added, allow) {
  const allowed = matcher(allow);
  return added.filter((p) => {
    if (!/\.mdx?$/i.test(p) || allowed(p) || TOOL_DIR.test(p)) return false;
    if (DOC_SLOTS.some((re) => re.test(p)) || ANY_DEPTH.test(p)) return false;
    if (!p.includes('/')) return !ROOT_DOCS.test(p);
    // Uygulama klasörlerindeki içerik dosyalarına karışma, yalnızca rapor adı taşıyanı durdur.
    return p.startsWith('docs/') || REPORT_NAME.test(path.posix.basename(p));
  });
}

function longFiles(changed, config) {
  const max = config.maxLines ?? 300;
  const generated = matcher(config.generated);
  const out = [];
  for (const p of changed) {
    if (!CODE.test(p) || generated(p)) continue;
    const text = git(['show', `:${p}`], { allowFail: true }).stdout;
    const lines = text.split('\n').length - (text.endsWith('\n') ? 1 : 0);
    if (lines > max) out.push(`${p}: ${lines} satır (sınır ${max})`);
  }
  return out;
}

// ---------- proje kontrolleri: eski ve yeni hatayı ayırma ----------

function linkInto(dir, top, links) {
  for (const l of links) {
    const from = path.join(top, l);
    const to = path.join(dir, l);
    if (!fs.existsSync(from) || fs.existsSync(to)) continue;
    fs.mkdirSync(path.dirname(to), { recursive: true });
    fs.symlinkSync(from, to);
  }
}

function snapshotStaged(dir, top, links) {
  git(['checkout-index', '--all', '--force', `--prefix=${dir}/`], { cwd: top });
  linkInto(dir, top, links);
}

function snapshotHead(dir, top, links) {
  const index = path.join(dir, '.commit-check-index');
  const env = { ...process.env, GIT_INDEX_FILE: index };
  git(['read-tree', 'HEAD'], { cwd: top, env });
  git(['checkout-index', '--all', '--force', `--prefix=${dir}/`], { cwd: top, env });
  fs.rmSync(index, { force: true });
  linkInto(dir, top, links);
}

function runCheck(check, dir) {
  // Hook içindeki GIT_* değişkenleri testlerin kendi git komutlarını bozmasın.
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !k.startsWith('GIT_')));
  env.CI = env.CI ?? '1';
  const r = spawnSync(check.run, { cwd: dir, env, shell: true, encoding: 'utf8', maxBuffer: 1 << 29 });
  return { ok: r.status === 0, output: `${r.stdout ?? ''}${r.stderr ?? ''}`.replaceAll(dir + path.sep, '') };
}

export function failureIds(output, pattern) {
  const counts = new Map();
  if (!pattern) return counts;
  for (const m of output.matchAll(new RegExp(pattern, 'gm'))) {
    const id = (m.length > 1 ? m.slice(1).filter(Boolean).join(' ') : m[0]).trim();
    counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  return counts;
}

export function compareFailures(now, before) {
  const fresh = [];
  const old = [];
  for (const [id, n] of now) (n > (before.get(id) ?? 0) ? fresh : old).push(id);
  return { fresh, old };
}

const tail = (text, n = 25) => text.trimEnd().split('\n').slice(-n).join('\n');

function projectChecks(config, top, stops, notes) {
  const checks = config.checks ?? [];
  if (checks.length === 0) return;
  const links = config.link ?? ['node_modules'];
  const tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'commit-check-')));
  const newDir = path.join(tmp, 'yeni');
  const oldDir = path.join(tmp, 'eski');
  try {
    fs.mkdirSync(newDir);
    snapshotStaged(newDir, top, links);
    const hasHead = git(['rev-parse', '--verify', '-q', 'HEAD'], { allowFail: true }).status === 0;
    for (const check of checks) {
      const now = runCheck(check, newDir);
      if (now.ok) continue;
      if (hasHead && !fs.existsSync(oldDir)) {
        fs.mkdirSync(oldDir);
        snapshotHead(oldDir, top, links);
      }
      const before = hasHead ? runCheck(check, oldDir) : { ok: true, output: '' };
      if (before.ok) {
        stops.push(`${check.name}: bu değişiklik bozdu.\n${tail(now.output)}`);
        continue;
      }
      const ids = failureIds(now.output, check.failures);
      if (ids.size === 0) {
        stops.push(`${check.name}: son kayıtta da kırıktı, ama hatalar tek tek ayırt edilemedi (${CONFIG} içindeki "failures" kalıbına bak).\n${tail(now.output)}`);
        continue;
      }
      const { fresh, old } = compareFailures(ids, failureIds(before.output, check.failures));
      if (fresh.length) stops.push(`${check.name}: bu değişikliğin getirdiği hatalar:\n${fresh.map((f) => `  - ${f}`).join('\n')}`);
      if (old.length) notes.push(`${check.name}: önceden kırık, bu işten değil:\n${old.map((f) => `  - ${f}`).join('\n')}`);
    }
  } finally {
    // Önce bağlantılar kaldırılır ki silme işlemi gerçek node_modules klasörüne ulaşmasın.
    for (const dir of [newDir, oldDir]) {
      for (const l of links) {
        const p = path.join(dir, l);
        if (fs.lstatSync(p, { throwIfNoEntry: false })?.isSymbolicLink()) fs.unlinkSync(p);
      }
    }
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

// ---------- komutlar ----------

function staged() {
  const top = git(['rev-parse', '--show-toplevel']).stdout.trim();
  process.chdir(top);
  const config = readConfig();
  const added = listZ(['diff', '--cached', '--name-only', '-z', '--no-renames', '--diff-filter=A']);
  const changed = listZ(['diff', '--cached', '--name-only', '-z', '--no-renames', '--diff-filter=AM']);
  const stops = checkSecrets();
  const notes = [];

  const docs = misplacedDocs(added, config.docs?.allow);
  if (docs.length) {
    stops.push(`Yanlış yere belge: ${docs.join(', ')}\nKalıcı karar docs/product/rules.md, yarım iş docs/work/current.md dosyasına yazılır. Rapor ve özet sohbette kalır.`);
  }
  const long = longFiles(changed, config);
  if (long.length) notes.push(`Uzun dosya, kontrolcü geri çevirir:\n${long.map((l) => `  - ${l}`).join('\n')}`);
  const own = changed.filter((p) => /^scripts\/commit-check\.(mjs|json)$/.test(p) && !added.includes(p));
  if (own.length) notes.push(`Kontrolün kendisi değişti (${own.join(', ')}). Bunu teslimde Ayhan'a söyle.`);

  projectChecks(config, top, stops, notes);

  for (const n of notes) console.error(`[bilgi] ${n}`);
  for (const s of stops) console.error(`[durdu] ${s}`);
  if (stops.length) console.error('\nKayıt yapılmadı. Kontrolü atlama veya gevşetme, nedenini düzelt.');
  return stops.length ? 1 : 0;
}

// Yapay zeka kendini ortak yazar ekleyemez, insan ortak yazarlar serbesttir.
export function aiAuthors(message) {
  const written = message.split(/^. -+ >8 -+$/m)[0]; // `git commit -v` altına değişikliği de ekler
  return written.split('\n').filter((line) => /^\s*co-authored-by\s*:.*(claude|anthropic)/i.test(line));
}

function message(file) {
  const found = aiAuthors(fs.readFileSync(file, 'utf8'));
  if (!found.length) return 0;
  console.error(`[durdu] Commit mesajında yapay zeka ortak yazar görünüyor:\n${found.map((l) => `  ${l.trim()}`).join('\n')}`);
  console.error('\nKayıt yapılmadı. Bu satırı silip yeniden kaydet.');
  return 1;
}

const hook = (option, args = '') => `#!/bin/sh
# ${MARK}
# Hook bütün dallarda ortaktır. Kontrolü taşımayan eski dallarda kaydı engelleme.
grep -qs -e '${option}' scripts/commit-check.mjs || exit 0
if ! command -v node >/dev/null 2>&1; then
  # Masaüstü uygulamaları terminalin PATH ayarını taşımayabilir.
  for n in "$HOME"/.nvm/versions/node/*/bin "$HOME/.volta/bin" /opt/homebrew/bin /usr/local/bin; do
    [ -x "$n/node" ] && PATH="$n:$PATH"
  done
fi
case ":$PATH:" in *:/opt/homebrew/bin:*) ;; *) PATH="$PATH:/opt/homebrew/bin:/usr/local/bin" ;; esac
export PATH
exec node scripts/commit-check.mjs ${option}${args}
`;
const HOOKS = { 'pre-commit': hook('--staged'), 'commit-msg': hook('--message', ' "$1"') };

function install() {
  const top = git(['rev-parse', '--show-toplevel']).stdout.trim();
  const custom = git(['config', 'core.hooksPath'], { allowFail: true }).stdout.trim();
  if (custom) {
    console.error(`Bu projede commit hook'larını başka bir araç yönetiyor (${custom}). Onun pre-commit dosyasına ilk, commit-msg dosyasına ikinci satırı ekle:\nnode scripts/commit-check.mjs --staged\nnode scripts/commit-check.mjs --message "$1"`);
    return 3;
  }
  const place = (name) => path.resolve(top, git(['rev-parse', '--git-path', `hooks/${name}`], { cwd: top }).stdout.trim());
  const foreign = Object.keys(HOOKS).map(place).filter((file) => fs.existsSync(file) && !fs.readFileSync(file, 'utf8').includes(MARK));
  if (foreign.length) {
    console.error(`Zaten başka bir hook var, hiçbirini değiştirmedim: ${foreign.join(', ')}`);
    return 3;
  }
  for (const [name, text] of Object.entries(HOOKS)) {
    const file = place(name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text, { mode: 0o755 });
    fs.chmodSync(file, 0o755);
  }
  console.log('Commit kontrolü bu kopyada açık.');
  return 0;
}

function main(arg, file) {
  if (arg === '--install') return install();
  if (arg === '--staged') return staged();
  if (arg === '--message' && file) return message(file);
  console.error('Kullanım: node scripts/commit-check.mjs --install | --staged | --message <dosya>');
  return 2;
}

if (process.argv[1] && import.meta.url.endsWith(path.basename(process.argv[1]))) {
  try {
    process.exitCode = main(...process.argv.slice(2));
  } catch (e) {
    console.error(`[durdu] Commit kontrolü çalışamadı: ${e.message}`);
    process.exitCode = 1;
  }
}
