// Packs the DSA lessons (everything under public/dsa) for reading without internet:
//   public/dsa/offline-files.json  every file's URL, which the app fetches through its service worker to save them
//   public/dsa-lessons.zip         the same files in a "dsa-lessons" folder, to keep and open from disk
// Both are build outputs (gitignored). Run after generate-dsa-index.mjs, so the zip holds the current index.
//
//   node scripts/build-dsa-offline.mjs
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { crc32, deflateRawSync } from 'node:zlib';

const PUBLIC_DIR = resolve(dirname(fileURLToPath(import.meta.url)), '../public');
const DSA_DIR = join(PUBLIC_DIR, 'dsa');
const LIST_FILE = join(DSA_DIR, 'offline-files.json');
const ZIP_FILE = join(PUBLIC_DIR, 'dsa-lessons.zip');
const ZIP_FOLDER = 'dsa-lessons';
const README = `DSA lessons for reading offline.

Open index.html in a browser (Chrome, Edge, Firefox or Safari on a computer).
Pick a lesson and press "Open lesson"; use the browser's Back button to return to the list.
`;
/** MS-DOS date and time of 2026-01-01 00:00, so that the same files always give the same zip. */
const DOS_TIME = 0;
const DOS_DATE = ((2026 - 1980) << 9) | (1 << 5) | 1;
const UTF8_NAMES = 0x0800;

function listFiles(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    // Dot files and the authors' notes (*.md) are not part of the lessons.
    if (entry.name.startsWith('.') || entry.name.endsWith('.md') || path === LIST_FILE) return [];
    return entry.isDirectory() ? listFiles(path) : entry.isFile() ? [path] : [];
  });
}

/** A zip archive (deflate, no encryption) of `entries`: [name inside the zip, file contents]. */
function zip(entries) {
  const parts = [];
  const central = [];
  let offset = 0;
  for (const [name, data] of entries) {
    const nameBytes = Buffer.from(name, 'utf8');
    const packed = deflateRawSync(data, { level: 9 });
    const fields = { crc: crc32(data), packed: packed.length, size: data.length };

    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt16LE(UTF8_NAMES, 6);
    local.writeUInt16LE(8, 8);
    local.writeUInt16LE(DOS_TIME, 10);
    local.writeUInt16LE(DOS_DATE, 12);
    local.writeUInt32LE(fields.crc, 14);
    local.writeUInt32LE(fields.packed, 18);
    local.writeUInt32LE(fields.size, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    parts.push(local, nameBytes, packed);

    const header = Buffer.alloc(46);
    header.writeUInt32LE(0x02014b50, 0);
    header.writeUInt16LE(20, 4);
    header.writeUInt16LE(20, 6);
    header.writeUInt16LE(UTF8_NAMES, 8);
    header.writeUInt16LE(8, 10);
    header.writeUInt16LE(DOS_TIME, 12);
    header.writeUInt16LE(DOS_DATE, 14);
    header.writeUInt32LE(fields.crc, 16);
    header.writeUInt32LE(fields.packed, 20);
    header.writeUInt32LE(fields.size, 24);
    header.writeUInt16LE(nameBytes.length, 28);
    header.writeUInt32LE(offset, 42);
    central.push(header, nameBytes);

    offset += local.length + nameBytes.length + packed.length;
  }
  const centralSize = central.reduce((sum, part) => sum + part.length, 0);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(centralSize, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...parts, ...central, end]);
}

const paths = listFiles(DSA_DIR)
  .map((file) => relative(DSA_DIR, file).split(sep).join('/'))
  .sort((a, b) => a.localeCompare(b, 'en'));

writeFileSync(LIST_FILE, `${JSON.stringify(paths.map((path) => encodeURI(`/dsa/${path}`)), null, 0)}\n`);
writeFileSync(
  ZIP_FILE,
  zip([
    [`${ZIP_FOLDER}/README.txt`, Buffer.from(README, 'utf8')],
    ...paths.map((path) => [`${ZIP_FOLDER}/${path}`, readFileSync(join(DSA_DIR, path))]),
  ]),
);
console.log(`Packed ${paths.length} DSA files for offline reading.`);
