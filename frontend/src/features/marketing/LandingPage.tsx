import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Download,
  Layers,
  Sparkles,
  Wand2,
  Zap,
} from 'lucide-react';
import { PlatformIcon } from '@/components/common/PlatformIcon';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { ALL_PLATFORMS } from '@/lib/platform';

const FEATURES = [
  {
    icon: Layers,
    title: 'Brand Kit Memory',
    desc: 'Auto-fill from your website URL, save personas, products, and past posts.',
  },
  {
    icon: Sparkles,
    title: 'Full Strategy & Funnel',
    desc: 'Big idea, content pillars, budget split in ₹, and 15-day funnel phases.',
  },
  {
    icon: Calendar,
    title: 'Drag & Drop 15-Day Calendar',
    desc: 'Grid, List, and Kanban views with Indian festival awareness.',
  },
  {
    icon: Wand2,
    title: '1-Click AI Edit & Translate',
    desc: 'Shorten, add urgency, or translate copy into Hindi and Hinglish.',
  },
  {
    icon: Zap,
    title: '8 Platform Previews',
    desc: 'Live character limits and realistic previews for Instagram, X, LinkedIn & more.',
  },
  {
    icon: Download,
    title: 'Export Anywhere',
    desc: 'Download CSV, Excel, client-ready PDF, or .ics calendar files.',
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-text">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-control bg-gradient-brand text-white">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="font-display text-h3 font-bold">CampaignCraft AI</span>
          </Link>
          <nav className="flex items-center gap-4" aria-label="Marketing navigation">
            <Link to="/pricing" className="text-small font-medium text-text-muted hover:text-text">
              Pricing
            </Link>
            <Link to="/login" className="text-small font-medium text-text-muted hover:text-text">
              Sign in
            </Link>
            <Button asChild size="sm" variant="accent">
              <Link to="/signup">Start free</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main>
        {/* Hero */}
        <section className="bg-gradient-soft border-b border-border py-16 sm:py-24">
          <div className="mx-auto max-w-[1280px] px-6 text-center">
            <Badge variant="teal" className="mb-4">
              Built for Indian D2C brands, founders &amp; solo marketers
            </Badge>
            <h1 className="mx-auto max-w-3xl font-display text-display sm:text-5xl font-bold tracking-tight text-text">
              Turn your Brand Kit into a{' '}
              <span className="bg-gradient-brand bg-clip-text text-transparent">
                15-day multi-platform campaign
              </span>
            </h1>
            <p className="mx-auto mt-4 max-w-2xl text-body sm:text-h3 font-normal text-text-muted">
              Generate a complete marketing strategy, 15-day calendar, and platform-ready posts in
              English, Hindi, or Hinglish — then edit and export in minutes.
            </p>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Button asChild size="lg" variant="accent">
                <Link to="/signup">
                  Start free
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link to="/pricing">See plans</Link>
              </Button>
            </div>

            {/* Product Mock */}
            <div className="mx-auto mt-12 max-w-4xl rounded-modal border border-border bg-surface p-4 shadow-raised sm:p-6 text-left">
              <div className="flex items-center justify-between border-b border-border pb-3">
                <div>
                  <p className="text-caption font-semibold text-primary-600">
                    Diwali Glow Launch · 15-Day Calendar
                  </p>
                  <p className="font-display text-h3 font-bold">Kaveri Botanicals</p>
                </div>
                <Badge variant="success">91/100 Avg Quality</Badge>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                {[
                  { day: 'Day 1 · Reel', hook: '3 reasons your skin dulls before Diwali ✨', status: 'Approved' },
                  { day: 'Day 2 · LinkedIn', hook: 'How we sourced Kashmir saffron for our serum', status: 'Scheduled' },
                  { day: 'Day 3 · WhatsApp', hook: 'VIP early access: Flat 20% off with GLOW20', status: 'Review' },
                ].map((item) => (
                  <div key={item.day} className="rounded-card border border-border bg-background p-3.5 space-y-2">
                    <div className="flex items-center justify-between text-caption">
                      <span className="font-semibold text-text-muted">{item.day}</span>
                      <Badge variant="primary">{item.status}</Badge>
                    </div>
                    <p className="text-small font-medium text-text">{item.hook}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Platforms row */}
        <section className="border-b border-border bg-surface py-8">
          <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-center gap-3 px-6">
            <span className="text-caption font-semibold uppercase tracking-wider text-text-muted mr-2">
              Tailored for
            </span>
            {ALL_PLATFORMS.map((p) => (
              <PlatformIcon key={p} platform={p} showLabel size="md" />
            ))}
          </div>
        </section>

        {/* How it works */}
        <section className="py-16 sm:py-20">
          <div className="mx-auto max-w-[1280px] px-6">
            <h2 className="text-center font-display text-h1 font-bold">How it works</h2>
            <div className="mt-10 grid gap-6 md:grid-cols-3">
              {[
                { step: '1', title: 'Build your Brand Kit', desc: 'Paste your website URL — AI extracts your USP, tone, personas, and products.' },
                { step: '2', title: 'Pick objective & 15 days', desc: 'Choose your goal, ₹ budget, platforms, and English/Hindi/Hinglish.' },
                { step: '3', title: 'Edit, preview & export', desc: 'Tweak captions with AI, drag posts on the calendar, and export CSV/PDF/ICS.' },
              ].map((s) => (
                <Card key={s.step}>
                  <CardContent className="p-6 space-y-2">
                    <span className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary-600 text-small font-bold text-white">
                      {s.step}
                    </span>
                    <h3 className="font-display text-h3 font-semibold">{s.title}</h3>
                    <p className="text-small text-text-muted">{s.desc}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="border-t border-border bg-surface py-16 sm:py-20">
          <div className="mx-auto max-w-[1280px] px-6">
            <h2 className="text-center font-display text-h1 font-bold">
              Everything you need to ship campaigns faster
            </h2>
            <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map((f) => (
                <Card key={f.title}>
                  <CardContent className="p-6 space-y-2.5">
                    <f.icon className="h-6 w-6 text-primary-600" aria-hidden="true" />
                    <h3 className="font-display text-h3 font-semibold">{f.title}</h3>
                    <p className="text-small text-text-muted">{f.desc}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* Pricing teaser */}
        <section className="bg-gradient-soft border-t border-border py-16 text-center">
          <div className="mx-auto max-w-2xl px-6 space-y-4">
            <h2 className="font-display text-h1 font-bold">Start free, upgrade as you grow</h2>
            <p className="text-body text-text-muted">
              Simple ₹ INR monthly plans powered by Razorpay. Cancel anytime.
            </p>
            <div className="flex flex-wrap justify-center gap-4 text-small text-text">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-success" /> Free tier included
              </span>
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-success" /> No workspaces bloat
              </span>
            </div>
            <Button asChild size="lg" variant="accent">
              <Link to="/signup">Create free account</Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-surface py-8 text-center text-caption text-text-muted">
        © {new Date().getFullYear()} CampaignCraft AI · Built for Indian founders &amp; marketers
      </footer>
    </div>
  );
}
