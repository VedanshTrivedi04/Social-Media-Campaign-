import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { Menu, Plus, Search, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet';
import { CreditsMeter } from '@/components/common/CreditsMeter';
import { UserMenu } from './UserMenu';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

const MOBILE_LINKS = [
  { to: '/app', label: 'Dashboard' },
  { to: '/app/brands', label: 'Brands' },
  { to: '/app/campaigns', label: 'Campaigns' },
  { to: '/app/assets', label: 'Assets' },
  { to: '/app/billing', label: 'Billing & Credits' },
  { to: '/app/settings', label: 'Settings' },
];

export function Topbar() {
  const [menuOpen, setMenuOpen] = useState(false);
  const setCommandPaletteOpen = useUiStore((s) => s.setCommandPaletteOpen);
  const user = useAuthStore((s) => s.user);

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-border bg-surface/95 px-4 backdrop-blur sm:px-6">
      <div className="flex items-center gap-3">
        <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
          <SheetTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              className="md:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="w-72 p-0">
            <SheetHeader>
              <SheetTitle className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-control bg-gradient-brand text-white">
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                </span>
                CampaignCraft
              </SheetTitle>
            </SheetHeader>
            <nav className="flex flex-col gap-1 p-4" aria-label="Mobile menu">
              {MOBILE_LINKS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === '/app'}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) =>
                    `rounded-control px-3 py-2.5 text-small font-medium ${
                      isActive
                        ? 'bg-primary-50 text-primary-700'
                        : 'text-text-muted hover:bg-surface-muted'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
            <div className="mt-auto border-t border-border p-4">
              <CreditsMeter
                balance={user?.credits_balance ?? 0}
                monthlyTotal={user?.plan?.monthly_credits ?? 50}
              />
            </div>
          </SheetContent>
        </Sheet>

        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="hidden sm:flex items-center gap-2 rounded-control border border-border bg-surface-muted/60 px-3 py-1.5 text-small text-text-muted transition-colors hover:border-border-strong hover:text-text"
          title="Open command palette"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Quick jump…</span>
          <kbd className="rounded bg-surface px-1.5 py-0.5 text-caption font-mono text-text-muted border border-border">
            ⌘K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2 sm:gap-3">
        <Button asChild size="sm">
          <Link to="/app/campaigns/new">
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>New campaign</span>
          </Link>
        </Button>
        <UserMenu />
      </div>
    </header>
  );
}
