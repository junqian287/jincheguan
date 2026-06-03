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

const nextConfig = {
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
};

export default nextConfig;
