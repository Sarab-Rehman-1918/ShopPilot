import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { ErrorState, LoadingState } from '../../components/States';
import { useAuth } from './AuthContext';

export function RequireAuth() {
  const { state, retry } = useAuth();
  const loc = useLocation();
  if (state.status === 'loading') return <LoadingState label="Restoring your session" />;
  if (state.status === 'error') return <ErrorState message={state.message} onRetry={retry} />;
  if (state.status === 'anon') return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <Outlet />;
}
