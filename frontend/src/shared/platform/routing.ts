export const PLATFORM_ROUTE_PREFIX = "/platform";

export function isPlatformRoute(pathname: string) {
  return pathname === PLATFORM_ROUTE_PREFIX || pathname.startsWith(`${PLATFORM_ROUTE_PREFIX}/`);
}
