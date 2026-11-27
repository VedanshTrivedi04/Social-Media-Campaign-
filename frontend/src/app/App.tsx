import { useEffect } from 'react';
import { RouterProvider } from 'react-router-dom';
import { initAnalytics } from '@/lib/analytics';
import { initSentry } from '@/lib/sentry';
import { AppProviders } from './providers';
import { router } from './router';

initSentry();

export function App() {
  useEffect(() => {
    initAnalytics();
  }, []);

  return (
    <AppProviders>
      <RouterProvider router={router} />
    </AppProviders>
  );
}
