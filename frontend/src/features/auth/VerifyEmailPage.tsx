import { useEffect, useState } from 'react';
import { CheckCircle2, Loader2, XCircle } from 'lucide-react';
import { Link, useSearchParams } from 'react-router-dom';
import { useVerifyEmailMutation } from '@/api/queries/useAuth';
import { friendlyErrorMessage } from '@/api/errors';
import { Button } from '@/components/ui/button';
import { AuthLayout } from './AuthLayout';

export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get('token');
  const { mutateAsync } = useVerifyEmailMutation();
  const [status, setStatus] = useState<'idle' | 'loading' | 'success' | 'error'>(
    token ? 'loading' : 'idle',
  );
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!token) return;
    let active = true;
    mutateAsync({ token })
      .then(() => {
        if (active) setStatus('success');
      })
      .catch((err) => {
        if (active) {
          setStatus('error');
          setErrorMsg(friendlyErrorMessage(err));
        }
      });
    return () => {
      active = false;
    };
  }, [token, mutateAsync]);

  return (
    <AuthLayout title="Email verification" subtitle="Confirming your account address">
      <div className="space-y-4 text-center">
        {status === 'loading' && (
          <div className="flex flex-col items-center gap-3 py-4">
            <Loader2 className="h-8 w-8 animate-spin text-primary-600" aria-hidden="true" />
            <p className="text-small text-text-muted">Verifying your email…</p>
          </div>
        )}
        {status === 'success' && (
          <>
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-success-bg text-success">
              <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
            </div>
            <p className="text-small text-text-muted">
              Your email is verified! You are ready to build your first Brand Kit.
            </p>
            <Button asChild className="w-full">
              <Link to="/app">Go to dashboard</Link>
            </Button>
          </>
        )}
        {status === 'error' && (
          <>
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-danger-bg text-danger">
              <XCircle className="h-6 w-6" aria-hidden="true" />
            </div>
            <p className="text-small text-danger">{errorMsg || 'Invalid or expired link.'}</p>
            <Button asChild variant="outline" className="w-full">
              <Link to="/login">Back to sign in</Link>
            </Button>
          </>
        )}
        {status === 'idle' && (
          <>
            <p className="text-small text-text-muted">
              Open the verification link from your inbox to activate your account.
            </p>
            <Button asChild variant="outline" className="w-full">
              <Link to="/login">Back to sign in</Link>
            </Button>
          </>
        )}
      </div>
    </AuthLayout>
  );
}
