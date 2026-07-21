const DEFAULT_ASSET_BASE_URL = "http://localhost:9002";
const BUILT_IN_ASSET_PREFIXES = ["/vehicle-image-library/"] as const;

function trimTrailingSlash(value: string) {
  return value.replace(/\/+$/, "");
}

export function getAssetBaseUrl() {
  return trimTrailingSlash(
    process.env.NEXT_PUBLIC_ASSET_BASE_URL?.trim() || DEFAULT_ASSET_BASE_URL
  );
}

export function resolvePublicAssetUrl(input: string | null | undefined): string | null {
  if (!input?.trim()) return null;

  const raw = input.trim();
  if (BUILT_IN_ASSET_PREFIXES.some((prefix) => raw.startsWith(prefix))) {
    return raw;
  }
  const assetBaseUrl = getAssetBaseUrl();

  try {
    const url = new URL(raw, `${assetBaseUrl}/`);
    const hasExplicitProtocol = /^[a-zA-Z][a-zA-Z\d+.-]*:/.test(raw);
    const isLegacyLocalAsset =
      ["localhost", "127.0.0.1"].includes(url.hostname) &&
      ["9000", "9001"].includes(url.port);

    if (!hasExplicitProtocol || isLegacyLocalAsset) {
      return `${assetBaseUrl}${url.pathname}${url.search}${url.hash}`;
    }

    return url.toString();
  } catch {
    return raw;
  }
}
