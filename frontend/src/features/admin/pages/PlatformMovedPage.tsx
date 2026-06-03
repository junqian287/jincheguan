import Link from "next/link";

export function getPlatformAdminUrl(path = "/companies") {
  const raw =
    process.env.ADMIN_FRONTEND_URL?.trim() ||
    process.env.NEXT_PUBLIC_ADMIN_FRONTEND_URL?.trim();
  if (!raw) return null;
  return new URL(path, raw).toString();
}

export function PlatformMovedPage() {
  const adminUrl = getPlatformAdminUrl();
  return (
    <div className="flex h-full items-center justify-center px-8">
      <section className="card-editorial max-w-md px-10 py-12 text-center">
        <h1 className="text-[24px] font-medium tracking-tight text-[var(--color-ink)]">
          平台后台已独立部署
        </h1>
        <p className="mt-3 text-[13px] leading-6 text-[var(--color-ink-muted)]">
          当前主系统不再承载平台管理功能。请配置后台域名后从独立平台后台访问。
        </p>
        {adminUrl ? (
          <Link href={adminUrl} className="btn-ink mt-6">
            打开平台后台
          </Link>
        ) : null}
      </section>
    </div>
  );
}
