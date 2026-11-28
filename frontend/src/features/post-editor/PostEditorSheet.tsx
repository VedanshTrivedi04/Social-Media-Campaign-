import { useEffect, useState } from 'react';
import { Check, History, RefreshCw, Sparkles, Wand2 } from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { queryKeys } from '@/api/queries/queryKeys';
import {
  useAiEditPostMutation,
  useGeneratePostImageMutation,
  useGenerateVariantsMutation,
  usePostQuery,
  usePostVersionsQuery,
  useRegeneratePostMutation,
  useRestorePostVersionMutation,
  useUpdatePostMutation,
} from '@/api/queries/useWorkspace';
import type { components } from '@/api/schema';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { ScoreRing } from '@/components/common/ScoreRing';
import { TagInput } from '@/components/common/TagInput';
import { PlatformPreview } from '@/components/previews/PlatformPreviews';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Progress } from '@/components/ui/progress';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Sheet, SheetContent, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Skeleton } from '@/components/ui/skeleton';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import { useDebounce } from '@/hooks/useDebounce';
import { useJobStream } from '@/hooks/useJobStream';
import { cn } from '@/lib/cn';
import { formatDateIST } from '@/lib/format';
import { PLATFORM_META, type PlatformId } from '@/lib/platform';

type Caption = components['schemas']['Caption'];
type CTA = components['schemas']['CTA'];
type PostStatus = components['schemas']['PostStatus'];
type EditAction = components['schemas']['AiEditRequest']['action'];
type PostField = components['schemas']['RegeneratePostRequest']['field'];
type Language = components['schemas']['Language'];

interface PostEditorSheetProps {
  postId: string;
  campaignId: string;
  open: boolean;
  onClose: () => void;
}

const AI_ACTIONS: { action: EditAction; label: string }[] = [
  { action: 'shorter', label: 'Shorter' },
  { action: 'longer', label: 'Longer' },
  { action: 'funnier', label: 'Funnier' },
  { action: 'formal', label: 'More formal' },
  { action: 'urgent', label: 'Add urgency' },
  { action: 'emoji_more', label: 'More emoji' },
  { action: 'emoji_less', label: 'Less emoji' },
];

