import { useState } from 'react';
import { Sparkles, Trash2 } from 'lucide-react';
import { toast } from 'sonner';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Progress } from '@/components/ui/progress';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet';
import { Skeleton } from '@/components/ui/skeleton';
import { Slider } from '@/components/ui/slider';
import { Switch } from '@/components/ui/switch';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';
import { ColorPicker } from '@/components/common/ColorPicker';
import { Combobox } from '@/components/common/Combobox';
import { ConfirmDialog } from '@/components/common/ConfirmDialog';
import { CreditsMeter } from '@/components/common/CreditsMeter';
import { DateRangePicker } from '@/components/common/DateRangePicker';
import { EmptyState } from '@/components/common/EmptyState';
import { ErrorState } from '@/components/common/ErrorState';
import { FileDropzone } from '@/components/common/FileDropzone';
import { PageHeader } from '@/components/common/PageHeader';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { ScoreRing } from '@/components/common/ScoreRing';
import { Stepper } from '@/components/common/Stepper';
import { TagInput } from '@/components/common/TagInput';
import { ALL_PLATFORMS } from '@/lib/platform';

const TOKEN_SWATCHES = [
  { name: 'primary-50', cls: 'bg-primary-50 border' },
  { name: 'primary-100', cls: 'bg-primary-100' },
  { name: 'primary-500', cls: 'bg-primary-500 text-white' },
  { name: 'primary-600', cls: 'bg-primary-600 text-white' },
  { name: 'primary-700', cls: 'bg-primary-700 text-white' },
  { name: 'accent-50', cls: 'bg-accent-50 border' },
  { name: 'accent-500', cls: 'bg-accent-500 text-white' },
  { name: 'accent-600', cls: 'bg-accent-600 text-white' },
  { name: 'teal-50', cls: 'bg-teal-50 border' },
  { name: 'teal-500', cls: 'bg-teal-500 text-white' },
  { name: 'teal-600', cls: 'bg-teal-600 text-white' },
  { name: 'success', cls: 'bg-success text-white' },
  { name: 'warning', cls: 'bg-warning text-white' },
  { name: 'danger', cls: 'bg-danger text-white' },
  { name: 'info', cls: 'bg-info text-white' },
];

