import { useEffect, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { bootstrapSession, useMeQuery } from '@/api/queries/useAuth';
import { Skeleton } from '@/components/ui/skeleton';
import { useAuthStore } from '@/stores/authStore';

let bootstrapPromise: Promise<boolean> | null = null;

export function ProtectedRoute() {
  const location = useLocation();
  const accessToken = useAuthStore((s) => s.accessToken);
  const isInitialized = useAuthStore((s) => s.isInitialized);
  const [bootstrapping, setBootstrapping] = useState(!isInitialized && !accessToken);

  useEffect(() => {
    if (!isInitialized && !accessToken) {
      if (!bootstrapPromise) {
        bootstrapPromise = bootstrapSession().finally(() => {
          bootstrapPromise = null;
        });
      }
      void bootstrapPromise.finally(() => setBootstrapping(false));
    }
  }, [isInitialized, accessToken]);

  useMeQuery(Boolean(accessToken));

  if (bootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background p-6">
        <div className="w-full max-w-md space-y-3">
          <Skeleton className="h-8 w-48" />
          <Skeleton className="h-24 w-full" />
        </div>
      </div>
    );
  }

  if (!accessToken) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return <Outlet />;
}
