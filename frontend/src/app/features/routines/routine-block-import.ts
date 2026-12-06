import { parseCsvRows } from '../../core/utils/csv';
import { pad2 } from '../../core/utils/date';
import { RoutineBlockInput, defaultCategoryForArea } from './models/routine.models';

type Cell = string | number | boolean | Date | null | undefined;

const REQUIRED_COLUMNS = ['title', 'start_time', 'end_time'];
const MINUTES_PER_DAY = 24 * 60;

export async function readRoutineBlocks(file: File): Promise<RoutineBlockInput[]> {
  const name = file.name.toLowerCase();
  if (!name.endsWith('.csv') && !name.endsWith('.xlsx')) {
    throw new Error('Choose a CSV or Excel (.xlsx) file.');
  }
  if (file.size > 5 * 1024 * 1024) {
    throw new Error('Choose a file up to 5 MB.');
  }
  const rows = name.endsWith('.csv')
    ? parseCsvRows((await file.text()).replace(/^\uFEFF/, ''), { strict: true })
    : await readExcelRows(file);
  return parseBlockRows(rows);
}

async function readExcelRows(file: File): Promise<Cell[][]> {
  const { readSheet } = await import('read-excel-file/universal-single-thread');
  try {
    return await readSheet(file, 1);
  } catch {
    throw new Error('Could not read the first worksheet. Check that this is a valid .xlsx file.');
  }
}

function parseBlockRows(rows: Cell[][]): RoutineBlockInput[] {
  const headerIndex = rows.findIndex(hasValues);
  if (headerIndex === -1) throw new Error('The file is empty.');
  const headers = rows[headerIndex].map(columnName);
  const namedHeaders = headers.filter(Boolean);
  if (new Set(namedHeaders).size !== namedHeaders.length) {
    throw new Error('The header row contains duplicate column names.');
  }
  const missing = REQUIRED_COLUMNS.filter((name) => !headers.includes(name));
  if (missing.length) throw new Error(`Missing required columns (${missing.join(', ')}).`);

  const blocks: RoutineBlockInput[] = [];
  for (let i = headerIndex + 1; i < rows.length; i++) {
    const row = rows[i];
    if (!hasValues(row)) continue;
    const rowNumber = i + 1;
    if (row.some((cell, column) => !headers[column] && cellText(cell))) {
      throw new Error(`Row ${rowNumber} has a value under a column with no header.`);
    }
    const title = cellText(row[headers.indexOf('title')]);
    if (!title || title.length > 200) {
      throw new Error(`Row ${rowNumber} needs a title of 1 to 200 characters.`);
    }
    const start = readTime(row[headers.indexOf('start_time')]);
    const end = readTime(row[headers.indexOf('end_time')]);
    if (start === null || end === null) {
      throw new Error(`Row ${rowNumber} needs a valid start and end time (for example 09:30).`);
    }
    if (end === start) throw new Error(`Row ${rowNumber} needs different start and end times.`);

    const area = cellText(row[headers.indexOf('area')]) || 'other';
    const category = cellText(row[headers.indexOf('category')]) || defaultCategoryForArea(area);
    if (area.length > 32 || category.length > 32) {
      throw new Error(`Row ${rowNumber} has an area or category longer than 32 characters.`);
    }
    blocks.push({
      title,
      start_time: formatTime(start),
      end_time: formatTime(end),
      area,
      category,
      notes: cellText(row[headers.indexOf('notes')]) || null,
    });
  }
  if (!blocks.length) throw new Error('Add at least one block below the header row.');
  return blocks;
}

function hasValues(row: Cell[]): boolean {
  return row.some((cell) => cellText(cell) !== '');
}

function columnName(cell: Cell): string {
  const name = cellText(cell).toLowerCase().replace(/[\s-]+/g, '_');
  if (name === 'start' || name === 'end') return `${name}_time`;
  return name === 'calendar_category' ? 'category' : name;
}

function cellText(cell: Cell): string {
  return String(cell ?? '').trim();
}

function readTime(cell: Cell): number | null {
  if (typeof cell === 'number') {
    const minutes = cell * MINUTES_PER_DAY;
    const rounded = Math.round(minutes);
    return cell >= 0 && rounded < MINUTES_PER_DAY && Math.abs(minutes - rounded) < 0.00001
      ? rounded
      : null;
  }
  if (cell instanceof Date) {
    // Excel can encode a time-only cell as a fraction of the first day of its date system.
    const epochDays = [Date.UTC(1899, 11, 30), Date.UTC(1904, 0, 1)];
    const day = Date.UTC(cell.getUTCFullYear(), cell.getUTCMonth(), cell.getUTCDate());
    if (!epochDays.includes(day) || cell.getUTCSeconds() || cell.getUTCMilliseconds()) return null;
    return cell.getUTCHours() * 60 + cell.getUTCMinutes();
  }
  const match = /^(\d{1,2}):([0-5]\d)(?::00)?\s*(am|pm)?$/i.exec(cellText(cell));
  if (!match) return null;
  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  const period = match[3]?.toLowerCase();
  if (!period) return hours < 24 ? hours * 60 + minutes : null;
  if (hours < 1 || hours > 12) return null;
  return (hours % 12 + (period === 'pm' ? 12 : 0)) * 60 + minutes;
}

function formatTime(minutes: number): string {
  return `${pad2(Math.floor(minutes / 60))}:${pad2(minutes % 60)}`;
}
