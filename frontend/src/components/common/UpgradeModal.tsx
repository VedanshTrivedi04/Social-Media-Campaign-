import { Link } from 'react-router-dom';
import { Sparkles, Zap } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { trackEvent } from '@/lib/analytics';
import { useUiStore } from '@/stores/uiStore';

export function UpgradeModal() {
  const open = useUiStore((s) => s.upgradeModalOpen);
  const reason = useUiStore((s) => s.upgradeReason);
  const close = useUiStore((s) => s.closeUpgradeModal);

  return (
    <Dialog open={open} onOpenChange={(v) => !v && close()}>
      <DialogContent>
        <DialogHeader>
          <div className="mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-primary-50 text-primary-600">
            <Zap className="h-5 w-5" aria-hidden="true" />
          </div>
          <DialogTitle>Upgrade your plan to continue</DialogTitle>
          <DialogDescription>
            {reason ||
              'You have reached your current plan credits or brand limit. Upgrade to unlock more monthly AI credits and campaigns.'}
          </DialogDescription>
        </DialogHeader>
        <div className="rounded-card border border-primary-200 bg-primary-50/50 p-4 text-small text-text">
          <p className="font-semibold text-primary-700">Pro & Agency Plans include:</p>
          <ul className="mt-2 space-y-1 text-text-muted">
            <li>• Up to 500 monthly AI credits for campaigns &amp; edits</li>
            <li>• More Brand Kits &amp; unlimited post regenerations</li>
            <li>• Priority generation queue &amp; PDF/Excel exports</li>
          </ul>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={close}>
            Not now
          </Button>
          <Button
            asChild
            variant="ai"
            onClick={() => {
              trackEvent('upgrade_clicked', { source: 'upgrade_modal' });
              close();
            }}
          >
            <Link to="/app/billing">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              View plans &amp; upgrade
            </Link>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
