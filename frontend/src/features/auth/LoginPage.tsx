import { useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { z } from 'zod';
import { API_BASE_URL } from '@/api/client';
import { useLoginMutation } from '@/api/queries/useAuth';
import { ApiError } from '@/api/errors';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { AuthLayout } from './AuthLayout';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginForm = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const nextUrl = searchParams.get('next') || '/app';
  const loginMutation = useLoginMutation();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
    mode: 'onBlur',
  });

  const onSubmit = async (values: LoginForm) => {
    try {
      await loginMutation.mutateAsync(values);
      navigate(nextUrl, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        for (const [field, msg] of Object.entries(err.fieldErrors)) {
          if (field === 'email' || field === 'password') {
            setError(field, { message: msg });
          }
        }
      }
    }
  };

  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your CampaignCraft account">
      <div className="space-y-4">
        <Button asChild type="button" variant="outline" className="w-full">
          <a href={`${API_BASE_URL}/api/v1/auth/google/login`}>
            <span className="font-semibold">G</span>
            Continue with Google
          </a>
        </Button>

        <div className="relative flex items-center py-1">
          <div className="flex-grow border-t border-border" />
          <span className="mx-3 shrink text-caption text-text-subtle">or with email</span>
          <div className="flex-grow border-t border-border" />
        </div>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor="login-email">Email</Label>
            <Input
              id="login-email"
              type="email"
              autoComplete="email"
              placeholder="you@brand.in"
              error={Boolean(errors.email)}
              {...register('email')}
            />
            {errors.email && <p className="text-caption text-danger">{errors.email.message}</p>}
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="login-password">Password</Label>
              <Link
                to="/forgot-password"
                className="text-caption font-medium text-primary-600 hover:text-primary-700"
              >
                Forgot password?
              </Link>
            </div>
            <div className="relative">
              <Input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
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
            {errors.password && (
              <p className="text-caption text-danger">{errors.password.message}</p>
            )}
          </div>

          <Button type="submit" className="w-full" loading={loginMutation.isPending}>
            Sign in
          </Button>
        </form>

        <p className="text-center text-small text-text-muted">
          New here?{' '}
          <Link to="/signup" className="font-semibold text-primary-600 hover:text-primary-700">
            Create a free account
          </Link>
        </p>
      </div>
    </AuthLayout>
  );
}
