import { PRODUCT_UNITS } from '../api/schemas';

export const MAX_IMPORT_BYTES = 5 * 1024 * 1024; // 5 MB

// Official lowercase CSV headers from backend/app/services/csv_import.py.
export const PRODUCT_CSV_REQUIRED = ['category', 'model', 'display_name', 'retail_price'] as const;
export const PRODUCT_CSV_OPTIONAL = [
  'brand', 'variant', 'unit', 'colour', 'tax_rate_pct', 'tax_on_retail_price',
  'wholesale_price', 'stock_qty', 'low_stock_threshold', 'track_serial',
  'price_list_date', 'price_source', 'aliases',
] as const;
export const CUSTOMER_CSV_REQUIRED = ['name'] as const;
export const CUSTOMER_CSV_OPTIONAL = [
  'customer_type', 'business_name', 'phone', 'area', 'discount_pct', 'notes', 'whatsapp_consent',
] as const;

export function readFileText(file: File): Promise<string> {
  if (typeof file.text === 'function') return file.text();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ''));
    reader.onerror = () => reject(reader.error ?? new Error('Could not read file.'));
    reader.readAsText(file);
  });
}

export type CsvPreview = {
  headers: string[];
  rows: string[][];
  totalRows: number;
  truncated: boolean;
};

export type CsvRowIssue = {
  row: number; // 1-based CSV file line number (header = row 1, first data row = row 2), matching backend csv_import.py
  column: string;
  message: string;
};

export type VcfContactPreview = {
  name: string;
  phone: string;
  org: string;
};

// Minimal RFC-4180 CSV parser for safe client-side preview (server remains authoritative via dry_run=true).
export function parseCsvPreview(text: string, maxRows = 20): CsvPreview {
  const clean = text.replace(/^\uFEFF/, '');
  const records: string[][] = [];
  let row: string[] = [];
  let field = '';
  let inQuotes = false;

  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (inQuotes) {
      if (ch === '"') {
        if (clean[i + 1] === '"') { field += '"'; i++; }
        else inQuotes = false;
      } else {
        field += ch;
      }
      continue;
    }
    if (ch === '"') { inQuotes = true; continue; }
    if (ch === ',') { row.push(field); field = ''; continue; }
    if (ch === '\r' || ch === '\n') {
      if (ch === '\r' && clean[i + 1] === '\n') i++;
      row.push(field);
      if (row.some((cell) => cell.trim() !== '')) records.push(row);
      row = [];
      field = '';
      continue;
    }
    field += ch;
  }
  row.push(field);
  if (row.some((cell) => cell.trim() !== '')) records.push(row);

  if (records.length === 0) return { headers: [], rows: [], totalRows: 0, truncated: false };
  const [headers, ...dataRows] = records;
  return {
    headers: headers.map((h) => h.trim()),
    rows: dataRows.slice(0, maxRows),
    totalRows: dataRows.length,
    truncated: dataRows.length > maxRows,
  };
}

const VALID_UNITS = new Set<string>(PRODUCT_UNITS);
const normalizeHeader = (h: string) => h.trim().toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();

// Checks all CSV rows for obviously bad prices or missing/invalid units when those columns are identifiable.
export function findProductCsvBlockers(text: string): CsvRowIssue[] {
  const full = parseCsvPreview(text, Number.MAX_SAFE_INTEGER);
  if (full.headers.length === 0) return [];
  const norm = full.headers.map(normalizeHeader);
  const priceIdx = norm.findIndex((h) => h === 'retail price' || h === 'retail price incl tax rs' || h === 'price' || h === 'retail_price');
  const unitIdx = norm.findIndex((h) => h === 'unit');
  const issues: CsvRowIssue[] = [];

  full.rows.forEach((r, idx) => {
    const rowNum = idx + 2; // Row 1 is the header; data rows start at row 2 (matches backend csv_import.py).
    if (priceIdx !== -1) {
      const rawPrice = (r[priceIdx] ?? '').trim();
      const num = Number(rawPrice.replace(/,/g, ''));
      if (!rawPrice || !Number.isFinite(num) || num <= 0) {
        issues.push({ row: rowNum, column: full.headers[priceIdx], message: 'Price must be more than 0' });
      }
    }
    if (unitIdx !== -1) {
      const rawUnit = (r[unitIdx] ?? '').trim().toLowerCase();
      if (!rawUnit || !VALID_UNITS.has(rawUnit)) {
        issues.push({ row: rowNum, column: full.headers[unitIdx], message: `Unit must be one of: ${PRODUCT_UNITS.join(', ')}` });
      }
    }
  });
  return issues;
}

export function parseVcfPreview(text: string, maxCards = 20): { contacts: VcfContactPreview[]; total: number } {
  const unfolded = text.replace(/\r?\n[ \t]/g, ''); // unfold long vCard lines, matching backend read_vcards()
  const blocks = unfolded.split(/BEGIN:VCARD/i).slice(1);
  const parsed: VcfContactPreview[] = [];
  for (const block of blocks) {
    const lines = block.split(/\r?\n/);
    let name = '';
    let nameFromN = '';
    let phone = '';
    let org = '';
    for (const line of lines) {
      const colon = line.indexOf(':');
      if (colon === -1) continue;
      const key = line.slice(0, colon).toUpperCase().split(';')[0];
      const val = line.slice(colon + 1).trim();
      if (key === 'FN' && val && !name) name = val;
      else if (key === 'N' && !name && !nameFromN) {
        const parts = val.split(';').map((p) => p.trim());
        nameFromN = [parts[1], parts[0]].filter(Boolean).join(' ');
      } else if (key === 'TEL' && !phone) phone = val;
      else if (key === 'ORG' && !org) org = val;
    }
    const displayName = name || nameFromN;
    if (displayName || phone) parsed.push({ name: displayName || 'Unnamed contact', phone, org });
  }
  return { contacts: parsed.slice(0, maxCards), total: parsed.length };
}

export function isSafeWhatsAppUrl(raw: string): boolean {
  try {
    const u = new URL(raw);
    return u.protocol === 'https:' && u.hostname === 'wa.me';
  } catch {
    return false;
  }
}
