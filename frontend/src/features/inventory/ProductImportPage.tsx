import { useState, type ChangeEvent } from 'react';
import { Link } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import type { ImportResult } from '../../api/schemas';
import { importProducts } from '../../api/services';
import {
  findProductCsvBlockers,
  MAX_IMPORT_BYTES,
  parseCsvPreview,
  PRODUCT_CSV_OPTIONAL,
  PRODUCT_CSV_REQUIRED,
  readFileText,
  type CsvPreview,
  type CsvRowIssue,
} from '../../lib/csv';
import { describeError } from '../../lib/errors';

export function ProductImportPage() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<CsvPreview | null>(null);
  const [blockers, setBlockers] = useState<CsvRowIssue[]>([]);
  const [fileErr, setFileErr] = useState('');
  const [serverErr, setServerErr] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState<'check' | 'import' | null>(null);

  async function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    setFileErr('');
    setServerErr('');
    setResult(null);
    setPreview(null);
    setBlockers([]);
    const f = e.target.files?.[0] ?? null;
    if (!f) { setFile(null); return; }
    if (!f.name.toLowerCase().endsWith('.csv')) {
      setFile(null);
      setFileErr('Choose a .csv file.');
      return;
    }
    if (f.size === 0 || f.size > MAX_IMPORT_BYTES) {
      setFile(null);
      setFileErr('The CSV file must be between 1 byte and 5 MB.');
      return;
    }
    const text = await readFileText(f);
    const parsed = parseCsvPreview(text, 20);
    if (parsed.headers.length === 0 || parsed.totalRows === 0) {
      setFile(null);
      setFileErr('The CSV file has no data rows.');
      return;
    }
    setFile(f);
    setPreview(parsed);
    setBlockers(findProductCsvBlockers(text));
  }

  async function runImport(dryRun: boolean) {
    if (!file) return;
    if (!dryRun && blockers.length > 0) return;
    setBusy(dryRun ? 'check' : 'import');
    setServerErr('');
    try {
      const res = await importProducts(file, dryRun);
      setResult(res);
      if (!dryRun) {
        await Promise.all([
          qc.invalidateQueries({ queryKey: ['products'] }),
          qc.invalidateQueries({ queryKey: ['product'] }),
          qc.invalidateQueries({ queryKey: ['brands'] }),
          qc.invalidateQueries({ queryKey: ['reports'] }),
        ]);
      }
    } catch (err) {
      setServerErr(describeError(err, dryRun ? 'check the CSV file' : 'import the CSV file'));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="inventory-page">
      <Link className="link back" to="/inventory">← Inventory</Link>
      <div className="pagehead">
        <div>
          <h1>Import products from CSV</h1>
          <p className="page-subtitle">Upload a UTF-8 CSV file to validate rows before importing.</p>
        </div>
      </div>

      <div className="card">
        <h2>Expected CSV columns</h2>
        <p className="muted csv-hint">
          <strong>Required:</strong> <code>{PRODUCT_CSV_REQUIRED.join(', ')}</code>
        </p>
        <p className="muted csv-hint">
          <strong>Optional:</strong> <code>{PRODUCT_CSV_OPTIONAL.join(', ')}</code>
        </p>
        <p className="muted csv-hint">
          Row 1 is the header row; data rows start at row 2. Existing products update price/details without overwriting counted stock.
        </p>
      </div>

      <div className="card">
        <div className="field">
          <label htmlFor="prod-csv">1. Choose a .csv file</label>
          <input id="prod-csv" type="file" accept=".csv,text/csv" onChange={(e) => void onFileChange(e)} />
          {fileErr && <p role="alert" className="err">{fileErr}</p>}
        </div>

        {preview && (
          <>
            <p className="muted">
              Showing {preview.rows.length} of {preview.totalRows} data rows{preview.truncated ? ' (first 20)' : ''}.
            </p>
            <div className="tablewrap">
              <table className="simple">
                <caption className="sr-only">CSV preview</caption>
                <thead>
                  <tr>{preview.headers.map((h, i) => <th key={i} scope="col">{h || `Column ${i + 1}`}</th>)}</tr>
                </thead>
                <tbody>
                  {preview.rows.map((r, ri) => (
                    <tr key={ri}>{preview.headers.map((_, ci) => <td key={ci} dir="auto">{r[ci] ?? ''}</td>)}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        {blockers.length > 0 && (
          <div role="alert" className="warnbox">
            <strong>Fix bad prices or missing units before importing ({blockers.length} issue{blockers.length === 1 ? '' : 's'} found):</strong>
            <ul>
              {blockers.slice(0, 10).map((b, i) => (
                <li key={i}>Row {b.row} · {b.column}: {b.message}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="actions">
          <button
            type="button"
            className="btn sec"
            disabled={!file || busy !== null}
            onClick={() => void runImport(true)}
          >
            {busy === 'check' ? 'Checking…' : 'Check file'}
          </button>
          <button
            type="button"
            className="btn"
            disabled={!file || blockers.length > 0 || busy !== null}
            onClick={() => void runImport(false)}
          >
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
                <caption className="sr-only">Import row errors</caption>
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
