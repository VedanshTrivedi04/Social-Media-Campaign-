import { NavLink } from 'react-router-dom';
import {
  ChevronLeft,
  ChevronRight,
  Image as ImageIcon,
  Layers,
  LayoutDashboard,
  Megaphone,
  Settings,
  Sparkles,
} from 'lucide-react';
import { CreditsMeter } from '@/components/common/CreditsMeter';
import { cn } from '@/lib/cn';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

const NAV_ITEMS = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/app/brands', label: 'Brands', icon: Layers, end: false },
  { to: '/app/campaigns', label: 'Campaigns', icon: Megaphone, end: false },
  { to: '/app/assets', label: 'Assets', icon: ImageIcon, end: false },
  { to: '/app/settings', label: 'Settings', icon: Settings, end: false },
];

export function Sidebar() {
  const collapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useUiStore((s) => s.toggleSidebar);
  const user = useAuthStore((s) => s.user);

  return (
    <aside
      aria-label="Primary navigation"
      className={cn(
        'hidden md:flex flex-col border-r border-border bg-surface transition-all duration-200 ease-out shrink-0',
        collapsed ? 'w-[72px]' : 'w-60',
      )}
    >
      <div className="flex h-16 items-center justify-between border-b border-border px-4">
        <NavLink to="/app" className="flex items-center gap-2.5 overflow-hidden">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-control bg-gradient-brand text-white shadow-sm">
            <Sparkles className="h-4 w-4" aria-hidden="true" />
          </span>
          {!collapsed && (
            <span className="font-display text-body font-bold text-text truncate">
              CampaignCraft
            </span>
          )}
        </NavLink>
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="rounded-control p-1 text-text-muted hover:bg-surface-muted hover:text-text"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 space-y-1 p-3">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 rounded-control px-3 py-2.5 text-small font-medium transition-colors',
                isActive
                  ? 'bg-primary-50 text-primary-700'
                  : 'text-text-muted hover:bg-surface-muted hover:text-text',
                collapsed && 'justify-center px-2',
              )
            }
            title={collapsed ? item.label : undefined}
          >
            <item.icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span>{item.label}</span>}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-border p-3">
        <CreditsMeter
          balance={user?.credits_balance ?? 0}
          monthlyTotal={user?.plan?.monthly_credits ?? 50}
          compact={collapsed}
        />
      </div>
    </aside>
  );
}
