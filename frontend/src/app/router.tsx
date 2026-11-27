import { lazy, Suspense } from 'react';
import { createBrowserRouter, Outlet } from 'react-router-dom';
import { CommandPalette } from '@/components/common/CommandPalette';
import { NotFoundPage } from '@/components/common/NotFoundPage';
import { RouteErrorBoundary } from '@/components/common/RouteErrorBoundary';
import { AppShell } from '@/components/layout/AppShell';
import { Skeleton } from '@/components/ui/skeleton';
import { ProtectedRoute } from '@/features/auth/ProtectedRoute';

const LandingPage = lazy(() => import('@/features/marketing/LandingPage'));
const PricingPage = lazy(() => import('@/features/marketing/PricingPage'));
const LoginPage = lazy(() => import('@/features/auth/LoginPage'));
const SignupPage = lazy(() => import('@/features/auth/SignupPage'));
const ForgotPasswordPage = lazy(() => import('@/features/auth/ForgotPasswordPage'));
const ResetPasswordPage = lazy(() => import('@/features/auth/ResetPasswordPage'));
const VerifyEmailPage = lazy(() => import('@/features/auth/VerifyEmailPage'));
const OAuthCallbackPage = lazy(() => import('@/features/auth/OAuthCallbackPage'));

const DashboardPage = lazy(() => import('@/features/dashboard/DashboardPage'));
const BrandsListPage = lazy(() => import('@/features/brand-kit/BrandsListPage'));
const BrandKitPage = lazy(() => import('@/features/brand-kit/BrandKitPage'));
const CampaignWizardPage = lazy(() => import('@/features/campaign-wizard/CampaignWizardPage'));
const GeneratingPage = lazy(() => import('@/features/generation/GeneratingPage'));
const CampaignWorkspacePage = lazy(() => import('@/features/calendar/CampaignWorkspacePage'));
const AssetsPage = lazy(() => import('@/features/assets/AssetsPage'));
const SettingsPage = lazy(() => import('@/features/settings/SettingsPage'));
const BillingPage = lazy(() => import('@/features/billing/BillingPage'));
const UiGalleryPage = lazy(() => import('@/features/dev/UiGalleryPage'));

function RootLayout() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background p-6">
          <Skeleton className="h-10 w-48" />
        </div>
      }
    >
      <Outlet />
      <CommandPalette />
    </Suspense>
  );
}

export const router = createBrowserRouter([
  {
    element: <RootLayout />,
    errorElement: <RouteErrorBoundary />,
    children: [
      { path: '/', element: <LandingPage /> },
      { path: '/pricing', element: <PricingPage /> },
      { path: '/login', element: <LoginPage /> },
      { path: '/signup', element: <SignupPage /> },
      { path: '/forgot-password', element: <ForgotPasswordPage /> },
      { path: '/reset-password', element: <ResetPasswordPage /> },
      { path: '/verify-email', element: <VerifyEmailPage /> },
      { path: '/verify', element: <VerifyEmailPage /> },
      { path: '/auth/callback', element: <OAuthCallbackPage /> },
      ...(import.meta.env.DEV ? [{ path: '/dev/ui', element: <UiGalleryPage /> }] : []),
      {
        path: '/app',
        element: <ProtectedRoute />,
        children: [
          {
            element: <AppShell />,
            children: [
              { index: true, element: <DashboardPage /> },
              { path: 'brands', element: <BrandsListPage /> },
              { path: 'brands/new', element: <BrandKitPage /> },
              { path: 'brands/:id', element: <BrandKitPage /> },
              { path: 'campaigns', element: <DashboardPage /> },
              { path: 'campaigns/new', element: <CampaignWizardPage /> },
              { path: 'campaigns/:id/generating', element: <GeneratingPage /> },
              { path: 'campaigns/:id', element: <CampaignWorkspacePage /> },
              { path: 'assets', element: <AssetsPage /> },
              { path: 'settings', element: <SettingsPage /> },
              { path: 'billing', element: <BillingPage /> },
            ],
          },
        ],
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
