export function isNavigationHrefActive(pathname: string, href: string) {
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function getActiveNavigationHref(pathname: string, hrefs: readonly string[]) {
  const matches = hrefs
    .filter((href) => isNavigationHrefActive(pathname, href))
    .sort((left, right) => right.length - left.length);

  return matches[0] ?? null;
}
