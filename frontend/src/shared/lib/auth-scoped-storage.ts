import type { User } from "@/shared/auth/types/user";

export const AUTH_SCOPED_STORAGE_PREFIXES = [
  "jincheguan.pageState.v1.",
  "jincheguan.pageTabs.v1.",
  "jincheguan.stockOut.plateHandling.v1.",
  "jincheguan.assistant.conversationId.",
  "jincheguan.assistant.float.position",
];

export function buildUserStorageScope(user: Pick<User, "company_id" | "id"> | null | undefined) {
  if (!user) return "anonymous";
  return `${user.company_id}:${user.id}`;
}

export function scopedStorageKey(prefix: string, key: string, scope: string) {
  return `${prefix}.${scope}.${key}`;
}

export function clearAuthScopedBrowserState(storage: Storage | undefined = globalThis.localStorage) {
  if (!storage) return;
  const keys: string[] = [];
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index);
    if (key && AUTH_SCOPED_STORAGE_PREFIXES.some((prefix) => key.startsWith(prefix))) {
      keys.push(key);
    }
  }
  for (const key of keys) {
    storage.removeItem(key);
  }
}
