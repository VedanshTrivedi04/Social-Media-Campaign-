import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Layers, LayoutDashboard, Megaphone, Plus, Search, Settings } from 'lucide-react';
import { useCampaignsQuery } from '@/api/queries/useCampaigns';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { useAuthStore } from '@/stores/authStore';
import { useUiStore } from '@/stores/uiStore';

export function CommandPalette() {
  const accessToken = useAuthStore((s) => s.accessToken);
  if (!accessToken) return null;
  return <CommandPaletteInner />;
}

function CommandPaletteInner() {
  const open = useUiStore((s) => s.commandPaletteOpen);
  const setOpen = useUiStore((s) => s.setCommandPaletteOpen);
  const shortcutsOpen = useUiStore((s) => s.shortcutsModalOpen);
  const setShortcutsOpen = useUiStore((s) => s.setShortcutsModalOpen);

  const [query, setQuery] = useState('');
  const navigate = useNavigate();
  const campaignsQuery = useCampaignsQuery();

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen(!open);
      } else if (
        e.key === '?' &&
        !['INPUT', 'TEXTAREA'].includes((e.target as HTMLElement)?.tagName || '')
      ) {
        e.preventDefault();
        setShortcutsOpen(!shortcutsOpen);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, shortcutsOpen, setOpen, setShortcutsOpen]);

  const actions = [
    { label: 'Go to Dashboard', to: '/app', icon: LayoutDashboard },
    { label: 'New Campaign', to: '/app/campaigns/new', icon: Plus },
    { label: 'New Brand Kit', to: '/app/brands/new', icon: Layers },
    { label: 'Settings', to: '/app/settings', icon: Settings },
    ...(campaignsQuery.data?.items ?? []).map((c) => ({
      label: `Campaign: ${c.name}`,
      to: `/app/campaigns/${c.id}`,
      icon: Megaphone,
    })),
  ].filter((a) => a.label.toLowerCase().includes(query.trim().toLowerCase()));

  return (
    <>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="p-0 overflow-hidden max-w-lg">
          <div className="flex items-center border-b border-border px-4">
            <Search className="h-4 w-4 text-text-subtle mr-2" aria-hidden="true" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Type a command or campaign name…"
              aria-label="Command palette search"
              className="border-0 focus-visible:ring-0 focus-visible:ring-offset-0"
            />
          </div>
          <div className="max-h-72 overflow-y-auto p-2 space-y-1">
            {actions.map((item) => (
              <button
                key={`${item.to}-${item.label}`}
                type="button"
                onClick={() => {
                  setOpen(false);
                  setQuery('');
                  navigate(item.to);
                }}
                className="flex w-full items-center gap-3 rounded-control px-3 py-2.5 text-left text-small text-text hover:bg-primary-50 hover:text-primary-700"
              >
                <item.icon className="h-4 w-4 text-text-muted" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            ))}
            {actions.length === 0 && (
              <p className="p-4 text-center text-small text-text-muted">No matching commands.</p>
            )}
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={shortcutsOpen} onOpenChange={setShortcutsOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Keyboard Shortcuts</DialogTitle>
          </DialogHeader>
          <div className="space-y-2 text-small">
            {[
              ['⌘ / Ctrl + K', 'Open quick jump palette'],
              ['Esc', 'Close active drawer or modal'],
              ['?', 'Toggle this shortcuts help'],
            ].map(([key, desc]) => (
              <div key={key} className="flex items-center justify-between py-1">
                <span className="text-text-muted">{desc}</span>
                <kbd className="rounded border border-border bg-surface-muted px-2 py-0.5 font-mono text-caption">
                  {key}
                </kbd>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
