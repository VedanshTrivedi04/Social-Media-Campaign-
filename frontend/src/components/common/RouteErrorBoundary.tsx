import { Link, useRouteError } from 'react-router-dom';
import { AlertOctagon, Home, RotateCw } from 'lucide-react';
import { Button } from '@/components/ui/button';

export function RouteErrorBoundary() {
  const error = useRouteError();
  const message = error instanceof Error ? error.message : 'An unexpected error occurred.';

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-background p-6 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-danger-bg text-danger">
        <AlertOctagon className="h-7 w-7" aria-hidden="true" />
      </div>
      <h1 className="font-display text-h1 font-bold text-text">Something went wrong</h1>
      <p className="mt-2 max-w-md text-small text-text-muted">{message}</p>
      <div className="mt-6 flex items-center gap-3">
        <Button variant="outline" onClick={() => window.location.reload()}>
          <RotateCw className="h-4 w-4" aria-hidden="true" />
          Reload page
        </Button>
        <Button asChild>
          <Link to="/app">
            <Home className="h-4 w-4" aria-hidden="true" />
            Go to dashboard
          </Link>
        </Button>
      </div>
    </main>
  );
}
