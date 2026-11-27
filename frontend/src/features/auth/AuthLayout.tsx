import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Calendar, CheckCircle2, Sparkles } from 'lucide-react';

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="flex flex-col justify-between bg-background px-6 py-8 sm:px-12">
        <div>
          <Link to="/" className="inline-flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-control bg-gradient-brand text-white shadow-sm">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="font-display text-h3 font-bold text-text">CampaignCraft AI</span>
          </Link>
        </div>

        <div className="mx-auto my-10 w-full max-w-md rounded-modal border border-border bg-surface p-6 shadow-card sm:p-8">
          <h1 className="font-display text-h1 font-bold text-text">{title}</h1>
          <p className="mt-1.5 text-small text-text-muted">{subtitle}</p>
          <div className="mt-6">{children}</div>
        </div>

        <p className="text-center text-caption text-text-subtle">
          Single-user workspace · Built for Indian founders &amp; marketers
        </p>
      </div>

      <div className="hidden lg:flex flex-col justify-between bg-gradient-brand p-12 text-white">
        <div className="inline-flex w-fit items-center gap-2 rounded-full bg-white/15 px-3.5 py-1.5 text-caption font-medium backdrop-blur">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          15-day multi-platform campaigns in 60 seconds
        </div>

        <div className="space-y-6">
          <blockquote className="font-display text-h1 font-semibold leading-snug">
            “We went from a blank page to a full 15-day Diwali launch calendar across Instagram,
            LinkedIn, and WhatsApp in under two minutes.”
          </blockquote>
          <p className="text-small text-white/80">— Ananya Rao, Founder at Kaveri Botanicals</p>

          <div className="rounded-modal border border-white/20 bg-white/10 p-5 backdrop-blur">
            <div className="flex items-center justify-between text-caption text-white/80">
              <span className="flex items-center gap-1.5 font-medium">
                <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                Diwali Glow Launch · Day 1–15
              </span>
              <span className="rounded-full bg-white/20 px-2 py-0.5 font-semibold text-white">
                92/100 Quality
              </span>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2">
              {['Day 1 · Reel', 'Day 2 · Carousel', 'Day 3 · WhatsApp'].map((item) => (
                <div key={item} className="rounded-control bg-white/15 p-2.5 text-caption">
                  <CheckCircle2 className="mb-1 h-3.5 w-3.5 text-teal-50" aria-hidden="true" />
                  <p className="font-medium">{item}</p>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="text-caption text-white/75">
          ₹ INR billing · Asia/Kolkata (IST) · English, Hindi &amp; Hinglish
        </div>
      </div>
    </div>
  );
}
