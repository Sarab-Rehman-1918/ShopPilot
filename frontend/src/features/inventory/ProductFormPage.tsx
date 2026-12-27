import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { PRODUCT_UNITS } from '../../api/schemas';
import { createProduct, getProduct, listBrands, listCategories, patchProduct } from '../../api/services';
import { Field } from '../../components/Field';
import { ErrorState, LoadingState } from '../../components/States';
import { describeError } from '../../lib/errors';
import { stockLabel } from '../../lib/format';

type FieldErrors = Record<string, string>;

function parseSpecValue(raw: string): string | number | boolean {
  const s = raw.trim();
  if (s === 'true') return true;
  if (s === 'false') return false;
  if (s !== '' && !Number.isNaN(Number(s))) return Number(s);
  return s;
}

export function ProductFormPage() {
  const { id } = useParams();
  const productId = id ? Number(id) : null;
  const isEdit = productId !== null;
  const navigate = useNavigate();
  const qc = useQueryClient();

  const cats = useQuery({ queryKey: ['categories'], queryFn: listCategories, staleTime: Infinity, enabled: !isEdit });
  const brands = useQuery({ queryKey: ['brands'], queryFn: listBrands, staleTime: Infinity, enabled: !isEdit });
  const existing = useQuery({
    queryKey: ['product', productId],
    queryFn: () => getProduct(productId!),
    enabled: isEdit && Number.isFinite(productId),
  });

  const [categoryId, setCategoryId] = useState('');
  const [brandId, setBrandId] = useState('');
  const [model, setModel] = useState('');
  const [variant, setVariant] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [unit, setUnit] = useState('piece');
  const [retailPrice, setRetailPrice] = useState('');
  const [taxRatePct, setTaxRatePct] = useState('18');
  const [lowStock, setLowStock] = useState('');
  const [priceListDate, setPriceListDate] = useState('');
  const [trackSerial, setTrackSerial] = useState(false);
  const [aliasesText, setAliasesText] = useState('');
  const [specs, setSpecs] = useState<Record<string, string>>({});
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [serverError, setServerError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setFieldErrors({});
    setServerError('');
    if (!isEdit) {
      setCategoryId('');
      setBrandId('');
      setModel('');
      setVariant('');
      setDisplayName('');
      setUnit('piece');
      setRetailPrice('');
      setTaxRatePct('18');
      setLowStock('');
      setPriceListDate('');
      setTrackSerial(false);
      setAliasesText('');
      setSpecs({});
    }
  }, [isEdit, productId]);

  useEffect(() => {
    if (!existing.data) return;
    setRetailPrice(String(existing.data.retail_price));
    setLowStock(existing.data.low_stock_threshold === null ? '' : String(existing.data.low_stock_threshold));
    setPriceListDate(existing.data.price_list_date ?? '');
    setAliasesText(existing.data.aliases.join(', '));
  }, [existing.data]);

  const selectedCat = cats.data?.items.find((c) => String(c.id) === categoryId);

  function onCategoryChange(nextId: string) {
    setCategoryId(nextId);
    const cat = cats.data?.items.find((c) => String(c.id) === nextId);
    if (cat) {
      setUnit(cat.default_unit);
      setTrackSerial(cat.track_serial_default);
      setSpecs({});
    }
  }

  function validate(): FieldErrors {
    const errs: FieldErrors = {};
    const priceNum = Number(retailPrice);
    if (!retailPrice.trim() || !Number.isFinite(priceNum) || priceNum <= 0) {
      errs.retailPrice = 'Enter a retail price greater than 0.';
    }
    if (lowStock.trim()) {
      const n = Number(lowStock);
      if (!Number.isInteger(n) || n < 0) errs.lowStock = 'Enter a whole number 0 or greater.';
    }
    if (!isEdit) {
      if (!categoryId) errs.categoryId = 'Select a category.';
      if (!model.trim()) errs.model = 'Enter a model.';
      if (!displayName.trim()) errs.displayName = 'Enter a display name.';
      if (!unit || !PRODUCT_UNITS.includes(unit as (typeof PRODUCT_UNITS)[number])) {
        errs.unit = `Select a valid unit (${PRODUCT_UNITS.join(', ')}).`;
      }
      const taxNum = Number(taxRatePct);
      if (!taxRatePct.trim() || !Number.isFinite(taxNum) || taxNum < 0 || taxNum > 100) {
        errs.taxRatePct = 'Enter a tax % between 0 and 100.';
      }
    }
    return errs;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setServerError('');
    const errs = validate();
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;

    const aliases = aliasesText.split(',').map((s) => s.trim()).filter(Boolean);
    const threshold = lowStock.trim() ? Number(lowStock) : null;
    setBusy(true);
    try {
      if (isEdit && productId !== null) {
        await patchProduct(productId, {
          retail_price: Number(retailPrice),
          price_list_date: priceListDate.trim() || null,
          low_stock_threshold: threshold,
          aliases,
        });
        await Promise.all([
          qc.invalidateQueries({ queryKey: ['products'] }),
          qc.invalidateQueries({ queryKey: ['product', productId] }),
          qc.invalidateQueries({ queryKey: ['reports'] }),
        ]);
        navigate('/inventory', { state: { note: 'Product updated.' } });
      } else {
        const cleanSpecs: Record<string, string | number | boolean> = {};
        for (const [k, v] of Object.entries(specs)) {
          if (v.trim() !== '') cleanSpecs[k] = parseSpecValue(v);
        }
        const created = await createProduct({
          category_id: Number(categoryId),
          brand_id: brandId ? Number(brandId) : null,
          model: model.trim(),
          variant: variant.trim(),
          display_name: displayName.trim(),
          unit,
          specs: Object.keys(cleanSpecs).length ? cleanSpecs : undefined,
          retail_price: Number(retailPrice),
          tax_rate_pct: Number(taxRatePct),
          low_stock_threshold: threshold,
          track_serial: trackSerial,
          aliases: aliases.length ? aliases : undefined,
        });
        await Promise.all([
          qc.invalidateQueries({ queryKey: ['products'] }),
          qc.invalidateQueries({ queryKey: ['reports'] }),
        ]);
        navigate('/inventory', { state: { note: `${created.display_name} added.` } });
      }
    } catch (err) {
      setServerError(describeError(err, isEdit ? 'update the product' : 'save the product'));
    } finally {
      setBusy(false);
    }
  }

  if (isEdit && (!Number.isFinite(productId) || productId === null)) {
    return <section><Link className="link back" to="/inventory">← Inventory</Link><ErrorState message="Invalid product ID." onRetry={() => navigate('/inventory')} /></section>;
  }
  if ((isEdit && existing.isPending) || (!isEdit && (cats.isPending || brands.isPending))) {
    return <section><Link className="link back" to="/inventory">← Inventory</Link><LoadingState label="Loading product form" /></section>;
  }
  if (isEdit && existing.isError) {
    return <section><Link className="link back" to="/inventory">← Inventory</Link><ErrorState message={describeError(existing.error)} onRetry={() => void existing.refetch()} /></section>;
  }
  if (!isEdit && (cats.isError || brands.isError)) {
    const err = cats.error ?? brands.error;
    return <section><Link className="link back" to="/inventory">← Inventory</Link><ErrorState message={describeError(err)} onRetry={() => { void cats.refetch(); void brands.refetch(); }} /></section>;
  }

  const p = existing.data;
  const stockInfo = p ? stockLabel(p) : null;

  return (
    <section className="inventory-page">
      <Link className="link back" to="/inventory">← Inventory</Link>
      <div className="pagehead">
        <div>
          <h1>{isEdit ? 'Edit product' : 'Add product'}</h1>
          <p className="page-subtitle">
            {isEdit
              ? 'Update retail price, price list date, low-stock level, or aliases.'
              : 'Create a new product. Stock remains uncounted until recorded by stock movement.'}
          </p>
        </div>
      </div>

      {isEdit && p && (
        <div className="card">
          <h2 dir="auto">{p.display_name}</h2>
          <dl className="kv">
            <div><dt>Category</dt><dd>{p.category.name}</dd></div>
            <div><dt>Brand</dt><dd>{p.brand?.name ?? 'None'}</dd></div>
            <div><dt>Model</dt><dd dir="auto">{p.model}{p.variant ? ` (${p.variant})` : ''}</dd></div>
            <div><dt>Unit</dt><dd>{p.unit}</dd></div>
            <div><dt>Stock</dt><dd>{stockInfo && <span className={`badge ${stockInfo.tone}`}>{stockInfo.text}</span>}</dd></div>
            {p.warranty_text && <div><dt>Warranty</dt><dd dir="auto">{p.warranty_text}</dd></div>}
          </dl>
          <p className="muted">Stock cannot be edited here.</p>
        </div>
      )}

      <form className="form card form-card" onSubmit={(e) => void onSubmit(e)} noValidate>
        {!isEdit && (
          <>
            <div className="field">
              <label htmlFor="p-cat">Category *</label>
              <select
                id="p-cat"
                value={categoryId}
                aria-invalid={fieldErrors.categoryId ? true : undefined}
                aria-describedby={fieldErrors.categoryId ? 'p-cat-err' : undefined}
                onChange={(e) => onCategoryChange(e.target.value)}
              >
                <option value="">Select category</option>
                {cats.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              {fieldErrors.categoryId && <p id="p-cat-err" className="err">{fieldErrors.categoryId}</p>}
            </div>

            <div className="field">
              <label htmlFor="p-brand">Brand</label>
              <select id="p-brand" value={brandId} onChange={(e) => setBrandId(e.target.value)}>
                <option value="">No brand</option>
                {brands.data?.items.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            </div>

            <Field id="p-model" label="Model *" value={model} error={fieldErrors.model} onChange={(e) => setModel(e.target.value)} />
            <Field id="p-variant" label="Variant" value={variant} onChange={(e) => setVariant(e.target.value)} />
            <Field id="p-name" label="Display name *" value={displayName} error={fieldErrors.displayName} onChange={(e) => setDisplayName(e.target.value)} />

            <div className="field">
              <label htmlFor="p-unit">Unit *</label>
              <select
                id="p-unit"
                value={unit}
                aria-invalid={fieldErrors.unit ? true : undefined}
                aria-describedby={fieldErrors.unit ? 'p-unit-err' : undefined}
                onChange={(e) => setUnit(e.target.value)}
              >
                <option value="">Select unit</option>
                {PRODUCT_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
              </select>
              {fieldErrors.unit && <p id="p-unit-err" className="err">{fieldErrors.unit}</p>}
            </div>
          </>
        )}

        <Field
          id="p-price"
          label="Retail price, Rs incl. tax *"
          type="number"
          step="0.01"
          min="0.01"
          value={retailPrice}
          error={fieldErrors.retailPrice}
          onChange={(e) => setRetailPrice(e.target.value)}
        />

        {!isEdit && (
          <Field
            id="p-tax"
            label="Tax % *"
            type="number"
            step="0.1"
            min="0"
            max="100"
            value={taxRatePct}
            error={fieldErrors.taxRatePct}
            onChange={(e) => setTaxRatePct(e.target.value)}
          />
        )}

        {isEdit && (
          <Field
            id="p-price-date"
            label="Price list date"
            type="date"
            value={priceListDate}
            onChange={(e) => setPriceListDate(e.target.value)}
          />
        )}

        <Field
          id="p-low"
          label="Low-stock level"
          type="number"
          step="1"
          min="0"
          value={lowStock}
          error={fieldErrors.lowStock}
          onChange={(e) => setLowStock(e.target.value)}
        />

        {!isEdit && (
          <label className="check" htmlFor="p-serial">
            <input id="p-serial" type="checkbox" checked={trackSerial} onChange={(e) => setTrackSerial(e.target.checked)} />
            <span>Track serial numbers</span>
          </label>
        )}

        {!isEdit && selectedCat && selectedCat.spec_keys.length > 0 && (
          <div className="card">
            <h2>Category specs (optional)</h2>
            <div className="specs">
              {selectedCat.spec_keys.map((key) => (
                <Field
                  key={key}
                  id={`spec-${key}`}
                  label={key.replace(/_/g, ' ')}
                  value={specs[key] ?? ''}
                  onChange={(e) => setSpecs((prev) => ({ ...prev, [key]: e.target.value }))}
                />
              ))}
            </div>
          </div>
        )}

        <Field
          id="p-aliases"
          label="Other names (aliases, comma-separated)"
          value={aliasesText}
          onChange={(e) => setAliasesText(e.target.value)}
        />

        {!isEdit && (
          <div className="card">
            <p className="muted">Stock: <strong>Not counted yet</strong>. Stock cannot be set when adding a product.</p>
          </div>
        )}

        {serverError && <p role="alert" className="err">{serverError}</p>}

        <div className="actions">
          <button className="btn" type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save product'}</button>
          <Link className="btn sec" to="/inventory">Cancel</Link>
        </div>
      </form>
    </section>
  );
}

