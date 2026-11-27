// Vercel project configuration (evaluated at build time). Root Directory: `frontend`.
//
// The browser only ever talks to the Vercel domain: /api is proxied to the Render backend.
// That keeps the SameSite=Lax refresh cookie first-party. Leave VITE_API_URL unset.

const backend = (process.env.BACKEND_URL ?? '').trim().replace(/\/+$/, '');

// Failing the build is deliberate: a guessed host would send users' credentials to it.
if (!/^https:\/\/[^/\s]+$/.test(backend)) {
  throw new Error(
    'Set the BACKEND_URL environment variable in Vercel to the Render service origin, ' +
      'for example https://your-service.onrender.com',
  );
}

export const config = {
  framework: 'vite',
  buildCommand: 'pnpm run build',
  outputDirectory: 'dist',
  rewrites: [
    { source: '/api/:path*', destination: `${backend}/api/:path*` },
    // Client-side routing. Real files are served before rewrites apply.
    { source: '/(.*)', destination: '/index.html' },
  ],
  headers: [
    {
      source: '/(.*)',
      headers: [
        { key: 'X-Content-Type-Options', value: 'nosniff' },
        { key: 'X-Frame-Options', value: 'DENY' },
        { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
      ],
    },
    {
      // Never let the edge cache proxied API responses.
      source: '/api/(.*)',
      headers: [{ key: 'x-vercel-enable-rewrite-caching', value: '0' }],
    },
    {
      source: '/assets/(.*)',
      headers: [{ key: 'Cache-Control', value: 'public, max-age=31536000, immutable' }],
    },
  ],
};