export default function UiGalleryPage() {
  const [caption, setCaption] = useState('Festive skincare glow for Diwali ✨');
  const [sliderVal, setSliderVal] = useState([65]);
  const [switchOn, setSwitchOn] = useState(true);
  const [colors, setColors] = useState(['#4F46E5', '#14B8A6', '#F43F5E']);
  const [tags, setTags] = useState(['#DiwaliGlow', '#CleanBeauty']);
  const [industry, setIndustry] = useState('D2C Skincare');
  const [startDate, setStartDate] = useState('2026-12-08');
  const [confirmOpen, setConfirmOpen] = useState(false);

  return (
    <TooltipProvider>
      <div className="mx-auto max-w-[1280px] space-y-8 p-6 lg:p-8">
        <PageHeader
          title="Design System & UI Gallery"
          description="Light theme tokens, typography, and every shared component."
          actions={
            <Button variant="ai" onClick={() => toast.success('Tokens & components ready!')}>
              Test Toast
            </Button>
          }
        />

        <Card>
          <CardHeader>
            <CardTitle>Colour Tokens & Gradients</CardTitle>
            <CardDescription>HSL CSS variables mapped in Tailwind</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {TOKEN_SWATCHES.map((t) => (
                <div
                  key={t.name}
                  className={`flex h-14 items-end rounded-control p-2 text-caption font-medium ${t.cls}`}
                >
                  {t.name}
                </div>
              ))}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex h-16 items-center justify-center rounded-card bg-gradient-brand text-small font-semibold text-white">
                --gradient-brand
              </div>
              <div className="flex h-16 items-center justify-center rounded-card border bg-gradient-soft text-small font-semibold text-text">
                --gradient-soft
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Buttons, Badges & Platform Chips</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Button variant="primary">Primary</Button>
              <Button variant="secondary">Secondary</Button>
              <Button variant="accent">Accent</Button>
              <Button variant="outline">Outline</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="destructive">Destructive</Button>
              <Button variant="ai">AI Generate</Button>
              <Button loading>Loading</Button>
            </div>
            <div className="flex flex-wrap gap-2">
              <Badge>Draft</Badge>
              <Badge variant="warning">Review</Badge>
              <Badge variant="success">Approved</Badge>
              <Badge variant="info">Scheduled</Badge>
              <Badge variant="violet">Posted</Badge>
              <Badge variant="teal">
                <Sparkles className="h-3 w-3" /> AI suggested
              </Badge>
              <Badge variant="accent">Conversion</Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              {ALL_PLATFORMS.map((p) => (
                <PlatformIcon key={p} platform={p} showLabel />
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Form Controls</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-6 md:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="demo-input">Brand Name</Label>
              <Input id="demo-input" placeholder="e.g. Kaveri Botanicals" />
            </div>
            <div className="space-y-2">
              <Label>Industry Combobox</Label>
              <Combobox
                options={['D2C Skincare', 'EdTech', 'SaaS', 'Food & Beverage', 'Fashion']}
                value={industry}
                onChange={setIndustry}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="demo-textarea">Caption with Counter</Label>
              <Textarea
                id="demo-textarea"
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                maxCount={280}
              />
            </div>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label>Tone Slider ({sliderVal[0]}%)</Label>
                <Slider value={sliderVal} onValueChange={setSliderVal} max={100} step={1} />
              </div>
              <div className="flex items-center justify-between">
                <Label htmlFor="demo-switch">Auto-adapt platforms</Label>
                <Switch id="demo-switch" checked={switchOn} onCheckedChange={setSwitchOn} />
              </div>
              <Select defaultValue="english">
                <SelectTrigger aria-label="Language">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="english">English</SelectItem>
                  <SelectItem value="hindi">Hindi (हिन्दी)</SelectItem>
                  <SelectItem value="hinglish">Hinglish</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label>Brand Colours</Label>
              <ColorPicker colors={colors} onChange={setColors} />
            </div>
            <div className="space-y-2">
              <Label>Hashtags</Label>
              <TagInput values={tags} onChange={setTags} prefix="#" />
            </div>
            <div className="space-y-2 md:col-span-2">
              <Label>15-Day Campaign Window</Label>
              <DateRangePicker startDate={startDate} onChange={setStartDate} />
            </div>
            <div className="md:col-span-2">
              <FileDropzone onFilesSelected={(f) => toast.info(`Selected ${f[0]?.name}`)} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Indicators, Overlays & States</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <Stepper
              currentStep={1}
              steps={[
                { id: '1', label: 'Brand', description: 'Select kit' },
                { id: '2', label: 'Objective', description: 'Pick goal' },
                { id: '3', label: 'Settings', description: 'Budget & dates' },
              ]}
            />
            <div className="flex flex-wrap items-center gap-6">
              <ScoreRing score={91} size="lg" />
              <ScoreRing score={72} size="md" />
              <ScoreRing score={48} size="sm" />
              <Avatar>
                <AvatarFallback>KB</AvatarFallback>
              </Avatar>
              <div className="w-56">
                <CreditsMeter balance={38} monthlyTotal={50} />
              </div>
            </div>
            <Progress value={62} />
            <Tabs defaultValue="a">
              <TabsList>
                <TabsTrigger value="a">Strategy</TabsTrigger>
                <TabsTrigger value="b">Calendar</TabsTrigger>
              </TabsList>
              <TabsContent value="a" className="text-small text-text-muted">
                Strategy tab content preview.
              </TabsContent>
              <TabsContent value="b" className="text-small text-text-muted">
                Calendar tab content preview.
              </TabsContent>
            </Tabs>
            <div className="flex flex-wrap gap-2">
              <Dialog>
                <DialogTrigger asChild>
                  <Button variant="outline">Open Dialog</Button>
                </DialogTrigger>
                <DialogContent>
                  <DialogHeader>
                    <DialogTitle>Sample Dialog</DialogTitle>
                    <DialogDescription>Focus-trapped accessible modal.</DialogDescription>
                  </DialogHeader>
                  <DialogFooter>
                    <Button>Done</Button>
                  </DialogFooter>
                </DialogContent>
              </Dialog>

              <Sheet>
                <SheetTrigger asChild>
                  <Button variant="outline">Open Sheet</Button>
                </SheetTrigger>
                <SheetContent>
                  <SheetHeader>
                    <SheetTitle>Post Editor Drawer</SheetTitle>
                    <SheetDescription>680px right-side sheet.</SheetDescription>
                  </SheetHeader>
                </SheetContent>
              </Sheet>

              <Popover>
                <PopoverTrigger asChild>
                  <Button variant="outline">Open Popover</Button>
                </PopoverTrigger>
                <PopoverContent>Regenerate with instructions popover.</PopoverContent>
              </Popover>

              <Tooltip>
                <TooltipTrigger asChild>
                  <Button variant="outline">Hover Tooltip</Button>
                </TooltipTrigger>
                <TooltipContent>Costs 1 AI credit</TooltipContent>
              </Tooltip>

              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="outline">Dropdown</Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem>Export CSV</DropdownMenuItem>
                  <DropdownMenuItem>Export PDF</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>

              <Button variant="destructive" onClick={() => setConfirmOpen(true)}>
                <Trash2 className="h-4 w-4" /> Confirm Dialog
              </Button>
              <ConfirmDialog
                open={confirmOpen}
                onOpenChange={setConfirmOpen}
                title="Delete campaign?"
                description="This action cannot be undone."
                destructive
                onConfirm={() => {
                  setConfirmOpen(false);
                  toast.success('Confirmed');
                }}
              />
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <EmptyState
                title="No campaigns yet"
                description="Create your first brand kit and launch a 15-day campaign."
                action={<Button>Create brand</Button>}
              />
              <ErrorState onRetry={() => toast.info('Retrying…')} />
            </div>
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-20 w-full" />
            </div>
          </CardContent>
        </Card>
      </div>
    </TooltipProvider>
  );
}
