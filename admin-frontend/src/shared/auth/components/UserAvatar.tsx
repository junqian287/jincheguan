"use client";

import type { User } from "@/shared/auth/types/user";
import { cn } from "@/shared/lib/utils";

type UserAvatarSize = "sm" | "md" | "lg" | "xl";

const SIZE_CLASS: Record<UserAvatarSize, string> = {
  sm: "h-9 w-9 text-[13px]",
  md: "h-11 w-11 text-[15px]",
  lg: "h-16 w-16 text-[24px]",
  xl: "h-24 w-24 text-[34px]",
};

export function UserAvatar({
  user,
  size = "md",
  className,
}: {
  user: User | null | undefined;
  size?: UserAvatarSize;
  className?: string;
}) {
  const displayName = user?.real_name || user?.username || "未登录";
  const initial = displayName.slice(0, 1).toUpperCase();

  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full bg-[var(--color-accent)] font-medium text-white shadow-[inset_0_0_0_1px_rgb(255_255_255_/_0.35)]",
        SIZE_CLASS[size],
        className
      )}
      aria-hidden
    >
      {user?.avatar_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={user.avatar_url} alt={displayName} className="h-full w-full object-cover" />
      ) : (
        initial
      )}
    </span>
  );
}
