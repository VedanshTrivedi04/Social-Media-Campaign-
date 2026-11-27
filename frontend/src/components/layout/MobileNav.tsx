import { NavLink } from 'react-router-dom';
import { Image as ImageIcon, Layers, LayoutDashboard, Megaphone, Settings } from 'lucide-react';
import { cn } from '@/lib/cn';

const ITEMS = [
  { to: '/app', label: 'Home', icon: LayoutDashboard, end: true },
  { to: '/app/brands', label: 'Brands', icon: Layers, end: false },
  { to: '/app/campaigns', label: 'Campaigns', icon: Megaphone, end: false },
  { to: '/app/assets', label: 'Assets', icon: ImageIcon, end: false },
  { to: '/app/settings', label: 'Settings', icon: Settings, end: false },
];

export function MobileNav() {
  return (
    <nav
      aria-label="Mobile bottom navigation"
      className="fixed inset-x-0 bottom-0 z-30 flex h-16 items-center justify-around border-t border-border bg-surface/95 backdrop-blur md:hidden"
    >
      {ITEMS.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            cn(
              'flex flex-col items-center justify-center gap-1 px-2 py-1 text-[11px] font-medium transition-colors',
              isActive ? 'text-primary-600' : 'text-text-muted',
            )
          }
        >
          <item.icon className="h-4 w-4" aria-hidden="true" />
          <span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );
}
