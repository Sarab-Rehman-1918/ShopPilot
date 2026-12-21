import type { InputHTMLAttributes } from 'react';

type Props = { id: string; label: string; error?: string } & InputHTMLAttributes<HTMLInputElement>;

export function Field({ id, label, error, ...input }: Props) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-invalid={error ? true : undefined} aria-describedby={error ? `${id}-err` : undefined} {...input} />
      {error && <p id={`${id}-err`} className="err">{error}</p>}
    </div>
  );
}
