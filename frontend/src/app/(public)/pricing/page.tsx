import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowLeft,
  MessageCircle,
  PackageCheck,
  ShieldCheck,
  Smartphone,
  Store,
} from "lucide-react";
import { LOGIN_PATH } from "@/shared/auth";
import { ProductLogo } from "@/shared/ui/ProductLogo";

export const metadata: Metadata = {
  title: "价格开通 - 金车管",
  description: "金车管门店版开通价格与微信咨询入口。",
};

const openingSteps = [
  "扫码添加微信",
  "确认门店规模和账号信息",
  "后台开通账号并协助登录",
] as const;

export default function PricingPage() {
  return (
    <main className="min-h-screen bg-white text-[#111111]">
      <header className="mx-auto flex h-20 max-w-6xl items-center justify-between px-5 sm:px-8 lg:px-10">
        <Link
          href="/"
          className="inline-flex items-center gap-3 rounded-full text-[14px] font-medium text-neutral-600 transition-colors hover:text-[#111111]"
        >
          <ProductLogo alt="" priority className="h-8 w-auto" />
          <span className="sr-only">回到金车管首页</span>
        </Link>

        <div className="flex items-center gap-2">
          <Link
            href="/"
            className="hidden h-10 items-center gap-1.5 rounded-full px-4 text-[14px] font-medium text-neutral-600 transition-colors hover:bg-[#F7F8FA] hover:text-[#111111] sm:inline-flex"
          >
            <ArrowLeft size={15} strokeWidth={2} />
            返回首页
          </Link>
          <Link
            href={LOGIN_PATH}
            className="inline-flex h-10 items-center justify-center rounded-full bg-[#F3F3F3] px-5 text-[14px] font-medium text-[#181E25] transition-colors hover:bg-[#EDEDED]"
          >
            登录
          </Link>
        </div>
      </header>

      <section className="mx-auto grid min-h-[calc(100vh-80px)] max-w-6xl items-center gap-8 px-5 pb-14 pt-6 sm:px-8 lg:grid-cols-[minmax(0,0.95fr)_minmax(300px,390px)] lg:px-10 lg:pb-16">
        <div className="max-w-3xl">
          <h1 className="text-[42px] font-black leading-[0.95] tracking-tight text-[#111111] sm:text-[58px] lg:text-[68px]">
            金车管开通价格
          </h1>
          <p className="mt-6 max-w-2xl text-[16px] leading-8 text-neutral-500 sm:text-[17px]">
            开通费用和账号配置，微信确认。
          </p>

          <div className="mt-9 hidden gap-4 sm:grid sm:grid-cols-3">
            <div className="rounded-2xl border border-neutral-200 bg-[#FAFAFA] p-4">
              <Store className="h-5 w-5 text-[#111111]" strokeWidth={2} />
              <p className="mt-3 text-[13px] font-medium text-neutral-500">适用对象</p>
              <p className="mt-1 text-[18px] font-semibold text-[#111111]">电动车门店</p>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-[#FAFAFA] p-4">
              <Smartphone className="h-5 w-5 text-[#111111]" strokeWidth={2} />
              <p className="mt-3 text-[13px] font-medium text-neutral-500">移动能力</p>
              <p className="mt-1 text-[18px] font-semibold text-[#111111]">手机入库</p>
            </div>
            <div className="rounded-2xl border border-neutral-200 bg-[#FAFAFA] p-4">
              <ShieldCheck className="h-5 w-5 text-[#111111]" strokeWidth={2} />
              <p className="mt-3 text-[13px] font-medium text-neutral-500">开通方式</p>
              <p className="mt-1 text-[18px] font-semibold text-[#111111]">后台开通</p>
            </div>
          </div>
        </div>

        <aside className="w-full max-w-[390px] justify-self-center rounded-[24px] border border-neutral-200 bg-white p-4 shadow-[0_24px_80px_-28px_rgba(0,0,0,0.22)] lg:justify-self-end">
          <div className="rounded-[20px] bg-[#111111] p-4 text-white">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-[14px] font-medium text-white/60">门店版</p>
                <div className="mt-3">
                  <span className="text-[38px] font-black leading-none tracking-tight sm:text-[44px]">
                    待定
                  </span>
                </div>
              </div>
              <span className="rounded-full bg-white px-3 py-1.5 text-[12px] font-semibold text-[#111111]">
                微信确认
              </span>
            </div>
          </div>

          <div id="wechat" className="mt-4 rounded-2xl border border-neutral-200 bg-[#FAFAFA] p-3">
            <Image
              src="/contact/wechat-friend-qr.png"
              alt="微信好友二维码"
              width={640}
              height={640}
              className="mx-auto aspect-square w-full max-w-[250px] rounded-xl bg-white object-contain sm:max-w-[260px]"
              priority
              unoptimized
            />
            <div className="mt-3 flex items-center gap-2 px-1">
              <MessageCircle className="h-4 w-4 shrink-0 text-[#111111]" strokeWidth={2} />
              <p className="text-[12px] leading-5 text-neutral-500">
                扫码开始
              </p>
            </div>
          </div>

          <div className="mt-5 rounded-2xl bg-[#F7F8FA] p-4">
            <div className="flex items-center gap-2 text-[14px] font-semibold text-[#111111]">
              <PackageCheck size={17} strokeWidth={2} />
              开通流程
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-3">
              {openingSteps.map((step, index) => (
                <div key={step} className="rounded-xl bg-white p-3">
                  <p className="text-[12px] font-semibold text-neutral-400">0{index + 1}</p>
                  <p className="mt-1 text-[13px] font-medium text-[#111111]">{step}</p>
                </div>
              ))}
            </div>
          </div>
        </aside>
      </section>
    </main>
  );
}
