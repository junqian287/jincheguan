import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import {
  Apple,
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  CheckCircle2,
  CircleGauge,
  Download,
  FileCheck2,
  Globe2,
  HardDriveDownload,
  KeyRound,
  Laptop,
  LockKeyhole,
  MonitorDown,
  QrCode,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Store,
} from "lucide-react";
import { ANDROID_RELEASE } from "@/features/downloads/androidRelease";
import { LOGIN_PATH } from "@/shared/auth";
import { ProductLogo } from "@/shared/ui/ProductLogo";

export const metadata: Metadata = {
  title: "App 下载 - 云车管",
  description: "下载云车管 Android 正式签名安装包，并查看 iOS、HarmonyOS、桌面端和 Web 端计划。",
};

const installSteps = [
  {
    title: "下载安装包",
    description: "点击页面上的下载按钮，建议使用华为浏览器、Chrome 或系统浏览器。",
  },
  {
    title: "打开下载记录",
    description: "下载完成后，在浏览器下载记录或手机“文件管理”的下载目录中打开 APK。",
  },
  {
    title: "允许本次安装",
    description: "若系统拦截，请只为当前浏览器或文件管理开启“允许安装未知应用”。",
  },
  {
    title: "安装并登录",
    description: "确认应用名称为“云车管”，完成安装后使用已有门店账号登录。",
  },
] as const;

const troubleshooting = [
  {
    icon: RefreshCcw,
    title: "提示“与现有应用签名不一致”",
    description:
      "手机里装过更早的测试包。先卸载旧版云车管，再重新安装本页下载的正式签名版本；云端业务数据不会因此删除。",
  },
  {
    icon: FileCheck2,
    title: "提示“解析软件包错误”",
    description: `删除未完成的文件后重新下载。完整文件应为 ${ANDROID_RELEASE.fileSizeLabel}，扩展名必须保留为 .apk。`,
  },
  {
    icon: ShieldAlert,
    title: "华为手机阻止安装",
    description:
      "进入“设置 → 安全 → 更多安全设置 → 安装外部来源应用”，为刚才使用的浏览器或文件管理临时授权。",
  },
] as const;

const releaseHighlights = [
  {
    icon: BadgeCheck,
    title: `Android v${ANDROID_RELEASE.versionName} 正式发布`,
    detail: ANDROID_RELEASE.publishedAt,
  },
  {
    icon: Store,
    title: "支持华为及主流安卓手机",
    detail: ANDROID_RELEASE.minAndroid,
  },
  {
    icon: ShieldCheck,
    title: "正式签名与文件校验",
    detail: ANDROID_RELEASE.fileSizeLabel,
  },
] as const;

type PlatformEntryItem = {
  name: string;
  status: string;
  description: string;
  icon: LucideIcon;
  href?: string;
  available: boolean;
};

const platformEntries: PlatformEntryItem[] = [
  {
    name: "Android",
    status: "可下载",
    description: `v${ANDROID_RELEASE.versionName}`,
    icon: Smartphone,
    href: ANDROID_RELEASE.downloadPath,
    available: true,
  },
  {
    name: "iOS",
    status: "筹备中",
    description: "入口已预留",
    icon: Apple,
    available: false,
  },
  {
    name: "HarmonyOS",
    status: "筹备中",
    description: "入口已预留",
    icon: CircleGauge,
    available: false,
  },
  {
    name: "Windows",
    status: "规划中",
    description: "桌面客户端",
    icon: MonitorDown,
    available: false,
  },
  {
    name: "macOS",
    status: "规划中",
    description: "桌面客户端",
    icon: Laptop,
    available: false,
  },
  {
    name: "Web 管理端",
    status: "可登录",
    description: "浏览器直接使用",
    icon: Globe2,
    href: LOGIN_PATH,
    available: true,
  },
];

