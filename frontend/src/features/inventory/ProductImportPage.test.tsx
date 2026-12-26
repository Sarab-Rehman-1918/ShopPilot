import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import importFixture from '../../mocks/fixtures/products_import_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { ProductImportPage } from './ProductImportPage';

describe('ProductImportPage', () => {
  it('blocks bad prices and missing units, previews rows, checks via dry_run, and passes axe', async () => {
    let lastQuery = '';
    stubFetch((u) => {
      lastQuery = u.search;
      return json({ ...importFixture, dry_run: u.searchParams.get('dry_run') !== 'false' });
    });

    const { container } = renderApp(<ProductImportPage />);
    expect(await axe(container)).toHaveNoViolations();

    const badFile = new File(
      ['Model,Unit,Retail price incl. tax (Rs)\nAC-12,set,120000\nFN-100,,0\n'],
      'bad.csv',
      { type: 'text/csv' },
    );
    await userEvent.upload(screen.getByLabelText(/Choose a \.csv file/), badFile);

    expect(await screen.findByText(/Fix bad prices or missing units before importing/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Import valid rows' })).toBeDisabled();

    await userEvent.click(screen.getByRole('button', { name: 'Check file' }));
    expect(await screen.findByText(/rows OK/)).toBeInTheDocument();
    expect(screen.getByText('Price must be more than 0')).toBeInTheDocument();
    expect(lastQuery).toBe('?dry_run=true');

    const goodFile = new File(
      ['Model,Unit,Retail price incl. tax (Rs)\nAC-12,set,120000\n'],
      'good.csv',
      { type: 'text/csv' },
    );
    await userEvent.upload(screen.getByLabelText(/Choose a \.csv file/), goodFile);
    const importBtn = screen.getByRole('button', { name: 'Import valid rows' });
    expect(importBtn).toBeEnabled();
    await userEvent.click(importBtn);
    expect(await screen.findByText('Import result')).toBeInTheDocument();
    expect(lastQuery).toBe('?dry_run=false');
  });

  it('rejects non-CSV files before upload', async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderApp(<ProductImportPage />);
    const txt = new File(['hello'], 'notes.txt', { type: 'text/plain' });
    await user.upload(screen.getByLabelText(/Choose a \.csv file/), txt);
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a .csv file.');
  });

  it('shows official CSV column headers and handles nullable server error columns', async () => {
    stubFetch(() => json({
      dry_run: true,
      rows_total: 1,
      rows_ok: 0,
      rows_with_errors: 1,
      errors: [{ row: 2, column: null, message: 'Database refused this row' }],
    }));

    renderApp(<ProductImportPage />);
    expect(screen.getByText('category, model, display_name, retail_price')).toBeInTheDocument();

    const csvFile = new File(
      ['category,model,display_name,retail_price\nFan,FN-1,Test Fan,5000\n'],
      'products.csv',
      { type: 'text/csv' },
    );
    await userEvent.upload(screen.getByLabelText(/Choose a \.csv file/), csvFile);
    await userEvent.click(screen.getByRole('button', { name: 'Check file' }));

    expect(await screen.findByText('Database refused this row')).toBeInTheDocument();
    expect(screen.getByText('—')).toBeInTheDocument();
  });
});

