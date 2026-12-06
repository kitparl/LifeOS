export function parseCsvRows(text: string, { strict = false } = {}): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let inQuotes = false;
  let quotedField = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      if (strict && (field || quotedField)) {
        throw new Error(`Row ${rows.length + 1} has an unexpected quote.`);
      }
      inQuotes = true;
      quotedField = true;
    } else if (ch === ',') {
      row.push(field);
      field = '';
      quotedField = false;
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(field);
      field = '';
      rows.push(row);
      row = [];
      quotedField = false;
    } else {
      if (strict && quotedField) throw new Error(`Row ${rows.length + 1} has text after a closing quote.`);
      field += ch;
    }
  }
  if (strict && inQuotes) throw new Error(`Row ${rows.length + 1} has an unclosed quote.`);
  if (field !== '' || row.length || (strict && quotedField)) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}