function PageHeader() {
  return (
    <header className="mx-auto flex h-[72px] max-w-7xl items-center justify-between px-5 sm:px-8 lg:px-10">
      <Link href="/" className="inline-flex items-center" aria-label="回到云车管首页">
        <ProductLogo alt="云车管" priority className="h-8 w-auto brightness-0 invert" />
      </Link>

      <div className="flex items-center gap-2">
        <Link
          href="/"
          className="hidden h-10 items-center gap-1.5 rounded-lg px-4 text-[14px] font-medium text-white/72 transition-colors hover:bg-white/10 hover:text-white sm:inline-flex"
        >
          <ArrowLeft size={15} strokeWidth={2} aria-hidden />
          返回首页
        </Link>
        <Link
          href={LOGIN_PATH}
          className="inline-flex h-10 items-center justify-center rounded-lg border border-white/24 bg-white/10 px-5 text-[14px] font-semibold text-white transition-colors hover:bg-white/18"
        >
          登录
        </Link>
      </div>
    </header>
  );
}

function PlatformEntry({ entry }: { entry: PlatformEntryItem }) {
  const Icon = entry.icon;
  const content = (
    <>
      <span
        className={`flex h-[68px] w-[68px] items-center justify-center rounded-full border transition-colors sm:h-[76px] sm:w-[76px] ${
          entry.available
            ? "border-white/50 bg-white text-[#1554E8] group-hover:bg-[#EAF0FF]"
            : "border-white/18 bg-white/10 text-white/62"
        }`}
      >
        <Icon size={29} strokeWidth={1.8} aria-hidden />
      </span>
      <span className="mt-3 text-[14px] font-semibold text-white">{entry.name}</span>
      <span className={`mt-1 text-[11px] font-medium ${entry.available ? "text-white/82" : "text-white/48"}`}>
        {entry.status}
      </span>
      <span className="mt-0.5 text-[10px] text-white/40">{entry.description}</span>
    </>
  );

  if (entry.href) {
    return (
      <a
        href={entry.href}
        className="group flex min-h-[150px] flex-col items-center justify-start rounded-2xl px-2 py-3 text-center outline-none transition-colors hover:bg-white/[0.07] focus-visible:ring-2 focus-visible:ring-white"
      >
        {content}
      </a>
    );
  }

  return (
    <div
      aria-disabled="true"
      className="flex min-h-[150px] flex-col items-center justify-start rounded-2xl px-2 py-3 text-center"
    >
      {content}
    </div>
  );
}

