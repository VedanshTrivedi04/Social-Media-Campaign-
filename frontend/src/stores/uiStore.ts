import { create } from 'zustand';
import { safeStorage } from '@/lib/storage';

export type CalendarViewMode = 'grid' | 'list' | 'kanban';

export interface CalendarFilters {
  platform: string;
  status: string;
  pillar: string;
  funnelStage: string;
}

interface UiState {
  sidebarCollapsed: boolean;
  calendarViewMode: CalendarViewMode;
  calendarFilters: CalendarFilters;
  commandPaletteOpen: boolean;
  shortcutsModalOpen: boolean;
  upgradeModalOpen: boolean;
  upgradeReason: string | null;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;
  setCalendarViewMode: (mode: CalendarViewMode) => void;
  setCalendarFilters: (filters: Partial<CalendarFilters>) => void;
  resetCalendarFilters: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setShortcutsModalOpen: (open: boolean) => void;
  openUpgradeModal: (reason?: string) => void;
  closeUpgradeModal: () => void;
}

const STORAGE_KEY = 'campaigncraft_ui_v1';

const DEFAULT_FILTERS: CalendarFilters = {
  platform: 'all',
  status: 'all',
  pillar: 'all',
  funnelStage: 'all',
};

function loadPersistedUi(): {
  sidebarCollapsed: boolean;
  calendarViewMode: CalendarViewMode;
} {
  const raw = safeStorage.getItem(STORAGE_KEY);
  if (!raw) return { sidebarCollapsed: false, calendarViewMode: 'grid' };
  try {
    const parsed = JSON.parse(raw) as Partial<{
      sidebarCollapsed: boolean;
      calendarViewMode: CalendarViewMode;
    }>;
    return {
      sidebarCollapsed: Boolean(parsed.sidebarCollapsed),
      calendarViewMode:
        parsed.calendarViewMode === 'list' || parsed.calendarViewMode === 'kanban'
          ? parsed.calendarViewMode
          : 'grid',
    };
  } catch {
    return { sidebarCollapsed: false, calendarViewMode: 'grid' };
  }
}

function persistUi(state: { sidebarCollapsed: boolean; calendarViewMode: CalendarViewMode }) {
  safeStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      sidebarCollapsed: state.sidebarCollapsed,
      calendarViewMode: state.calendarViewMode,
    }),
  );
}

const initial = loadPersistedUi();

export const useUiStore = create<UiState>((set) => ({
  sidebarCollapsed: initial.sidebarCollapsed,
  calendarViewMode: initial.calendarViewMode,
  calendarFilters: DEFAULT_FILTERS,
  commandPaletteOpen: false,
  shortcutsModalOpen: false,
  upgradeModalOpen: false,
  upgradeReason: null,
  setSidebarCollapsed: (sidebarCollapsed) =>
    set((s) => {
      persistUi({ sidebarCollapsed, calendarViewMode: s.calendarViewMode });
      return { sidebarCollapsed };
    }),
  toggleSidebar: () =>
    set((s) => {
      const next = !s.sidebarCollapsed;
      persistUi({ sidebarCollapsed: next, calendarViewMode: s.calendarViewMode });
      return { sidebarCollapsed: next };
    }),
  setCalendarViewMode: (calendarViewMode) =>
    set((s) => {
      persistUi({ sidebarCollapsed: s.sidebarCollapsed, calendarViewMode });
      return { calendarViewMode };
    }),
  setCalendarFilters: (filters) =>
    set((s) => ({ calendarFilters: { ...s.calendarFilters, ...filters } })),
  resetCalendarFilters: () => set({ calendarFilters: DEFAULT_FILTERS }),
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  setShortcutsModalOpen: (shortcutsModalOpen) => set({ shortcutsModalOpen }),
  openUpgradeModal: (reason) => set({ upgradeModalOpen: true, upgradeReason: reason ?? null }),
  closeUpgradeModal: () => set({ upgradeModalOpen: false, upgradeReason: null }),
}));
