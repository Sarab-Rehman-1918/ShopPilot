import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, parseApiError, request, requestBlob, setUnauthorizedHandler } from './http';
import { clearSession, loadSession, saveSession } from '../features/auth/sessionStorageAdapter';
import { describeError } from '../lib/errors';
import { json, stubFetch } from '../test/utils';

describe('parseApiError', () => {
  it('parses ShopPilot backend error.details.fields and strips unexpected input values', () => {
    const err = parseApiError(422, {
      error: {
        code: 'invalid_data',
        message: 'Some fields are not valid',
        details: {
          fields: [
            { field: 'phone', code: 'invalid_format', message: 'Enter a valid phone number', input: '+92-SECRET' },
            { field: 'retail_price', code: 'too_small', message: 'Must be greater than 0' },
          ],
        },
      },
    });
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(err.code).toBe('invalid_data');
    expect(err.message).toBe('phone: Enter a valid phone number; retail_price: Must be greater than 0');
    expect(err.details).toEqual({
      fields: [
        { field: 'phone', code: 'invalid_format', message: 'Enter a valid phone number' },
        { field: 'retail_price', code: 'too_small', message: 'Must be greater than 0' },
      ],
    });
    expect(JSON.stringify(err.details)).not.toContain('SECRET');
    expect(describeError(err)).not.toContain('SECRET');
  });

  it('parses FastAPI {detail: [...]} fallback and never exposes input or ctx', () => {
    const err = parseApiError(422, {
      detail: [
        {
          loc: ['body', 'lines', 1, 'quantity'],
          msg: 'Input should be greater than 0',
          type: 'greater_than',
          input: 'SUPER-SECRET-VALUE',
          ctx: { gt: 0, secret: 'CTX-SECRET' },
        },
        {
          loc: ['query', 'from'],
          msg: 'Input should be a valid date',
          type: 'date_from_datetime_parsing',
          input: 'BAD-DATE-SECRET',
        },
      ],
    });
    expect(err.status).toBe(422);
    expect(err.code).toBe('invalid_data');
    expect(err.message).toBe('lines[1].quantity: Input should be greater than 0; from: Input should be a valid date');
    expect(err.details).toEqual({
      fields: [
        { field: 'lines[1].quantity', code: 'greater_than', message: 'Input should be greater than 0' },
        { field: 'from', code: 'date_from_datetime_parsing', message: 'Input should be a valid date' },
      ],
    });
    expect(JSON.stringify(err.details)).not.toContain('SECRET');
    expect(err.message).not.toContain('SECRET');
    expect(describeError(err)).not.toContain('SECRET');
  });

  it('preserves standard non-validation {error: {code, message}} bodies', () => {
    const err = parseApiError(409, {
      error: { code: 'already_exists', message: 'This phone number is already a customer', details: { customer_id: 4 } },
    });
    expect(err.status).toBe(409);
    expect(err.code).toBe('already_exists');
    expect(err.message).toBe('This phone number is already a customer');
    expect(err.details).toEqual({ customer_id: 4 });
  });

  it('falls back safely when error body does not match either shape', () => {
    const err = parseApiError(400, { unexpected: 'SECRET-BODY' });
    expect(err.code).toBe('unknown_error');
    expect(err.message).toBe('The server returned an error (HTTP 400).');
    expect(err.message).not.toContain('SECRET-BODY');
  });
});

describe('HTTP 401 session handling and error parsing integration', () => {
  beforeEach(() => {
    clearSession();
    saveSession('test-token-123', 3600);
  });

  afterEach(() => {
    setUnauthorizedHandler(null);
    clearSession();
    vi.restoreAllMocks();
  });

  it('clears the session and calls the unauthorized handler on HTTP 401 from request()', async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    stubFetch(() => json({ error: { code: 'not_logged_in', message: 'Your login has expired' } }, 401));

    await expect(request('/auth/me')).rejects.toMatchObject({ status: 401, code: 'not_logged_in' });
    expect(loadSession()).toBeNull();
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it('clears the session and calls the unauthorized handler on HTTP 401 from requestBlob()', async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    stubFetch(() => json({ error: { code: 'not_logged_in', message: 'Please log in first' } }, 401));

    await expect(requestBlob('/bills/1/pdf')).rejects.toMatchObject({ status: 401, code: 'not_logged_in' });
    expect(loadSession()).toBeNull();
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it('does not clear the session on HTTP 403', async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    stubFetch(() => json({ error: { code: 'forbidden', message: 'Not allowed' } }, 403));

    await expect(request('/products')).rejects.toMatchObject({ status: 403, code: 'forbidden' });
    expect(loadSession()?.token).toBe('test-token-123');
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it('parses FastAPI 422 {detail: [...]} through request() without leaking input', async () => {
    stubFetch(() => json({
      detail: [{ loc: ['body', 'retail_price'], msg: 'Input should be greater than 0', type: 'greater_than', input: -999 }],
    }, 422));

    await expect(request('/products', { method: 'POST', body: {} })).rejects.toMatchObject({
      status: 422,
      code: 'invalid_data',
      message: 'retail_price: Input should be greater than 0',
    });
  });

  it('parses ShopPilot 422 error.details.fields through request()', async () => {
    stubFetch(() => json({
      error: {
        code: 'invalid_data',
        message: 'Some fields are not valid',
        details: { fields: [{ field: 'consent', code: 'phone_needed', message: 'A customer needs a phone number before WhatsApp consent' }] },
      },
    }, 422));

    await expect(request('/customers', { method: 'POST', body: {} })).rejects.toMatchObject({
      status: 422,
      code: 'invalid_data',
      message: 'consent: A customer needs a phone number before WhatsApp consent',
    });
  });
});

