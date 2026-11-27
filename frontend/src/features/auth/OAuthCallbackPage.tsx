import { useEffect } from 'react';
import { Loader2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { bootstrapSession } from '@/api/queries/useAuth';
import { AuthLayout } from './AuthLayout';

/**
 * Where the API redirects after Google sign-in. The refresh cookie is already set, so
 * exchanging it for an access token completes the sign-in.
 */
export default function OAuthCallbackPage() {
  const navigate = useNavigate();

  useEffect(() => {
    let active = true;
    void bootstrapSession().then((signedIn) => {
      if (active) navigate(signedIn ? '/app' : '/login', { replace: true });
    });
    return () => {
      active = false;
    };
  }, [navigate]);

  return (
    <AuthLayout title="Signing you in" subtitle="Finishing Google sign-in">
      <div className="flex justify-center py-4" role="status" aria-label="Signing you in">
        <Loader2 className="h-8 w-8 animate-spin text-primary-600" aria-hidden="true" />
      </div>
    </AuthLayout>
  );
}
