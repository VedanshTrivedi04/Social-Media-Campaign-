import { Suspense } from 'react';
import { Outlet } from 'react-router-dom';
import { OfflineBanner } from '@/components/common/OfflineBanner';
import { UpgradeModal } from '@/components/common/UpgradeModal';
import { Skeleton } from '@/components/ui/skeleton';
import { MobileNav } from './MobileNav';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';

export function AppShell() {
  return (
    <div className="flex min-h-screen bg-background text-text">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-control focus:bg-primary-600 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <OfflineBanner />
        <Topbar />
        <main id="main-content" className="mx-auto w-full max-w-[1280px] flex-1 p-4 pb-24 sm:p-6 md:pb-8 lg:p-8">
          <Suspense
            fallback={
              <div className="space-y-4">
                <Skeleton className="h-9 w-64" />
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <Skeleton className="h-28" />
                  <Skeleton className="h-28" />
                  <Skeleton className="h-28" />
                  <Skeleton className="h-28" />
                </div>
                <Skeleton className="h-64 w-full" />
              </div>
            }
          >
            <Outlet />
          </Suspense>
        </main>
        <MobileNav />
      </div>
      <UpgradeModal />
    </div>
  );
}
