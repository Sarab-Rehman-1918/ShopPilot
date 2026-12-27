import { useState, type ChangeEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import type { ImportResult } from '../../api/schemas';
import { importCustomers } from '../../api/services';
import {
  CUSTOMER_CSV_OPTIONAL,
  CUSTOMER_CSV_REQUIRED,
  MAX_IMPORT_BYTES,
  parseCsvPreview,
  parseVcfPreview,
  readFileText,
  type CsvPreview,
  type VcfContactPreview,
} from '../../lib/csv';
import { describeError } from '../../lib/errors';

export function CustomerImportPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<CsvPreview | null>(null);
  const [vcfPreview, setVcfPreview] = useState<{ contacts: VcfContactPreview[]; total: number } | null>(null);
  // DEC-034: never default consent to opted_in; send consent=true only when explicitly checked.
  const [consented, setConsented] = useState(false);
  const [fileErr, setFileErr] = useState('');
  const [serverErr, setServerErr] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState<'check' | 'import' | null>(null);

  async function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    setFileErr('');
    setServerErr('');
    setResult(null);
    setCsvPreview(null);
    setVcfPreview(null);
    const f = e.target.files?.[0] ?? null;
    if (!f) { setFile(null); return; }
    const lower = f.name.toLowerCase();
    const isCsv = lower.endsWith('.csv');
    const isVcf = lower.endsWith('.vcf');
    if (!isCsv && !isVcf) {
      setFile(null);
      setFileErr('Choose a .csv or .vcf file.');
      return;
    }
    if (f.size === 0 || f.size > MAX_IMPORT_BYTES) {
      setFile(null);
      setFileErr('The file must be between 1 byte and 5 MB.');
      return;
    }
    const text = await readFileText(f);
    if (isCsv) {
      const parsed = parseCsvPreview(text, 20);
      if (parsed.headers.length === 0 || parsed.totalRows === 0) {
        setFile(null);
        setFileErr('The CSV file has no data rows.');
        return;
      }
      setCsvPreview(parsed);
    } else {
      const parsed = parseVcfPreview(text, 20);
      if (parsed.total === 0) {
        setFile(null);
        setFileErr('No contact cards found in the .vcf file.');
        return;
      }
      setVcfPreview(parsed);
    }
    setFile(f);
  }

  async function runImport(dryRun: boolean) {
    if (!file) return;
    setBusy(dryRun ? 'check' : 'import');
    setServerErr('');
    try {
      const res = await importCustomers(file, dryRun, consented);
      setResult(res);
      if (!dryRun) await qc.invalidateQueries({ queryKey: ['customers'] });
    } catch (err) {
      setServerErr(describeError(err, dryRun ? 'check the customer file' : 'import customers'));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="customers-page">
      <Link className="link back" to="/customers">← Customers</Link>
      <div className="pagehead">
        <div>
          <h1>Import customers from CSV or vCard</h1>
          <p className="page-subtitle">Preview and validate contacts before adding them to your customer list.</p>
        </div>
      </div>

      <div className="card">
        <h2>Expected formats</h2>
        <p className="muted csv-hint">
          <strong>CSV required:</strong> <code>{CUSTOMER_CSV_REQUIRED.join(', ')}</code>
        </p>
        <p className="muted csv-hint">
          <strong>CSV optional:</strong> <code>{CUSTOMER_CSV_OPTIONAL.join(', ')}</code>
        </p>
        <p className="muted csv-hint">
          <strong>vCard (.vcf):</strong> reads the contact name and first phone number from each card. Importing a phone number never implies WhatsApp consent.
        </p>
      </div>

      <div className="card">
        <div className="field">
          <label htmlFor="cust-import-file">1. Choose a .csv or .vcf file</label>
          <input id="cust-import-file" type="file" accept=".csv,.vcf,text/csv,text/vcard" onChange={(e) => void onFileChange(e)} />
          {fileErr && <p role="alert" className="err">{fileErr}</p>}
        </div>

        {csvPreview && (
          <>
            <p className="muted">
              Showing {csvPreview.rows.length} of {csvPreview.totalRows} data rows{csvPreview.truncated ? ' (first 20)' : ''}.
            </p>
            <div className="tablewrap">
              <table className="simple">
                <caption className="sr-only">Customer CSV preview</caption>
                <thead>
                  <tr>{csvPreview.headers.map((h, i) => <th key={i} scope="col">{h || `Column ${i + 1}`}</th>)}</tr>
                </thead>
                <tbody>
                  {csvPreview.rows.map((r, ri) => (
                    <tr key={ri}>{csvPreview.headers.map((_, ci) => <td key={ci} dir="auto">{r[ci] ?? ''}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {vcfPreview && (
          <>
            <p className="muted">
              Showing {vcfPreview.contacts.length} of {vcfPreview.total} contact cards.
            </p>
            <div className="tablewrap">
              <table className="simple">
                <caption className="sr-only">vCard preview</caption>
                <thead>
                  <tr><th scope="col">Name</th><th scope="col">Phone</th><th scope="col">Business / Org</th></tr>
                </thead>
                <tbody>
                  {vcfPreview.contacts.map((c, i) => (
                    <tr key={i}><td dir="auto">{c.name}</td><td>{c.phone || '—'}</td><td dir="auto">{c.org || '—'}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        <label className="check" htmlFor="cust-import-consent">
          <input
            id="cust-import-consent"
            type="checkbox"
            checked={consented}
            onChange={(e) => setConsented(e.target.checked)}
          />
          <span>I confirm these imported contacts (.vcf) explicitly agreed to receive WhatsApp bills and reminders (for CSV, use the <code>whatsapp_consent</code> column)</span>
        </label>

        <div className="actions">
          <button type="button" className="btn sec" disabled={!file || busy !== null} onClick={() => void runImport(true)}>
            {busy === 'check' ? 'Checking…' : 'Check file'}
          </button>
          <button type="button" className="btn" disabled={!file || busy !== null} onClick={() => void runImport(false)}>
            {busy === 'import' ? 'Importing…' : 'Import valid rows'}
          </button>
        </div>
      </div>

      {serverErr && <p role="alert" className="err">{serverErr}</p>}

      {result && (
        <div className="card" role="status">
          <h2>{result.dry_run ? 'Check result' : 'Import result'}</h2>
          <div className="import-stats">
            <span className="badge ok tabular">{result.rows_ok} rows OK</span>
            <span className={`badge tabular ${result.rows_with_errors > 0 ? 'bad' : 'plain'}`}>{result.rows_with_errors} with errors</span>
            <span className="badge plain tabular">{result.rows_total} total</span>
          </div>
          {result.errors.length > 0 && (
            <div className="tablewrap">
              <table className="simple">
                <caption className="sr-only">Customer import errors</caption>
                <thead>
                  <tr><th scope="col">Row</th><th scope="col">Column</th><th scope="col">Message</th></tr>
                </thead>
                <tbody>
                  {result.errors.map((err, i) => (
                    <tr key={i}><td className="tabular">{err.row}</td><td>{err.column ?? '—'}</td><td>{err.message}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
