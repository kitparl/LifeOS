import { parseCsvRows } from '../../../../core/utils/csv';

export function csvToJson(csv: string): unknown[] {
  const rows = parseCsvRows(csv).filter((row) => !(row.length === 1 && row[0] === ''));
  if (rows.length === 0) return [];
  const [header, ...dataRows] = rows;
  if (header.some((h) => h.trim() === '')) {
    throw new Error('CSV header row has an empty column name.');
  }
  return dataRows
    .filter((row) => row.some((cell) => cell !== ''))
    .map((row) => {
      const obj: Record<string, string> = {};
      header.forEach((h, i) => {
        obj[h] = row[i] ?? '';
      });
      return obj;
    });
}

function csvEscape(value: string): string {
  if (/[",\n]/.test(value)) return '"' + value.replace(/"/g, '""') + '"';
  return value;
}

export function jsonToCsv(json: unknown): string {
  const arr = Array.isArray(json) ? json : [json];
  if (arr.length === 0) return '';
  if (!arr.every((item) => item !== null && typeof item === 'object' && !Array.isArray(item))) {
    throw new Error('JSON → CSV expects an array of flat objects (or a single object).');
  }
  const headerSet = new Set<string>();
  arr.forEach((item) => Object.keys(item as object).forEach((k) => headerSet.add(k)));
  const headers = Array.from(headerSet);
  const lines = [headers.map(csvEscape).join(',')];
  for (const item of arr) {
    const record = item as Record<string, unknown>;
    lines.push(headers.map((h) => csvEscape(record[h] === undefined || record[h] === null ? '' : String(record[h]))).join(','));
  }
  return lines.join('\n');
}
