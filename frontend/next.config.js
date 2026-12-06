// ─── In plain words ────────────────────────────────────────────────────────────────────────────
// WHAT: Next.js settings, including the security headers (CSP, X-Frame-Options...).
// WHY: Browser-side hardening lives in one place.
// WORKS WITH: Next.js build/server.
// ───────────────────────────────────────────────────────────────────────────────────────────────
/** @type {import('next').NextConfig} */
const isProd = process.env.NODE_ENV === 'production';

// Where the FastAPI backend lives (override for Docker / deployment).
const BACKEND_URL = process.env.BACKEND_URL || 'http://127.0.0.1:8000';

// Baseline security headers (clickjacking, MIME sniffing, referrer leakage, powerful APIs).
const securityHeaders = [
  { key: 'X-Frame-Options', value: 'DENY' },
  { key: 'X-Content-Type-Options', value: 'nosniff' },
  { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
  { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
  // CSP only in production: the Next.js dev server needs eval() for hot reload.
  ...(isProd
    ? [{
        key: 'Content-Security-Policy',
        value: [
          "default-src 'self'",
          "script-src 'self' 'unsafe-inline'", // Next.js inline bootstrap scripts
          "style-src 'self' 'unsafe-inline'",
          "img-src 'self' data:",
          "font-src 'self' data:",
          "connect-src 'self'",
          "frame-ancestors 'none'",
          "base-uri 'self'",
          "form-action 'self'",
        ].join('; '),
      }]
    : []),
];

const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async headers() {
    return [{ source: '/:path*', headers: securityHeaders }];
  },
  async rewrites() {
    return [
      {
        source: '/api/backend/:path*',
        destination: `${BACKEND_URL}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
