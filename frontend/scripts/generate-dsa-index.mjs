// Regenerates public/dsa/index.html, the DSA lessons browser, from every HTML page under public/dsa.
// Pages are grouped by folder; a page's title comes from its <title> (text before " · "), and its details
// (problem, complexity, idea, when to use it, trap) from the English text of its Explainer({...}) config.
// Folders starting with "_" or "." (shared assets) are skipped, and so is the index itself.
// The page's look and behaviour live in public/dsa/_lessons; this script only writes the markup and the data.
//
//   node scripts/generate-dsa-index.mjs          write index.html if anything changed
//   node scripts/generate-dsa-index.mjs --check  write nothing; exit 1 if index.html is stale
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { basename, dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const DSA_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '../public/dsa');
const INDEX_FILE = join(DSA_DIR, 'index.html');
const SHARED_CSS = 'pattern/_shared/explainer.css';
/** The page's own stylesheet and script (skipped as pages: the folder starts with "_"). */
const LESSONS_DIR = '_lessons';
/** A single-quoted JS string literal, as every lesson writes its text; group 1 is its body. */
const JS_STRING = String.raw`'((?:[^'\\]|\\.)*)'`;
const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'" };

const byNatural = (a, b) => a.localeCompare(b, 'en', { numeric: true });

function humanize(slug) {
  return slug
    .replace(/^\d+-/, '')
    .split(/[-_]+/)
    .filter(Boolean)
    .map((word) => word[0].toUpperCase() + word.slice(1))
    .join(' ');
}

function findPages(dir) {
  return readdirSync(dir, { withFileTypes: true })
    .filter((entry) => !entry.name.startsWith('.') && !entry.name.startsWith('_'))
    .flatMap((entry) => {
      const path = join(dir, entry.name);
      if (entry.isDirectory()) return findPages(path);
      return entry.isFile() && entry.name.endsWith('.html') && path !== INDEX_FILE ? [path] : [];
    });
}

