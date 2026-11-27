import { useState } from 'react';
import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { toast } from 'sonner';
import { z } from 'zod';
import { useResetPasswordMutation } from '@/api/queries/useAuth';
import { friendlyErrorMessage } from '@/api/errors';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { AuthLayout } from './AuthLayout';

const schema = z.object({
  token: z.string().min(10, 'Invalid or missing reset token'),
  password: z.string().min(8, 'Password must be at least 8 characters').max(128),
});

export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const mutation = useResetPasswordMutation();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<{ token: string; password: string }>({
    resolver: zodResolver(schema),
    defaultValues: { token: params.get('token') ?? '', password: '' },
    mode: 'onBlur',
  });

  const onSubmit = async (values: { token: string; password: string }) => {
    setErrorMsg(null);
    try {
      await mutation.mutateAsync(values);
      toast.success('Password updated. Please sign in.');
      navigate('/login', { replace: true });
    } catch (err) {
      setErrorMsg(friendlyErrorMessage(err));
    }
  };

  return (
    <AuthLayout title="Choose a new password" subtitle="Enter a strong password for your account">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        {!params.get('token') && (
          <div className="space-y-1.5">
            <Label htmlFor="reset-token">Reset token</Label>
            <Input id="reset-token" {...register('token')} error={Boolean(errors.token)} />
            {errors.token && <p className="text-caption text-danger">{errors.token.message}</p>}
          </div>
        )}
        <div className="space-y-1.5">
          <Label htmlFor="reset-password">New password</Label>
          <Input
            id="reset-password"
            type="password"
            {...register('password')}
            error={Boolean(errors.password)}
          />
          {errors.password && <p className="text-caption text-danger">{errors.password.message}</p>}
        </div>
        {errorMsg && <p className="text-caption text-danger">{errorMsg}</p>}
        <Button type="submit" className="w-full" loading={mutation.isPending}>
          Reset password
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
