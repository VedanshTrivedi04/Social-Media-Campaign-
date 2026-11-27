import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: ['class'],
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    container: {
      center: true,
      padding: {
        DEFAULT: '1.5rem',
        lg: '2rem',
      },
      screens: {
        '2xl': '1280px',
      },
    },
    extend: {
      fontFamily: {
        sans: [
          'Inter',
          'Noto Sans Devanagari',
          'system-ui',
          '-apple-system',
          'BlinkMacSystemFont',
          'Segoe UI',
          'sans-serif',
        ],
        display: [
          'Plus Jakarta Sans',
          'Inter',
          'Noto Sans Devanagari',
          'system-ui',
          'sans-serif',
        ],
      },
      fontSize: {
        display: ['2.25rem', { lineHeight: '2.75rem', fontWeight: '700', letterSpacing: '-0.02em' }],
        h1: ['1.75rem', { lineHeight: '2.25rem', fontWeight: '700', letterSpacing: '-0.015em' }],
        h2: ['1.375rem', { lineHeight: '1.875rem', fontWeight: '600', letterSpacing: '-0.01em' }],
        h3: ['1.125rem', { lineHeight: '1.625rem', fontWeight: '600' }],
        body: ['0.9375rem', { lineHeight: '1.5rem' }],
        small: ['0.8125rem', { lineHeight: '1.25rem' }],
        caption: ['0.75rem', { lineHeight: '1rem' }],
      },
      colors: {
        background: 'hsl(var(--background))',
        surface: 'hsl(var(--surface))',
        'surface-muted': 'hsl(var(--surface-muted))',
        border: 'hsl(var(--border))',
        'border-strong': 'hsl(var(--border-strong))',
        text: 'hsl(var(--text))',
        'text-muted': 'hsl(var(--text-muted))',
        'text-subtle': 'hsl(var(--text-subtle))',
        primary: {
          50: 'hsl(var(--primary-50))',
          100: 'hsl(var(--primary-100))',
          200: 'hsl(var(--primary-200))',
          500: 'hsl(var(--primary-500))',
          600: 'hsl(var(--primary-600))',
          700: 'hsl(var(--primary-700))',
          DEFAULT: 'hsl(var(--primary-600))',
          foreground: 'hsl(var(--primary-foreground))',
        },
        accent: {
          50: 'hsl(var(--accent-50))',
          500: 'hsl(var(--accent-500))',
          600: 'hsl(var(--accent-600))',
          700: 'hsl(var(--accent-700))',
          DEFAULT: 'hsl(var(--accent-600))',
          foreground: 'hsl(var(--accent-foreground))',
        },
        teal: {
          50: 'hsl(var(--teal-50))',
          500: 'hsl(var(--teal-500))',
          600: 'hsl(var(--teal-600))',
          700: 'hsl(var(--teal-700))',
        },
        success: {
          DEFAULT: 'hsl(var(--success))',
          text: 'hsl(var(--success-text))',
          bg: 'hsl(var(--success-bg))',
        },
        warning: {
          DEFAULT: 'hsl(var(--warning))',
          text: 'hsl(var(--warning-text))',
          bg: 'hsl(var(--warning-bg))',
        },
        danger: {
          DEFAULT: 'hsl(var(--danger))',
          text: 'hsl(var(--danger-text))',
          bg: 'hsl(var(--danger-bg))',
        },
        info: {
          DEFAULT: 'hsl(var(--info))',
          text: 'hsl(var(--info-text))',
          bg: 'hsl(var(--info-bg))',
        },
        platform: {
          instagram: 'hsl(var(--platform-instagram))',
          facebook: 'hsl(var(--platform-facebook))',
          linkedin: 'hsl(var(--platform-linkedin))',
          x: 'hsl(var(--platform-x))',
          youtube: 'hsl(var(--platform-youtube))',
          whatsapp: 'hsl(var(--platform-whatsapp))',
          email: 'hsl(var(--platform-email))',
          google_ads: 'hsl(var(--platform-google-ads))',
        },
      },
      borderRadius: {
        control: '10px',
        card: '14px',
        modal: '16px',
      },
      boxShadow: {
        card: '0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.06)',
        raised: '0 8px 24px rgba(79, 70, 229, 0.08)',
      },
      backgroundImage: {
        'gradient-brand': 'var(--gradient-brand)',
        'gradient-soft': 'var(--gradient-soft)',
      },
    },
  },
  plugins: [],
};

export default config;
