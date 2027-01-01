import type { NextConfig } from "next";

// The browser only ever talks to this site; /api is passed on to the Python backend.
// That means one address to share, and no CORS setup.
const nextConfig: NextConfig = {
  async rewrites() {
    const backend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  experimental: { proxyTimeout: 180_000 },
};

export default nextConfig;
