import { useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { MailCheck } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { z } from 'zod';
import { useForgotPasswordMutation } from '@/api/queries/useAuth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { AuthLayout } from './AuthLayout';

const schema = z.object({
  email: z.string().email('Enter a valid email address'),
});

export default function ForgotPasswordPage() {
  const [sentTo, setSentTo] = useState<string | null>(null);
  const mutation = useForgotPasswordMutation();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<{ email: string }>({ resolver: zodResolver(schema), mode: 'onBlur' });

  const onSubmit = async (values: { email: string }) => {
    await mutation.mutateAsync(values);
    setSentTo(values.email);
  };

  if (sentTo) {
    return (
      <AuthLayout title="Check your email" subtitle="Password reset link sent">
        <div className="space-y-4 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary-50 text-primary-600">
            <MailCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <p className="text-small text-text-muted">
            If an account exists for <strong className="text-text">{sentTo}</strong>, we have sent a
            reset link.
          </p>
          <Button asChild variant="outline" className="w-full">
            <Link to="/login">Back to sign in</Link>
          </Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="Reset password" subtitle="We will email you a secure reset link">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <div className="space-y-1.5">
          <Label htmlFor="forgot-email">Email</Label>
          <Input
            id="forgot-email"
            type="email"
            placeholder="you@brand.in"
            error={Boolean(errors.email)}
            {...register('email')}
          />
          {errors.email && <p className="text-caption text-danger">{errors.email.message}</p>}
        </div>
        <Button type="submit" className="w-full" loading={mutation.isPending}>
          Send reset link
        </Button>
        <p className="text-center text-small text-text-muted">
          <Link to="/login" className="font-medium text-primary-600 hover:text-primary-700">
            Back to sign in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