export function PostEditorSheet({ postId, campaignId, open, onClose }: PostEditorSheetProps) {
  const qc = useQueryClient();
  const postQuery = usePostQuery(postId);
  const versionsQuery = usePostVersionsQuery(postId);

  const updatePost = useUpdatePostMutation(campaignId);
  const regeneratePost = useRegeneratePostMutation(postId);
  const aiEditPost = useAiEditPostMutation(postId);
  const generateVariants = useGenerateVariantsMutation(postId);
  const generateImage = useGeneratePostImageMutation(postId);
  const restoreVersion = useRestorePostVersionMutation(postId, campaignId);

  const [captions, setCaptions] = useState<Caption[]>([]);
  const [selectedCaptionIdx, setSelectedCaptionIdx] = useState(0);
  const [ctas, setCtas] = useState<CTA[]>([]);
  const [selectedCtaIdx, setSelectedCtaIdx] = useState(0);
  const [hashtags, setHashtags] = useState<string[]>([]);
  const [postTime, setPostTime] = useState('19:30');
  const [customInstruction, setCustomInstruction] = useState('');
  const [dirty, setDirty] = useState(false);
  const [savedLabel, setSavedLabel] = useState<'idle' | 'saving' | 'saved'>('idle');
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [diffProposal, setDiffProposal] = useState<{ oldText: string; newText: string } | null>(null);
  const [restoreTarget, setRestoreTarget] = useState<number | null>(null);

  const jobStream = useJobStream(activeJobId);
  const { mutate: mutatePost } = updatePost;
  const payloadJson = dirty ? JSON.stringify({ captions, ctas, hashtags, postTime }) : '';
  const debouncedPayloadJson = useDebounce(payloadJson, 800);

  useEffect(() => {
    const post = postQuery.data;
    if (!post || dirty) return;
    setPostTime(post.post_time.slice(0, 5));
    if (post.content) {
      setCaptions(post.content.captions);
      setCtas(post.content.ctas);
      setHashtags(post.content.hashtags);
    }
  }, [postQuery.data, dirty]);

  useEffect(() => {
    if (!debouncedPayloadJson) return;
    const parsed = JSON.parse(debouncedPayloadJson) as {
      captions: Caption[];
      ctas: CTA[];
      hashtags: string[];
      postTime: string;
    };
    setSavedLabel('saving');
    mutatePost(
      {
        postId,
        body: {
          post_time: `${parsed.postTime}:00`,
          content:
            parsed.captions.length === 3 && parsed.ctas.length === 3
              ? {
                  captions: parsed.captions,
                  ctas: parsed.ctas,
                  hashtags: parsed.hashtags,
                }
              : undefined,
        },
      },
      {
        onSuccess: () => {
          setDirty(false);
          setSavedLabel('saved');
        },
        onError: () => setSavedLabel('idle'),
      },
    );
  }, [debouncedPayloadJson, postId, mutatePost]);

  useEffect(() => {
    if (jobStream.status === 'succeeded') {
      const res = jobStream.result as { text?: string } | null;
      if (res && typeof res.text === 'string') {
        const oldText = captions[selectedCaptionIdx]?.text ?? '';
        setDiffProposal({ oldText, newText: res.text });
      } else {
        qc.invalidateQueries({ queryKey: queryKeys.post(postId) });
        qc.invalidateQueries({ queryKey: queryKeys.calendar(campaignId) });
        toast.success('AI update complete');
      }
      setActiveJobId(null);
    } else if (jobStream.status === 'failed') {
      setActiveJobId(null);
      toast.error(jobStream.error || 'AI edit failed');
    }
  }, [jobStream.status, jobStream.result, jobStream.error, captions, selectedCaptionIdx, qc, postId, campaignId]);

  const post = postQuery.data;
  const platformId = (post?.platform ?? 'instagram') as PlatformId;
  const meta = PLATFORM_META[platformId];
  const currentCaption = captions[selectedCaptionIdx]?.text ?? '';
  const imageGenEnabled = import.meta.env.VITE_ENABLE_IMAGE_GEN === 'true';

  const runAiEdit = async (action: EditAction, targetLanguage?: Language, custom?: string) => {
    const job = await aiEditPost.mutateAsync({
      action,
      field: 'captions',
      index: selectedCaptionIdx,
      target_language: targetLanguage ?? null,
      custom_instruction: custom ?? null,
    });
    setActiveJobId(job.job_id);
  };

  const runRegen = async (field: PostField) => {
    const job = await regeneratePost.mutateAsync({ field });
    setActiveJobId(job.job_id);
  };

  return (
    <Sheet open={open} onOpenChange={(v) => !v && onClose()}>
      <SheetContent className="overflow-y-auto p-0">
        {postQuery.isLoading || !post ? (
          <div className="p-6 space-y-4">
            <Skeleton className="h-8 w-56" />
            <Skeleton className="h-48 w-full" />
          </div>
        ) : (
          <>
            <SheetHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <PlatformIcon platform={platformId} showLabel />
                  <Badge variant="outline" className="capitalize">
                    {post.format}
                  </Badge>
                  <span className="text-caption text-text-muted">
                    Day {post.day_number} · {formatDateIST(post.post_date)}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  {savedLabel === 'saving' && (
                    <span className="text-caption text-text-subtle">Saving…</span>
                  )}
                  {savedLabel === 'saved' && (
                    <span className="inline-flex items-center gap-1 text-caption text-success">
                      <Check className="h-3 w-3" /> Saved
                    </span>
                  )}
                  <ScoreRing score={post.content?.quality_score} size="sm" />
                </div>
              </div>
              <SheetTitle className="pt-1">{post.hook}</SheetTitle>
              <div className="flex flex-wrap items-center gap-2 pt-2">
                <Select
                  value={post.status}
                  onValueChange={(v) =>
                    updatePost.mutate({ postId: post.id, body: { status: v as PostStatus } })
                  }
                >
                  <SelectTrigger className="h-8 w-32 text-caption" aria-label="Post status">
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
                <Input
                  type="time"
                  value={postTime}
                  onChange={(e) => {
                    setPostTime(e.target.value);
                    setDirty(true);
                  }}
                  aria-label="Post time IST"
                  className="h-8 w-28 text-caption"
                />
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="outline" size="sm" loading={Boolean(activeJobId)}>
                      <RefreshCw className="h-3.5 w-3.5" />
                      Regenerate · 1 credit
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent>
                    {(['captions', 'ctas', 'hashtags', 'brief', 'script', 'all'] as PostField[]).map(
                      (field) => (
                        <DropdownMenuItem
                          key={field}
                          onClick={() => void runRegen(field)}
                          className="capitalize"
                        >
                          Regenerate {field}
                        </DropdownMenuItem>
                      ),
                    )}
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </SheetHeader>

            <div className="p-6 space-y-6">
              <Tabs defaultValue="content">
                <TabsList className="w-full justify-start overflow-x-auto">
                  <TabsTrigger value="content">Content</TabsTrigger>
                  <TabsTrigger value="platforms">
                    Platforms ({post.variants.length})
                  </TabsTrigger>
                  <TabsTrigger value="creative">Creative</TabsTrigger>
                  {post.content?.script && <TabsTrigger value="script">Script</TabsTrigger>}
                  <TabsTrigger value="history">History</TabsTrigger>
                </TabsList>

                <TabsContent value="content" className="space-y-5">
                  {/* Caption variants */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Label>Caption variants</Label>
                      <div className="flex gap-1">
                        {captions.map((c, idx) => (
                          <button
                            key={c.style}
                            type="button"
                            onClick={() => setSelectedCaptionIdx(idx)}
                            className={cn(
                              'rounded-full px-2.5 py-0.5 text-caption font-medium capitalize',
                              selectedCaptionIdx === idx
                                ? 'bg-primary-600 text-white'
                                : 'bg-surface-muted text-text-muted',
                            )}
                          >
                            {c.style}
                          </button>
                        ))}
                      </div>
                    </div>

                    <Textarea
                      rows={5}
                      value={currentCaption}
                      maxCount={meta.captionLimit}
                      onChange={(e) => {
                        const next = [...captions];
                        const item = next[selectedCaptionIdx];
                        if (item) {
                          next[selectedCaptionIdx] = { ...item, text: e.target.value };
                          setCaptions(next);
                          setDirty(true);
                        }
                      }}
                    />

                    {/* AI Edit Toolbar */}
                    <div className="rounded-card border border-primary-200 bg-primary-50/40 p-3 space-y-2.5">
                      <div className="flex items-center gap-1.5 text-caption font-semibold text-primary-700">
                        <Wand2 className="h-3.5 w-3.5" aria-hidden="true" />
                        AI Edit · 1 credit
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {AI_ACTIONS.map((item) => (
                          <Button
                            key={item.action}
                            type="button"
                            variant="outline"
                            size="sm"
                            className="h-7 text-caption bg-surface"
                            disabled={Boolean(activeJobId)}
                            onClick={() => void runAiEdit(item.action)}
                          >
                            {item.label}
                          </Button>
                        ))}
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              className="h-7 text-caption bg-surface"
                            >
                              Translate…
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent>
                            <DropdownMenuItem
                              onClick={() => void runAiEdit('translate', 'hindi')}
                            >
                              Hindi (हिन्दी)
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              onClick={() => void runAiEdit('translate', 'hinglish')}
                            >
                              Hinglish
                            </DropdownMenuItem>
                            <DropdownMenuItem
                              onClick={() => void runAiEdit('translate', 'english')}
                            >
                              English
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
                      </div>
                      <div className="flex gap-2">
                        <Input
                          value={customInstruction}
                          onChange={(e) => setCustomInstruction(e.target.value)}
                          placeholder="Custom instruction (e.g. mention free shipping over ₹499)"
                          className="h-8 text-caption bg-surface"
                        />
                        <Button
                          type="button"
                          size="sm"
                          variant="ai"
                          disabled={!customInstruction.trim() || Boolean(activeJobId)}
                          onClick={() => {
                            void runAiEdit('shorter', undefined, customInstruction.trim());
                            setCustomInstruction('');
                          }}
                        >
                          Apply
                        </Button>
                      </div>
                    </div>

                    {diffProposal && (
                      <div className="rounded-card border border-teal-500/40 bg-teal-50 p-4 space-y-3">
                        <p className="text-caption font-semibold text-teal-600">
                          Review AI Suggestion
                        </p>
                        <div className="grid gap-2 text-caption sm:grid-cols-2">
                          <div className="rounded bg-surface p-2.5 border border-border">
                            <p className="font-semibold text-text-subtle mb-1">Before</p>
                            <p className="text-text-muted">{diffProposal.oldText}</p>
                          </div>
                          <div className="rounded bg-surface p-2.5 border border-teal-500/40">
                            <p className="font-semibold text-teal-600 mb-1">After</p>
                            <p className="text-text">{diffProposal.newText}</p>
                          </div>
                        </div>
                        <div className="flex justify-end gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setDiffProposal(null)}
                          >
                            Discard
                          </Button>
                          <Button
                            size="sm"
                            onClick={() => {
                              const next = [...captions];
                              const item = next[selectedCaptionIdx];
                              if (item) {
                                next[selectedCaptionIdx] = {
                                  ...item,
                                  text: diffProposal.newText,
                                };
                                setCaptions(next);
                                setDirty(true);
                              }
                              setDiffProposal(null);
                            }}
                          >
                            Accept change
                          </Button>
                        </div>
                      </div>
                    )}
                  </div>

                  {/* CTAs */}
                  <div className="space-y-2">
                    <Label>Call to Action (CTA)</Label>
                    <div className="grid gap-2">
                      {ctas.map((cta, idx) => (
                        <button
                          key={`${cta.type}-${idx}`}
                          type="button"
                          onClick={() => setSelectedCtaIdx(idx)}
                          className={cn(
                            'flex items-center justify-between rounded-control border p-3 text-left text-small',
                            selectedCtaIdx === idx
                              ? 'border-primary-600 bg-primary-50/70'
                              : 'border-border bg-surface',
                          )}
                        >
                          <span className="font-medium text-text">{cta.text}</span>
                          <Badge variant="outline" className="capitalize">
                            {cta.type}
                          </Badge>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Hashtags */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <Label>Hashtags</Label>
                      <span className="text-caption text-text-subtle tabular-nums">
                        {hashtags.length} / {meta.hashtagLimit}
                      </span>
                    </div>
                    <TagInput
                      values={hashtags}
                      onChange={(next) => {
                        setHashtags(next);
                        setDirty(true);
                      }}
                      prefix="#"
                      max={meta.hashtagLimit || 30}
                    />
                  </div>

                  {/* Quality Score breakdown */}
                  {post.content?.score_breakdown && (
                    <div className="rounded-card border border-border p-4 space-y-2.5">
                      <p className="text-small font-semibold text-text">Quality Breakdown</p>
                      {Object.entries(post.content.score_breakdown).map(([key, val]) =>
                        typeof val === 'number' ? (
                          <div key={key} className="space-y-1">
                            <div className="flex justify-between text-caption">
                              <span className="capitalize text-text-muted">
                                {key.replace(/_/g, ' ')}
                              </span>
                              <span className="font-semibold tabular-nums">{val}/100</span>
                            </div>
                            <Progress value={val} className="h-1.5" />
                          </div>
                        ) : null,
                      )}
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="platforms" className="space-y-4">
                  <div className="flex items-center justify-between">
                    <p className="text-small text-text-muted">
                      Preview how this post renders across channels.
                    </p>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        const job = await generateVariants.mutateAsync([platformId]);
                        setActiveJobId(job.job_id);
                      }}
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      Refresh variant
                    </Button>
                  </div>

                  <PlatformPreview
                    platform={platformId}
                    caption={currentCaption}
                    hashtags={hashtags}
                    ctaText={ctas[selectedCtaIdx]?.text}
                    textOnImage={post.content?.creative_brief?.text_on_image}
                    colors={post.content?.creative_brief?.colors}
                  />

                  {post.variants.map((v) => (
                    <div key={v.platform} className="rounded-card border border-border p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <PlatformIcon platform={v.platform as PlatformId} showLabel />
                        <Badge variant={v.is_valid ? 'success' : 'danger'}>
                          {v.is_valid ? `Valid (${v.char_count} chars)` : 'Needs attention'}
                        </Badge>
                      </div>
                      {v.issues.length > 0 && (
                        <ul className="text-caption text-danger space-y-1">
                          {v.issues.map((issue) => (
                            <li key={issue}>• {issue}</li>
                          ))}
                        </ul>
                      )}
                      <PlatformPreview
                        platform={v.platform as PlatformId}
                        caption={currentCaption}
                        hashtags={hashtags}
                        ctaText={ctas[selectedCtaIdx]?.text}
                        textOnImage={post.content?.creative_brief?.text_on_image}
                        colors={post.content?.creative_brief?.colors}
                        variantContent={v.content}
                      />
                    </div>
                  ))}
                </TabsContent>

                <TabsContent value="creative" className="space-y-4">
                  {post.content?.creative_brief ? (
                    <div className="space-y-3 text-small">
                      <div className="rounded-card border border-border p-4 space-y-2">
                        <p className="text-caption font-semibold text-text-subtle">Concept</p>
                        <p className="text-text">{post.content.creative_brief.concept}</p>
                        <p className="text-caption font-semibold text-text-subtle pt-2">Layout</p>
                        <p className="text-text-muted">{post.content.creative_brief.layout}</p>
                        <p className="text-caption font-semibold text-text-subtle pt-2">
                          Text on image
                        </p>
                        <p className="font-medium text-text">
                          “{post.content.creative_brief.text_on_image}”
                        </p>
                        <div className="flex gap-2 pt-2">
                          {post.content.creative_brief.colors.map((c) => (
                            <span
                              key={c}
                              className="h-6 w-6 rounded-full border border-border"
                              style={{ backgroundColor: c }}
                              title={c}
                            />
                          ))}
                        </div>
                      </div>
                      {imageGenEnabled && (
                        <Button
                          variant="ai"
                          className="w-full"
                          onClick={async () => {
                            const job = await generateImage.mutateAsync();
                            setActiveJobId(job.job_id);
                          }}
                        >
                          Generate AI image · 3 credits
                        </Button>
                      )}
                    </div>
                  ) : (
                    <p className="text-small text-text-muted">No creative brief yet.</p>
                  )}
                </TabsContent>

                {post.content?.script && (
                  <TabsContent value="script" className="space-y-3">
                    <p className="text-caption text-text-muted">
                      Estimated duration: {post.content.script.duration_sec}s
                    </p>
                    <div className="overflow-x-auto rounded-card border border-border">
                      <table className="w-full text-left text-caption">
                        <thead className="bg-surface-muted text-text-muted">
                          <tr>
                            <th className="p-2.5">Shot</th>
                            <th className="p-2.5">Visual</th>
                            <th className="p-2.5">Voiceover</th>
                            <th className="p-2.5">On-screen</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {post.content.script.scenes.map((sc, i) => (
                            <tr key={i}>
                              <td className="p-2.5 font-medium">{sc.shot}</td>
                              <td className="p-2.5 text-text-muted">{sc.visual}</td>
                              <td className="p-2.5">{sc.voiceover}</td>
                              <td className="p-2.5 font-medium text-primary-700">
                                {sc.on_screen_text}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </TabsContent>
                )}

                <TabsContent value="history" className="space-y-2">
                  {(versionsQuery.data ?? []).map((v) => (
                    <div
                      key={v.id}
                      className="flex items-center justify-between rounded-control border border-border p-3 text-small"
                    >
                      <div>
                        <p className="font-medium text-text">
                          Version {v.version} · <span className="uppercase">{v.source}</span>
                        </p>
                        <p className="text-caption text-text-muted">
                          {formatDateIST(v.created_at)}
                        </p>
                      </div>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setRestoreTarget(v.version)}
                      >
                        <History className="h-3.5 w-3.5" />
                        Restore
                      </Button>
                    </div>
                  ))}
                  {(versionsQuery.data?.length ?? 0) === 0 && (
                    <p className="text-small text-text-muted">No previous versions yet.</p>
                  )}
                </TabsContent>
              </Tabs>
            </div>
          </>
        )}
      </SheetContent>

      <ConfirmDialog
        open={Boolean(restoreTarget)}
        onOpenChange={(v) => !v && setRestoreTarget(null)}
        title="Restore this version?"
        description="Your current post content will be replaced by the selected version."
        confirmLabel="Restore version"
        loading={restoreVersion.isPending}
        onConfirm={async () => {
          if (restoreTarget === null) return;
          await restoreVersion.mutateAsync(restoreTarget);
          setRestoreTarget(null);
        }}
      />
    </Sheet>
  );
}
