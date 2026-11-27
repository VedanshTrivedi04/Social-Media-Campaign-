import { useMemo, useState } from 'react';
import {
  DndContext,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import { addDays, format, parseISO } from 'date-fns';
import { ArrowRightLeft, Columns3, LayoutGrid, List, MoreHorizontal } from 'lucide-react';
import { useUpdatePostMutation } from '@/api/queries/useWorkspace';
import type { components } from '@/api/schema';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { ScoreRing } from '@/components/common/ScoreRing';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { cn } from '@/lib/cn';
import { formatShortDateIST, formatTimeIST } from '@/lib/format';
import { ALL_PLATFORMS, PLATFORM_META, type PlatformId } from '@/lib/platform';
import { useUiStore } from '@/stores/uiStore';

type PostResponse = components['schemas']['PostResponse'];
type PostStatus = components['schemas']['PostStatus'];
type FunnelStage = components['schemas']['FunnelStage'];

const STATUS_VARIANTS: Record<PostStatus, 'default' | 'warning' | 'success' | 'info' | 'violet'> = {
  draft: 'default',
  review: 'warning',
  approved: 'success',
  scheduled: 'info',
  posted: 'violet',
};

const FUNNEL_VARIANTS: Record<FunnelStage, 'primary' | 'teal' | 'accent' | 'warning'> = {
  awareness: 'primary',
  consideration: 'teal',
  conversion: 'accent',
  retention: 'warning',
};

const ALL_STATUSES: PostStatus[] = ['draft', 'review', 'approved', 'scheduled', 'posted'];

interface CalendarTabProps {
  campaignId: string;
  startDate: string;
  posts: PostResponse[];
  onOpenPost: (postId: string) => void;
}

function DraggablePostCard({
  post,
  onOpen,
  onMoveDay,
  onChangeStatus,
}: {
  post: PostResponse;
  onOpen: () => void;
  onMoveDay: (day: number) => void;
  onChangeStatus: (status: PostStatus) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: post.id,
    data: { post },
  });

  const style = transform
    ? { transform: `translate3d(${transform.x}px, ${transform.y}px, 0)` }
    : undefined;

  const meta = PLATFORM_META[post.platform as PlatformId];

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        'group relative rounded-control border border-border bg-surface p-2.5 shadow-card transition-shadow hover:border-primary-200 hover:shadow-raised',
        isDragging && 'z-40 opacity-80 shadow-raised ring-2 ring-primary-500',
      )}
    >
      <div className={cn('absolute inset-x-0 top-0 h-1 rounded-t-control', meta?.barClass)} />

      <div className="mt-1 flex items-center justify-between gap-1">
        <div
          {...listeners}
          {...attributes}
          className="flex cursor-grab items-center gap-1.5 active:cursor-grabbing"
          title="Drag to move day"
        >
          <PlatformIcon platform={post.platform as PlatformId} />
          <Badge variant="outline" className="text-[10px] capitalize px-1.5 py-0">
            {post.format}
          </Badge>
        </div>
        <div className="flex items-center gap-1">
          <ScoreRing score={post.content?.quality_score} size="sm" />
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label={`Actions for post ${post.hook}`}
                className="rounded p-1 text-text-muted hover:bg-surface-muted hover:text-text"
              >
                <MoreHorizontal className="h-3.5 w-3.5" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={onOpen}>Open editor</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuLabel>Move to day…</DropdownMenuLabel>
              <div className="grid grid-cols-5 gap-1 px-2 py-1">
                {Array.from({ length: 15 }, (_, i) => i + 1).map((d) => (
                  <button
                    key={d}
                    type="button"
                    disabled={d === post.day_number}
                    onClick={() => onMoveDay(d)}
                    className={cn(
                      'rounded px-1.5 py-1 text-caption tabular-nums',
                      d === post.day_number
                        ? 'bg-primary-600 text-white'
                        : 'hover:bg-primary-50 text-text',
                    )}
                  >
                    {d}
                  </button>
                ))}
              </div>
              <DropdownMenuSeparator />
              <DropdownMenuLabel>Status</DropdownMenuLabel>
              {ALL_STATUSES.map((st) => (
                <DropdownMenuItem
                  key={st}
                  onClick={() => onChangeStatus(st)}
                  className="capitalize"
                >
                  {st}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      <button
        type="button"
        onClick={onOpen}
        className="mt-2 block w-full text-left focus-visible:outline-none"
      >
        <p className="line-clamp-2 text-caption font-medium text-text group-hover:text-primary-600">
          {post.hook}
        </p>
      </button>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[11px]">
        <Badge variant={FUNNEL_VARIANTS[post.funnel_stage]} className="capitalize px-1.5 py-0">
          {post.funnel_stage}
        </Badge>
        <div className="flex items-center gap-1.5">
          <span className="text-text-subtle tabular-nums">{formatTimeIST(post.post_time)}</span>
          <Badge variant={STATUS_VARIANTS[post.status]} className="capitalize px-1.5 py-0">
            {post.status}
          </Badge>
        </div>
      </div>
    </div>
  );
}

function DayColumn({
  dayNumber,
  dateStr,
  posts,
  onOpenPost,
  onMoveDay,
  onChangeStatus,
}: {
  dayNumber: number;
  dateStr: string;
  posts: PostResponse[];
  onOpenPost: (id: string) => void;
  onMoveDay: (postId: string, day: number) => void;
  onChangeStatus: (postId: string, status: PostStatus) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({
    id: `day-${dayNumber}`,
    data: { dayNumber },
  });

  return (
    <div
      ref={setNodeRef}
      className={cn(
        'flex min-h-[180px] flex-col rounded-card border border-border bg-surface-muted/40 p-2.5 transition-colors',
        isOver && 'border-primary-500 bg-primary-50/50',
      )}
    >
      <div className="mb-2 flex items-center justify-between px-1">
        <span className="text-caption font-semibold text-text tabular-nums">
          Day {dayNumber}
        </span>
        <span className="text-caption text-text-subtle">{formatShortDateIST(dateStr)}</span>
      </div>
      <div className="space-y-2 flex-1">
        {posts.map((post) => (
          <DraggablePostCard
            key={post.id}
            post={post}
            onOpen={() => onOpenPost(post.id)}
            onMoveDay={(d) => onMoveDay(post.id, d)}
            onChangeStatus={(s) => onChangeStatus(post.id, s)}
          />
        ))}
        {posts.length === 0 && (
          <div className="flex h-20 items-center justify-center rounded-control border border-dashed border-border text-caption text-text-subtle">
            Drop post here
          </div>
        )}
      </div>
    </div>
  );
}

export function CalendarTab({ campaignId, startDate, posts, onOpenPost }: CalendarTabProps) {
  const viewMode = useUiStore((s) => s.calendarViewMode);
  const setViewMode = useUiStore((s) => s.setCalendarViewMode);
  const filters = useUiStore((s) => s.calendarFilters);
  const setFilters = useUiStore((s) => s.setCalendarFilters);
  const resetFilters = useUiStore((s) => s.resetCalendarFilters);

  const [sortBy, setSortBy] = useState<'day' | 'score'>('day');
  const updatePost = useUpdatePostMutation(campaignId);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
  );

  const pillars = useMemo(() => Array.from(new Set(posts.map((p) => p.pillar))), [posts]);

  const filteredPosts = useMemo(() => {
    return posts.filter((p) => {
      if (filters.platform !== 'all' && p.platform !== filters.platform) return false;
      if (filters.status !== 'all' && p.status !== filters.status) return false;
      if (filters.pillar !== 'all' && p.pillar !== filters.pillar) return false;
      if (filters.funnelStage !== 'all' && p.funnel_stage !== filters.funnelStage) return false;
      return true;
    });
  }, [posts, filters]);

  const handleMoveDay = (postId: string, day: number) => {
    updatePost.mutate({ postId, body: { day_number: day } });
  };

  const handleChangeStatus = (postId: string, status: PostStatus) => {
    updatePost.mutate({ postId, body: { status } });
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over) return;
    const overId = String(over.id);
    if (overId.startsWith('day-')) {
      const targetDay = Number(overId.replace('day-', ''));
      const post = active.data.current?.post as PostResponse | undefined;
      if (post && targetDay && post.day_number !== targetDay) {
        handleMoveDay(post.id, targetDay);
      }
    } else if (overId.startsWith('status-')) {
      const targetStatus = overId.replace('status-', '') as PostStatus;
      const post = active.data.current?.post as PostResponse | undefined;
      if (post && post.status !== targetStatus) {
        handleChangeStatus(post.id, targetStatus);
      }
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <Select
            value={filters.platform}
            onValueChange={(v) => setFilters({ platform: v })}
          >
            <SelectTrigger className="w-36" aria-label="Filter by platform">
              <SelectValue placeholder="Platform" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All platforms</SelectItem>
              {ALL_PLATFORMS.map((p) => (
                <SelectItem key={p} value={p}>
                  {PLATFORM_META[p].label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={filters.status} onValueChange={(v) => setFilters({ status: v })}>
            <SelectTrigger className="w-32" aria-label="Filter by status">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              {ALL_STATUSES.map((s) => (
                <SelectItem key={s} value={s} className="capitalize">
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={filters.pillar} onValueChange={(v) => setFilters({ pillar: v })}>
            <SelectTrigger className="w-40" aria-label="Filter by pillar">
              <SelectValue placeholder="Pillar" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All pillars</SelectItem>
              {pillars.map((pil) => (
                <SelectItem key={pil} value={pil}>
                  {pil}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            value={filters.funnelStage}
            onValueChange={(v) => setFilters({ funnelStage: v })}
          >
            <SelectTrigger className="w-36" aria-label="Filter by funnel stage">
              <SelectValue placeholder="Funnel" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All stages</SelectItem>
              <SelectItem value="awareness">Awareness</SelectItem>
              <SelectItem value="consideration">Consideration</SelectItem>
              <SelectItem value="conversion">Conversion</SelectItem>
              <SelectItem value="retention">Retention</SelectItem>
            </SelectContent>
          </Select>

          <span className="text-caption text-text-muted tabular-nums">
            {filteredPosts.length} of {posts.length} posts
          </span>
          {(filters.platform !== 'all' ||
            filters.status !== 'all' ||
            filters.pillar !== 'all' ||
            filters.funnelStage !== 'all') && (
            <Button variant="ghost" size="sm" onClick={resetFilters}>
              Reset
            </Button>
          )}
        </div>

        <div className="flex items-center gap-1 rounded-control border border-border bg-surface p-1 w-fit">
          <Button
            variant={viewMode === 'grid' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setViewMode('grid')}
          >
            <LayoutGrid className="h-4 w-4" aria-hidden="true" />
            Grid
          </Button>
          <Button
            variant={viewMode === 'list' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setViewMode('list')}
          >
            <List className="h-4 w-4" aria-hidden="true" />
            List
          </Button>
          <Button
            variant={viewMode === 'kanban' ? 'secondary' : 'ghost'}
            size="sm"
            onClick={() => setViewMode('kanban')}
          >
            <Columns3 className="h-4 w-4" aria-hidden="true" />
            Kanban
          </Button>
        </div>
      </div>

      <DndContext sensors={sensors} onDragEnd={handleDragEnd}>
        {viewMode === 'grid' && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3 lg:grid-cols-5">
            {Array.from({ length: 15 }, (_, idx) => {
              const dayNum = idx + 1;
              const dateStr = format(addDays(parseISO(startDate), idx), 'yyyy-MM-dd');
              const dayPosts = filteredPosts.filter((p) => p.day_number === dayNum);
              return (
                <DayColumn
                  key={dayNum}
                  dayNumber={dayNum}
                  dateStr={dateStr}
                  posts={dayPosts}
                  onOpenPost={onOpenPost}
                  onMoveDay={handleMoveDay}
                  onChangeStatus={handleChangeStatus}
                />
              );
            })}
          </div>
        )}

        {viewMode === 'list' && (
          <div className="overflow-x-auto rounded-card border border-border bg-surface">
            <table className="w-full text-left text-small">
              <thead className="border-b border-border bg-surface-muted text-caption text-text-muted">
                <tr>
                  <th className="p-3">
                    <button
                      type="button"
                      onClick={() => setSortBy('day')}
                      className="inline-flex items-center gap-1 font-semibold"
                    >
                      Day <ArrowRightLeft className="h-3 w-3" />
                    </button>
                  </th>
                  <th className="p-3">Platform</th>
                  <th className="p-3">Hook</th>
                  <th className="p-3">Funnel</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">
                    <button
                      type="button"
                      onClick={() => setSortBy('score')}
                      className="inline-flex items-center gap-1 font-semibold"
                    >
                      Score <ArrowRightLeft className="h-3 w-3" />
                    </button>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {[...filteredPosts]
                  .sort((a, b) =>
                    sortBy === 'day'
                      ? a.day_number - b.day_number
                      : (b.content?.quality_score ?? 0) - (a.content?.quality_score ?? 0),
                  )
                  .map((p) => (
                    <tr
                      key={p.id}
                      onClick={() => onOpenPost(p.id)}
                      className="cursor-pointer hover:bg-surface-muted/50"
                    >
                      <td className="p-3 font-medium tabular-nums">Day {p.day_number}</td>
                      <td className="p-3">
                        <PlatformIcon platform={p.platform as PlatformId} showLabel />
                      </td>
                      <td className="p-3 max-w-md truncate font-medium text-text">{p.hook}</td>
                      <td className="p-3">
                        <Badge variant={FUNNEL_VARIANTS[p.funnel_stage]} className="capitalize">
                          {p.funnel_stage}
                        </Badge>
                      </td>
                      <td className="p-3">
                        <Badge variant={STATUS_VARIANTS[p.status]} className="capitalize">
                          {p.status}
                        </Badge>
                      </td>
                      <td className="p-3">
                        <ScoreRing score={p.content?.quality_score} size="sm" />
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}

        {viewMode === 'kanban' && (
          <div className="grid gap-3 md:grid-cols-5">
            {ALL_STATUSES.map((status) => (
              <KanbanColumn
                key={status}
                status={status}
                posts={filteredPosts.filter((p) => p.status === status)}
                onOpenPost={onOpenPost}
                onMoveDay={handleMoveDay}
                onChangeStatus={handleChangeStatus}
              />
            ))}
          </div>
        )}
      </DndContext>
    </div>
  );
}

function KanbanColumn({
  status,
  posts,
  onOpenPost,
  onMoveDay,
  onChangeStatus,
}: {
  status: PostStatus;
  posts: PostResponse[];
  onOpenPost: (id: string) => void;
  onMoveDay: (postId: string, day: number) => void;
  onChangeStatus: (postId: string, status: PostStatus) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: `status-${status}` });
  return (
    <div
      ref={setNodeRef}
      className={cn(
        'flex min-h-[260px] flex-col rounded-card border border-border bg-surface-muted/40 p-2.5',
        isOver && 'border-primary-500 bg-primary-50/40',
      )}
    >
      <div className="mb-2 flex items-center justify-between px-1">
        <Badge variant={STATUS_VARIANTS[status]} className="capitalize">
          {status}
        </Badge>
        <span className="text-caption text-text-subtle tabular-nums">{posts.length}</span>
      </div>
      <div className="space-y-2">
        {posts.map((post) => (
          <DraggablePostCard
            key={post.id}
            post={post}
            onOpen={() => onOpenPost(post.id)}
            onMoveDay={(d) => onMoveDay(post.id, d)}
            onChangeStatus={(s) => onChangeStatus(post.id, s)}
          />
        ))}
      </div>
    </div>
  );
}
