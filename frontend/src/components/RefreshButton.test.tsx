import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { RefreshButton } from './RefreshButton';

describe('RefreshButton', () => {
  it('calls onClick when idle and does not show Updating text', async () => {
    const onClick = vi.fn();
    render(<RefreshButton isFetching={false} onClick={onClick} label="Refresh orders" />);
    const btn = screen.getByRole('button', { name: 'Refresh orders' });
    expect(btn).toBeEnabled();
    expect(screen.queryByText('Updating…')).toBeNull();
    await userEvent.click(btn);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it('disables the button and shows subtle Updating text during background refetch', () => {
    render(<RefreshButton isFetching isPending={false} onClick={vi.fn()} label="Refresh orders" />);
    expect(screen.getByRole('button', { name: 'Refresh orders' })).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('Updating…');
  });

  it('disables the button without showing Updating text during initial pending load', () => {
    render(<RefreshButton isFetching isPending onClick={vi.fn()} label="Refresh orders" />);
    expect(screen.getByRole('button', { name: 'Refresh orders' })).toBeDisabled();
    expect(screen.queryByText('Updating…')).toBeNull();
  });
});

