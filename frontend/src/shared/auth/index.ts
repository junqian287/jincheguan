export { AuthGate } from "@/shared/auth/AuthGate";
export { AuthProvider, useAuth } from "@/shared/auth/AuthProvider";
export { UserAvatar } from "@/shared/auth/components/UserAvatar";
export * from "@/shared/auth/api/auth";
export * from "@/shared/auth/api/users";
export * from "@/shared/auth/hooks/useUsers";
export {
  AUTH_TOKEN_COOKIE_KEY,
  DEFAULT_AUTHENTICATED_PATH,
  LOGIN_PATH,
  REGISTER_PATH,
  PRICING_PATH,
} from "@/shared/auth/constants";
export type * from "@/shared/auth/types/auth";
export type * from "@/shared/auth/types/user";
