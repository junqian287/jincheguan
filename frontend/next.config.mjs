import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js";

function remotePatternFromUrl(value) {
  if (!value?.trim()) return null;
  try {
    const url = new URL(value.trim());
    const pattern = {
      protocol: url.protocol.replace(":", ""),
      hostname: url.hostname,
      pathname: "/**",
    };
    if (url.port) {
      pattern.port = url.port;
    }
    return pattern;
  } catch {
    return null;
  }
}

const productionAssetRemotePattern = remotePatternFromUrl(
  process.env.NEXT_PUBLIC_ASSET_BASE_URL
);

const nextConfig = (phase) => ({
  // Keep `next dev` isolated from `next build`; concurrent writes to one `.next`
  // directory leave the running dev server pointing at CSS/JS files that no longer exist.
  distDir: phase === PHASE_DEVELOPMENT_SERVER ? ".next-dev" : ".next",
  eslint: {
    ignoreDuringBuilds: true,
  },
  devIndicators: false,
  experimental: {
    webpackBuildWorker: false,
    parallelServerCompiles: false,
    parallelServerBuildTraces: false,
  },
  async rewrites() {
    if (process.env.NODE_ENV !== "development") return [];
    const target = process.env.DEV_API_PROXY_TARGET || "http://localhost:8001";
    return [
      { source: "/api/:path*", destination: `${target}/api/:path*` },
    ];
  },
  images: {
    remotePatterns: [
      {
        protocol: "http",
        hostname: "localhost",
        port: "9000",
        pathname: "/**",
      },
      {
        protocol: "http",
        hostname: "localhost",
        port: "9002",
        pathname: "/**",
      },
      {
        protocol: "https",
        hostname: "assets.aceternity.com",
        pathname: "/**",
      },
      {
        protocol: "https",
        hostname: "images.unsplash.com",
        pathname: "/**",
      },
      ...(productionAssetRemotePattern ? [productionAssetRemotePattern] : []),
    ],
  },
});

export default nextConfig;
