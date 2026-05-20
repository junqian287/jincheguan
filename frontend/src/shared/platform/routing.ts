export const PLATFORM_HOME_PATH = "/platform/companies";
export const PLATFORM_ROUTE_PREFIX = "/platform";

export function isPlatformRoute(pathname: string) {
  return pathname === PLATFORM_ROUTE_PREFIX || pathname.startsWith(`${PLATFORM_ROUTE_PREFIX}/`);
}

export function isPlatformHostname(hostname: string | null | undefined) {
  const normalized = hostname?.trim().toLowerCase();
  return Boolean(normalized?.startsWith("admin.") || normalized?.startsWith("platform."));
}
