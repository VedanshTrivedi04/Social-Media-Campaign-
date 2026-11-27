import { useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { CheckCircle2, Eye, EyeOff } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { z } from 'zod';
import { useRegisterMutation } from '@/api/queries/useAuth';
import { ApiError } from '@/api/errors';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { trackEvent } from '@/lib/analytics';
import { AuthLayout } from './AuthLayout';

const signupSchema = z.object({
  name: z.string().trim().min(1, 'Name is required').max(160),
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters').max(128),
});

type SignupForm = z.infer<typeof signupSchema>;

function passwordStrength(pw: string): { score: number; label: string; color: string } {
  let score = 0;
  if (pw.length >= 8) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/\d/.test(pw)) score += 1;
  if (/[^A-Za-z0-9]/.test(pw)) score += 1;
  if (score <= 1) return { score, label: 'Weak', color: 'bg-danger' };
  if (score <= 2) return { score, label: 'Fair', color: 'bg-warning' };
  if (score === 3) return { score, label: 'Good', color: 'bg-info' };
  return { score, label: 'Strong', color: 'bg-success' };
}

export default function SignupPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [submittedEmail, setSubmittedEmail] = useState<string | null>(null);
  const registerMutation = useRegisterMutation();

  const {
    register,
    handleSubmit,
    watch,
    setError,
    formState: { errors },
  } = useForm<SignupForm>({
    resolver: zodResolver(signupSchema),
    mode: 'onBlur',
  });

  const pwValue = watch('password') || '';
  const strength = passwordStrength(pwValue);

  const onSubmit = async (values: SignupForm) => {
    try {
      await registerMutation.mutateAsync(values);
      trackEvent('signup_completed');
      setSubmittedEmail(values.email);
    } catch (err) {
      if (err instanceof ApiError) {
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (field === 'name' || field === 'email' || field === 'password') {
            setError(field, { message: msg });
          }
        }
      }
    }
  };

  if (submittedEmail) {
    return (
      <AuthLayout title="Check your email" subtitle="One quick step before we start">
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-success-bg text-success">
            <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
          </div>
          <p className="text-small text-text-muted">
            We sent a verification link to <strong className="text-text">{submittedEmail}</strong>.
            Open the link to activate your account and claim your free AI credits.
          </p>
          <Button asChild variant="outline" className="w-full">
            <Link to="/login">Back to sign in</Link>
          </Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Create your account" subtitle="Start with free AI campaign credits">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <div className="space-y-1.5">
          <Label htmlFor="signup-name">Full name</Label>
          <Input
            id="signup-name"
            placeholder="Ananya Rao"
            error={Boolean(errors.name)}
            {...register('name')}
          />
          {errors.name && <p className="text-caption text-danger">{errors.name.message}</p>}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="signup-email">Work email</Label>
          <Input
            id="signup-email"
            type="email"
            autoComplete="email"
            placeholder="ananya@kaveri.in"
            error={Boolean(errors.email)}
            {...register('email')}
          />
          {errors.email && <p className="text-caption text-danger">{errors.email.message}</p>}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="signup-password">Password</Label>
          <div className="relative">
            <Input
              id="signup-password"
              type={showPassword ? 'text' : 'password'}
              autoComplete="new-password"
              className="pr-10"
              error={Boolean(errors.password)}
              {...register('password')}
            />
            <button
              type="button"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword((v) => !v)}
              className="absolute right-2.5 top-2.5 rounded p-0.5 text-text-muted hover:text-text"
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
          {pwValue && (
            <div className="space-y-1 pt-1">
              <div className="grid grid-cols-4 gap-1">
                {[1, 2, 3, 4].map((step) => (
                  <div
                    key={step}
                    className={`h-1.5 rounded-full ${
                      strength.score >= step ? strength.color : 'bg-surface-muted'
                    }`}
                  />
                ))}
              </div>
              <p className="text-caption text-text-muted">Strength: {strength.label}</p>
            </div>
          )}
          {errors.password && <p className="text-caption text-danger">{errors.password.message}</p>}
        </div>

        <Button type="submit" className="w-full" loading={registerMutation.isPending}>
          Create account
        </Button>

        <p className="text-center text-small text-text-muted">
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-primary-600 hover:text-primary-700">
            Sign in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
