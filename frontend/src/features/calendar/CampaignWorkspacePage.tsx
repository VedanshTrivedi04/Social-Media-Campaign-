import { lazy, Suspense, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { addDays, format, parseISO } from 'date-fns';
import {
  BookmarkPlus,
  Check,
  Copy,
  Download,
  MoreVertical,
  Pencil,
  Trash2,
} from 'lucide-react';
import { toast } from 'sonner';
import {
  useDeleteCampaignMutation,
  useDuplicateCampaignMutation,
  useSaveTemplateMutation,
  useUpdateCampaignMutation,
} from '@/api/queries/useCampaigns';
import { downloadCampaignExport, useCalendarQuery } from '@/api/queries/useWorkspace';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { ErrorState } from '@/components/common/ErrorState';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { CalendarTab } from '@/features/calendar/CalendarTab';
import { PostsTab } from '@/features/calendar/PostsTab';
import { formatDateIST, formatINR } from '@/lib/format';

const StrategyTab = lazy(() =>
  import('@/features/strategy/StrategyTab').then((m) => ({ default: m.StrategyTab })),
);
const PostEditorSheet = lazy(() =>
  import('@/features/post-editor/PostEditorSheet').then((m) => ({ default: m.PostEditorSheet })),
);

export default function CampaignWorkspacePage() {
  const { id } = useParams<{ id: string }>();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();

  const tab = params.get('tab') || 'calendar';
  const activePostId = params.get('post');

  const calendarQuery = useCalendarQuery(id);
  const updateCampaign = useUpdateCampaignMutation(id ?? '');
  const deleteCampaign = useDeleteCampaignMutation();
  const duplicateCampaign = useDuplicateCampaignMutation();
  const saveTemplate = useSaveTemplateMutation(id ?? '');

  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState('');
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);

  if (calendarQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (calendarQuery.isError || !calendarQuery.data) {
    return <ErrorState onRetry={() => void calendarQuery.refetch()} />;
  }

  const { campaign, posts } = calendarQuery.data;
  const endDate = format(
    addDays(parseISO(campaign.start_date), campaign.duration_days - 1),
    'yyyy-MM-dd',
  );
  const fileBase = campaign.name.toLowerCase().replace(/[^a-z0-9]+/g, '-');

  const setTab = (nextTab: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('tab', nextTab);
      return next;
    });
  };

  const openPost = (postId: string) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('post', postId);
      return next;
    });
  };

  const closePost = () => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.delete('post');
      return next;
    });
  };

  const handleExport = async (fmt: 'csv' | 'xlsx' | 'pdf' | 'ics') => {
    setExporting(fmt);
    try {
      await downloadCampaignExport(campaign.id, fmt, fileBase);
      toast.success(`Downloaded ${fmt.toUpperCase()} export`);
    } catch {
      toast.error(`Failed to export ${fmt.toUpperCase()}`);
    } finally {
      setExporting(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1.5 min-w-0">
          <div className="flex items-center gap-2 text-caption text-text-subtle">
            <Link to="/app" className="hover:text-text">
              Dashboard
            </Link>
            <span>/</span>
            <span className="truncate">{campaign.name}</span>
          </div>

          {editingName ? (
            <div className="flex items-center gap-2">
              <Input
                value={nameDraft}
                onChange={(e) => setNameDraft(e.target.value)}
                className="max-w-md font-display text-h2 font-bold"
                aria-label="Campaign name"
              />
              <Button
                size="sm"
                onClick={async () => {
                  if (nameDraft.trim()) {
                    await updateCampaign.mutateAsync({ name: nameDraft.trim() });
                  }
                  setEditingName(false);
                }}
              >
                <Check className="h-4 w-4" />
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <h1 className="font-display text-h1 font-bold text-text truncate">
                {campaign.name}
              </h1>
              <button
                type="button"
                aria-label="Edit campaign name"
                onClick={() => {
                  setNameDraft(campaign.name);
                  setEditingName(true);
                }}
                className="rounded p-1 text-text-subtle hover:bg-surface-muted hover:text-text"
              >
                <Pencil className="h-4 w-4" />
              </button>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 text-caption text-text-muted">
            <Badge variant="primary" className="capitalize">
              {campaign.objective}
            </Badge>
            <Badge variant="outline" className="capitalize">
              {campaign.status}
            </Badge>
            <span>
              {formatDateIST(campaign.start_date)} – {formatDateIST(endDate)}
            </span>
            <span>·</span>
            <span className="tabular-nums">{formatINR(campaign.budget_inr)}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" loading={Boolean(exporting)}>
                <Download className="h-4 w-4" aria-hidden="true" />
                Export
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={() => void handleExport('csv')}>
                CSV (.csv)
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => void handleExport('xlsx')}>
                Excel (.xlsx)
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => void handleExport('pdf')}>
                Strategy + Calendar PDF (.pdf)
              </DropdownMenuItem>
              <DropdownMenuItem onClick={() => void handleExport('ics')}>
                Calendar Events (.ics)
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="outline" size="icon" aria-label="Campaign actions">
                <MoreVertical className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem
                onClick={async () => {
                  const copy = await duplicateCampaign.mutateAsync(campaign.id);
                  navigate(`/app/campaigns/${copy.id}`);
                }}
              >
                <Copy className="h-4 w-4" />
                Duplicate campaign
              </DropdownMenuItem>
              <DropdownMenuItem
                onClick={() => void saveTemplate.mutateAsync(`${campaign.name} Template`)}
              >
                <BookmarkPlus className="h-4 w-4" />
                Save as template
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem
                onClick={() => setDeleteOpen(true)}
                className="text-danger focus:bg-danger-bg focus:text-danger"
              >
                <Trash2 className="h-4 w-4" />
                Delete campaign
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="strategy">Strategy</TabsTrigger>
          <TabsTrigger value="calendar">15-Day Calendar ({posts.length})</TabsTrigger>
          <TabsTrigger value="posts">Posts</TabsTrigger>
        </TabsList>

        <TabsContent value="strategy">
          <Suspense fallback={<Skeleton className="h-80 w-full" />}>
            <StrategyTab campaignId={campaign.id} budgetInr={campaign.budget_inr} />
          </Suspense>
        </TabsContent>

        <TabsContent value="calendar">
          <CalendarTab
            campaignId={campaign.id}
            startDate={campaign.start_date}
            posts={posts}
            onOpenPost={openPost}
          />
        </TabsContent>

        <TabsContent value="posts">
          <PostsTab
            campaignId={campaign.id}
            campaignName={campaign.name}
            posts={posts}
            onOpenPost={openPost}
          />
        </TabsContent>
      </Tabs>

      {activePostId && (
        <Suspense fallback={null}>
          <PostEditorSheet
            postId={activePostId}
            campaignId={campaign.id}
            open={Boolean(activePostId)}
            onClose={closePost}
          />
        </Suspense>
      )}

      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title={`Delete ${campaign.name}?`}
        description="This permanently deletes the campaign, strategy, and all 15 posts."
        confirmLabel="Delete campaign"
        destructive
        loading={deleteCampaign.isPending}
        onConfirm={async () => {
          await deleteCampaign.mutateAsync(campaign.id);
          navigate('/app', { replace: true });
        }}
      />
    </div>
  );
}
