import type { NextConfig } from "next";

const backendUrl = process.env.INTERNAL_API_URL || "http://media-overview-backend:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  images: { unoptimized: true },
  // The rewrite proxy cuts a request off after 30 s by default; reading a full shelf can take longer.
  experimental: { proxyTimeout: 120_000 },
  // One origin for the browser: the backend needs no public port and no CORS.
  async rewrites() {
    return ["/api/:path*", "/uploads/:path*", "/mcp"].map((source) => ({ source, destination: `${backendUrl}${source}` }));
  },
};

export default nextConfig;
