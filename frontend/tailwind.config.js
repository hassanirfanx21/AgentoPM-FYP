// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Tailwind CSS theme: colours and spacing used across the UI.
// WHY: Keeps the look consistent.
// WORKS WITH: globals.css and all components.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  content: [
    './src/pages/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        background: '#0B0E14',
        card: '#12151D',
        'card-hover': '#181C27',
        border: '#1E2430',
        'border-strong': '#2C3444',
        accent: {
          DEFAULT: '#6366F1',
          hover: '#4F46E5',
          light: '#818CF8',
          glow: 'rgba(99, 102, 241, 0.15)',
        },
        slate: {
          950: '#0B0E14',
          900: '#12151D',
          800: '#1E2430',
          700: '#2C3444',
          600: '#475569',
          400: '#94A3B8',
          300: '#CBD5E1',
          100: '#F1F5F9',
        },
        semantic: {
          urgent: '#EF4444',
          blocker: '#F59E0B',
          growth: '#10B981',
          muted: '#64748B',
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
}
