import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { apiClient, refreshAccessToken, unwrap } from '@/api/client';
import { friendlyErrorMessage } from '@/api/errors';
import { queryKeys } from '@/api/queries/queryKeys';
import type { components } from '@/api/schema';
import { setSentryUser } from '@/lib/sentry';
import { useAuthStore } from '@/stores/authStore';

type LoginReq = components['schemas']['LoginRequest'];
type RegisterReq = components['schemas']['RegisterRequest'];
type TokenReq = components['schemas']['TokenRequest'];
type ForgotReq = components['schemas']['ForgotPasswordRequest'];
type ResetReq = components['schemas']['ResetPasswordRequest'];
type UpdateMeReq = components['schemas']['UpdateMeRequest'];

export function useMeQuery(enabled = true) {
  const accessToken = useAuthStore((s) => s.accessToken);
  const setUser = useAuthStore((s) => s.setUser);
  const setInitialized = useAuthStore((s) => s.setInitialized);

  return useQuery({
    queryKey: queryKeys.me,
    enabled: enabled && Boolean(accessToken),
    queryFn: async () => {
      const user = await unwrap(apiClient.GET('/api/v1/me'));
      setUser(user);
      setSentryUser(user.id);
      setInitialized(true);
      return user;
    },
    staleTime: 60_000,
  });
}

export async function bootstrapSession(): Promise<boolean> {
  const { accessToken, setInitialized } = useAuthStore.getState();
  if (accessToken) {
    setInitialized(true);
    return true;
  }
  const token = await refreshAccessToken();
  setInitialized(true);
  return Boolean(token);
}

export function useLoginMutation() {
  const queryClient = useQueryClient();
  const setAuth = useAuthStore((s) => s.setAuth);

  return useMutation({
    mutationFn: (body: LoginReq) => unwrap(apiClient.POST('/api/v1/auth/login', { body })),
    onSuccess: async (data) => {
      setAuth(data.access_token);
      await queryClient.invalidateQueries({ queryKey: queryKeys.me });
    },
    onError: (err) => {
      toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useRegisterMutation() {
  return useMutation({
    mutationFn: (body: RegisterReq) => unwrap(apiClient.POST('/api/v1/auth/register', { body })),
    onError: (err) => {
      toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useVerifyEmailMutation() {
  return useMutation({
    mutationFn: (body: TokenReq) => unwrap(apiClient.POST('/api/v1/auth/verify', { body })),
  });
}

export function useForgotPasswordMutation() {
  return useMutation({
    mutationFn: (body: ForgotReq) =>
      unwrap(apiClient.POST('/api/v1/auth/forgot-password', { body })),
  });
}

export function useResetPasswordMutation() {
  return useMutation({
    mutationFn: (body: ResetReq) =>
      unwrap(apiClient.POST('/api/v1/auth/reset-password', { body })),
  });
}

export function useLogoutMutation() {
  const queryClient = useQueryClient();
  const logout = useAuthStore((s) => s.logout);

  return useMutation({
    mutationFn: () => unwrap(apiClient.POST('/api/v1/auth/logout')),
    onSettled: () => {
      logout();
      setSentryUser(null);
      queryClient.clear();
    },
  });
}

export function useUpdateMeMutation() {
  const queryClient = useQueryClient();
  const setUser = useAuthStore((s) => s.setUser);

  return useMutation({
    mutationFn: (body: UpdateMeReq) => unwrap(apiClient.PATCH('/api/v1/me', { body })),
    onSuccess: (user) => {
      setUser(user);
      queryClient.setQueryData(queryKeys.me, user);
      toast.success('Profile updated');
    },
    onError: (err) => {
      toast.error(friendlyErrorMessage(err));
    },
  });
}

export function useDeleteAccountMutation() {
  const queryClient = useQueryClient();
  const logout = useAuthStore((s) => s.logout);

  return useMutation({
    mutationFn: () => unwrap(apiClient.DELETE('/api/v1/me')),
    onSuccess: () => {
      logout();
      setSentryUser(null);
      queryClient.clear();
      toast.success('Account deleted');
    },
    onError: (err) => {
      toast.error(friendlyErrorMessage(err));
    },
  });
}