function pageTitle(src, file) {
  const raw = src.match(/<title>([^<]*)<\/title>/i)?.[1] ?? '';
  const title = raw
    .split(' · ')[0]
    .replace(/&(amp|lt|gt|quot|#39);/g, (_, name) => ENTITIES[name])
    .trim();
  return title || humanize(basename(file, '.html'));
}

/** Readable text of a JS string body that may hold HTML: escapes undone, tags dropped, entities decoded. */
function plainText(body) {
  return body
    .replace(/\\(.)/g, '$1')
    .replace(/<[^>]*>/g, '')
    .replace(/&(amp|lt|gt|quot|#39);/g, (_, name) => ENTITIES[name])
    .replace(/\s+/g, ' ')
    .trim();
}

/** English text of `key: tr('English', 'Hinglish')` or `key: 'text'`, or '' when the config has no such key. */
function englishField(config, key) {
  const match = config.match(new RegExp(String.raw`\b${key}:\s*(?:tr\(\s*)?${JS_STRING}`));
  return match ? plainText(match[1]) : '';
}

/** What the lessons browser shows about a page, read from its Explainer({...}) config. */
function lessonDetails(src) {
  const start = src.indexOf('Explainer({');
  const config = start < 0 ? '' : src.slice(start);
  const whenList = config.match(/\bwhen:\s*\[([\s\S]*?)\]\s*,\s*\n/)?.[1] ?? '';
  return {
    time: englishField(config, 'time'),
    space: englishField(config, 'space'),
    problem: englishField(config, 'problem'),
    idea: englishField(config, 'title'),
    trick: englishField(config, 'trick'),
    when: [...whenList.matchAll(new RegExp(String.raw`tr\(\s*${JS_STRING}`, 'g'))].map((match) => plainText(match[1])),
    trap: englishField(config, 'trap'),
  };
}

function buildGroups(files) {
  const pagesByDir = new Map();
  for (const file of files) {
    const path = relative(DSA_DIR, file).split(sep).join('/');
    const dir = path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '';
    const src = readFileSync(file, 'utf8');
    const page = { href: encodeURI(path), title: pageTitle(src, file), overview: basename(path) === 'index.html', ...lessonDetails(src) };
    if (!pagesByDir.has(dir)) pagesByDir.set(dir, []);
    pagesByDir.get(dir).push(page);
  }
  return [...pagesByDir]
    .sort(([a], [b]) => byNatural(a, b))
    .map(([dir, pages]) => {
      const folder = dir.split('/').pop();
      return {
        id: dir ? dir.toLowerCase().replace(/[^a-z0-9]+/g, '-') : 'other',
        number: folder.match(/^(\d+)-/)?.[1] ?? '',
        title: pages.find((page) => page.overview)?.title ?? (dir ? dir.split('/').map(humanize).join(' / ') : 'Other'),
        pages: pages.sort((a, b) => Number(b.overview) - Number(a.overview) || byNatural(a.title, b.title)),
      };
    });
}

/** The data the page script reads; `<` is escaped so no text can end the <script> element. */
function lessonsJson(groups) {
  const topics = groups.map(({ id, number, title, pages }) => ({ id, number, title, lessons: pages }));
  return JSON.stringify(topics).replace(/</g, '\\u003c');
}

function renderIndex(groups) {
  const total = groups.reduce((sum, group) => sum + group.pages.length, 0);
  return `<!DOCTYPE html>
<!-- Generated by frontend/scripts/generate-dsa-index.mjs. Do not edit by hand: run "npm run dsa:index" in frontend/. -->
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>DSA Lessons</title>
<link rel="stylesheet" href="${SHARED_CSS}">
<link rel="stylesheet" href="${LESSONS_DIR}/lessons.css">
<script>
const wantedTheme = new URLSearchParams(location.search).get('theme');
document.documentElement.dataset.theme = ['light', 'dark'].includes(wantedTheme) ? wantedTheme : matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
document.documentElement.classList.toggle('framed', window.parent !== window);
</script>
</head>
<body>
<div id="app">
  <header>
    <div class="titles">
      <h1>DSA Lessons</h1>
      <p>${total} lessons across ${groups.length} topics · <b id="studied-count">0</b> studied</p>
    </div>
    <input id="search" type="search" placeholder="Search lessons, problems, topics  ( / )" aria-label="Search lessons, problems or topics" autocomplete="off">
    <button id="next-up" type="button" class="primary">Next up →</button>
  </header>
  <nav id="topics" class="panel" aria-label="Topics">
    <select id="topic-select" aria-label="Topic"></select>
    <ol id="topic-list"></ol>
  </nav>
  <section id="list" class="panel" aria-labelledby="list-title">
    <h2 id="list-title"></h2>
    <div id="rows"></div>
    <p id="empty" hidden>No lesson matches your search.</p>
  </section>
  <article id="detail" class="panel" aria-live="polite"></article>
</div>
<div id="lesson" hidden>
  <div class="lesson-bar">
    <button id="back" type="button">← All lessons</button>
    <b id="lesson-title"></b>
  </div>
  <iframe id="lesson-frame" title="Lesson"></iframe>
</div>
<script type="application/json" id="lessons-data">${lessonsJson(groups)}</script>
<script src="${LESSONS_DIR}/lessons.js"></script>
</body>
</html>
`;
}

const html = renderIndex(buildGroups(findPages(DSA_DIR)));
const current = existsSync(INDEX_FILE) ? readFileSync(INDEX_FILE, 'utf8') : '';

if (process.argv.includes('--check')) {
  if (current !== html) {
    console.error('public/dsa/index.html is out of date. Run "npm run dsa:index" in frontend/.');
    process.exit(1);
  }
  console.log('public/dsa/index.html is up to date.');
} else if (current !== html) {
  writeFileSync(INDEX_FILE, html);
  console.log('Regenerated public/dsa/index.html.');
} else {
  console.log('public/dsa/index.html is already up to date.');
}
