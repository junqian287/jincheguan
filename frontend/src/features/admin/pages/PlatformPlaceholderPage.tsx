export function PlatformPlaceholderPage({
  title,
  status,
}: {
  title: string;
  status: string;
}) {
  return (
    <div className="flex h-full flex-col bg-[var(--color-canvas)]">
      <header className="border-b border-[var(--color-hairline)] px-6 pb-6 pt-8 sm:px-10 lg:px-14">
        <p className="label-caps mb-2">Platform</p>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[28px] font-medium tracking-tight text-[var(--color-ink)] sm:text-4xl">
            {title}
          </h1>
          <span className="pill">{status}</span>
        </div>
      </header>
      <div className="flex-1 px-6 py-8 sm:px-10 lg:px-14">
        <section className="card-flat max-w-3xl p-6">
          <p className="text-[13px] leading-6 text-[var(--color-ink-muted)]">
            当前版本先完成客户公司管理入口收敛。
          </p>
        </section>
      </div>
    </div>
  );
}
