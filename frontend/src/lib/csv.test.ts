import { describe, expect, it } from 'vitest';
import { findProductCsvBlockers, isSafeWhatsAppUrl, parseCsvPreview, parseVcfPreview } from './csv';

describe('csv and vcf helpers', () => {
  it('parses quoted fields and escaped quotes safely', () => {
    const csv = 'Display name,Unit,Price\n"AC ""Split"" 1.5T",set,150000\nFan,piece,15000\n';
    const preview = parseCsvPreview(csv);
    expect(preview.headers).toEqual(['Display name', 'Unit', 'Price']);
    expect(preview.totalRows).toBe(2);
    expect(preview.rows[0]).toEqual(['AC "Split" 1.5T', 'set', '150000']);
  });

  it('flags bad prices and missing or invalid units in product CSVs using file line numbers', () => {
    const csv = [
      'Model,Unit,Retail price incl. tax (Rs)',
      'AC-12,set,120000',
      'FN-100,,0',
      'CB-1,kg,-50',
    ].join('\n');
    const issues = findProductCsvBlockers(csv);
    expect(issues).toEqual([
      { row: 3, column: 'Retail price incl. tax (Rs)', message: 'Price must be more than 0' },
      { row: 3, column: 'Unit', message: 'Unit must be one of: piece, set, pair, box, dozen, metre, job' },
      { row: 4, column: 'Retail price incl. tax (Rs)', message: 'Price must be more than 0' },
      { row: 4, column: 'Unit', message: 'Unit must be one of: piece, set, pair, box, dozen, metre, job' },
    ]);
  });

  it('parses vCard contacts for preview including folded lines, N fallback, and first TEL only', () => {
    const vcf = [
      'BEGIN:VCARD',
      'VERSION:3.0',
      'FN:Usman',
      '  Raza',
      'ORG:Raza Electronics',
      'TEL;TYPE=CELL:+923000000102',
      'TEL;TYPE=HOME:+923009999999',
      'END:VCARD',
      'BEGIN:VCARD',
      'VERSION:3.0',
      'N:Khan;Ali;;;',
      'TEL:+923001112233',
      'END:VCARD',
    ].join('\n');
    const res = parseVcfPreview(vcf);
    expect(res.total).toBe(2);
    expect(res.contacts[0]).toEqual({ name: 'Usman Raza', phone: '+923000000102', org: 'Raza Electronics' });
    expect(res.contacts[1]).toEqual({ name: 'Ali Khan', phone: '+923001112233', org: '' });
  });

  it('accepts only https://wa.me URLs for reminder links', () => {
    expect(isSafeWhatsAppUrl('https://wa.me/923000000102?text=Hello')).toBe(true);
    expect(isSafeWhatsAppUrl('javascript:alert(1)')).toBe(false);
    expect(isSafeWhatsAppUrl('https://evil.example/wa.me')).toBe(false);
  });
});

