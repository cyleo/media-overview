import type { NextConfig } from "next";

const backendUrl = process.env.INTERNAL_API_URL || "http://media-overview-backend:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  images: { unoptimized: true },
  // Keep "/api/x/" as sent: without this Next.js first redirects to "/api/x", the backend then redirects back to
  // "/api/x/" on its own internal host name, and the browser cannot follow that (found running without a proxy, 2026-11-29).
  skipTrailingSlashRedirect: true,
  // The rewrite proxy cuts a request off after 30 s by default; reading a full shelf can take longer.
  experimental: { proxyTimeout: 120_000 },
  // One origin for the browser: the backend needs no public port and no CORS.
  async rewrites() {
    // "/api/:path*/" first: ":path*" alone drops a trailing slash, and FastAPI routes like "/api/settings/" need it.
    return ["/api/:path*/", "/api/:path*", "/uploads/:path*", "/mcp"].map((source) => ({ source, destination: `${backendUrl}${source}` }));
  },
};

export default nextConfig;
