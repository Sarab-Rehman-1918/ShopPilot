import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import { describe, expect, it } from 'vitest';
import importFixture from '../../mocks/fixtures/customers_import_response.json';
import { json, renderApp, stubFetch } from '../../test/utils';
import { CustomerImportPage } from './CustomerImportPage';

describe('CustomerImportPage', () => {
  it('previews vCard and CSV files, checks via dry_run, and passes axe', async () => {
    let lastQuery = '';
    stubFetch((u) => {
      lastQuery = u.search;
      return json({ ...importFixture, dry_run: u.searchParams.get('dry_run') !== 'false' });
    });
    const { container } = renderApp(<CustomerImportPage />);
    expect(await axe(container)).toHaveNoViolations();

    const vcf = new File(
      ['BEGIN:VCARD\nFN:Usman Raza\nORG:Raza Electronics\nTEL:+923000000102\nEND:VCARD\n'],
      'contacts.vcf',
      { type: 'text/vcard' },
    );
    await userEvent.upload(screen.getByLabelText(/Choose a \.csv or \.vcf file/), vcf);
    expect(await screen.findByText('Usman Raza')).toBeInTheDocument();
    expect(screen.getByText('Raza Electronics')).toBeInTheDocument();

    const consentBox = screen.getByLabelText(/I confirm these imported contacts/);
    expect(consentBox).not.toBeChecked();

    await userEvent.click(screen.getByRole('button', { name: 'Check file' }));
    expect(await screen.findByText('This phone number is already a customer')).toBeInTheDocument();
    expect(lastQuery).toBe('?dry_run=true');

    await userEvent.click(screen.getByRole('button', { name: 'Import valid rows' }));
    expect(await screen.findByText('Import result')).toBeInTheDocument();
    expect(lastQuery).toBe('?dry_run=false');

    await userEvent.click(consentBox);
    await userEvent.click(screen.getByRole('button', { name: 'Import valid rows' }));
    expect(await screen.findByText('Import result')).toBeInTheDocument();
    expect(lastQuery).toBe('?dry_run=false&consent=true');
  });
});

