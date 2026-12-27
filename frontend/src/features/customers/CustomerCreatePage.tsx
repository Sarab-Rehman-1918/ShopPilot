import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { createCustomer } from '../../api/services';
import { Field } from '../../components/Field';
import { describeError } from '../../lib/errors';

type FieldErrors = Record<string, string>;

export function CustomerCreatePage() {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [name, setName] = useState('');
  const [customerType, setCustomerType] = useState<'regular' | 'shop'>('regular');
  const [businessName, setBusinessName] = useState('');
  const [phone, setPhone] = useState('');
  const [area, setArea] = useState('');
  // DEC-016: never default consent to opted_in; send only when shopkeeper explicitly confirms.
  const [consented, setConsented] = useState(false);
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [serverError, setServerError] = useState('');
  const [busy, setBusy] = useState(false);

  function validate(): FieldErrors {
    const errs: FieldErrors = {};
    if (!name.trim()) errs.name = 'Enter the customer name.';
    if (phone.trim() && !/^\+?\d{7,15}$/.test(phone.trim().replace(/[\s-]/g, ''))) {
      errs.phone = 'Enter a valid phone number (for example +923000000104).';
    }
    if (consented && !phone.trim()) {
      errs.consent = 'A customer needs a phone number before WhatsApp consent.';
    }
    return errs;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setServerError('');
    const errs = validate();
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;

    setBusy(true);
    try {
      const created = await createCustomer({
        name: name.trim(),
        customer_type: customerType,
        business_name: customerType === 'shop' ? (businessName.trim() || null) : undefined,
        phone: phone.trim() ? phone.trim().replace(/[\s-]/g, '') : null,
        area: area.trim() || null,
        consent: consented ? { status: 'opted_in', method: 'dashboard' } : undefined,
      });
      await qc.invalidateQueries({ queryKey: ['customers'] });
      navigate(`/customers/${created.id}`, { state: { note: `${created.name} added.` } });
    } catch (err) {
      setServerError(describeError(err, 'save the customer'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="customers-page">
      <Link className="link back" to="/customers">← Customers</Link>
      <div className="pagehead">
        <div>
          <h1>Add customer</h1>
          <p className="page-subtitle">Add a customer and optionally record explicit WhatsApp billing consent.</p>
        </div>
      </div>
      <form className="form card form-card" onSubmit={(e) => void onSubmit(e)} noValidate>
        <Field id="cust-name" label="Name *" value={name} error={fieldErrors.name} onChange={(e) => setName(e.target.value)} />

        <div className="field">
          <label htmlFor="cust-type">Customer type *</label>
          <select id="cust-type" value={customerType} onChange={(e) => setCustomerType(e.target.value as 'regular' | 'shop')}>
            <option value="regular">Regular</option>
            <option value="shop">Shop</option>
          </select>
        </div>

        {customerType === 'shop' && (
          <Field id="cust-biz" label="Business name" value={businessName} onChange={(e) => setBusinessName(e.target.value)} />
        )}

        <Field
          id="cust-phone"
          label="Phone (+92...)"
          type="tel"
          value={phone}
          error={fieldErrors.phone}
          onChange={(e) => setPhone(e.target.value)}
        />

        <Field id="cust-area" label="Area" value={area} onChange={(e) => setArea(e.target.value)} />

        <label className="check" htmlFor="cust-consent">
          <input
            id="cust-consent"
            type="checkbox"
            checked={consented}
            aria-invalid={fieldErrors.consent ? true : undefined}
            aria-describedby={fieldErrors.consent ? 'cust-consent-err' : undefined}
            onChange={(e) => setConsented(e.target.checked)}
          />
          <span>WhatsApp bills: customer explicitly agreed to receive bills and reminders</span>
        </label>
        {fieldErrors.consent && <p id="cust-consent-err" className="err">{fieldErrors.consent}</p>}

        {serverError && <p role="alert" className="err">{serverError}</p>}

        <div className="actions">
          <button className="btn" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save customer'}</button>
          <Link className="btn sec" to="/customers">Cancel</Link>
        </div>
      </form>
    </section>
  );
}

