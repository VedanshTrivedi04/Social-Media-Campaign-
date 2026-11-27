import { create } from 'zustand';
import type { components } from '@/api/schema';

export type User = components['schemas']['UserResponse'];

interface AuthState {
  accessToken: string | null;
  user: User | null;
  isInitialized: boolean;
  setAccessToken: (token: string | null) => void;
  setUser: (user: User | null) => void;
  setAuth: (token: string, user?: User | null) => void;
  setInitialized: (value: boolean) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  isInitialized: false,
  setAccessToken: (accessToken) => set({ accessToken }),
  setUser: (user) => set({ user }),
  setAuth: (accessToken, user) =>
    set((state) => ({
      accessToken,
      user: user !== undefined ? user : state.user,
      isInitialized: true,
    })),
  setInitialized: (isInitialized) => set({ isInitialized }),
  logout: () => set({ accessToken: null, user: null, isInitialized: true }),
}));
