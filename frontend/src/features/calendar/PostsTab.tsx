import { useMemo, useState } from 'react';
import { Download, Search } from 'lucide-react';
import { toast } from 'sonner';
import { downloadCampaignExport, useUpdatePostMutation } from '@/api/queries/useWorkspace';
import type { components } from '@/api/schema';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { ScoreRing } from '@/components/common/ScoreRing';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import type { PlatformId } from '@/lib/platform';

type PostResponse = components['schemas']['PostResponse'];
type PostStatus = components['schemas']['PostStatus'];

interface PostsTabProps {
  campaignId: string;
  campaignName: string;
  posts: PostResponse[];
  onOpenPost: (postId: string) => void;
}

export function PostsTab({ campaignId, campaignName, posts, onOpenPost }: PostsTabProps) {
  const [search, setSearch] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkStatus, setBulkStatus] = useState<PostStatus>('approved');
  const updatePost = useUpdatePostMutation(campaignId);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return posts;
    return posts.filter(
      (p) =>
        p.hook.toLowerCase().includes(q) ||
        p.topic.toLowerCase().includes(q) ||
        p.pillar.toLowerCase().includes(q),
    );
  }, [posts, search]);

  const toggleAll = () => {
    if (selectedIds.length === filtered.length) setSelectedIds([]);
    else setSelectedIds(filtered.map((p) => p.id));
  };

  const toggleOne = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const applyBulkStatus = async () => {
    await Promise.all(
      selectedIds.map((postId) => updatePost.mutateAsync({ postId, body: { status: bulkStatus } })),
    );
    toast.success(`Updated ${selectedIds.length} posts to ${bulkStatus}`);
    setSelectedIds([]);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:w-72">
          <Search
            className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-text-subtle"
            aria-hidden="true"
          />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search hooks, topics, pillars…"
            aria-label="Search posts"
            className="pl-9"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selectedIds.length > 0 && (
            <>
              <Select value={bulkStatus} onValueChange={(v) => setBulkStatus(v as PostStatus)}>
                <SelectTrigger className="w-32" aria-label="Bulk status">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="draft">Draft</SelectItem>
                  <SelectItem value="review">Review</SelectItem>
                  <SelectItem value="approved">Approved</SelectItem>
                  <SelectItem value="scheduled">Scheduled</SelectItem>
                  <SelectItem value="posted">Posted</SelectItem>
                </SelectContent>
              </Select>
              <Button size="sm" onClick={() => void applyBulkStatus()}>
                Apply ({selectedIds.length})
              </Button>
            </>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              void downloadCampaignExport(
                campaignId,
                'csv',
                campaignName.toLowerCase().replace(/\s+/g, '-'),
              )
            }
          >
            <Download className="h-4 w-4" aria-hidden="true" />
            Export CSV
          </Button>
        </div>
      </div>

      <div className="overflow-x-auto rounded-card border border-border bg-surface">
        <table className="w-full text-left text-small">
          <thead className="border-b border-border bg-surface-muted text-caption text-text-muted">
            <tr>
              <th className="p-3 w-10">
                <input
                  type="checkbox"
                  aria-label="Select all posts"
                  checked={filtered.length > 0 && selectedIds.length === filtered.length}
                  onChange={toggleAll}
                />
              </th>
              <th className="p-3">Day</th>
              <th className="p-3">Channel</th>
              <th className="p-3">Hook &amp; Topic</th>
              <th className="p-3">Pillar</th>
              <th className="p-3">Status</th>
              <th className="p-3">Score</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {filtered.map((p) => (
              <tr key={p.id} className="hover:bg-surface-muted/40">
                <td className="p-3">
                  <input
                    type="checkbox"
                    aria-label={`Select post ${p.hook}`}
                    checked={selectedIds.includes(p.id)}
                    onChange={() => toggleOne(p.id)}
                  />
                </td>
                <td className="p-3 font-medium tabular-nums">Day {p.day_number}</td>
                <td className="p-3">
                  <PlatformIcon platform={p.platform as PlatformId} showLabel />
                </td>
                <td className="p-3 max-w-md">
                  <button
                    type="button"
                    onClick={() => onOpenPost(p.id)}
                    className="text-left font-medium text-text hover:text-primary-600"
                  >
                    <span className="line-clamp-1">{p.hook}</span>
                    <span className="block text-caption text-text-muted line-clamp-1">
                      {p.topic}
                    </span>
                  </button>
                </td>
                <td className="p-3 text-caption text-text-muted">{p.pillar}</td>
                <td className="p-3">
                  <Badge className="capitalize">{p.status}</Badge>
                </td>
                <td className="p-3">
                  <ScoreRing score={p.content?.quality_score} size="sm" />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