export default function DownloadPage() {
  return (
    <main className="min-h-screen bg-[#F7F9FC] text-[#111827]">
      <section className="overflow-hidden border-b-[10px] border-[#DCE7FF] bg-[#1554E8] text-white">
        <PageHeader />

        <div className="mx-auto max-w-7xl px-5 pb-14 pt-10 sm:px-8 sm:pb-16 sm:pt-14 lg:px-10 lg:pt-10">
          <div className="mx-auto flex max-w-3xl flex-col items-center text-center">
            <span className="flex h-16 w-16 items-center justify-center rounded-2xl bg-white sm:h-[72px] sm:w-[72px] lg:h-16 lg:w-16">
              <ProductLogo mark alt="云车管" className="h-12 w-12 sm:h-14 sm:w-14 lg:h-12 lg:w-12" />
            </span>
            <p className="mt-4 text-[17px] font-semibold tracking-[0.12em] text-white/88">云车管</p>
            <h1 className="mt-5 font-sans text-[42px] font-bold leading-[1.02] tracking-[-0.05em] text-white sm:text-[58px] lg:text-[64px]">
              把云车管，装进手机。
            </h1>
            <p className="mt-5 max-w-2xl text-[15px] leading-7 text-white/70 sm:text-[17px] sm:leading-8">
              门店经营随身处理，库存、销售、车辆状态随时可查。
            </p>
          </div>

          <div className="mx-auto mt-8 flex max-w-3xl flex-col items-center justify-center gap-4 sm:mt-9 sm:flex-row sm:items-stretch lg:mt-7">
            <div className="flex w-full max-w-[420px] flex-col justify-center rounded-2xl border border-white/18 bg-[#1047CC] p-4 sm:p-5">
              <a
                data-testid="android-apk-download"
                href={ANDROID_RELEASE.downloadPath}
                className="group inline-flex min-h-14 w-full items-center justify-center gap-3 rounded-xl bg-white px-6 py-3 text-[#1147C7] outline-none transition-colors hover:bg-[#EEF3FF] focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#1047CC]"
              >
                <Download size={21} strokeWidth={2.2} aria-hidden />
                <span className="text-left">
                  <span className="block text-[15px] font-bold">下载 Android 安装包</span>
                  <span className="mt-0.5 block text-[11px] font-medium text-[#1554E8]/62">
                    v{ANDROID_RELEASE.versionName} · 正式签名 APK · {ANDROID_RELEASE.fileSizeLabel}
                  </span>
                </span>
              </a>
              <div className="mt-3 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-[11px] text-white/58">
                <span>{ANDROID_RELEASE.minAndroid}+</span>
                <span className="h-1 w-1 rounded-full bg-white/36" aria-hidden />
                <span>支持华为及主流安卓</span>
                <span className="h-1 w-1 rounded-full bg-white/36" aria-hidden />
                <span>无需应用商店</span>
              </div>
            </div>

            <aside className="hidden w-[156px] shrink-0 flex-col items-center justify-center rounded-2xl bg-white p-3 text-[#111827] sm:flex">
              <Image
                src={ANDROID_RELEASE.qrCodePath}
                alt="云车管 Android 下载页二维码"
                width={640}
                height={640}
                priority
                unoptimized
                className="aspect-square w-[116px] rounded-lg object-contain"
              />
              <p className="mt-2 flex items-center gap-1.5 text-[11px] font-semibold text-[#4B5563]">
                <QrCode size={13} aria-hidden /> 手机扫码下载
              </p>
            </aside>
          </div>

          <div className="mx-auto mt-10 grid max-w-4xl gap-px overflow-hidden rounded-2xl border border-white/16 bg-white/16 sm:grid-cols-3 lg:mt-8">
            {releaseHighlights.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.title} className="flex items-center gap-3 bg-[#1554E8] px-4 py-4 sm:px-5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/12 text-white/80">
                    <Icon size={17} strokeWidth={2} aria-hidden />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-[12px] font-semibold text-white/88">{item.title}</p>
                    <p className="mt-1 text-[10px] text-white/45">{item.detail}</p>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mx-auto mt-9 max-w-6xl border-t border-white/16 pt-7 lg:mt-7 lg:pt-6">
            <div className="mb-2 flex items-center justify-between">
              <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-white/45">全平台入口</p>
              <p className="text-[11px] text-white/42">其他端按发布计划逐步开放</p>
            </div>
            <div className="grid grid-cols-2 gap-1 sm:grid-cols-3 lg:grid-cols-6">
              {platformEntries.map((entry) => (
                <PlatformEntry key={entry.name} entry={entry} />
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="px-5 py-16 sm:px-8 sm:py-20 lg:py-24">
        <div className="mx-auto max-w-6xl">
          <div className="max-w-2xl">
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-[#1554E8]">Install</p>
            <h2 className="mt-4 text-[30px] font-bold tracking-[-0.035em] sm:text-[44px]">四步完成安装</h2>
            <p className="mt-4 text-[15px] leading-7 text-[#667085]">
              华为手机的设置名称会因 HarmonyOS 或 EMUI 版本略有不同，核心是只给本次使用的浏览器或文件管理安装权限。
            </p>
          </div>

          <ol className="mt-9 grid gap-3 md:grid-cols-2 lg:grid-cols-4">
            {installSteps.map((step, index) => (
              <li key={step.title} className="rounded-2xl border border-[#E4E9F2] bg-white p-5">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#EAF0FF] font-mono text-[12px] font-bold text-[#1554E8]">
                  {index + 1}
                </span>
                <h3 className="mt-6 text-[16px] font-semibold">{step.title}</h3>
                <p className="mt-3 text-[13px] leading-6 text-[#667085]">{step.description}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="border-y border-[#E4E9F2] bg-white px-5 py-16 sm:px-8 sm:py-20 lg:py-24">
        <div className="mx-auto max-w-6xl">
          <div className="grid gap-10 lg:grid-cols-[0.72fr_1.28fr] lg:gap-16">
            <div>
              <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-[#1554E8]">Troubleshooting</p>
              <h2 className="mt-4 text-[30px] font-bold tracking-[-0.035em] sm:text-[44px]">遇到问题？</h2>
              <p className="mt-4 max-w-md text-[15px] leading-7 text-[#667085]">
                先对照手机上的原始提示。多数问题来自旧测试包冲突、下载不完整或安装来源权限未开启。
              </p>
            </div>

            <div className="divide-y divide-[#E4E9F2] border-y border-[#E4E9F2]">
              {troubleshooting.map((item) => {
                const Icon = item.icon;
                return (
                  <article key={item.title} className="grid gap-4 py-6 sm:grid-cols-[44px_1fr]">
                    <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#EEF3FF] text-[#1554E8]">
                      <Icon size={19} strokeWidth={2} aria-hidden />
                    </span>
                    <div>
                      <h3 className="text-[15px] font-semibold">{item.title}</h3>
                      <p className="mt-2 text-[13px] leading-6 text-[#667085]">{item.description}</p>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      <section className="px-5 py-16 sm:px-8 sm:py-20 lg:py-24">
        <div className="mx-auto grid max-w-6xl gap-8 rounded-3xl bg-[#0B2F70] p-6 text-white sm:p-8 lg:grid-cols-[0.72fr_1.28fr] lg:p-10">
          <div>
            <div className="flex items-center gap-2 text-[12px] font-semibold text-white/62">
              <HardDriveDownload size={17} strokeWidth={2} aria-hidden />
              发布文件校验
            </div>
            <p className="mt-5 text-[27px] font-bold tracking-[-0.03em]">确认是官方安装包</p>
            <p className="mt-3 text-[13px] leading-6 text-white/52">
              仅从 comebike-erp.com 下载。下方摘要可用于核对文件未被替换或损坏。
            </p>
            <div className="mt-6 flex items-center gap-2 text-[12px] text-white/56">
              <LockKeyhole size={15} strokeWidth={2} aria-hidden />
              <span>包名：{ANDROID_RELEASE.packageName}</span>
            </div>
          </div>

          <dl className="grid gap-3 text-[12px]">
            <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-4">
              <dt className="flex items-center gap-2 font-semibold text-white/45">
                <CheckCircle2 size={14} aria-hidden /> SHA-256
              </dt>
              <dd className="mt-2 break-all font-mono leading-5 text-white/82">{ANDROID_RELEASE.sha256}</dd>
            </div>
            <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-4">
              <dt className="flex items-center gap-2 font-semibold text-white/45">
                <KeyRound size={14} aria-hidden /> 签名证书 SHA-256
              </dt>
              <dd className="mt-2 break-all font-mono leading-5 text-white/82">
                {ANDROID_RELEASE.certificateSha256}
              </dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="border-t border-[#E4E9F2] bg-white px-5 py-14 sm:px-8">
        <div className="mx-auto flex max-w-6xl flex-col gap-7 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-[28px] font-bold tracking-[-0.035em]">现在就把门店经营带在身边。</p>
            <p className="mt-2 text-[14px] text-[#667085]">Android 已开放下载，其他客户端会按计划逐步上线。</p>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row">
            <a
              href={ANDROID_RELEASE.downloadPath}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-[#1554E8] px-5 text-[14px] font-semibold text-white transition-colors hover:bg-[#1047CC]"
            >
              <Download size={18} aria-hidden /> 下载 Android
            </a>
            <Link
              href={LOGIN_PATH}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-[#D8DFEA] px-5 text-[14px] font-semibold text-[#344054] transition-colors hover:bg-[#F7F9FC]"
            >
              进入 Web 管理端 <ArrowRight size={17} aria-hidden />
            </Link>
          </div>
        </div>
      </section>

      <footer className="border-t border-[#EEF1F5] bg-white px-5 py-8 sm:px-8">
        <div className="mx-auto flex max-w-6xl flex-col gap-3 text-[12px] text-[#98A2B3] sm:flex-row sm:items-center sm:justify-between">
          <p>云车管 Android 客户端 · v{ANDROID_RELEASE.versionName}</p>
          <p>版本代码 {ANDROID_RELEASE.versionCode} · {ANDROID_RELEASE.minAndroid} 及以上</p>
        </div>
      </footer>
    </main>
  );
}
