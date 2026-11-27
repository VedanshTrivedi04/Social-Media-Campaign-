import { Link } from 'react-router-dom';
import { ArrowLeft, SearchX } from 'lucide-react';
import { Button } from '@/components/ui/button';

export function NotFoundPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-background p-6 text-center">
      <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-primary-50 text-primary-600">
        <SearchX className="h-7 w-7" aria-hidden="true" />
      </div>
      <p className="text-caption font-semibold uppercase tracking-wider text-primary-600">404</p>
      <h1 className="mt-1 font-display text-h1 font-bold text-text">Page not found</h1>
      <p className="mt-2 max-w-md text-small text-text-muted">
        The page you are looking for does not exist or has been moved.
      </p>
      <Button asChild className="mt-6">
        <Link to="/app">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back to dashboard
        </Link>
      </Button>
    </main>
  );
}
